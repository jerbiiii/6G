#!/usr/bin/env python3
"""Agent de telemetrie et d'actionnement 6G sur l'UPF (vm-upf).  Stdlib + PyYAML, lance par systemd (root).

Emulation d'une cellule radio partagee (le RAN UERANSIM n'a pas d'ordonnanceur MAC) :
tout le GTP-U descendant (UDP 2152) sortant de l'interface N3 passe par une classe HTB "cellule" de capacite C.
  mode "fifo"   : une seule file (pfifo 1000 paquets) pour toutes les slices = cellule sans slicing (reference) ;
  mode "sliced" : une classe HTB par slice (rate = garantie, ceil = plafond, prio), classee sur l'IP INTERNE
                  du GTP-U (offset 60 : IP 20 + UDP 8 + GTP 16 octets avec extension PDU session container,
                  verifie par tcpdump le 03/12/2026) ; les rates sont modifiables a chaud (tc class change) ;
  mode "none"   : aucune emulation (qdisc par defaut).
Le reste du trafic (SSH, k3s, PFCP) passe dans une classe non limitee.
Telemetrie 1 s : debit offert par slice (compteurs de la tun), debit servi / rejets / file par classe, CPU, memoire.
Generateur leger (trafgen.py) : emetteurs descendants DN->UE (POST /src) et puits UDP montants (port 7000+id).
API (port 9100) : POST /src {proto,src,dst,dport,mbps,duration} | POST /src/rate {key,mbps} | POST /src/stop | GET /state | GET /cell | POST /cell {"mode","capacity_mbps","rates":{slice:{"rate","ceil"}}}
                  POST /alloc {slice: {"rate","ceil"} | Mbit/s} | GET /health
"""
import json, os, re, subprocess, threading, time, yaml
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONF = os.environ.get("SLICES", "/etc/6g/slices.yaml")
PORT = int(os.environ.get("PORT", "9100"))
CAT = yaml.safe_load(open(CONF))
SL = CAT["slices"]
BYNAME = {s["name"]: s for s in SL}
LOCK = threading.Lock()
STATE = {"ts": 0, "slices": {}}
IPERF = {}

def sh(cmd, check=False):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"{cmd}: {r.stderr.strip()}")
    return r.stdout

def n3_dev():
    """Interface qui porte l'adresse GTP-U de l'UPF (lue dans upf.yaml)."""
    addr = yaml.safe_load(open("/etc/open5gs/upf.yaml"))["upf"]["gtpu"]["server"][0]["address"]
    for line in sh("ip -o -4 addr show").splitlines():
        f = line.split()
        if f[3].split("/")[0] == addr:
            return f[1]
    raise RuntimeError(f"aucune interface ne porte {addr}")

N3 = n3_dev()
CELL = {"mode": "none", "capacity_mbps": None, "rates": {}, "applied_at": None, "n3": N3}

def classid(s):
    return f"1:{10 + s['id']}"

def hexnet(subnet):
    ip, plen = subnet.split("/")
    v = sum(int(o) << (24 - 8 * i) for i, o in enumerate(ip.split(".")))
    mask = (0xffffffff << (32 - int(plen))) & 0xffffffff
    return f"0x{v:08x}", f"0x{mask:08x}"

def cell_apply(mode, cap=None, rates=None):
    sh(f"tc qdisc del dev {N3} root 2>/dev/null")
    CELL.update({"mode": mode, "capacity_mbps": cap, "rates": {}, "applied_at": time.time()})
    if mode == "none":
        return
    cap = float(cap)
    sh(f"tc qdisc add dev {N3} root handle 1: htb default 99", check=True)
    sh(f"tc class add dev {N3} parent 1: classid 1:99 htb rate 10gbit", check=True)
    sh(f"tc qdisc add dev {N3} parent 1:99 handle 99: fq_codel", check=True)
    sh(f"tc class add dev {N3} parent 1: classid 1:1 htb rate {cap}mbit ceil {cap}mbit burst 15k", check=True)
    gtp = "match ip protocol 17 0xff match ip dport 2152 0xffff"
    if mode == "fifo":
        sh(f"tc class add dev {N3} parent 1:1 classid 1:2 htb rate {cap}mbit ceil {cap}mbit burst 15k", check=True)
        sh(f"tc qdisc add dev {N3} parent 1:2 handle 2: pfifo limit 1000", check=True)
        sh(f"tc filter add dev {N3} parent 1: protocol ip prio 1 u32 {gtp} flowid 1:2", check=True)
        return
    rates = rates or {}
    for s in SL:
        r = rates.get(s["name"], {"rate": s["rate_mbps"], "ceil": cap})
        rate, ceil = float(r["rate"]), float(r.get("ceil", r["rate"]))
        cid = classid(s)
        sh(f"tc class add dev {N3} parent 1:1 classid {cid} htb rate {rate}mbit ceil {ceil}mbit burst 15k prio {min(7, s['prio'])}", check=True)
        sh(f"tc qdisc add dev {N3} parent {cid} handle {10 + s['id']}: pfifo limit 300", check=True)
        v, m = hexnet(s["subnet"])
        sh(f"tc filter add dev {N3} parent 1: protocol ip prio 1 u32 {gtp} match u32 {v} {m} at 60 flowid {cid}", check=True)
        CELL["rates"][s["name"]] = {"rate": rate, "ceil": ceil}
    # GTP-U non classe (autre sous-reseau) -> file commune de la cellule
    sh(f"tc class add dev {N3} parent 1:1 classid 1:9 htb rate 1mbit ceil {cap}mbit prio 7", check=True)
    sh(f"tc filter add dev {N3} parent 1: protocol ip prio 2 u32 {gtp} flowid 1:9", check=True)

