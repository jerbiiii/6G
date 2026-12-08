
## AT21 — Blockchain Sécurité 6G (2026-11-22)

| Fait | Valeur | Commande source | Date |
|------|--------|-----------------|------|
| IP publique 6g (renouvelée) | 51.20.191.212 | ip.txt (mis à jour) | 2026-11-22 |
| IP privée 6g | 172.31.41.25 | ip -br a | 2026-11-22 |
| Interface principale 6g | enp39s0 | ip -br a | 2026-11-22 |
| RAM libre 6g | 4.8 Gi | free -h | 2026-11-22 |
| Python version | 3.12.3 | python3 --version | 2026-11-22 |
| Flask version | 3.1.3 | pip3 install flask | 2026-11-22 |
| Port AT21 API | 8021 | ss -tlnp | 2026-11-22 |
| Chemin blockchain | /home/ubuntu/at21/data/blockchain.json | ls | 2026-11-22 |
| CPU vm-cp | 147m (7%) | kubectl top nodes | 2026-11-22 |
| CPU vm-ran | 119m (5%) | kubectl top nodes | 2026-11-22 |
| CPU vm-upf | 47m (2%) | kubectl top nodes | 2026-11-22 |
| RAM vm-cp | 1719Mi (22%) | kubectl top nodes | 2026-11-22 |

## AT23 - 2026-11-22
- RAM libre VM 6g : 4.7 GB (commande: free -h)
- Ollama installe : /usr/local/bin/ollama (commande: which ollama)
- Ollama port : 127.0.0.1:11434 (commande: curl /api/tags)
- Modele : tinyllama (commande: ollama pull tinyllama)
- Flask AT23 : 0.0.0.0:8023 (tmux session at23)
- Flask version : 3.1.3 (commande: python3 -c "import flask; print(flask.__version__)")
| 2026-11-22 | AT27 Cybersécurité | Interfaces 3GPP en clair sans IPsec/TLS (score D), 5G-AKA fonctionnel (rejet rogue), cœur stable sous rafale 476k pps, dashboard :8027 actif | at27_robustness.py, journalctl |

## AT6-bis / AT20 v3 / AT22 v2 / AT27 v2 (2026-12-03)

| Fait | Valeur | Commande source | Date |
|------|--------|-----------------|------|
| Interface de toutes les VM | enp39s0 | ip -br a (6g, vmcp, vmran, vmupf) | 2026-12-03 |
| Hostnames | 6G-team, vm-cp, vm-ran, vm-upf | hostname | 2026-12-03 |
| IP privees | 6g 172.31.41.25, vmcp 172.31.47.81, vmran 172.31.34.222, vmupf 172.31.38.166 | ip.txt + ip -br a | 2026-12-03 |
| Catalogue des 8 slices | /etc/6g/slices.yaml (4 VM) : eMBB 10.45, URLLC 10.46, mMTC 10.47, V2X 10.48, HMTC 10.49, HDLLC 10.50, XR 10.51 (SST1/SD2), ISAC 10.52 (SST2/SD2) | cat | 2026-12-03 |
| Capacite cellule emulee | 100 Mbit/s (HTB sur enp39s0 de vmupf) | agent_upf /cell | 2026-12-03 |
| Capacite radio seule (UERANSIM) | TCP 224 et 187 Mbit/s | at6bis/captures/capacite_base.txt | 2026-12-03 |
| Agents | port 9100 (service 6g-agent) ; agents.yaml /etc/6g/agents.yaml | systemctl, ss | 2026-12-03 |
| Jumeau | 6g-twin.service, 127.0.0.1:8090, data/twin3_YYYYMMDD.csv | systemctl | 2026-12-03 |
| Capteur securite | 6g-sec.service, port 9101, table nft inet sec6g (vmupf, 6g) | systemctl, nft list tables | 2026-12-03 |
| UPF wmem | net.core.wmem_default=16777216 (sysctl.d/90-6g-upf-sndbuf.conf) ; socket N3 tb=16777216 | ss -uampn sport :2152 | 2026-12-03 |
| Chiffrement NAS | integrity[2] ciphering[2] (NIA2/NEA2) | log UE ~/6g/logs/ue-*.log (vmran) | 2026-12-03 |
| SUCI | profil A, PKI 1, cle publique e421686f...7d3d | amf.log, openssl pkey -pubout | 2026-12-03 |
| UE configs | vmran ~/UERANSIM/config/slices/ue-*.yaml (9) ; lancement ~/6g/start-ran-6g.sh | ls | 2026-12-03 |
| Clients MongoDB | 127.0.0.1, 10.10.10.11 (LXD AT7), 172.31.47.81 (vmcp) | ss -tn sport :27017 | 2026-12-03 |
| MongoDB ecoute | 10.10.10.1, 172.31.41.25, 127.0.0.1 :27017 | ss -tlnp | 2026-12-03 |
| Paquet moyen file N3 | 1350 o (83748 o / 62 paquets) | tc -s class show dev enp39s0 | 2026-12-03 |
| IP publique 6g (apres redemarrage du 03/12 soir) | 13.49.241.132 | ip.txt (mis a jour par l utilisateur) | 2026-12-04 |
| Services persistants au redemarrage | 6g-agent, 6g-sec, 6g-twin, 6g-slices-tun, open5gs-*, mongod ; RAN a relancer (start-ran-6g.sh) | systemctl is-active apres reboot | 2026-12-04 |
| Calibration jumeau | ~/6G/at20v2/data/calib.json | ls | 2026-12-04 |

