#!/usr/bin/env python3
"""AT13 v2 - Near-RT RIC (pod k3s sur vm-cp) avec une xApp de pilotage des slices.
A1 (depuis la rApp / Non-RT RIC) : PUT /a1/policy {capacity_mbps, slices: {nom: {sla_ms, prio, min_mbps}}}
xApp "slice-sla" (periode 1 s, si activee) :
  1. lit l'E2 indication (noeud E2 -> agents reels) ;
  2. besoin de chaque slice = max(min, offert x 1,2) ; slices servies par priorite croissante (1 = la plus prioritaire),
     la moins prioritaire recoit le reste (jamais sous son minimum) ; ceil = rate (isolation stricte) ;
  3. n'agit que si une slice viole son SLA ou depasse 90 % de son allocation, et si le plan change d'au moins 1 Mbit/s ;
  4. envoie l'E2 control au noeud E2.
API : PUT /a1/policy | GET /a1/policy | POST /xapp/start | POST /xapp/stop | GET /xapp/log | GET /health"""
import json, os, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E2 = os.environ["E2_NODE"]
POL = {}; LOG = []; ON = threading.Event(); LOCK = threading.Lock()

def get(u):
    return json.loads(urllib.request.urlopen(u, timeout=2).read())

def post(u, o):
    r = urllib.request.Request(u, data=json.dumps(o).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=5).read())

def plan(ind):
    cap = POL["capacity_mbps"]; sl = POL["slices"]; rest = cap; out = {}
    order = sorted(sl, key=lambda n: (sl[n]["prio"], n))
    for n in order[:-1]:
        need = max(sl[n]["min_mbps"], 1.2 * (ind[n].get("offered_mbps") or 0.0))
        reserve = sum(sl[m]["min_mbps"] for m in order[order.index(n) + 1:])
        out[n] = round(min(need, max(sl[n]["min_mbps"], rest - reserve)), 1); rest -= out[n]
    last = order[-1]; out[last] = round(max(sl[last]["min_mbps"], rest), 1)
    return {n: {"rate": r, "ceil": r} for n, r in out.items()}

def xapp():
    cur = None
    while True:
        t0 = time.time()
        if ON.is_set() and POL:
            rec = {"ts": t0}
            try:
                ind = get(E2 + "/e2/indication"); s = ind["slices"]; rec["lecture_ms"] = round((time.time() - t0) * 1000, 1)
                viol = [n for n in POL["slices"] if (s[n].get("rtt_p95_ms") or 0) > POL["slices"][n]["sla_ms"]]
                alloc = {n: ((s[n].get("alloc") or {}).get("rate")) for n in POL["slices"]}
                pres = [n for n in POL["slices"] if alloc[n] and (s[n].get("offered_mbps") or 0) > 0.9 * alloc[n]]
                p = plan(s); rec.update({"violations": viol, "pression": pres})
                changed = cur is None or any(abs(p[n]["rate"] - cur[n]["rate"]) >= 1.0 for n in p)
                if (viol or pres) and changed:
                    post(E2 + "/e2/control", p); cur = p
                    rec.update({"action": "e2_control", "plan": {n: v["rate"] for n, v in p.items()}})
                else:
                    rec["action"] = "aucune"
            except Exception as e:
                rec["erreur"] = str(e)
            rec["cycle_ms"] = round((time.time() - t0) * 1000, 1)
            with LOCK: LOG.append(rec)
        else:
            cur = None
        time.sleep(max(0.0, 1.0 - (time.time() - t0)))

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, c, o):
        b = json.dumps(o).encode(); self.send_response(c); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def _body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
    def do_GET(self):
        if self.path == "/a1/policy": return self._send(200, POL)
        if self.path == "/xapp/log":
            with LOCK: return self._send(200, LOG[-2000:])
        if self.path == "/health": return self._send(200, {"ok": True, "role": "near-rt-ric", "xapp_active": ON.is_set(), "politique": bool(POL)})
        self._send(404, {"error": "inconnu"})
    def do_PUT(self):
        if self.path != "/a1/policy": return self._send(404, {"error": "inconnu"})
        POL.clear(); POL.update(self._body()); self._send(200, {"ok": True, "slices": len(POL.get("slices", {}))})
    def do_POST(self):
        if self.path == "/xapp/start":
            with LOCK: LOG.clear()
            ON.set(); return self._send(200, {"xapp": "active"})
        if self.path == "/xapp/stop":
            ON.clear(); return self._send(200, {"xapp": "arretee"})
        self._send(404, {"error": "inconnu"})

threading.Thread(target=xapp, daemon=True).start()
print("Near-RT RIC v2 sur :8081, E2", E2, flush=True)
ThreadingHTTPServer(("0.0.0.0", 8081), H).serve_forever()
