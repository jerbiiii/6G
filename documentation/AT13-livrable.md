# Livrable AT13 (v2) : O-RAN, Near-RT RIC et xApp sur la plateforme réelle

> Version 2 du 08/12/2026, qui remplace la v1 (archivée dans `AT13-livrable-v1.md`). L'audit de cohérence du 08/12 (constat C2) a montré deux défauts de la v1. Le nœud E2 générait des métriques aléatoires (`random.uniform`), et les actions de l'xApp n'étaient appliquées à aucun élément réel. La v2 corrige ces deux points.

## 1. Objectif

L'objectif est de reproduire la chaîne O-RAN sur les 8 slices du catalogue `/etc/6g/slices.yaml` :

- la rApp (Non-RT RIC) pousse une politique A1 ;
- le Near-RT RIC exécute une xApp ;
- la xApp lit des indications E2 et renvoie des commandes E2 au nœud ;
- le nœud applique ces commandes au plan utilisateur.

La boucle est évaluée sur le même scénario que l'AT26 v2 (nominal, puis crise, puis retour ; 30 s par phase), et comparée à une cellule statique.

## 2. Architecture (namespace k3s `at13v2-oran`)

| Composant | Nœud k3s | Rôle | Interface |
|---|---|---|---|
| `e2-node` (Deployment) | vm-ran | Interroge chaque seconde l'agent RAN (`/state`) et l'agent UPF (`/state`). Expose une indication E2 par slice : débit offert, allocation, RTT, p95, perte, sessions. Relaie les commandes E2 vers l'agent UPF (`/alloc`, HTB réel sur N3). | NodePort 30130 |
| `near-rt-ric` (Deployment) | vm-cp | Stocke la politique A1. La xApp « slice-SLA » tourne une fois par seconde : lecture E2, puis plan par priorité, puis commande E2 si violation ou pression (offert > 0,9 × alloc) et si le plan change d'au moins 1 Mbit/s. | NodePort 30131 |
| `rapp-a1` (Job) | vm-upf | Lit le catalogue (ConfigMap issue de `slices.yaml`). Pousse la politique A1 : plancher = 0,5 × `rate_mbps`, priorité et SLA par slice. | A1 REST |

Les adresses des agents sont lues dans `/etc/6g/agents.yaml` et passées en paramètre au script de déploiement ; aucune IP n'est écrite en dur dans le code. Le code est monté par ConfigMap dans l'image `python:3.11-alpine`.

Correspondance avec O-RAN :

- A1 : politique déclarative de la rApp vers le RIC ;
- E2 : indications (REPORT) et commandes (CONTROL), sous forme d'API REST simplifiées et non ASN.1 ;
- l'interface « fronthaul » n'existe pas, puisque le RAN est simulé par UERANSIM.

## 3. Procédure

```bash
# vmcp : déploiement (relançable)
bash ~/at13v2/deploy_at13v2.sh ~/at13v2/agents.yaml
# 6g : campagne 2 exécutions x 2 modes, puis synthèse
cd ~/6G/at13v2
for r in 1 2; do for m in statique ric; do python3 run_at13.py $m captures/campagne_X/${m}_r$r http://<IP privée vmcp>:30131; done; done
python3 run_at13.py analyse captures/campagne_X
```

Vérification préalable : l'indication E2 lue depuis 6g via le NodePort renvoie bien les mesures réelles. Pour eMBB, le RTT relu est de 0,78 ms, contre 0,781 ms lu directement sur l'agent RAN.

## 4. Résultats mesurés (campagne `at13v2/captures/campagne_20261208_1013`, 2 exécutions par mode)

**Nombre de SLA tenus sur 8** (p95 médian de la phase ≤ SLA du catalogue ; les 5 premières secondes de chaque phase sont exclues) :

| Phase | Statique (r1 / r2) | RIC + xApp (r1 / r2) |
|---|---|---|
| Nominal | 7 / 7 | 7 / 7 |
| Crise | 4 / 4 | **6 / 6** |
| Retour | 7 / 7 | 7 / 7 |

**p95 médian en crise (ms), r1 / r2 :**

