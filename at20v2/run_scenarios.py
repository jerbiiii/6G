#!/usr/bin/env python3
"""AT20 v3 : validation des scenarios S1..S5 du jumeau sur le reseau reel (prediction what-if AVANT application,
puis application reelle 30 s et mesure). Usage : run_scenarios.py <dossier> [N executions, defaut 2]"""
import json, os, statistics, sys, time, urllib.request

OUT = sys.argv[1]
N = int(sys.argv[2]) if len(sys.argv) > 2 else 2
os.makedirs(OUT, exist_ok=True)
TW = "http://127.0.0.1:8090"

def get(p):
    return json.loads(urllib.request.urlopen(TW + p, timeout=5).read())

def post(p, o):
    r = urllib.request.Request(TW + p, data=json.dumps(o).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=10).read())

scen = get("/api/scenarios")
res = []
for r in range(1, N + 1):
    for sc in scen:
        sc = dict(sc, duration=30, name=f"{sc['name']} #r{r}")
        post("/api/apply", sc)
        while True:
            time.sleep(3)
            v = get("/api/validations")
            if not v["running"]:
                break
        last = v["last"]
        res.append(last)
        print(f"{last.get('name')}: MAPE RTT={last.get('mape_rtt_pct')} % debit={last.get('mape_served_pct')} % "
              f"accord SLA={last.get('sla_decision_agreement_pct')} %", flush=True)
        time.sleep(8)
json.dump(res, open(os.path.join(OUT, "scenarios.json"), "w"), indent=1)
L = ["| Scenario | " + " | ".join(f"r{r} MAPE RTT / debit / accord SLA" for r in range(1, N + 1)) + " |", "|---|" + "---|" * N]
for i, sc in enumerate(scen):
    cells = []
    for r in range(N):
        x = res[r * len(scen) + i]
        cells.append(f"{x.get('mape_rtt_pct')} % / {x.get('mape_served_pct')} % / {x.get('sla_decision_agreement_pct')} %")
    L.append(f"| {sc['name']} | " + " | ".join(cells) + " |")
ag = [x["sla_decision_agreement_pct"] for x in res if x.get("sla_decision_agreement_pct") is not None]
mr = [x["mape_rtt_pct"] for x in res if x.get("mape_rtt_pct") is not None]
L.append(f"\nMoyenne sur {len(res)} validations : MAPE RTT {statistics.mean(mr):.1f} %, accord de decision SLA {statistics.mean(ag):.1f} %")
L.append("\n## Detail par slice (prediction / mesure RTT ms, SLA prevu / mesure)\n")
for x in res:
    L.append(f"**{x.get('name')}** : " + " ; ".join(
        f"{n} {v['pred_rtt_ms']}/{v['meas_rtt_ms']} {'OK' if v['pred_sla_ok'] else 'KO'}/{'OK' if v['meas_sla_ok'] else 'KO'}"
        for n, v in x.get("per_slice", {}).items()))
open(os.path.join(OUT, "scenarios.md"), "w").write("\n".join(L) + "\n")
print("\n".join(L[:len(scen) + 4]))