def alloc(rates):
    if CELL["mode"] != "sliced":
        raise RuntimeError("allocation possible seulement en mode sliced")
    for name, r in rates.items():
        s = BYNAME[name]
        if not isinstance(r, dict):
            r = {"rate": r, "ceil": r}
        rate, ceil = max(0.1, float(r["rate"])), float(r.get("ceil", r["rate"]))
        ceil = max(rate, min(ceil, CELL["capacity_mbps"]))
        sh(f"tc class change dev {N3} parent 1:1 classid {classid(s)} htb rate {rate}mbit ceil {ceil}mbit burst 15k prio {min(7, s['prio'])}", check=True)
        CELL["rates"][name] = {"rate": rate, "ceil": ceil}
    CELL["applied_at"] = time.time()

def size_bytes(s):
    """Taille tc (ex. 83748b, 101Kb, 2Mb) en octets."""
    m = re.match(r"([\d.]+)([KMG]?)b", s)
    return int(float(m.group(1)) * {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3}[m.group(2)]) if m else 0

def class_stats():
    out = sh(f"tc -s class show dev {N3}")
    res = {}
    for blk in out.split("\nclass ")[0:]:
        m = re.search(r"htb (1:\d+)", blk)
        if not m:
            continue
        sent = re.search(r"Sent (\d+) bytes (\d+) pkt \(dropped (\d+)", blk)
        back = re.search(r"backlog (\S+) (\d+)p", blk)
        res[m.group(1)] = {"bytes": int(sent.group(1)) if sent else 0, "pkts": int(sent.group(2)) if sent else 0,
                           "drops": int(sent.group(3)) if sent else 0, "backlog": int(back.group(2)) if back else 0,
                           "backlog_bytes": size_bytes(back.group(1)) if back else 0}
    # les rejets d'une feuille pfifo sont comptes par la qdisc, pas par la classe HTB
    q = sh(f"tc -s qdisc show dev {N3}")
    for blk in q.split("\nqdisc ")[0:]:
        m = re.search(r"pfifo (\d+): parent (1:\d+)", blk)
        sent = re.search(r"\(dropped (\d+)", blk)
        if m and sent and m.group(2) in res:
            res[m.group(2)]["drops"] = int(sent.group(1))
    return res

def rd(dev, f):
    try:
        return int(open(f"/sys/class/net/{dev}/statistics/{f}").read())
    except OSError:
        return None

def cpu_times():
    v = list(map(int, open("/proc/stat").readline().split()[1:]))
    return v[3] + v[4], sum(v)

def mem_used_mb():
    m = dict(l.split(":") for l in open("/proc/meminfo"))
    kb = lambda k: int(m[k].split()[0])
    return round((kb("MemTotal") - kb("MemAvailable")) / 1024)

import trafgen
SRC = {}     # cle "dst:port" -> emetteur descendant (DN -> UE)

def ensure_iperf():
    """Puits UDP montants permanents (port 7000+id sur la passerelle de chaque slice) : recoivent le trafic
    montant genere par les UE (dont les attaques par debordement de l'AT27) sans provoquer d'ICMP en retour."""
    for s in SL:
        p = IPERF.get(s["name"])
        if p is None or not p.running:
            try:
                IPERF[s["name"]] = trafgen.UdpSink(s["gw"], 7000 + s["id"], 10 ** 9)
            except OSError:
                pass

