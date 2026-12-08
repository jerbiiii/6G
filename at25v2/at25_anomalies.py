#!/usr/bin/env python3
"""AT25 v2 : detection d'anomalies sur la plateforme reelle a 8 slices.
Donnees : chronologies des 4 demonstrations AT28 du 05/12 (memes mesures que les lignes du 05/12 du dataset AT14 v2,
1 ligne par seconde et par slice), avec la phase injectee connue par le scenario (verite terrain independante des metriques).
Anomalie = perturbation INJECTEE : 3_crise, 4_incident_securite, 5_satellite_LEO. Normal = 1_nominal, 7_retour.
Phases de charge prevue (2_convoi, 6_mobilite) : taux d'alerte rapporte a part.
Protocole : detection de nouveaute, validation croisee "une demonstration laissee de cote" : les detecteurs apprennent
le comportement normal sur les phases nominales des 3 autres demonstrations, puis decident seconde par seconde sur la 4e.
(1er essai, conserve dans captures/essai1_INVALIDE : apprentissage sur les journaux 03-04/12, eux-memes pleins de crises,
 et regle "une slice quelconque" toujours vraie a cause d'eMBB elastique : detecteurs degeneres.)
Detecteurs (une decision par seconde pour la cellule) :
  D1  z-score robuste (mediane/MAD par slice) sur log(p95/SLA) et l'ecart offert-servi ; alerte si max_slices z > Z
  D2  Isolation Forest sur le vecteur cellule (8 slices x 2) ; seuil = quantile 99 % des scores normaux d'apprentissage
  R   regle experte du catalogue : une slice quelconque a p95 > SLA
  Rc  regle experte restreinte aux slices critiques du catalogue (prio <= 3 : URLLC, V2X, HDLLC, ISAC)
Usage : at25_anomalies.py <dossier_captures_at28> <dossier_sortie> [graine=1] [Z=4]"""
import glob, json, os, sys
import numpy as np, pandas as pd, yaml
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

AT28, OUT = sys.argv[1:3]; SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1; Z = float(sys.argv[4]) if len(sys.argv) > 4 else 4.0
os.makedirs(OUT, exist_ok=True)
CAT = {s["name"]: s for s in yaml.safe_load(open("/etc/6g/slices.yaml"))["slices"]}
SL = list(CAT); CRIT = [s for s in SL if CAT[s]["prio"] <= 3]
ANOM = {"3_crise", "4_incident_securite", "5_satellite_LEO"}; NORM = {"1_nominal", "7_retour"}

rows = []
for run in sorted(glob.glob(os.path.join(AT28, "demo_*_r[12]"))):
    if "ECHEC" in run or not os.path.isdir(run):
        continue
    for line in open(os.path.join(run, "timeline.jsonl")):
        e = json.loads(line); r = {"run": os.path.basename(run), "mode": "integre" if "integre" in run else "base", "t": e["t"], "phase": e["phase"]}
        for s in SL:
            m = e["slices"].get(s) or {}
            p95 = m.get("p95") if m.get("p95") is not None else (m.get("rtt") or 0.05)
            off = m.get("offered") or 0.0; srv = m.get("served") if m.get("served") is not None else off
            r[f"p_{s}"] = float(np.log(max(p95, 0.05) / CAT[s]["lat_sla_ms"])); r[f"g_{s}"] = (off - srv) / max(off, 1.0)
            r[f"v_{s}"] = int(p95 > CAT[s]["lat_sla_ms"])
        rows.append(r)
ev = pd.DataFrame(rows); X = [f"{k}_{s}" for s in SL for k in ("p", "g")]
ev["verite"] = ev.phase.isin(ANOM).astype(int)
ev["R"] = ev[[f"v_{s}" for s in SL]].max(axis=1); ev["Rc"] = ev[[f"v_{s}" for s in CRIT]].max(axis=1)
ev["z"] = np.nan; ev["iso"] = np.nan; ev["D1"] = 0; ev["D2"] = 0; seuils = {}
for run in ev.run.unique():                                # une demonstration laissee de cote
    tr = ev[(ev.run != run) & ev.phase.isin(NORM)]; te = ev.run == run
    med = tr[X].median(); mad = (1.4826 * (tr[X] - med).abs().median()).clip(lower=0.02)
    ev.loc[te, "z"] = ((ev.loc[te, X] - med).abs() / mad).max(axis=1)
    iso = IsolationForest(n_estimators=300, random_state=SEED).fit(tr[X])
    thr = float(np.quantile(-iso.score_samples(tr[X]), 0.99)); seuils[run] = round(thr, 4)
    ev.loc[te, "iso"] = -iso.score_samples(ev.loc[te, X])
    ev.loc[te, "D2"] = (ev.loc[te, "iso"] > thr).astype(int)
