#!/usr/bin/env python3
"""Agent de telemetrie et de generation de trafic 6G cote RAN (vm-ran).  Stdlib + PyYAML, lance par systemd (root).
- sonde continue par slice : ping toutes les 200 ms depuis une interface uesimtun de la slice vers la passerelle UPF
  de la slice (chemin reel UE -> gNB -> N3/GTP-U -> UPF) ; fenetre glissante de 5 s : RTT moyen, p95, gigue, pertes ;
- generateur de trafic leger (trafgen.py) : descendant DN->UE (recepteur sur l UE, emetteur sur l UPF) ou montant UE->UPF ;
- etat RAN : gNB vivante, nombre d'UE (interfaces uesimtun), CPU de la VM (le simulateur radio est le goulot).
API (port 9100) : GET /state | POST /traffic {"slice","mbps","proto":"tcp|udp","duration","parallel"}
                  POST /traffic/stop {"slice": nom|"all"} | GET /health
"""
import collections, ipaddress, json, os, re, subprocess, threading, time, urllib.request, yaml
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONF = os.environ.get("SLICES", "/etc/6g/slices.yaml")
PORT = int(os.environ.get("PORT", "9100"))
WIN = 5.0
SL = yaml.safe_load(open(CONF))["slices"]
LOCK = threading.Lock()
SAMPLES = {s["name"]: collections.deque() for s in SL}   # (t, rtt_ms | None)
PROBE_DEV = {}
FLOWS = {}   # nom -> dict(proc, info...)
RE_RTT = re.compile(r"icmp_seq=(\d+).*time=([\d.]+) ms")
RE_NOANS = re.compile(r"no answer yet for icmp_seq=(\d+)")
RE_IPERF = re.compile(r"\]\s+([\d.]+)-([\d.]+)\s+sec\s+\S+\s+\S+\s+([\d.]+)\s+(\w)bits/sec(.*)$")

def tuns():
    out = subprocess.run(["ip", "-o", "-4", "addr", "show"], capture_output=True, text=True).stdout
    res = {}
    for dev, ip in re.findall(r"\d+: (uesimtun\d+)\s+inet (\S+)/", out):
        for s in SL:
            if ipaddress.ip_address(ip) in ipaddress.ip_network(s["subnet"]):
                res.setdefault(s["name"], []).append((dev, ip))
    for v in res.values():
        v.sort(key=lambda x: int(x[0][8:]))
    return res

def prober(s):
    name = s["name"]
    while True:
        t = tuns().get(name)
        if not t:
            time.sleep(2)
            continue
        dev, ip = t[0]
        PROBE_DEV[name] = {"dev": dev, "ip": ip}
        p = subprocess.Popen(["ping", "-n", "-O", "-i", "0.2", "-W", "1", "-I", dev, s["gw"]],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        last_chk = time.time()
        for line in p.stdout:
            now = time.time()
            if now - last_chk > 2.0:      # les UE redemarres peuvent recevoir une autre interface : relancer la sonde
                last_chk = now
                cur = tuns().get(name) or []
                if (dev, ip) not in cur:
                    p.terminate()
                    with LOCK:
                        SAMPLES[name].clear()
                    break
            m = RE_RTT.search(line)
            val = float(m.group(2)) if m else (None if RE_NOANS.search(line) else "skip")
            if val == "skip":
                continue
            with LOCK:
                dq = SAMPLES[name]
                dq.append((now, val))
                while dq and dq[0][0] < now - 30:
                    dq.popleft()
        p.wait()
        PROBE_DEV.pop(name, None)
        time.sleep(1)

def stats(name, now):
    with LOCK:
        w = [v for t, v in SAMPLES[name] if t >= now - WIN]
    if not w:
        return {"n": 0}
    ok = [v for v in w if v is not None]
    loss = 100.0 * (len(w) - len(ok)) / len(w)
    if not ok:
        return {"n": len(w), "loss_pct": loss}
    so = sorted(ok)
    jit = sum(abs(a - b) for a, b in zip(ok, ok[1:])) / max(1, len(ok) - 1)
    return {"n": len(w), "rtt_ms": round(sum(ok) / len(ok), 3), "rtt_p95_ms": round(so[int(0.95 * (len(so) - 1))], 3),
            "rtt_max_ms": round(so[-1], 3), "jitter_ms": round(jit, 3), "loss_pct": round(loss, 1)}

def cpu_sampler():
    global CPU
    prev = None
    while True:
        v = list(map(int, open("/proc/stat").readline().split()[1:]))
        cur = (v[3] + v[4], sum(v))
        if prev:
            CPU = round(100.0 * (1 - (cur[0] - prev[0]) / max(1, cur[1] - prev[1])), 1)
        prev = cur
        time.sleep(1)
CPU = None

import trafgen
AGENTS = yaml.safe_load(open(os.environ.get("AGENTS", "/etc/6g/agents.yaml")))

def post(url, obj, t=4.0):
    r = urllib.request.Request(url, data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=t).read())

