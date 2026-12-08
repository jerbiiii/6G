# Livrable AT24 (v2) : IA prédictive des violations de SLA (8 slices)

> Version 2 du 08/12/2026, qui remplace la v1 (archivée dans `AT24-livrable-v1.md`). La v2 est entraînée sur le jeu de données AT14 v2 (8 slices, mesures réelles, labels définis par le SLA du catalogue).

## 1. Objectif

L'objectif est de prédire, 5 s à l'avance, si une slice violera son SLA de latence, puis de comparer honnêtement les modèles à des références simples. En complément, on prévoit le débit offert à 5 s.

## 2. Protocole

- **Données.** `at14v2/dataset_6g_v2.csv.gz`, lignes actives uniquement (offert > 0,5 Mbit/s).
- **Découpage temporel**, sans mélange :
  - apprentissage avant le 05/12 : 39 358 lignes, 29,43 % de violations ;
  - test le 05/12 : 6 545 lignes, 32,96 % de violations, 268 transitions.
- **Variables (28).** Catalogue (SST, 5QI, ARP, priorité, SLA) ; état courant ; retards à t−1, t−3 et t−5 du débit offert, du p95 et de la charge de la cellule ; variations sur 3 s ; marge au SLA ; mode de la cellule. Aucune colonne de prédiction du jumeau n'est utilisée.
- **Tâche A : violation à t+5.**
  - Références : classe majoritaire, et persistance (« l'état dans 5 s sera l'état actuel »).
  - Modèles : régression logistique (standardisée, classes pondérées) et HistGradientBoosting (classes pondérées).
- **Tâche A2 : anticipation du début d'une violation.** Lignes sans violation à t. Le seuil est choisi sur une validation interne (apprentissage avant le 04/12 12:00), et non sur le test. Un prédicteur hybride combine persistance et anticipation.
- **Tâche B : régression du débit offert à t+5**, comparée à la persistance.
- **2 exécutions** (graines 1 et 2) : `at24v2/captures/r1`, `r2`.

## 3. Résultats mesurés

**Tâche A** (F1 sur le test ; r1 / r2) :

| Prédicteur | F1 global | F1 sur les 268 transitions |
|---|---|---|
| Majoritaire | 0 / 0 | 0 |
| **Persistance** | **0,9377** / 0,9377 | 0 (par construction) |
| Régression logistique | 0,8074 / 0,8074 (déterministe) | 0,052 (r1) |
| Gradient boosting | 0,8202 / 0,8184 | 0,213 / 0,214 |
| Hybride (persistance + anticipation) | 0,8879 / 0,9002 | 0,189 (r1) |

F1 du gradient boosting par slice (r1) :

| eMBB | XR | V2X | ISAC | URLLC | HMTC | HDLLC | mMTC |
|---|---|---|---|---|---|---|---|
| 0,993 | 0,886 | 0,881 | 0,648 | 0,045 | 0,031 | 0,030 | 0 |

**Tâche A2** (anticipation sur 4 402 lignes, dont 141 débuts réels) :

| Exécution | Précision | Rappel | F1 | Seuil validé |
|---|---|---|---|---|
| r1 | 0,092 | 0,199 | 0,126 | 0,1 |
| r2 | 0,10 | 0,163 | 0,124 | 0,1 |

La persistance ne détecte aucun début (F1 = 0).

**Tâche B** (MAE du débit offert à t+5, en Mbit/s) :

| Sous-ensemble | Persistance | Gradient boosting (r1 / r2) |
|---|---|---|
| Tout le test (6 545) | 0,666 | 1,683 / 1,588 |
| Variations > 2 Mbit/s (489) | 8,099 | 5,724 / 5,893 |

## 4. Analyse

- **Mesuré.** Sur l'ensemble du test, la persistance est le meilleur prédicteur : les violations durent longtemps (crises de 30 s et plus), et l'état présent prédit donc très bien l'état dans 5 s. Un F1 élevé obtenu par un modèle ne prouve rien s'il n'est pas comparé à cette référence ; la v1 ne faisait pas cette comparaison.
- **Mesuré.** Là où la persistance échoue par construction, c'est-à-dire aux changements d'état, les modèles apportent un signal faible mais réel : F1 de 0,21 sur les transitions, et rappel de 16 à 20 % sur les débuts de violation. En régression, le gradient boosting réduit l'erreur de 29 % sur les fortes variations (de 8,10 à 5,72 Mbit/s en r1), mais la dégrade en régime stable.
- **Déduit.** Les débuts de crise sont provoqués par des événements exogènes (arrivée de trafic, mobilité, incident) que les mesures passées d'une slice ne contiennent pas. Pour anticiper réellement, il faut des informations annoncées : planification de trafic, trajectoires de mobilité (AT15, AT19), alertes de sécurité (AT27). C'est l'argument d'une IA « native » 6G alimentée par les données de plusieurs domaines, et non d'un modèle plus complexe.
- **Mesuré.** Les slices à faible taux de violation (mMTC, URLLC, HMTC, HDLLC) ont un F1 presque nul : trop peu d'exemples positifs.
- **Usage recommandé** : le prédicteur hybride (F1 de 0,89 à 0,90), qui conserve la persistance et y ajoute l'alerte d'anticipation.

## 5. Limites

- Un seul jour de test (05/12) ; le déséquilibre entre slices est fort.
- Les crises sont scénarisées : la généralisation à un trafic réel n'est pas démontrée.
- Les modèles ne sont pas déployés dans la boucle de contrôle. Le jumeau AT20 v2 a son propre prédicteur, évalué à l'AT20.

## 6. Incidents

| Incident | Cause | Parade |
|---|---|---|
| Les modèles battus par la persistance | Les violations persistent longtemps | Ajout des références, de l'évaluation sur les transitions, de la tâche d'anticipation et du prédicteur hybride ; résultat rapporté tel quel |

## 7. Preuves

`at24v2/captures/r{1,2}/resultats.json`, `at24_f1.png`, `r{1,2}.log` ; code `at24v2/at24_predictif.py`.
