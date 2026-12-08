#!/usr/bin/env python3
"""AT13 v2 - Noeud E2 (pod k3s sur vm-ran). Remplace le noeud E2 v1 qui tirait ses metriques au hasard.
E2 indication : chaque seconde, lecture des agents REELS de la plateforme (variables d'environnement RAN_AGENT, UPF_AGENT) :
  agent RAN (sondes UE->UPF par slice : RTT moyen, p95, pertes) + agent UPF (debit offert, allocation courante par slice).
E2 control  : POST /e2/control {slice: {rate, ceil}} -> relaye vers POST /alloc de l'agent UPF (HTB de la cellule emulee).
API : GET /e2/indication | POST /e2/control | GET /e2/controls | GET /health"""
import json, os, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RAN, UPF = os.environ["RAN_AGENT"], os.environ["UPF_AGENT"]
IND = {"ts": 0, "slices": {}, "erreur": None}; CTRL = []; LOCK = threading.Lock()

def get(u):
    return json.loads(urllib.request.urlopen(u, timeout=2).read())

def post(u, o):
    r = urllib.request.Request(u, data=json.dumps(o).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=5).read())

def poll():
    while True:
        t0 = time.time()
        try:
            ran, upf = get(RAN + "/state"), get(UPF + "/state")
            sl = {}
            for n, u in upf["slices"].items():
                r = ran["slices"].get(n, {})
                sl[n] = {"offered_mbps": u.get("offered_dl_mbps"), "alloc": u.get("alloc"), "rtt_ms": r.get("rtt_ms"),
                         "rtt_p95_ms": r.get("rtt_p95_ms"), "loss_pct": r.get("loss_pct"), "sessions": r.get("sessions")}
            with LOCK:
                IND.update({"ts": time.time(), "slices": sl, "erreur": None, "lecture_ms": round((time.time() - t0) * 1000, 1)})
        except Exception as e:
            with LOCK:
                IND["erreur"] = str(e)
        time.sleep(max(0.0, 1.0 - (time.time() - t0)))

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, c, o):
        b = json.dumps(o).encode(); self.send_response(c); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        with LOCK:
            if self.path == "/e2/indication": return self._send(200, IND)
            if self.path == "/e2/controls": return self._send(200, CTRL[-200:])
        if self.path == "/health": return self._send(200, {"ok": True, "role": "e2-node", "ran": RAN, "upf": UPF})
        self._send(404, {"error": "inconnu"})
    def do_POST(self):
        if self.path != "/e2/control": return self._send(404, {"error": "inconnu"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            t0 = time.time(); post(UPF + "/alloc", body)
            rec = {"ts": t0, "alloc": body, "relais_ms": round((time.time() - t0) * 1000, 1)}
            with LOCK: CTRL.append(rec)
            self._send(200, rec)
        except Exception as e:
            self._send(400, {"error": str(e)})

threading.Thread(target=poll, daemon=True).start()
print("E2 node v2 sur :8080, RAN", RAN, "UPF", UPF, flush=True)
ThreadingHTTPServer(("0.0.0.0", 8080), H).serve_forever()