def start_flow(body):
    """dl (defaut) : recepteur sur l'UE (port 6000+id) + emetteur sur l'UPF/DN (POST /src de l'agent UPF) ;
    ul : emetteur depuis l'UE vers le puits de la passerelle (port 7000+id) - utilise pour les attaques AT27."""
    name = body["slice"]
    s = next(x for x in SL if x["name"] == name)
    t = tuns().get(name)
    if not t:
        raise ValueError(f"aucune UE active dans la slice {name}")
    dev, ip = t[-1] if len(t) > 1 and body.get("use_last") else t[0]
    proto, mbps = body.get("proto", "tcp"), float(body.get("mbps", 10))
    dur, direction = float(body.get("duration", 30)), body.get("direction", "dl")
    key = name if direction == "dl" else name + "_ul"
    stop_flow(key)
    if direction == "ul":
        sink = None
        snd = trafgen.UdpSender(ip, s["gw"], 7000 + s["id"], mbps, dur)
    else:
        port = 6000 + s["id"]
        time.sleep(0.2)
        sink = (trafgen.TcpSink if proto == "tcp" else trafgen.UdpSink)(ip, port, dur)
        post(AGENTS["upf"] + "/src", {"proto": proto, "src": s["gw"], "dst": ip, "dport": port, "mbps": mbps, "duration": dur})
        snd = None
    FLOWS[key] = {"obj": sink or snd, "slice": name, "dev": dev, "ip": ip, "proto": proto, "direction": direction,
                  "target_mbps": mbps, "started": time.time(), "duration": dur}
    return {k: v for k, v in FLOWS[key].items() if k != "obj"}

def stop_flow(name):
    n = 0
    for k, f in FLOWS.items():
        if name in ("all", k) and f["obj"].running:
            f["obj"].stop()
            n += 1
            if f["direction"] == "dl":
                try:
                    post(AGENTS["upf"] + "/src/stop", {"key": f'{f["ip"]}:{6000 + next(x for x in SL if x["name"] == f["slice"])["id"]}'})
                except Exception:
                    pass
    # attendre la fermeture effective des sockets (sinon le recepteur suivant echoue : port deja utilise)
    t_lim = time.time() + 3.0
    while time.time() < t_lim and any(f["obj"].running for k, f in FLOWS.items() if name in ("all", k)):
        time.sleep(0.05)
    return n

def state():
    now = time.time()
    tn = tuns()
    gnb = subprocess.run(["pgrep", "-x", "nr-gnb"], capture_output=True).returncode == 0
    flows = {}
    for k, f in FLOWS.items():
        o = f["obj"]
        flows[k] = {x: y for x, y in f.items() if x != "obj"}
        flows[k].update({"running": o.running, "mbps_now": o.mbps_now if o.running else 0.0,
                         "udp_loss_pct": getattr(o, "loss_pct", None), "error": o.error})
    return {"ts": now, "host": os.uname().nodename, "cpu_pct": CPU, "gnb_up": gnb,
            "ue_ifaces": sum(len(v) for v in tn.values()),
            "slices": {s["name"]: {"sessions": len(tn.get(s["name"], [])), "probe": PROBE_DEV.get(s["name"]),
                                   **stats(s["name"], now)} for s in SL},
            "flows": flows}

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
            return self._send(200, state())
        if self.path == "/health":
            return self._send(200, {"ok": True, "role": "ran"})
        self._send(404, {"error": "inconnu"})

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/traffic":
                return self._send(200, start_flow(body))
            if self.path == "/traffic/stop":
                stop_flow(body.get("slice", "all"))
                return self._send(200, {"stopped": body.get("slice", "all")})
            self._send(404, {"error": "inconnu"})
        except Exception as e:
            self._send(400, {"error": str(e)})

if __name__ == "__main__":
    for s in SL:
        threading.Thread(target=prober, args=(s,), daemon=True).start()
    threading.Thread(target=cpu_sampler, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
