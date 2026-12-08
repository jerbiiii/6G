#!/usr/bin/env python3
"""AT24 v2 : IA predictive sur le dataset reel AT14 v2 (8 slices).
Tache A (classification) : violation du SLA de la slice a t+5 s, a partir de l'etat a t et de son historique (t-1..t-5).
Tache B (regression)     : charge offerte de la slice a t+5 s (besoin en ressources).
Decoupage TEMPOREL : apprentissage = 03/12 et 04/12 (UTC), test = 05/12 (jour de scenarios differents, AT28).
References : persistance (futur = present) et classe majoritaire. Lignes actives uniquement (trafic offert > 0,5 Mbit/s).
Usage : at24_predictif.py <dataset_6g_v2.csv.gz> <dossier_sortie> [graine=1]"""
import json, os, sys, time
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score,
                             mean_absolute_error, precision_score, recall_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

SRC, OUT = sys.argv[1], sys.argv[2]; SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
os.makedirs(OUT, exist_ok=True); H = 5
df = pd.read_csv(SRC).sort_values(["slice", "ts"])
df["date"] = pd.to_datetime(df["ts"], unit="s").dt.strftime("%Y-%m-%d")

# historique : valeurs de la meme slice a t-k (jointure sur ts exact, pas de decalage de lignes)
base = df.set_index(["slice", "ts"])
for col in ("offered_mbps", "rtt_p95_ms", "cell_load_ratio"):
    for k in (1, 3, 5):
        df[f"{col}_m{k}"] = base[col].reindex(list(zip(df["slice"], df["ts"] - k))).to_numpy()
df["d_rtt_p95_3"] = df["rtt_p95_ms"] - df["rtt_p95_ms_m3"]
df["d_offered_3"] = df["offered_mbps"] - df["offered_mbps_m3"]
df["offered_t5"] = base["offered_mbps"].reindex(list(zip(df["slice"], df["ts"] + H))).to_numpy()
df["mode_sliced"] = (df["mode"] == "sliced").astype(int)
df["marge_sla"] = df["rtt_p95_ms"] / df["lat_sla_ms"]

FEAT = ["sst", "fiveqi", "prio", "lat_sla_ms", "mode_sliced", "offered_mbps", "served_mbps", "rx_ue_mbps", "rtt_ms",
        "rtt_p95_ms", "marge_sla", "loss_pct", "sessions", "cpu_ran_pct", "cpu_upf_pct", "load_ratio",
        "cell_load_ratio", "offered_mbps_m1", "offered_mbps_m3", "offered_mbps_m5", "rtt_p95_ms_m1", "rtt_p95_ms_m3",
        "rtt_p95_ms_m5", "cell_load_ratio_m1", "cell_load_ratio_m3", "cell_load_ratio_m5", "d_rtt_p95_3", "d_offered_3"]
act = df[(df["active"] == 1) & df[f"sla_violation_t{H}"].notna()].copy()
act[f"sla_violation_t{H}"] = act[f"sla_violation_t{H}"].astype(int)
tr, te = act[act["date"] < "2026-12-05"], act[act["date"] == "2026-12-05"]
y_tr, y_te = tr[f"sla_violation_t{H}"], te[f"sla_violation_t{H}"]

def scores(y, p):
    return {"accuracy": round(accuracy_score(y, p), 4), "balanced_acc": round(balanced_accuracy_score(y, p), 4),
            "precision": round(precision_score(y, p, zero_division=0), 4), "recall": round(recall_score(y, p, zero_division=0), 4),
            "f1": round(f1_score(y, p, zero_division=0), 4), "confusion_[tn,fp,fn,tp]": confusion_matrix(y, p, labels=[0, 1]).ravel().tolist()}

res = {"graine": SEED, "horizon_s": H, "n_train": len(tr), "n_test": len(te), "taux_violation_train_pct": round(100 * y_tr.mean(), 2),
       "taux_violation_test_pct": round(100 * y_te.mean(), 2), "A_classification": {}, "B_regression": {}}
trans = (te["sla_violation"] != y_te).to_numpy()            # secondes ou l'etat change entre t et t+5
res["n_transitions_test"] = int(trans.sum())
A = res["A_classification"]
A["majoritaire"] = scores(y_te, np.zeros(len(y_te), int))
A["persistance"] = scores(y_te, te["sla_violation"].to_numpy())
models = {"regression_logistique": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced")),
          "gradient_boosting": HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, random_state=SEED, class_weight="balanced")}
for name, m in models.items():
    t0 = time.perf_counter()
    if name == "regression_logistique":
        m.fit(tr[FEAT].fillna(0), y_tr); p = m.predict(te[FEAT].fillna(0))
    else:
        m.fit(tr[FEAT], y_tr); p = m.predict(te[FEAT])
    A[name] = scores(y_te, p); A[name]["temps_apprentissage_s"] = round(time.perf_counter() - t0, 2)
    A[name]["sur_transitions"] = scores(y_te[trans], p[trans])
    if name == "gradient_boosting":
        p_gb = p
