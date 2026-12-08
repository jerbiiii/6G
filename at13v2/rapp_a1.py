#!/usr/bin/env python3
"""AT13 v2 - rApp (role Non-RT RIC, job k3s) : traduit le catalogue des slices en politique A1 et la pousse au Near-RT RIC.
min_mbps = 50 % de l'allocation initiale du catalogue (garantie plancher), sla_ms et prio = catalogue."""
import json, os, time, urllib.request

RIC = os.environ["RIC"]
cat = json.load(open("/catalogue/slices.json"))       # /etc/6g/slices.yaml converti en JSON au deploiement (pas de PyYAML dans l'image)
pol = {"capacity_mbps": cat["capacity_mbps"],
       "slices": {s["name"]: {"sla_ms": s["lat_sla_ms"], "prio": s["prio"], "min_mbps": round(0.5 * s["rate_mbps"], 1)} for s in cat["slices"]}}
for i in range(30):
    try:
        r = urllib.request.Request(RIC + "/a1/policy", data=json.dumps(pol).encode(), method="PUT", headers={"Content-Type": "application/json"})
        print("A1 policy poussee :", urllib.request.urlopen(r, timeout=3).read().decode(), json.dumps(pol), flush=True)
        break
    except Exception as e:
        print("RIC pas pret :", e, flush=True); time.sleep(2)
