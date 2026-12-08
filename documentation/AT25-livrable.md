# Livrable AT25 (v2) : détection d'anomalies sur la plateforme intégrée

> Version 2 du 08/12/2026, qui remplace la v1 (archivée dans `AT25-livrable-v1.md`). La vérité terrain est désormais constituée des **perturbations réellement injectées** pendant les démonstrations de l'AT28 (crise de trafic, incident de sécurité, lien satellite LEO), et non de labels construits par seuil.

## 1. Objectif

L'objectif est de détecter, seconde par seconde, qu'une perturbation est en cours sur le réseau, puis de comparer :

- une détection statistique non supervisée ;
- une forêt d'isolement (IsolationForest) ;
- des règles simples fondées sur le SLA.

## 2. Protocole

- **Données.** Les 4 démonstrations valides de l'AT28 (`demo_*_{integre,base}_r{1,2}/timeline.jsonl`). La démonstration en échec n'est pas utilisée.
- **Vérité.** Une seconde est anomale si elle appartient aux phases `3_crise`, `4_incident_securite` ou `5_satellite_LEO` ; elle est normale dans les phases `1_nominal` et `7_retour`. Cela donne 320 secondes anomales et 116 normales.
- **Variables par slice** : log(p95 / SLA) et écart (offert − servi) / max(offert, 1).
- **Validation « une exécution laissée de côté »** : on apprend sur les phases normales de 3 démonstrations et on teste sur la 4e.

| Détecteur | Principe |
|---|---|
| D1 | z-score robuste (médiane / MAD), seuil 4 |
| D2 | IsolationForest, 300 arbres ; seuil au quantile 99 % des scores normaux |
| R | une slice quelconque hors SLA |
| Rc | une slice critique hors SLA (priorité ≤ 3 : URLLC, V2X, HDLLC, ISAC) |

- 2 exécutions (`captures/r1`, `r2`) ; une première tentative, invalide, est conservée dans `captures/essai1_INVALIDE`.

## 3. Résultats mesurés (identiques en r1 et r2)

| Détecteur | Précision | Rappel | F1 | Faux positifs | Faux négatifs | Perturbations détectées | Taux d'alerte en phase nominale |
|---|---|---|---|---|---|---|---|
| **D1 z robuste** | 0,818 | 0,888 | **0,852** | 63 | 36 | 12/12 (délai médian 0 s, max 2 s) | 0,566 |
| D2 IsolationForest | 0 | 0 | 0 | 2 | 320 | 0/12 | 0,026 |
| R | 0,737 | 1 | 0,849 | 114 | 0 | 12/12 | 0,974 |
| Rc | 0,913 | 0,656 | 0,764 | 20 | 110 | 8/12 | 0 |

Selon le mode de la démonstration, Rc obtient F1 = 0,941 sur les démonstrations de base (sans contrôleurs), mais seulement 0,476 sur les démonstrations intégrées. D1 obtient 0,77 sur les démonstrations intégrées.

## 4. Analyse

- **Mesuré.** Le F1 de R (0,849) est trompeur. R alerte presque tout le temps (97 % des secondes nominales), car le flux TCP élastique d'eMBB viole son SLA en permanence. Sa précision est égale à la proportion d'anomalies (0,737) et son exactitude équilibrée vaut environ 0,5 : il est inutilisable.
- **Mesuré.** D1 est le meilleur compromis : il détecte toutes les perturbations, en moins de 2 s.
- **Mesuré, puis déduit.** En mode intégré, les contrôleurs (AT26, AT27) **absorbent** les perturbations : les effets observables (latence, écart offert/servi) restent faibles, et la détection par les effets s'effondre (Rc passe de 0,941 à 0,476). La détection doit alors s'appuyer sur des indicateurs de cause. Le capteur de sécurité de l'AT27 a détecté l'incident en 4,29 s pendant l'AT28.
- **D2 est dégénéré.** Les scores de l'IsolationForest saturent sur ces variables peu nombreuses et très asymétriques. C'est le 2e essai de cette approche ; conformément à la règle des deux échecs, elle n'a pas été réglée davantage et le résultat est rapporté tel quel.

## 5. Limites

- 4 démonstrations seulement (436 secondes étiquetées) ; les perturbations sont scénarisées.
- Les secondes de transition entre phases sont comptées dans la phase annoncée, ce qui pénalise les détecteurs au début et à la fin des phases.

## 6. Incidents

| Incident | Cause | Parade |
|---|---|---|
| Essai 1 invalide : D1 et R à 100 % d'alerte, D2 à 0 | Apprentissage sur les journaux du 03 au 04/12, contaminés par des crises ; eMBB toujours hors SLA | Vérité terrain tirée des phases injectées de l'AT28, validation « une exécution laissée de côté », règle Rc |
| D2 dégénéré | Saturation du score | Documenté, non réglé (règle des deux échecs) |

## 7. Preuves

`at25v2/captures/r{1,2}/resultats.json`, `decisions_par_seconde.csv`, `at25_detection.png` ; `captures/essai1_INVALIDE/` ; code `at25v2/at25_anomalies.py`.
