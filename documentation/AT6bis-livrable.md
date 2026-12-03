# AT6-bis : 8 slices 6G réelles et slicing dynamique en boucle fermée

**Statut :** Terminé (preuve : `at6bis/captures/`)
**Date :** 2026-12-03/04
**Machines :** `vmcp` (AMF/SMF/NSSF), `vmupf` (UPF + cellule émulée), `vmran` (gNB + 9 UE UERANSIM), `6g` (MongoDB, orchestration)

> Remarque de suivi : « la 5G a 3 slices, la 6G doit en avoir plus ». Les 8 slices sont **réelles de bout en bout** : S-NSSAI distincts, sessions PDU, sous-réseaux et tun UPF distincts, trafic réel UE ↔ UPF. Les composants restent ceux de la 5G (Open5GS 2.8.0, UERANSIM 3.3.0). Les classes « 6G » (HDLLC, ISAC, XR, HMTC) sont des profils de service émulés, sans interface radio 6G.

---

## 1. Objectif

1. Passer de 3 à **8 slices** sur la plateforme distribuée réelle, isolées entre elles.
2. Émuler une **cellule partagée** (ressource rare) et comparer trois politiques : sans slicing (fifo), slicing statique (partition fixe), slicing **dynamique en boucle fermée** (contrôleur piloté par la télémétrie).
3. Mesurer en conditions nominales, en crise (surcharge) et au retour, avec 3 exécutions par mode.

## 2. Architecture

| Slice | S-NSSAI | DNN / sous-réseau / tun | 5QI | Garantie catalogue | SLA latence | Priorité |
|---|---|---|---|---|---|---|
| eMBB | 1 | internet 10.45/16 ogstun | 9 | 25 Mbit/s | 20 ms | 6 |
| URLLC | 2 | urllc 10.46/16 ogstun2 | 69 | 6 | 5 ms | 1 |
| mMTC | 3 | mmtc 10.47/16 ogstun3 | 8 | 3 | 100 ms | 8 |
| V2X | 4 | v2x 10.48/16 ogstun4 | 79 | 8 | 10 ms | 2 |
| HMTC | 5 | hmtc 10.49/16 ogstun5 | 70 | 8 | 15 ms | 4 |
| HDLLC | 6 | hdllc 10.50/16 ogstun6 | 80 | 20 | 10 ms | 3 |
| XR | 1 / SD 000002 | xr 10.51/16 ogstun7 | 7 | 22 | 15 ms | 5 |
| ISAC | 2 / SD 000002 | isac 10.52/16 ogstun8 | 69 | 8 | 8 ms | 2 |

Source unique : `/etc/6g/slices.yaml` (déployé sur les 4 VM).

- **Cœur** : `6g-slices-config` (PyYAML, sauvegardes `.bak-at6bis`) génère amf, smf, nssf et upf pour 8 S-NSSAI. Les 9 abonnés (dont un UE multi-slices) sont créés par upsert dans MongoDB.
- **UPF** : 8 tun persistantes, NAT, et isolation inter-slices par la table nftables `inet slice_iso` (service `6g-slices-tun`).
- **Cellule émulée** : HTB à 100 Mbit/s sur l'interface N3 (`enp39s0`) de vmupf. Une classe par slice est classée par l'IP **interne** de l'UE (filtre u32 à l'octet 60 derrière l'en-tête GTP-U et son extension), avec une file pfifo de 300 paquets par slice (1000 en fifo). Elle reproduit la ressource radio partagée, qu'UERANSIM ne modélise pas : il jette les paquets au lieu de les mettre en file.
- **Télémétrie** : agents `6g-agent` sur le port 9100. Côté RAN : sondes ping à 5 Hz par slice depuis l'UE, fenêtre de 5 s, flux de trafic. Côté UPF : débit offert et servi, file et rejets par classe. Côté CP : sessions par S-NSSAI (métriques SMF).
- **Trafic** : `trafgen.py` (UDP à débit constant par rafales de 2 ms, TCP), en remplacement d'iperf3 3.16 (voir incidents).
- **Contrôleur dynamique** (`slice_controller.py`, v2) : chaque seconde, EWMA de la charge offerte × 1,15, boost ×1,3 au plus si le p95 dépasse le SLA, plancher de 30 % de la garantie pour chaque slice, puis remplissage **strict par priorité** jusqu'au besoin. Il fixe `rate` (garantie) et `ceil = 100` (emprunt) dans HTB.

