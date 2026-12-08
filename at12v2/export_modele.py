#!/usr/bin/env python3
"""AT12 v2 : exporte le modele AT24 v2 (regression logistique standardisee, violation de SLA a t+5, 8 slices) en JSON
pour une inference en Python pur dans les pods Edge/Cloud (image python:3.11-alpine, sans sklearn).
Memes variables et meme decoupage temporel que at24v2/at24_predictif.py. Ecrit aussi un echantillon de lignes REELLES du
jeu de test (05/12) avec la probabilite calculee par sklearn, pour verifier la parite du modele servi.
Usage : export_modele.py <dataset_6g_v2.csv.gz> <dossier_sortie> [n_echantillon=600]"""
import json, os, sys
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SRC, OUT = sys.argv[1], sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 600; H = 5
os.makedirs(OUT, exist_ok=True)
df = pd.read_csv(SRC).sort_values(["slice", "ts"])
df["date"] = pd.to_datetime(df["ts"], unit="s").dt.strftime("%Y-%m-%d")
base = df.set_index(["slice", "ts"])
for col in ("offered_mbps", "rtt_p95_ms", "cell_load_ratio"):
    for k in (1, 3, 5):
        df[f"{col}_m{k}"] = base[col].reindex(list(zip(df["slice"], df["ts"] - k))).to_numpy()
df["d_rtt_p95_3"] = df["rtt_p95_ms"] - df["rtt_p95_ms_m3"]; df["d_offered_3"] = df["offered_mbps"] - df["offered_mbps_m3"]
df["mode_sliced"] = (df["mode"] == "sliced").astype(int); df["marge_sla"] = df["rtt_p95_ms"] / df["lat_sla_ms"]
FEAT = ["sst", "fiveqi", "prio", "lat_sla_ms", "mode_sliced", "offered_mbps", "served_mbps", "rx_ue_mbps", "rtt_ms",
        "rtt_p95_ms", "marge_sla", "loss_pct", "sessions", "cpu_ran_pct", "cpu_upf_pct", "load_ratio",
        "cell_load_ratio", "offered_mbps_m1", "offered_mbps_m3", "offered_mbps_m5", "rtt_p95_ms_m1", "rtt_p95_ms_m3",
        "rtt_p95_ms_m5", "cell_load_ratio_m1", "cell_load_ratio_m3", "cell_load_ratio_m5", "d_rtt_p95_3", "d_offered_3"]
act = df[(df["active"] == 1) & df[f"sla_violation_t{H}"].notna()].copy(); act["y"] = act[f"sla_violation_t{H}"].astype(int)
tr, te = act[act["date"] < "2026-12-05"], act[act["date"] == "2026-12-05"]
m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced")).fit(tr[FEAT].fillna(0), tr["y"])
sc, lr = m.steps[0][1], m.steps[1][1]
f1 = f1_score(te["y"], m.predict(te[FEAT].fillna(0)))
json.dump({"modele": "regression_logistique_AT24v2", "horizon_s": H, "features": FEAT, "mean": sc.mean_.tolist(), "scale": sc.scale_.tolist(),
           "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]), "seuil": 0.5, "f1_test_sklearn": round(float(f1), 4),
           "n_train": len(tr)}, open(os.path.join(OUT, "modele.json"), "w"))
ech = te.sample(n=min(N, len(te)), random_state=1)
X = ech[FEAT].fillna(0)
rows = [{"slice": s, "x": [float(v) for v in x], "y": int(y), "p_sklearn": float(p)}
        for s, x, y, p in zip(ech["slice"], X.to_numpy(), ech["y"], m.predict_proba(X)[:, 1])]
json.dump(rows, open(os.path.join(OUT, "echantillon_test.json"), "w"))
print(json.dumps({"n_train": len(tr), "n_test": len(te), "f1_test_sklearn": round(float(f1), 4), "echantillon": len(rows),
                  "violations_echantillon": int(ech["y"].sum())}))