ev["D1"] = (ev.z > Z).astype(int)
DET = ("D1", "D2", "R", "Rc")

def sc(d, k):
    y, p = d.verite, d[k]
    tn, fp, fn, tp = confusion_matrix(y, p, labels=[0, 1]).ravel()
    return {"precision": round(precision_score(y, p, zero_division=0), 3), "recall": round(recall_score(y, p, zero_division=0), 3),
            "f1": round(f1_score(y, p, zero_division=0), 3), "vp": int(tp), "fp": int(fp), "fn": int(fn), "vn": int(tn)}

strict = ev[ev.phase.isin(ANOM | NORM)]
res = {"graine": SEED, "Z": Z, "slices_critiques": CRIT, "seuils_isolation_forest": seuils, "runs": sorted(ev.run.unique().tolist()),
       "secondes_evaluees": {"anomalie": int(strict.verite.sum()), "normal": int((1 - strict.verite).sum())},
       "evaluation": {m: {k: sc(strict if m == "tous" else strict[strict["mode"] == m], k) for k in DET} for m in ("base", "integre", "tous")},
       "par_phase_taux_alerte": {ph: {k: round(float(g[k].mean()), 3) for k in DET} for ph, g in ev.groupby("phase")},
       "delai_detection_s": {}}
for k in DET:
    dl = []
    for (run, ph), g in ev[ev.phase.isin(ANOM)].groupby(["run", "phase"]):
        g = g.sort_values("t"); hit = g[g[k] == 1]
        dl.append(round(float(hit.t.iloc[0] - g.t.iloc[0]), 1) if len(hit) else None)
    ok = [d for d in dl if d is not None]
    res["delai_detection_s"][k] = {"detectees": f"{len(ok)}/{len(dl)}", "delai_med_s": float(np.median(ok)) if ok else None, "max_s": max(ok) if ok else None}
ev.drop(columns=[c for c in ev.columns if c[:2] in ("p_", "g_", "v_")]).to_csv(os.path.join(OUT, "decisions_par_seconde.csv"), index=False)
json.dump(res, open(os.path.join(OUT, "resultats.json"), "w"), indent=1)

fig, axs = plt.subplots(2, 1, figsize=(9, 4.6), sharex=True)
for ax, mode in zip(axs, ("base", "integre")):
    g = ev[(ev["mode"] == mode) & ev.run.str.endswith("r1")].sort_values("t")
    for ph in g.phase.unique():
        gg = g[g.phase == ph]
        ax.axvspan(gg.t.min(), gg.t.max(), color="#E45756" if ph in ANOM else "#DDDDDD", alpha=.25 if ph in ANOM else .35, lw=0)
    ax.plot(g.t, np.minimum(g.z, 60), color="#4C78A8", lw=1, label="D1 : score z robuste (max des slices)")
    ax.axhline(Z, color="#4C78A8", ls="--", lw=.8)
    ax.scatter(g.t[g.D2 == 1], np.full(int((g.D2 == 1).sum()), 57), s=6, color="#F58518", label="alerte D2 (Isolation Forest)")
    ax.set_ylabel(f"démo {mode}"); ax.set_ylim(0, 61)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
axs[0].legend(frameon=False, fontsize=7, loc="upper left")
axs[1].set_xlabel("temps de la démonstration AT28 (s) ; zones rouges = perturbations injectées")
fig.tight_layout(); fig.savefig(os.path.join(OUT, "at25_detection.png"), dpi=160)
print(json.dumps({"evaluation": res["evaluation"]["tous"], "base": {k: v["f1"] for k, v in res["evaluation"]["base"].items()},
                  "integre": {k: v["f1"] for k, v in res["evaluation"]["integre"].items()}, "delais": res["delai_detection_s"],
                  "par_phase": res["par_phase_taux_alerte"]}, indent=1))
