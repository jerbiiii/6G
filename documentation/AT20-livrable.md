# AT20 : jumeau numérique temps réel du réseau 6G (v3)

**Statut :** Terminé (preuve : `at20v2/captures/`, `at20v2/data/`)
**Date :** 2026-12-03/04 (v1 du 2026-11-22 : `AT20-livrable-v1.md`, requalifiée)
**Machines :** agents sur `vmran`, `vmupf`, `vmcp` ; jumeau sur `6g` (service `6g-twin`, 127.0.0.1:8090, accès par tunnel SSH)

> Remarque de suivi : « le digital twin n'est pas en temps réel et n'est pas bien fait ». L'audit l'a confirmé. La v1 pingait `10.45.0.1` **depuis l'hôte 6g** (hors du chemin UE), affichait des valeurs sans source (« 45 sessions », « 4 cellules », « MAPE 2,21 % ») et rafraîchissait toutes les 5 s sans flux continu. La v3 est reconstruite de zéro.

---

## 1. Objectif

Un jumeau qui (1) **reflète en temps réel** l'état mesuré du réseau (8 slices, trafic, files, sessions, services), (2) **prédit** les SLA d'une configuration avant de l'appliquer (what-if), et (3) **se valide lui-même** : il applique la configuration au réseau réel et compare la prédiction à la mesure.

## 2. Architecture

```
vmran  agent RAN (9100) : sondes ping 5 Hz par slice UE -> passerelle UPF (vrai chemin N3), flux trafgen
vmupf  agent UPF (9100) : débit offert/servi, file (paquets + octets), rejets par classe HTB, cellule émulée
vmcp   agent CP  (9100) : sessions par S-NSSAI (métriques SMF), état des 10 NF, gNB/UE vus par l'AMF
            │  HTTP JSON, 1 Hz
6g     6g-twin (127.0.0.1:8090) : sync 1 Hz -> modèle -> calibration -> SSE /stream -> tableau de bord
            ├── /api/state | /api/history | /api/catalog | /api/scenarios | /api/validations
            ├── POST /api/whatif (prédiction) | POST /api/apply (application réelle 30 s + comparaison)
            └── data/twin3_AAAAMMJJ.csv (1 ligne/slice/s), data/validations.jsonl, data/calib.json
```