## AT17 v2 / AT28 (2026-12-03/04)
- vmran : interface N3 = enp39s0, MTU 9001 (`ip route get <IP UPF>`, `ip link`), qdisc par defaut mq + fq_codel (`tc qdisc show dev enp39s0`)
- vmran : tcp_rmem max 33554432, tcp_wmem max 4194304, rmem_max 4194304 (`sysctl`, 2026-12-03)
- vmupf : cellule emulee en mode `none` hors experiences (agent UPF /state, champ cell.mode)
- AT28 : allocation QUBO de crise = eMBB 5, URLLC 5, mMTC 5, V2X 25, HMTC 5, HDLLC 25, XR 20, ISAC 10 Mbit/s (resume.md des 4 executions)

## AT19 v2 / AT15 v2 (2026-12-04)
- Agent UPF : POST /src/rate {key: "<ip UE>:<6000+id>", mbps} modifie le debit d'un emetteur UDP a chaud (agent_upf.py, trafgen.py ; sauvegardes .bak-at19)
- nr-ue (UERANSIM v3.3.0) ouvre 2 sockets UDP : RLS sur 0.0.0.0:<port aleatoire>, CLI sur 127.0.0.1 (`ss -uanpH`, 2026-12-04)
- nr-cli UE : commandes info, status, timers, rls-state, coverage, ps-establish, ps-list, ps-release(-all), deregister ; gNB : info, status, amf-list, amf-info, ue-list, ue-count, ue-release : aucune commande de handover (`nr-cli -e commands`)
- Un drop nft en SORTIE sur la socket RLS fait planter nr-ue ("sendto failed: Operation not permitted")
- gNB B AT15 : 6g, ~/UERANSIM/config/at15/gnb-b.yaml, nci 0x20, tmux gnb-b ; AMF "Number of gNBs is now 2"
- UPF security.yaml : n3_allowed = [172.31.34.222, 172.31.41.25] depuis 2026-12-04 17:12 (sauvegarde .bak-at15)
- Mises a jour automatiques Ubuntu actives sur les VM (apt-daily-upgrade.timer) : relancent les NF Open5GS (vmcp 17:12, vmupf 17:34 le 2026-12-04) ; prochain vmran 2026-12-05 06:02
- UERANSIM v3.3.0 : sur perte de signal RLS (drop en entree), l'UE fait Radio link failure -> CM-IDLE -> re-selection de cellule -> Service Request ; session PDU et IP conservees (at15v2/captures, 2026-12-04)

## Ajouts 2026-12-04 (soir)
- Serveur V2X AT16 v2 : vmupf, tmux `v2x-server`, écoute 10.48.0.1:9500 (relais) et 9502 (écho) — constaté par `ss -ulnp` le 04/12.
- Mises à jour automatiques Ubuntu (apt-daily-upgrade) redémarrent les NF Open5GS : vmcp 04/12 17:12, vmupf 17:34 (journalctl) ; prochaine vmran 2026-12-05 06:02 (`systemctl list-timers`). Vérifier les sessions avant toute campagne.
- `at26v2/mapek.py` : MapeK.step(t, extra=None) depuis le 04/12 19:35.

