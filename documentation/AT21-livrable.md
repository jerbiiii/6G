# Livrable AT21 (v2) : registre infalsifiable des événements et décisions du réseau 6G

> Version 2 du 08/12/2026, qui remplace la v1 (archivée dans `AT21-livrable-v1.md`). L'audit de cohérence (constats C3 et C12) a relevé trois défauts de la v1 :
> - la v1 ne contenait que 164 blocs collectés le 22/11 entre 08:58 et 09:15 ;
> - elle n'enregistrait aucune décision d'orchestration ;
> - elle signait tous les blocs avec une **clé HMAC unique écrite en dur dans le code du dépôt** : toute personne lisant le dépôt pouvait donc forger un bloc valide.

## 1. Objectif

L'objectif est d'enregistrer en continu, dans une chaîne de blocs privée à permission, les **événements réels** de la plateforme :

- état RAN ;
- allocations de la cellule ;
- débuts et fins de violation de SLA ;
- décisions du Near-RT RIC ;
- alertes et mitigations de sécurité.

Chaque domaine signe ses blocs avec sa propre clé. On démontre ensuite qu'une altération est détectée.

## 2. Architecture

```
agent RAN /state ─────────┐ (ran)
agent UPF /cell ──────────┤ (upf)
jumeau /api/state ────────┤ (jumeau)          collecteur.py (6g, période 2 s)
RIC /xapp/log (AT13 v2) ──┤ (near-rt-ric)  ──►  Chain.add(participant, type, données)
capteur AT27 /alerts,     │                     → bloc {index, ts, participant, type, data, prev, hash, sig}
  /mitigation ────────────┘ (capteur-securite)  → registre JSON (écriture atomique)
```

- `hash` est le SHA-256 du contenu canonique du bloc ; `prev` est le hash du bloc précédent.
- `sig` est un HMAC-SHA256 du hash calculé avec la **clé du participant**. Il y a 5 clés de 256 bits, générées au premier lancement dans `~/.at21v2_keys/` (dossier en 700, fichiers en 600), **hors du dépôt Git**.
- Un événement n'est écrit que s'il y a un **changement** : transition de violation, variation d'allocation d'au moins 0,5 Mbit/s, nouvelle décision, nouvelle alerte. Le registre trace donc des faits, et non un échantillonnage périodique.
- Les adresses des sources sont lues dans `/etc/6g/agents.yaml` ; l'URL du RIC est passée en argument.

## 3. Procédure

```bash
cd ~/6G/at21v2
tmux new -d -s at21v2 "python3 collecteur.py data/registre_v2.json \$HOME/.at21v2_keys http://<IP privée vmcp>:30131 300"
python3 outil.py stats   data/registre_v2.json ~/.at21v2_keys
python3 outil.py valider data/registre_v2.json ~/.at21v2_keys
python3 outil.py alterer data/registre_v2.json ~/.at21v2_keys   # attaques sur une copie en mémoire
python3 outil.py tracer  data/registre_v2.json ~/.at21v2_keys V2X
```

Le collecteur a tourné pendant deux scénarios réels « nominal → crise → retour » pilotés par le RIC de l'AT13 v2.

## 4. Résultats mesurés

| | Exécution 1 | Exécution 2 |
|---|---|---|
| Registre | `data/registre_v2.json` | `data/registre_v2_run2.json` |
| Durée couverte | 202 s | 112 s |
| Blocs | 93 | 83 |
| `DECISION_ORCHESTRATION` (RIC) | 40 | 37 |
| Commandes E2 comptées par le RIC sur la même exécution | 40 (campagne AT13, r2) | 37 (`scenario_run2_ric`) |
| `ALLOCATION` (UPF) | 22 | 23 |
| `SLA_VIOLATION_DEBUT` / `FIN` | 14 / 14 | 10 / 10 |
| `ETAT_RAN` / `MITIGATION` / `GENESE` | 1 / 1 / 1 | 1 / 1 / 1 |
| `ALERTE_SECURITE` | 0 (aucune attaque pendant ces scénarios) | 0 |
| Validation complète | valide, 0 erreur | valide, 0 erreur |

