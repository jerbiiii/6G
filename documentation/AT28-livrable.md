# AT28 : projet intégrateur, démonstration de bout en bout de la plateforme 6G émulée

**Statut :** Terminé (preuve : `at28/captures/demo_20261203_2311_r1`, `_r2`, `demo_emprunt_r1`, `_r2`)
**Date :** 2026-12-03/04
**Machines :** `6g` (orchestration, jumeau `6g-twin`, solveurs), `vmcp` (cœur Open5GS), `vmran` (gNB + 11 UE UERANSIM, agent RAN), `vmupf` (UPF, cellule émulée, capteur `6g-sec`)

> Rappel d'honnêteté : Open5GS et UERANSIM sont des composants 5G. Les capacités « 6G » (8 slices, jumeau temps réel, optimisation QUBO/QAOA, sécurité par slice) sont **émulées** par les couches ajoutées dans les ateliers AT6-bis, AT20, AT22 et AT27.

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
