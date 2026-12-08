# Audit de cohérence inter-ateliers (AT1 à AT28) : 08/12/2026

**Objet.** Vérifier que les ateliers forment une chaîne cohérente : les sorties d'un atelier doivent correspondre aux entrées et aux besoins des suivants, et les paramètres techniques doivent être les mêmes partout.

L'audit du 05/12 vérifiait que chaque chiffre se reproduit. Celui-ci vérifie la **continuité** et l'**homogénéité**.

**Méthode.** Pour chaque atelier, j'ai comparé :
- ce que demande l'énoncé ;
- ce que consomme et produit le code ;
- les paramètres réellement en place sur les machines (lus le 08/12 entre 09:50 et 10:40 UTC, VM redémarrées le matin).

Statut des valeurs : **M** = mesuré ou lu sur machine ; **D** = déduit.

## 1. Socle commun : cohérent (M)

| Paramètre | Catalogue `/etc/6g/slices.yaml` | AMF / NSSF (vmcp) | SMF (vmcp) | UPF (vmupf) | Abonnés MongoDB (6g) | UE (vmran) |
|---|---|---|---|---|---|---|
| Slices | 8 (SST 1 à 6, plus SST 1/SD 2 et SST 2/SD 2) | 8 S-NSSAI identiques | 8 sessions/DNN | 8 `ogstun` à `ogstun8`, tous UP | 8 abonnés mono-slice, plus `…009` (multi : 1+2+4) et `…010` (mobilité AT15, V2X) | 9 configurations, mêmes S-NSSAI et DNN |
| Sous-réseaux | 10.45 à 10.52.0.0/16 | – | identiques | identiques | – | – |
| 5QI / ARP | 9/8, 69/1, 8/12, 79/2, 70/5, 80/3, 7/6, 69/4 | – | – | – | identiques | – |
| AMBR DL/UL (Mbit/s) | 200/100, 20/20, 5/5, 30/30, 50/50, 150/80, 150/50, 30/30 | – | – | – | identiques | – |
| Cellule | 100 Mbit/s (HTB sur N3) | – | – | appliquée par l'agent UPF | – | – |

