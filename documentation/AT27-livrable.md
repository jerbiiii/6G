# AT27 : cybersécurité avancée du réseau 6G (v2, durcissement mesuré)

**Statut :** Terminé (preuve : `at27v2/captures/`)
**Date :** 2026-12-03 (v1 : 2026-11-22, voir `AT27-livrable-v1.md`)
**Machines :** `6g` (MongoDB), `vmcp` (cœur Open5GS 2.8.0), `vmran` (UERANSIM 3.3.0), `vmupf` (UPF)

> Cadre : uniquement du durcissement défensif sur notre propre plateforme, avec des contrôles **non intrusifs** avant et après (lecture de configuration, journaux, test de connexion TCP, test de charge sur notre propre slice). Aucun outil d'attaque n'a été écrit ni utilisé.

---

## 1. Objectif

1. Corriger les faiblesses réelles que l'audit v1 n'avait pas vues : chiffrement NAS désactivé, identité d'abonné en clair, base d'abonnés ouverte, filtrage N3/N4 absent.
2. Ajouter une détection réseau et une mitigation pilotables, adaptées au découpage en 8 slices.
3. Prouver chaque correction par une mesure avant/après, sans casser les sessions des 8 slices.

## 2. Constat avant durcissement (`captures/avant_durcissement.txt`)

| # | Constat (mesuré) | Preuve | Risque |
|---|---|---|---|
| C1 | NAS : `Selected integrity[2] ciphering[0]` pour tous les UE, c'est-à-dire NIA2 avec **NEA0 (aucun chiffrement)**. `amf.yaml` : `ciphering_order: [NEA0, NEA1, NEA2]` | log UE UERANSIM + amf.yaml | signalisation NAS lisible sur N1/N2 |
| C2 | SUCI au schéma nul : `suci-0-999-70-0000-0-0-0000000005`, MSIN en clair | `/var/log/open5gs/amf.log` | traçage de l'abonné (IMSI catching) |
| C3 | Clé publique réseau des UE = clé d'**exemple UERANSIM** `5a8d…a650` ≠ clé réelle de l'opérateur `e421…7d3d` (dérivée de `hnet/curve25519-1.key`) | `openssl pkey -pubout` | activer la SUCI profil A sans corriger la clé aurait cassé l'enregistrement |
| C4 | Clés privées `hnet/*.key` en `644 root:root` : lisibles par tout utilisateur de vmcp | `stat` | fuite de la clé de déchiffrement SUCI |
| C5 | MongoDB (abonnés : K, OPc) sans authentification, joignable depuis vmran : `vmran -> 6g:27017 CONNEXION OUVERTE` | test `/dev/tcp` | lecture/modification des clés d'abonnés |
| C6 | Aucun filtrage sur l'UPF (N3 UDP 2152, N4 UDP 8805 : toute source acceptée) | `nft list tables` | injection de trafic/règles par une machine du VPC |

L'audit v1 (« score crypto D ») avait correctement noté l'absence d'IPsec/TLS sur N2/N3/N4/SBI, mais pas C1 à C5.

## 3. Corrections appliquées

