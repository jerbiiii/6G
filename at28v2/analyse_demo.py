#!/usr/bin/env python3
"""AT28 v2 : synthese des executions de la demo finale (a lancer sur 6g, apres copie des sorties de vmran dans
<execution>/vmran/). Produit synthese.md et synthese.json dans le dossier des captures.
Usage : analyse_demo.py <dossier_captures> <execution> [<execution> ...]"""
import json, os, statistics as st, sys

D, RUNS = sys.argv[1], sys.argv[2:]
PH = [(0, "1_nominal"), (20, "2_convoi"), (45, "3_crise"), (75, "4_incident_securite"), (100, "5_satellite_LEO"),
      (125, "6_mobilite"), (170, "7_retour")]

def phase(t):
    return [p for s, p in PH if t >= s][-1]

def pct(v, q):
    v = sorted(v)
    return round(v[min(len(v) - 1, int(q * len(v)))], 3) if v else None

out = {}
for r in RUNS:
    p = os.path.join(D, r)
    res = json.load(open(os.path.join(p, "resume.json")))
    ev = json.load(open(os.path.join(p, "evenements.json")))
    evr = json.load(open(os.path.join(p, "vmran", "evenements_vmran.json")))
    v2x = json.load(open(os.path.join(p, "vmran", "v2x.json")))["serie"]
    mob = json.load(open(os.path.join(p, "vmran", "mobilite", "at15.json")))
    vp = {}
    for ts, lat in v2x:
        if 0 <= ts < 180:
            vp.setdefault(phase(ts), []).append(lat)
    v2 = {ph: {"n": len(l), "livres_pct": round(100 * sum(x is not None for x in l) / len(l), 2),
               "p50": pct([x for x in l if x is not None], 0.5), "p95": pct([x for x in l if x is not None], 0.95),
               "max": max([x for x in l if x is not None], default=None)} for ph, l in vp.items()}
    g = lambda k: next((e for e in ev if e["type"] == k), None)
    out[r] = {"mode": res["mode"], "sla": {ph: v["sla_tenus"] for ph, v in res["phases"].items()},
              "slices": {ph: v["slices"] for ph, v in res["phases"].items()},
              "mapek": res.get("mapek"), "qubo": g("verification_qubo"), "alerte": g("alerte_securite"),
              "mitigation": g("mitigation"), "v2x": v2,
              "mobilite": [{k: t[k] for k in ("de", "vers", "changement_cellule_s", "interruption_ping_s", "adresse_avant", "adresse_apres")}
                           for t in mob["transitions"]],
              "satellite": [e for e in evr if e["type"].startswith("satellite")]}
json.dump(out, open(os.path.join(D, "synthese.json"), "w"), indent=1)

L = ["# AT28 v2 : synthese des executions", "", "| Phase | " + " | ".join(f"{r} ({out[r]['mode']})" for r in RUNS) + " |",
     "|---|" + "---|" * len(RUNS)]
for _, ph in PH:
    L.append(f"| {ph} : SLA tenus /8 | " + " | ".join(str(out[r]["sla"].get(ph)) for r in RUNS) + " |")
for ph in ("3_crise", "4_incident_securite"):
    for n in ("V2X", "XR", "ISAC", "HDLLC", "URLLC", "mMTC"):
        L.append(f"| {ph} {n} p95 med (ms) / % hors SLA | " + " | ".join(
            f"{out[r]['slices'][ph][n]['p95_med_ms']} / {out[r]['slices'][ph][n]['hors_sla_pct']}" for r in RUNS) + " |")
L += ["", "| V2X V2N2V une voie (sonde 50 Hz) | " + " | ".join(RUNS) + " |", "|---|" + "---|" * len(RUNS)]
for _, ph in PH:
    L.append(f"| {ph} : p50 / p95 / max (ms), livres % | " + " | ".join(
        (lambda v: f"{v['p50']} / {v['p95']} / {v['max']}, {v['livres_pct']}" if v else "-")(out[r]["v2x"].get(ph)) for r in RUNS) + " |")
L += [""]
for r in RUNS:
    o = out[r]
    L.append(f"- **{r}** : MAPE-K {json.dumps(o['mapek'])} ; QUBO {json.dumps({k: o['qubo'][k] for k in ('utilite_exact', 'utilite_glouton', 'ratio')}) if o['qubo'] else None} ; "
             f"alerte {o['alerte']['detection_s'] if o['alerte'] else None} s ; limiteur {o['mitigation']['apres_s'] if o['mitigation'] else 'aucun (mode base)'} s ; "
             f"mobilite {json.dumps(o['mobilite'])}")
open(os.path.join(D, "synthese.md"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
