| Validation | MAE RTT (ms) | MAPE RTT >= 2 ms (n) | max ecart (ms) | accord SLA |
|---|---|---|---|---|
| S1 rafale eMBB sans slicing (fifo) #r1 | 8.47 | 8.9 % (8) | 8.5 | 87.5 % |
| S2 rafale eMBB, slicing statique #r1 | 2.39 | 8.7 % (1) | 10.5 | 100.0 % |
| S3 accident V2X (V2X 20 Mbit/s), slicing statique #r1 | 0.68 | 0.5 % (2) | 2.1 | 100.0 % |
| S4 accident V2X, HTB avec emprunt (ceil = capacite) #r1 | 0.54 | 3.2 % (1) | 2.2 | 100.0 % |
| S5 degradation de cellule 100 -> 50 Mbit/s #r1 | 0.25 | 0.0 % (1) | 0.7 | 100.0 % |
| S1 rafale eMBB sans slicing (fifo) #r2 | 4.98 | 5.3 % (8) | 5.2 | 100.0 % |
| S2 rafale eMBB, slicing statique #r2 | 0.22 | 0.1 % (1) | 0.5 | 100.0 % |
| S3 accident V2X (V2X 20 Mbit/s), slicing statique #r2 | 0.39 | 0.3 % (2) | 1.8 | 100.0 % |
| S4 accident V2X, HTB avec emprunt (ceil = capacite) #r2 | 0.41 | 3.1 % (1) | 2.2 | 100.0 % |
| S5 degradation de cellule 100 -> 50 Mbit/s #r2 | 0.21 | 0.1 % (1) | 0.6 | 100.0 % |

Total : MAE 1.85 ms (mediane 0.41) ; MAPE sur RTT >= 2 ms : 5.0 % (mediane 5.2 %, n=26) ; accord SLA 98.8 %
