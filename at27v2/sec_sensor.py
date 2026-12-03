#!/usr/bin/env python3
"""AT27 v2 : capteur de securite 6G (IDS reseau leger + actionneur de mitigation).  Stdlib + PyYAML, root.
Ecoute brute (AF_PACKET) de l'interface surveillee ; pour chaque paquet IPv4 :
  - UDP 8805 (N4/PFCP) ou 2152 (N3/GTP-U) dont la source n'est pas dans la liste autorisee -> alerte ;
  - GTP-U montant (vers l'UPF) : debit par slice calcule sur l'IP SOURCE INTERNE (offset 56 si extension PDU
    session container presente) -> detection de debordement d'une slice (seuil = profil de la slice) ;
  - TCP SYN vers un port protege (ex. 27017 MongoDB) depuis une source non autorisee -> alerte.
Mitigation (table nftables dediee "inet sec6g", supprimable sans toucher au reste) :
  n4_acl : UDP 8805 accepte seulement depuis les SMF autorises ; n3_acl : UDP 2152 seulement depuis les gNB ;
  slice_policer : limite le GTP-U montant d'une slice (IP interne) avant traitement par l'UPF ;
  db_acl : port protege accepte seulement depuis les clients autorises.
API (port 9101) : GET /alerts?since=ts | GET /stats | GET /mitigation | POST /mitigate {"action","enable",...}
Config : /etc/6g/security.yaml (role, interface, listes autorisees, profils de slice).
"""
import collections, ipaddress, json, os, socket, struct, subprocess, threading, time, yaml
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SEC = yaml.safe_load(open(os.environ.get("SECURITY", "/etc/6g/security.yaml")))
CAT = yaml.safe_load(open(os.environ.get("SLICES", "/etc/6g/slices.yaml")))
ROLE = SEC["role_by_host"][os.uname().nodename]
CFG = SEC[ROLE]
PORT = int(os.environ.get("PORT", "9101"))
NETS = [(ipaddress.ip_network(s["subnet"]), s) for s in CAT["slices"]]
ALERTS = collections.deque(maxlen=2000)
LOCK = threading.Lock()
STATS = {"pkts": 0, "by_src": collections.Counter(), "ul_bytes": collections.Counter(), "syn": collections.Counter()}
RATE = {}            # slice -> Mbit/s montant mesure a N3 (fenetre 1 s)
MITIG = {}
LAST_ALERT = {}

def allowed(ip, lst):
    a = ipaddress.ip_address(ip)
    return any(a in ipaddress.ip_network(x, strict=False) for x in lst)

def alert(kind, sev, src, detail):
    key = (kind, src)
    now = time.time()
    if now - LAST_ALERT.get(key, 0) < 2.0:      # anti-rafale : 1 alerte / 2 s / (type, source)
        return
    LAST_ALERT[key] = now
    with LOCK:
        ALERTS.append({"ts": now, "host": os.uname().nodename, "type": kind, "severity": sev, "src": src, "detail": detail})

def sniff():
    dev = CFG["iface"]
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.ntohs(0x0800))
    s.bind((dev, 0))
    my = set(CFG.get("local_ips", []))
    while True:
        pkt = s.recv(65535)
        ip = pkt[14:]
        if len(ip) < 28 or ip[0] >> 4 != 4:
            continue
        ihl = (ip[0] & 15) * 4
        proto, src, dst = ip[9], socket.inet_ntoa(ip[12:16]), socket.inet_ntoa(ip[16:20])
        if dst not in my:
            continue
        STATS["pkts"] += 1
        if proto == 17:
            sport, dport = struct.unpack("!HH", ip[ihl:ihl + 4])
            if dport == 8805 and "n4_allowed" in CFG:
                STATS["by_src"][f"pfcp:{src}"] += 1
                if not allowed(src, CFG["n4_allowed"]):
                    t = ip[ihl + 8 + 1] if len(ip) > ihl + 9 else -1
                    alert("rogue_pfcp", "critique", src, f"message PFCP type {t} vers N4 depuis une source non autorisee")
            elif dport == 2152 and "n3_allowed" in CFG:
                STATS["by_src"][f"gtpu:{src}"] += 1
                g = ip[ihl + 8:]
                if not allowed(src, CFG["n3_allowed"]):
                    alert("gtp_injection", "critique", src, f"GTP-U vers N3 depuis une source non autorisee (TEID 0x{g[4:8].hex()})")
                elif len(g) >= 8 and g[1] == 0xFF:
                    off = 8 + (4 if g[0] & 0x07 else 0)
                    if g[0] & 0x04 and len(g) > off:      # extensions : longueur en unites de 4 octets
                        while True:
                            ln = g[off] * 4
                            nxt = g[off + ln - 1] if ln else 0
                            off += ln
                            if not nxt or off >= len(g):
                                break
                    inner = g[off:]
                    if len(inner) >= 20 and inner[0] >> 4 == 4:
                        isrc = ipaddress.ip_address(inner[12:16])
                        for net, sl in NETS:
                            if isrc in net:
                                STATS["ul_bytes"][sl["name"]] += len(inner)
                                break
        elif proto == 6 and "protected_tcp" in CFG:
            sport, dport = struct.unpack("!HH", ip[ihl:ihl + 4])
            flags = ip[ihl + 13]
            if dport in CFG["protected_tcp"] and flags & 0x02 and not flags & 0x10:
                STATS["syn"][f"{dport}:{src}"] += 1
                if not allowed(src, CFG["protected_allowed"]):
                    alert("db_access", "critique", src, f"connexion TCP vers le port protege {dport} depuis une source non autorisee")

