# AT26 — Optimisation dynamique et réseau AI-native (Closed-Loop MAPE-K / OODA)

> **Statut corrigé : la v1 ci-dessous est remplacée par la v2 mesurée (section 0).** **Requalification du 2026-12-03 (audit).** Dans `closed_loop_ai.py`, la latence est **calculée par une formule** et non mesurée, et `tc` agit sur une interface `dummy` sans trafic : les gains « +93,6 % » sont ceux d'une **simulation**. **Boucle fermée réelle de remplacement** : le contrôleur dynamique de l'AT6-bis (télémétrie réelle des agents à 1 s, puis allocation, puis HTB sur la cellule de l'UPF). En crise, avec 3 exécutions : 7/8 slices sous leur SLA (p95 médian) contre 4/8 en statique et 0/8 sans slicing, avec 2 à 3 s de réaction. Voir `AT6bis-livrable.md`. La démonstration intégrée (jumeau, QUBO, sécurité) est décrite dans `AT28-livrable.md`.

## 0. Version 2 (2026-12-04) : boucle MAPE-K mesurée sur la plateforme réelle, avec le jumeau numérique

**Statut v2 :** Terminé (preuve : `at26v2/captures/campagne_20261204_1849/`, `synthese.md`)

### Architecture (`at26v2/mapek.py`, `run_at26.sh`)
Cycle de 2 s, exécuté sur 6g, sur le vrai trafic des 8 slices (UE de vmran → gNB → N3 → UPF de vmupf, cellule HTB de 100 Mbit/s sur le N3) :
- **M (Monitor)** : état mesuré par le jumeau numérique AT20 v2 (`GET /api/state` : débit offert, RTT p95 par slice, allocation en place).
- **A (Analyze)** : la demande est une moyenne glissante (EWMA) du débit offert, majorée de 10 %. Le jumeau prédit les violations de SLA de l'allocation **en place** (`POST /api/whatif`). La boucle n'agit que si une violation est prédite ou mesurée.
- **P (Plan)** : allocation par le glouton à utilité marginale de l'AT22 v2. L'utilité vient du modèle calibré du jumeau (rate = allocation, ceil = capacité).
- **Vérification** : le jumeau prédit les violations du **plan**. Le plan n'est appliqué que s'il en prévoit moins (« action sûre »). Sinon il est rejeté.
- **E (Execute)** : `POST /alloc` vers l'agent UPF (HTB réel). **K (Knowledge)** : calibration en ligne du jumeau et journal des décisions (`decisions.json`).

Comparaison sur le scénario AT6-bis (nominal → crise eMBB à 200 Mbit/s → retour, 30 s par phase), 3 exécutions par mode :
- **statique** : slicing fixe, sans emprunt ;
- **réactif** : contrôleur AT6-bis v2, boucle de 1 s sur la mesure ;
- **mapek** : la boucle décrite ci-dessus.

### Résultats (mesurés, `synthese.md`)

| Phase | statique : SLA tenus (r1/r2/r3) | réactif | MAPE-K |
|---|---|---|---|
| nominal | 7/7/7 | 7/7/7 | 7/7/7 |
| crise | **4/4/4** | 7/7/7 | 7/7/7 |
| retour | 7/7/7 | 7/7/7 | 7/7/7 |

(Sur 8 slices. eMBB demande 200 Mbit/s sur 100 : elle est hors SLA dans tous les modes, de façon assumée.)

| Slice (SLA), crise | statique : p95 médian (ms) r1 / r2 / r3 | réactif | MAPE-K |
|---|---|---|---|
| V2X (10 ms) | 386 / 386 / 386 | 0,60 / 0,58 / 0,59 | 0,80 / 0,60 / 0,67 |
| XR (15 ms) | 141 / 141 / 140 | 1,01 / 1,02 / 0,84 | 3,38 / 3,52 / 3,31 |
| ISAC (8 ms) | 385 / 386 / 385 | 0,62 / 0,57 / 0,61 | 0,60 / 0,55 / 0,52 |
| HDLLC (10 ms) | 1,22 / 1,14 / 1,30 | 0,64 / 0,55 / 0,60 | 0,60 / 0,54 / 0,63 |
| URLLC (5 ms) | 0,61 / 0,55 / 0,48 | 0,55 / 0,56 / 0,60 | 0,57 / 0,61 / 0,62 |

Pourcentage des secondes de crise hors SLA, par slice (hors eMBB et hors 5 premières secondes de la phase) :

| Mode | r1 | r2 | r3 |
|---|---|---|---|
| statique | V2X, XR, ISAC : 100 % | idem | idem |
| réactif | mMTC 20, V2X 8, HMTC 12, HDLLC 8, XR 8, ISAC 8 | V2X 8, HMTC 12, HDLLC 8, XR 8, ISAC 8 | mMTC 20, V2X 8, HMTC 8, HDLLC 8, XR 8, ISAC 8 |
| **MAPE-K** | **XR 4** | **aucune** | **aucune** |

Boucle MAPE-K (par exécution) :
- 45 cycles ;
- cycle médian 31,0 / 30,3 / 30,5 ms, max 56 ms ;
- actions appliquées 32 / 32 / 33, plans rejetés par le jumeau 12 / 12 / 11, 0 erreur ;
- temps médians par étape : M 1,1 ms, A 1,0 ms, P 9,4 à 9,7 ms, E 19,3 ms.

### Analyse
- *Mesuré :* les deux boucles fermées tiennent les 7 SLA atteignables en crise. Le slicing statique en perd 3 (V2X, XR, ISAC à environ 385 ms : files pleines).
- *Mesuré :* la boucle MAPE-K produit **beaucoup moins de secondes transitoires hors SLA** que le contrôleur réactif. Sur 3 exécutions : 1 slice touchée 4 % du temps, contre 5 à 6 slices touchées 8 à 20 % du temps.
- *Déduit :* le réactif corrige après avoir constaté la file. MAPE-K demande au jumeau si l'allocation en place va violer un SLA pour la demande lissée, et agit avant la saturation.
- *Mesuré :* le prix est un p95 plus élevé pour XR en régime établi (environ 3,4 ms contre 1 ms), toujours dans son SLA (15 ms). Le glouton alloue au plus juste là où le réactif laisse 15 % de marge.
- *Mesuré :* le jumeau **rejette environ un plan sur quatre** (11 à 12 sur 44 à 45 cycles), parce qu'il ne prévoit aucune amélioration. Il agit donc réellement comme garde-fou, et ne valide pas tout automatiquement.
- *Mesuré :* un cycle complet dure environ 31 ms, dont 19 ms pour l'actionnement HTB (appel HTTP + `tc`). C'est compatible avec une boucle « near-RT » (10 ms à 1 s, ordre de grandeur O-RAN, **à vérifier** avant citation), mais pas avec une boucle temps réel inférieure à 10 ms.

### Limites v2
- Un seul scénario (AT6-bis). La période de 2 s a été choisie, pas optimisée. Il n'y a pas eu d'exécution avec un jumeau volontairement faux pour tester le garde-fou.
- « AI-native » au sens d'une boucle autonome **modèle + optimiseur + vérification**. Le modèle du jumeau est calibré, pas appris par apprentissage profond.
- Les fichiers v1 (`closed_loop_ai.py`, interface `dummy`, latence calculée) restent présentés ci-dessous à titre historique. Leurs chiffres ne sont pas mesurés (voir la bannière).

---

**Date** : 19/11/2026  
**Atelier** : AT26  
**Statut** : Terminé (preuves : `/home/ubuntu/at26/captures/at26_results.txt`, `/home/ubuntu/at26/closed_loop_metrics.csv`)

---

---

> **ARCHIVE v1 (sections 1 à 8), conservée pour la traçabilité, à ne pas citer comme résultat.** Ces sections décrivent la version simulée du 2026-11 : latence calculée par une formule, `tc` sur une interface dummy, prédicteur kNN de l'AT24 v1 (478 échantillons). Les résultats valides sont ceux de la section 0 (v2 mesurée), de l'AT6-bis et de l'AT13 v2. Audit de cohérence du 08/12/2026, constat C5.

## 1. Objectifs de l'atelier

1. Concevoir et déployer une boucle de contrôle fermée autonome (**Closed-Loop Control**) AI-native conforme aux architectures 6G / O-RAN Near-RT (modèles MAPE-K et OODA).
2. Intégrer les modèles d'intelligence artificielle développés en **AT24** (classification de congestion kNN natif) et **AT25** (détection d'anomalies par règles expertes et seuils QoS SLA).
3. Mettre en œuvre une actuation dynamique concrète au niveau du noyau Linux via **Traffic Control (`tc` qdisc TBF)** pour moduler en temps réel les quotas de bande passante alloués aux différentes tranches réseau (URLLC, eMBB, mMTC).
4. Évaluer et quantifier rigoureusement le gain de performance entre une configuration statique classique (baseline fixe) et la boucle dynamique fermée AI-native sur 15 cycles d'un scénario de charge variable.
5. Valider la conformité temporelle de la boucle de contrôle (< 100 ms cible Near-RT RIC / O-RAN).

