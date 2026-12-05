# AT28 : projet intégrateur, démonstration de bout en bout de la plateforme 6G émulée

**Statut :** Terminé, v2 (démo finale intégrant tous les ateliers, section 0, preuve : `at28v2/captures/synthese.md`) ; v1 : preuve `at28/captures/demo_20261203_2311_r1`, `_r2`, `demo_emprunt_r1`, `_r2`)
**Date :** 2026-12-03/04
**Machines :** `6g` (orchestration, jumeau `6g-twin`, solveurs), `vmcp` (cœur Open5GS), `vmran` (gNB + 11 UE UERANSIM, agent RAN), `vmupf` (UPF, cellule émulée, capteur `6g-sec`)

> Rappel d'honnêteté : Open5GS et UERANSIM sont des composants 5G. Les capacités « 6G » (8 slices, jumeau temps réel, optimisation QUBO/QAOA, sécurité par slice) sont **émulées** par les couches ajoutées dans les ateliers AT6-bis, AT20, AT22 et AT27.

---

## 0. Version 2 (2026-12-05) : démonstration finale, tous les ateliers sur une seule ligne de temps

**Statut v2 :** Terminé (preuve : `at28v2/captures/synthese.md`, `synthese.json`, et 4 exécutions `demo_20261205_1354_integre_r1`, `demo_20261205_1358_integre_r2`, `demo_20261205_1401_base_r1`, `demo_20261205_1405_base_r2`)

### Objectif
La v1 enchaînait 4 phases. La v2 rejoue en **180 s, sur les machines réelles**, une journée réseau où chaque atelier intervient à son moment. Elle compare deux systèmes face aux **mêmes événements** :
- **integre** : le système « 6G » complet ;
- **base** : la référence « 5G », avec slicing statique, sans prédiction, sans jumeau et sans mitigation automatique.

### Scénario et ateliers mobilisés

| Temps | Événement | Ateliers et rôle dans le mode integre |
|---|---|---|
| 0-20 s | nominal, 8 slices, 11 UE réels | AT6-bis (8 slices). Cerveau : boucle MAPE-K AT26 v2, cycle de 2 s, sur le jumeau AT20 v3 |
| 20-45 s | un convoi de 24 véhicules franchit la frontière. Chaque véhicule entré ajoute 0,8 Mbit/s réels à V2X et à XR | prédicteur AT18 v2 : charge annoncée à 3 s, transmise à MAPE-K (préparation AT19) |
| 45-100 s | crise : eMBB à 200 Mbit/s en TCP ×4, HDLLC à 15 et ISAC à 8 Mbit/s, sur la cellule de 100 Mbit/s | plan par glouton marginal AT22 v2 vérifié par le jumeau, puis contrôle par la résolution **exacte** du QUBO |
| 75-100 s | incident : test de charge montante de 12 Mbit/s sur mMTC | capteur AT27 v2 (alerte `slice_flood`), puis limiteur automatique à 2 Mbit/s (integre seulement) |
| 100-125 s | passage sur une liaison satellite LEO : netem de 26 ± 2 ms sur le GTP-U montant de vmran | AT17 v2 |
| 126-165 s | mobilité : une UE de test passe 2 fois d'un gNB réel à l'autre (vmran ↔ 6g) | AT15 v2 |
| 0-180 s | sonde V2X V2N2V à 50 Hz, latence une voie, via le serveur côté UPF | AT16 v2 |

- Scripts : `at28v2/demo_finale.py` (orchestrateur, sur 6g) et `at28v2/vmran_actions.py` (sonde V2X, satellite et mobilité, sur vmran). Ils démarrent avec la même heure T0 (horloges chrony, écart inférieur à 0,1 ms).
- Analyse : `at28v2/analyse_demo.py`. Le dashboard du jumeau (`http://<6g>:8090/`, tunnel SSH) affiche la démo en direct.

### Résultats (mesurés, 2 exécutions par mode)

**SLA tenus sur 8 slices** (p95 médian de la phase ≤ SLA ; eMBB à 200 Mbit/s sur 100 ne peut jamais tenir, le maximum atteignable est donc 7) :