| Slice (SLA) | Statique | RIC + xApp |
|---|---|---|
| eMBB (20) | 134 / 133 | 267 / 271 |
| URLLC (5) | 0,42 / 0,58 | 0,43 / 0,49 |
| mMTC (100) | 0,50 / 0,55 | 0,52 / 0,60 |
| V2X (10) | 386 / 386 | **1,51 / 1,49** |
| HMTC (15) | 0,52 / 0,47 | 0,49 / 0,57 |
| HDLLC (10) | 1,16 / 1,13 | 1,19 / 1,33 |
| XR (15) | 141 / 141 | 118 / 118 |
| ISAC (8) | 385 / 386 | **1,00 / 0,71** |

**xApp** (`xapp_log.json`) :

| Exécution | Cycles | Cycle médian (ms) | Cycle max (ms) | Commandes E2 appliquées | Erreurs |
|---|---|---|---|---|---|
| r1 | 101 | 3,4 | 25,7 | 42 | 0 |
| r2 | 101 | 3,2 | 28,5 | 40 | 0 |

Un cycle comprend la lecture E2 par le réseau du cluster, le plan et l'éventuelle commande. Sa durée se situe largement dans la fenêtre Near-RT d'O-RAN (10 ms à 1 s).

## 5. Analyse

- **Mesuré.** En crise, la xApp rétablit le SLA de V2X et d'ISAC : le p95 passe de 386 ms à 1–1,5 ms. Le nombre de SLA tenus passe ainsi de 4 à 6 sur 8. Les deux exécutions donnent le même résultat.
- **Mesuré.** Le gain se paie sur eMBB, dont le p95 passe de 134 à 270 ms. La xApp réserve la capacité aux slices de priorité élevée (V2X et ISAC ont la priorité 2, eMBB la priorité 6). Le flux eMBB est un flux TCP élastique qui sature toute file : son SLA de 20 ms n'est tenu dans aucun des deux modes.
- **Déduit.** XR (SLA 15 ms) reste hors SLA, car la capacité de la cellule (100 Mbit/s) ne permet pas de servir toutes les demandes de crise. C'est le même constat qu'à l'AT26 v2 (boucle MAPE-K) ; la xApp O-RAN donne un résultat du même ordre que le contrôleur MAPE-K. Les deux mesures ne sont pas strictement comparables, car elles ont été prises à des dates différentes.
- **Mesuré (figure V2X, r1).** Hors crise, la xApp ramène V2X à son plancher A1 (0,5 × 8 = 4 Mbit/s) pour redistribuer la capacité. Aux changements de phase (début du nominal, de 0 à 10 s, et retour, de 68 à 78 s), le p95 de V2X dépasse alors 100 ms pendant environ 8 à 10 s, jusqu'à la commande E2 suivante. La médiane par phase reste dans le SLA, mais une boucle purement réactive crée ces transitoires ; une politique avec marge ou anticipation (AT24) les réduirait.
- La boucle est réelle : chaque commande E2 modifie la classe HTB de l'UPF, comme le montre la trace du registre AT21 v2, où les blocs `DECISION_ORCHESTRATION` sont suivis de blocs `ALLOCATION`.

## 6. Limites

- Les interfaces E2 et A1 sont des API REST simplifiées : pas d'ASN.1, pas d'E2AP ni d'E2SM-KPM/RC normalisés. Il s'agit d'une émulation fonctionnelle et non d'une implémentation conforme O-RAN (spécifications O-RAN WG3 : version à vérifier).
- Le RAN est UERANSIM : le RIC n'agit pas sur l'ordonnanceur radio (PRB) mais sur le partage de capacité HTB au point N3 de l'UPF, qui émule la cellule.
- Une seule xApp, sans gestion de conflit entre xApps.

## 7. Incidents

| Incident | Cause | Parade |
|---|---|---|
| Premier déploiement interrompu (`FileNotFoundError: /etc/6g/agents.yaml`) | Le fichier des agents n'existe que sur 6g | Le chemin est passé en argument au script et le fichier est copié depuis 6g (source unique) ; `set -euo pipefail` a arrêté le script avant toute modification |
| v1 : métriques E2 aléatoires et actions sans effet | Prototype autonome non relié aux agents | v2 : nœud E2 branché sur les agents RAN et UPF, commandes appliquées par `/alloc` |

## 8. Preuves

- `at13v2/captures/campagne_20261208_1013/` : `{statique,ric}_r{1,2}/samples.csv`, `summary.json`, `xapp_log.json`, `synthese.md`
- Code : `at13v2/e2node.py`, `ric.py`, `rapp_a1.py`, `deploy_at13v2.sh`, `run_at13.py`
