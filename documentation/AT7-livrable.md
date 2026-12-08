# AT7 : virtualisation des fonctions réseau 6G

Document de travail pour le rapport (à placer dans `documentation/` du dépôt). Date des mesures : 17/11/2026.

## 1. Objectif et choix technique

Objectif : déployer les fonctions réseau dans une infrastructure virtualisée, les répartir sur plusieurs nœuds, générer du trafic et mesurer CPU, mémoire et trafic réseau.

Contrainte : la VM AWS (`m7i-flex.large`, 2 vCPU, 8 Go) n'expose pas la virtualisation matérielle (`grep -c -E 'vmx|svm' /proc/cpuinfo` = 0, `lscpu` : hypervisor vendor KVM, virtualization type full). Des machines virtuelles KVM imbriquées sont donc impossibles.

Choix : des conteneurs système LXD (un système Ubuntu 24.04 complet, une adresse IP et des limites de ressources par nœud) utilisés comme nœuds virtuels. Différence avec une VM à justifier dans le rapport : les conteneurs partagent le noyau de l'hôte.

## 2. Architecture

| Nœud | Adresse | Fonctions | Limite mémoire |
|---|---|---|---|
| hôte (VM AWS) | 10.10.10.1 (pont `lxdbr0`) | MongoDB (base des abonnés), WebUI, supervision | n/a |
| `node-cp` | 10.10.10.11 | NRF, SCP, AMF, SMF, NSSF, UDM, UDR, AUSF, PCF, BSF | 2 Go |
| `node-upf` | 10.10.10.12 | UPF, interface `ogstun` (10.45.0.1/16), serveur iperf3 | 1 Go |
| `node-ran` | 10.10.10.13 | gNB et UE UERANSIM, client iperf3 | 1,5 Go |

Interfaces entre nœuds :

| Interface | Entre | Adresses | Vérification |
|---|---|---|---|
| N2 (NGAP, SCTP 38412) | gNB (`node-ran`) et AMF (`node-cp`) | 10.10.10.13 vers 10.10.10.11 | log de l'AMF : `gNB-N2[10.10.10.13]` ajoutée, `Registration complete` |
| N4 (PFCP, UDP 8805) | SMF (`node-cp`) et UPF (`node-upf`) | 10.10.10.11 vers 10.10.10.12 | log de l'UPF : `PFCP associated [10.10.10.11]:8805` |
| N3 (GTP-U, UDP 2152) | gNB (`node-ran`) et UPF (`node-upf`) | 10.10.10.13 vers 10.10.10.12 | trafic mesuré sur `eth0` des deux nœuds |
| Base de données | UDR et PCF (`node-cp`) et MongoDB (hôte) | 10.10.10.11 vers 10.10.10.1:27017 | test `/dev/tcp` depuis `node-cp` |

Les autres échanges du plan de contrôle (SBI entre fonctions) restent en local dans `node-cp` (adresses 127.0.0.x). La liaison radio UE vers gNB reste en local dans `node-ran` (127.0.0.1).

## 3. Procédure

### 3.1 LXD, pont et règles Docker

```bash
sudo snap install lxd
sudo lxd init --minimal
sudo usermod -aG lxd $USER
newgrp lxd
lxc network set lxdbr0 ipv4.address 10.10.10.1/24
lxc network set lxdbr0 ipv6.address none
sudo iptables -I DOCKER-USER -i lxdbr0 -j ACCEPT
sudo iptables -I DOCKER-USER -o lxdbr0 -j ACCEPT
sudo netfilter-persistent save
```

Les règles `DOCKER-USER` évitent que la politique `FORWARD DROP` de Docker bloque le trafic des conteneurs.

### 3.2 Nœuds

```bash
for n in "node-cp 11" "node-upf 12" "node-ran 13"; do
  set -- $n
  lxc init ubuntu:24.04 $1
  lxc config device override $1 eth0 ipv4.address=10.10.10.$2
done
lxc config device add node-upf tun unix-char path=/dev/net/tun
lxc config device add node-ran tun unix-char path=/dev/net/tun
lxc config set node-cp limits.memory 2GiB
lxc config set node-upf limits.memory 1GiB
lxc config set node-ran limits.memory 1500MiB
lxc start node-cp node-upf node-ran
```

### 3.3 MongoDB joignable depuis le pont

