#!/usr/bin/env python3
"""AT20 v3 : metriques complementaires des validations (scenarios.json) : erreur absolue RTT (ms),
MAPE restreinte aux RTT mesures >= 2 ms (les MAPE sur des RTT < 1 ms sont dominees par 0,5 ms d'ecart de base),
accord de decision SLA. Usage : metriques_scenarios.py <scenarios.json>"""
import json, statistics as st, sys
res = json.load(open(sys.argv[1]))
print("| Validation | MAE RTT (ms) | MAPE RTT >= 2 ms (n) | max ecart (ms) | accord SLA |")
print("|---|---|---|---|---|")
allae, allbig = [], []
for x in res:
    ae, big = [], []
    for n, v in x["per_slice"].items():
        if v["meas_rtt_ms"] is None:
            continue
        e = abs(v["pred_rtt_ms"] - v["meas_rtt_ms"])
        ae.append(e)
        if v["meas_rtt_ms"] >= 2:
            big.append(e / v["meas_rtt_ms"] * 100)
    allae += ae
    allbig += big
    print(f"| {x['name']} | {st.mean(ae):.2f} | {st.mean(big):.1f} % ({len(big)}) | {max(ae):.1f} | {x['sla_decision_agreement_pct']} % |"
          if big else f"| {x['name']} | {st.mean(ae):.2f} | - (0) | {max(ae):.1f} | {x['sla_decision_agreement_pct']} % |")
print(f"\nTotal : MAE {st.mean(allae):.2f} ms (mediane {st.median(allae):.2f}) ; MAPE sur RTT >= 2 ms : {st.mean(allbig):.1f} % "
      f"(mediane {st.median(allbig):.1f} %, n={len(allbig)}) ; accord SLA {st.mean(x['sla_decision_agreement_pct'] for x in res):.1f} %")
