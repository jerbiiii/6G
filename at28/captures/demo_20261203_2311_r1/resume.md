# AT28 demonstration integree 2026-12-03T23:20:45Z

| Slice (SLA ms) | A nominal p95 | B crise statique p95 | C crise optimisee p95 | D incident p95 |
|---|---|---|---|---|
| eMBB (20) | 136.0 KO (23.11 Mb/s) | 133.0 KO (23.11 Mb/s) | 690.0 KO (4.81 Mb/s) | 681.0 KO (4.66 Mb/s) |
| URLLC (5) | 0.47 OK (2.0 Mb/s) | 0.51 OK (2.0 Mb/s) | 0.49 OK (2.0 Mb/s) | 0.47 OK (2.0 Mb/s) |
| mMTC (100) | 0.51 OK (0.5 Mb/s) | 0.59 OK (0.5 Mb/s) | 0.49 OK (0.5 Mb/s) | 0.57 OK (0.5 Mb/s) |
| V2X (10) | 0.38 OK (4.0 Mb/s) | 386.0 KO (7.46 Mb/s) | 1.42 OK (20.0 Mb/s) | 1.33 OK (20.0 Mb/s) |
| HMTC (15) | 0.51 OK (3.0 Mb/s) | 0.57 OK (3.0 Mb/s) | 0.46 OK (3.0 Mb/s) | 0.49 OK (3.0 Mb/s) |
| HDLLC (10) | 0.63 OK (10.0 Mb/s) | 1.13 OK (15.0 Mb/s) | 1.05 OK (15.0 Mb/s) | 0.98 OK (15.0 Mb/s) |
| XR (15) | 1.08 OK (15.0 Mb/s) | 141.0 KO (20.52 Mb/s) | 155.0 KO (18.66 Mb/s) | 155.0 KO (18.66 Mb/s) |
| ISAC (8) | 0.42 OK (3.0 Mb/s) | 385.0 KO (7.46 Mb/s) | 0.84 OK (8.0 Mb/s) | 0.84 OK (8.0 Mb/s) |
| **SLA tenus** | 7/8 | 4/8 | 6/8 | 6/8 |

Decision : demande {'eMBB': 200, 'URLLC': 2.05, 'mMTC': 0.51, 'V2X': 20.47, 'HMTC': 3.07, 'HDLLC': 15.35, 'XR': 30.71, 'ISAC': 8.19} ; violations predites par le jumeau en statique : ['eMBB', 'V2X', 'XR', 'ISAC']
Allocation (exact) : {'eMBB': 5.0, 'URLLC': 5.0, 'mMTC': 5.0, 'V2X': 25.0, 'HMTC': 5.0, 'HDLLC': 25.0, 'XR': 20.0, 'ISAC': 10.0} ; utilite exact=35.3399 glouton marginal=35.3399 ; temps de decision 11.85 s
QAOA p=1 : {'best': {'alloc_mbps': {'eMBB': 5.0, 'URLLC': 5.0, 'mMTC': 10.0, 'V2X': 25.0, 'HMTC': 5.0, 'HDLLC': 25.0, 'XR': 5.0, 'ISAC': 10.0}, 'used_mbps': 90.0, 'utility': 34.3631, 'feasible': True}, 'time_s': 10.1, 'ratio': 0.9724}
Incident : detection +1.89 s, limiteur +2.04 s, compteurs {'n4_acl': 0, 'n3_acl': 0, 'policer_mMTC': 6874}
