#!/usr/bin/env python3
"""AT22 v2 : comparaison classique / quantique simulee sur l'allocation reelle des 8 slices, puis validation
sur le reseau reel via le jumeau numerique (POST /api/apply).
Usage : run_at22v2.py <dossier_sortie> [--scenario crise|nominal] [--p 1,2,3] [--apply]
Demande par slice : scenario de crise de l'AT6-bis (meme charge que la campagne) ou nominal.
Utilite u_i(bw) : modele calibre du jumeau (base RTT et facteurs de file lus en direct sur /api/state)."""
import json, os, sys, time, urllib.request
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/6G/at20v2"))
import qubo_slices as qs
from qaoa_sim import QAOA

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
args = sys.argv[2:]
SCEN = args[args.index("--scenario") + 1] if "--scenario" in args else "crise"
SEED = int(args[args.index("--seed") + 1]) if "--seed" in args else 0
PS = [int(x) for x in (args[args.index("--p") + 1] if "--p" in args else "1,2,3").split(",")]
DEM = {"crise": {"eMBB": 200, "XR": 30, "HDLLC": 15, "V2X": 20, "URLLC": 2, "ISAC": 8, "HMTC": 3, "mMTC": 0.5},
       "nominal": {"eMBB": 60, "XR": 15, "HDLLC": 10, "V2X": 4, "URLLC": 2, "ISAC": 3, "HMTC": 3, "mMTC": 0.5}}[SCEN]
TWIN = "http://127.0.0.1:8090"
REP = open(os.path.join(OUT, "rapport.txt"), "w")

def say(*a):
    s = " ".join(map(str, a))
    print(s, flush=True)
    print(s, file=REP, flush=True)

# ---- utilite fournie par le jumeau numerique (modele calibre en ligne)
import twin_server as tw
try:
    calib = json.loads(urllib.request.urlopen(TWIN + "/api/state", timeout=3).read())["calib"]
    tw.MODEL.base.update(calib["base"]); tw.MODEL.k.update(calib["k"]); tw.MODEL.k_tcp.update(calib["k_tcp"]); tw.MODEL.base_load.update(calib.get("base_load", {}))
    say("calibration du jumeau importee :", json.dumps(calib["base"]))
except Exception as e:
    say("jumeau injoignable, modele non calibre :", e)

def utility(name, bw, dem):
    loads = {n: 0.0 for n in tw.NAMES}
    loads[name] = dem
    cell = {"mode": "sliced", "capacity_mbps": 1000.0, "rates": {n: {"rate": (bw if n == name else 1.0), "ceil": (bw if n == name else 1.0)} for n in tw.NAMES}}
    p = tw.MODEL.predict(loads, cell, {name: name == "eMBB"})[name]
    return 1.0 if p["sla_ok"] and p["pred_served_mbps"] >= 0.95 * min(dem, bw) and bw >= dem * 0.999 else 0.5 * min(1.0, bw / dem)

prob = qs.load_inputs(DEM, utility_fn=utility)
qb = qs.build_qubo(prob)
say(f"scenario={SCEN} capacite={prob['C'] * qs.BLOCK} Mbit/s  qubits={qb['n']} (allocation {qb['n_x']} + ecart {qb['NS']})  penalite P={qb['P']}")
for s in prob["slices"]:
    say(f"  {s['name']:6} demande={s['demand']:6} niveaux={s['levels_mbps']} poids={s['w']} utilite={s['u']}")

t = time.time(); E = qs.energies_all(qb); t_E = time.time() - t
gs = int(np.argmin(E)); bits_gs = [(gs >> j) & 1 for j in range(qb["n"])]
t = time.time(); ex, ex_bits = qs.exact(prob); t_ex = time.time() - t
t = time.time(); gr, _ = qs.greedy(prob); t_gr = time.time() - t
t = time.time(); sa, _, _ = qs.simulated_annealing(qb, prob); t_sa = time.time() - t
t = time.time(); gm, _ = qs.greedy_marginal(prob); t_gm = time.time() - t
rnd = qs.random_sampling(prob, 2048, seed=SEED + 1)
dq = qs.decode(prob, bits_gs[:qb["n_x"]])
say(f"\nEtat fondamental du QUBO = optimum exact (meme utilite) ? {dq['feasible'] and abs(dq['utility'] - ex['utility']) < 1e-6}  (energies 2^{qb['n']} calculees en {t_E:.1f} s)")
res = {"seed": SEED, "scenario": SCEN, "demand": DEM, "qubits": qb["n"], "penalty": qb["P"], "problem": prob,
       "exact": dict(ex, time_s=round(t_ex, 3)), "greedy": dict(gr, time_s=round(t_gr, 4)), "sa": dict(sa, time_s=round(t_sa, 2)),
       "greedy_marginal": dict(gm, time_s=round(t_gm, 4)), "random_2048": rnd,
       "qaoa": {}}