def src_start(b):
    key = f'{b["dst"]}:{b["dport"]}'
    if key in SRC and SRC[key].running:
        SRC[key].stop()
    cls = trafgen.TcpSender if b.get("proto") == "tcp" else trafgen.UdpSender
    SRC[key] = cls(b["src"], b["dst"], int(b["dport"]), float(b["mbps"]), float(b.get("duration", 30)))
    return {"key": key, "started": True}

def src_stop(key):
    for k, f in SRC.items():
        if key in ("all", k):
            f.stop()
    return {"stopped": key}

def sampler():
    prev, prevc, pc = {}, {}, cpu_times()
    while True:
        time.sleep(1.0)
        now = time.time()
        idle, tot = cpu_times()
        cpu = 100.0 * (1 - (idle - pc[0]) / max(1, tot - pc[1]))
        pc = (idle, tot)
        cs = class_stats() if CELL["mode"] != "none" else {}
        sl = {}
        for s in SL:
            dev = s["dev"]
            c = {k: rd(dev, k) for k in ("rx_bytes", "tx_bytes", "rx_packets", "tx_packets")}
            c["t"] = now
            p = prev.get(dev)
            d = {"dev": dev, "up": c["rx_bytes"] is not None}
            if p and c["rx_bytes"] is not None:
                dt = now - p["t"]
                d["offered_dl_mbps"] = round((c["tx_bytes"] - p["tx_bytes"]) * 8 / dt / 1e6, 3)
                d["ul_mbps"] = round((c["rx_bytes"] - p["rx_bytes"]) * 8 / dt / 1e6, 3)
            prev[dev] = c
            key = classid(s) if CELL["mode"] == "sliced" else ("1:2" if CELL["mode"] == "fifo" else None)
            if key and key in cs:
                cc, pp = cs[key], prevc.get(key)
                d["cell_backlog_pkts"] = cc["backlog"]
                d["cell_backlog_bytes"] = cc["backlog_bytes"]
                d["cell_drops_total"] = cc["drops"]
                if pp:
                    dt = now - pp["t"]
                    d["cell_drop_pps"] = round((cc["drops"] - pp["drops"]) / dt, 1)
                    if CELL["mode"] == "sliced":
                        d["served_dl_mbps"] = round((cc["bytes"] - pp["bytes"]) * 8 / dt / 1e6, 3)
            d["alloc"] = CELL["rates"].get(s["name"])
            sl[s["name"]] = d
        cell_tot = None
        if "1:1" in cs and "1:1" in prevc:
            cell_tot = round((cs["1:1"]["bytes"] - prevc["1:1"]["bytes"]) * 8 / (now - prevc["1:1"]["t"]) / 1e6, 3)
        prevc = {k: dict(v, t=now) for k, v in cs.items()}
        with LOCK:
            STATE.update({"ts": now, "host": os.uname().nodename, "cpu_pct": round(cpu, 1), "mem_used_mb": mem_used_mb(),
                          "cell": {k: CELL[k] for k in ("mode", "capacity_mbps", "n3")}, "cell_served_mbps": cell_tot,
                          "slices": sl})
        if int(now) % 10 == 0:
            ensure_iperf()

class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/state":
            with LOCK:
                return self._send(200, STATE)
        if self.path == "/cell":
            return self._send(200, CELL)
        if self.path == "/health":
            return self._send(200, {"ok": True, "role": "upf"})
        self._send(404, {"error": "inconnu"})

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/src":
                return self._send(200, src_start(body))
            if self.path == "/src/rate":
                f = SRC[body["key"]]
                if not hasattr(f, "rate"):
                    raise ValueError("debit modifiable seulement pour un emetteur UDP")
                f.rate = float(body["mbps"])
                return self._send(200, {"key": body["key"], "mbps": f.rate})
            if self.path == "/src/stop":
                return self._send(200, src_stop(body.get("key", "all")))
            with LOCK:
                if self.path == "/cell":
                    cell_apply(body.get("mode", "none"), body.get("capacity_mbps", CAT["capacity_mbps"]), body.get("rates"))
                elif self.path == "/alloc":
                    alloc(body)
                else:
                    return self._send(404, {"error": "inconnu"})
            self._send(200, CELL)
        except Exception as e:
            self._send(400, {"error": str(e)})

if __name__ == "__main__":
    cell_apply("none")   # etat connu au demarrage : aucune emulation residuelle d'une execution precedente
    ensure_iperf()
    threading.Thread(target=sampler, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
