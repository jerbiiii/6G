# Audit final A à Z : AT1 à AT28, vérifié sur les machines (05/12/2026)

**Méthode.** Chaque atelier a été vérifié sur trois points :
1. ce qu'annonce le livrable ou l'avancement ;
2. ce que montrent les captures brutes du dépôt ;
3. ce que donnent les machines **aujourd'hui** : services, pods, mesures relancées, scripts rejoués.

Les preuves nouvelles sont dans `audit_20261205/` (dépôt) et `membre1_infrastructure/resultats/at7/audit_20261205/`.

**Légende.**
- **Conforme** : chiffre retrouvé dans les captures, ou reproduit en direct.
- **Conforme, réserve** : le fond tient, mais une formulation ou une valeur est corrigée.
- **Historique** : preuve présente, mais le banc d'origine a été remplacé ; vérifié indirectement.

**État global au moment de l'audit :**
- `verif_plateforme.py` : **18/18 OK** (15:14 UTC) ;
- k3s : 3 nœuds Ready, 15 pods applicatifs Running (`audit_20261205/vmcp/k3s_etat.txt`) ;
- 9 UE en NIA2/NEA2 ;
- MongoDB écoute sur 172.31.41.25.

## 1. Tableau de synthèse

| AT | Annoncé | Vérification du 05/12 | Verdict |
|---|---|---|---|
| AT1 | Open5GS, UERANSIM, outils installés | Open5GS v2.8.0 (vmcp, 6g), UERANSIM v3.3.0, Python 3.12.3, iperf 3.16, MongoDB 8.0.38 | Conforme |
| AT2 | Architecture, interfaces | Document ; interfaces N2/N3/N4/SBI observées en service (capteur AT27 : PFCP depuis vmcp, GTP-U depuis vmran) | Conforme |
| AT3 | Enregistrement, session, ping | `at3_registration.pcap` (338 paquets, 226 SCTP) et `at3_data.pcap` (ping UE 10.45.0.8 ↔ 8.8.8.8) | Conforme |
| AT4 | 3 UE, trafic simultané | Résultats baseline/simultané présents ; le cœur de l'hôte d'origine a été remplacé. En direct : 11 sessions UE simultanées | Historique |
| AT5 | QoS statique / dynamique | `controle.csv` présent ; latence non améliorée, ce que le livrable dit | Historique |
| AT6 / AT6-bis | 3 puis 8 slices | 8 slices : ping UE→UPF OK sur les 8 (`verif_plateforme`) | Conforme |
| AT7 | Cœur réparti en conteneurs LXD | node-cp : 10 NF actives ; node-upf : `ogstun` 10.45.0.1 ; 2 UE enregistrés, ping 0,515 à 0,566 ms. iperf3 TCP UL 97 à 100 et DL 194 à 211 Mbit/s, **contre 347 à 380 en v1**. Cause : AMBR UL 100 / DL 200 de l'abonné partagé (AT6-bis), vu dans MongoDB | Conforme, réserve (débit) |
| AT8 | k3s 3 nœuds, « auto-scaling 1→3→1 » | k3s v1.37.2+k3s1, 3 Ready. **Aucun HPA** : le passage à l'échelle est manuel. Rejoué : `kubectl scale` 1→3 en 0,84 s (1 pod par nœud, service HTTP OK), 3→1 en 2,4 s | Conforme, réserve (terme) |
| AT9 | RTT 0,469 ms, iperf3 7,90 Gbit/s | Pas de preuve brute en v1. Remesuré pod RAN (vm-ran) → pod UPF (vm-upf) : RTT moyen **0,393 ms** (10 pings), **7,90 Gbit/s** ×3, RAM 7 à 11 Mi, CoreDNS résout `cnf-core-service` | Conforme (preuve créée) |
| AT10 | v2 : Fog le plus rapide depuis l'UE | Remesuré le 05/12 à 14:58 (3×50 requêtes, 0 erreur) ; pods Running | Conforme |
| AT11 | Orchestration, scale et migration | `~/at11-scenario.log` (9 actions, « SUCCÈS ») ; 4 pods `at11-orch` Running | Conforme |
| AT12 | Edge 5,85 à 6,15 ms contre Cloud 6,20 à 6,65 ms | Remesuré depuis une UE eMBB réelle (3×50 POST `/predict`, 0 erreur) : Edge p50 **1,95 à 2,08 ms**, Cloud **2,06 à 2,27 ms** (moyenne 2,04 à 2,14 contre 2,92 à 3,08). Le sens se confirme, pas les valeurs absolues | Conforme, réserve (valeurs) |
| AT13 | RIC Near-RT, boucle < 1 s | Pods `e2-node` et `near-rt-ric` Running, `xapp-ran` Succeeded ; métriques E2 aléatoires (dit dans le livrable). Le bilan disait à tort que les pods n'étaient plus déployés : corrigé | Conforme |
| AT14 | 597 × 14 ; 183/202/212 ; 405/192 | Recompté sur `documentation/datasets/*.csv` : identique ; débit moyen 36,59 et latence moyenne 2,17 identiques | Conforme |
| AT15 | 6/6 transitions, interruption 1,8 à 4,4 s | `decomposition.md` : 6/6, IP conservée, de 1,770 à 4,435 s ; gNB B actif (N2 OK) | Conforme |
| AT16 | Crise, contrôleur dynamique p50 0,53 ms, 100 % | p50 0,522 / 0,543 / 0,539 ms, PDR 100 % ×3 | Conforme |
| AT17 | LEO 26,9 ms, GEO 542 ms | 27,0 / 26,85 / 26,71 et 541,83 / 542,01 / 541,86 ms | Conforme |
| AT18 | Régression de 96 à 78 % ; 0 % contre 21 à 33 % hors SLA | Retrouvé. À 6–10 s, la base majoritaire (81,3 %) bat la régression : c'est dit dans le livrable | Conforme |
| AT19 | Optimisation mobilité | Mobilité 7/7/7 slices sans seconde hors SLA, contre réactif 5/5/5 à 5/6/5 | Conforme |
| AT20 | Jumeau temps réel, calibré | Service actif (SSE), `verif` OK. Fidélité : MAPE 5,0 % (RTT ≥ 2 ms). Le mode « sliced » v3a à 109,8 % est publié avec sa correction v3b | Conforme |
| AT21 | Blockchain de traçabilité | Relancée : 164 blocs, `valid=true` ; altération du bloc 10 sur une copie → « hash altéré (tamper détecté) ». Application à la demande (tmux) | Conforme |
| AT22 | QUBO budget, QAOA contre exact | Rejoué (crise, p=1) : exact 35,7043 (identique), glouton 29,3709, QAOA amplification 2,18 (archive 2,17) | Conforme |
| AT23 | LLM local (Ollama/TinyLlama) | Relancé : `/health` OK, `ollama_available=true`, `/dashboard` 200. Imprécisions du LLM dites dans le livrable | Conforme |
| AT24 | F1 0,6301, MAE 4,088 ms | Rejoué ×2 sur le dataset (md5 identique) : identique | Conforme |
| AT25 | F1 0,0328 / 0,0000 / 0,2847 | Rejoué ×2 : identique | Conforme |
| AT26 | Crise : 7/7/7 contre statique 4/4/4 | Retrouvé ; **le réactif fait aussi 7/7/7**. L'apport de MAPE-K tient aux secondes transitoires (dit dans le livrable, omis dans le bilan : corrigé) | Conforme, réserve (bilan) |
| AT27 | ACL N3/N4, détection, NEA2, SUCI | Capteur actif, `n3_acl` et `n4_acl` à true ; 9 UE `integrity[2] ciphering[2]` ; `protectionScheme: 1` dans les 9 configurations chargées. `ciphering_order` = `[NEA2, NEA1, NEA0]`, et non `[NEA2]` comme l'écrivait le bilan : corrigé | Conforme, réserve (bilan) |
| AT28 | Crise 7/8 (intégré) contre 4/8 (référence) | `synthese.md` : 7/7 contre 4/4 ; LEO 1/8 partout (limite connue) | Conforme |

