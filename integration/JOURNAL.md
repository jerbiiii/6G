
## [2026-11-22 09:00] AT21 - Blockchain Sécurité 6G

- Constat : VM 6g accessible sur 51.20.191.212 (IP AWS renouvelée), RAM 4.8Gi libre, Python 3.12.3, Flask non installé, port 8021 libre, dossier at21 inexistant.
- Action : `pip3 install flask --break-system-packages` → Flask 3.1.3
- Action : Création /home/ubuntu/at21/{blockchain.py, at21_app.py, at21_collector.py, data/, captures/}
- Action : Lancement API Flask sur port 8021 (tmux at21-api)
- Action : 5 registrations UE, 2 décisions AMF/RIC, 2 métriques QoS → 10 blocs chainés, valides
- Action : Tamper test bloc #3 → fraude détectée : "Bloc 3: hash altéré (tamper détecté)"
- Action : Lancement collecteur 30s (tmux at21-collector) → 15 blocs au total
- Résultat : OK — blockchain opérationnelle, intégrité vérifiée, dashboard sur :8021/dashboard
- Fichier de preuve : /home/ubuntu/at21/captures/validate_output.txt

## [2026-11-22 09:24] AT23 - IA Generative LLM reseau 6G
- Constat : RAM 4.7GB libre, HuggingFace accessible, Ollama non installe, port 8023 libre
- Action : Installation Ollama + pull tinyllama + Flask 8023 (tmux at23)
- Resultat : OK - Ollama/TinyLlama actif sur 127.0.0.1:11434, Flask 0.0.0.0:8023
- Tests : analyze_urllc.json (ollama OK), generate_config.json (rule_based), chat_test.json (ollama OK)
- Fichier de preuve : /home/ubuntu/at23/captures/
## [2026-11-22 09:36] AT27 - Cybersécurité et Détection d'Intrusion 6G
- Constat : Cartographie 3GPP (N2 38412, N3 2152, N4 8805), TLS absent (commenté dans /etc/open5gs/), 5G-AKA actif
- Action : Audit crypto, tests auth rogue vs légitime, burst UDP 476k pps vers UPF N3, IDS léger, dashboard :8027
- Résultat : OK - Stabilité cœur 100%, rogue UE bloqué, HTTP 200 sur dashboard
- Fichier de preuve : /home/ubuntu/at27/captures/


## [2026-11-22 11:30] AT20 - Etape 5 : Dashboard Flask
- Constat : Flask 3.1.3 disponible, port 8090 libre, twin.py csv_path OK
- Action : Creation app.py (474 lignes) avec topologie animee, jauges CPU, courbes, what-if, tableau MAPE
- Resultat : OK - HTTP 200 sur /health, /dashboard, /api/metrics, /api/predict
- Fichier de preuve : at20/captures/dashboard_step5_200.txt

## [2026-11-22 11:30] AT20 - Etape 6 : VERIFICATION.md
- Constat : Toutes preuves collectees (ip -br a, grep hardcoded, timestamps CSV, source=real)
- Action : Creation VERIFICATION.md (168 lignes) audit anti-hallucination complet
- Resultat : OK - 10 sections documentees avec preuves

## [2026-11-22 11:30] AT20 - TERMINE
- Commit : 3bba068 - 26 fichiers, 2525 insertions
- Dashboard accessible : ssh -L 8090:localhost:8090 -i 6g-team-key.pem ubuntu@51.20.191.212
- MAPE moyen (hors S3) : 31.2% - S3 non valide (1 seul gNB)

## [2026-12-03 10:15] AUDIT + AT6-bis - constat
- Constat : coeur reparti vmcp/vmupf actif mais 1 seule slice (SST1, 10.45/16) ; vmran sans gNB/UE ; upfd hote 6g en boucle (ogstun2 absente) ; hssd/pcrfd vmcp en boucle (inutiles en SA)
- Resultats AT15/AT16/AT19 generes (texte en dur / random) ; AT20 collecteur hors chemin UE ; voir documentation/AUDIT_PROJET_2026-12-03.md
- Plan AT6-bis : 8 slices (SST1..6 + SST1/SD2 XR + SST2/SD2 ISAC), tun persistantes (systemd) sur vmupf, PyYAML pour amf/smf/nssf/upf, 9 abonnes, 9 UE sur vmran