A["persistance"]["sur_transitions"] = scores(y_te[trans], te["sla_violation"].to_numpy()[trans])
# Tache A2 : anticipation du DEBUT de violation (slice dans son SLA a t ; violation a t+5 ?).
# La persistance predit toujours "pas de violation" ici : c'est la ou un modele predictif peut apporter quelque chose.
# Seuil de decision choisi sur une validation TEMPORELLE interne a l'apprentissage (04/12 apres 12:00 UTC), jamais sur le test.
ok_tr, ok_te = tr[tr.sla_violation == 0], te[te.sla_violation == 0]
fit_part = ok_tr[pd.to_datetime(ok_tr.ts, unit="s") < pd.Timestamp("2026-12-04 12:00")]
val_part = ok_tr[pd.to_datetime(ok_tr.ts, unit="s") >= pd.Timestamp("2026-12-04 12:00")]
on = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, random_state=SEED, class_weight="balanced")
on.fit(fit_part[FEAT], fit_part[f"sla_violation_t{H}"])
pv = on.predict_proba(val_part[FEAT])[:, 1]
thr = max(np.arange(0.05, 0.96, 0.05), key=lambda t: f1_score(val_part[f"sla_violation_t{H}"], (pv >= t).astype(int), zero_division=0))
on.fit(ok_tr[FEAT], ok_tr[f"sla_violation_t{H}"])                 # re-apprentissage sur tout l'apprentissage, seuil fige
p_on = (on.predict_proba(ok_te[FEAT])[:, 1] >= thr).astype(int)
A["A2_anticipation_debut"] = {"n_test": len(ok_te), "debuts_reels_test": int(ok_te[f"sla_violation_t{H}"].sum()),
                              "seuil_valide": round(float(thr), 2),
                              "persistance": scores(ok_te[f"sla_violation_t{H}"], np.zeros(len(ok_te), int)),
                              "gradient_boosting": scores(ok_te[f"sla_violation_t{H}"], p_on)}
# predicteur hybride : persistance si deja en violation, modele d'anticipation sinon
hyb = te["sla_violation"].to_numpy().copy()
hyb[(te.sla_violation == 0).to_numpy()] = p_on
A["hybride_persistance_plus_anticipation"] = scores(y_te, hyb)
A["hybride_persistance_plus_anticipation"]["sur_transitions"] = scores(y_te[trans], hyb[trans])
# par slice (gradient boosting)
A["gb_par_slice_f1"] = {s: round(f1_score(y_te[te.slice == s], p_gb[(te.slice == s).to_numpy()], zero_division=0), 3) for s in sorted(te.slice.unique())}

B = res["B_regression"]; rt, re_ = tr[tr.offered_t5.notna()], te[te.offered_t5.notna()]
B["persistance_MAE_mbps"] = round(mean_absolute_error(re_.offered_t5, re_.offered_mbps), 3)
rg = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.08, random_state=SEED).fit(rt[FEAT], rt.offered_t5)
pr = rg.predict(re_[FEAT]); B["gradient_boosting_MAE_mbps"] = round(mean_absolute_error(re_.offered_t5, pr), 3)
B["n_test"] = len(re_)
ch = (re_.offered_t5 - re_.offered_mbps).abs() > 2           # secondes ou la charge varie de plus de 2 Mbit/s
B["sur_variations_>2Mbps"] = {"n": int(ch.sum()), "persistance_MAE": round(mean_absolute_error(re_.offered_t5[ch], re_.offered_mbps[ch]), 3),
                              "gradient_boosting_MAE": round(mean_absolute_error(re_.offered_t5[ch], pr[ch.to_numpy()]), 3)}
json.dump(res, open(os.path.join(OUT, "resultats.json"), "w"), indent=1)

# figures pour le rapport
lab = ["majoritaire", "persistance", "regression_logistique", "gradient_boosting", "hybride_persistance_plus_anticipation"]
fig, ax = plt.subplots(figsize=(8, 3.6))
x = np.arange(len(lab)); w = 0.38
ax.bar(x - w / 2, [A[k]["f1"] for k in lab], w, label="toutes les secondes", color="#4C78A8")
ax.bar(x + w / 2, [A[k]["sur_transitions"]["f1"] if "sur_transitions" in A[k] else 0 for k in lab], w, label="transitions seulement", color="#F58518")
ax.set_xticks(x, ["majoritaire", "persistance", "rég. logistique", "gradient\nboosting", "hybride"]); ax.set_ylabel("F1 (test, 05/12)")
ax.set_ylim(0, 1); ax.legend(frameon=False); ax.set_title(f"AT24 v2 : violation SLA à t+{H} s (graine {SEED})")
for s in ("top", "right"): ax.spines[s].set_visible(False)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "at24_f1.png"), dpi=160)
print(json.dumps({k: v for k, v in res.items()}, indent=1))
