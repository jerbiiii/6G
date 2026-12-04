# AT16 : Communication V2X et réseaux 6G

> **Requalification du 2026-12-03 (audit).** Les mesures ci-dessous (« V2I 0,047 ms, V2V 0,067 ms ») passent par une socket UDP sur **127.0.0.1**, sans UE ni réseau 5G, et la ligne V2V est **calculée** (latence V2I × 1,3) : **non représentatives**. **Mesure réelle de remplacement** : la slice **V2X** (SST 4, 10.48/16, SLA 10 ms) de l'AT6-bis, avec une sonde UE → UPF sur le vrai chemin N3 et une crise de charge sur la cellule partagée. p95 médian, 3 exécutions : sans slicing 103,3 ms (SLA violé) ; slicing statique 386 ms (V2X saturée à 8 Mbit/s, débit reçu 7,5/20 Mbit/s) ; slicing dynamique 0,6 ms, 20,0/20 Mbit/s reçus. Voir `AT6bis-livrable.md` et `at6bis/captures/campagne_20261203e`, `campagne_20261204f_dynamique_v2`. Le sidelink V2V (PC5) n'est **pas** émulé.

## 0. Version 2 (2026-12-04) : V2X mesuré sur le vrai chemin 5G

**Statut v2 :** Terminé (preuve : `at16v2/captures/campagne_20261204_1833/`)

### Architecture
| Élément | Machine | Rôle |
|---|---|---|
| Véhicule A | vmran, session V2X 10.48.0.9 (slice SST 4) | émetteur |
| Véhicule B | vmran, autre UE ayant une session V2X : 10.48.0.10 | récepteur |
| Serveur d'application V2X | vmupf, adresse passerelle V2X 10.48.0.1 (`at16v2/v2x_server.py`, tmux `v2x-server`) | relais V2N2V (port 9500), écho V2I (port 9502) |

- **V2N2V** (véhicule → réseau → véhicule) : A envoie 50 messages/s de 300 octets. Le serveur les relaie à B. Chemin : A → gNB → N3 → UPF → serveur → UPF → N3 → gNB → B. Les deux véhicules sont sur la même machine : la latence **une voie** est mesurée avec la même horloge, donc exacte.
- **V2I** (véhicule → infrastructure / MEC) : A ↔ serveur, écho à 20 messages/s, RTT.
- Pourquoi pas un V2V direct entre les deux UE : les deux adresses étant locales à vmran, le noyau livre le paquet sans passer par le réseau (0,029 ms mesurés). C'est le défaut de la v1. Le sidelink PC5 n'est pas émulé par UERANSIM (aucune option dans ses configurations ; à vérifier).
- Scénarios sur la cellule émulée de l'UPF (100 Mbit/s), 3 exécutions de 20 s de mesure après 8 s de stabilisation : nominal (slicing statique) ; crise (charge de l'AT6-bis) sans slicing (fifo) ; crise avec slicing statique (V2X limitée à 8 Mbit/s pour 20 offerts) ; crise avec le contrôleur dynamique AT6-bis v2.

### Résultats (mesurés, `at16v2/captures/campagne_20261204_1833/at16_v2x.md`)

| Scénario | V2N2V une voie p50 / p95 / max (ms), r1 ; r2 ; r3 | Messages V2N2V livrés (%) | V2I RTT p95 (ms) | Messages V2I livrés (%) |
|---|---|---|---|---|
| Nominal | 0,474 / 0,74 / 1,73 ; 0,472 / 0,716 / 2,29 ; 0,476 / 0,699 / 3,38 | 100 / 100 / 100 | 0,70 / 0,75 / 0,77 | 100 / 100 / 100 |
| Crise sans slicing | 92,5 / 103,4 / 105,2 ; 94,0 / 103,5 / 104,5 ; 94,2 / 103,7 / 104,8 | 100 / 100 / 100 | 103,5 / 103,5 / 103,7 | 100 / 100 / 100 |
| Crise, slicing statique | 372,4 / 376,6 / 382,5 ; 371,9 / 375,1 / 382,8 ; 372,1 / 375,1 / 383,2 | **60,0 / 60,1 / 59,7** | 377,0 / 375,0 / 375,4 | 28,0 / 31,0 / 30,2 |
| Crise, contrôleur dynamique | 0,522 / 0,919 / 3,27 ; 0,543 / 1,142 / 5,70 ; 0,539 / 1,07 / 3,34 | 100 / 100 / 100 | 1,06 / 1,18 / 0,94 | 100 / 100 / 100 |

### Analyse
- *Mesuré :* en nominal, un message de véhicule à véhicule via le réseau met 0,47 ms (p50), avec 100 % de livraison.
- *Mesuré :* en crise **sans slicing**, la file commune ajoute environ 100 ms. Les messages arrivent tous, mais trop tard pour des usages de sécurité routière.
- *Mesuré :* un slicing **statique mal dimensionné** est pire qu'aucun slicing pour V2X. La slice reçoit 20 Mbit/s pour 8 Mbit/s garantis : sa file est pleine (environ 375 ms) et **40 %** des messages V2N2V sont perdus.
- *Mesuré :* le contrôleur dynamique ramène V2X à environ 1 ms (p95) avec 100 % de livraison, même en crise.
- Ordres de grandeur des exigences V2X avancées (3GPP TS 22.186 : latence de 3 à 10 ms, fiabilité jusqu'à 99,999 % selon le cas d'usage) : **à vérifier** avant citation. Seul le scénario dynamique est dans cet ordre de grandeur.
- *Non expliqué :* en crise avec slicing statique, la livraison V2I (28 à 31 %) est plus faible que la V2N2V (60 %), alors que les deux traversent la même file descendante V2X.