| # | Action | Fichier / commande | Sauvegarde |
|---|---|---|---|
| C1 | `ciphering_order: [NEA2, NEA1, NEA0]` (remplacement ciblé d'un bloc unique, YAML validé) | vmcp `/etc/open5gs/amf.yaml` | `amf.yaml.bak-at27` |
| C2+C3 | UE : `protectionScheme: 1` (ECIES profil A), `homeNetworkPublicKey: e421686f…7d3d`, `homeNetworkPublicKeyId: 1` | vmran `~/UERANSIM/config/slices/*.yaml` (9 UE) | `config/slices.bak-at27/` |
| C4 | `chown root:open5gs` + `chmod 640` (l'UDM tourne sous l'utilisateur `open5gs`) | vmcp `/etc/open5gs/hnet/*.key` | droits d'origine : `644 root:root` |
| C5 | ACL nftables `db_acl` : 27017 accepté seulement depuis vmcp (172.31.47.81), LXD AT7 (10.10.10.0/24), localhost, 172.31.41.25 | 6g, table `inet sec6g` | table dédiée, supprimable seule |
| C6 | ACL `n4_acl` (8805 seulement depuis le SMF 172.31.47.81) et `n3_acl` (2152 seulement depuis le gNB 172.31.34.222) | vmupf, table `inet sec6g` | idem |

Les listes autorisées ne sont pas supposées : elles viennent de `ss -tn sport :27017` (clients réels : 127.0.0.1, 10.10.10.11, 172.31.47.81) et des sources observées par le capteur en mode observation (`pfcp:172.31.47.81`, `gtpu:172.31.34.222`).

## 4. Capteur de sécurité et mitigation (`at27v2/sec_sensor.py`)

Service systemd `6g-sec` sur vmupf (rôle `upf`) et 6g (rôle `db`), configuration `/etc/6g/security.yaml`, API sur le port 9101.

- **Capture passive** AF_PACKET de l'interface `enp39s0`. Alertes : `rogue_pfcp` (N4 depuis une source non autorisée), `gtp_injection` (N3 idem), `db_access` (SYN vers 27017 depuis une source non autorisée), `slice_flood` (débit montant d'une slice au-dessus de son profil pendant 2 s). Pour ce dernier, l'IP interne est extraite derrière l'en-tête GTP-U et son extension *PDU session container*.
- **Mitigations** dans une table nftables dédiée `inet sec6g` (n4_acl, n3_acl, db_acl, slice_policer). L'état est persistant (`/var/lib/6g/sec_state.json`, ré-appliqué au démarrage) et la table est retirée à l'arrêt du service.
- **slice_policer** : limitation du GTP-U montant d'une slice sur l'UPF, par correspondance sur l'IP source interne (`@nh,448,<préfixe>`, soit l'octet 56 du paquet IP externe).

## 5. Résultats après durcissement (`captures/apres_durcissement.txt`, `captures/test_charge_mmtc_policer.txt`)