## [2026-12-03 10:25] AT6-bis - 8 slices
- Action : 6g-slices-tun.service (vmupf), 6g-slices-config upf/smf/amf/nssf (PyYAML, .bak-at6bis), 9 abonnes (upsert mongosh), gnb-6g.yaml + 9 UE (vmran)
- Resultat : OK - 11 sessions PDU / 8 slices (SST1..6, 1/000002, 2/000002), SMF fivegs_smffunction_sm_sessionnbr par S-NSSAI
- Isolation : KO avant (UE joint passerelle autre slice) -> table nft inet slice_iso -> 11/11 OK
- Preuves : at6bis/captures/verify_avant_isolation.txt, verify_apres_isolation.txt, amf_smf_logs.txt
## [2026-12-03 10:47] AT6-bis - incidents campagne
- Campagne 1 invalide : serveur iperf3 occupe au changement de phase (flux absents)
- Campagne 2 invalide : iperf3 3.16 UDP/TCP -b = attente active (~90% vCPU pour 1 Mbit/s), CPU UPF 100%
- Parade : generateur trafgen.py (rafales 2 ms) ; 92 Mbit/s a ~18% CPU UPF
- Campagne 3 lancee : captures/campagne_20261203c

## [2026-12-03 11:01] AT6-bis - campagne c arretee
- Constat : HTTP 400 sur POST /traffic (agent RAN) au changement de phase : recepteur precedent pas encore ferme (port deja utilise)
- Action : stop_flow attend la fermeture effective des sockets (agent_ran.py, /opt/6g sur vmran)
- Resultat : OK - essai fifo 8 s complet ; campagne d lancee (captures/campagne_20261203d)

## [2026-12-03 11:13] AT6-bis - defaut d isolation UPF (tampon d envoi)
- Constat : en crise, XR perd ~28 % avec sa file HTB vide ; vmupf nstat UdpSndbufErrors=668425 ; socket N3 open5gs-upfd tb=212992 (Send-Q 207360)
- Cause : file d une slice saturee consomme le tampon d envoi UDP partage de l UPF -> l UPF jette les paquets des autres slices AVANT la cellule
- Action : /etc/sysctl.d/90-6g-upf-sndbuf.conf (wmem_default=wmem_max=16 Mo) ; restart open5gs-upfd
- Resultat : OK - tb=16777216 ; campagne d conservee comme reference AVANT correctif ; campagne e apres correctif
- Preuves : at6bis/captures/sndbuf/

## [2026-12-03 11:11] AT20 v3 - modele du jumeau
- Constat : MAPE RTT 300 % ; M/M/1 (Poisson) sur trafic a debit constant ; prediction 1 s comparee a une sonde moyennee sur 5 s ; base RTT contaminee par la file
- Action : modele fluide (rafales 2 ms + M/D/1, tampon plein, TCP k_tcp par mode), prediction moyennee sur la fenetre de la sonde, calibration seulement en regime etabli, estimation d etat (backlog/debit, loi de Little) ; agent UPF : cell_backlog_bytes
- Resultat : MAPE regime etabli ~10 %, estimation d etat ~13 % (60 s, campagne e en cours)

## [2026-12-03 11:20] AT27 v2 - durcissement (defensif)
- Constat : NEA0 negocie (ciphering[0]) ; SUCI schema nul ; cle publique UE = exemple UERANSIM ; cles hnet 644 ; MongoDB ouvert depuis vmran ; aucun filtrage N3/N4
- Action : amf.yaml NEA2 en tete (.bak-at27) ; 9 UE protectionScheme 1 + cle e421... (slices.bak-at27) ; hnet 640 root:open5gs ; sec_sensor (6g-sec) + nft inet sec6g n3_acl/n4_acl/db_acl
- Resultat : OK - ciphering[2], suci-...-1-1-<chiffre>, vmran->27017 bloque, 11/11 sessions 8/8 slices
- Preuves : at27v2/captures/avant_durcissement.txt, apres_durcissement.txt, test_charge_mmtc_policer.txt

