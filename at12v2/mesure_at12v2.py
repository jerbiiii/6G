#!/usr/bin/env python3
"""AT12 v2 : mesure Edge vs Cloud du modele AT24 v2 servi (a lancer sur vmran).
Pour chaque client (UE = socket lie a l'interface UE par SO_BINDTODEVICE, donc chemin UE -> gNB -> N3 -> UPF -> N6 ;
hote = route normale de la VM) et chaque cible (Edge, Cloud), envoie les lignes REELLES de l'echantillon de test
(POST /predict), en alternance Edge/Cloud. Verifie : parite avec sklearn (ecart max de probabilite), F1 des predictions
servies, latence de bout en bout. SO_BINDTODEVICE exige les droits root (sudo).
Note : lier seulement l'adresse source (source_address) NE fait PAS passer par le tunnel (ip route get -> interface de la VM).
Usage : sudo mesure_at12v2.py <echantillon_test.json> <url_edge> <url_cloud> <interface_ue> <sortie.json>"""
import http.client, json, socket, statistics as st, sys, time, urllib.parse

ECH, EDGE, CLOUD, UE_IF, OUT = sys.argv[1:6]; rows = json.load(open(ECH))

class Conn(http.client.HTTPConnection):
    def __init__(self, url, dev):
        u = urllib.parse.urlparse(url); self.dev = dev; super().__init__(u.hostname, u.port, timeout=5)
    def connect(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if self.dev: s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, self.dev.encode())
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); s.settimeout(self.timeout); s.connect((self.host, self.port)); self.sock = s

def campagne(src):
    c = {"edge": Conn(EDGE, src), "cloud": Conn(CLOUD, src)}; r = {k: {"lat_ms": [], "inf_ms": [], "ecart": 0.0, "tp": 0, "fp": 0, "fn": 0, "err": 0, "node": None} for k in c}
    for i, row in enumerate(rows[:5] + rows):              # 5 requetes de chauffe (non comptees)
        for k in (("edge", "cloud") if i % 2 == 0 else ("cloud", "edge")):
            b = json.dumps({"x": row["x"]}); t0 = time.perf_counter()
            try:
                c[k].request("POST", "/predict", b, {"Content-Type": "application/json"}); d = json.loads(c[k].getresponse().read())
            except Exception:
                r[k]["err"] += 1; c[k].close(); continue
            dt = 1000 * (time.perf_counter() - t0)
            if i < 5: continue
            x = r[k]; x["lat_ms"].append(dt); x["inf_ms"].append(d["inference_ms"]); x["node"] = d["node"]
            x["ecart"] = max(x["ecart"], abs(d["p"] - row["p_sklearn"]))
            x["tp"] += d["violation"] and row["y"]; x["fp"] += d["violation"] and not row["y"]; x["fn"] += (not d["violation"]) and row["y"]
    out = {}
    for k, x in r.items():
        L = sorted(x["lat_ms"]); f1 = 2 * x["tp"] / max(1, 2 * x["tp"] + x["fp"] + x["fn"])
        out[k] = {"node": x["node"], "n": len(L), "erreurs": x["err"], "p50_ms": round(st.median(L), 3), "moy_ms": round(st.mean(L), 3),
                  "p95_ms": round(L[int(0.95 * (len(L) - 1))], 3), "inference_moy_ms": round(st.mean(x["inf_ms"]), 4),
                  "ecart_max_proba_vs_sklearn": x["ecart"], "f1_servi": round(f1, 4)}
    return out

res = {"echantillon": len(rows), "interface_ue": UE_IF, "ue": campagne(UE_IF), "hote": campagne(None), "ts": time.time()}
json.dump(res, open(OUT, "w"), indent=1)
for cl in ("ue", "hote"):
    print(cl, " | ".join(f"{k}: p50 {v['p50_ms']} moy {v['moy_ms']} p95 {v['p95_ms']} ms, inf {v['inference_moy_ms']} ms, ecart {v['ecart_max_proba_vs_sklearn']:.2e}, F1 {v['f1_servi']}, err {v['erreurs']}"
                              for k, v in res[cl].items()), flush=True)
