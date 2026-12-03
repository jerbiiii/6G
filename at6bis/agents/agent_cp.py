#!/usr/bin/env python3
"""Agent de telemetrie 6G du plan de controle (vm-cp).  Stdlib + PyYAML, lance par systemd.
Lit les metriques Prometheus reelles d'Open5GS (AMF, SMF), l'etat des services et les noeuds k3s.
Les adresses des points de metriques sont lues dans /etc/open5gs/{amf,smf}.yaml (jamais en dur).
API (port 9100) : GET /state | GET /health
"""
import json, os, re, subprocess, threading, time, urllib.request, yaml
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "9100"))
SL = yaml.safe_load(open(os.environ.get("SLICES", "/etc/6g/slices.yaml")))["slices"]

def metrics_url(nf):
    srv = yaml.safe_load(open(f"/etc/open5gs/{nf}.yaml"))[nf]["metrics"]["server"][0]
    return f"http://{srv['address']}:{srv.get('port', 9090)}/metrics"
URLS = {nf: metrics_url(nf) for nf in ("amf", "smf")}
STATE = {}
LOCK = threading.Lock()
RE_M = re.compile(r'^([a-zA-Z_:][\w:]*)(\{[^}]*\})?\s+([-\d.eE+]+)$')

def scrape(url):
    out = {}
    try:
        txt = urllib.request.urlopen(url, timeout=2).read().decode()
    except Exception as e:
        return {"_error": str(e)}
    for line in txt.splitlines():
        m = RE_M.match(line.strip())
        if m:
            out[m.group(1) + (m.group(2) or "")] = float(m.group(3))
    return out

def snssai_key(s):
    return f'{s["sst"]}-{s["sd"]}' if s.get("sd") else str(s["sst"])

def loop():
    prev_cpu = None
    while True:
        amf, smf = scrape(URLS["amf"]), scrape(URLS["smf"])
        v = list(map(int, open("/proc/stat").readline().split()[1:]))
        cur = (v[3] + v[4], sum(v))
        cpu = None if not prev_cpu else round(100 * (1 - (cur[0] - prev_cpu[0]) / max(1, cur[1] - prev_cpu[1])), 1)
        prev_cpu = cur
        per = {}
        for s in SL:
            k = f'fivegs_smffunction_sm_sessionnbr{{plmnid="99970",snssai="{snssai_key(s)}"}}'
            per[s["name"]] = int(smf.get(k, 0))
        svc = {}
        for nf in ("amfd", "smfd", "nrfd", "ausfd", "udmd", "udrd", "pcfd", "nssfd", "scpd", "bsfd"):
            svc[nf] = subprocess.run(["systemctl", "is-active", f"open5gs-{nf}"], capture_output=True, text=True).stdout.strip()
        with LOCK:
            STATE.update({"ts": time.time(), "host": os.uname().nodename, "cpu_pct": cpu,
                          "gnb": int(amf.get("gnb", 0)), "amf_sessions": int(amf.get("amf_session", 0)),
                          "reg_init_req": int(amf.get("fivegs_amffunction_rm_reginitreq", 0)),
                          "reg_init_succ": int(amf.get("fivegs_amffunction_rm_reginitsucc", 0)),
                          "auth_reject": int(amf.get("fivegs_amffunction_amf_authreject", 0)),
                          "ues_active": int(smf.get("ues_active", 0)), "pfcp_sessions": int(smf.get("pfcp_sessions_active", 0)),
                          "pfcp_peers": int(smf.get("pfcp_peers_active", 0)), "sessions_per_slice": per, "services": svc,
                          "errors": {k: v["_error"] for k, v in (("amf", amf), ("smf", smf)) if "_error" in v}})
        time.sleep(1)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in ("/state", "/health"):
            with LOCK:
                obj = STATE if self.path == "/state" else {"ok": True, "role": "cp"}
                b = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b)
        else:
            self.send_response(404)
            self.end_headers()

if __name__ == "__main__":
    threading.Thread(target=loop, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