## [2026-12-03 11:23] Agent RAN - sondes apres redemarrage des UE
- Constat : sondes a 100 % de pertes : ping lie a l ancienne correspondance interface->slice
- Action : relance de la sonde si (interface, IP) disparait de la slice
- Resultat : OK - 8 slices RTT 0,6-0,9 ms, pertes 0

## [2026-12-03 11:30] AT22 v2 - metrique P(optimum)
- Constat : 77 allocations optimales ex aequo (scenario nominal) ; P(optimum) ne comptait qu une allocation
- Action : P(optimum) = toutes les allocations faisables d utilite maximale ; relance 3 graines crise + 2 nominal

## [2026-12-03 23:00 UTC / 04/12] Redemarrage des VM (IP publiques changees)
- Constat : ip.txt mis a jour par l utilisateur (6g 13.49.241.132) ; services persistants revenus (6g-agent, 6g-sec, 6g-twin, 6g-slices-tun, upfd, 10 NF vmcp, mongod) ; sysctl UPF tb16777216 ; tables slice_iso et sec6g presentes ; RAN non automatique
- Action : ~/6g/start-ran-6g.sh start (vmran)
- Resultat : OK - 11/11 sessions, 8/8 slices, NEA2 ; campagne e interrompue pendant dynamic_r3 (pas de summary) -> dynamique refait (campagne f)

## [2026-12-03 23:03 UTC] AT6-bis - controleur dynamique v2
- Constat (campagne e, v1) : garanties catalogue (somme 100 %) donnees avant la priorite -> eMBB (prio 6) garde 25 Mbit/s, XR (prio 5) a 135 ms
- Action : plancher 30 % de la garantie + remplissage strict par priorite, boost borne x1,3 (slice_controller.py ; v1 conservee)
- Resultat : OK - crise : 7/8 slices sous SLA (p95 median), XR 0,8 ms / 28,4 Mbit/s ; preuve at6bis/captures/campagne_20261204f_dynamique_v2

## [2026-12-03 23:05-23:11 UTC] AT20 v3b - corrections du modele
- Constat : base RTT en charge (0,43 ms) < base a vide (0,8) ; saturation UDP 406 prevu vs 385 mesure (paquet 1350 au lieu de 1286 o) ; eMBB predit stable (capacite comptee en debit utile) ; calibration perdue au redemarrage ; partage fifo au prorata faux
- Action : base_load bornee, PKT_UDP 1286 / PKT_TCP 1350, facteur fil 1,047, partage fifo UDP prioritaire, calib.json persistant, k_tcp initiaux mesures
- Resultat : OK - 10 validations S1..S5 : MAPE RTT>=2 ms 5,0 %, MAE med 0,41 ms, accord SLA 98,8 % (at20v2/captures/scenarios_20261203_2311)

## [2026-12-03 23:15 UTC] Requalification AT15/16/17/18/19/26
- Action : banniere en tete de chaque livrable (chiffres non mesures / simulation), renvoi aux mesures reelles AT6-bis pour V2X (AT16) et boucle fermee (AT26)

## [2026-12-03 23:11 UTC] AT22 v2 - validation reelle (crise, graine 1)
- Action : run_at22v2.py --apply (exact, glouton, QAOA appliques 30 s chacun, partition stricte)
- Resultat : OK - exact 6/8 SLA (XR 123 ms), QAOA p=1 6/8 (XR 205 ms), glouton priorite 5/8 ; accord SLA jumeau 100 % ; preuve at22v2/captures/apply_crise_20261203_2311

## [2026-12-03 23:20-23:30 UTC] AT28 - demonstration integree
- Action : python3 at28/at28_demo.py <dossier> --phase 25 [--qaoa] (r1, r2) puis --emprunt (r1, r2)
- Resultat : OK - stricte A/B/C/D = 7/4/6/6 (XR 155 ms, capacite HDLLC perdue) ; emprunt 7/4/7/7 (XR 1,6-1,8 ms) ; incident mMTC detecte +1,6 a +4,2 s, limiteur +2,0 a +5,0 s
- Fichier de preuve : at28/captures/demo_20261203_2311_r1, _r2, demo_emprunt_r1, _r2

