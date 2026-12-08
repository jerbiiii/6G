#!/usr/bin/env python3
"""AT9 v2 : fonction reseau conteneurisee (CNF) "slice-api" du projet 6G.
GET /health            : etat + nom du pod
GET /slices            : catalogue des 8 slices (ConfigMap issue de /etc/6g/slices.yaml, montee en /catalogue/slices.json)
GET /admission?slice=X&mbps=Y : controle d'admission d'un flux contre le rate_mbps du catalogue
GET /work?ms=N         : travail CPU borne (utilise pour la charge de l'AT8 / HPA)"""
import json, os, socket, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

CAT = json.load(open(os.environ.get("CATALOGUE", "/catalogue/slices.json")))
SL = {s["name"]: s for s in CAT["slices"]}; POD = socket.gethostname(); T0 = time.time()

def burn(ms):
    end = time.perf_counter() + ms / 1000.0; x = 0
    while time.perf_counter() < end: x += 1
    return x

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/health": return self.send(200, {"ok": True, "pod": POD, "uptime_s": round(time.time() - T0, 1)})
        if u.path == "/slices": return self.send(200, {"pod": POD, "plmn": CAT.get("plmn"), "slices": list(SL.values())})
        if u.path == "/admission":
            s = SL.get(q.get("slice")); mbps = float(q.get("mbps", 0))
            if not s: return self.send(404, {"erreur": "slice inconnue"})
            burn(5); return self.send(200, {"pod": POD, "slice": s["name"], "admis": mbps <= s["rate_mbps"], "rate_mbps": s["rate_mbps"]})
        if u.path == "/work":
            ms = min(float(q.get("ms", 20)), 200); burn(ms); return self.send(200, {"pod": POD, "ms": ms})
        self.send(404, {"erreur": "inconnu"})

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", 8080))), H).serve_forever()
