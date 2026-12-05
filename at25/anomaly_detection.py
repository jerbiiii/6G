import csv, math, statistics, sys

DATASET = "/home/ubuntu/at14/dataset_6g_telecom.csv"
RESULTS_FILE = "/home/ubuntu/at25/captures/at25_results.txt"
ALERTS_FILE = "/home/ubuntu/at25/anomalies_detectees.csv"

# --- Load data ---
rows = []
with open(DATASET, newline="") as f:
    reader = csv.DictReader(f)
    for row in reader:
        rows.append(row)

N = len(rows)
print(f"Dataset chargé : {N} échantillons, colonnes : {list(rows[0].keys())}")

FEAT_NUM = ["latency_ms", "throughput_mbps", "cpu_usage_pct", "loss_pct"]

def to_float(r, col):
    try:
        return float(r[col])
    except (ValueError, KeyError):
        return float("nan")

def metrics(y_true, y_pred):
    tp = sum(1 for a,b in zip(y_true,y_pred) if a==1 and b==1)
    fp = sum(1 for a,b in zip(y_true,y_pred) if a==0 and b==1)
    fn = sum(1 for a,b in zip(y_true,y_pred) if a==1 and b==0)
    tn = sum(1 for a,b in zip(y_true,y_pred) if a==0 and b==0)
    prec = tp/(tp+fp) if (tp+fp)>0 else 0.0
    rec  = tp/(tp+fn) if (tp+fn)>0 else 0.0
    f1   = 2*prec*rec/(prec+rec) if (prec+rec)>0 else 0.0
    return prec, rec, f1, tp, fp, fn, tn

# ground truth
y_true = [1 if r.get("is_congested","0").strip() in ("1","True","true","yes") else 0 for r in rows]

lines = []

# ==== METHOD 1 : Z-Score ====
lines.append("="*60)
lines.append("METHODE 1 — Z-Score (seuil |z| > 2.5 sur latency/throughput/cpu)")
lines.append("="*60)
feats_z = ["latency_ms", "throughput_mbps", "cpu_usage_pct"]
vals = {f: [to_float(r,f) for r in rows] for f in feats_z}
means = {f: statistics.mean([v for v in vals[f] if not math.isnan(v)]) for f in feats_z}
stds  = {f: statistics.pstdev([v for v in vals[f] if not math.isnan(v)]) for f in feats_z}

z_scores = []
y_pred_z = []
for i, r in enumerate(rows):
    zs = []
    for f in feats_z:
        v = to_float(r,f)
        z = abs((v - means[f])/stds[f]) if stds[f]>0 else 0.0
        zs.append(z)
    max_z = max(zs)
    z_scores.append((i, max_z, zs))
    y_pred_z.append(1 if max_z > 2.5 else 0)

prec,rec,f1,tp,fp,fn,tn = metrics(y_true, y_pred_z)
n_anom = sum(y_pred_z)
lines.append(f"Anomalies détectées : {n_anom}/{N}")
lines.append(f"Precision : {prec:.4f}")
lines.append(f"Recall    : {rec:.4f}")
lines.append(f"F1        : {f1:.4f}")
lines.append(f"Confusion : TP={tp} FP={fp} FN={fn} TN={tn}")

# ==== METHOD 2 : Mahalanobis simplifié ====
lines.append("")
lines.append("="*60)
lines.append("METHODE 2 — Distance Mahalanobis simplifiée (latency/cpu/loss_pct, seuil percentile 95)")
lines.append("="*60)
feats_m = ["latency_ms", "cpu_usage_pct", "loss_pct"]
vals_m = {f: [to_float(r,f) for r in rows] for f in feats_m}
means_m = {f: statistics.mean([v for v in vals_m[f] if not math.isnan(v)]) for f in feats_m}
stds_m  = {f: statistics.pstdev([v for v in vals_m[f] if not math.isnan(v)]) for f in feats_m}

dists = []
for i, r in enumerate(rows):
    d = 0.0
    for f in feats_m:
        v = to_float(r,f)
        d += ((v - means_m[f])/(stds_m[f] if stds_m[f]>0 else 1))**2
    dists.append((i, math.sqrt(d)))

sorted_dists = sorted(dists, key=lambda x: x[1])
p95_idx = int(0.95 * N)
threshold_m = sorted_dists[p95_idx][1]
lines.append(f"Seuil distance (percentile 95) : {threshold_m:.4f}")

