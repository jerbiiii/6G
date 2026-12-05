#!/usr/bin/env python3
"""AT10 v2 : latence HTTP Edge / Fog / Cloud mesuree depuis une UE reelle (a lancer sur vmran).
L'UE est decouverte (interface uesimtun dont l'adresse est dans le sous-reseau de la slice demandee, /etc/6g/slices.yaml).
Les cibles sont les NodePort k3s du namespace at10-edge-fog-cloud (IP des noeuds lues dans /etc/6g/agents.yaml).
Par execution : 5 requetes de chauffe puis N requetes GET /health par niveau, en alternance (meme conditions).
Usage : at10_mesure.py <dossier> [executions=3] [requetes=50] [slice=eMBB]"""
import http.client, ipaddress, json, os, statistics as st, subprocess, sys, time, yaml
from urllib.parse import urlparse

OUT = sys.argv[1]; RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 3
N = int(sys.argv[3]) if len(sys.argv) > 3 else 50; SL = sys.argv[4] if len(sys.argv) > 4 else "eMBB"
os.makedirs(OUT, exist_ok=True)
AG = yaml.safe_load(open("/etc/6g/agents.yaml"))
host = lambda k: urlparse(AG[k]).hostname
TIERS = {"Edge (vm-ran)": (host("ran"), 30081), "Fog (vm-upf)": (host("upf"), 30082), "Cloud (vm-cp)": (host("cp"), 30083)}
net = ipaddress.ip_network(next(s for s in yaml.safe_load(open("/etc/6g/slices.yaml"))["slices"] if s["name"] == SL)["subnet"])
ue = None
for l in subprocess.run(["ip", "-o", "-4", "addr"], capture_output=True, text=True).stdout.splitlines():
    f = l.split()
    if f[1].startswith("uesimtun") and ipaddress.ip_address(f[3].split("/")[0]) in net:
        ue = (f[1], f[3].split("/")[0]); break
if not ue:
    sys.exit(f"aucune UE de la slice {SL} ({net}) : verifier les sessions")

def req(ip, port, src):
    t0 = time.perf_counter()
    c = http.client.HTTPConnection(ip, port, timeout=3, source_address=(src, 0) if src else None)
    c.request("GET", "/health"); r = c.getresponse(); r.read(); c.close()
    return (time.perf_counter() - t0) * 1000, r.status

res = {"ue": {"iface": ue[0], "ip": ue[1], "slice": SL}, "tiers": {k: list(v) for k, v in TIERS.items()}, "runs": []}
for k in range(1, RUNS + 1):
    run = {}
    for src_name, src in (("depuis_UE", ue[1]), ("depuis_hote_vmran", None)):
        lat = {t: [] for t in TIERS}; err = {t: 0 for t in TIERS}
        for t, (ip, p) in TIERS.items():
            for _ in range(5):
                try: req(ip, p, src)
                except Exception: pass
        for _ in range(N):
            for t, (ip, p) in TIERS.items():
                try:
                    ms, code = req(ip, p, src)
                    lat[t].append(ms) if code == 200 else None
                    err[t] += code != 200
                except Exception:
                    err[t] += 1
        run[src_name] = {t: {"n": len(v), "erreurs": err[t], "p50_ms": round(st.median(v), 3) if v else None,
                             "p95_ms": round(sorted(v)[int(0.95 * len(v)) - 1], 3) if v else None,
                             "moy_ms": round(st.mean(v), 3) if v else None, "brut_ms": [round(x, 3) for x in v]} for t, v in lat.items()}
    res["runs"].append(run)
    print(f"execution {k} :", json.dumps({s: {t: (d['p50_ms'], d['p95_ms'], d['erreurs']) for t, d in v.items()} for s, v in run.items()}), flush=True)
json.dump(res, open(os.path.join(OUT, "at10_mesure.json"), "w"), indent=1)
print(f"UE {ue[0]} {ue[1]} ({SL}) ; resultat : {OUT}/at10_mesure.json")
