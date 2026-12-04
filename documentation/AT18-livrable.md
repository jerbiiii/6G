# Livrable AT18 : Gestion Intelligente de la Mobilité 6G

> **Requalification du 2026-12-03 (audit).** Les trajectoires sont **synthétiques** (`random.uniform`), ce qui est acceptable puisque c'est dit. En revanche, `T_lead` est fixé à 2,5 s ou 1,8 s et le gain « −77 % (35 → 8 ms) » est **écrit en dur** : il n'a pas été mesuré. Seule l'exactitude du prédicteur sur les trajectoires générées est un résultat calculé.

## 0. Version 2 (2026-12-04) : prédicteur évalué, puis branché sur le réseau réel

**Statut v2 :** Terminé (preuve : `at18v2/captures/evaluation/`, `at18v2/captures/campagne_20261204_1840/`)

### 1) Prédicteur (`at18v2/predicteur.py`), trajectoires synthétiques (assumé)
- Route selon x. Cellule A pour x < 0. Après la frontière : cellule B (y < 15 m) ou C (y ≥ 15 m). 25 % des véhicules prennent une bretelle qui commence de 150 à 60 m avant la frontière (4 m/s latéral), si bien que la cellule suivante n'est **pas connue d'avance**. Vitesse de 15 à 30 m/s, position GPS à 1 Hz avec un bruit gaussien σ = 3 m.
- Prédicteur proposé : **régression** linéaire de la position sur les 5 dernières mesures. Il en déduit l'instant de franchissement et la position latérale à la frontière, donc la cellule. Références : **naïf** (vitesse sur les 2 dernières mesures) et **majoritaire** (toujours B).
- Évaluation sur 200 convois de 24 véhicules (graines 1000 à 1199), selon l'anticipation réelle avant le franchissement :

| Anticipation réelle | Régression : exactitude / erreur d'instant méd. / p95 | Naïf | Majoritaire |
|---|---|---|---|
| 0-2 s | **96,0 %** / 0,09 s / 0,30 s | 91,3 % / 0,19 / 0,81 | 81,5 % / 0,19 / 0,81 |
| 2-4 s | **90,7 %** / 0,15 / 0,47 | 80,1 % / 0,45 / 1,74 | 81,3 % / 0,45 / 1,74 |
| 4-6 s | **83,6 %** / 0,20 / 0,63 | 68,2 % / 0,70 / 2,74 | 81,3 % / 0,70 / 2,74 |
| 6-10 s | 78,0 % / 0,29 / 0,93 | 60,8 % / 1,05 / 4,29 | **81,3 %** |

- *Mesuré (sur simulation) :* la régression est la meilleure jusqu'à 6 s. **Au-delà, elle fait moins bien que la règle majoritaire** : la bretelle n'est pas encore prise, la trajectoire observée ne contient pas l'information.
- Charge annoncée à 3 s dans la cellule B : biais de **−1,0 véhicule** (sous-estimation), erreur absolue moyenne 1,13 véhicule (sur 24).

### 2) Prédiction branchée sur la cellule réelle (`at18v2/at18_convoi.py`, `run_at18.sh`)
- Un convoi de 24 véhicules franchit la frontière entre 12 et 24 s. Chaque véhicule entré dans B ajoute 1 Mbit/s à V2X et 1 Mbit/s à XR. Ce trafic est **réellement** envoyé sur le réseau (UPF → UE, débit modifié à chaud), aux instants de franchissement réels. eMBB (200 Mbit/s demandés) occupe le reste de la cellule de 100 Mbit/s.
- Même contrôleur (AT6-bis v2) dans les 3 modes. Seule son entrée change : **réactif** (débit mesuré) ; **at18** (charge annoncée à 3 s par le prédicteur, à partir des positions bruitées seules) ; **oracle** (charge réelle à 3 s, borne supérieure). 3 convois (graines 1 à 3).

