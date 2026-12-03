#!/usr/bin/env python3
"""AT22 v2 : allocation de la cellule 6G entre 8 slices formulee en QUBO (variables binaires, contrainte de
budget ENCODEE dans le QUBO par variables d'ecart, contrairement a la v1 ou elle n'etait verifiee qu'apres coup).

Variables : par slice i, niveau b_i in {0,1,2,3} code sur 2 bits (x_i0 + 2 x_i1) -> debit
            bw_i = lo_i + st_i * b_i  (unites de BLOCK Mbit/s) ; 8 slices -> 16 qubits.
            Ecart s = sum_k 2^k y_k (NS bits) pour transformer  sum bw_i <= C  en egalite.
Objectif (a minimiser) : E(x,y) = - sum_i U_i(b_i) + P * (sum_i bw_i + s - C)^2
  U_i(b) = w_i * u_i(bw) ou u_i provient du JUMEAU NUMERIQUE (AT20 v2) : 1 si la latence predite par le modele
  de file pour la demande d_i et l'allocation bw respecte le SLA, sinon satisfaction partielle min(1, bw/d_i)*0.5.
  w_i = poids de priorite (prio 1 -> 8 ... prio 8 -> 1).
  Toute fonction de 2 bits est exactement quadratique : U(b) = a + c0 x0 + c1 x1 + c01 x0 x1 -> QUBO exact.
"""
import itertools, json, os, sys, math
import numpy as np

BLOCK = 5.0   # Mbit/s par unite

def load_inputs(demand=None, capacity=None, utility_fn=None):
    import yaml
    cat = yaml.safe_load(open(os.environ.get("SLICES", "/etc/6g/slices.yaml")))
    sl = cat["slices"]
    C = int(round((capacity or cat["capacity_mbps"]) / BLOCK))
    d = demand or {s["name"]: float(s["rate_mbps"]) for s in sl}
    prob = {"names": [s["name"] for s in sl], "C": C, "slices": []}
    for s in sl:
        dem = max(0.5, d.get(s["name"], 0.0))
        # niveau 0 = 1 bloc (service minimal garanti a toute slice active) ; niveau 3 ~ demande, plafonnee a C/2
        lo = 1
        st = max(1, int(math.ceil(min(dem, C * BLOCK / 2) / (3 * BLOCK))))
        levels = [lo + st * b for b in range(4)]
        w = 9 - min(8, s["prio"])
        if utility_fn:
            u = [utility_fn(s["name"], lv * BLOCK, dem) for lv in levels]
        else:
            u = [1.0 if lv * BLOCK >= dem else 0.5 * lv * BLOCK / dem for lv in levels]
        prob["slices"].append({"name": s["name"], "demand": dem, "lo": lo, "st": st, "levels_mbps": [l * BLOCK for l in levels],
                               "w": w, "u": [round(x, 4) for x in u]})
    return prob

def build_qubo(prob, penalty=None):
    S = prob["slices"]
    n_x = 2 * len(S)
    slack_max = max(0, prob["C"] - sum(s["lo"] for s in S))
    NS = max(1, int(math.ceil(math.log2(slack_max + 1))))
    n = n_x + NS
    wmax = max(s["w"] for s in S)
    P = penalty or 2.0 * wmax          # penalite > gain maximal d'une unite de debit
    Q = np.zeros((n, n))
    const = 0.0
    # -U_i(b) = -(a + c0 x0 + c1 x1 + c01 x0 x1)
    for i, s in enumerate(S):
        U = [s["w"] * u for u in s["u"]]            # b = x0 + 2 x1 -> U[0]=f(0,0) U[1]=f(1,0) U[2]=f(0,1) U[3]=f(1,1)
        a, c0, c1 = U[0], U[1] - U[0], U[2] - U[0]
        c01 = U[3] - U[1] - U[2] + U[0]
        x0, x1 = 2 * i, 2 * i + 1
        const -= a
        Q[x0, x0] -= c0
        Q[x1, x1] -= c1
        Q[x0, x1] -= c01
    # P (sum lo_i + sum st_i (x0 + 2 x1) + sum 2^k y_k - C)^2 = P (K + sum_j a_j z_j)^2
    K = sum(s["lo"] for s in S) - prob["C"]
    coef = {}
    for i, s in enumerate(S):
        coef[2 * i] = s["st"]
        coef[2 * i + 1] = 2 * s["st"]
    for k in range(NS):
        coef[n_x + k] = 2 ** k
    const += P * K * K
    for j, aj in coef.items():
        Q[j, j] += P * (aj * aj + 2 * K * aj)          # z^2 = z
    js = sorted(coef)
    for p_, j in enumerate(js):
        for l in js[p_ + 1:]:
            Q[j, l] += 2 * P * coef[j] * coef[l]
    return {"Q": Q, "const": const, "n": n, "n_x": n_x, "NS": NS, "P": P}

