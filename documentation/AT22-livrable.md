# AT22 : optimisation quantique (QUBO/QAOA) de l'allocation des 8 slices (v2)

**Statut :** Terminé (preuve : `at22v2/captures/`)
**Date :** 2026-12-03/04 (v1 du 2026-11-22 : `AT22-livrable-v1.md`)
**Machine :** `6g` (calcul, simulation statevector NumPy) et réseau réel pour la validation (UPF `vmupf`, UE `vmran`)

> Le « quantique » est **simulé** : le vecteur d'état (2^20 amplitudes, complex64) est calculé exactement sur CPU. Aucun calculateur quantique n'a été utilisé.

---

## 1. Objectif

Reformuler l'allocation de la cellule 6G émulée (100 Mbit/s) entre les **8 slices réelles** de l'AT6-bis sous forme de QUBO, la résoudre par QAOA simulé, puis la comparer **honnêtement** à des solveurs classiques à budget égal. La meilleure allocation est ensuite appliquée sur le réseau réel et ses SLA sont mesurés.

Ce qui change par rapport à la v1 : 3 slices et 9 variables en v1, avec la contrainte de budget seulement **vérifiée après coup**. En v2 : 8 slices, 20 qubits, contrainte **encodée dans le QUBO** par variables d'écart, et utilité issue du jumeau numérique calibré (AT20).

## 2. Formulation (`at22v2/qubo_slices.py`)

- Niveau de chaque slice i : b_i ∈ {0,1,2,3}, codé sur 2 bits. Débit bw_i = (lo_i + st_i·b_i) × 5 Mbit/s, avec lo = 1 bloc (service minimal) et st_i choisi pour que le niveau 3 couvre la demande (plafonné à C/2). 8 slices × 2 = 16 qubits.
- Budget Σ bw_i ≤ C transformé en égalité avec un écart s = Σ 2^k y_k : 4 qubits. **Total : 20 qubits.**
- Énergie : E = −Σ w_i·u_i(b_i) + P·(Σ bw_i + s − C)², avec w_i = 9 − priorité (URLLC 8 … mMTC 1) et P = 2·w_max = 16. Une fonction de 2 bits est exactement quadratique, donc le QUBO est exact.
- Utilité u_i(bw) : **modèle calibré du jumeau** (AT20, calibration lue en direct sur `/api/state`). u = 1 si la latence prédite respecte le SLA et que bw couvre la demande, sinon 0,5·min(1, bw/d).
- Vérification : l'état fondamental du QUBO (2^20 énergies calculées en 1,7 s) donne **la même utilité que l'optimum exact** par énumération des 4^8 allocations, dans les 5 exécutions.

## 3. Protocole

- Scénarios : **crise** (eMBB 200, XR 30, HDLLC 15, V2X 20, URLLC 2, ISAC 8, HMTC 3, mMTC 0,5 Mbit/s : charge de la campagne AT6-bis) et **nominal** (60/15/10/4/2/3/3/0,5).
- QAOA p = 1, 2, 3 : optimisation des angles par COBYLA (2 ou 3 départs, 100 itérations max), puis 2048 tirages.
- Références classiques : exact (énumération), glouton par priorité, **glouton par utilité marginale**, **2048 tirages uniformes** (même budget de tirages que le QAOA), recuit simulé (40 000 pas, 20 essais).
- Graines 1, 2, 3 (crise) et 1, 2 (nominal), soit 5 exécutions.
- P(optimum) = probabilité de mesurer **une** allocation d'utilité optimale. En scénario nominal il y a **77 optimums ex aequo**. Une première version ne comptait qu'une allocation et sous-estimait P(optimum) : elle est conservée dans `captures/v0_popt_une_allocation/`.

## 4. Résultats (mesurés, `captures/*/resultats.json`)

**Crise** (1 seul optimum, utilité 35,70) :

| Méthode | r1 | r2 | r3 | Temps |
|---|---|---|---|---|
| Exact (énumération 65 536) | 1,000 | 1,000 | 1,000 | 0,06 s |
| Glouton par priorité | 0,823 | 0,823 | 0,823 | < 1 ms |
| Glouton marginal | **1,000** | **1,000** | **1,000** | < 1 ms |
| Meilleur de 2048 tirages uniformes | 0,963 | 0,981 | 0,981 | — |
| Recuit simulé | 0,963 | 0,963 | 0,963 | 3,1 s |
| QAOA p=1, meilleur des 2048 tirages | 0,981 | 0,963 | 0,981 | 13 à 17 s |
| QAOA p=2 | 0,981 | 0,981 | 0,963 | 54 à 61 s |
| QAOA p=3 | 0,963 | 0,981 | 0,981 | 61 à 70 s |

(ratio = utilité trouvée / utilité optimale)

