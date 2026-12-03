# Audit du projet fédérateur 3 (6G) — 03/12/2026

Audit fait sur les fichiers du PC, le dépôt `~/6G` de la VM `6g` (dernier commit `8d4c378`) et l'état réel des 4 VM le 03/12/2026, vers 10 h 15 (UTC).
Légende : **[MESURÉ]** = constaté par une commande pendant cet audit ; **[LU]** = lu dans le code ou dans un fichier de résultats.

## 1. État réel des machines (03/12/2026, 10 h 15)

| VM | Constat | Commande |
|---|---|---|
| `6g` (172.31.41.25) | MongoDB écoute sur 127.0.0.1, 10.10.10.1 et 172.31.41.25:27017. **La pile Open5GS complète tourne aussi sur l'hôte** (5G + 4G : MME, SGW, HSS…) en plus des 3 conteneurs LXD de l'AT7 (`node-cp`, `node-upf`, `node-ran` : RUNNING). `open5gs-upfd` de l'hôte **redémarre en boucle** : `tun_open(dev:ogstun2) failed` (l'interface `ogstun2` de l'AT6 n'existe plus après le redémarrage). | `systemctl list-units`, `journalctl -u open5gs-upfd`, `lxc list` |
| `vmcp` (172.31.47.81) | AMF N2 en écoute sur 172.31.47.81:38412 (SCTP), SMF N4 sur 172.31.47.81:8805, k3s server actif, 3 nœuds `Ready`. **Seul SST 1 est déclaré** (`amf.yaml`, `nssf.yaml`, une seule session `10.45.0.0/16` dans `smf.yaml`). Les services 4G `hssd` et `pcrfd` redémarrent en boucle (`Failed to connect to mongodb://localhost`) : inutiles en 5G SA. | `ss -lnS`, lecture des yaml, `journalctl` |
| `vmupf` (172.31.38.166) | UPF actif, `PFCP associated [172.31.47.81]:8805`, une seule interface `ogstun` 10.45.0.1/16. | `journalctl -u open5gs-upfd`, `ip -br a` |
| `vmran` (172.31.34.222) | UERANSIM v3.3.0 ; **aucun gNB ni UE lancé** (pas de `tmux`, pas de `nr-*`). La gNB annonce SST 1, 2 et 3 alors que l'AMF n'accepte que SST 1. | `pgrep -a nr-`, `cat config/open5gs-gnb.yaml` |

