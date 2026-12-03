# Synthese campagne campagne_20261204f_dynamique_v2
Executions : dynamic x3

### Phase nominal

| Slice (SLA) | dynamic : p95 ms / hors SLA % / recu Mbit/s |
|---|---|
| eMBB (20 ms) | 57.7 (57.7/57.6/57.7) / 100 (100/100/100) / 55.2 |
| URLLC (5 ms) | 0.6 (0.6/0.6/0.6) / 12 (12/12/12) / 2.0 |
| mMTC (100 ms) | 0.7 (0.6/0.8/0.6) / 0 (0/0/0) / 0.5 |
| V2X (10 ms) | 0.6 (0.5/0.7/0.5) / 12 (12/12/12) / 4.0 |
| HMTC (15 ms) | 0.5 (0.7/0.5/0.5) / 15 (16/16/12) / 3.0 |
| HDLLC (10 ms) | 0.5 (0.5/0.5/0.5) / 11 (12/12/8) / 10.0 |
| XR (15 ms) | 0.6 (0.7/0.7/0.5) / 11 (12/12/8) / 15.0 |
| ISAC (8 ms) | 0.5 (0.6/0.5/0.6) / 15 (16/16/12) / 3.0 |

Slices respectant leur SLA (< 5 % des secondes hors SLA, moyenne des executions) : dynamic = 1/8
Slices dont le p95 median (regime, moyenne des executions) respecte le SLA : dynamic = 7/8

### Phase crise

| Slice (SLA) | dynamic : p95 ms / hors SLA % / recu Mbit/s |
|---|---|
| eMBB (20 ms) | 216.7 (218.0/215.0/217.0) / 100 (100/100/100) / 14.1 |
| URLLC (5 ms) | 0.6 (0.7/0.6/0.6) / 0 (0/0/0) / 2.0 |
| mMTC (100 ms) | 0.6 (0.6/0.6/0.6) / 12 (16/0/20) / 0.5 |
| V2X (10 ms) | 0.6 (0.7/0.6/0.6) / 8 (8/8/8) / 20.0 |
| HMTC (15 ms) | 0.6 (0.6/0.5/0.5) / 11 (12/8/12) / 3.0 |
| HDLLC (10 ms) | 0.6 (0.6/0.5/0.7) / 7 (4/8/8) / 14.8 |
| XR (15 ms) | 0.8 (0.8/0.8/0.8) / 12 (12/12/12) / 28.4 |
| ISAC (8 ms) | 0.7 (0.7/0.7/0.6) / 8 (8/8/8) / 8.0 |

Slices respectant leur SLA (< 5 % des secondes hors SLA, moyenne des executions) : dynamic = 1/8
Slices dont le p95 median (regime, moyenne des executions) respecte le SLA : dynamic = 7/8

### Phase retour

| Slice (SLA) | dynamic : p95 ms / hors SLA % / recu Mbit/s |
|---|---|
| eMBB (20 ms) | 57.4 (57.4/57.0/57.7) / 100 (100/100/100) / 53.3 |
| URLLC (5 ms) | 0.6 (0.6/0.6/0.5) / 0 (0/0/0) / 2.0 |
| mMTC (100 ms) | 0.6 (0.6/0.5/0.7) / 19 (20/16/20) / 0.5 |
| V2X (10 ms) | 0.5 (0.5/0.6/0.5) / 0 (0/0/0) / 4.0 |
| HMTC (15 ms) | 0.5 (0.6/0.5/0.5) / 0 (0/0/0) / 3.0 |
| HDLLC (10 ms) | 0.5 (0.5/0.5/0.6) / 0 (0/0/0) / 9.9 |
| XR (15 ms) | 0.6 (0.6/0.6/0.5) / 0 (0/0/0) / 14.6 |
| ISAC (8 ms) | 0.5 (0.5/0.5/0.6) / 0 (0/0/0) / 3.0 |

Slices respectant leur SLA (< 5 % des secondes hors SLA, moyenne des executions) : dynamic = 6/8
Slices dont le p95 median (regime, moyenne des executions) respecte le SLA : dynamic = 7/8

Format : moyenne (valeur de chaque execution).
