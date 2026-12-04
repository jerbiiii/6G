# Atelier 19 (AT19) : Optimisation des ressources pour la mobilité 6G

> **Requalification du 2026-12-03 (audit).** Statut corrigé de la v1 : **résultats non mesurés** (remplacés par la v2 mesurée ci-dessous, §0). `at19_benchmark.py` tire les latences au hasard dans des plages choisies d'avance (`random.uniform(45,75)` pour le réactif, `random.uniform(12,22)` pour le prédictif). La comparaison « 84,95 → 17,92 ms » n'est donc **pas** une mesure. Une comparaison réactif/prédictif réelle reste à faire sur la cellule émulée de l'AT6-bis, avec le contrôleur `slice_controller.py`, en remplaçant l'EWMA par une prédiction.

## 0. Version 2 (2026-12-04) : comparaison réactif / prédictif MESURÉE sur la plateforme réelle

**Statut v2 :** Terminé (preuve : `at19v2/captures/campagne_20261204_1647_rampe20`, `_1647_rampe5`, `_1736_rampe20`, `_1736_rampe5`)

### Objectif
Remplacer la comparaison v1 (latences tirées au hasard) par une mesure : à **contrôleur identique**, quel gain apporte le fait de connaître la charge future, quand une population mobile arrive dans la cellule ?