# probabilite de base (|+>^n, p = 0) de tirer l'optimum et une solution faisable
feas_mask = np.zeros(2 ** qb["n"], dtype=bool)
opt_mask = np.zeros(2 ** qb["n"], dtype=bool)
xs = np.arange(2 ** qb["n"]) & ((1 << qb["n_x"]) - 1)
ux = np.unique(xs)
dec = {int(x): qs.decode(prob, [(int(x) >> j) & 1 for j in range(qb["n_x"])]) for x in ux}
for x, d in dec.items():
    if d["feasible"]:
        feas_mask |= (xs == x)
    if d["feasible"] and d["utility"] >= ex["utility"] - 1e-6:      # toutes les allocations optimales (ex aequo)
        opt_mask |= (xs == x)
res["random_baseline"] = {"p_opt": float(opt_mask.mean()), "p_feasible": float(feas_mask.mean()),
                         "n_optimal_allocations": int(sum(1 for d in dec.values() if d["feasible"] and d["utility"] >= ex["utility"] - 1e-6))}
say(f"Base aleatoire (p=0) : P(optimum)={opt_mask.mean():.2e}  P(faisable)={feas_mask.mean():.3f}")
q = QAOA(E, qb["n"])
for p in PS:
    q.evals = 0
    r, dt = q.optimize(p, starts=3 if p <= 2 else 2, maxiter=100, seed=SEED)
    pr, shots = q.sample(r.x, 2048, seed=SEED)
    best = None
    for z in np.unique(shots):
        d = dec[int(z) & ((1 << qb["n_x"]) - 1)]
        if d["feasible"] and (best is None or d["utility"] > best["utility"]):
            best = d
    p_opt, p_feas = float(pr[opt_mask].sum()), float(pr[feas_mask].sum())
    res["qaoa"][p] = {"angles": [round(v, 4) for v in r.x], "exp_energy_norm": round(float(r.fun), 4), "evals": q.evals,
                      "time_s": round(dt, 1), "p_opt": p_opt, "p_feasible": p_feas, "amplification_opt": p_opt / max(1e-12, opt_mask.mean()),
                      "best_sampled": best, "approx_ratio": round(best["utility"] / ex["utility"], 4) if best else None}
    say(f"QAOA p={p}: {q.evals} evaluations, {dt:.0f} s, P(optimum)={p_opt:.2e} (x{p_opt / max(1e-12, opt_mask.mean()):.1f} vs aleatoire), "
        f"P(faisable)={p_feas:.3f}, meilleur tir utilite={best['utility'] if best else None} ratio={res['qaoa'][p]['approx_ratio']}")
say(f"\nExact   : utilite={ex['utility']} utilise={ex['used_mbps']} {ex['alloc_mbps']} ({t_ex:.2f} s)")
say(f"Glouton : utilite={gr['utility']} utilise={gr['used_mbps']} {gr['alloc_mbps']} (ratio {gr['utility'] / ex['utility']:.3f})")
say(f"Glouton marginal : utilite={gm['utility']} utilise={gm['used_mbps']} {gm['alloc_mbps']} (ratio {gm['utility'] / ex['utility']:.3f})")
say(f"Aleatoire 2048 tirages : meilleure utilite faisable={rnd['utility']} (ratio {rnd['utility'] / ex['utility']:.3f})")
say(f"Recuit  : utilite={sa['utility']} utilise={sa['used_mbps']} {sa['alloc_mbps']} (ratio {sa['utility'] / ex['utility']:.3f}, {t_sa:.1f} s)")
json.dump(res, open(os.path.join(OUT, "resultats.json"), "w"), indent=1, default=str)

def apply(name, alloc):
    body = {"name": f"AT22 {name} ({SCEN})", "mode": "sliced", "capacity_mbps": prob["C"] * qs.BLOCK, "duration": 30,
            "rates": {n: {"rate": v, "ceil": v} for n, v in alloc.items()}, "loads": DEM}
    req = urllib.request.Request(TWIN + "/api/apply", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=10).read()
    while True:
        time.sleep(3)
        v = json.loads(urllib.request.urlopen(TWIN + "/api/validations", timeout=5).read())
        if not v["running"]:
            return v["last"]

if "--apply" in args:
    say("\nValidation sur le reseau reel (allocation appliquee a l'UPF, trafic reel 30 s, mesures par le jumeau) :")
    sols = {"exact": ex["alloc_mbps"], "glouton": gr["alloc_mbps"]}
    pbest = max(PS)
    if res["qaoa"][pbest]["best_sampled"]:
        sols[f"QAOA p={pbest}"] = res["qaoa"][pbest]["best_sampled"]["alloc_mbps"]
    real = {}
    for nm, al in sols.items():
        out = apply(nm, al)
        real[nm] = out
        ok = [n for n, v in out["per_slice"].items() if v["meas_sla_ok"]]
        say(f"  {nm:10} SLA mesure respecte : {len(ok)}/8 ({', '.join(ok)}) ; MAPE jumeau RTT={out['mape_rtt_pct']} %")
        time.sleep(5)
    json.dump(real, open(os.path.join(OUT, "validation_reelle.json"), "w"), indent=1)
