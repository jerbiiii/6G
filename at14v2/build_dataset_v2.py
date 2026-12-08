#!/usr/bin/env python3
"""AT14 v2 : dataset 6G construit a partir des mesures REELLES de la plateforme a 8 slices.
Source : journaux du jumeau numerique (6g-twin, 1 ligne par slice et par seconde), qui enregistrent les
mesures des agents RAN/UPF : debit offert/servi, RTT UE->UPF (moyen, p95), pertes, sessions, CPU RAN/UPF, file.
Les colonnes de PREDICTION du jumeau (pred_*, err_*, now_rtt) sont exclues : elles ne sont pas des mesures.
Catalogue (SST, 5QI, SLA...) : /etc/6g/slices.yaml. Etiquettes derivees du SLA du catalogue, pas de seuil arbitraire.
Usage : build_dataset_v2.py <dossier_sortie> <csv_jumeau> [<csv_jumeau> ...]"""
import csv, gzip, json, math, os, statistics as st, sys, yaml
from collections import Counter, defaultdict

OUT = sys.argv[1]; SRC = sys.argv[2:]
if not SRC:
    sys.exit(__doc__)
os.makedirs(OUT, exist_ok=True)
CAT = {s["name"]: s for s in yaml.safe_load(open("/etc/6g/slices.yaml"))["slices"]}
H = 5                                   # horizon de l'etiquette future (s)
NUM = ["offered_mbps", "served_mbps", "rx_ue_mbps", "rtt_ms", "rtt_p95_ms", "loss_pct", "sessions",
       "cpu_ran_pct", "cpu_upf_pct", "backlog_bytes", "capacity_mbps", "load_ratio", "cell_offered_mbps", "cell_load_ratio"]

def f(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None

stats = Counter(); raw = {}
for path in SRC:
    for r in csv.DictReader(open(path)):
        stats["lu"] += 1
        sl = r["slice"]
        if sl not in CAT:
            stats["slice_inconnue"] += 1; continue
        ts = round(float(r["ts"]))
        key = (ts, sl)
        if key in raw:
            stats["doublon"] += 1; continue
        rtt, p95 = f(r["rtt"]), f(r["rtt_p95"])
        if rtt is None or p95 is None:
            stats["rtt_absent"] += 1; continue           # sonde sans reponse : ligne inexploitable
        raw[key] = {"ts": ts, "slice": sl, "mode": r["mode"] or "none", "capacity_mbps": f(r["capacity"]),
                    "offered_mbps": f(r["offered"]) or 0.0, "served_mbps": f(r["served"]), "rx_ue_mbps": f(r["rx_ue"]),
                    "rtt_ms": rtt, "rtt_p95_ms": p95, "loss_pct": f(r["loss"]) or 0.0, "sessions": f(r["sessions"]),
                    "cpu_ran_pct": f(r["cpu_ran"]), "cpu_upf_pct": f(r["cpu_upf"]), "backlog_bytes": f(r["backlog_bytes"]),
                    "regime_jumeau": r["regime"] or ""}
stats["conserve"] = len(raw)

cell = defaultdict(float)                              # charge totale offerte de la cellule a chaque seconde
for (ts, sl), d in raw.items():
    cell[ts] += d["offered_mbps"]

rows = []
for (ts, sl), d in sorted(raw.items()):
    c = CAT[sl]; cap = d["capacity_mbps"]
    d.update({"sst": c["sst"], "sd": c.get("sd", ""), "fiveqi": c["fiveqi"], "arp": c["arp"], "prio": c["prio"],
              "lat_sla_ms": c["lat_sla_ms"], "ambr_dl_mbps": c["ambr_dl"],
              "load_ratio": round(d["offered_mbps"] / cap, 4) if cap else None,
              "cell_offered_mbps": round(cell[ts], 3), "cell_load_ratio": round(cell[ts] / cap, 4) if cap else None,
              "active": int(d["offered_mbps"] > 0.5),
              "sla_violation": int(d["rtt_p95_ms"] > c["lat_sla_ms"]),
              "loss_event": int(d["loss_pct"] > 1.0)})
    fut = raw.get((ts + H, sl))
    d[f"sla_violation_t{H}"] = "" if fut is None else int(fut["rtt_p95_ms"] > c["lat_sla_ms"])
    rows.append(d)

# episodes : coupure si trou > 5 s dans la serie (sert au decoupage temporel des ateliers IA)
ep, last = 0, None
for d in sorted(rows, key=lambda x: x["ts"]):
    if last is not None and d["ts"] - last > 5:
        ep += 1
    d["episode"] = ep; last = d["ts"]

COLS = ["ts", "episode", "slice", "sst", "sd", "fiveqi", "arp", "prio", "lat_sla_ms", "ambr_dl_mbps", "mode"] + NUM + \
       ["regime_jumeau", "active", "sla_violation", "loss_event", f"sla_violation_t{H}"]
with gzip.open(os.path.join(OUT, "dataset_6g_v2.csv.gz"), "wt", newline="") as fh:
    w = csv.DictWriter(fh, COLS, extrasaction="ignore"); w.writeheader(); w.writerows(rows)

# normalisation min-max (parametres sauvegardes pour reutilisation ; les ateliers IA re-ajustent sur leur partie apprentissage)
scal = {}
for k in NUM:
    v = [d[k] for d in rows if d[k] is not None]
    scal[k] = {"min": min(v), "max": max(v)} if v else None
with gzip.open(os.path.join(OUT, "dataset_6g_v2_normalise.csv.gz"), "wt", newline="") as fh:
    w = csv.DictWriter(fh, COLS, extrasaction="ignore"); w.writeheader()
    for d in rows:
        n = dict(d)
        for k in NUM:
            s = scal[k]
            n[k] = "" if d[k] is None or not s else round((d[k] - s["min"]) / ((s["max"] - s["min"]) or 1), 5)
        w.writerow(n)
json.dump(scal, open(os.path.join(OUT, "normalisation_minmax.json"), "w"), indent=1)

act = [d for d in rows if d["active"]]
summ = {"sources": [os.path.basename(p) for p in SRC], "nettoyage": dict(stats), "lignes": len(rows),
        "episodes": ep + 1, "periode_utc": [min(d["ts"] for d in rows), max(d["ts"] for d in rows)],
        "par_slice": dict(Counter(d["slice"] for d in rows)), "par_mode": dict(Counter(d["mode"] for d in rows)),
        "actives": len(act), "violations_sla": dict(Counter(d["slice"] for d in rows if d["sla_violation"])),
        "taux_violation_actives_pct": round(100 * sum(d["sla_violation"] for d in act) / len(act), 2),
        "evenements_pertes": sum(d["loss_event"] for d in rows),
        "rtt_ms_actives": {"med": round(st.median(d["rtt_ms"] for d in act), 3),
                           "p95": round(sorted(d["rtt_ms"] for d in act)[int(.95 * len(act))], 3)},
        "colonnes": COLS}
json.dump(summ, open(os.path.join(OUT, "resume.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in summ.items() if k != "colonnes"}, indent=1))