| Crise | P(optimum) | Amplification | P(faisable) |
|---|---|---|---|
| Uniforme (p=0) | 1,53e-5 | ×1 | 0,132 |
| QAOA p=1 | 3,31 à 3,33e-5 | ×2,2 | 0,66 |
| QAOA p=2 | 3,28 à 3,62e-5 | ×2,2 à 2,4 | 0,66 à 0,80 |
| QAOA p=3 | 3,05e-5 | ×2,0 | 0,80 |

**Nominal** (77 optimums, utilité 38,62) : le QAOA et les 2048 tirages uniformes atteignent tous deux 1,000. P(optimum) passe de 1,17e-3 à 1,78 à 1,88e-3 (×1,5 à 1,6), P(faisable) de 0,255 à 0,71 à 0,85. Glouton par priorité 0,901, recuit 0,935, glouton marginal 1,000.

## 5. Validation sur le réseau réel (scénario crise, graine 1)

Les allocations ont été appliquées à la cellule de l'UPF en partition stricte (`rate = ceil`), avec la charge de crise réelle pendant 30 s, mesurées par le jumeau (`captures/apply_crise_20261203_2311/validation_reelle.json`).

| Allocation | eMBB | URLLC | mMTC | V2X | HMTC | HDLLC | XR | ISAC | SLA tenus |
|---|---|---|---|---|---|---|---|---|---|
| Exact = glouton marginal (5/5/5/25/5/20/25/10) | 587 ms KO | 0,37 | 0,43 | 0,79 | 0,38 | 0,68 | 123 ms KO | 0,46 | **6/8** |
| QAOA p=1, meilleur tir (XR 15) | 586 KO | 0,36 | 0,39 | 0,90 | 0,36 | 0,66 | 205 KO | 0,47 | **6/8** |
| Glouton par priorité (HDLLC 5, XR 5) | 534 KO | 0,35 | 0,38 | 0,59 | 0,36 | 615 KO | 614 KO | 0,37 | **5/8** |

- Pour les 3 allocations, le jumeau avait prédit **correctement** quelles slices violeraient leur SLA : accord de décision de 100 %.
- L'optimum exact et la solution du QAOA tiennent le même nombre de SLA. Le QAOA donne moins de débit à XR (15 contre 25 Mbit/s), d'où 205 ms contre 123 ms pour XR, qui viole son SLA dans les deux cas.
- Limite du QUBO : la partition stricte par blocs de 5 Mbit/s **gaspille** la capacité non consommée (ex. HDLLC). L'AT28 compare cette variante à « garanties QUBO + emprunt HTB ».

## 6. Analyse

- **Le QAOA apprend la contrainte**, pas l'optimum : P(faisable) passe de 13 % à 80 % en crise, mais P(optimum) n'est multiplié que par 2 environ et **n'augmente pas avec p** (1 à 3). Avec 2048 tirages, le meilleur tir du QAOA n'est **pas meilleur** que 2048 tirages uniformes (0,963 à 0,981 dans les deux cas).
- Un **glouton par utilité marginale** trouve l'optimum en moins d'une milliseconde dans les 5 cas. L'exact par énumération prend 0,06 s. **Aucun avantage quantique** n'est observé sur ce problème, même en ignorant le coût de la simulation.
- Raisons probables, non démontrées ici : un paysage d'énergie dominé par la pénalité P (les états infaisables ont une énergie de l'ordre de P·K², ce qui écrase les écarts d'utilité de l'ordre de w), une profondeur p faible, et un optimiseur classique des angles limité à 100 itérations.
- Ce que ce résultat ne dit **pas** : rien sur du matériel quantique réel (bruit) ni sur des problèmes de plus grande taille. À 20 qubits, l'énumération classique reste triviale.

## 7. Limites

- Simulation exacte sans bruit. Un QPU réel ferait moins bien à p égal.
- Utilité discrète (4 niveaux par slice, blocs de 5 Mbit/s) et modèle de latence du jumeau (MAPE en régime établi d'environ 10 %, voir AT20).
- Le choix de la pénalité P = 2·w_max n'a pas été balayé.

## 8. Incidents

| Incident | Cause | Parade |
|---|---|---|
| v1 : contrainte de budget absente du QUBO | vérifiée seulement après coup | variables d'écart (4 qubits) |
| « État fondamental ≠ optimum » en nominal | 77 allocations ex aequo, comparaison par allocation | comparaison par utilité ; P(optimum) sur toutes les allocations optimales |
| Recuit simulé faible (0,82) au premier essai | 4000 pas pour 20 variables | 40 000 pas × 20 essais (0,935 à 0,963) |

## 9. Fichiers

`at22v2/qubo_slices.py`, `qaoa_sim.py`, `run_at22v2.py` (usage : `run_at22v2.py <dossier> --scenario crise|nominal --p 1,2,3 --seed N [--apply]`), `captures/{crise_r1..r3, nominal_r1..r2}/rapport.txt|resultats.json`
