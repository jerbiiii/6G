#!/usr/bin/env python3
"""AT8 v2 : campagne d'elasticite (HPA) sur la CNF slice-api (a lancer sur vmcp).
Phases : 30 s repos -> CHARGE s de charge (W fils, GET /work?ms=MS en boucle) -> REPOS s de retour.
Echantillonnage toutes les 5 s : replicas courants/desires du HPA, CPU moyen mesure par metrics-server, pods prets.
Mesure cote client : latence de chaque requete (p50/p95 par fenetre de 10 s), debit de requetes, erreurs.
Usage : campagne_hpa.py <dossier> <url_service> [W=12] [MS=40] [CHARGE=240] [REPOS=150]"""
import json, os, statistics as st, subprocess, sys, threading, time, urllib.request

OUT, URL = sys.argv[1], sys.argv[2]
W, MS, CHG, REP = (int(sys.argv[3]) if len(sys.argv) > 3 else 12), (int(sys.argv[4]) if len(sys.argv) > 4 else 40), \
                  (int(sys.argv[5]) if len(sys.argv) > 5 else 240), (int(sys.argv[6]) if len(sys.argv) > 6 else 150)
NS = "at9v2-cnf"; os.makedirs(OUT, exist_ok=True); stop = threading.Event(); req = []; lk = threading.Lock(); T0 = time.time()

def kj(*a):
    return json.loads(subprocess.run(["sudo", "k3s", "kubectl", "-n", NS, *a, "-o", "json"], capture_output=True, text=True, check=True).stdout)

def worker():
    while not stop.is_set():
        t = time.time(); ok = True
        try: urllib.request.urlopen(f"{URL}/work?ms={MS}", timeout=10).read()
        except Exception: ok = False
        with lk: req.append((t - T0, time.time() - t, ok))

def sample(phase):
    h = kj("get", "hpa", "slice-api"); d = kj("get", "deploy", "slice-api")
    cpu = (h.get("status", {}).get("currentMetrics") or [{}])[0].get("resource", {}).get("current", {}).get("averageUtilization")
    return {"t": round(time.time() - T0, 1), "phase": phase, "hpa_courant": h["status"].get("currentReplicas"),
            "hpa_desire": h["status"].get("desiredReplicas"), "cpu_moy_pct": cpu, "prets": d["status"].get("readyReplicas")}

S = []; f = open(os.path.join(OUT, "hpa_timeline.jsonl"), "w")
def phase(name, dur):
    end = time.time() + dur
    while time.time() < end:
        s = sample(name); S.append(s); f.write(json.dumps(s) + "\n"); f.flush(); print(json.dumps(s), flush=True); time.sleep(5)

phase("repos_initial", 30)
th = [threading.Thread(target=worker, daemon=True) for _ in range(W)]; [t.start() for t in th]; t_load = time.time() - T0
phase("charge", CHG); stop.set(); [t.join(11) for t in th]; t_stop = time.time() - T0
phase("retour", REP); f.close()

lat = {}
for t, dt, ok in req:
    lat.setdefault(int((t - t_load) // 10), []).append((dt, ok))
fen = [{"fenetre_s": 10 * k, "req_s": round(len(v) / 10, 1), "p50_ms": round(1000 * st.median([d for d, _ in v]), 1),
        "p95_ms": round(1000 * sorted(d for d, _ in v)[int(0.95 * (len(v) - 1))], 1), "erreurs": sum(not o for _, o in v)} for k, v in sorted(lat.items()) if k >= 0]
up = [s for s in S if s["phase"] == "charge" and (s["hpa_desire"] or 1) > 1]
mx = max(s["hpa_courant"] or 0 for s in S)
t_max = next((s["t"] - t_load for s in S if s["phase"] == "charge" and s["hpa_courant"] == mx), None)
down = next((s["t"] - t_stop for s in S if s["phase"] == "retour" and s["hpa_courant"] == 1), None)
res = {"parametres": {"fils": W, "ms_par_requete": MS, "charge_s": CHG, "retour_s": REP, "cible_cpu_pct": 50, "min": 1, "max": 4},
       "delai_premiere_decision_s": round(up[0]["t"] - t_load, 1) if up else None, "replicas_max": mx,
       "delai_replicas_max_s": round(t_max, 1) if t_max is not None else None, "delai_retour_a_1_s": round(down, 1) if down is not None else None,
       "requetes": len(req), "erreurs": sum(not o for _, _, o in req), "premiere_fenetre": fen[0] if fen else None,
       "derniere_fenetre_charge": [x for x in fen if x["fenetre_s"] < CHG][-1] if fen else None, "fenetres": fen}
json.dump(res, open(os.path.join(OUT, "resume.json"), "w"), indent=1)
print("RESUME", json.dumps({k: v for k, v in res.items() if k != "fenetres"}), flush=True)