y_pred_m = [1 if d > threshold_m else 0 for _, d in dists]
prec2,rec2,f12,tp2,fp2,fn2,tn2 = metrics(y_true, y_pred_m)
n_anom2 = sum(y_pred_m)
lines.append(f"Anomalies détectées : {n_anom2}/{N}")
lines.append(f"Precision : {prec2:.4f}")
lines.append(f"Recall    : {rec2:.4f}")
lines.append(f"F1        : {f12:.4f}")
lines.append(f"Confusion : TP={tp2} FP={fp2} FN={fn2} TN={tn2}")

# ==== METHOD 3 : Règles expertes ====
lines.append("")
lines.append("="*60)
lines.append("METHODE 3 — Règles expertes (latency>3.5 OU cpu>90 OU loss>0.1)")
lines.append("="*60)
y_pred_r = []
for r in rows:
    lat = to_float(r,"latency_ms")
    cpu = to_float(r,"cpu_usage_pct")
    loss = to_float(r,"loss_pct")
    anom = 1 if (lat > 3.5 or cpu > 90 or loss > 0.1) else 0
    y_pred_r.append(anom)

prec3,rec3,f13,tp3,fp3,fn3,tn3 = metrics(y_true, y_pred_r)
n_anom3 = sum(y_pred_r)
lines.append(f"Anomalies détectées : {n_anom3}/{N}")
lines.append(f"Precision : {prec3:.4f}")
lines.append(f"Recall    : {rec3:.4f}")
lines.append(f"F1        : {f13:.4f}")
lines.append(f"Confusion : TP={tp3} FP={fp3} FN={fn3} TN={tn3}")

# ==== TOP 10 ANOMALIES (Mahalanobis) ====
lines.append("")
lines.append("="*60)
lines.append("TOP 10 ANOMALIES (par score Mahalanobis decroissant)")
lines.append("="*60)
top10 = sorted(dists, key=lambda x: -x[1])[:10]
alert_rows = []
for rank,(idx,score) in enumerate(top10,1):
    r = rows[idx]
    sid = r.get("sample_id", str(idx))
    lat = to_float(r,"latency_ms")
    cpu = to_float(r,"cpu_usage_pct")
    loss = to_float(r,"loss_pct")
    thr = to_float(r,"throughput_mbps")
    true_label = y_true[idx]
    line = f"#{rank:2d} sample={sid} lat={lat:.2f}ms cpu={cpu:.1f}% loss={loss:.4f} thr={thr:.2f}Mbps score={score:.3f} congested={true_label}"
    lines.append(line)
    alert_rows.append({"rank":rank,"sample_id":sid,"latency_ms":lat,"cpu_usage_pct":cpu,"loss_pct":loss,"throughput_mbps":thr,"mahalanobis_score":round(score,4),"true_congested":true_label})

# Save results
with open(RESULTS_FILE,"w") as f:
    f.write("\n".join(lines)+"\n")
print(f"Résultats sauvegardés : {RESULTS_FILE}")

# Save alerts CSV
with open(ALERTS_FILE,"w",newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["rank","sample_id","latency_ms","cpu_usage_pct","loss_pct","throughput_mbps","mahalanobis_score","true_congested"])
    writer.writeheader()
    writer.writerows(alert_rows)
print(f"Alertes CSV sauvegardées : {ALERTS_FILE}")

# Print summary
print("\n--- RÉSUMÉ ---")
print(f"Z-Score     : P={prec:.4f} R={rec:.4f} F1={f1:.4f} | {n_anom} anomalies")
print(f"Mahalanobis : P={prec2:.4f} R={rec2:.4f} F1={f12:.4f} | {n_anom2} anomalies")
print(f"Règles      : P={prec3:.4f} R={rec3:.4f} F1={f13:.4f} | {n_anom3} anomalies")
print("--- TOP 5 ---")
for rank,(idx,score) in enumerate(top10[:5],1):
    r = rows[idx]
    print(f"  #{rank} sample={r.get('sample_id',idx)} lat={to_float(r,'latency_ms'):.2f}ms cpu={to_float(r,'cpu_usage_pct'):.1f}% loss={to_float(r,'loss_pct'):.4f} score={score:.3f}")
