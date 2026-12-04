| Phase | statique : SLA tenus (par execution) | reactif : SLA tenus (par execution) | mapek : SLA tenus (par execution) |
|---|---|---|---|
| nominal | 7/7/7 | 7/7/7 | 7/7/7 |
| crise | 4/4/4 | 7/7/7 | 7/7/7 |
| retour | 7/7/7 | 7/7/7 | 7/7/7 |

| Slice (SLA), crise | statique : p95 median ms (par execution) | reactif : p95 median ms (par execution) | mapek : p95 median ms (par execution) |
|---|---|---|---|
| eMBB (20 ms) | 135.0 / 135.0 / 134.0 | 216.0 / 214.0 / 213.0 | 212.0 / 214.0 / 212.0 |
| URLLC (5 ms) | 0.61 / 0.55 / 0.48 | 0.55 / 0.56 / 0.6 | 0.57 / 0.61 / 0.62 |
| mMTC (100 ms) | 0.47 / 0.65 / 0.49 | 0.77 / 0.71 / 0.77 | 0.64 / 0.66 / 0.74 |
| V2X (10 ms) | 386.0 / 386.0 / 386.0 | 0.6 / 0.58 / 0.59 | 0.8 / 0.6 / 0.67 |
| HMTC (15 ms) | 0.5 / 0.6 / 0.47 | 0.57 / 0.53 / 0.61 | 0.71 / 0.51 / 0.65 |
| HDLLC (10 ms) | 1.22 / 1.14 / 1.3 | 0.64 / 0.55 / 0.6 | 0.6 / 0.54 / 0.63 |
| XR (15 ms) | 141.0 / 141.0 / 140.0 | 1.01 / 1.02 / 0.84 | 3.38 / 3.52 / 3.31 |
| ISAC (8 ms) | 385.0 / 386.0 / 385.0 | 0.62 / 0.57 / 0.61 | 0.6 / 0.55 / 0.52 |

MAPE-K par execution : {"cycles": 45, "cycle_ms_med": 31.0, "cycle_ms_max": 56.2, "actions_appliquees": 32, "plans_rejetes": 12, "erreurs": 0} ; {"cycles": 45, "cycle_ms_med": 30.3, "cycle_ms_max": 50.8, "actions_appliquees": 32, "plans_rejetes": 12, "erreurs": 0} ; {"cycles": 45, "cycle_ms_med": 30.5, "cycle_ms_max": 52.7, "actions_appliquees": 33, "plans_rejetes": 11, "erreurs": 0}
