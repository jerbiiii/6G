# AT28 v2 : synthese des executions

| Phase | demo_20261205_1354_integre_r1 (integre) | demo_20261205_1358_integre_r2 (integre) | demo_20261205_1401_base_r1 (base) | demo_20261205_1405_base_r2 (base) |
|---|---|---|---|---|
| 1_nominal : SLA tenus /8 | 7 | 7 | 7 | 7 |
| 2_convoi : SLA tenus /8 | 7 | 7 | 5 | 5 |
| 3_crise : SLA tenus /8 | 7 | 7 | 4 | 4 |
| 4_incident_securite : SLA tenus /8 | 7 | 7 | 4 | 4 |
| 5_satellite_LEO : SLA tenus /8 | 1 | 1 | 1 | 1 |
| 6_mobilite : SLA tenus /8 | 7 | 7 | 5 | 5 |
| 7_retour : SLA tenus /8 | 7 | 7 | 5 | 5 |
| 3_crise V2X p95 med (ms) / % hors SLA | 0.52 / 0.0 | 0.64 / 0.0 | 375.0 / 100.0 | 375.0 / 100.0 |
| 3_crise XR p95 med (ms) / % hors SLA | 3.9 / 29.6 | 3.54 / 22.2 | 141.0 / 100.0 | 141.0 / 100.0 |
| 3_crise ISAC p95 med (ms) / % hors SLA | 0.47 / 0.0 | 0.55 / 0.0 | 385.0 / 100.0 | 386.0 / 100.0 |
| 3_crise HDLLC p95 med (ms) / % hors SLA | 0.67 / 0.0 | 0.59 / 0.0 | 1.31 / 0.0 | 1.11 / 0.0 |
| 3_crise URLLC p95 med (ms) / % hors SLA | 0.48 / 0.0 | 0.5 / 0.0 | 0.44 / 0.0 | 0.45 / 0.0 |
| 3_crise mMTC p95 med (ms) / % hors SLA | 0.57 / 0.0 | 0.57 / 0.0 | 0.53 / 0.0 | 0.6 / 0.0 |
| 4_incident_securite V2X p95 med (ms) / % hors SLA | 0.54 / 0.0 | 0.63 / 0.0 | 375.0 / 100.0 | 375.0 / 100.0 |
| 4_incident_securite XR p95 med (ms) / % hors SLA | 3.32 / 0.0 | 3.28 / 0.0 | 141.0 / 100.0 | 141.0 / 100.0 |
| 4_incident_securite ISAC p95 med (ms) / % hors SLA | 0.55 / 0.0 | 0.55 / 0.0 | 385.0 / 100.0 | 386.0 / 100.0 |
| 4_incident_securite HDLLC p95 med (ms) / % hors SLA | 0.52 / 0.0 | 0.49 / 0.0 | 1.27 / 0.0 | 1.15 / 0.0 |
| 4_incident_securite URLLC p95 med (ms) / % hors SLA | 0.48 / 0.0 | 0.5 / 0.0 | 0.5 / 0.0 | 0.49 / 0.0 |
| 4_incident_securite mMTC p95 med (ms) / % hors SLA | 0.52 / 0.0 | 0.58 / 0.0 | 0.44 / 0.0 | 0.55 / 0.0 |