Chaque décision du RIC a été enregistrée : 40 sur 40 et 37 sur 37.

La trace de la slice V2X (exécution 1, `captures/trace_V2X_run1.txt`) montre la causalité sur une seconde :

1. bloc 12 : `ALLOCATION` 4,7 Mbit/s ;
2. bloc 14 : `DECISION_ORCHESTRATION` 4,0 ;
3. bloc 17 : `SLA_VIOLATION_DEBUT` (p95 46,6 ms) ;
4. blocs 20 à 23 : décisions 4,9 et `ALLOCATION` 4,9.

**Test d'altération** (sur une copie en mémoire ; le fichier n'est jamais modifié). Les 4 attaques sont détectées dans les deux exécutions :

| Attaque (exécution 1, bloc 14 = décision du RIC) | Détectée | Première erreur signalée |
|---|---|---|
| 1. Modification des données | oui | hash du bloc 14 incohérent |
| 2. Modification des données et recalcul du hash | oui | signature invalide pour `near-rt-ric` ; chaînage rompu au bloc 15 |
| 3. Suppression du bloc | oui | index et chaînage rompus (79 erreurs en cascade) |
| 4. Usurpation (participant remplacé par `capteur-securite`) | oui | hash et signature invalides |

Avec la v1, l'attaque 2 aurait abouti en recalculant aussi le HMAC, puisque la clé était publique dans le dépôt. Avec la v2, elle échoue tant que la clé du participant n'est pas compromise.

## 5. Analyse

- **Mesuré.** Le registre est alimenté par des événements réels et cohérents avec les autres mesures : le nombre de décisions est égal au nombre de commandes E2 du RIC. Il sert de journal d'audit causal (qui a décidé quoi, quand, et dans quel état était le réseau).
- **Déduit.** Pour la 6G, ce registre préfigure la traçabilité des décisions d'IA et d'orchestration multi-domaines (zero-touch, accords de niveau de service multi-opérateurs) : il permet de prouver *a posteriori* qu'une décision a été prise et par quel domaine.

## 6. Limites

- Un seul processus, le collecteur, détient les 5 clés. Une compromission de la VM 6g permet donc de signer pour tous les domaines. Une version répartie placerait chaque clé sur la VM de son domaine (agent RAN sur vmran, agent UPF sur vmupf, RIC sur vmcp).
- Il n'y a pas de consensus distribué (PBFT, Raft, Hyperledger Fabric) : c'est une chaîne de hachage signée, et non un registre partagé entre organisations.
- Le HMAC est symétrique : le vérificateur doit connaître la clé. Des signatures asymétriques (Ed25519) permettraient une vérification publique ; elles n'ont pas été mises en œuvre.
- Aucune alerte de sécurité n'est survenue pendant ces deux scénarios. Le chemin `ALERTE_SECURITE` est codé mais n'a pas été exercé ici (le capteur AT27 a été validé séparément, à l'AT27 v2 et à l'AT28).

## 7. Incidents

| Incident | Cause | Parade |
|---|---|---|
| v1 : clé HMAC unique en dur dans `at21/blockchain.py` | Prototype | v2 : une clé par participant, générée hors dépôt (600) ; la clé v1 est considérée comme publique |
| v1 : aucune décision enregistrée | Le collecteur ne lisait que des métriques | v2 : lecture de `/xapp/log` du RIC et des changements d'allocation |

## 8. Preuves

`at21v2/captures/` : `collecteur_run{1,2}.log`, `stats_run{1,2}.json`, `valider_run{1,2}.json`, `alteration_run{1,2}.json`, `trace_V2X_run1.txt`, `scenario_run2_ric/`. Les registres sont dans `at21v2/data/`.
