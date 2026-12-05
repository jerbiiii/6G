# Bilan final et clôture : projet fédérateur 3, plateforme 6G émulée

**Date de clôture :** 05/12/2026
**Dépôt :** `~/6G` sur la VM `6g` (GitHub, branche `main`)
**État vérifié le jour de la clôture :** 18/18 points OK (`integration/systemd/verif_plateforme.py`), après un redémarrage simultané des 4 VM sans aucune intervention.

> Open5GS (v2.8.0) et UERANSIM (v3.3.0) sont des composants **5G**. Les capacités « 6G » sont **émulées et mesurées** par les couches ajoutées : 8 slices, jumeau numérique temps réel, boucle MAPE-K, optimisation QUBO, prédiction de mobilité, sécurité par slice, NTN, démonstration intégrée. Ce n'est pas un réseau 6G commercial.

## 1. Statut des ateliers

| Ateliers | Statut | Preuve principale |
|---|---|---|
| AT1 à AT9, AT11 | Terminé (v1, valide) | `avancement.md`, livrables d'origine |
| AT10 Edge/Fog/Cloud | **Terminé, v2** (05/12) : depuis une UE réelle, le Fog sur la VM de l'UPF est le plus rapide (p50 1,10 à 1,13 ms), devant l'Edge sur la VM du gNB (1,39 à 1,42 ms) ; le « gain ~30 % » de la v1 n'est pas confirmé | `at10v2/captures/mesure_20261205_1458/`, `documentation/AT10-livrable-v2.md` |
| AT6-bis : 8 slices (remarque « 3 slices = 5G ») | Terminé | `at6bis/captures/campagne_20261203e`, `campagne_20261204f_dynamique_v2` |
| AT12, AT13, AT14, AT21, AT23, AT24, AT25 | Terminé (v1, valide ; AT13 : métriques E2 aléatoires, dit dans le livrable ; AT24/AT25 : F1 faibles mais calculés réellement) | `documentation/ATxx-livrable.md`. Scripts et captures copiés dans le dépôt le 05/12. AT12/AT13 : code dans des ConfigMap k3s, exportés dans `at12/` et `at13/`. Les pods AT13 ne sont plus déployés (seuls les ConfigMap et Services restent) |
| AT15 Mobilité | **Terminé, v2** : 2 gNB réels, 6 transitions sur 6, IP conservée, interruption de 1,8 à 4,4 s | `at15v2/captures/` |
| AT16 V2X | **Terminé, v2** : V2N2V réel ; en crise, le contrôleur dynamique donne p50 0,53 ms et 100 % de messages livrés | `at16v2/captures/campagne_20261204_1833/` |
| AT17 NTN | **Terminé, v2** : netem sur le GTP-U réel ; LEO 26,9 ms, GEO 542 ms | `at17v2/captures/` |
| AT18 Prédiction | **Terminé, v2** : régression de 96 à 78 % selon l'anticipation ; sur la cellule réelle, 0 % du temps hors SLA (réactif : 21 à 33 %) | `at18v2/captures/` |
| AT19 Optimisation mobilité | **Terminé, v2** | `at19v2/captures/` |
| AT20 Jumeau numérique | **Terminé, v3** : temps réel (SSE 1 Hz), modèle calibré, what-if appliqué au réseau | `at20v2/captures/` |
| AT22 Quantique | **Terminé, v2** : QUBO avec budget, 8 slices, QAOA simulé contre solveur exact | `at22v2/captures/` |
| AT26 AI-native | **Terminé, v2** : MAPE-K et jumeau ; SLA tenus en crise 7/7/7 (statique 4/4/4) | `at26v2/captures/campagne_20261204_1849/` |
| AT27 Cybersécurité | **Terminé, v2 défensive** : ACL N3/N4, détection, limiteur par slice, NEA0 retiré | `at27v2/captures/` |
| AT28 Intégrateur | **Terminé, v2** : démonstration de 180 s qui intègre tous les ateliers ; en crise, 7/8 SLA (intégré) contre 4/8 (référence 5G) ; V2X livré à 100 % contre 68 à 71 % | `at28v2/captures/synthese.md` ; rapport visuel https://claude.ai/artifact/1QNcNNxhX4c9YBJYXJMTa3 |