- **Temps réel** : le jumeau se synchronise chaque seconde et pousse les données au navigateur par Server-Sent Events, sans rafraîchissement manuel. Le tableau de bord (`dashboard.html`, JS natif) affiche la topologie animée, un tableau par slice (mesure, prédiction, estimation d'état, SLA, allocation), les courbes, le panneau what-if et l'historique des validations.
- **Modèle** (`TwinModel`, `twin_server.py`) : modèle fluide de la cellule HTB.
  - Partage : garanties HTB (`rate`/`ceil`) et emprunt par priorité (waterfill), exprimés en **octets sur le fil** (en-têtes GTP-U, UDP, IP et Ethernet : facteur 1,047).
  - En fifo : les flux UDP à débit constant gardent leur débit, TCP prend le reste.
  - Attente par slice selon trois régimes : *stable* (rafales de 2 ms + terme M/D/1, × k calibré), *UDP saturé* (tampon plein = 300 paquets × taille sur le fil / débit, plus les pertes), *TCP saturé* (fraction k_tcp du tampon).
  - Taille des paquets : UDP 1286 octets (calculée), TCP 1350 octets (mesurée par `tc`).
  - RTT = base (à vide **ou** en charge, calibrée séparément) + attente.
- **Comparaison équitable** : la prédiction est moyennée sur la **même fenêtre de 5 s** que la sonde RTT.
- **Calibration en ligne** seulement en régime établi (même mode, mêmes régimes, charge stable à ±15 % sur 5 s). Elle est persistée dans `data/calib.json` et relue au redémarrage.
- **Estimation d'état** (indépendante du modèle) : base + file mesurée (octets) / débit servi (loi de Little).

## 3. Procédure

1. Fidélité en continu pendant la campagne AT6-bis e (fifo ×3, statique ×3, dynamique ×2), soit 7792 échantillons slice×seconde : `fidelite_campagne.py`.
2. Validation par scénarios : `run_scenarios.py <dossier> 2`. Pour chacun des 5 scénarios S1 à S5, le what-if est prédit **avant** application, puis la configuration est appliquée réellement pendant 30 s, mesurée sur [t+8 s, t+30 s] et comparée. 2 exécutions, soit 10 validations.
3. Métriques complémentaires : `metriques_scenarios.py`.

## 4. Résultats

### 4.1 Validation par scénarios (`captures/scenarios_20261203_2311/`)

| Scénario | r1 : MAE RTT / MAPE RTT ≥ 2 ms / accord SLA | r2 |
|---|---|---|
| S1 rafale eMBB sans slicing (fifo) | 8,47 ms / 8,9 % / 87,5 % | 4,98 ms / 5,3 % / 100 % |
| S2 rafale eMBB, slicing statique | 2,39 ms / 8,7 % / 100 % | 0,22 ms / 0,1 % / 100 % |
| S3 accident V2X, statique | 0,68 ms / 0,5 % / 100 % | 0,39 ms / 0,3 % / 100 % |
| S4 accident V2X, HTB avec emprunt | 0,54 ms / 3,2 % / 100 % | 0,41 ms / 3,1 % / 100 % |
| S5 cellule dégradée 100 → 50 Mbit/s | 0,25 ms / 0,0 % / 100 % | 0,21 ms / 0,1 % / 100 % |

**Total (10 validations)** : MAE RTT 1,85 ms (médiane 0,41 ms), **MAPE sur les RTT ≥ 2 ms : 5,0 %** (n = 26), MAPE du débit servi 2,3 à 6,6 %, **accord de décision SLA 98,8 %**.

Exemple S3 r2 (prédit / mesuré) : V2X 386,6 / 384,7 ms (SLA violé prévu et constaté), eMBB 119,6 / 119,7 ms, URLLC 0,51 / 0,36 ms.

La MAPE RTT « brute » (toutes slices) vaut 66,3 % en moyenne : elle est dominée par les slices à moins de 1 ms, où 0,3 ms d'écart fait 80 %. C'est pourquoi nous rapportons l'erreur absolue et la MAPE restreinte aux RTT ≥ 2 ms.

### 4.2 Fidélité continue pendant la campagne e (`captures/fidelite_campagne_e.md`, modèle v3a)

| Mode | MAPE modèle, régime établi (moy. / méd.) | Estimation d'état (moy. / méd.) |
|---|---|---|
| fifo | 8,6 % / 5,8 % | 7,5 % / 1,4 % |
| sliced | 109,8 % / 99,3 % (erreur absolue médiane 0,5 ms) | 62,2 % / 69,2 % |

Ventilation par régime (sliced) : TCP saturé 117,0 / 117,7 ms (5 %), UDP saturé 5 à 8 %, *stable* 0,43 / 0,89 ms. Les deux causes ont été corrigées en v3b : base en charge et taille de paquet UDP. Le résultat est vérifié par les validations du §4.1, faites avec la v3b.

### 4.3 Progression

| Version | Fidélité RTT | Cause principale de l'erreur |
|---|---|---|
| v1 (22/11) | « 2,21 % » non sourcé | sonde hors du chemin UE |
| v2 (03/12, 10:40) | MAPE 300 % | M/M/1 (Poisson) sur trafic à débit constant, prédiction sur 1 s contre sonde sur 5 s, base contaminée par la file |
| v3a (03/12, 11:11) | régime établi : fifo 8,6 %, sliced 110 % (0,5 ms) | base mesurée à vide, paquet UDP surestimé |
| v3b (04/12) | **RTT ≥ 2 ms : 5,0 %, accord SLA 98,8 %** | — |

## 5. Analyse

- Dans les régimes qui comptent pour les décisions (files saturées, TCP élastique, fifo commune), le modèle est précis à environ 5 %. Il est **explicable** : 386 ms = 300 paquets × 1286 o × 8 / 8 Mbit/s.
- En régime stable, le RTT réel (0,35 à 0,5 ms) est **inférieur** à la base mesurée à vide (environ 0,8 ms). Il a fallu une base « en charge » distincte. L'hypothèse d'une cause liée au CPU et à la coalescence des interruptions **n'est pas vérifiée**.
- Le facteur k du régime stable converge vers sa borne basse (0,1) : avec un `burst` HTB de 15 Ko, les rafales de 2 ms ne font presque pas de file. Le terme de rafale du modèle est trop pessimiste mais sans conséquence sur les SLA.
- Le jumeau a aussi servi d'**instrument de diagnostic** : l'écart entre prédiction et mesure a révélé le défaut d'isolation du tampon d'envoi de l'UPF (AT6-bis §6).

## 6. Limites

- Modèle de la **cellule émulée** (HTB), pas d'un canal radio. Il ne prédit pas la mobilité ni le handover (UERANSIM ne les fournit pas).
- Une seule cellule. Les scénarios ont des charges fixes. TCP est modélisé par une fraction de tampon calibrée et non par sa dynamique.
- Le premier essai après redémarrage du jumeau, avant calibration, est moins précis (S1 r1 : 87,5 % d'accord SLA).
- API non authentifiée, écoute locale uniquement (tunnel SSH).

## 7. Incidents

| Incident | Cause | Parade |
|---|---|---|
| MAPE 300 % (v2) | modèle poissonnien, fenêtres décalées | modèle fluide + fenêtre de 5 s + calibration en régime établi |
| Prédiction « stable » pour eMBB à 194 ms mesurées | capacité comptée en débit utile au lieu des octets sur le fil | facteur 1,047 |
| `base_load` appris pendant une transition (3 ms) | file résiduelle de la phase précédente | borne à 1,5 × la base à vide |
| Calibration perdue au redémarrage (S1 : MAPE 90 %, accord SLA 37,5 %) | paramètres en mémoire seulement | `data/calib.json` ; valeurs initiales k_tcp mesurées (0,95 fifo, 1,0 slice) |
| Partage fifo au prorata (débit eMBB prédit 58 % faux) | file à perte en queue : UDP garde son débit | partage UDP prioritaire, TCP reçoit le reste |
| Validation interrompue (`scenarios_20261203_2309_INTERROMPU_modele_v3b`) | arrêt volontaire pour corriger le modèle | conservée comme trace |

## 8. Fichiers

`at20v2/twin_server.py`, `dashboard.html`, `run_scenarios.py`, `metriques_scenarios.py`, `fidelite_campagne.py` ; agents dans `at6bis/agents/` ; données dans `at20v2/data/` ; preuves dans `at20v2/captures/`. Accès : `ssh -L 8090:127.0.0.1:8090 <6g>`, puis http://localhost:8090.