## [2026-12-03 23:28-23:35 UTC] AT17 v2 - NTN sur le chemin reel
- Constat : vmran N3 = enp39s0 (ip route get IP UPF), qdisc avant = mq ; cellule UPF en mode none
- Action : sudo python3 ~/at17v2/at17_ntn.py ~/at17v2/captures 3 (netem sur GTP-U udp/2152 uniquement)
- Resultat : OK - RTT eMBB 0,76-0,81 / 26,7-27,0 / 541,8-542,0 ms ; TCP 50 Mbit/s : 50 / 50 / 7,7-8,5 ; qdisc restauree (mq)
- Fichier de preuve : at17v2/captures/at17_ntn.json

## [2026-12-04 16:40 UTC] Redemarrage des VM (nouvelles IP publiques ip.txt)
- Constat : 6g = 16.170.251.247 (ip.txt) ; services persistants actifs ; RAN absent
- Action : ~/6g/start-ran-6g.sh start (vmran)
- Resultat : OK - 11/11 sessions, 11/11 ping

## [2026-12-04 16:44 UTC] AT19 v2 - debit modifiable a chaud
- Action : trafgen.UdpSender.rate + POST /src/rate (agent UPF) ; sauvegardes /opt/6g/*.bak-at19 (vmupf, vmran)
- Resultat : OK - agents actifs, rampe suivie (XR cible 30 -> offert 30,6 Mbit/s)

## [2026-12-04 16:47-17:07 UTC] AT19 v2 - campagne reactif/predictif(Holt)/statique, rampes 20 s et 5 s, 3 executions
- Resultat : OK - preuve at19v2/captures/campagne_20261204_1647_rampe20 et _rampe5

## [2026-12-04 17:12 UTC] INCIDENT - mises a jour automatiques Ubuntu
- Constat : apt-daily-upgrade (unattended-upgrades) sur vmcp 17:11-17:13 (libnghttp2, libssl, libicu...) -> SIGTERM SMF/AMF a 17:12:03 -> sessions PFCP supprimees, UPF "Send Error Indication" ; 6g : mongod relance 17:09 (bindIp verifie OK : 10.10.10.1, 127.0.0.1, 172.31.41.25)
- Effet : campagne AT19 complementaire (reactif/mobilite) invalide a partir de mobilite_r2 (mesures vides) ; open5gs reste en 2.8.0
- Action : RAN relance (11/11) ; prochain apt-daily-upgrade vmupf 17:33 attendu avant de remesurer
- Non verifie : pourquoi needrestart relance les NF Open5GS (bibliotheque liee supposee)

## [2026-12-04 17:12 UTC] AT15 v2 - preparation
- Action : ACL N3 UPF n3_allowed + 172.31.41.25 (/etc/6g/security.yaml, sauvegarde .bak-at15) ; gNB B sur 6g (tmux gnb-b, ~/UERANSIM/config/at15/gnb-b.yaml, nci 0x20) ; abonne test 999700000000010 (copie V2X) ; UE test ~/UERANSIM/config/at15/ue-mob.yaml (gnbSearchList vmran + 6g)
- Resultat : OK - AMF "Number of gNBs is now 2"

## [2026-12-04 17:19-17:24 UTC] AT15 v2 - essais de coupure RLS : STOP (regle des deux echecs)
- Essai 1 : port RLS None (ss sans -a) -> corrige
- Essai 2 : socket CLI 127.0.0.1 bloquee au lieu de RLS -> aucun effet (UE reste sur 0x20) ; diagnostic : 2 sockets nr-ue (0.0.0.0 = RLS, 127.0.0.1 = CLI)
- Essai 3 : drop en sortie -> nr-ue plante "sendto failed: Operation not permitted" ; table nft at15 restee (timeout) -> supprimee, verifie
- Non verifie : comportement de UERANSIM sur perte de signal par drop en ENTREE seulement

## [2026-12-04 17:36-17:52 UTC] AT19 v2 - campagne reactif / mobilite (refaite), rampes 20 s et 5 s, 3 executions
- Action : MODES="reactif mobilite" ./run_at19.sh 3 (6g)
- Resultat : OK - V2X/XR : mobilite 0 % de secondes hors SLA (p95 max <= 1,4 ms) dans les 6 executions ; reactif 6-10 % (rampe 20 s) et 33-36 % (rampe 5 s, p95 jusqu'a 239 ms) ; eMBB servi identique (31,3 vs 31,7 Mbit/s)
- Fichier de preuve : at19v2/captures/campagne_20261204_1736_rampe20, _rampe5 ; livrable documentation/AT19-livrable.md §0

## [2026-12-04 18:14-18:22 UTC] AT15 v2 - tentative finale (demandee par l'utilisateur)
- Action : coupure RLS en ENTREE seulement ; sudo timeout -s INT 330 python3 ~/at15v2/at15_mobilite.py <dossier> 3 0x20=172.31.41.25 (2 executions)
- Resultat : OK - 6/6 transitions, IP conservee, interruption ping 1,77-4,44 s ; decomposition RLF 1,59-2,00 s / re-selection 0,13-2,50 s / Service Request 4-6 ms ; AMF "Service request" aux memes instants
- Procedure UERANSIM : Radio link failure -> CM-IDLE -> re-selection -> Service Request (pas de handover N2/Xn)
- Fichier de preuve : at15v2/captures/tentative_finale, tentative_finale_r2, decomposition.md, amf_service_request.txt

## [2026-12-04 18:30] AT16 v2 - campagne V2X
- Constat : V2V direct entre 2 UE de vmran livré localement par le noyau (0,029 ms), invalide.
- Action : serveur V2X sur vmupf (tmux v2x-server, 10.48.0.1:9500/9502), `at16v2/at16_v2x.py` 4 scénarios x 3.
- Résultat : OK, nominal p50 0,47 ms ; crise dynamique p50 0,53 ms, 100 % livrés. Incident : test MapeK pendant r2 crise_dynamique (~1 s).
- Fichier de preuve : at16v2/captures/campagne_20261204_1833/

## [2026-12-04 18:40] AT18 v2 - prédicteur + cellule réelle
- Action : `at18v2/predicteur.py eval` (200 convois) puis `run_at18.sh` (réactif / at18 / oracle, 3 convois).
- Résultat : OK, V2X/XR hors SLA : réactif 21-33 %, at18 0 %, oracle 0 %.
- Fichier de preuve : at18v2/captures/evaluation/, at18v2/captures/campagne_20261204_1840/

## [2026-12-04 19:25] AT26 v2 - boucle MAPE-K mesurée
- Action : `run_at26.sh` (statique / réactif / mapek x 3, scénario AT6-bis), `mapek.py analyse`.
- Résultat : OK, SLA tenus en crise 4/4/4, 7/7/7, 7/7/7 ; cycle MAPE-K médian ~31 ms ; 11-12 plans rejetés par le jumeau sur 44-45.
- Fichier de preuve : at26v2/captures/campagne_20261204_1849/synthese.md

## [2026-12-04 19:35] AT28 v2 - préparation
- Action : `at26v2/mapek.py` : step(t, extra) (annonce de demande, rétro-compatible, sauvegarde mapek.py.bak-at28) ; `at28v2/demo_finale.py` (6g) et `vmran_actions.py` (6g + vmran ~/at28v2) déployés, syntaxe vérifiée.
- Résultat : non exécuté (arrêt des VM demandé). Avant exécution : relancer gNB B sur 6g (tmux gnb-b), vérifier v2x-server sur vmupf.

## [2026-12-05 13:46] AT28 v2 - remise en route après redémarrage des VM
- Constat : IP publiques changées (ip.txt) ; cœur et UPF actifs ; RAN vmran arrêté.
- Action : `~/6g/start-ran-6g.sh start` (vmran), gNB B (6g, tmux gnb-b), `v2x_server.py 10.48.0.1` (vmupf, tmux v2x-server).
- Résultat : OK, 11 uesimtun, NG Setup gNB B réussi, jumeau 11 sessions.

## [2026-12-05 13:48] AT28 v2 - exécution 1 : ÉCHEC
- Constat : IndexError dans predicteur.charge_annoncee à t = 61 s (trajectoires t = 0..60) ; à t = 100 s, la création de qdisc prio/netem fait planter systemd-networkd (segfault 13:50:03), puis gNB A et 6 UE (« sendto failed: Network is unreachable »).
- Action : t borné à 60 s dans demo_finale.py ; `vmran_actions.py preparer` (file netem posée une fois, RAN arrêté, délai 0) puis seulement `tc qdisc change` ; envoi V2X tolérant aux erreurs. RAN relancé.
- Résultat : `tc qdisc change` testé sans plantage ; 11 sessions.
- Fichier de preuve : at28v2/captures/demo_20261205_1347_ECHEC_networkd_predicteur/

## [2026-12-05 13:54-14:08] AT28 v2 - campagne (2 integre + 2 base)
- Action : `demo_finale.py captures/<run> <mode> <T0>` (6g) + `vmran_actions.py <dossier> <T0> 0x20=172.31.41.25` (vmran) ; `analyse_demo.py`.
- Résultat : OK, SLA en crise 7/7 (integre) contre 4/4 (base) ; V2X livré 100 % contre 68-71 % en crise ; QUBO ratio 1,0 ; alerte 2,3-4,3 s ; mobilité 2/2 par exécution.
- Fichier de preuve : at28v2/captures/synthese.md ; rapport visuel (artifact) : https://claude.ai/artifact/1QNcNNxhX4c9YBJYXJMTa3

## [2026-12-05 14:28] Exploitation - services en boucle désactivés (accord utilisateur)
- Constat : open5gs-hssd/pcrfd (vmcp, vmupf : « Failed to connect to mongodb://localhost ») et open5gs-upfd (6g : tun_open ogstun2 Operation not permitted) en boucle, NRestarts 1198-1288.
- Action : `sudo systemctl disable --now open5gs-hssd open5gs-pcrfd` (vmcp, vmupf) ; `sudo systemctl disable --now open5gs-upfd` (6g).
- Résultat : OK, 14 NF actives sur vmcp, AMF SCTP en écoute, UPF vmupf actif, 11 sessions.

## [2026-12-05 14:31-14:44] Exploitation - démarrage automatique (systemd)
- Action : 6g-gnb.service + 6g-ue@.service (vmran), 6g-gnb-b.service (6g), 6g-v2x.service (vmupf), wrappers 6g-gnb-watch / 6g-ue-watch ; sessions tmux supprimées ; `integration/systemd/verif_plateforme.py`.
- Résultat : redémarrage simultané des 4 VM n°1 : 17/18 (UE URLLC : « TUN allocation failure ... Device or resource busy ») -> démarrages espacés (flock) + 6g-ue-watch ; n°2 : 18/18 sans intervention.
- Fichier de preuve : integration/systemd/verif_plateforme_20261205_144216.log (OK) ; le log du 1er essai (KO) était dans /tmp de 6g, effacé par le 2e redémarrage : sortie citée ci-dessus.

## [2026-12-05 15:00] AT10 v2 - remesure Edge/Fog/Cloud depuis une UE
- Constat : test-at10-v2.sh code uesimtun0/10.45.0.2 en dur (uesimtun0 = ISAC après redémarrage) ; audit point 9 ouvert.
- Action : `at10v2/at10_mesure.py captures/mesure_20261205_1458 3 50 eMBB` (vmran, UE uesimtun5 10.45.0.2).
- Résultat : OK, depuis l UE p50 Fog 1,10-1,13 ms < Edge 1,39-1,42 < Cloud 1,44-1,51 ; depuis l hôte Edge 0,45 < Fog 0,53-0,55 < Cloud 0,60-0,66 ; 0 erreur / 900.
- Fichier de preuve : at10v2/captures/mesure_20261205_1458/at10_mesure.json

## [2026-12-05 15:10] Clôture
- Action : scripts hors dépôt copiés (at12, at13 [export ConfigMap k3s], at14, at21, at23, at24, at25 ; v1 invalides dans archives_v1/ avec README) ; doublon avancement archivé ; AT6-bis : chemin de preuve corrigé ; BILAN_FINAL.md.
- Constat : vmran 65 mises à jour de sécurité en attente (apt-daily-upgrade 06/12 ~06:45 UTC) ; pods AT13 non déployés ; ancien cœur 6g + LXD conservés (AT4-AT7).

## [2026-12-05 15:00-15:25] Audit A à Z (AT1 à AT28) sur les machines
- Constat : verif_plateforme 18/18 (15:14) ; k3s 3 nœuds Ready, 15 pods applicatifs Running ; pods AT13 `e2-node` et `near-rt-ric` **Running** (corrige l'entrée « Clôture » ci-dessus, qui les disait non déployés).
- Actions :
  - AT7 : iperf3 TCP UL/DL ×2 et ping dans les LXD ;
  - AT8 : `kubectl scale deploy web-6g` 1→3→1 ;
  - AT9 : ping ×10 et iperf3 ×3 entre pods (IP par jsonpath), nslookup CoreDNS ;
  - AT12 : `at12_mesure.py` depuis l'UE eMBB (3×50) ;
  - AT14 : recomptage du CSV ;
  - AT21 et AT23 relancés en tmux, testés, puis arrêtés ; test d'altération sur une copie ;
  - AT22 : `run_at22v2.py --scenario crise --p 1` (sans --apply) ;
  - AT24 et AT25 rejoués ×2 dans /tmp ;
  - AT27 : `amf.yaml`, `/stats` du capteur, négociation NAS des 9 UE.
- Résultats :
  - AT7 : UL 97 à 100 Mbit/s, DL 194 à 211 Mbit/s (AMBR AT6-bis) ;
  - AT8 : 0,84 s / 2,4 s ;
  - AT9 : 0,393 ms et 7,90 Gbit/s ×3 ;
  - AT12 : Edge p50 1,95 à 2,08 ms contre Cloud 2,06 à 2,27 ms ;
  - AT14, AT24, AT25 et l'exact d'AT22 identiques ;
  - AT21 : altération détectée ;
  - AT27 : NIA2/NEA2 ×9, `ciphering_order` = [NEA2, NEA1, NEA0].
- 2 premiers essais non valides, chacun corrigé au 2e essai : awk sur la mauvaise colonne (AT9), chemin absolu de `blockchain.py` (AT21).
- Fichiers de preuve : `audit_20261205/`, `membre1_infrastructure/resultats/at7/audit_20261205/`, rapport `documentation/AUDIT_FINAL_2026-12-05.md`.

## [2026-12-08] Audit de cohérence inter-ateliers et corrections C1-C13
- Constat : 13 incohérences (documentation/AUDIT_COHERENCE_2026-12-08.md) : AT14 à 3 slices, E2 aléatoire (AT13), AT21 sans décisions et avec une clé en dur, AT23 non ancré, AT9 sans image, AT8 sans HPA, AT12 kNN 3 classes et mesure UE hors tunnel.
- Action : AT14 v2 (`at14v2/build_dataset_v2.py`), AT24 v2, AT25 v2, AT13 v2 (`at13v2/deploy_at13v2.sh` sur vmcp, ns at13v2-oran, NodePorts 30130/30131), AT21 v2 (`at21v2/collecteur.py`, clés `~/.at21v2_keys` en 600 hors dépôt), AT23 v2 (`at23v2/at23v2.py evaluer`), AT9/AT8 v2 (image `cnf-slice-api:v2-cd1b47da`, `k3s ctr images import` sur les 3 nœuds, ns at9v2-cnf, NodePort 30190, HPA de 1 à 4), AT12 v2 (ns at12v2-edge-ia, Edge vm-upf:30122, Cloud vm-cp:30123).
- Résultat : OK. AT13 : crise 6/8 (RIC) contre 4/8 (statique) ×2 ; AT21 : 4/4 attaques détectées ×2 ; AT23 : 8/8 contre 0/8 ; HPA : 4 répliques après 47/58 s, 0 erreur ; AT12 : UE→Edge p50 1,21-1,24 ms contre Cloud 1,31-1,32 ms ×3.
- Échecs (1 chacun, corrigés) : agents.yaml absent sur vmcp (AT13) ; dossier captures absent (AT23) ; chemin du jeu AT14 v2 (AT12) ; Edge sur vm-ran injoignable par le tunnel UE (déplacé sur vm-upf). AT25 : IsolationForest dégénéré au 2e essai, arrêt (règle des deux échecs).
- Non-régression : verif_plateforme 18/18 (captures/non_regression/verif_plateforme_20261208_113132.log).
- Fichiers de preuve : at{9,12,13,14,21,23,24,25}v2/captures/, livrables v2 dans documentation/.