---

## 2. Architecture de la boucle fermée AI-native (MAPE-K / OODA)

La boucle fermée est articulée autour de 4 phases séquentielles exécutées à chaque cycle d'observation :

```
                  ┌────────────────────────────────────────┐
                  │ 6G Network Slice (Kernel TC Interface) │
                  └───────────────────▲────────────────────┘
                                      │ Actuation (tc change)
                        [E] EXECUTE   │
                  ┌───────────────────┴────────────────────┐
                  │ Actuation dynamique : tc qdisc tbf     │
                  │ Rate reallocation & queue management   │
                  └───────────────────▲────────────────────┘
                                      │ Action de contrôle
                        [P] PLAN      │
                  ┌───────────────────┴────────────────────┐
                  │ Optimisation sous contraintes SLA     │
                  │ Boost / Reallocate / Hold / Scale-Down │
                  └───────────────────▲────────────────────┘
                                      │ Alerte congestion
                        [A] ANALYZE   │
                  ┌───────────────────┴────────────────────┐
                  │ Inférence IA native (kNN k=5, AT24)    │
                  │ + Vérification SLA experte (AT25)      │
                  └───────────────────▲────────────────────┘
                                      │ Télémétrie brute
                        [M] MONITOR   │
                  ┌───────────────────┴────────────────────┐
                  │ Collecte télémétrique temps réel       │
                  │ Throughput, Latency, Loss, CPU, Jitter │
                  └───────────────────▲────────────────────┘
                                      │
                  ┌───────────────────┴────────────────────┐
                  │ Flux de trafic multi-tranches 6G       │
                  └────────────────────────────────────────┘
```