Les ateliers construits **sur ce socle** se suivent correctement (M sur les captures, D pour l'enchaînement) :
- AT6-bis → AT19, AT20, AT22, AT26, AT28 : mêmes 8 slices, même capacité, mêmes SLA ;
- AT15 → AT16 : l'IMSI `…010` est sur la slice V2X ;
- AT18 → AT19 → AT28 : mêmes trajectoires de convoi ;
- AT20 → AT22 et AT26 : le jumeau sert de modèle d'utilité et de prévision ;
- AT17 et AT27 → AT28.

## 2. Incohérences et manques

| # | Gravité | Atelier(s) | Constat (preuve) | Conséquence |
|---|---|---|---|---|
| C1 | **Majeure** | AT14 → AT24, AT25 (et AT12, AT23) | Le dataset AT14 ne connaît que **3 slices** (eMBB/URLLC/mMTC), alors que la plateforme en a 8 depuis AT6-bis. Ses sources sont l'ancien banc AT5/AT6 (cœur de l'hôte, aujourd'hui remplacé), AT12 et AT13. Dans `at14/build_dataset.py` : gigue et CPU **écrits en dur** (`cpu_usage_pct: 98.5` « d'après rapport AT5 », `86.5`, `jitter_ms: 0.52`) ; CPU des lignes AT13 **calculé par formule** (`25 + lat×8,5 + pertes×15`) ; étiquette `is_congested` fixée par **des seuils différents selon la source** (lat > 2 ; > 1,8 ; > 2,8 ms…), à partir des colonnes mêmes qui servent de variables | AT24 et AT25 apprennent sur un monde à 3 slices qui n'existe plus, avec des colonnes partiellement fabriquées et des étiquettes recalculables depuis les variables (fuite de cible). Leurs résultats ne s'appliquent pas à la plateforme utilisée par AT26 et AT28 |
| C2 | **Majeure** | AT13 | Le nœud E2 produit ses métriques par `random.uniform(0.8, 4.5)` (latence), `random.uniform(60, 120)` (débit), `random.uniform(0, 0.5)` (pertes) (ConfigMap `e2node-script`) ; les actions de l'xApp (`THROTTLE`, `BOOST`) ne sont appliquées à rien | Le RIC décide sur du bruit aléatoire et sans effet sur le réseau, alors que l'énoncé demande « observer l'impact sur les performances ». De plus, ces lignes aléatoires représentent 100 des 597 lignes du dataset AT14 |
| C3 | Moyenne | AT21 | La blockchain contient 164 blocs, enregistrés **le 22/11 seulement** (08:58 à 09:15), sur l'ancien banc. Types : `QOS_METRIC`, `AMF_DECISION`, `UE_AUTH`. **Aucune décision d'orchestration**, alors que l'énoncé (étape 5) en demande | La traçabilité ne couvre ni les contrôleurs AT6-bis/AT26, ni les mitigations AT27, ni les 8 slices |
| C4 | Moyenne | AT23 | Le LLM n'est alimenté par aucune mesure de la plateforme. Le moteur de secours renvoie des phrases figées et fausses : « ~500 Mbps en UDP », « URLLC cible < 1 ms (vs 1 ms en 5G) », `uesimtun0` | L'énoncé demande de comparer les propositions générées aux configurations réelles : ce n'est pas fait |
| C5 | Moyenne | AT26 (livrable) | §0 décrit la v2 (MAPE-K plus jumeau, 8 slices) ; §1 à §8 décrivent encore la v1 (« kNN AT24 », « dataset AT14, 478 échantillons ») sans être marqués comme obsolètes | Le livrable se contredit |
| C6 | Moyenne | AT9 | Aucune image n'a été construite : les CNF tournent sur `python:3.11-alpine` et `alpine:latest` avec des scripts en ConfigMap ; aucune image Docker locale | L'étape « créer les images » de l'énoncé n'est pas couverte |
| C7 | Faible | AT8 | Pas d'HPA, alors que metrics-server est déployé ; passage à l'échelle manuel (déjà requalifié le 05/12) | L'étape « augmentation de charge → mise à l'échelle » n'est pas automatique |
| C8 | Faible | AT12 | Le classifieur kNN Edge/Cloud a 3 classes (eMBB/URLLC/mMTC) | Il n'est pas aligné sur le catalogue à 8 slices |
| C9 | Faible | AT1 | ns-3 n'est pas installé. Le rôle de « simulateur approprié » est tenu par UERANSIM (radio), netem (NTN, AT17) et le jumeau (AT20) | À justifier explicitement dans le rapport, pas d'installation inutile (AGENTS §4) |
| C10 | Faible | AT4, AT5, AT7 | AT4 et AT5 ont tourné sur l'ancien cœur de l'hôte, aujourd'hui remplacé par AT6-bis. Le banc LXD de l'AT7 partage l'abonné `…001` (AMBR AT6-bis) | Le rapport doit présenter ces ateliers comme des étapes historiques, dépassées par le banc réparti |
| C11 | Faible | Documentation | Pas de livrable dédié pour AT3, AT4, AT5, AT8, AT9, AT11 dans `documentation/` (seulement `avancement.md`). Fichiers `.bak-*`, `-v1` et doublons dans `documentation/` | Dispersion : à traiter au nettoyage et dans le rapport |
| C12 | Moyenne | AT21 (sécurité) | Clé HMAC unique **écrite en dur** dans `at21/blockchain.py` (`SECRET_KEY = b"6G-AT21-…"`), donc publique dans le dépôt : n'importe qui peut forger un bloc valide | L'intégrité affirmée par la v1 ne résiste pas à un attaquant qui lit le dépôt |
| C13 | Moyenne | AT12 (audit du 05/12) | La mesure « depuis l'UE » liait seulement l'adresse source (`source_address=10.45.x`). `ip route get 172.31.47.81 from 10.45.0.7` → `dev enp39s0` : le trafic ne passait **pas** par le tunnel GTP | Les chiffres « UE (chemin 5G) » du 05/12 ne mesurent pas le chemin UE → gNB → UPF |

## 3. Plan de corrections proposé (à valider)

| # | Correction | Données | Livrables touchés |
|---|---|---|---|
| C1 | **AT14 v2** : dataset reconstruit à partir des journaux réels du jumeau (`at20v2/data/twin3_2026120[3-5].csv`) | 181 816 lignes slice×seconde, 8 slices équilibrées (22 727 chacune), 58 180 lignes de trafic actif, modes fifo/sliced/none, régimes stable/saturé. Étiquettes tirées du catalogue SLA (`rtt_p95 > lat_sla_ms`), sans seuil arbitraire | AT14 v2 (nouveau) |
| C1 | **AT24 v2** : prédire la violation de SLA à t + H (H = 5 s) à partir de l'état à t, sans les colonnes qui définissent l'étiquette ; découpage temporel apprentissage/test ; référence « persistance » | dataset AT14 v2 | AT24 v2 |
| C1 | **AT25 v2** : détection d'anomalies non supervisée (z-score robuste par slice, et une seconde méthode), évaluée contre les violations SLA et les événements AT27 ; analyse des faux positifs et faux négatifs | dataset AT14 v2 + captures AT27 | AT25 v2 |
| C2 | **AT13 v2** : nœud E2 alimenté par les agents réels (`/state` RAN et UPF, jumeau) ; l'xApp agit via `POST /alloc` de l'agent UPF ; mesure avant/après sur une vraie surcharge | plateforme | AT13 v2 |
| C3 | **AT21 v2** : enregistrement en continu d'événements réels (sessions, violations SLA, décisions des contrôleurs et du RIC, mitigations AT27) ; nouveau test d'altération | plateforme | AT21 v2 |
| C4 | **AT23 v2** : contexte réel injecté dans le prompt (état des 8 slices, catalogue) ; comparaison automatique des configurations proposées avec `slices.yaml` ; correction du moteur de secours | plateforme | AT23 v2 |
| C5 | Livrable AT26 : §1 à §8 marqués « v1 archivée » ou déplacés | – | AT26 |
| C6 | **AT9** : un Dockerfile réel (CNF), image construite, importée dans k3s, déployée et mesurée | – | AT9 |
| C7 | **AT8** : HPA réel (CPU) sur un déploiement, montée de charge, mesure de la réplication | – | AT8 |
| C8 | AT12 : réentraînement sur AT14 v2 (8 classes), puis remesure Edge/Cloud | AT14 v2 | AT12 |
| C9, C10, C11 | Justification dans le rapport ; nettoyage documentaire | – | rapport |