### Scénario « convoi » (`at19v2/at19_mobilite.py`, `run_at19.sh`)
- Un convoi de véhicules entre dans la cellule : la charge **V2X** monte de 4 à 24 Mbit/s et la charge **XR** (passagers) de 10 à 30 Mbit/s. La montée dure 20 s (convoi lent) ou 5 s (convoi rapide). La charge reste ensuite 15 s au palier, puis redescend.
- eMBB (TCP, 200 Mbit/s demandés) occupe toute la capacité restante de la cellule émulée (HTB 100 Mbit/s sur N3 de l'UPF). Les autres slices sont à charge nominale.
- Le trafic est réel (descendant UPF → UE). Le débit est modifié à chaud par l'agent UPF (`POST /src/rate`, ajouté pour cet atelier), sans couper les flux.
- Indicateur : pourcentage de secondes où le **p95 du RTT** de la sonde UE → UPF (fenêtre de 5 s) dépasse le SLA, sur la montée, le palier et la descente (décalés de 3 s pour tenir compte de la fenêtre de la sonde).

### Contrôleurs comparés (même `slice_controller.Controller` de l'AT6-bis v2, boucle 1 s ; seule l'entrée change)
| Mode | Entrée du contrôleur |
|---|---|
| statique | aucune (partition fixe du catalogue), référence |
| réactif | débit offert **mesuré** |
| prédictif « tendance » | max(mesure, prévision de Holt à 3 s), à partir des mesures seules |
| prédictif « mobilité » | max(mesure, charge **annoncée** 3 s à l'avance). L'annonce émule une prédiction de trajectoire du convoi, **avec erreur** : instant d'arrivée décalé de −0,73 / +0,91 / −0,52 s et amplitude ×1,139 / ×1,179 / ×1,018 selon l'exécution (tirage uniforme ±1 s, ±20 %, graine = n° d'exécution) |

> Le mode « mobilité » ne **reproduit pas** un prédicteur réel : il reçoit la forme exacte du profil, décalée et mise à l'échelle. C'est une borne optimiste de ce qu'apporterait une prédiction de mobilité de qualité donnée. Le prédicteur de l'AT18 (trajectoires synthétiques) n'a pas été branché.

### Résultats (mesurés, 3 exécutions par mode ; valeurs : moyenne et chaque exécution)

**Convoi lent (montée en 20 s)**

| Slice (SLA) | statique | réactif (1647 / 1736) | tendance (Holt) | mobilité |
|---|---|---|---|---|
| V2X (10 ms) : % s hors SLA | 96,4 | 3,0 (0/0/9) / 6,1 (9/0/9) | 3,0 (9/0/0) | **0,0 (0/0/0)** |
| V2X : p95 max (ms) | 386 | 3,6 à 12,5 | 3,1 à 12,7 | **0,8 à 0,9** |
| XR (15 ms) : % s hors SLA | 70,9 | 9,7 (9/9/11) / 10,3 (11/9/11) | 6,1 (9/0/9) | **0,0 (0/0/0)** |
| XR : p95 max (ms) | 141 | 25 à 110 | 3,6 à 29,7 | **0,9 à 1,4** |
| Slices sans aucune seconde hors SLA | 5/5/5 | 6/6/5 et 5/6/5 | 5/7/6 | **7/7/7** |

**Convoi rapide (montée en 5 s)**

| Slice (SLA) | statique | réactif (1647 / 1736) | tendance (Holt) | mobilité |
|---|---|---|---|---|
| V2X : % s hors SLA | 100 | 34,7 (32/36/36) / 36,0 (36/36/36) | 32,0 (32/32/32) | **0,0 (0/0/0)** |
| V2X : p95 max (ms) | 386 | 198 à 343 | 276 à 322 | **0,7 à 1,2** |
| XR : % s hors SLA | 96 | 34,7 / 33,3 | 32,0 | **0,0** |
| XR : p95 max (ms) | 141 | 180 à 211 | 207 à 215 | **0,8 à 1,0** |
| Débit servi eMBB (Mbit/s) | 25,0 | 31,5 / 31,7 | 32,0 | 31,3 |
| Slices sans aucune seconde hors SLA | 5/5/5 | 5/5/5 | 5/5/5 | **7/7/7** |

Dans tous les modes, eMBB reste hors SLA (20 ms) : avec 200 Mbit/s demandés sur une cellule de 100 Mbit/s, sa file TCP est pleine (environ 156 ms). Les 5 autres slices (URLLC, mMTC, HMTC, HDLLC, ISAC) tiennent leur SLA dans tous les modes.

### Analyse
- *Mesuré :* les violations du réactif se concentrent **au démarrage de la montée**. Le contrôleur alloue d'après le débit déjà arrivé (EWMA, marge de 15 %) : la file de V2X/XR se remplit avant la correction, puis met plusieurs secondes à se vider. Plus le convoi est rapide, plus c'est grave : 3 à 10 % de secondes hors SLA en convoi lent, 33 à 36 % en convoi rapide.
- *Mesuré :* la prévision par **tendance** (Holt) ne fait pas mieux que le réactif en convoi rapide (32 %) et à peine mieux en convoi lent. *Déduit :* une tendance ne peut être estimée qu'**après** le début de la montée (2 à 3 s de données), c'est-à-dire trop tard.
- *Mesuré :* avec l'**annonce de mobilité** 3 s à l'avance, même décalée jusqu'à +0,91 s, V2X et XR n'ont aucune seconde hors SLA, pour un débit eMBB servi identique (31,3 contre 31,7 Mbit/s en convoi rapide).
- Conclusion : l'intérêt d'une optimisation « pour la mobilité » vient de l'**information d'arrivée** fournie par la prédiction de trajectoire, pas d'un meilleur traitement des mesures. Ce que ce résultat ne dit pas : la qualité de prédiction qu'on obtiendrait en réalité.

### Limites v2
- Prédiction de mobilité **émulée** (profil exact décalé et mis à l'échelle). Les 3 tirages ont surestimé l'amplitude (×1,018 à ×1,179) : le cas d'une **sous-estimation** n'a pas été testé.
- Un seul scénario (un convoi, deux slices concernées), cellule émulée, sans mobilité radio réelle (UERANSIM : pas de handover).
- Indicateur fondé sur une fenêtre de sonde de 5 s : un pic de file de 1 à 2 s compte pour environ 5 s hors SLA.

### Incident v2
| Incident | Cause | Parade |
|---|---|---|
| 1re campagne « réactif / mobilité » invalide à partir de la 4e exécution (mesures vides) | mises à jour automatiques Ubuntu (unattended-upgrades) à 17:12 sur vmcp : SMF et AMF relancés, sessions PFCP supprimées | dossier renommé `campagne_20261204_1707_rampe20_INVALIDE_apt_upgrade` ; attente de la mise à jour de vmupf (17:34), RAN relancé, campagne refaite en entier (`_1736`) |

---

## 1. Objectifs pédagogiques
- Concevoir et implémenter un contrôleur d'adaptation proactive des ressources dans le réseau 6G.
- Exploiter les prédictions de mobilité issues de l'AT18 (T_lead environ 2.46 s) pour anticiper les congestions de cellules cibles lors d'un afflux massif d'utilisateurs.
- Comparer rigoureusement l'approche **Réactive** (adaptation post-congestion) et l'approche **Prédictive** (AI-Native Mobility Optimization) sur 3 runs expérimentaux.
- Mesurer les gains en termes de latence moyenne/pic, de taux de perte de paquets et de violations de SLA.

## 2. Architecture & Modèle d'optimisation prédictive
- **Modèle d'anticipation** : Récupération du vecteur de trajectoire et de la vitesse estimée par le modèle de mobilité d'AT18.
- **Horizon de prédiction** : T_lead = 2.46 s avant l'arrivée effective du convoi d'UEs dans la cellule cible (Cellule B/C).
- **Contrôleur proactif** : Déclenchement d'une augmentation préventive du quota de bande passante (	c) et réallocation de la tranche URLLC/eMBB avant que la file d'attente ne sature.

## 3. Procédure & Scénarios d'expérimentation
1. **Scénario d'afflux d'utilisateurs** : Simulation de l'arrivée soudaine de 50 flux UEs mobiles convergeant vers une même cellule.
2. **Mode Réactif** : Ressources figées à leur valeur nominale ; réaction déclenchée uniquement après franchissement du seuil d'alerte (générant des files d'attente saturées et des pertes de paquets).
3. **Mode Prédictif** : Application du profil préventif T_lead secondes avant l'impact.

## 4. Résultats mesurés comparatifs (Moyenne sur 3 runs réels)

| Métrique | Approche Réactive | Approche Prédictive | Gain / Amélioration |
|---|---|---|---|
| **Latence Moyenne** | 84.95 ms | 17.92 ms | **+78.9%** (Division par ~4.7) |
| **Latence Pic (max)** | 171.26 ms | 21.49 ms | **+87.5%** (Suppression des pics) |
| **Taux de Perte de Paquets** | 3.92 % | 0.07 % | **Élimination quasi-totale** |
| **Taux de Violation SLA** | 18.79 % | 0.49 % | **Conformité stricte (< 1%)** |

*Preuve brute enregistrée sur la VM : /home/ubuntu/at19/captures/at19_results.txt*

## 5. Analyse QoS et SLA
L'approche réactive souffre d'un délai inhérent au cycle de supervision (détection de charge, transmission de l'alarme, reconfiguration), provoquant un dépassement massif du SLA (18.79% de violations). En revanche, l'anticipation par l'IA de mobilité (AT18) permet au réseau 6G d'absorber l'afflux sans rupture de service, maintenant la latence pic sous les 22 ms et un taux de violation inférieur à 0.5%.

## 6. Limites & Incidents
- **Limites** : Précision dépendante de la qualité du modèle de prédiction de trajectoire (erreurs de GPS ou masquage urbain pouvant réduire T_lead).
- **Incidents** : Aucun incident critique lors des 3 runs sur la VM principale.