def energies_all(qb):
    """Energie E(z) pour les 2^n etats (vecteur), bit j de l'indice = variable j (petit-boutiste)."""
    n, Q = qb["n"], qb["Q"]
    idx = np.arange(2 ** n, dtype=np.int64)
    Z = ((idx[:, None] >> np.arange(n)) & 1).astype(np.float32)
    E = np.full(2 ** n, qb["const"], dtype=np.float64)
    E += Z @ np.diag(Q).astype(np.float32)
    iu = np.triu_indices(n, 1)
    for j, l in zip(*iu):
        if Q[j, l] != 0.0:
            E += Q[j, l] * (Z[:, j] * Z[:, l])
    return E

def decode(prob, bits):
    alloc, used, util = {}, 0.0, 0.0
    for i, s in enumerate(prob["slices"]):
        b = bits[2 * i] + 2 * bits[2 * i + 1]
        alloc[s["name"]] = s["levels_mbps"][b]
        used += s["levels_mbps"][b]
        util += s["w"] * s["u"][b]
    return {"alloc_mbps": alloc, "used_mbps": used, "utility": round(util, 4),
            "feasible": used <= prob["C"] * BLOCK + 1e-9}

def exact(prob):
    """Optimum exact par enumeration des 4^8 = 65 536 allocations (verite terrain)."""
    S, best = prob["slices"], None
    for bs in itertools.product(range(4), repeat=len(S)):
        used = sum(s["lo"] + s["st"] * b for s, b in zip(S, bs))
        if used > prob["C"]:
            continue
        u = sum(s["w"] * s["u"][b] for s, b in zip(S, bs))
        if best is None or u > best[0] + 1e-12:
            best = (u, bs)
    bits = []
    for b in best[1]:
        bits += [b & 1, b >> 1]
    return decode(prob, bits), bits

def greedy(prob):
    """Glouton par priorite : niveau maximal possible pour chaque slice, dans l'ordre des poids."""
    S = prob["slices"]
    order = sorted(range(len(S)), key=lambda i: -S[i]["w"])
    b = [0] * len(S)
    used = sum(s["lo"] for s in S)
    for i in order:
        for lv in (3, 2, 1):
            extra = S[i]["st"] * lv
            if used + extra <= prob["C"]:
                b[i], used = lv, used + extra
                break
    bits = []
    for x in b:
        bits += [x & 1, x >> 1]
    return decode(prob, bits), bits

def greedy_marginal(prob):
    """Glouton par utilite marginale ponderee par bloc : a chaque pas, monter d'un niveau la slice dont
    (gain d'utilite / blocs consommes) est maximal, tant que le budget le permet (reference classique plus forte)."""
    S = prob["slices"]
    b = [0] * len(S)
    used = sum(s["lo"] for s in S)
    while True:
        best = None
        for i, s in enumerate(S):
            for lv in range(b[i] + 1, 4):         # regarder aussi 2 niveaux plus haut (utilite en escalier)
                cost = s["st"] * (lv - b[i])
                if used + cost > prob["C"]:
                    break
                g = s["w"] * (s["u"][lv] - s["u"][b[i]]) / cost
                if g > 1e-12 and (best is None or g > best[0]):
                    best = (g, i, lv, cost)
        if best is None:
            break
        _, i, lv, cost = best
        b[i], used = lv, used + cost
    bits = []
    for x in b:
        bits += [x & 1, x >> 1]
    return decode(prob, bits), bits

def random_sampling(prob, shots=2048, seed=1):
    """Reference « meme budget de tirages que le QAOA » : meilleure solution faisable parmi des tirages uniformes."""
    rng = np.random.default_rng(seed)
    best = None
    for _ in range(shots):
        bits = rng.integers(0, 2, 2 * len(prob["slices"])).tolist()
        d = decode(prob, bits)
        if d["feasible"] and (best is None or d["utility"] > best["utility"]):
            best = d
    return best

def simulated_annealing(qb, prob, sweeps=40000, runs=20, seed=1):
    rng = np.random.default_rng(seed)
    Q = qb["Q"] + qb["Q"].T - np.diag(np.diag(qb["Q"]))   # symetrique (diagonale simple)
    n = qb["n"]
    best = None
    for r in range(runs):
        z = rng.integers(0, 2, n).astype(float)
        E = z @ np.triu(qb["Q"]) @ z + qb["const"]
        for t in range(sweeps):
            T = 5.0 * (0.002 / 5.0) ** (t / sweeps)
            j = rng.integers(n)
            dz = 1 - 2 * z[j]
            dE = dz * (Q[j, j] + (Q[j] @ z - Q[j, j] * z[j]))
            if dE < 0 or rng.random() < math.exp(-dE / T):
                z[j] += dz
                E += dE
        if best is None or E < best[0]:
            best = (E, z.astype(int).tolist())
    return decode(prob, best[1][:qb["n_x"]]), best[1], best[0]

if __name__ == "__main__":
    prob = load_inputs()
    qb = build_qubo(prob)
    print(json.dumps({k: v for k, v in prob.items() if k != "slices"}), f"qubits={qb['n']} (x={qb['n_x']}, ecart={qb['NS']}) P={qb['P']}")
    for s in prob["slices"]:
        print(s)
    ex, _ = exact(prob)
    print("exact", ex)
    print("glouton", greedy(prob)[0])
