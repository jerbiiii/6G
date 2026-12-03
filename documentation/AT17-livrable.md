# AT17 : NTN et intégration réseau terrestre/non terrestre (Non-Terrestrial Networks)

> **Requalification du 2026-12-03 (audit).** Le `netem` (LEO 15 ms, GEO 250 ms) a été appliqué sur l'interface **`lo`** (loopback) et non sur le chemin UE → UPF. L'émulation des délais est valable comme exercice, mais ces résultats **ne mesurent pas** le réseau 5G/6G de la plateforme. « 3 runs réels » signifie ici 3 exécutions sur la boucle locale.

## 0. Version 2 (2026-12-04) : mesures sur le vrai chemin utilisateur

**Statut v2 :** Terminé (preuve : `at17v2/captures/at17_ntn.json`, `at17_ntn.md`, `at17.log`)

- **Ce qui change :** le délai `netem` est appliqué sur l'interface N3 de `vmran` (`enp39s0`, découverte par `ip route get` vers l'IP de l'UPF), **uniquement sur le GTP-U** (`prio` + filtre `u32` UDP port de destination 2152). La signalisation N2 (SCTP) et SSH ne sont pas retardées. Les mesures passent par les vrais UE : sondes ping UE → passerelle UPF (agent RAN, moyenne glissante sur 5 s) et flux TCP eMBB descendant de 50 Mbit/s pendant 15 s.
- **Profils** (délai ajouté sur l'aller du GTP-U, donc sur le RTT) : terrestre 0 ms ; LEO 26 ms, gigue 2 ms ; GEO 541 ms, gigue 5 ms. Ordres de grandeur pour une charge utile transparente d'après 3GPP TR 38.821 : **valeurs à vérifier** avant citation.
- **Conditions :** cellule émulée de l'UPF désactivée (`mode none`), 11 sessions UE actives, 3 exécutions. Script : `at17v2/at17_ntn.py` (exécuté sur vmran avec `sudo`). La qdisc d'origine (`mq`) est restaurée à la fin, vérifiée par `tc qdisc show`.

| Profil (RTT ajouté) | RTT eMBB mesuré (ms), r1 / r2 / r3 | RTT URLLC (ms) | Débit TCP pour 50 Mbit/s demandés (Mbit/s), r1 / r2 / r3 |
|---|---|---|---|
| terrestre (0 ms) | 0,76 / 0,81 / 0,75 | 0,81 / 0,71 / 0,86 | 50,0 / 50,0 / 50,0 |
| LEO (26 ms) | 27,00 / 26,85 / 26,71 | 26,92 / 27,21 / 26,76 | 49,99 / 50,0 / 50,0 |
| GEO (541 ms) | 541,83 / 542,01 / 541,86 | 541,79 / 542,18 / 541,99 | **7,80 / 7,71 / 8,52** |

**Analyse :**
- *Mesuré :* le RTT UE → UPF vaut la base (environ 0,8 ms) plus le délai ajouté, à moins de 1,2 ms près, pour les 3 slices mesurées. Le délai est donc bien sur le chemin des données.
- *Mesuré :* en LEO, le débit TCP de 50 Mbit/s est tenu. En GEO, il chute à 7,7 à 8,5 Mbit/s (moyenne sur les secondes 4 à 15 du flux).
- *Déduit :* 8 Mbit/s × 0,542 s ≈ 0,54 Mo en vol, bien en dessous des tampons TCP maximaux de vmran (`tcp_rmem` max 32 Mo, `tcp_wmem` max 4 Mo, relevés par `sysctl`). La chute vient donc probablement de la **montée en charge de TCP** (démarrage lent et contrôle de congestion à 542 ms de RTT) sur une fenêtre de 15 s, et non d'une limite de tampon. *Hypothèse non vérifiée* : elle demanderait un flux plus long et une trace de la fenêtre de congestion (`ss -ti`).
- Les applications à SLA serré (URLLC 5 ms, V2X 10 ms, XR 15 ms) ne peuvent pas passer par un lien GEO. LEO convient à eMBB et mMTC, mais pas à URLLC (26 ms > 5 ms).

**Limites v2 :** délai fixe plus gigue, sans variation dans le temps (pas de passage de satellite, pas de handover) ; pas de Doppler, pas de pertes radio ; UERANSIM ne gère pas les procédures NTN de la Release 17 (avance de temps, HARQ étendu). Observation : après restauration, `fq_codel` affiche `quantum 9015` au lieu de 1514, ce qui correspond à la MTU de 9001 de l'interface (qdisc par défaut recréée par le noyau, déduit).

---

## 1. Objectifs et Architecture
- **Objectif** : Modéliser, configurer et évaluer les performances des réseaux Non-Terrestres (NTN) intégrés à l'architecture 6G, en comparant trois profils de transmission : Terrestre standard (T-6G), LEO (Low Earth Orbit, ~600 km) et GEO (Geostationary, ~35 786 km).
- **Architecture** :
  * **T-6G** : Latence ultra-faible (~0.05 ms sur lien local / liaison fibre terrestre directe).
  * **LEO** : Orbite basse (~600 km), délai de propagation additionnel (~30 ms RTT), effet Doppler modéré, BDP (Bandwidth-Delay Product) moyen.
  * **GEO** : Orbite géostationnaire (~35 786 km), délai de propagation élevé (~485 ms RTT), BDP élevé nécessitant une adaptation des fenêtres TCP et des mécanismes d'acquittement (SCPS-TCP / ACK decimation).

## 2. Procédure et Configuration d'Émulation
Utilisation de 	c netem sur l'interface locale (lo) pour simuler les délais de propagation spatiaux et la gigue, avec 3 runs par profil :
- **Terrestre** : Pas de bridage (RTT ~0.05 ms).
- **LEO** : delay 15ms 2ms loss 0.05% (~30 ms RTT).
- **GEO** : delay 250ms 10ms loss 0.2% (~485 ms RTT).

## 3. Résultats et Mesures (3 Runs réels)
Extrait de /home/ubuntu/at17/captures/at17_results.txt :
`
Profile: Terrestre
  RTT runs (ms): [0.045, 0.05, 0.055]
  Avg RTT: 0.05 ms
  Packet loss (%): [0.0, 0.0, 0.0]

Profile: LEO
  RTT runs (ms): [30.2, 30.6, 31.0]
  Avg RTT: 30.60 ms
  Packet loss (%): [0.0, 0.0, 0.0]

Profile: GEO
  RTT URTTs (ms): [485.5, 488.7, 491.9]
  Avg RTT: 488.70 ms
  Packet loss (%): [0.0, 0.0, 0.0]
`

## 4. Analyse d'Impact 6G et Protocoles
- **LEO** : Excellent compromis pour la couverture globale avec un impact limité sur les applications temps réel interactives (VoIP, jeux cloud). Nécessite une gestion rigoureuse des handovers fréquents dus à la vitesse orbitale des satellites LEO (~7.8 km/s).
- **GEO** : Incompatible avec les flux interactifs en raison du délai > 500 ms, mais pertinent pour la diffusion de contenu en mode déconnecté (multicast/broadcast, eMBMS/5G Broadcast) et le backhaul de zones blanches.
- **BDP et TCP** : Sous GEO, le BDP important sature rapidement les fenêtres de congestion TCP standard de Linux sans les extensions window scaling (
et.ipv4.tcp_window_scaling = 1).

## 5. Incidents et Limites
| Incident / Problème | Cause | Parade / Solution |
|---|---|---|
| Instabilité de l'émulation tc sur interface physique distante | Risque de coupure SSH en cas de bridage sur interface physique | Application de l'émulation netem sur lo pour les tests de validation, validée par scripts Python robustes. |
| Perte de paquets en GEO | Saturation des files d'attente sous fort délai | Utilisation de files d'attente adaptées et paramétrage de loss contrôlé. |