| Phase | integre r1 / r2 | base r1 / r2 |
|---|---|---|
| 1 nominal | 7 / 7 | 7 / 7 |
| 2 convoi | **7 / 7** | 5 / 5 |
| 3 crise | **7 / 7** | 4 / 4 |
| 4 incident sécurité | **7 / 7** | 4 / 4 |
| 5 satellite LEO | 1 / 1 | 1 / 1 |
| 6 mobilité | **7 / 7** | 5 / 5 |
| 7 retour | **7 / 7** | 5 / 5 |

**V2X de véhicule à véhicule via le réseau (sonde 50 Hz, latence une voie p50 / p95 en ms, messages livrés) :**

| Phase | integre r1 ; r2 | base r1 ; r2 |
|---|---|---|
| nominal | 0,51 / 0,99, 100 % ; 0,52 / 1,00, 100 % | 0,47 / 0,94, 100 % ; 0,47 / 0,83, 100 % |
| convoi | 0,51 / 0,97, 100 % ; 0,53 / 1,01, 100 % | 371 / 375, **78,8 %** ; 372 / 376, **76,9 %** |
| crise | 0,51 / 1,02, 100 % ; 0,52 / 1,04, 100 % | 373 / 376, **68,9 %** ; 373 / 376, **70,7 %** |
| satellite LEO | 26,5 / 28,4, 100 % ; 26,6 / 28,4, 100 % | 398 / 402, 72,6 % ; 399 / 402, 69,7 % |
| mobilité | 0,52 / 1,12, 100 % ; 0,52 / 1,11, 100 % | 371 / 375, 67,5 % ; 372 / 375, 67,9 % |
| total sur 180 s | 9001 / 9001 envoyés reçus (×2) | 6639 et 6623 / 9001 |

**Briques (integre r1 ; r2) :**
- MAPE-K : 90 cycles, cycle médian 28,4 et 29,0 ms, 64 actions appliquées, 25 plans rejetés par le jumeau (dans les deux exécutions).
- QUBO, résolution exacte contre glouton au début de la crise : utilités 36,264 / 36,264 et 36,258 / 36,258, **ratio 1,0**.
- Capteur AT27 : alerte en 2,29 et 4,29 s, limiteur actif en 3,02 et 5,02 s (en mode base, alerte en 2,34 et 2,36 s, sans action).
- Mobilité (4 exécutions) : 2 transitions sur 2 à chaque fois, IP conservée, changement de cellule en 4,0 à 4,5 s, interruption du ping de 4,0 à 4,6 s.

