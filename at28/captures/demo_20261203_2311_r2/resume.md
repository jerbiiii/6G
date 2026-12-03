# AT28 demonstration integree 2026-12-03T23:22:53Z

| Slice (SLA ms) | A nominal p95 | B crise statique p95 | C crise optimisee p95 | D incident p95 |
|---|---|---|---|---|
| eMBB (20) | 136.0 KO (23.11 Mb/s) | 135.0 KO (23.11 Mb/s) | 676.0 KO (4.62 Mb/s) | 676.0 KO (4.64 Mb/s) |
| URLLC (5) | 0.45 OK (2.0 Mb/s) | 0.44 OK (2.0 Mb/s) | 0.44 OK (2.0 Mb/s) | 0.46 OK (2.0 Mb/s) |
| mMTC (100) | 0.49 OK (0.5 Mb/s) | 0.5 OK (0.5 Mb/s) | 0.67 OK (0.5 Mb/s) | 0.57 OK (0.5 Mb/s) |
| V2X (10) | 0.42 OK (4.0 Mb/s) | 386.0 KO (7.46 Mb/s) | 1.45 OK (20.0 Mb/s) | 1.37 OK (20.0 Mb/s) |
| HMTC (15) | 0.5 OK (3.0 Mb/s) | 0.51 OK (3.0 Mb/s) | 0.59 OK (3.0 Mb/s) | 0.49 OK (3.0 Mb/s) |
| HDLLC (10) | 0.61 OK (10.0 Mb/s) | 1.34 OK (15.0 Mb/s) | 1.06 OK (15.0 Mb/s) | 0.91 OK (15.0 Mb/s) |
| XR (15) | 1.06 OK (15.0 Mb/s) | 141.0 KO (20.52 Mb/s) | 155.0 KO (18.66 Mb/s) | 155.0 KO (18.66 Mb/s) |
| ISAC (8) | 0.52 OK (3.0 Mb/s) | 386.0 KO (7.46 Mb/s) | 0.87 OK (8.0 Mb/s) | 0.96 OK (8.0 Mb/s) |
| **SLA tenus** | 7/8 | 4/8 | 6/8 | 6/8 |

Decision : demande {'eMBB': 200, 'URLLC': 2.05, 'mMTC': 0.52, 'V2X': 20.47, 'HMTC': 3.07, 'HDLLC': 15.35, 'XR': 30.7, 'ISAC': 8.19} ; violations predites par le jumeau en statique : ['eMBB', 'V2X', 'XR', 'ISAC']
Allocation (exact) : {'eMBB': 5.0, 'URLLC': 5.0, 'mMTC': 5.0, 'V2X': 25.0, 'HMTC': 5.0, 'HDLLC': 25.0, 'XR': 20.0, 'ISAC': 10.0} ; utilite exact=35.3403 glouton marginal=35.3403 ; temps de decision 0.18 s
QAOA : non lance
Incident : detection +4.16 s, limiteur +5.04 s, compteurs {'n4_acl': 0, 'n3_acl': 0, 'policer_mMTC': 5949}
