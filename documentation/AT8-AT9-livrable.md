# Livrable AT8 et AT9 (v2) : CNF conteneurisée réelle et élasticité automatique (HPA) sur k3s

> Version 2 du 08/12/2026. Il n'existait pas de livrable dédié à ces deux ateliers (constat C11). L'audit de cohérence a relevé deux manques :
> - **C6 (AT9)** : aucune image n'avait été construite ; les CNF tournaient sur `python:3.11-alpine` et `alpine:latest`, avec des scripts montés par ConfigMap ;
> - **C7 (AT8)** : aucun HPA n'était défini, et le passage à l'échelle était manuel.

## 1. Objectif

- **AT9** : construire une vraie image de fonction réseau conteneurisée (CNF), la distribuer sur les nœuds du cluster et la déployer.
- **AT8** : démontrer le passage à l'échelle automatique sous charge et mesurer :
  - les délais de réaction ;
  - le nombre de répliques ;
  - l'effet sur la latence et le débit de service ;
  - le retour à l'état initial.

## 2. CNF `slice-api` (AT9)

- **Code** `at9v2/app/cnf_slice_api.py`. Points d'accès :
  - `/health` ;
  - `/slices` : catalogue des 8 slices, ConfigMap générée depuis `/etc/6g/slices.yaml` ;
  - `/admission?slice=&mbps=` : contrôle d'admission par rapport au `rate_mbps` du catalogue ;
  - `/work?ms=` : travail CPU borné, pour la charge.
- **Image** `at9v2/app/Dockerfile` :
  - base `python:3.11-alpine` ;
  - utilisateur non-root (uid 10001) ;
  - `HEALTHCHECK`.
- **Construction** sur la VM 6g avec Docker 29.9.3 : `cnf-slice-api:v2-cd1b47da` (étiquette = empreinte du code), 20,5 Mo compressée. L'archive est exportée par `docker save` (sha256 `5937b1cb730b…`).
- **Test local** avant déploiement : `docker run` donne `/health` OK, 8 slices, PLMN 999/70, admission URLLC 8 Mbit/s refusée (rate 6), `id` = uid 10001 (fichier `captures/test_docker_local.txt`).
- **Distribution** sans registre : l'archive est copiée sur vm-cp, vm-ran et vm-upf (empreinte vérifiée), puis importée par `sudo k3s ctr images import` dans le containerd de k3s. Le déploiement utilise `imagePullPolicy: Never`, et l'événement kubelet indique « already present on machine ».

## 3. Déploiement et HPA (AT8)

Script `at9v2/deploy_at9v2.sh <tag>` (namespace `at9v2-cnf`, relançable) :

- Deployment avec requête de 100 m CPU, limite de 200 m, sonde de disponibilité `/health` ;
- Service NodePort 30190 ;
- HPA `autoscaling/v2` :
  - métrique : CPU moyen, cible 50 % de la requête ;
  - de 1 à 4 répliques ;
  - `scaleDown.stabilizationWindowSeconds: 60`, au lieu de 300 s par défaut, pour un essai court ;
- métriques fournies par le metrics-server de k3s.

Campagne `at9v2/campagne_hpa.py` (sur vmcp) :

- 30 s de repos ;
- 240 s de charge : 12 fils, `GET /work?ms=40` en boucle ;
- 150 s de retour ;
- échantillonnage du HPA et du Deployment toutes les 5 s ;
- latence de chaque requête côté client ;
- 2 exécutions.

## 4. Résultats mesurés (`at9v2/captures/hpa_r{1,2}/`)

| Indicateur | r1 | r2 |
|---|---|---|
| Première décision de montée en charge (après le début de la charge) | 21,1 s | 26,4 s |
| Répliques maximales | 4 | 4 |
| Délai pour atteindre 4 répliques | 47,1 s | 57,7 s |
| Retour à 1 réplique après la fin de la charge | 104,0 s | 98,8 s |
| Requêtes / erreurs | 14 742 / 0 | 14 492 / 0 |
| 1re fenêtre de 10 s (1 réplique) : débit, p50, p95 | 19,0 req/s ; 400 ms ; 1 510 ms | 21,5 req/s ; 394 ms ; 1 510 ms |
| Dernière fenêtre de charge (4 répliques) : débit, p50, p95 | 61,9 req/s ; 162 ms ; 395 ms | 62,5 req/s ; 164 ms ; 390 ms |

Séquence observée en r1 : CPU mesuré à 143 % de la requête, 3 répliques demandées, puis 200 % et 4 répliques. En régime établi, le CPU reste entre 189 et 200 % avec 4 répliques.

## 5. Analyse

- **Mesuré.** Le passage à l'échelle est automatique et reproductible : première décision entre 21 et 26 s, 4 répliques entre 47 et 58 s. Le délai est dominé par la période de collecte du metrics-server (fenêtre d'environ 15 à 30 s) et par la boucle du HPA (15 s), et non par le démarrage des pods, qui est quasi immédiat puisque l'image est déjà présente.
- **Mesuré.** Avec 4 répliques, le débit est multiplié par environ 3,2 (de 19 à 62 req/s), le p50 est divisé par environ 2,5 et le p95 par environ 3,8. Aucune requête n'est perdue pendant les montées et les descentes.
- **Mesuré.** Le CPU moyen reste proche de 200 % de la requête, c'est-à-dire de la limite de 200 m, une fois les 4 répliques atteintes. Le plafond `maxReplicas: 4` est donc le facteur limitant : la charge demandait davantage de répliques.
- **Déduit.** C'est le mécanisme d'élasticité attendu des fonctions réseau en 6G (cœur et Edge natifs cloud). Une politique fondée sur une métrique métier (sessions, débit offert par slice) plutôt que sur le CPU serait plus pertinente pour une CNF ; elle demanderait un adaptateur de métriques personnalisées, non déployé ici.

## 6. Limites

- Le générateur de charge tourne sur vmcp, qui est aussi un nœud du cluster : il consomme une partie du CPU disponible.
- Il n'y a pas de registre d'images : la distribution par `ctr import` doit être refaite sur chaque nœud à chaque version.
- La fenêtre de stabilisation est volontairement réduite à 60 s. En production, la valeur par défaut de 300 s limite les oscillations.
- La CNF n'est pas une fonction 3GPP : c'est un service d'admission adossé au catalogue, et non un AMF, SMF ou UPF conteneurisé. Le cœur Open5GS tourne en services systemd (AT6-bis).

## 7. Incidents

| Incident | Cause | Parade |
|---|---|---|
| Transfert des images lent, environ 3 min par nœud | Copie `scp -3` relayée par le poste local | Accepté ; un registre privé k3s éviterait ce relais |
| v1 sans image ni HPA | Atelier initial limité aux ConfigMaps et à un passage à l'échelle manuel | v2 : Dockerfile, import containerd, HPA mesuré |

## 8. Preuves

`at9v2/captures/` : `test_docker_local.txt`, `deploy.log`, `hpa_r{1,2}/hpa_timeline.jsonl`, `resume.json`, `captures_hpa_r{1,2}.log`. Code : `at9v2/app/`, `deploy_at9v2.sh`, `campagne_hpa.py`.