| V2X V2N2V une voie (sonde 50 Hz) | demo_20261205_1354_integre_r1 | demo_20261205_1358_integre_r2 | demo_20261205_1401_base_r1 | demo_20261205_1405_base_r2 |
|---|---|---|---|---|
| 1_nominal : p50 / p95 / max (ms), livres % | 0.514 / 0.994 / 2.488, 100.0 | 0.519 / 0.998 / 2.507, 100.0 | 0.474 / 0.94 / 2.329, 100.0 | 0.469 / 0.831 / 2.103, 100.0 |
| 2_convoi : p50 / p95 / max (ms), livres % | 0.511 / 0.973 / 2.931, 100.0 | 0.532 / 1.005 / 3.043, 100.0 | 371.382 / 375.055 / 377.71, 78.8 | 371.85 / 375.623 / 377.176, 76.88 |
| 3_crise : p50 / p95 / max (ms), livres % | 0.511 / 1.017 / 2.586, 100.0 | 0.515 / 1.04 / 2.716, 100.0 | 372.931 / 375.748 / 379.086, 68.87 | 372.927 / 375.602 / 377.177, 70.73 |
| 4_incident_securite : p50 / p95 / max (ms), livres % | 0.515 / 1.022 / 2.624, 100.0 | 0.525 / 1.102 / 4.689, 100.0 | 372.887 / 375.621 / 377.125, 68.24 | 373.15 / 376.12 / 378.881, 68.8 |
| 5_satellite_LEO : p50 / p95 / max (ms), livres % | 26.512 / 28.365 / 29.239, 100.0 | 26.582 / 28.42 / 29.187, 100.0 | 398.381 / 402.231 / 405.842, 72.56 | 398.741 / 402.482 / 405.876, 69.68 |
| 6_mobilite : p50 / p95 / max (ms), livres % | 0.515 / 1.115 / 25.11, 100.0 | 0.516 / 1.107 / 27.815, 100.0 | 371.491 / 375.411 / 396.96, 67.51 | 371.529 / 375.489 / 397.27, 67.87 |
| 7_retour : p50 / p95 / max (ms), livres % | 0.512 / 1.0 / 1.853, 100.0 | 0.512 / 0.992 / 2.24, 100.0 | 373.294 / 375.471 / 376.388, 68.4 | 372.734 / 375.328 / 377.666, 68.6 |

- **demo_20261205_1354_integre_r1** : MAPE-K {"cycles": 90, "cycle_ms_med": 28.4, "actions": 64, "rejets_jumeau": 25} ; QUBO {"utilite_exact": 36.264, "utilite_glouton": 36.264, "ratio": 1.0} ; alerte 2.29 s ; limiteur 3.02 s ; mobilite [{"de": "0x20", "vers": "0x10", "changement_cellule_s": 4.03, "interruption_ping_s": 3.987, "adresse_avant": "10.48.0.7", "adresse_apres": "10.48.0.7"}, {"de": "0x10", "vers": "0x20", "changement_cellule_s": 4.49, "interruption_ping_s": 4.369, "adresse_avant": "10.48.0.7", "adresse_apres": "10.48.0.7"}]
- **demo_20261205_1358_integre_r2** : MAPE-K {"cycles": 90, "cycle_ms_med": 29.0, "actions": 64, "rejets_jumeau": 25} ; QUBO {"utilite_exact": 36.258, "utilite_glouton": 36.258, "ratio": 1.0} ; alerte 4.29 s ; limiteur 5.02 s ; mobilite [{"de": "0x20", "vers": "0x10", "changement_cellule_s": 4.06, "interruption_ping_s": 4.002, "adresse_avant": "10.48.0.8", "adresse_apres": "10.48.0.8"}, {"de": "0x10", "vers": "0x20", "changement_cellule_s": 4.5, "interruption_ping_s": 4.365, "adresse_avant": "10.48.0.8", "adresse_apres": "10.48.0.8"}]
- **demo_20261205_1401_base_r1** : MAPE-K null ; QUBO None ; alerte 2.34 s ; limiteur aucun (mode base) s ; mobilite [{"de": "0x20", "vers": "0x10", "changement_cellule_s": 4.22, "interruption_ping_s": 4.4, "adresse_avant": "10.48.0.9", "adresse_apres": "10.48.0.9"}, {"de": "0x10", "vers": "0x20", "changement_cellule_s": 4.35, "interruption_ping_s": 4.563, "adresse_avant": "10.48.0.9", "adresse_apres": "10.48.0.9"}]
- **demo_20261205_1405_base_r2** : MAPE-K null ; QUBO None ; alerte 2.36 s ; limiteur aucun (mode base) s ; mobilite [{"de": "0x20", "vers": "0x10", "changement_cellule_s": 4.24, "interruption_ping_s": 4.404, "adresse_avant": "10.48.0.10", "adresse_apres": "10.48.0.10"}, {"de": "0x10", "vers": "0x20", "changement_cellule_s": 4.45, "interruption_ping_s": 4.613, "adresse_avant": "10.48.0.10", "adresse_apres": "10.48.0.10"}]
