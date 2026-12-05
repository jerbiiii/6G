import csv, math

# --- Chargement ---
DATA_PATH = "/home/ubuntu/at14/dataset_6g_telecom.csv"
FEATURES = ["throughput_mbps", "latency_ms", "cpu_usage_pct", "qos_limit_mbps", "loss_pct", "jitter_ms"]
TARGET_CLASS = "is_congested"
TARGET_REG   = "latency_ms"
FEAT_REG     = ["throughput_mbps", "cpu_usage_pct", "qos_limit_mbps", "loss_pct", "jitter_ms"]

rows = []
with open(DATA_PATH, newline="") as f:
    reader = csv.DictReader(f)
    for row in reader:
        rows.append(row)

print(f"Total echantillons: {len(rows)}")

def parse_knn(row):
    feats = [float(row[f]) for f in FEATURES]
    label = int(row[TARGET_CLASS])
    return feats, label

def parse_reg(row):
    feats = [float(row[f]) for f in FEAT_REG]
    lat = float(row[TARGET_REG])
    return feats, lat

data_knn = [parse_knn(r) for r in rows]
data_reg  = [parse_reg(r)  for r in rows]

n_train = 478
train_knn = data_knn[:n_train]
test_knn  = data_knn[n_train:]
train_reg = data_reg[:n_train]
test_reg  = data_reg[n_train:]
print(f"Train: {n_train}, Test: {len(test_knn)}")

# ============================================================
# MODELE 1 : kNN natif (k=5)
# ============================================================
def euclidean(a, b):
    return math.sqrt(sum((x-y)**2 for x,y in zip(a,b)))

def knn_predict(train_data, x_test, k=5):
    dists = sorted([(euclidean(x_test, row[0]), row[1]) for row in train_data], key=lambda t: t[0])
    neighbors = [d[1] for d in dists[:k]]
    return 1 if sum(neighbors) > k/2 else 0

print("kNN: calcul en cours...")
X_test  = [d[0] for d in test_knn]
y_test  = [d[1] for d in test_knn]
preds_knn = [knn_predict(train_knn, xt) for xt in X_test]

tp = sum(1 for y,p in zip(y_test, preds_knn) if y==1 and p==1)
tn = sum(1 for y,p in zip(y_test, preds_knn) if y==0 and p==0)
fp = sum(1 for y,p in zip(y_test, preds_knn) if y==0 and p==1)
fn = sum(1 for y,p in zip(y_test, preds_knn) if y==1 and p==0)

accuracy  = (tp+tn)/(tp+tn+fp+fn) if (tp+tn+fp+fn)>0 else 0
precision = tp/(tp+fp) if (tp+fp)>0 else 0
recall    = tp/(tp+fn) if (tp+fn)>0 else 0
f1        = 2*precision*recall/(precision+recall) if (precision+recall)>0 else 0

print(f"kNN OK: acc={accuracy:.4f}")

# ============================================================
# MODELE 2 : Ridge Regression (lambda=1e-3) pour eviter singularite
# ============================================================
Xr  = [d[0] for d in train_reg]
yr  = [d[1] for d in train_reg]
Xrt = [d[0] for d in test_reg]
yrt = [d[1] for d in test_reg]

# Normalisation Z-score des features
p = len(FEAT_REG)
n = len(Xr)
means = [sum(Xr[i][j] for i in range(n))/n for j in range(p)]
stds  = [math.sqrt(sum((Xr[i][j]-means[j])**2 for i in range(n))/n) for j in range(p)]
stds  = [s if s>1e-9 else 1.0 for s in stds]

def normalize(row):
    return [(row[j]-means[j])/stds[j] for j in range(p)]

Xn  = [normalize(r) for r in Xr]
Xnt = [normalize(r) for r in Xrt]

# Ajout biais
def add_bias(X):
    return [[1.0]+row for row in X]

Xb  = add_bias(Xn)
Xbt = add_bias(Xnt)
m = p+1

# X^T X
XtX = [[0.0]*m for _ in range(m)]
for row in Xb:
    for i in range(m):
        for j in range(m):
            XtX[i][j] += row[i]*row[j]

# Ridge: ajouter lambda*I (sauf biais terme [0][0])
lam = 1e-3
for i in range(1, m):
    XtX[i][i] += lam

# X^T y
Xty = [0.0]*m
for row, yi in zip(Xb, yr):
    for i in range(m):
        Xty[i] += row[i]*yi

# Gauss-Jordan
def mat_inv(A):
    n = len(A)
    aug = [A[i][:]+[1.0 if i==j else 0.0 for j in range(n)] for i in range(n)]
    for col in range(n):
        pivot = max(range(col,n), key=lambda r: abs(aug[r][col]))
        aug[col], aug[pivot] = aug[pivot], aug[col]
        pv = aug[col][col]
        if abs(pv) < 1e-15:
            raise ValueError(f"Singuliere col={col}")
        aug[col] = [x/pv for x in aug[col]]
        for r in range(n):
            if r != col:
                factor = aug[r][col]
                aug[r] = [aug[r][j]-factor*aug[col][j] for j in range(2*n)]
    return [row[n:] for row in aug]

XtX_inv = mat_inv(XtX)
theta = [sum(XtX_inv[i][j]*Xty[j] for j in range(m)) for i in range(m)]

preds_reg = [sum(theta[j]*row[j] for j in range(m)) for row in Xbt]

mse = sum((y-p_)**2 for y,p_ in zip(yrt,preds_reg))/len(yrt)
mae = sum(abs(y-p_) for y,p_ in zip(yrt,preds_reg))/len(yrt)
mean_y = sum(yrt)/len(yrt)
ss_tot = sum((y-mean_y)**2 for y in yrt)
ss_res = sum((y-p_)**2 for y,p_ in zip(yrt,preds_reg))
r2 = 1 - ss_res/ss_tot if ss_tot>0 else 0

print(f"Regression OK: MSE={mse:.4f} MAE={mae:.4f} R2={r2:.4f}")

# ============================================================
# SAUVEGARDE
# ============================================================
result_lines = [
    "===== AT24 : IA Predictive 6G =====",
    f"Dataset : {DATA_PATH}",
    f"Echantillons totaux: {len(rows)}",
    f"Split : {n_train} train / {len(test_knn)} test (sequentiel, sans shuffle)",
    "",
    "--- Modele 1 : kNN natif (k=5) --- Cible: is_congested ---",
    f"  TP={tp}  TN={tn}  FP={fp}  FN={fn}",
    f"  Accuracy  : {accuracy:.4f}",
    f"  Precision : {precision:.4f}",
    f"  Rappel    : {recall:.4f}",
    f"  F1-Score  : {f1:.4f}",
    "",
    "--- Modele 2 : Regression lineaire Ridge (lambda=1e-3, features normalisees) ---",
    f"  Cible : {TARGET_REG}",
    f"  Features : {FEAT_REG}",
    f"  MSE : {mse:.4f} ms^2",
    f"  MAE : {mae:.4f} ms",
    f"  R2  : {r2:.4f}",
    "",
    "===== FIN RESULTATS AT24 =====",
]

for line in result_lines:
    print(line)

with open("/home/ubuntu/at24/captures/at24_results.txt", "w") as f:
    f.write("\n".join(result_lines)+"\n")

with open("/home/ubuntu/at24/predictions_knn.csv", "w") as f:
    f.write("sample_id,true_label,predicted_label\n")
    for i, (yt, yp) in enumerate(zip(y_test, preds_knn)):
        f.write(f"{n_train+i+1},{yt},{yp}\n")

print("Fichiers sauvegardes.")