Dans `/etc/mongod.conf` : `bindIp: 127.0.0.1,10.10.10.1`, plus `net.ipv4.ip_nonlocal_bind=1` (fichier `/etc/sysctl.d/98-nonlocal.conf`) pour que `mongod` démarre même si le pont n'existe pas encore. Redémarrer `mongod`. La base n'est visible que sur le pont LXD.

### 3.4 Installation

- `node-cp` et `node-upf` : PPA `open5gs/latest`, paquet `open5gs` complet, puis désactivation des fonctions inutiles dans chaque nœud (`systemctl disable --now`).
- `node-ran` : `libsctp1`, `lksctp-tools`, `iproute2`, `iperf3`, `tmux` ; binaires UERANSIM (`nr-gnb`, `nr-ue`, `nr-cli`, `nr-binder`, `libdevbnd.so`) copiés depuis l'hôte avec `lxc file push`.

### 3.5 Adresses modifiées

| Nœud | Fichier | Clé | Avant | Après |
|---|---|---|---|---|
| `node-cp` | `amf.yaml` | `amf.ngap.server[0].address` | 127.0.0.5 | 10.10.10.11 |
| `node-cp` | `smf.yaml` | `smf.pfcp.server[0].address` | 127.0.0.4 | 10.10.10.11 |
| `node-cp` | `smf.yaml` | `smf.pfcp.client.upf[0].address` | 127.0.0.7 | 10.10.10.12 |
| `node-cp` | `udr.yaml`, `pcf.yaml` | `db_uri` | `mongodb://localhost/open5gs` | `mongodb://10.10.10.1/open5gs` |
| `node-upf` | `upf.yaml` | `upf.pfcp.server[0].address` | 127.0.0.7 | 10.10.10.12 |
| `node-upf` | `upf.yaml` | `upf.gtpu.server[0].address` | 127.0.0.7 | 10.10.10.12 |
| `node-ran` | `open5gs-gnb.yaml` | `linkIp` | 10.100.0.1 | 127.0.0.1 |
| `node-ran` | `open5gs-gnb.yaml` | `ngapIp`, `gtpIp` | 127.0.0.1 | 10.10.10.13 |
| `node-ran` | `open5gs-gnb.yaml` | adresse de l'AMF | 127.0.0.5 | 10.10.10.11 |
| `node-ran` | `ue1.yaml` | `gnbSearchList` | 10.100.0.1 | 127.0.0.1 |

