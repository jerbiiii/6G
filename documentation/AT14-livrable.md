# Livrable AT14 (v2) : jeu de données 6G multi-slices

> Version 2 du 08/12/2026, qui remplace la v1 (archivée dans `AT14-livrable-v1.md`). L'audit de cohérence (constat C1) a relevé plusieurs défauts dans la v1 :
> - seulement 3 slices, alors que l'architecture en compte 8 ;
> - des sources issues des AT5/AT6 sur l'ancien cœur ;
> - des colonnes constantes écrites en dur (`cpu_usage_pct` 98,5/86,5, `jitter` 0,52) ;
> - un CPU calculé par une formule (25 + lat×8,5 + perte×15) ;
> - un label `is_congested` défini par des seuils propres à chaque source, ce qui introduit une fuite d'information.

## 1. Objectif

L'objectif est de produire le jeu de données de référence des ateliers IA (AT24, AT25 et AT12). Ce jeu doit être construit à partir des **mesures réelles** des 8 slices, enrichi par le catalogue et doté de labels définis une seule fois, à partir du SLA du catalogue.

## 2. Source et construction

- **Source.** Journaux du jumeau numérique (AT20 v2) `at20v2/data/twin3_2026120{3,4,5}.csv`. Le jumeau enregistre chaque seconde les mesures réelles des agents RAN et UPF pour les 8 slices : RTT, p95, perte, débits offert et servi, sessions, allocation, mode de la cellule.
- **Script.** `at14v2/build_dataset_v2.py` (paramétré : dossier de sortie, puis fichiers sources).
- **Nettoyage.**
  - Exclusion des colonnes de prédiction du jumeau (`pred_*`, `err_*`, `now_rtt`) pour éviter toute fuite d'information.
  - Suppression des lignes sans RTT.
  - Dédoublonnage sur le couple (seconde, slice).
- **Enrichissement depuis `/etc/6g/slices.yaml`** : `sst`, `sd`, `fiveqi`, `arp`, `prio`, `lat_sla_ms`, `ambr_dl_mbps`. CPU réels des agents (`cpu_ran_pct`, `cpu_upf_pct`), mesurés et non calculés par une formule. Variables dérivées : `load_ratio` (offert / allocation), `cell_offered_mbps`, `cell_load_ratio`, `active` (offert > 0,5 Mbit/s).
- **Labels.**

  | Label | Définition |
  |---|---|
  | `sla_violation` | `rtt_p95_ms > lat_sla_ms` |
  | `loss_event` | perte > 1 % |
  | `sla_violation_t5` | violation de la même slice 5 s plus tard (cible de prédiction de l'AT24) |
  | `episode` | coupure de plus de 5 s dans les journaux |

- **Normalisation** min-max ; paramètres dans `normalisation_minmax.json`.

## 3. Résultats mesurés (`at14v2/captures/build_20261208/`)

| Indicateur | Valeur |
|---|---|
| Lignes lues | 181 816 |
| Doublons supprimés / lignes sans RTT | 8 344 / 10 553 |
| Lignes conservées | 162 919 |
| Épisodes | 14 |
| Lignes par slice | de 20 312 à 20 398 (équilibré) |
| Mode de cellule | sliced 98 603, fifo 4 648, none 59 668 |
| Lignes actives | 51 261 |
| Taux de violation parmi les lignes actives | 29,69 % |
| Événements de perte | 5 908 |
| RTT des lignes actives | médiane 0,486 ms ; p95 141,066 ms |

**Violations par slice (toutes lignes, 17 432 au total ; `resume.json`, clé `violations_sla`) :**

| eMBB | XR | V2X | ISAC | HDLLC | HMTC | URLLC | mMTC |
|---|---|---|---|---|---|---|---|
| 6 782 | 2 550 | 2 364 | 1 747 | 1 218 | 1 156 | 1 148 | 467 |

**Reproductibilité.** Deux exécutions donnent un contenu identique : même empreinte md5 du CSV décompressé pour le jeu brut et pour le jeu normalisé.

## 4. Analyse

- Le jeu couvre les **8 slices** du catalogue, avec les mêmes identifiants (SST/SD, 5QI, ARP) que le cœur, l'UPF et MongoDB. Il est cohérent avec l'architecture.
- Les labels dépendent d'une seule règle (le SLA du catalogue) : le seuil est identique pour toutes les sources, ce qui supprime la fuite d'information de la v1.
- **Déséquilibre.** eMBB (TCP élastique, SLA de 20 ms) concentre 38,9 % des violations (6 782 sur 17 432). Les modèles de l'AT24 doivent donc être évalués par slice et sur des métriques adaptées (F1, rappel), et non sur l'exactitude.
- Les lignes en mode `none` correspondent à la cellule sans partage, au démarrage. Elles sont conservées et marquées par la colonne `mode`.

## 5. Limites

- Les données proviennent d'un banc émulé (UERANSIM, HTB à 100 Mbit/s) ; elles ne représentent pas un canal radio réel.
- Les crises sont déclenchées par les scénarios des ateliers (AT18, AT19, AT26, AT28) ; elles ne correspondent pas à un trafic d'utilisateurs réels.
- 3 jours de mesures (du 03 au 05/12) : la saisonnalité n'est pas couverte.

## 6. Incidents

| Incident | Cause | Parade |
|---|---|---|
| v1 incohérente avec l'architecture (3 slices, constantes) | Construite avant l'AT6-bis, à partir des AT5/AT6 | Reconstruction à partir des journaux du jumeau, qui couvrent 8 slices |

## 7. Preuves

`at14v2/captures/build_20261208/` : `dataset_6g_v2.csv.gz`, `dataset_6g_v2_normalise.csv.gz`, `normalisation_minmax.json`, `resume.json`. Script : `at14v2/build_dataset_v2.py`.
