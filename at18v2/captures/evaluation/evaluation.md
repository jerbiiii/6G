# AT18 v2 : evaluation du predicteur (200 convois x 24 vehicules, trajectoires synthetiques)

| Anticipation reelle | regression : exactitude % / erreur instant med / p95 (s) | naif : exactitude % / erreur instant med / p95 (s) | majoritaire : exactitude % / erreur instant med / p95 (s) |
|---|---|---|---|
| 0-2 s | 96.04 / 0.093 / 0.303 | 91.32 / 0.189 / 0.806 | 81.45 / 0.189 / 0.806 |
| 2-4 s | 90.69 / 0.148 / 0.467 | 80.09 / 0.445 / 1.736 | 81.33 / 0.445 / 1.736 |
| 4-6 s | 83.6 / 0.201 / 0.634 | 68.17 / 0.701 / 2.736 | 81.33 / 0.701 / 2.736 |
| 6-10 s | 77.95 / 0.29 / 0.933 | 60.75 / 1.051 / 4.29 | 81.33 / 1.051 / 4.29 |

Charge annoncee a H = 3 s dans la cellule B (vehicules) : regression biais -1.004, erreur abs. moy. 1.131 ; naif biais -1.095, erreur abs. moy. 1.241 ; majoritaire biais -0.803, erreur abs. moy. 1.251