## 2. Suivi des constats de l'audit du 03/12

| # | Constat | État au 05/12 |
|---|---|---|
| §2 | Résultats non mesurés (AT15, AT16, AT17, AT18, AT19, AT20, AT26) | Remesurés en v2/v3 sur la plateforme réelle. Les scripts v1 sont archivés dans `archives_v1/` avec un avertissement |
| 1 | QUBO sans contrainte de budget (AT22) | Corrigé (v2) |
| 2 | Sécurité sans détection réelle (AT27) | Corrigé (v2 défensive) |
| 3 | NEA0 préféré, SUCI en clair | Corrigé : `ciphering_order: [NEA2]` sur vmcp, `protectionScheme: 1` sur les 9 UE (vérifié le 05/12) |
| 4 | N3/N4 ouvertes | Corrigé : ACL du capteur AT27 (`n3_acl`, `n4_acl` actives) |
| 5 | Le cœur n'acceptait que SST 1 | Corrigé : 8 slices de bout en bout (AT6-bis) |
| 6 | Trois cœurs Open5GS en parallèle | **Partiel** : les services en boucle sont désactivés (hssd/pcrfd sur vmcp et vmupf, upfd sur 6g). L'ancien cœur de l'hôte 6g et les conteneurs LXD restent actifs, car AT4 à AT7 en dépendent. Ils ne servent pas à la plateforme répartie |
| 7 | Doublons et dates dans `avancement.md` | Corrigé : doublon archivé, avancement à jour |
| 8 | Scripts hors dépôt | Corrigé : copiés dans le dépôt (`at12`, `at14`, `at21`, `at23`, `at24`, `at25`, `archives_v1/`) |
| 9 | Gain Edge ~30 % non fondé (AT10) | Corrigé : remesuré (AT10 v2), conclusion inversée |

## 3. Exploitation

- **Démarrage :** automatique. Unités systemd `6g-gnb` et `6g-ue@*` (vmran), `6g-gnb-b` (6g), `6g-v2x` (vmupf), agents `6g-agent`, `6g-twin`, `6g-sec`. Voir `integration/systemd/README.md`.
- **Vérifier :** sur 6g, `python3 ~/6G/integration/systemd/verif_plateforme.py` (18 points OK/KO).
- **Dashboard en direct :** `ssh -L 8090:127.0.0.1:8090 6g`, puis http://127.0.0.1:8090/.
- **Rejouer la démo finale :** `documentation/AT28-livrable.md` §0 (poser d'abord la file netem, RAN arrêté).
- **Après un arrêt AWS :** les IP publiques changent, il faut mettre à jour `ip.txt`. Les IP privées et le reste ne bougent pas.

## 4. Risques et limites restants (connus, documentés)

1. **Mises à jour automatiques Ubuntu.** 65 mises à jour de sécurité attendent sur vmran ; elles seront installées par `apt-daily-upgrade`, le 06/12 vers 06:45 UTC. Elles peuvent redémarrer des services. Les watchdogs systemd relancent le gNB et les UE, mais lancer `verif_plateforme.py` avant toute démonstration.
2. **Ancien cœur de l'hôte 6g et conteneurs LXD** (audit, point 6) : conservés pour AT4 à AT7 ; ils partagent la même base MongoDB.
3. **Mobilité :** UERANSIM n'a pas de handover N2/Xn. La mobilité passe par une perte de couverture, avec environ 4 s d'interruption.
4. **Satellite LEO :** les 26 ms de propagation cassent les SLA critiques, et le contrôleur ne choisit pas encore le chemin selon la slice.
5. **Sécurité :** le gain du limiteur sur les SLA n'est pas démontré (seule la chaîne détection → action en 3 à 5 s l'est).
6. **Données synthétiques assumées :** trajectoires du convoi (AT18), métriques E2 (AT13), dataset AT14 issu de mesures antérieures.
7. **Ressources :** les 3 VM sont dans le même sous-réseau AWS ; Edge, Fog et Cloud, ainsi que la radio, sont émulés.

## 5. Clôture

Les ateliers AT1 à AT28 sont au statut « Terminé » avec preuve. La plateforme a été vérifiée après un redémarrage complet. Les risques restants sont listés en section 4.
