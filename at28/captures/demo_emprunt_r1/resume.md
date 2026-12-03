# AT28 demonstration integree 2026-12-03T23:25:16Z (phase C : garanties QUBO + emprunt ceil=C)

| Slice (SLA ms) | A nominal p95 | B crise statique p95 | C crise optimisee p95 | D incident p95 |
|---|---|---|---|---|
| eMBB (20) | 136.0 KO (23.11 Mb/s) | 135.0 KO (23.11 Mb/s) | 217.0 KO (14.61 Mb/s) | 209.0 KO (14.58 Mb/s) |
| URLLC (5) | 0.41 OK (2.0 Mb/s) | 0.51 OK (2.0 Mb/s) | 0.64 OK (2.0 Mb/s) | 0.61 OK (2.0 Mb/s) |
| mMTC (100) | 0.49 OK (0.5 Mb/s) | 0.49 OK (0.5 Mb/s) | 0.69 OK (0.5 Mb/s) | 0.49 OK (0.5 Mb/s) |
| V2X (10) | 0.47 OK (4.0 Mb/s) | 386.0 KO (7.46 Mb/s) | 0.81 OK (20.0 Mb/s) | 0.66 OK (20.0 Mb/s) |
| HMTC (15) | 0.58 OK (3.0 Mb/s) | 0.57 OK (3.0 Mb/s) | 0.63 OK (3.0 Mb/s) | 0.65 OK (3.0 Mb/s) |
| HDLLC (10) | 0.69 OK (10.0 Mb/s) | 1.17 OK (15.0 Mb/s) | 0.73 OK (15.0 Mb/s) | 0.75 OK (15.0 Mb/s) |
| XR (15) | 1.15 OK (15.0 Mb/s) | 141.0 KO (20.52 Mb/s) | 1.64 OK (30.0 Mb/s) | 1.92 OK (30.0 Mb/s) |
| ISAC (8) | 0.39 OK (3.0 Mb/s) | 385.0 KO (7.46 Mb/s) | 0.51 OK (8.0 Mb/s) | 0.56 OK (8.0 Mb/s) |
| **SLA tenus** | 7/8 | 4/8 | 7/8 | 7/8 |

Decision : demande {'eMBB': 200, 'URLLC': 2.05, 'mMTC': 0.51, 'V2X': 20.47, 'HMTC': 3.07, 'HDLLC': 15.36, 'XR': 30.7, 'ISAC': 8.19} ; violations predites par le jumeau en statique : ['eMBB', 'V2X', 'XR', 'ISAC']
Allocation (exact) : {'eMBB': 5.0, 'URLLC': 5.0, 'mMTC': 5.0, 'V2X': 25.0, 'HMTC': 5.0, 'HDLLC': 25.0, 'XR': 20.0, 'ISAC': 10.0} ; utilite exact=35.3403 glouton marginal=35.3403 ; temps de decision 0.19 s
QAOA : non lance
Incident : detection +1.58 s, limiteur +2.05 s, compteurs {'n4_acl': 0, 'n3_acl': 0, 'policer_mMTC': 6872}
