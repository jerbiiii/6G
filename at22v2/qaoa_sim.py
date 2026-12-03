#!/usr/bin/env python3
"""AT22 v2 : simulateur QAOA a vecteur d'etat (NumPy, complex64), pour un QUBO donne par son vecteur d'energies.
|psi(g,b)> = prod_l  U_M(b_l) U_C(g_l) |+>^n ,  U_C = exp(-i g E/sigma) (diagonal), U_M = prod_q RX(2 b) .
Optimisation classique des 2p angles (COBYLA, plusieurs departs dont la rampe lineaire), echantillonnage de
tirs, probabilite de l'etat optimal et des etats faisables.  Simulation exacte sur ordinateur classique :
aucune affirmation d'avantage quantique n'est faite (voir livrable, limites)."""
import time
import numpy as np
from scipy.optimize import minimize

class QAOA:
    def __init__(self, energies, n):
        self.n = n
        self.E = energies.astype(np.float64)
        self.sigma = float(np.std(self.E)) or 1.0
        self.En = (self.E / self.sigma).astype(np.float32)
        self.evals = 0

    def state(self, gammas, betas):
        n = self.n
        psi = np.full(2 ** n, 1 / np.sqrt(2 ** n), dtype=np.complex64)
        for g, b in zip(gammas, betas):
            psi *= np.exp(-1j * g * self.En).astype(np.complex64)
            c, s = np.complex64(np.cos(b)), np.complex64(-1j * np.sin(b))
            for q in range(n):
                v = psi.reshape(-1, 2, 2 ** q)
                a0, a1 = v[:, 0, :].copy(), v[:, 1, :]
                v[:, 0, :] = c * a0 + s * a1
                v[:, 1, :] = s * a0 + c * a1
        return psi

    def expect(self, params):
        p = len(params) // 2
        psi = self.state(params[:p], params[p:])
        self.evals += 1
        return float(np.dot(np.abs(psi) ** 2, self.En))

    def optimize(self, p, starts=3, maxiter=120, seed=0):
        rng = np.random.default_rng(seed)
        inits = [np.concatenate([np.linspace(0.1, 0.8, p) * (1 if p > 1 else 0.5), np.linspace(0.8, 0.1, p) * 0.5])]
        inits += [rng.uniform(0, [np.pi] * p + [np.pi / 2] * p) for _ in range(starts - 1)]
        best, t0 = None, time.time()
        for x0 in inits:
            r = minimize(self.expect, x0, method="COBYLA", options={"maxiter": maxiter, "rhobeg": 0.3})
            if best is None or r.fun < best.fun:
                best = r
        return best, time.time() - t0

    def sample(self, params, shots=2048, seed=0):
        p = len(params) // 2
        pr = np.abs(self.state(params[:p], params[p:])) ** 2
        pr = pr / pr.sum()
        rng = np.random.default_rng(seed)
        return pr, rng.choice(len(pr), size=shots, p=pr)