| # | Vérification | Avant | Après |
|---|---|---|---|
| C1 | Algorithmes NAS négociés (log UE) | `integrity[2] ciphering[0]` | `integrity[2] ciphering[2]` (NEA2) |
| C2 | SUCI vue par l'AMF | `suci-0-999-70-0000-0-0-0000000005` | `suci-0-999-70-0000-1-1-eca65e73…152a` (profil A, PKI 1, MSIN chiffré) |
| C4 | Droits des clés hnet | `644 root:root` | `640 root:open5gs` ; l'UDM déchiffre toujours (enregistrements OK) |
| C5 | vmran vers 6g:27017 | connexion ouverte | **bloquée** (timeout), compteur `db_acl` = 3 ; alerte `db_access` levée |
| C5 | Clients légitimes MongoDB | 127.0.0.1 ×11, 10.10.10.11 ×2, vmcp ×2 | identiques (aucune coupure) |
| C6 | Règles N3/N4 | aucune | actives ; compteurs 0 (aucune source illégitime en service normal) |
| — | Non-régression | 11/11 sessions, 8/8 slices | **11/11 sessions, 8/8 slices** ; ré-enregistrement de `ue-mmtc` : Registration accept + PDU session OK |
| — | Persistance | — | `systemctl restart 6g-sec` : règles ré-appliquées (vmupf 2, 6g 1) |
| — | API de mitigation (POST 9101) | ouverte à tout le VPC (constat en cours d'atelier) | limitée à `api_allowed` (localhost, 6g) : depuis vmran `{"error": "source non autorisee"}` + alerte `api_refused` (`captures/api_mitigation_restreinte.txt`) |
| — | `bindIp` MongoDB (AGENTS §6) | 10.10.10.1, 172.31.41.25, 127.0.0.1 | identique |

**Test de charge sur notre propre slice mMTC** (flux montant UDP de 12 Mbit/s depuis l'UE mMTC, profil 5 Mbit/s) :

| Étape | Débit montant mesuré à N3 | Résultat |
|---|---|---|
| sans limitation | 5,00 Mbit/s | alertes `slice_flood` (6,35 puis 5,003 Mbit/s > 5) |
| limiteur mMTC à 4 Mbit/s | 3,96 Mbit/s reçus par l'UPF | 671 paquets rejetés (`policer_mMTC`) |
| autres slices pendant le test | RTT 0,45 à 0,72 ms | aucun impact |

Analyse : les 12 Mbit/s émis arrivent déjà plafonnés à 5,0 Mbit/s à N3, ce qui correspond à l'AMBR UL de la slice mMTC (5 Mbit/s). L'endroit exact où ce plafond s'applique côté UE/gNB n'a pas été vérifié. Avec un profil égal à l'AMBR, l'alerte se déclenche tout juste au seuil (5,003 > 5). Pour une détection exploitable, il faut un profil plus bas que l'AMBR. Le limiteur, lui, agit bien au-delà de l'AMBR (4 Mbit/s).

## 6. Limites

- **N2, N3, N4 et SBI restent en clair** : pas d'IPsec/NDS-IP ni de mTLS SBI. Seul le filtrage par adresse est en place, et il ne protège pas contre l'usurpation d'adresse dans le VPC. Prochaine étape (non faite) : IPsec entre vmran, vmcp et vmupf, plus TLS sur le SBI.
- MongoDB reste **sans authentification** : l'ACL réduit l'exposition, sans la supprimer. Activer `security.authorization` impose de modifier les URI `db_uri` d'Open5GS (non fait, pour ne pas casser l'AT7).
- Le capteur est en Python : il coûte quelques % de CPU sur vmupf à environ 10 kpaquets/s (non mesuré finement). Ce n'est pas un IDS de production.
- La valeur de l'alerte `slice_flood` dépend du profil choisi (voir §5).
- Les API des agents de télémétrie (port 9100 : POST /cell, /traffic) ne sont **pas authentifiées**. Toute machine du VPC peut modifier la cellule émulée. L'API de sécurité (9101) est filtrée par adresse source, ce qui reste usurpable dans le VPC.
- Les capacités « 6G » sont émulées sur Open5GS/UERANSIM (composants 5G).

## 7. Incidents

| Incident | Cause | Parade |
|---|---|---|
| L'audit v1 ne signalait ni NEA0 ni la SUCI nulle | audit fondé sur la lecture des `yaml`, sans regarder la négociation réelle | contrôle sur les journaux de négociation (`Selected integrity/ciphering`, SUCI dans `amf.log`) |
| Clé publique réseau des UE incorrecte | configuration UE copiée de l'exemple UERANSIM | clé dérivée de `curve25519-1.key` avec `openssl pkey -pubout` |
| Capteur UPF sans aucun paquet GTP-U après le redémarrage du RAN | bug de l'agent RAN : les sondes ping restaient liées à l'ancienne correspondance interface vers slice | sonde relancée si l'interface change (`agent_ran.py`) |
| `py_compile` refusé dans `/opt/6g` | `__pycache__` appartient à root | contrôle de syntaxe par `ast.parse` |

## 8. Fichiers

- `at27v2/sec_sensor.py`, `at27v2/security.yaml`, `at27v2/6g-sec.service`
- `at27v2/captures/avant_durcissement.txt`, `apres_durcissement.txt`, `test_charge_mmtc_policer.txt`
- Retour arrière : `amf.yaml.bak-at27`, `config/slices.bak-at27/`, `chmod 644 /etc/open5gs/hnet/*.key`, `systemctl disable --now 6g-sec` (retire la table `sec6g`)
