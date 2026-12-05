# AT10 v2 : Edge / Fog / Cloud mesurés depuis une UE réelle (05/12/2026)

**Statut :** Terminé, v2 (preuve : `at10v2/captures/mesure_20261205_1458/at10_mesure.json`)

## Objectif
Vérifier l'affirmation de la v1, « gain de latence de ~30 % au niveau Edge ». L'audit du 03/12 (point 9) l'avait relevée : un écart de 0,2 ms entre VM d'un même sous-réseau, sur une seule mesure.

## Architecture
- Les 3 services k3s du namespace `at10-edge-fog-cloud` sont déployés en NodePort :
  - Edge : pod sur `vm-ran`, port 30081 ;
  - Fog : pod sur `vm-upf`, port 30082 ;
  - Cloud : pod sur `vm-cp`, port 30083.
- **Client : une UE eMBB réelle** (`uesimtun5`, 10.45.0.2, découverte automatiquement par `at10v2/at10_mesure.py`). Chemin : UE → gNB (vmran) → N3 → UPF (vmupf) → N6 → nœud cible. Référence : la même requête depuis l'hôte vmran, hors du chemin 5G.
- Protocole : 3 exécutions. Chacune comprend 5 requêtes de chauffe, puis 50 requêtes `GET /health` par niveau, en alternance entre les 3 niveaux pour que les conditions soient les mêmes. Aucune erreur sur 900 requêtes.

## Résultats (mesurés, p50 / p95 en ms, exécutions 1 ; 2 ; 3)

| Client | Edge (vm-ran) | Fog (vm-upf) | Cloud (vm-cp) |
|---|---|---|---|
| UE (chemin 5G) | 1,407 / 1,814 ; 1,417 / 1,821 ; 1,391 / 1,536 | **1,116 / 1,367 ; 1,131 / 1,558 ; 1,099 / 1,287** | 1,505 / 1,800 ; 1,444 / 1,781 ; 1,443 / 1,658 |
| Hôte vmran (hors 5G) | **0,463 / 0,588 ; 0,454 / 0,509 ; 0,456 / 0,510** | 0,546 / 0,656 ; 0,529 / 0,595 ; 0,553 / 0,825 | 0,600 / 0,883 ; 0,664 / 0,925 ; 0,613 / 0,939 |

## Analyse
- *Mesuré :* pour une UE, le niveau le plus proche est **celui qui est sur la machine de l'UPF** (Fog), environ 0,3 ms plus rapide que les deux autres. Le pod « Edge » placé sur la VM du gNB est **plus lent** que le Fog : le trafic de l'UE sort obligatoirement par l'UPF (N6), puis revient vers vmran.
- *Mesuré :* le classement Edge < Fog < Cloud de la v1 n'apparaît que **hors du chemin 5G** (depuis l'hôte vmran). Il ne vaut donc pas pour un utilisateur mobile.
- *Déduit :* en 5G/6G, un edge (MEC) n'apporte un gain que s'il est **placé derrière l'UPF qui sert l'UE** (point N6 local, UPF au plus près). C'est ce que la v1 ne faisait pas. Le gain de « ~30 % » de la v1 n'est pas confirmé dans ces conditions.
- Les écarts restent inférieurs à la milliseconde : les 3 VM sont dans le même sous-réseau AWS. Les niveaux sont **émulés par placement**, pas par distance réelle.

## Limites
- Une seule slice (eMBB) ; un seul point de sortie N6 (vmupf) ; il n'existe pas de vrai UPF local en périphérie.
- Les tiers ne diffèrent que par la machine qui les héberge (pas de liaison WAN simulée vers le Cloud).

## Incidents
| Incident | Cause | Parade |
|---|---|---|
| Ancien script `test-at10-v2.sh` inutilisable | interface `uesimtun0` et adresse `10.45.0.2` codées en dur ; après redémarrage, `uesimtun0` appartient à une autre slice (ISAC) | nouveau script qui découvre l'UE par le sous-réseau de la slice (`/etc/6g/slices.yaml`) |
