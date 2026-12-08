# Livrable AT12 (v2) : IA à l'Edge (MEC) contre IA dans le Cloud

> Version 2 du 08/12/2026, qui remplace la v1 (archivée dans `AT12-livrable-v1.md`, avec la remesure de l'audit du 05/12). L'audit de cohérence a relevé deux problèmes :
> - **C8** : la v1 servait un kNN à 3 classes (eMBB/URLLC/mMTC), entraîné sur des données synthétiques tirées au hasard, et les requêtes `/predict` utilisaient des entrées aléatoires ;
> - **C13** (nouveau, 08/12) : la mesure « depuis l'UE » du 05/12 liait seulement l'adresse source de l'UE (`source_address`). `ip route get 172.31.47.81 from 10.45.0.7` montre que ce trafic sort par l'interface de la VM (`enp39s0`) et **ne traverse pas le chemin 5G**. Les chiffres « UE » du 05/12 ne mesurent donc pas le chemin UE → gNB → UPF.

## 1. Objectif

L'objectif est de servir un vrai modèle de la plateforme à deux emplacements et de comparer leur latence de bout en bout vue par une UE, en passant par le plan utilisateur 5G :

- à l'**Edge** : MEC au point N6 de l'UPF ;
- dans le **Cloud** : nœud du plan de contrôle.

On vérifie aussi que le modèle servi donne les mêmes résultats que le modèle d'origine.

## 2. Modèle servi

- Il s'agit du modèle AT24 v2 de **prédiction de violation de SLA à t+5 s** sur les **8 slices** : régression logistique standardisée, 28 variables, entraînée sur le jeu AT14 v2 (39 358 lignes, avant le 05/12).
- `at12v2/export_modele.py` réentraîne le modèle (F1 de test sklearn = 0,8074, identique à l'AT24) et l'exporte en JSON (moyennes, écarts-types, coefficients). Le script extrait aussi **600 lignes réelles** du jeu de test du 05/12 (dont 204 violations), avec la probabilité calculée par sklearn.
- `server_v2.py` fait l'inférence en Python pur dans `python:3.11-alpine`, sans dépendance : `POST /predict {"x": [28 valeurs]}`.

## 3. Architecture (namespace `at12v2-edge-ia`)

| Emplacement | Nœud | NodePort | Justification |
|---|---|---|---|
| Edge (MEC) | vm-upf | 30122 | Co-localisé avec l'UPF : le trafic de l'UE sort en N6 et atteint le service sans autre saut |
| Cloud | vm-cp | 30123 | Nœud central (plan de contrôle) |

vm-ran n'a pas été retenu comme Edge (placement de la v1). Ce nœud héberge le gNB et l'UE : un ping depuis `uesimtun1` vers l'IP de vm-ran perd 100 % des paquets, car la réponse est locale et ne repasse pas par l'UPF. Depuis l'UE, vm-upf répond en 0,83 ms en moyenne et vm-cp en 1,09 ms (`ping -I uesimtun1`, 5 paquets). La v1 (`at12-edge-ia`) est laissée intacte.

## 4. Protocole de mesure (`mesure_at12v2.py`, sur vmran)

- **Client UE** : socket lié à l'interface de l'UE eMBB (`uesimtun1`, 10.45.0.7, découverte par le sous-réseau de la slice) par **`SO_BINDTODEVICE`** (droits root). Le trafic suit donc le chemin UE → gNB → N3 (GTP-U) → UPF → N6.
- **Client hôte** : route normale de la VM, pour référence.
- 600 requêtes réelles par cible, en alternance Edge/Cloud, après 5 requêtes de chauffe. Une connexion TCP est ouverte par requête (le serveur parle HTTP/1.0).
- Pour chaque requête, on contrôle :
  - l'écart de probabilité avec sklearn ;
  - le F1 des prédictions servies ;
  - le temps d'inférence mesuré dans le pod.
- 3 exécutions.

## 5. Résultats mesurés (`at12v2/captures/mesure_r{1,2,3}.json`)

| Client → cible | p50 (ms) r1 / r2 / r3 | Moyenne (ms) | p95 (ms) |
|---|---|---|---|
| **UE → Edge (UPF)** | **1,220 / 1,206 / 1,235** | 1,261 / 1,248 / 1,304 | 1,56 / 1,55 / 1,68 |
| UE → Cloud (vm-cp) | 1,315 / 1,305 / 1,322 | 1,384 / 1,372 / 1,398 | 1,78 / 1,79 / 1,82 |
| Hôte vmran → Edge | 0,646 / 0,663 / 0,645 | 0,686 / 0,697 / 0,674 | 0,91 / 0,94 / 0,87 |
| Hôte vmran → Cloud | 0,611 / 0,610 / 0,613 | 0,640 / 0,654 / 0,655 | 0,83 / 0,93 / 0,89 |

Valeurs identiques dans toutes les exécutions et pour les deux cibles :

- 0 erreur ;
- temps d'inférence dans le pod de 0,006 à 0,007 ms ;
- **écart maximal avec sklearn de 1,2 × 10⁻¹⁵** ;
- **F1 des prédictions servies = 0,8242** sur les 600 lignes.

## 6. Analyse

- **Mesuré.** Pour l'UE, l'Edge placé à l'UPF est le plus rapide dans les 3 exécutions : environ 0,09 à 0,10 ms de moins au p50 et 0,10 à 0,12 ms de moins en moyenne, soit environ 7 %. Le chemin 5G (GTP-U, UPF) double à peu près la latence par rapport à l'hôte (de 0,65 à 1,2 ms).
- **Mesuré.** Depuis l'hôte vmran, hors chemin 5G, le Cloud est légèrement plus rapide (0,61 contre 0,65 ms). L'avantage de l'Edge vient donc de sa position sur le chemin de l'UE (N6 local), et non d'une machine plus rapide.
- **Déduit.** L'écart absolu est faible parce que les 4 VM sont dans le même VPC AWS (moins de 0,5 ms entre elles). Dans un déploiement réel, un Cloud situé à plusieurs dizaines ou centaines de kilomètres ajouterait plusieurs millisecondes, ce qui rendrait l'Edge indispensable aux slices URLLC (SLA de 5 ms) et ISAC (8 ms). Cette distance n'a pas été émulée (pas de `netem` sur le lien vers le Cloud).
- **Mesuré.** Le modèle servi est mathématiquement identique au modèle d'origine (écart de l'ordre de l'arrondi en double précision). L'inférence coûte moins de 10 µs : la latence est dominée par le réseau.
- **Comparaison avec le 05/12.** Les valeurs « UE » de l'audit du 05/12 (environ 2 ms) ne sont pas comparables : le chemin aller ne passait pas par le tunnel (constat C13).

## 7. Limites

- Pas d'émulation de la distance vers le Cloud ; il y a un seul pod par emplacement, sans charge concurrente.
- Le modèle reçoit des vecteurs de variables déjà calculés, tirés du jeu de test : la construction en ligne des variables (historique sur 5 s) n'est pas déployée dans le pod.

## 8. Incidents

| Incident | Cause | Parade |
|---|---|---|
| Export interrompu (`FileNotFoundError: ../at14v2/dataset_6g_v2.csv.gz`) | Le jeu AT14 v2 se trouve dans `captures/build_20261208/` | Chemin corrigé (1 échec) |
| Edge sur vm-ran injoignable par le tunnel de l'UE (ping à 100 % de perte) | Le nœud héberge l'UE : réponse locale, asymétrique | Edge déplacé sur vm-upf (MEC au N6), ce qui est architecturalement correct |
| Mesure « UE » du 05/12 hors chemin 5G | `source_address` ne force pas l'interface de sortie | `SO_BINDTODEVICE` sur `uesimtun1` |

## 9. Preuves

`at12v2/captures/export.log`, `mesure_r{1,2,3}.json`, `at12v2/deploy.log` ; code `at12v2/export_modele.py`, `server_v2.py`, `deploy_at12v2.sh`, `mesure_at12v2.py` ; modèle `at12v2/modele.json`, échantillon `echantillon_test.json`.