**Conséquence :** la plateforme répartie « 6G » (AT7-bis → AT28) n'a qu'**une seule slice**. Les 3 slices de l'AT6 n'existaient que sur la VM unique `6g` (configuration aujourd'hui cassée : `ogstun2/3` absentes).

## 2. Problèmes d'intégrité des résultats (critiques pour la soutenance)

| Atelier | Ce qui est annoncé | Ce que fait réellement le code | Gravité |
|---|---|---|---|
| **AT15** Handover | « HIT 26,33 ms, 3 exécutions réelles » | `run_at15_complete.py` **écrit les résultats en dur** dans une chaîne de texte (aucune mesure). « 1,5 paquet perdu sur 15 » est impossible. | **Critique** : chiffres inventés |
| **AT19** Réactif/prédictif | « 3 runs réels, latence 84,95 → 17,92 ms » | `at19_benchmark.py` : `random.uniform(45,75)`, `random.uniform(12,22)`… **Les chiffres sont tirés au hasard** dans des plages choisies d'avance. | **Critique** |
| **AT16** V2X | « V2I 0,047 ms, V2V 0,067 ms, 3 runs réels » | Socket UDP sur **127.0.0.1** (aucun UE, aucun réseau 5G) ; la ligne V2V est **calculée** (`latence V2I × 1,3`, `PDR − 1`). | **Critique** |
| **AT18** Mobilité prédictive | « Accuracy 94,92 %, gain −77 % (35 → 8 ms) » | Trajectoires `random.uniform` (synthétiques : acceptable si c'est dit) ; `T_lead` fixé à 2,5 s ou 1,8 s ; **« −77 % » écrit en dur**. | Élevée |
| **AT26** Boucle AI-native | « latence 25,9 → 1,6 ms (+93,6 %) » | La latence est **calculée par une formule** (`current_latency = ...`) et non mesurée ; `tc` agit sur une interface `dummy` sans trafic. | Élevée (c'est une simulation, à présenter comme telle) |
| **AT17** NTN | « 3 runs réels » | `netem` sur **`lo`** (loopback), pas sur le chemin UE → UPF. Émulation valable, mais le texte doit le dire. | Moyenne |
| **AT20** Digital Twin | « MAPE 2,21 %, 45 sessions PDU, 4 cellules » (`at20_results.txt`) | Valeurs **sans source** (pas de 4 gNB, pas de 45 sessions). Le collecteur pinge `10.45.0.1` **depuis l'hôte `6g`** (RTT 0,05 ms, 33 à 66 % de pertes) : ce n'est pas le chemin UE. Débit toujours `0 / UNAVAILABLE`, `ue_count = 0`, mobilité `GENERATED`. Intervalle de 5 s, pas de flux continu vers le tableau de bord. | **Critique** (remarque du prof justifiée) |
| **AT13** O-RAN | métriques E2 | Aléatoires (c'est dit dans le livrable : OK) | Faible |
| **AT24 / AT25** | F1 0,63 / 0,285 | Calculés réellement sur le dataset AT14 : honnête, mais faible (R² = −7,13) | OK, à interpréter |

## 3. Bugs et incohérences techniques

1. **AT22 Quantum** : la contrainte de budget (100 Mbit/s) **n'est pas dans le QUBO** (`problem.py` ne code que « un niveau par slice ») ; elle n'est vérifiée qu'après coup, dans `evaluate_solution`. Le QAOA optimise donc un autre problème que le solveur classique. Le problème est un jouet (3 slices, 9 qubits) qui n'est pas relié au réseau réel.
2. **AT27 Cybersécurité** : « rafale de 476 k paquets/s » = **1 000 paquets en 2 ms** (aucune charge réelle) ; le « scan » a duré 0,001 s ; le module IDS (`at27_ids.py`) **ne détecte rien** : il ne fait que stocker des alertes. Pas de firewall ni d'ACL configurés (étapes 8 et 9 de l'énoncé absentes), pas de comparaison avant/après.
3. **Faille réelle non signalée** : `amf.yaml` sur `vmcp` → `ciphering_order : [ NEA0, NEA1, NEA2 ]` : **le chiffrement nul NEA0 est préféré**. La SUCI est en `protectionScheme: 0` (IMSI en clair sur l'interface radio).
4. **N4/N3 ouvertes** : rien ne filtre PFCP 8805 ni GTP-U 2152 sur `vmupf` (n'importe quelle machine du VPC peut parler à l'UPF).
5. **Slicing** : la gNB annonce SST 1/2/3 mais le cœur réparti n'accepte que SST 1 ; les abonnés 002 (SST 3) et 003 (SST 2) seraient rejetés sur la plateforme répartie.
6. **Trois cœurs Open5GS en parallèle** (hôte `6g`, LXD `node-cp`, `vmcp`) sur la même base MongoDB : risque de confusion et RAM gaspillée ; UPF de l'hôte en boucle de redémarrage.
7. `avancement.md` : deux « Étape 55 » (AT11 en double), date de mise à jour figée au 22/11, ancienne IP publique ; `documentation/avancement (2).md` en double ; `FAITS.md` contient une IP publique périmée.
8. De nombreux scripts AT12–AT19 et AT23–AT26 sont **hors du dépôt** (`~/at15`, `~/at19`… sur `6g`), avec des scripts « fix », « fix2 » et « gen_livrable » qui **génèrent le livrable** à partir de texte écrit d'avance.
9. AT10 : « gain Edge ~30 % » à partir d'un écart de 0,2 ms entre VM d'un même sous-réseau AWS (dans le bruit ; une seule mesure).

## 4. Remarque du professeur : « la 6G doit avoir plus de 3 slices »

Le 3GPP normalise aujourd'hui 6 valeurs de SST (TS 23.501 §5.15.2.2 : 1 eMBB, 2 URLLC, 3 MIoT, 4 V2X, 5 HMTC, 6 HDLLC ; numéros de version à vérifier), et le champ SD permet plusieurs slices par SST. Réponse retenue : **8 slices** sur le cœur réparti (voir `documentation/AT6bis-livrable.md`).

## 5. Plan de correction (suivi dans `integration/JOURNAL.md`)

1. 8 slices de bout en bout sur `vmcp`/`vmupf`/`vmran` + contrôleur dynamique par slice (AT6-bis).
2. Jumeau numérique temps réel : agents de télémétrie sur chaque VM, flux à 1 s, modèle calibré en ligne, what-if appliqué au réseau réel et comparaison prédit/mesuré (AT20 v2).
3. AT22 v2 : QUBO correct (budget encodé), 8 slices, QAOA simulé contre solveur exact, allocation appliquée au réseau réel et mesurée.
4. AT27 v2 : attaques contrôlées réelles (PFCP rogue, injection GTP-U, flood inter-slice, NEA0/SUCI), détection, firewall/ACL, avant/après.
5. Requalification honnête d'AT15/16/18/19/26 (et remesure quand c'est possible).
6. AT28 : intégration et démonstration de bout en bout.