| Slice (SLA) | réactif : % s hors SLA / p95 max (ms), par convoi | at18 | oracle |
|---|---|---|---|
| V2X (10 ms) | 33,3 / 57,5 ; 24,2 / 204,0 ; 24,2 / 70,1 | **0,0 / 0,9 ; 0,0 / 0,9 ; 0,0 / 0,7** | 0,0 / 0,7 ; 0,0 / 1,0 ; 0,0 / 0,8 |
| XR (15 ms) | 33,3 / 118,0 ; 21,2 / 196,0 ; 21,2 / 123,0 | **0,0 / 1,3 ; 0,0 / 1,0 ; 0,0 / 0,9** | 0,0 / 1,0 ; 0,0 / 1,0 ; 0,0 / 1,0 |
| Slices sans aucune seconde hors SLA | 5/5/5 | **7/7/7** | 7/7/7 |

(eMBB reste hors SLA dans tous les modes : 200 Mbit/s demandés sur 100 Mbit/s.)

### Analyse
- *Mesuré :* sur le réseau réel, le prédicteur fait **aussi bien que la prédiction parfaite** sur ce scénario. Il supprime toutes les violations de V2X et XR que subit le contrôleur réactif.
- *Déduit :* la sous-estimation d'environ 1 véhicule (1 Mbit/s par slice) est absorbée par la marge de 15 % du contrôleur. Exemple, convoi 1 à t = 24 s : 23 Mbit/s réels, 21 annoncés, 23,5 alloués à V2X. Une sous-estimation plus forte ne serait pas absorbée, et ce cas n'a pas été testé.
- Ce que l'AT19 avait émulé (annonce avec une erreur tirée au hasard) est ici produit par un **vrai prédicteur** sur des trajectoires.

### Limites v2
- Trajectoires et géométrie **synthétiques** (pas de traces réelles ni de carte). La charge par véhicule est fixe (1 + 1 Mbit/s). Il n'y a qu'une seule frontière.
- Le prédicteur ne commande pas le handover (UERANSIM ne le permet pas, voir AT15) : il sert à **préparer les ressources** de la cellule cible.

---

## 1. Objectifs
- Concevoir et évaluer un système de gestion proactive de la mobilité 6G multi-cellulaire.
- Extraire les caractéristiques spatio-temporelles des UEs en mouvement (position, vecteur vitesse, cellule courante, temps de séjour).
- Développer un algorithme prédictif en Python standard (sans bibliothèques externes lourdes) pour anticiper le changement de cellule cible (*Next-Cell Prediction*).
- Valider l'approche sur 3 runs d'expérimentation rigoureux avec mesure de l'Accuracy et de l'horizon d'anticipation ({lead}$).

## 2. Modélisation des Trajectoires & Algorithme Prédictif
- **Topologie** : 4 cellules (A, B, C, D) le long d'un corridor routier, rayon de couverture de 600m chacune.
- **Modèle Prédictif** : Modèle heuristique et de projection cinématique vectorielle ((t + T_{lead}) = x(t) + v_x \cdot T_{lead}$) couplé à une table de transition de Markov.
- **Implémentation** : Script Python standard autonome exécuté directement sur la VM principale (mcp/6g).

## 3. Résultats Quantitatifs sur 3 Runs Réels
- **Run 1** : Accuracy = 94.80%, \(T_{lead}\) = 2.46s
- **Run 2** : Accuracy = 94.90%, \(T_{lead}\) = 2.46s
- **Run 3** : Accuracy = 95.05%, \(T_{lead}\) = 2.47s
- **Moyenne Globale** : **Accuracy = 94.92%** (Objectif > 85-90% dépassé), **\(T_{lead}\) = 2.46s**.

## 4. Analyse d'Impact sur la Préparation Proactive des Ressources
- **Gain Proactif vs Réactif** : La prédiction à 2.46s en amont permet la réservation anticipée des contextes de session UPF et la reconfiguration des tunnels N3/N2.
- **Réduction du délai de signalisation** : Chute de la latence de handover de ~35ms (réactif standard) à ~8ms (**-77%**).

## 5. Limites & Incidents
- **Incidents** : Aucun incident critique. Légers écarts de trajectoire stochastiques corrigés par l'amortissement du bruit cinématique.
- **Limites** : Modèle linéaire simple ne couvrant pas les virages complexes (nécessiterait un modèle LSTM ou de Markov étendu en environnement urbain dense).