Les fichiers YAML de `node-cp` et `node-upf` ont été modifiés avec PyYAML (les adresses 127.0.0.x apparaissent plusieurs fois, une recherche textuelle n'était pas sûre) ; les originaux sont sauvegardés en `.bak-at7`. Configuration d'origine à un seul slice (les 3 slices de l'AT6 ne sont pas reproduits).

### 3.6 Démarrage et mesure

- `~/6g-lab/start-at7.sh` : arrête les fonctions Open5GS de l'hôte, démarre les nœuds, vérifie MongoDB, le cœur et l'association N4, lance le serveur iperf3 (`node-upf`), la gNB et l'UE (`node-ran`), puis vérifie la session et un ping.
- `~/6g-lab/at7-mesure.sh <nom>` : relève avant et après 20 s de TCP (iperf3) et de ping : CPU (`cpu.stat` du cgroup), mémoire (`memory.current`) et octets de `eth0` de chaque nœud. Résultats dans `~/6g-lab/at7/<nom>/`.

## 4. Résultats

Trois exécutions de 20 s (iperf3 TCP de l'UE vers 10.45.0.1 dans `node-upf`, ping toutes les 0,2 s en parallèle).

| Mesure | r1 | r2 | r3 |
|---|---|---|---|
| Débit TCP, réception (Mbit/s) | 347 | 378 | 380 |
| Données transférées (Mio) | 829 | 903 | 908 |
| Retransmissions TCP | 652 | 724 | 837 |
| Ping sous charge : min / moy / max (ms) | 1,012 / 3,823 / 12,738 | 1,214 / 3,541 / 10,634 | 0,778 / 3,432 / 16,480 |
| Pertes ping | 0 % | 0 % | 0 % |
| CPU `node-cp` / `node-upf` / `node-ran` (% d'un cœur) | < 1 / 47 / 110 | 0 / 47 / 110 | 0 / 47 / 110 |
| `eth0` de `node-upf` : reçu / émis (Kio) | 918 223 / 31 652 | 999 759 / 34 203 | 1 004 488 / 34 446 |
| `eth0` de `node-cp` : reçu / émis | 0 / 0 | 0 / 0 | 0 / 0 |
| Mémoire `memory.current` (Mio) `node-cp` / `node-upf` / `node-ran` | 536 / 479 / 400 | 925 / 614 / 775 | 926 / 614 / 776 |

Ping sans charge (4 paquets, r1) : 0,405 / 0,577 / 0,919 ms.

## 5. Analyse

- Séparation plan de contrôle et plan usager : pendant les transferts, `node-cp` n'échange aucun octet mesurable ; tout le volume passe entre `node-ran` et `node-upf`.
- CPU : `node-ran` (gNB et UE d'UERANSIM, attente active comprise) environ 110 % d'un cœur et `node-upf` environ 47 %, valeurs identiques sur les trois exécutions ; `node-cp` négligeable. Sur 2 vCPU, la charge visible dans les cgroups des conteneurs représente environ 157 % sur 200 % disponibles.
- Débit TCP : 347 à 380 Mbit/s (moyenne environ 368 Mbit/s, écart d'environ 9 % entre la plus basse et la plus haute). Référence indicative à l'AT3 (une seule VM, UE dans un namespace, TCP de 10 s, une exécution) : 564 Mbit/s, soit environ 35 % de plus. Conditions non homogènes : l'écart ne peut pas être attribué à la seule répartition.
- Latence sous charge : moyenne de 3,4 à 3,8 ms, maximum jusqu'à 16,5 ms, contre 0,58 ms sans charge.
- Volume réseau : environ 8 % de plus que la charge utile TCP sur les trois exécutions (par exemple 918 223 Kio pour 829 Mio), cohérent avec les en-têtes TCP/IP, l'encapsulation GTP-U/UDP/IP et les retransmissions ; non décomposé.
- Mémoire : `memory.current` inclut le cache de fichiers. Les valeurs de r1 (400 à 536 Mio) et celles de r2 et r3 (614 à 926 Mio) ne sont pas comparables : entre-temps, les nœuds ont redémarré et exécuté des mises à jour automatiques (`unattended-upgrades` observé dans `node-cp`). La mémoire applicative (RSS) est nettement plus faible (le plus gros processus de `node-cp`, `open5gs-smfd`, utilise environ 52 Mio).

## 6. Limites

- Conteneurs système LXD et non machines virtuelles complètes (noyau partagé avec l'hôte).
- Trois exécutions de 20 s ; pas de référence sur une seule VM mesurée dans les mêmes conditions.
- Un seul UE et un seul slice ; la base d'abonnés est sur l'hôte.
- Le CPU et la mémoire sont ceux des cgroups des conteneurs ; le traitement réseau de l'hôte (pont, paires veth) n'est pas attribué aux nœuds.

## 6 bis. Perspective

Refaire la répartition sur de vraies machines virtuelles en créant d'autres instances EC2 dans le même VPC (réseau privé, groupe de sécurité autorisant le trafic entre instances, SCTP compris). Chaque nœud aurait son propre noyau et ses propres vCPU, ce qui lèverait les limites ci-dessus (noyau partagé, CPU partagé entre nœuds) et rapprocherait l'expérience de l'énoncé. À décider selon le temps et le budget.

## 7. Incidents rencontrés (leçons)

| Incident | Cause | Parade |
|---|---|---|
| `iperf3 -s -D` lancé par `lxc exec` s'arrête aussitôt | démon tué à la fin de la session `lxc exec` | serveur lancé dans `tmux` |
| `mongod` n'écoute plus sur 10.10.10.1 après redémarrage | `/etc/mongod.conf` remis à `bindIp: 127.0.0.1` à 01:34, sans redémarrage de `mongod` (taille identique à la sauvegarde) | réappliquer le réglage ; avertissement ajouté à `start-at7.sh` |
| gNB et UE disparus entre deux mesures | `sudo pkill nr-ue` / `nr-gnb` exécuté sur l'hôte (via des lignes collées dans le terminal) tue aussi les processus des conteneurs, visibles depuis l'hôte | ne copier que les commandes, jamais les lignes de sortie ; `pkill -u $USER` pour iperf3 |
| Mesures sans UE | `at7-mesure.sh` s'exécutait sans UE | garde-fou « UE absent » ; relancer `start-at7.sh` |
