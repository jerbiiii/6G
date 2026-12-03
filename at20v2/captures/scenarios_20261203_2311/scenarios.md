| Scenario | r1 MAPE RTT / debit / accord SLA | r2 MAPE RTT / debit / accord SLA |
|---|---|---|
| S1 rafale eMBB sans slicing (fifo) | 8.9 % / 2.3 % / 87.5 % | 5.3 % / 2.3 % / 100.0 % |
| S2 rafale eMBB, slicing statique | 266.8 % / 6.6 % / 100.0 % | 48.7 % / 6.6 % / 100.0 % |
| S3 accident V2X (V2X 20 Mbit/s), slicing statique | 90.2 % / 6.3 % / 100.0 % | 35.2 % / 6.3 % / 100.0 % |
| S4 accident V2X, HTB avec emprunt (ceil = capacite) | 59.8 % / 6.2 % / 100.0 % | 32.8 % / 6.2 % / 100.0 % |
| S5 degradation de cellule 100 -> 50 Mbit/s | 66.4 % / 6.6 % / 100.0 % | 48.6 % / 6.6 % / 100.0 % |

Moyenne sur 10 validations : MAPE RTT 66.3 %, accord de decision SLA 98.8 %

## Detail par slice (prediction / mesure RTT ms, SLA prevu / mesure)

**S1 rafale eMBB sans slicing (fifo) #r1** : eMBB 103.35/94.847 KO/KO ; URLLC 103.35/94.86 KO/KO ; mMTC 103.35/94.886 KO/OK ; V2X 103.35/94.873 KO/KO ; HMTC 103.35/94.868 KO/KO ; HDLLC 103.35/94.894 KO/KO ; XR 103.35/94.938 KO/KO ; ISAC 103.35/94.854 KO/KO
**S2 rafale eMBB, slicing statique #r1** : eMBB 130.35/119.883 KO/KO ; URLLC 1.559/0.34 OK/OK ; mMTC 1.287/0.401 OK/OK ; V2X 1.98/0.394 OK/OK ; HMTC 1.559/0.381 OK/OK ; HDLLC 1.556/0.425 OK/OK ; XR 2.048/0.568 OK/OK ; ISAC 1.559/0.383 OK/OK
**S3 accident V2X (V2X 20 Mbit/s), slicing statique #r1** : eMBB 120.179/119.628 KO/KO ; URLLC 0.842/0.364 OK/OK ; mMTC 0.811/0.376 OK/OK ; V2X 386.55/384.419 KO/KO ; HMTC 0.841/0.354 OK/OK ; HDLLC 0.841/0.385 OK/OK ; XR 0.897/0.512 OK/OK ; ISAC 0.841/0.347 OK/OK
**S4 accident V2X, HTB avec emprunt (ceil = capacite) #r1** : eMBB 68.332/70.573 KO/KO ; URLLC 0.757/0.412 OK/OK ; mMTC 0.804/0.427 OK/OK ; V2X 0.825/0.859 OK/OK ; HMTC 0.768/0.5 OK/OK ; HDLLC 0.795/0.438 OK/OK ; XR 0.808/0.458 OK/OK ; ISAC 0.768/0.408 OK/OK
**S5 degradation de cellule 100 -> 50 Mbit/s #r1** : eMBB 119.862/119.87 KO/KO ; URLLC 0.507/0.366 OK/OK ; mMTC 0.732/0.397 OK/OK ; V2X 1.012/0.356 OK/OK ; HMTC 0.554/0.352 OK/OK ; HDLLC 0.431/0.362 OK/OK ; XR 0.88/0.402 OK/OK ; ISAC 0.472/0.369 OK/OK
**S1 rafale eMBB sans slicing (fifo) #r2** : eMBB 89.861/94.712 KO/KO ; URLLC 89.537/94.729 KO/KO ; mMTC 89.789/94.662 OK/OK ; V2X 89.861/94.644 KO/KO ; HMTC 89.584/94.618 KO/KO ; HDLLC 89.461/94.633 KO/KO ; XR 89.861/94.679 KO/KO ; ISAC 89.502/94.605 KO/KO
**S2 rafale eMBB, slicing statique #r2** : eMBB 119.894/119.738 KO/KO ; URLLC 0.507/0.345 OK/OK ; mMTC 0.732/0.388 OK/OK ; V2X 0.875/0.384 OK/OK ; HMTC 0.554/0.389 OK/OK ; HDLLC 0.43/0.415 OK/OK ; XR 0.88/0.563 OK/OK ; ISAC 0.472/0.381 OK/OK
**S3 accident V2X (V2X 20 Mbit/s), slicing statique #r2** : eMBB 119.56/119.702 KO/KO ; URLLC 0.507/0.36 OK/OK ; mMTC 0.732/0.397 OK/OK ; V2X 386.55/384.733 KO/KO ; HMTC 0.554/0.366 OK/OK ; HDLLC 0.494/0.436 OK/OK ; XR 0.88/0.565 OK/OK ; ISAC 0.477/0.352 OK/OK
**S4 accident V2X, HTB avec emprunt (ceil = capacite) #r2** : eMBB 68.34/70.545 KO/KO ; URLLC 0.433/0.382 OK/OK ; mMTC 0.732/0.426 OK/OK ; V2X 0.817/0.894 OK/OK ; HMTC 0.491/0.396 OK/OK ; HDLLC 0.404/0.355 OK/OK ; XR 0.808/0.373 OK/OK ; ISAC 0.409/0.368 OK/OK
**S5 degradation de cellule 100 -> 50 Mbit/s #r2** : eMBB 119.867/120.028 KO/KO ; URLLC 0.486/0.462 OK/OK ; mMTC 0.732/0.438 OK/OK ; V2X 0.921/0.362 OK/OK ; HMTC 0.456/0.393 OK/OK ; HDLLC 0.421/0.356 OK/OK ; XR 0.88/0.392 OK/OK ; ISAC 0.423/0.44 OK/OK