## Ajouts 2026-12-05
- vmran : une file `prio 1:` + `netem 30:` (délai 0) reste posée sur enp39s0 (filtre u32 UDP dport 2152). Ne pas la supprimer pendant que le RAN tourne : la création/suppression de qdisc a fait planter systemd-networkd le 05/12 13:50:03 (`journalctl -k`, NRestarts=1). Changer le délai par `tc qdisc change dev enp39s0 parent 1:3 handle 30: netem delay <X>ms limit 100000`.
- unattended-upgrades le 05/12 : « No packages found » sur vmcp (13:47) ; vmran sans mise à jour de sécurité en attente (`apt list --upgradable`).
- hssd/pcrfd (vmcp, vmupf) et open5gs-upfd (6g) redémarrent en boucle (NRestarts 744 / 698 le 05/12), inutilisés (voir audit 03/12).
- 05/12 14:44 : RAN, gNB B et serveur V2X gérés par systemd (6g-gnb, 6g-ue@<ue> x9 sur vmran ; 6g-gnb-b sur 6g ; 6g-v2x sur vmupf), voir integration/systemd/README.md. Plus de session tmux ; `~/6g/start-ran-6g.sh start` ne doit plus être utilisé (doublons d UE).
- 05/12 : désactivés (`systemctl is-enabled` = disabled) : open5gs-hssd, open5gs-pcrfd (vmcp, vmupf), open5gs-upfd (6g).
- La file netem de vmran n est pas persistante : absente après redémarrage (reboot du 05/12 14:38) ; la reposer RAN arrêté avant la démo AT28 (README).

## Audit 2026-12-05 (après-midi)
- vmcp `/etc/open5gs/amf.yaml` : `ciphering_order: [NEA2, NEA1, NEA0]`, `integrity_order: [NIA2, NIA1, NIA0]` (lecture PyYAML, 15:20). Négociation : `Selected integrity[2] ciphering[2]` pour les 9 unités `6g-ue@*` (`journalctl -u 6g-ue@<ue> -b`).
- UE en service : `nr-ue -c /home/ubuntu/UERANSIM/config/slices/ue-<slice>.yaml` (lu dans `/proc/<pid>/cmdline`), tous à `protectionScheme: 1`. D'autres fichiers ue-*.yaml à 0 existent, mais ne sont pas chargés.
- k3s : pas de HPA ; `web-6g` (open5gs) en 1 réplique ; services cnf-6g `cnf-core-service` 8080/TCP et `cnf-upf-service` 5201/TCP (serveur iperf3) (`kubectl get svc -n cnf-6g`).
- Pods cnf-6g : core 10.42.0.94 (vm-cp), ran 10.42.1.57 (vm-ran), upf 10.42.2.58 (vm-upf) : les IP changent au redémarrage, les relire par jsonpath.
- AT12 : NodePort 30120 (ia-edge, vm-ran) et 30121 (ia-cloud, vm-cp), API `POST /predict` (JSON `latence_ms`, `debit_mbps`, `pertes_pct`).
- AT21 : `blockchain.py` utilise le chemin absolu `BLOCKCHAIN_FILE=/home/ubuntu/at21/data/blockchain.json` ; API sur le port 8021, 164 blocs valides. AT23 : port 8023, routes `/health`, `/analyze`, `/generate_config`, `/chat`, `/dashboard`, `/history` ; Ollama sur 127.0.0.1:11434 (systemd).
- Scripts AT24/AT25 : chemins codés en dur (`/home/ubuntu/at14/...`, `/home/ubuntu/at24/`, `/home/ubuntu/at25/`). Le dataset `~/at14` est identique à celui du dépôt (md5 8422cdb0...).

## Ajouts 2026-12-08 (audit de cohérence)
- vmran : 11 interfaces UE `uesimtun0..10` ; eMBB = `uesimtun1` 10.45.0.7 et `uesimtun7` 10.45.0.8 (`ip -br a`, 08/12). Pas d`ip rule` par source : `source_address` seul sort par `enp39s0` (`ip route get 172.31.47.81 from 10.45.0.7`) ; il faut `SO_BINDTODEVICE` pour passer par le tunnel.
- Depuis l`UE (`ping -I uesimtun1`) : vmupf 0,83 ms moyen, vmcp 1,09 ms ; l`IP de vmran elle-même est injoignable par le tunnel (100 % de perte).
- vmupf : HTB racine sur `enp39s0` (`tc qdisc show`), ogstun..ogstun8 = 10.45..10.52.0.1/16.
- AMF (vmcp `/etc/open5gs/amf.yaml`) : plmn_support mcc 999 / mnc 70.
- 6g : Docker 29.9.3 ; Ollama actif, modèle `tinyllama:latest` ; 7,6 Go de RAM, 2 vCPU (`free -m`, `nproc`).
- NodePorts k3s ajoutés : 30122 (ia-edge v2, vm-upf), 30123 (ia-cloud v2, vm-cp), 30130 (e2-node), 30131 (near-rt-ric), 30190 (slice-api).
- Image `docker.io/library/cnf-slice-api:v2-cd1b47da` présente dans containerd de vm-cp, vm-ran et vm-upf (`sudo k3s ctr images ls -q`).
- Jeu AT14 v2 : `at14v2/captures/build_20261208/dataset_6g_v2.csv.gz` (162 919 lignes).