### Analyse
- *Mesuré :* face aux mêmes événements, le système intégré tient **7/7 SLA atteignables dans toutes les phases sauf la phase satellite**. La référence tombe à 4/8 en crise et à 5/8 pendant et après le convoi : le trafic des véhicules dépasse les quotas statiques de V2X et de XR.
- *Mesuré :* pour la sécurité routière (V2X), la référence perd **21 à 33 %** des messages, avec environ 375 ms de file. Le système intégré livre 100 % des messages en environ 1 ms (p95), y compris en crise, pendant l'incident et pendant la mobilité.
- *Mesuré :* sur satellite LEO, les 26 ms de propagation **ne sont pas compressibles**. Les deux modes passent à 1/8 SLA (seule mMTC, SLA de 100 ms, tient), et V2X monte à 26,5 ms. C'est un résultat physique, pas un défaut de contrôle. Une slice critique ne doit pas être routée par une liaison LEO. Le contrôleur ne le décide pas aujourd'hui (limite).
- *Mesuré :* en crise, XR (mode integre) a 22 à 30 % de secondes au-dessus de 15 ms, alors que son p95 médian reste à 3,5-3,9 ms. Ce sont les transitoires du début de crise, avant que la boucle de 2 s ne réagisse. En base, XR est hors SLA 100 % du temps.
- *Non démontré :* l'effet propre du limiteur de sécurité sur les autres slices. Le test de charge montante de 12 Mbit/s ne dégrade pas les SLA mesurés (descendants) en mode base. La v2 démontre la chaîne détection → action automatique (3 à 5 s), pas un gain de SLA dû à cette action.
- *Mesuré :* la mobilité (environ 4 s d'interruption, RLF + re-sélection, voir AT15 v2) est **identique** dans les deux modes. Le handover de UERANSIM n'est pas piloté par la couche 6G.

### Limites v2
- Un seul scénario de 180 s, 2 exécutions par mode. Les graines du convoi sont fixes (SEED = 1).
- Le satellite est émulé par netem (pas de constellation ni de handover satellite) ; la mobilité se fait par perte de couverture (pas de handover N2/Xn).
- L'UE de test de mobilité utilise la slice V2X : son trafic ping (100 Hz) s'ajoute à V2X pendant 126-165 s, dans les deux modes.
- Le jumeau compte 12 sessions au lieu de 11 après le crash du RAN de 13:50 (session orpheline côté cœur). Cela n'a aucun effet sur les mesures, qui portent sur les UE actives.

### Incidents v2

| Incident | Cause | Parade |
|---|---|---|
| 1re exécution arrêtée à t = 61 s (IndexError) | les trajectoires du prédicteur AT18 ne sont définies que pour t = 0..60 s | `demo_finale.py` borne t à 60 s (convoi entièrement passé à 34 s). Exécution renommée `demo_20261205_1347_ECHEC_networkd_predicteur` |
| gNB A et 6 UE plantés à t = 100 s (« sendto failed: Network is unreachable ») | la création de la qdisc prio/netem (1er chargement de `sch_netem` après le démarrage) a fait **planter systemd-networkd** (segfault, 13:50:03), d'où une coupure réseau brève | file `prio` + netem posée **une fois, RAN arrêté** (`vmran_actions.py preparer`, délai 0). Pendant la démo, uniquement `tc qdisc change` (testé sans plantage). RAN relancé, 11 sessions |
| événement « mitigation_retiree » répété chaque seconde (r1) | la valeur `"retire"` était évaluée comme vraie | test `is True`, corrigé avant r2 |
| mises à jour automatiques Ubuntu prévues pendant la démo | timers `apt-daily-upgrade` | journaux vérifiés : aucun paquet à installer (vmcp 13:47, vmran). Aucun redémarrage des NF utilisées (AMF/SMF de vmcp, UPF de vmupf actif depuis 13:45) pendant les 4 exécutions. `hssd`/`pcrfd` (4G) et l'UPF de l'hôte 6g redémarrent en boucle (connu depuis l'audit du 03/12, non utilisés) |

---

## 1. Objectif

Montrer, sur les machines réelles et dans une seule exécution automatisée, la chaîne complète **observer → prédire → décider → appliquer → protéger → vérifier** :

1. le réseau 5G réel porte 8 slices 6G (AT6-bis) ;
2. le jumeau numérique les observe en temps réel et prédit les violations de SLA (AT20) ;
3. l'allocation optimale est calculée (QUBO exact, glouton marginal, QAOA simulé en option : AT22) puis appliquée à la cellule ;
4. une surcharge anormale d'une slice est détectée et limitée automatiquement (AT27) ;
5. le réseau est remis dans son état initial.

## 2. Architecture

```
 6g : at28_demo.py ──HTTP──> 6g-twin (127.0.0.1:8090)  : état, what-if, application, calibration
            │                      │ 1 Hz
            │                      ├── agent RAN  vmran:9100 (sondes RTT par slice, trafgen)
            │                      ├── agent UPF  vmupf:9100 (cellule HTB 100 Mbit/s, files, rejets)
            │                      └── agent CP   vmcp:9100  (sessions par S-NSSAI, NF)
            ├── qubo_slices.py / qaoa_sim.py (AT22)
            └──HTTP──> 6g-sec vmupf:9101 (alertes, limiteur nft par slice ; API limitée à 127.0.0.1 et 6g)
```

## 3. Procédure (`at28/at28_demo.py <dossier> --phase 25 [--emprunt] [--qaoa]`)

| Phase | Durée | Action |
|---|---|---|
| A nominal | 25 s | charge nominale des 8 slices, slicing statique AT6-bis |
| B crise statique | 25 s | charge de crise (eMBB 200, XR 30, V2X 20, HDLLC 15 Mbit/s…), configuration statique inchangée |
| C crise optimisée | 25 s | demande mesurée → QUBO exact + glouton marginal (+ QAOA p=1 si `--qaoa`) → allocation appliquée à la cellule |
| D incident | 25 s | la slice mMTC passe de 0,5 à 12 Mbit/s : alerte `slice_flood`, limiteur nft à 2 Mbit/s |
| E remise à zéro | — | flux arrêtés, limiteur retiré, cellule remise en statique |

- Variante **partition stricte** : `rate = ceil = allocation`. Une slice ne peut pas dépasser sa part, même si de la capacité est libre.
- Variante **emprunt** (`--emprunt`) : `rate = allocation`, `ceil = capacité de la cellule`. L'allocation QUBO devient une **garantie** et la capacité non consommée est prêtée par priorité (HTB).
- 2 exécutions par variante. Sorties : `timeline.jsonl` (1 ligne/s), `resume.json`, `resume.md`.
- Indicateur : nombre de slices dont le **p95 du RTT** sur la phase respecte le SLA.

## 4. Résultats (mesurés)

### 4.1 SLA tenus par phase

| Variante, exécution | A nominal | B crise statique | C crise optimisée | D incident |
|---|---|---|---|---|
| Partition stricte r1 (avec QAOA) | 7/8 | 4/8 | 6/8 | 6/8 |
| Partition stricte r2 | 7/8 | 4/8 | 6/8 | 6/8 |
| Emprunt r1 | 7/8 | 4/8 | **7/8** | **7/8** |
| Emprunt r2 | 7/8 | 4/8 | **7/8** | **7/8** |

### 4.2 Détail des slices qui changent (p95 RTT, débit reçu)

| Slice (SLA) | B statique | C stricte r1 / r2 | C emprunt r1 / r2 |
|---|---|---|---|
| V2X (10 ms) | 386 ms KO, 7,46 Mbit/s | 1,42 / 1,45 ms OK, 20 Mbit/s | 0,81 / 0,62 ms OK, 20 Mbit/s |
| ISAC (8 ms) | 385 à 386 ms KO | 0,84 / 0,87 ms OK | 0,51 / 0,56 ms OK |
| XR (15 ms) | 141 ms KO, 20,5 Mbit/s | **155 / 155 ms KO**, 18,7 Mbit/s | **1,64 / 1,81 ms OK**, 30 Mbit/s |
| eMBB (20 ms) | 133 à 135 ms KO, 23,1 Mbit/s | 690 / 676 ms KO, 4,6 à 4,8 Mbit/s | 217 / 217 ms KO, 14,6 Mbit/s |
| URLLC, mMTC, HMTC, HDLLC | OK | OK | OK |


- eMBB (200 Mbit/s demandés sur une cellule de 100 Mbit/s) ne peut tenir 20 ms dans aucune variante : c'est la slice sacrifiée, de priorité la plus basse après mMTC dans la fonction d'utilité.
- Allocation choisie (identique dans les 4 exécutions) : eMBB 5, URLLC 5, mMTC 5, V2X 25, HMTC 5, HDLLC 25, XR 20, ISAC 10 Mbit/s. Glouton marginal = exact (utilité 35,340).

### 4.3 Décision

| | r1 stricte | r2 stricte | r1 emprunt | r2 emprunt |
|---|---|---|---|---|
| Temps de décision | 11,85 s (dont QAOA 10,1 s) | 0,18 s | 0,19 s | 0,18 s |
| QAOA p=1 (meilleur tir) | ratio 0,9724 (XR 5, mMTC 10 Mbit/s) | non lancé | non lancé | non lancé |
| Violations prédites par le jumeau en B | eMBB, V2X, XR, ISAC | idem | idem | idem |

Les 4 violations prédites en B sont exactement les 4 violations mesurées en B (4/8).

### 4.4 Incident (phase D)

| Exécution | Détection `slice_flood` | Limiteur actif | Paquets rejetés par le limiteur mMTC |
|---|---|---|---|
| Stricte r1 | +1,89 s | +2,04 s | 6874 |
| Stricte r2 | +4,16 s | +5,04 s | 5949 |
| Emprunt r1 | +1,58 s | +2,05 s | 6872 |
| Emprunt r2 | +1,85 s | +2,04 s | 6872 |

Pendant l'incident, les autres slices gardent leur SLA (6/8 et 7/8 comme en C). Les ACL N3/N4 n'ont rien rejeté (compteurs à 0) : seul le trafic légitime de vmran et vmcp circulait.

## 5. Analyse

- **Le slicing seul ne suffit pas en crise** : la configuration statique tient 4/8 SLA. Le jumeau prédit correctement lesquelles tombent.
- **L'optimisation apporte +2 SLA en partition stricte** (6/8) et **+3 avec emprunt** (7/8). La différence vient de XR : en partition stricte, XR est plafonnée à 20 Mbit/s pour 30,7 demandés, alors que HDLLC n'utilise que 15 de ses 25 Mbit/s. L'emprunt HTB redonne cette capacité inutilisée à XR, qui passe de 155 ms à moins de 2 ms. eMBB en profite aussi (14,6 au lieu de 4,7 Mbit/s).
- Conclusion (déduite des 4 exécutions) : **un QUBO par blocs fixes est un bon calcul de garanties, pas un bon partage final**. La combinaison « garanties optimisées + emprunt » est celle à retenir. C'est cohérent avec le contrôleur dynamique v2 de l'AT6-bis (7/8 aussi).
- Le QAOA ne change pas la décision : son meilleur tir (ratio 0,972) donne moins de débit à XR que l'optimum exact, et il coûte 10 s contre moins de 0,2 s pour le glouton marginal (voir AT22).
- La détection de l'incident prend 1,6 à 4,2 s. Elle dépend de la fenêtre de mesure du capteur (débit moyen sur quelques secondes) : la valeur de 4,16 s en stricte r2 n'a pas été expliquée.

## 6. Limites

- Cellule **émulée** (HTB 100 Mbit/s sur N3 de l'UPF), pas de canal radio ni de mobilité.
- Charges synthétiques (trafgen UDP à débit constant, TCP pour eMBB). Un seul scénario de crise, 2 exécutions par variante.
- QAOA **simulé** sur CPU, sans bruit.
- L'incident est une surcharge de volume d'une slice légitime (test de charge). Aucune attaque protocolaire n'a été réalisée : l'AT27 reste strictement défensif.
- La remise à zéro (E) est vérifiée par l'état des agents, pas par une nouvelle mesure complète.

## 7. Incidents

| Incident | Cause | Parade |
|---|---|---|
| XR en violation après « optimisation » (155 ms) | partition stricte : capacité réservée et non consommée (HDLLC) perdue | variante `--emprunt` (ceil = capacité) : XR à 1,6 à 1,8 ms |
| Arrêt de flux en HTTP 400 pendant les enchaînements | sockets pas encore fermées (agent RAN) | `stop_flow` attend la fermeture (AT6-bis) |
| Pertes UDP dans l'UPF faussant les mesures | tampon d'envoi UDP partagé de l'UPF (212 Ko) | sysctl `wmem` 16 Mo (AT6-bis §6) |

## 8. Reproduire

```
ssh 6g
python3 ~/6G/at28/at28_demo.py ~/6G/at28/captures/demo_X --phase 25 --emprunt [--qaoa]
```

Prérequis : `6g-twin` actif sur 6g, agents `6g-agent` actifs sur les 3 VM, `6g-sec` actif sur vmupf, 11 sessions UE (`start-ran-6g.sh` sur vmran). Scripts d'enchaînement : `at28/run-validations.sh` (AT20 et AT22) et `at28/run-chaine.sh`.