## 2. Écarts trouvés et corrections

| # | Écart | Gravité | Correction |
|---|---|---|---|
| 1 | AT7 : débits v1 non reproductibles (AMBR de l'abonné partagé) | Moyenne | Documenté (bilan, risque 8). Ni l'abonné ni les fichiers AT7 n'ont été modifiés (règle AGENTS §6) |
| 2 | AT8 : « auto-scaling » sans HPA | Faible | Avancement et bilan requalifiés en passage à l'échelle manuel ; test rejoué et conservé |
| 3 | AT9 : chiffres sans preuve brute | Moyenne | Remesuré, preuves dans `audit_20261205/vmcp/` |
| 4 | AT12 : valeurs absolues non reproduites | Faible | Mesure depuis une UE réelle ajoutée ; le sens du résultat est confirmé |
| 5 | Bilan : pods AT13 dits retirés | Faible | Corrigé |
| 6 | Bilan : `ciphering_order: [NEA2]` | Faible | Corrigé en `[NEA2, NEA1, NEA0]`, négociation NEA2 prouvée |
| 7 | Bilan AT26 : comparaison au statique seulement | Faible | Réactif ajouté |
| 8 | AT21/AT23 : services non persistants | Info | Indiqué dans le bilan (risque 9) |
| 9 | `start-at7.sh` contraire aux règles AGENTS (pkill générique) | Info | Signalé ; à ne pas lancer tel quel |

## 3. Incidents pendant l'audit

| Incident | Cause | Parade |
|---|---|---|
| 1re mesure AT9 sans cible (ping et iperf3 en échec) | colonne `awk` $6 décalée par « (28m ago) » dans RESTARTS | IP des pods lues par `jsonpath` |
| 1er test d'altération AT21 non probant | `blockchain.py` lit un chemin absolu, donc le vrai fichier (non modifié) | chemin réécrit dans la copie `/tmp` ; le vrai fichier a été revalidé par l'API |
| `/` d'AT23 renvoie 404 | la route est `/dashboard` | test sur `/dashboard` → 200 |

## 4. Ce que l'audit n'a pas rejoué

- Les campagnes longues AT15 à AT19, AT26 et AT28 n'ont pas été relancées : 20 à 60 min chacune, avec perturbation de la plateforme. Elles sont vérifiées par leurs captures, et la plateforme qui les porte est vérifiée à 18/18.
- AT4 et AT5 portaient sur l'ancien cœur de l'hôte 6g, remplacé depuis. Ils sont vérifiés indirectement (multi-UE et QoS par slice en direct).

**Conclusion.** Sur 28 ateliers, aucun résultat n'est infirmé sur le fond. Il y a 5 réserves (AT7, AT8, AT12, AT26, AT27), toutes de formulation ou de valeur absolue, et une preuve manquante a été créée (AT9) ; tout est corrigé dans `BILAN_FINAL.md` et `avancement.md`. La plateforme est opérationnelle (18/18).