## 3. Procédure

`run-campagne.sh N 30` lance `at6bis_experiment.py <mode>` : 3 phases de 30 s, nominal (eMBB 60 TCP, XR 15, HDLLC 10, V2X 4, URLLC 2, ISAC 3, HMTC 3, mMTC 0,5 Mbit/s), **crise** (eMBB 200 TCP, XR 30, HDLLC 15, V2X 20, ISAC 8, autres inchangées : environ 278 Mbit/s offerts pour 100 de capacité), puis retour au nominal. Les mesures sont prises à 1 Hz (`samples.csv`) et résumées dans `summary.json` (p95 médian, % de secondes hors SLA, débit reçu par l'UE, contrôle de validité des flux). La synthèse est produite par `analyse_campagne.py`.

## 4. Résultats

Campagnes valides : **e** (fifo ×3, statique ×3, après correctif UPF, 03/12) et **f** (dynamique v2 ×3, 04/12, mêmes réglages, après redémarrage des VM). La campagne d (avant correctif) est conservée comme preuve du défaut (§6).

**Phase de crise** : p95 RTT médian en ms (valeur de chaque exécution) et débit reçu par l'UE

| Slice (SLA) | fifo | statique | dynamique v2 |
|---|---|---|---|
| eMBB (20) | 103,3 (103/104/103), 14,4 Mbit/s | 131,7, 22,4 Mbit/s | 216,7 (218/215/217), 14,1 Mbit/s |
| URLLC (5) | 103,3 | 0,5 | 0,6 (0,7/0,6/0,6) |
| mMTC (100) | 103,3 | 0,6 | 0,6 |
| V2X (10) | 103,3, 20,1 Mbit/s | **386,0**, 7,5 Mbit/s | 0,6, **20,0 Mbit/s** |
| HMTC (15) | 103,3 | 0,6 | 0,6 |
| HDLLC (10) | 103,0 | 1,3 | 0,6, 14,8 Mbit/s |
| XR (15) | 103,0, 28,9 Mbit/s | **141,0**, 19,8 Mbit/s | 0,8, **28,4 Mbit/s** |
| ISAC (8) | 103,3 | **385,3**, 7,5 Mbit/s | 0,7, 8,0 Mbit/s |
| **SLA tenus (p95 médian)** | **0/8** | **4/8** | **7/8** |
| SLA tenus (< 5 % des secondes hors SLA) | 0/8 | 4/8 | 1/8 (6 à 12 % hors SLA pendant les 2 à 3 s de réaction) |

**Nominal / retour** (p95 médian) : fifo 0/8 (file commune à environ 103 ms) ; statique 7/8 ; dynamique v2 7/8 (eMBB à 57,7 ms au-dessus de son SLA de 20 ms).

## 5. Analyse

- **Sans slicing (fifo)**, le flux TCP eMBB remplit la file commune (1000 paquets, environ 103 ms). **Toutes** les slices héritent de cette latence : 0/8.
- **Le slicing statique** isole les slices non surchargées (0,5 à 1,3 ms). Une slice dont la demande dépasse sa part fixe (V2X 20 > 8, ISAC 8,2 > 8, XR 30 > 22) sature cependant sa propre file : 141 à 386 ms et des pertes, alors que de la capacité est réservée et inutilisée ailleurs.
- **Le slicing dynamique v2** redistribue la capacité par priorité. V2X, ISAC, XR et HDLLC obtiennent leur débit et restent sous 1 ms, au prix d'eMBB, la classe la moins prioritaire, élastique et sans SLA critique, qui reçoit le reste (14 Mbit/s, 217 ms). Il faut 2 à 3 s pour réagir à l'arrivée de la crise.
- **Version 1 du contrôleur** (campagne e, 2 exécutions) : XR restait à 135 ms. La garantie catalogue entière (somme = 100 % de la cellule) était accordée en premier, si bien qu'eMBB (priorité 6) conservait 25 Mbit/s face à XR (priorité 5). La v2 corrige ce point (plancher de 30 % puis priorité stricte). Elle a été validée hors ligne sur les débits de crise mesurés (XR 36,5, eMBB 7,5 Mbit/s), puis sur le réseau.
- **eMBB à 58 ms en nominal** (SLA 20 ms), aussi bien en statique (135 ms) qu'en dynamique : c'est une **file auto-infligée**. Le TCP d'eMBB remplit sa propre file pfifo de 300 paquets, et la sonde de la même slice la subit. Le slicing n'y peut rien. Il faudrait une gestion active de file par slice (fq_codel/CoDel) : non faite.

**Comparabilité** : fifo et statique (campagne e, 03/12 entre 11:27 et 11:41) ne sont pas entrelacés avec le dynamique v2 (campagne f, 04/12 à partir de 23:03 UTC, après un redémarrage des VM). La plateforme, les réglages et les charges sont identiques, et les 3 exécutions de chaque mode sont très reproductibles (écarts inférieurs à 3 ms sur les p95).

## 6. Défauts trouvés et corrigés pendant l'atelier

| Défaut | Constat (mesuré) | Correction |
|---|---|---|
| Isolation inter-slices KO | un UE joignait la passerelle d'une autre slice | `inet slice_iso` : 11/11 OK |
| **Tampon d'envoi partagé de l'UPF** | en crise, XR perd 28 % avec une file HTB **vide** ; `UdpSndbufErrors` = 668 425 ; socket N3 `tb212992` (Send-Q 207 360). La file d'une slice saturée consomme le tampon UDP commun d'`open5gs-upfd`, qui jette alors les paquets **des autres slices** avant la cellule | `/etc/sysctl.d/90-6g-upf-sndbuf.conf` (wmem 16 Mo), socket `tb16777216` ; persistant après redémarrage. Les campagnes d'avant correctif (d) sous-estimaient la file fifo (8 ms au lieu de 103 ms) |
| Contrôleur v1 | garanties accordées avant la priorité (§5) | v2 |
| Somme des garanties = 180 % | catalogue initial incohérent | catalogue ramené à une somme de 100 |

## 7. Limites

- Cellule **émulée** par HTB sur N3 (débit fixe), sans canal radio. UERANSIM ne simule pas la couche physique.
- Une seule cellule, un seul gNB. Les débits restent modestes (100 Mbit/s émulés ; UERANSIM seul : 187 à 224 Mbit/s en TCP).
- Sondes RTT UE → passerelle de slice (aller-retour sur N3), fenêtre de 5 s : elles lissent les transitoires.
- Pas d'AQM par slice (voir eMBB).

## 8. Incidents

| Incident | Cause | Parade |
|---|---|---|
| Campagne 1 invalide | serveur iperf3 occupé au changement de phase | relance automatique, puis `trafgen.py` |
| Campagne 2 invalide | iperf3 3.16 `-b` en attente active : environ 90 % de CPU pour 1 Mbit/s, UPF à 100 % | `trafgen.py` : 92 Mbit/s pour environ 18 % de CPU |
| Campagne c arrêtée (HTTP 400) | récepteur précédent pas encore fermé : port occupé | `stop_flow` attend la fermeture des sockets |
| Sondes à 100 % de pertes après redémarrage des UE | ping lié à l'ancienne correspondance interface → slice | sonde relancée si l'interface change |
| Campagne e interrompue (`dynamic_r3`) | arrêt des VM AWS (IP publiques changées) | dynamique refait en entier (campagne f, contrôleur v2) |
| Règle MASQUERADE dupliquée | script tun non idempotent | test `-C` corrigé |

## 9. Fichiers

`at6bis/slices.yaml`, `slices_config.py`, `6g-slices-tun.sh`, `6g-slice-isolation.sh`, `subscribers.py`, `start-ran-6g.sh`, `verify-slices.py`, `slice_controller.py` (v2 ; v1 dans `slice_controller_v1.py`), `at6bis_experiment.py`, `run-campagne.sh`, `analyse_campagne.py`, `90-6g-upf-sndbuf.conf`, `agents/` (agent_ran, agent_upf, agent_cp, trafgen)
Captures : `captures/verify_*`, `captures/sndbuf/`, `captures/campagne_20261203d` (avant correctif), `campagne_20261203e`, `campagne_20261204f_dynamique_v2` (`synthese.md`)
