#!/usr/bin/env python3
"""Figures du rapport, generees UNIQUEMENT a partir des sorties conservees dans captures/ (aucune valeur saisie a la main).
A lancer sur 6g depuis ~/6G : python3 rapport_figures/figures_rapport.py rapport_figures/out"""
import csv, glob, json, os, statistics as st, sys
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True); R = os.path.expanduser("~/6G")
SL = ["eMBB", "URLLC", "mMTC", "V2X", "HMTC", "HDLLC", "XR", "ISAC"]
COL = dict(zip(SL, ["#2f6fb0", "#d1495b", "#8d99ae", "#edae49", "#7b5ea7", "#3a9d6e", "#e07a5f", "#30a5bf"]))
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#e6e8eb", "grid.linewidth": 0.8, "axes.edgecolor": "#9aa3ad", "figure.dpi": 150})
def save(n): plt.tight_layout(); plt.savefig(os.path.join(OUT, n), facecolor="white"); plt.close(); print("ok", n)

# F1 AT13 v2 : p95 median en crise par slice, statique vs RIC (moyenne des 2 executions), SLA en trait
C = os.path.join(R, "at13v2/captures/campagne_20261208_1013"); cat = {s: None for s in SL}
import yaml; cat = {s["name"]: s["lat_sla_ms"] for s in yaml.safe_load(open("/etc/6g/slices.yaml"))["slices"]}
v = {m: {s: st.mean(json.load(open(f"{C}/{m}_r{r}/summary.json"))["phases"]["crise"]["slices"][s]["p95_med_ms"] for r in (1, 2)) for s in SL} for m in ("statique", "ric")}
fig, ax = plt.subplots(figsize=(8, 3.6)); x = range(len(SL)); w = 0.38
ax.bar([i - w / 2 for i in x], [v["statique"][s] for s in SL], w, label="Statique (sans controle)", color="#b8c2cc")
ax.bar([i + w / 2 for i in x], [v["ric"][s] for s in SL], w, label="Near-RT RIC + xApp", color="#2f6fb0")
for i, s in enumerate(SL): ax.plot([i - 0.45, i + 0.45], [cat[s]] * 2, color="#d1495b", lw=1.6)
ax.plot([], [], color="#d1495b", label="SLA du catalogue"); ax.set_yscale("log"); ax.set_xticks(list(x)); ax.set_xticklabels(SL)
ax.set_ylabel("p95 RTT median en crise (ms, log)"); ax.legend(frameon=False, fontsize=8, loc="upper center", ncol=3); save("f_at13_crise.png")

# F2 AT13 v2 : V2X dans le temps (r1), p95 et allocation, statique vs RIC
fig, axs = plt.subplots(1, 2, figsize=(9, 3.2), sharey=False)
for m, c in (("statique", "#8d99ae"), ("ric", "#2f6fb0")):
    rows = [r for r in csv.DictReader(open(f"{C}/{m}_r1/samples.csv")) if r["slice"] == "V2X" and r["rtt_p95_ms"] not in ("", "None")]
    t = [float(r["t"]) for r in rows]; axs[0].plot(t, [float(r["rtt_p95_ms"]) for r in rows], color=c, label=m)
    axs[1].plot(t, [float(r["alloc_rate"]) if r["alloc_rate"] not in ("", "None") else None for r in rows], color=c, label=m)
for a in axs:
    a.axvspan(30, 60, color="#fde9e7", zorder=0); a.set_xlabel("temps (s) ; zone rose = crise")
axs[0].set_yscale("log"); axs[0].axhline(cat["V2X"], color="#d1495b", lw=1, ls="--"); axs[0].set_ylabel("p95 V2X (ms, log)")
axs[1].set_ylabel("allocation HTB V2X (Mbit/s)"); axs[0].legend(frameon=False, fontsize=8); save("f_at13_v2x.png")

