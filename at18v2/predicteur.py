#!/usr/bin/env python3
"""AT18 v2 : prediction de la cellule suivante et de l'instant d'entree, sur trajectoires SYNTHETIQUES bruitees.
Geometrie : route selon x ; cellule A pour x < 0. Apres la frontiere x = 0 : cellule B si y < 15 m, cellule C sinon.
Une partie des vehicules (P_SORTIE) prend une bretelle qui commence entre 150 et 60 m avant la frontiere
(vitesse laterale 4 m/s) : ils entrent dans C. Position GPS echantillonnee a 1 Hz, bruit gaussien sigma = 3 m.
Predicteurs (a l'instant t, a partir des positions mesurees jusqu'a t) :
  regression : vitesse par moindres carres sur les K = 5 dernieres positions -> instant de franchissement et y predit
               a la frontiere -> cellule (B ou C) ;
  naif       : vitesse par difference des 2 dernieres positions, meme regle ;
  majoritaire: cellule la plus frequente (B), instant par la methode naive.
Usage : predicteur.py eval <dossier> [convois=200]   -> exactitude et erreur d'instant par anticipation reelle."""
import json, math, os, random, statistics as st, sys

P_SORTIE, SIGMA, K, Y_C = 0.25, 3.0, 5, 15.0

def convoi(seed, n=24, t_min=12.0, t_max=24.0):
    """Vehicules : vitesse, instant reel de franchissement, cellule reelle, positions bruitees a 1 Hz (t = 0..60)."""
    rng = random.Random(seed)
    V = []
    for i in range(n):
        v = rng.uniform(15, 30)
        tc = rng.uniform(t_min, t_max)                     # instant reel de franchissement de x = 0
        sortie = rng.random() < P_SORTIE
        x_exit = -rng.uniform(60, 150)
        pos = []
        for t in range(0, 61):
            x = v * (t - tc)
            y = 4.0 * max(0.0, (x - x_exit) / v) if sortie else 0.0
            pos.append((x + rng.gauss(0, SIGMA), y + rng.gauss(0, SIGMA)))
        y_front = 4.0 * max(0.0, -x_exit / v) if sortie else 0.0
        V.append({"id": i, "v": v, "tc": tc, "cell": "C" if y_front >= Y_C else "B", "pos": pos})
    return V

def fit(ts, xs):
    n = len(ts); mt = sum(ts) / n; mx = sum(xs) / n
    den = sum((t - mt) ** 2 for t in ts) or 1e-9
    b = sum((t - mt) * (x - mx) for t, x in zip(ts, xs)) / den
    return mx - b * mt, b                                  # x(t) = a + b t

def predire(veh, t, methode="regression"):
    """(instant predit de franchissement, cellule predite) a l'instant entier t ; None si deja franchi (observe)."""
    obs = veh["pos"][: t + 1]
    if obs[-1][0] >= 0:
        return None
    if methode == "regression" and len(obs) >= 2:
        k = min(K, len(obs)); ts = list(range(t - k + 1, t + 1))
        ax, bx = fit(ts, [p[0] for p in obs[-k:]]); ay, by = fit(ts, [p[1] for p in obs[-k:]])
    else:
        if len(obs) < 2:
            return None
        (x0, y0), (x1, y1) = obs[-2], obs[-1]
        bx, by = x1 - x0, y1 - y0
        ax, ay = x1 - bx * t, y1 - by * t
    if bx <= 0.5:
        return None
    tc = -ax / bx
    cell = "B" if methode == "majoritaire" else ("C" if ay + by * tc >= Y_C else "B")
    return tc, cell

def charge_annoncee(V, t, H, methode="regression"):
    """Nombre de vehicules attendus dans la cellule B a t + H selon le predicteur (observes + predits)."""
    n = 0
    for veh in V:
        obs_x = veh["pos"][t][0]
        if obs_x >= 0:                                     # deja entre : on observe sa cellule (y mesure)
            n += veh["pos"][t][1] < Y_C
            continue
        p = predire(veh, t, methode)
        if p and p[0] <= t + H and p[1] == "B":
            n += 1
    return n

def charge_reelle(V, t):
    return sum(1 for veh in V if veh["tc"] <= t and veh["cell"] == "B")

def evaluer(out, n_convois=200):
    os.makedirs(out, exist_ok=True)
    bins = [(0, 2), (2, 4), (4, 6), (6, 10)]
    res = {}
    for m in ("regression", "naif", "majoritaire"):
        acc = {b: [] for b in bins}; err = {b: [] for b in bins}
        for s in range(n_convois):
            for veh in convoi(1000 + s):
                for t in range(0, 61):
                    lead = veh["tc"] - t
                    b = next((b for b in bins if b[0] < lead <= b[1]), None)
                    if b is None:
                        continue
                    p = predire(veh, t, m)
                    if p is None:
                        continue
                    acc[b].append(p[1] == veh["cell"]); err[b].append(abs(p[0] - veh["tc"]))
        res[m] = {f"{b[0]}-{b[1]} s": {"exactitude_pct": round(100 * sum(acc[b]) / len(acc[b]), 2),
                                        "erreur_instant_med_s": round(st.median(err[b]), 3),
                                        "erreur_instant_p95_s": round(sorted(err[b])[int(0.95 * len(err[b]))], 3),
                                        "n": len(acc[b])} for b in bins}
    # erreur de la charge annoncee a H = 3 s (en vehicules) sur les convois
    e = {m: [] for m in ("regression", "naif", "majoritaire")}
    for s in range(n_convois):
        V = convoi(1000 + s)
        for t in range(0, 50):
            vraie = charge_reelle(V, t + 3)
            for m in e:
                e[m].append(charge_annoncee(V, t, 3, m) - vraie)
    res["charge_H3"] = {m: {"biais_veh": round(st.mean(v), 3), "erreur_abs_moy_veh": round(st.mean(map(abs, v)), 3)} for m, v in e.items()}
    json.dump(res, open(os.path.join(out, "evaluation.json"), "w"), indent=1)
    L = [f"# AT18 v2 : evaluation du predicteur ({n_convois} convois x 24 vehicules, trajectoires synthetiques)", "",
         "| Anticipation reelle | " + " | ".join(f"{m} : exactitude % / erreur instant med / p95 (s)" for m in ("regression", "naif", "majoritaire")) + " |",
         "|---|---|---|---|"]
    for b in bins:
        k = f"{b[0]}-{b[1]} s"
        L.append(f"| {k} | " + " | ".join(f"{res[m][k]['exactitude_pct']} / {res[m][k]['erreur_instant_med_s']} / {res[m][k]['erreur_instant_p95_s']}" for m in ("regression", "naif", "majoritaire")) + " |")
    L += ["", "Charge annoncee a H = 3 s dans la cellule B (vehicules) : " + " ; ".join(
        f"{m} biais {v['biais_veh']}, erreur abs. moy. {v['erreur_abs_moy_veh']}" for m, v in res["charge_H3"].items())]
    open(os.path.join(out, "evaluation.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "eval":
        evaluer(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 200)
    else:
        print(__doc__)