Chaque correction suivra la méthode AGENTS : sauvegarde, une étape à la fois, vérification, preuve dans `captures/`, au moins 2 exécutions pour les mesures, et non-régression (`verif_plateforme.py`).

## 4. État des corrections (08/12/2026, mesuré sur les machines)

Plan validé par l'utilisateur (« Tout le plan »). Chaque ligne renvoie à un livrable v2 dans `documentation/` du dépôt (VM 6g, `~/6G`). La version précédente est conservée sous le nom `-v1`.

| Constat | Correction réalisée | Résultat clé (mesuré) | Preuve |
|---|---|---|---|
| C1 | AT14 v2 : jeu de données reconstruit à partir des journaux réels du jumeau, 8 slices, labels = SLA du catalogue | 162 919 lignes, 14 épisodes ; 29,69 % de violations sur les lignes actives ; contenu identique sur 2 constructions (md5) | `at14v2/captures/build_20261208/` |
| C1 | AT24 v2 : violation à t+5 s, découpage temporel, références | Persistance F1 0,938 > gradient boosting 0,820 ; sur les transitions : GB 0,213 contre 0 ; hybride 0,888 / 0,900 | `at24v2/captures/r{1,2}` |
| C1 | AT25 v2 : vérité = perturbations injectées pendant l'AT28 | z robuste : F1 0,852, 12/12 perturbations détectées en ≤ 2 s ; IsolationForest dégénéré (documenté) | `at25v2/captures/r{1,2}` |
| C2 | AT13 v2 : nœud E2 sur les agents réels, xApp → `/alloc` de l'UPF | En crise, 6/8 SLA tenus avec le RIC contre 4/8 en statique (2 exécutions) ; cycle médian 3,2 à 3,4 ms ; 40 à 42 commandes E2 | `at13v2/captures/campagne_20261208_1013` |
| C3, C12 | AT21 v2 : événements réels, une clé HMAC par domaine hors dépôt | 93 et 83 blocs, toutes les décisions du RIC enregistrées ; 4/4 attaques détectées | `at21v2/captures/` |
| C4 | AT23 v2 : réponses calculées sur le contexte réel, plan vérifié par rapport au catalogue | Règles v2 8/8 contre v1 0/8 ; TinyLlama 0/8 sans contexte, 2/8 avec | `at23v2/captures/eval_r{1,2}` |
| C5 | Livrable AT26 : sections 1 à 8 marquées « ARCHIVE v1 » (sauvegarde `.bak-coherence`) | – | `documentation/AT26-livrable.md` |
| C6 | AT9 v2 : Dockerfile, image `cnf-slice-api:v2-cd1b47da` construite et importée dans containerd sur les 3 nœuds | Pod démarré sans téléchargement (« already present on machine ») | `at9v2/captures/` |
| C7 | AT8 v2 : HPA CPU de 1 à 4 répliques, campagne de charge | 1re décision après 21 / 26 s ; 4 répliques après 47 / 58 s ; débit de 19 à 62 req/s ; p95 de 1 510 à 390 ms ; 0 erreur | `at9v2/captures/hpa_r{1,2}` |
| C8, C13 | AT12 v2 : modèle AT24 v2 servi (8 slices) ; Edge sur vm-upf (MEC N6) ; client UE en `SO_BINDTODEVICE` | Depuis l'UE : Edge p50 1,21 à 1,24 ms contre Cloud 1,31 à 1,32 ms (3 exécutions) ; parité avec sklearn à 1e-15 près | `at12v2/captures/` |
| C9, C10 | Justifiés dans le rapport (UERANSIM, netem et jumeau à la place de ns-3 ; AT4, AT5 et AT7 présentés comme étapes historiques) | – | rapport LaTeX |
| C11 | Livrable AT8-AT9 créé ; doublons et `.bak` traités au nettoyage (liste soumise avant suppression) | – | `documentation/AT8-AT9-livrable.md` |

**Non-régression après corrections** : `verif_plateforme.py` = **18/18 OK** (08/12 11:31 UTC), preuve dans `captures/non_regression/verif_plateforme_20261208_113132.log`.

**Restes ouverts (non corrigés, assumés)** : AT3, AT4, AT5 et AT11 n'ont pas de livrable dédié (couverts par `avancement.md` et le rapport). Le namespace v1 `at13-oran-ric` est encore déployé (proposé au nettoyage).