# F3 AT8 v2 : HPA (r1) repliques et CPU ; latence p95 par fenetre
H = os.path.join(R, "at9v2/captures/hpa_r1"); tl = [json.loads(l) for l in open(f"{H}/hpa_timeline.jsonl")]; res = json.load(open(f"{H}/resume.json"))
t0 = next(d["t"] for d in tl if d["phase"] == "charge")
fig, ax = plt.subplots(figsize=(8.5, 3.4)); t = [d["t"] - t0 for d in tl]
ax.step(t, [d["hpa_courant"] for d in tl], where="post", color="#2f6fb0", lw=2, label="repliques (HPA courant)")
ax.step(t, [d["hpa_desire"] for d in tl], where="post", color="#2f6fb0", lw=1, ls="--", label="repliques desirees")
ax.set_ylabel("repliques"); ax.set_ylim(0, 4.6); ax.axvspan(0, res["parametres"]["charge_s"], color="#eef4fb", zorder=0)
a2 = ax.twinx(); a2.plot([f["fenetre_s"] + 5 for f in res["fenetres"]], [f["p95_ms"] for f in res["fenetres"]], color="#d1495b", marker="o", ms=3, label="p95 client (ms)")
a2.set_ylabel("latence p95 cote client (ms)"); a2.grid(False); a2.spines["right"].set_visible(True)
ax.set_xlabel("temps depuis le debut de la charge (s) ; zone bleue = charge 12 fils")
h1, l1 = ax.get_legend_handles_labels(); h2, l2 = a2.get_legend_handles_labels(); ax.legend(h1 + h2, l1 + l2, frameon=False, fontsize=8, loc="center right"); save("f_at8_hpa.png")

# F4 AT12 v2 : p50 par client/cible, 3 executions
M = [json.load(open(os.path.join(R, f"at12v2/captures/mesure_r{r}.json"))) for r in (1, 2, 3)]
fig, ax = plt.subplots(figsize=(6.5, 3.2)); lab = []; i = 0
for cl, nom in (("ue", "UE (chemin 5G)"), ("hote", "Hote vmran")):
    for k, c in (("edge", "#3a9d6e"), ("cloud", "#8d99ae")):
        vals = [m[cl][k]["p50_ms"] for m in M]; ax.bar(i, st.mean(vals), color=c, width=0.6)
        ax.scatter([i] * 3, vals, color="#1f2933", s=10, zorder=3); lab.append(f"{nom}\n-> {k.capitalize()}"); i += 1
ax.set_xticks(range(i)); ax.set_xticklabels(lab, fontsize=8); ax.set_ylabel("latence p50 (ms) ; points = 3 executions"); save("f_at12_edge_cloud.png")

# F5 AT14 v2 : violations par slice
rs = json.load(open(os.path.join(R, "at14v2/captures/build_20261208/resume.json")))
fig, ax = plt.subplots(figsize=(7, 3)); vv = rs["violations_sla"]
ax.bar(SL, [vv[s] for s in SL], color=[COL[s] for s in SL]); ax.set_ylabel("secondes en violation de SLA"); save("f_at14_violations.png")

# F6 AT28 : SLA tenus par phase, integre vs base (moyenne des 2 executions)
D = os.path.join(R, "at28v2/captures"); runs = {m: [json.load(open(p)) for p in sorted(glob.glob(f"{D}/demo_*_{m}_r*/resume.json"))] for m in ("integre", "base")}
ph = list(runs["integre"][0]["phases"].keys())
fig, ax = plt.subplots(figsize=(8.5, 3.2)); w = 0.38
for j, (m, c) in enumerate((("base", "#b8c2cc"), ("integre", "#2f6fb0"))):
    ax.bar([i + (j - 0.5) * w for i in range(len(ph))], [st.mean(r["phases"][p]["sla_tenus"] for r in runs[m]) for p in ph], w, color=c, label={"base": "Plateforme sans controleurs", "integre": "Plateforme integree"}[m])
ax.set_xticks(range(len(ph))); ax.set_xticklabels([p.split("_", 1)[1].replace("_", " ") for p in ph], fontsize=8); ax.set_ylim(0, 8.5)
ax.set_ylabel("SLA tenus / 8 (moy. 2 exec.)"); ax.legend(frameon=False, fontsize=8, ncol=2, loc="lower left"); save("f_at28_phases.png")

# F7 AT21 v2 : blocs par type (2 executions)
fig, ax = plt.subplots(figsize=(7, 3)); types = ["DECISION_ORCHESTRATION", "ALLOCATION", "SLA_VIOLATION_DEBUT", "SLA_VIOLATION_FIN", "ETAT_RAN", "MITIGATION", "GENESE"]
for j, (f, c) in enumerate((("stats_run1.json", "#2f6fb0"), ("stats_run2.json", "#30a5bf"))):
    d = json.load(open(os.path.join(R, "at21v2/captures", f)))["par_type"]
    ax.barh([i + (j - 0.5) * 0.38 for i in range(len(types))], [d.get(k, 0) for k in types], 0.38, color=c, label=f"execution {j + 1}")
ax.set_yticks(range(len(types))); ax.set_yticklabels(types, fontsize=8); ax.set_xlabel("blocs"); ax.legend(frameon=False, fontsize=8); save("f_at21_blocs.png")
