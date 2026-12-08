#!/usr/bin/env python3
"""AT21 v2 : collecteur d'evenements REELS de la plateforme -> registre AT21 v2 (a lancer sur 6g).
Periode 2 s. Sources (adresses lues dans /etc/6g/agents.yaml ; RIC passe en argument) :
  ran              agent RAN /state      : gNB connecte, nombre de sessions UE (changements)
  upf              agent UPF /cell       : mode de la cellule et allocations par slice (changements >= 0,5 Mbit/s)
  jumeau           jumeau /api/state     : debut / fin de violation du SLA de chaque slice (p95 > SLA du catalogue)
  near-rt-ric      RIC /xapp/log         : decisions de l'xApp ayant produit un E2 control (decisions d'orchestration)
  capteur-securite capteur AT27 /alerts, /mitigation : nouvelles alertes, changements de mitigation
Usage : collecteur.py <registre.json> <dossier_cles_hors_depot> [url_ric] [duree_s=0 (infini)]"""
import json, sys, time, urllib.parse, urllib.request, yaml, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chain import Chain

REG, KEYS = sys.argv[1], sys.argv[2]; RIC = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "-" else None
DUR = float(sys.argv[4]) if len(sys.argv) > 4 else 0
AG = yaml.safe_load(open("/etc/6g/agents.yaml")); CAT = {s["name"]: s for s in yaml.safe_load(open("/etc/6g/slices.yaml"))["slices"]}
SEC = "http://%s:9101" % urllib.parse.urlparse(AG["upf"]).hostname; TWIN = "http://127.0.0.1:8090"
ch = Chain(REG, KEYS)

def get(u):
    return json.loads(urllib.request.urlopen(u, timeout=3).read())

prev = {"ran": None, "cell": None, "viol": {}, "ric_ts": time.time(), "alert_ts": time.time(), "mitig": None}
t_end = time.time() + DUR if DUR else None
while not t_end or time.time() < t_end:
    t0 = time.time()
    try:
        r = get(AG["ran"] + "/state"); cur = {"gnb_up": r.get("gnb_up"), "sessions_ue": r.get("ue_ifaces")}
        if cur != prev["ran"]:
            ch.add("ran", "ETAT_RAN", {**cur, "avant": prev["ran"]}); prev["ran"] = cur
    except Exception as e:
        print("ran", e, flush=True)
    try:
        c = get(AG["upf"] + "/cell"); rates = {n: round(float(v["rate"]), 1) for n, v in (c.get("rates") or {}).items()}
        cur = {"mode": c.get("mode"), "rates": rates}
        p = prev["cell"]
        if p is None or p["mode"] != cur["mode"] or any(abs(rates.get(n, 0) - p["rates"].get(n, 0)) >= 0.5 for n in set(rates) | set(p["rates"])):
            ch.add("upf", "ALLOCATION", cur); prev["cell"] = cur
    except Exception as e:
        print("upf", e, flush=True)
    try:
        m = get(TWIN + "/api/state")["meas"]
        for n, s in CAT.items():
            v = (m.get(n, {}).get("rtt_p95_ms") or 0) > s["lat_sla_ms"]
            if v != prev["viol"].get(n, False):
                ch.add("jumeau", "SLA_VIOLATION_DEBUT" if v else "SLA_VIOLATION_FIN",
                       {"slice": n, "p95_ms": m[n].get("rtt_p95_ms"), "sla_ms": s["lat_sla_ms"], "offert_mbps": m[n].get("offered_mbps")})
                prev["viol"][n] = v
    except Exception as e:
        print("jumeau", e, flush=True)
    if RIC:
        try:
            for d in get(RIC + "/xapp/log"):
                if d["ts"] > prev["ric_ts"] and d.get("action") == "e2_control":
                    ch.add("near-rt-ric", "DECISION_ORCHESTRATION", {"xapp": "slice-sla", "violations": d.get("violations"),
                                                                     "pression": d.get("pression"), "plan_mbps": d.get("plan"), "ts_decision": d["ts"]})
                    prev["ric_ts"] = d["ts"]
        except Exception as e:
            print("ric", e, flush=True)
    try:
        for a in get(SEC + "/alerts"):
            if a.get("ts", 0) > prev["alert_ts"]:
                ch.add("capteur-securite", "ALERTE_SECURITE", a); prev["alert_ts"] = a["ts"]
        mi = get(SEC + "/mitigation")
        if mi != prev["mitig"]:
            ch.add("capteur-securite", "MITIGATION", mi); prev["mitig"] = mi
    except Exception as e:
        print("securite", e, flush=True)
    time.sleep(max(0.0, 2.0 - (time.time() - t0)))
print(json.dumps(ch.validate() | {"erreurs": ch.validate()["erreurs"][:3]}), flush=True)