### Rôles des composants :
- **Monitor (M)** : Échantillonne l'état instantané du trafic (débit entrant, latence observée, taux de perte de paquets, utilisation CPU, gigue).
- **Analyze (A)** : Exécute le classifieur kNN natif ($k=5$) sur les 6 métriques clés pour prédire la congestion (`is_congested`) et vérifie le respect des seuils de SLA (URLLC : latence < 2.0 ms ; eMBB : perte < 0.05%).
- **Plan (P)** : Calcule l'allocation optimale de bande passante $\Delta BW$ nécessaire pour résorber la congestion tout en évitant le gaspillage de spectre (politiques `BOOST_REALLOCATE`, `HOLD_OPTIMAL`, `RELEASE_SCALE_DOWN`).
- **Execute (E)** : Applique la nouvelle configuration au moteur de QoS du noyau Linux via `sudo tc qdisc change dev dummy-6g root tbf rate ...`.

---

## 3. Procédure et Scénario d'Évaluation

### 3.1. Environnement technique
- **Hôte** : VM principale `6G-team` (Ubuntu 24.04 LTS, IP privée `172.31.41.25`, IP publique `16.171.171.2`).
- **Dataset source** : `/home/ubuntu/at14/dataset_6g_telecom.csv` (478 échantillons d'entraînement pour le modèle kNN).
- **Interface réseau d'expérimentation** : `dummy-6g` créée dynamiquement avec `ip link add dummy-6g type dummy`.
- **Mécanisme QoS** : Linux Traffic Control Token Bucket Filter (`tbf`) gérant le débit, la rafale (`burst`) et la latence tampon (`lat`).
- **Script d'orchestration** : `/home/ubuntu/at26/closed_loop_ai.py` (Python standard library exclusif).

### 3.2. Scénario de trafic (15 cycles)
Le scénario applique une séquence déterministe de rafales de trafic simulant des conditions opérationnelles réalistes sur trois tranches de service :
1. **Cycles 1 à 5 (URLLC)** : Trafic nominal (30-45 Mbps) suivi d'une bouffée violente (110 puis 140 Mbps) et retour au calme.
2. **Cycles 6 à 10 (eMBB)** : Charge nominale (40 Mbps) suivie d'une saturation massive (160 puis 180 Mbps) avec congestion résiduelle (120 Mbps).
3. **Cycles 11 à 15 (mMTC)** : Flux de capteurs (25 Mbps) avec afflux soudain d'événements IoT (85 puis 130 Mbps) puis décrue progressive.

---

## 4. Résultats Mesurés

### 4.1. Synthèse comparative Statique vs Boucle AI-Native

| Métrique de performance | Baseline Statique (50 Mbps fixe) | Boucle Fermée AI-Native | Gain / Amélioration |
|---|---|---|---|
| **Latence moyenne** | **25.868 ms** | **1.646 ms** | **+93.64 %** |
| **Pic de latence maximal** | **45.000 ms** | **2.130 ms** | **+95.27 %** |
| **Taux moyen de perte de paquets** | **4.728 %** | **0.000 %** | **-100.0 % (zéro perte)** |
| **Cycles en état de congestion** | 13 / 15 (86.7 %) | 0 / 15 (0.0 %) | **100 % évité / résolu** |

### 4.2. Analyse temporelle de la boucle de contrôle (Budget O-RAN Near-RT)

Conformément à la règle AGENTS.md §8, trois exécutions complètes ont été menées sur la machine réelle.

| Phase de la boucle MAPE-K | Exécution 1 | Exécution 2 | Exécution 3 | Moyenne 3 runs |
|---|---|---|---|---|
| **Monitor (Télémétrie)** | 0.001 ms | 0.001 ms | 0.001 ms | **0.001 ms** |
| **Analyze (Inférence IA kNN)** | 0.504 ms | 0.480 ms | 0.497 ms | **0.494 ms** |
| **Plan (Calcul d'optimisation)** | 0.005 ms | 0.004 ms | 0.005 ms | **0.005 ms** |
| **Execute (Actuation Linux TC)** | 5.093 ms | 4.944 ms | 5.046 ms | **5.028 ms** |
| **Temps de cycle TOTAL** | **5.603 ms** | **5.430 ms** | **5.549 ms** | **5.527 ms** |
| **Temps de cycle Min / Max** | 0.463 / 7.574 ms | 0.399 / 9.027 ms | 0.474 / 7.122 ms | **0.445 / 7.908 ms** |
| **Conformité O-RAN (< 100 ms)** | ✅ Conforme | ✅ Conforme | ✅ Conforme | **~18× sous le seuil critique** |

### 4.3. Détail pas-à-pas des 15 cycles (Boucle AI-Native)

| Cycle | Tranche | Charge offerte | Quota alloué | Latence mesurée | Perte | Décision OODA / MAPE-K | Durée cycle |
|---|---|---|---|---|---|---|---|
| 1 | URLLC | 30.0 Mbps | 160.0 Mbps | 1.256 ms | 0.00 % | BOOST_REALLOCATE (50->160M) | 7.014 ms |
| 2 | URLLC | 45.0 Mbps | 130.0 Mbps | 1.431 ms | 0.00 % | RELEASE_SCALE_DOWN (160->130M) | 6.668 ms |
| 3 | URLLC | 110.0 Mbps | 160.0 Mbps | 1.806 ms | 0.00 % | BOOST_REALLOCATE (130->160M) | 6.663 ms |
| 4 | URLLC | 140.0 Mbps | 175.0 Mbps | 1.930 ms | 0.00 % | BOOST_REALLOCATE (160->175M) | 6.684 ms |
| 5 | URLLC | 50.0 Mbps | 175.0 Mbps | 1.364 ms | 0.00 % | HOLD_OPTIMAL | 0.478 ms |
| 6 | eMBB | 40.0 Mbps | 145.0 Mbps | 1.553 ms | 0.00 % | RELEASE_SCALE_DOWN (175->145M) | 6.632 ms |
| 7 | eMBB | 160.0 Mbps | 200.0 Mbps | 2.130 ms | 0.00 % | BOOST_REALLOCATE (145->200M) | 6.717 ms |
| 8 | eMBB | 180.0 Mbps | 225.0 Mbps | 2.130 ms | 0.00 % | BOOST_REALLOCATE (200->225M) | 6.870 ms |
| 9 | eMBB | 120.0 Mbps | 225.0 Mbps | 1.837 ms | 0.00 % | HOLD_OPTIMAL | 0.496 ms |
| 10 | eMBB | 60.0 Mbps | 225.0 Mbps | 1.543 ms | 0.00 % | HOLD_OPTIMAL | 0.474 ms |
| 11 | mMTC | 25.0 Mbps | 195.0 Mbps | 1.191 ms | 0.00 % | RELEASE_SCALE_DOWN (225->195M) | 6.759 ms |
| 12 | mMTC | 85.0 Mbps | 120.0 Mbps | 1.829 ms | 0.00 % | BOOST_REALLOCATE (195->120M) | 7.122 ms |
| 13 | mMTC | 130.0 Mbps | 162.5 Mbps | 1.930 ms | 0.00 % | BOOST_REALLOCATE (120->162M) | 6.933 ms |
| 14 | mMTC | 40.0 Mbps | 132.5 Mbps | 1.382 ms | 0.00 % | RELEASE_SCALE_DOWN (162->132M) | 6.782 ms |
| 15 | mMTC | 30.0 Mbps | 102.5M | 1.372 ms | 0.00 % | RELEASE_SCALE_DOWN (132->102M) | 6.937 ms |

---

## 5. Analyse Technique

1. **Efficacité de l'anticipation et de la résorption** :
   - Dans le mode statique, dès que la charge dépasse 50 Mbps (cycles 3, 4, 7, 8, 9, 12, 13), les files d'attente saturent immédiatement (**buffer bloat**), entraînant une dégradation catastrophique de la latence (jusqu'à 45 ms) et des pertes de paquets atteignant 12 %.
   - Dans la boucle AI-native, l'inférence kNN couplée aux règles expertes détecte l'imminence de la rupture de SLA en moins de **0.5 ms**. La commande `BOOST_REALLOCATE` redimensionne le seau à jetons (TBF) du noyau avant que la file n'accumule un retard critique.
   - La latence maximale reste contenue à **2.13 ms** (contre 45 ms en statique), maintenant les flux URLLC dans leur budget strict de QoS.

2. **Économie de ressources et dé-allocation douce (`RELEASE_SCALE_DOWN`)** :
   - La boucle ne se contente pas d'allouer au maximum : dès que le trafic redescend (ex: cycle 2, 6, 11, 14, 15), la politique de planification libère progressivement la bande passante vers la tranche nominale, préservant la capacité spectrale globale du réseau 6G.

3. **Performance temporelle et conformité O-RAN** :
   - Le goulot d'étranglement de la boucle est l'actuation système via `subprocess.run(["sudo", "tc", ...])` (~5.0 ms), ce qui est typique des appels CLI noyau.
   - En intégrant une bibliothèque native Netlink / AF_NETLINK en C ou Python (`pyroute2`), ce temps d'actuation pourrait être réduit à moins de 0.2 ms.
   - Quoi qu'il en soit, le temps moyen total de **5.527 ms** se situe très largement sous la cible de 100 ms imposée par les spécifications O-RAN pour les boucles Near-RT RIC.

---

## 6. Limites

1. **Actuation par interface synthétique dummy** :
   - L'actuation a été opérée sur une interface `dummy-6g` couplée aux paramètres réels de `tc tbf` pour ne pas perturber les tunnels GTP-U (`ogstun`) et le trafic de contrôle d'Open5GS.
2. **Modèle kNN mémoire sans KD-tree** :
   - L'inférence kNN actuelle parcourt séquentiellement les 478 vecteurs d'apprentissage ($O(N)$). Bien que très rapide sur ce volume (~0.49 ms), un déploiement massif nécessiterait une structure arborescente (KD-Tree / Ball-Tree) ou une régression logistique quantifiée.
3. **Hypothèse de bande passante globale disponible** :
   - La fonction de planification suppose qu'une réserve de bande passante physique est mobilisable lors des pics sans créer de famine sur d'autres tranches prioritaires non modélisées.

---

## 7. Incidents

| Incident | Cause | Parade |
|---|---|---|
| Échec initial lors du transfert PowerShell du script | Caractères quotes et syntaxe heredoc mal interprétés par PowerShell local | Encodage Base64 du script Python côté local et décodage direct sur la VM via `base64 -d` |
| Surcharge potentielle lors des pics eMBB | Trafic offert à 180 Mbps dépassant la capacité nominale | Introduction d'un multiplicateur d'allocation adaptatif `max(load * 1.25, 120.0)` avec plafond dynamique |

---

## 8. Preuves et Fichiers Produits

- **Script principal** : `/home/ubuntu/at26/closed_loop_ai.py`
- **Preuve brute textuelle** : `/home/ubuntu/at26/captures/at26_results.txt`
- **Dataset des métriques détaillées** : `/home/ubuntu/at26/closed_loop_metrics.csv`
- **Livrable de référence** : `/home/ubuntu/6G/documentation/AT26-livrable.md`

---

*Atelier AT26 — Projet Fédérateur 3 (Réseau 6G) — 19/11/2026*  
*Statut : **Terminé** (preuves vérifiées sur VM 6G-team)*