def rate_loop():
    prev = collections.Counter()
    prof = {s["name"]: s.get("ul_profile_mbps", max(2.0, s["ambr_ul"])) for s in CAT["slices"]}
    over = collections.Counter()
    while True:
        time.sleep(1.0)
        cur = collections.Counter(STATS["ul_bytes"])
        for n in prof:
            RATE[n] = round((cur[n] - prev[n]) * 8 / 1e6, 3)
            if RATE[n] > prof[n]:
                over[n] += 1
                if over[n] >= 2:       # 2 s consecutives au-dessus du profil -> alerte
                    alert("slice_flood", "elevee", n, f"debit montant {RATE[n]} Mbit/s > profil {prof[n]} Mbit/s (slice {n})")
            else:
                over[n] = 0
        prev = cur

def nft(rules):
    r = subprocess.run(["nft", "-f", "-"], input=rules, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())

def render():
    lines = ["table inet sec6g {", "  chain input { type filter hook input priority -20; policy accept;"]
    if MITIG.get("n4_acl"):
        lines.append('    udp dport 8805 ip saddr != { %s } counter drop comment "n4_acl"' % ", ".join(CFG["n4_allowed"]))
    if MITIG.get("n3_acl"):
        lines.append('    udp dport 2152 ip saddr != { %s } counter drop comment "n3_acl"' % ", ".join(CFG["n3_allowed"]))
    for name, mbps in (MITIG.get("slice_policer") or {}).items():
        sl = next(s for s in CAT["slices"] if s["name"] == name)
        net = ipaddress.ip_network(sl["subnet"])
        pfx = int(net.network_address) >> (32 - net.prefixlen)
        # IP source interne a l'offset 56 octets (IP 20 + UDP 8 + GTP 16 + champ src a 12) = bit 448
        lines.append('    udp dport 2152 @nh,448,%d 0x%x limit rate over %d kbytes/second counter drop comment "policer_%s"'
                     % (net.prefixlen, pfx, int(mbps * 125), name))
    if MITIG.get("db_acl"):
        for p in CFG["protected_tcp"]:
            lines.append('    tcp dport %d ip saddr != { %s } counter drop comment "db_acl"' % (p, ", ".join(CFG["protected_allowed"])))
    lines += ["  }", "}"]
    return "\n".join(lines)

STATE = os.environ.get("SEC_STATE", "/var/lib/6g/sec_state.json")

def apply_mitigation(save=True):
    subprocess.run(["nft", "delete", "table", "inet", "sec6g"], capture_output=True)
    if any(MITIG.values()):
        nft(render())
    if save:                                    # persistance : re-appliquee au redemarrage du service
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump(MITIG, open(STATE, "w"))

def counters():
    out = subprocess.run(["nft", "list", "table", "inet", "sec6g"], capture_output=True, text=True).stdout
    res = {}
    for line in out.splitlines():
        if "counter packets" in line and "comment" in line:
            c = line.split('comment "')[1].rstrip('"')
            res[c] = int(line.split("counter packets ")[1].split()[0])
    return res

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/alerts":
            since = float(self.path.split("since=")[1]) if "since=" in self.path else 0
            with LOCK:
                return self._send(200, [a for a in ALERTS if a["ts"] > since])
        if p == "/stats":
            return self._send(200, {"role": ROLE, "pkts": STATS["pkts"], "by_src": dict(STATS["by_src"]), "ul_slice_mbps": RATE,
                                    "syn": dict(STATS["syn"]), "mitigation": MITIG, "nft_counters": counters()})
        if p == "/mitigation":
            return self._send(200, {"active": MITIG, "rules": render(), "counters": counters()})
        self._send(404, {"error": "inconnu"})

    def do_POST(self):
        if self.client_address[0] not in SEC.get("api_allowed", ["127.0.0.1"]):   # pilotage reserve (orchestrateur)
            with LOCK:
                ALERTS.append({"ts": time.time(), "host": os.uname().nodename, "type": "api_refused", "severity": "elevee",
                               "src": self.client_address[0], "detail": "POST /mitigate refuse (source non autorisee)"})
            return self._send(403, {"error": "source non autorisee"})
        try:
            b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            a, en = b["action"], bool(b.get("enable", True))
            if a == "all" and not en:
                MITIG.clear()
            elif a == "slice_policer":
                pol = dict(MITIG.get("slice_policer") or {})
                if en:
                    pol[b["slice"]] = float(b.get("mbps", 2))
                else:
                    pol.pop(b.get("slice"), None)
                MITIG["slice_policer"] = pol
            else:
                MITIG[a] = en
            apply_mitigation()
            with LOCK:
                ALERTS.append({"ts": time.time(), "host": os.uname().nodename, "type": "mitigation", "severity": "info",
                               "src": "-", "detail": f"{a} {'active' if en else 'desactive'} {b.get('slice', '')}"})
            self._send(200, {"active": MITIG, "counters": counters()})
        except Exception as e:
            self._send(400, {"error": str(e)})

if __name__ == "__main__":
    subprocess.run(["nft", "delete", "table", "inet", "sec6g"], capture_output=True)   # etat connu au demarrage
    if os.path.exists(STATE):
        MITIG.update(json.load(open(STATE)))
        apply_mitigation(save=False)
    threading.Thread(target=sniff, daemon=True).start()
    threading.Thread(target=rate_loop, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
