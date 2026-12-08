#!/usr/bin/env python3
"""AT12 v2 : serveur d'inference Edge/Cloud du modele AT24 v2 (violation de SLA a t+5, 8 slices), Python pur.
GET  /health  : etat, noeud
GET  /modele  : description du modele (variables, F1 de reference)
POST /predict : {"x": [28 valeurs]} -> {"p": proba, "violation": 0/1, "inference_ms": ..., "node": ...}"""
import json, math, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

M = json.load(open(os.environ.get("MODELE", "/modele/modele.json"))); NODE = os.environ.get("NODE_NAME", "inconnu")
W = [c / s for c, s in zip(M["coef"], M["scale"])]; B = M["intercept"] - sum(c * mu / s for c, mu, s in zip(M["coef"], M["mean"], M["scale"]))

def predict(x):
    z = B + sum(w * v for w, v in zip(W, x))
    return 1.0 / (1.0 + math.exp(-z)) if z > -700 else 0.0

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/health": return self.send(200, {"status": "UP", "node": NODE})
        if self.path == "/modele": return self.send(200, {k: M[k] for k in ("modele", "horizon_s", "features", "f1_test_sklearn", "n_train", "seuil")})
        self.send(404, {})
    def do_POST(self):
        if self.path != "/predict": return self.send(404, {})
        try:
            x = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["x"]
            if len(x) != len(W): return self.send(400, {"erreur": f"{len(W)} valeurs attendues"})
            t0 = time.perf_counter(); p = predict(x)
            self.send(200, {"p": p, "violation": int(p >= M["seuil"]), "inference_ms": round(1000 * (time.perf_counter() - t0), 4), "node": NODE})
        except Exception as e:
            self.send(400, {"erreur": str(e)})

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", 8080))), H).serve_forever()