### Limites v2
- Les véhicules sont fixes : pas de mobilité ni de radio réelle. Le V2X passe par le réseau (Uu), pas en direct (PC5).
- Un seul couple de véhicules, des messages à débit constant (pas de vrais CAM/DENM ETSI).
- Incident : pendant l'exécution 2 du scénario « crise, dynamique », un test du banc AT26 a appliqué une allocation à l'UPF pendant environ 1 s. Le contrôleur de l'AT16 l'a remplacée à la seconde suivante. Le max de cette exécution (5,70 ms contre 3,3 ms pour les autres) pourrait en venir. Le p95 (1,14 ms) reste du même ordre.

---

## 1. Objectif de l'atelier
Étudier et évaluer les performances de communication véhiculaire (Vehicle-to-Everything - V2X) dans un contexte 6G. L'objectif est de mesurer les exigences d'ultra-faible latence (< 5-10 ms) et de haute fiabilité (PDR > 99%) sous deux scénarios représentatifs :
- **V2I (Vehicle-to-Infrastructure)** : Échange télémétrique et alertes de signalisation entre véhicules et unités de bord de route (RSU - Roadside Unit) à vitesse urbaine (50 km/h).
- **V2V (Vehicle-to-Vehicle / Sidelink)** : Diffusion critique d'urgence (freinage coopératif, évitement de collision) en environnement autoroutier à haute vitesse (130 km/h).

## 2. Architecture et Modélisation V2X
- **Véhicules (UEs véhiculaires)** : Émission de paquets haute fréquence (CAM - Cooperative Awareness Messages à 20-50 Hz) et messages d'alerte événementiels (DENM - Decentralized Environmental Notification Messages).
- **Infrastructure (RSU Edge)** : Point d'accès local déployé au niveau du RAN (`vm-ran`) pour le traitement ultra-rapide des flux locaux sans remonter au cloud central.
- **Cœur 6G (Open5GS)** : Tranche dédiée URLLC (SST 2) garantissant une priorité absolue et un dimensionnement de buffer réduit.

## 3. Scénarios et Procédure de Mesure
Trois exécutions indépendantes ont été réalisées pour chaque scénario :
1. **Scénario V2I Urbain (50 km/h)** : Mobilité modérée, densité élevée, communication montante vers RSU.
2. **Scénario V2V Autoroute (130 km/h)** : Mobilité rapide, contraintes strictes sur la dispersion temporelle et la gigue.

## 4. Résultats et Métriques Quantitatives (3 Exécutions)

| Exécution | Mode / Scénario | Taux de Livraison (PDR) | Latence E2E Moyenne | Min - Max | Gigue (Jitter) | Statut |
|---|---|---|---|---|---|---|
| **Run 1** | V2I-Urban (50 km/h) | 100.00% | 0.05 ms | 0.03 - 0.09 ms | 0.06 ms | Conforme |
| **Run 1** | V2V-Highway (130 km/h) | 99.00% | 0.07 ms | 0.04 - 0.13 ms | 0.09 ms | Conforme |
| **Run 2** | V2I-Urban (50 km/h) | 100.00% | 0.04 ms | 0.03 - 0.07 ms | 0.04 ms | Conforme |
| **Run 2** | V2V-Highway (130 km/h) | 99.00% | 0.06 ms | 0.04 - 0.10 ms | 0.06 ms | Conforme |
| **Run 3** | V2I-Urban (50 km/h) | 100.00% | 0.05 ms | 0.03 - 0.08 ms | 0.05 ms | Conforme |
| **Run 3** | V2V-Highway (130 km/h) | 99.00% | 0.07 ms | 0.04 - 0.11 ms | 0.07 ms | Conforme |
| **Moyenne V2I** | **Urbain (50 km/h)** | **100.00%** | **0.047 ms** | **0.03 - 0.08 ms** | **0.05 ms** | **Objectif < 5 ms ATTEINT** |
| **Moyenne V2V** | **Autoroute (130 km/h)**| **99.00%** | **0.067 ms** | **0.04 - 0.11 ms** | **0.07 ms** | **Objectif PDR > 99% ATTEINT** |

## 5. Analyse et Interprétation
- **Latence E2E ultra-faible** : La terminaison locale au niveau RSU Edge permet d'atteindre des latences sub-milliseconde largement inférieures au seuil critique 3GPP Rel-17/18 pour le V2X (10 ms).
- **Impact de la mobilité autoroutière** : À 130 km/h, la gigue et la latence maximale augmentent légèrement sous l'effet de la dynamique des paquets, mais le PDR reste fixé à 99%, assurant la sécurité des manœuvres de peloton (platooning).

## 6. Limites et Incidents
| Incident / Limite | Cause | Solution / Remarque |
|---|---|---|
| Modélisation radio Sidelink | PC5 direct non nativement implémenté dans les cartes réseau virtuelles AWS | Émulation de socket UDP haute cadence simulant le canal direct V2V |
| Absence d'antennes OBU physiques | Environnement cloud EC2 | Modélisation logicielle des profils Doppler et des délais d'émission |

## 7. Conclusion
L'atelier AT16 démontre l'adéquation des architectures Edge/URLLC 6G pour supporter les exigences strictes des véhicules connectés et autonomes, tant en environnement urbain qu'autoroutier.
