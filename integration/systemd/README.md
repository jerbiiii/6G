# Exploitation : démarrage automatique de la plateforme (05/12/2026)

Depuis le 05/12/2026, après un arrêt ou un redémarrage des VM, **tout revient seul**. Les sessions tmux (`gnb6g`, `ue-*`, `gnb-b`, `v2x-server`) sont remplacées par des unités systemd.

| VM | Unité | Rôle |
|---|---|---|
| vmran | `6g-gnb.service` | gNB A (`config/gnb-6g.yaml`) via `6g-gnb-watch` : relance si pas de NG Setup en 30 s (AMF pas encore prêt) |
| vmran | `6g-ue@<ue>.service` (9 instances : `ue-embb`, `ue-urllc`, `ue-mmtc`, `ue-v2x`, `ue-hmtc`, `ue-hdllc`, `ue-xr`, `ue-isac`, `ue-multi`) | UE via `6g-ue-watch` : démarrages espacés de 3 s (`flock`), relance si l'interface TUN n'a pas pu être créée. Suit le gNB (`PartOf`) |
| 6g | `6g-gnb-b.service` | gNB B, nci 0x20 (`config/at15/gnb-b.yaml`, AT15) |
| vmupf | `6g-v2x.service` | serveur V2X AT16 sur 10.48.0.1 (relais 9500, écho 9502), attend l'adresse créée par l'UPF |

Installation (déjà faite) : wrappers dans `/usr/local/bin/`, unités dans `/etc/systemd/system/`, `systemctl enable --now`.

## Vérifier
Sur 6g, la commande suivante affiche OK/KO par point (18 vérifications) :
```
python3 ~/6G/integration/systemd/verif_plateforme.py
```
Elle vérifie les agents, le gNB A (N2), les 11 sessions, un ping par slice, le gNB B, le jumeau, le capteur AT27, MongoDB et les boucles de redémarrage.

## Gestes courants
- Relancer tout le RAN : `sudo systemctl restart 6g-gnb` (sur vmran ; les UE suivent).
- Journaux : `journalctl -u 6g-gnb -b`, `journalctl -u 6g-ue@ue-v2x -b`.
- **Ne plus utiliser `~/6g/start-ran-6g.sh start`** : il lancerait une deuxième copie des UE en plus des unités.
- Démo AT28 v2 (phase satellite) : la file netem n'est pas persistante. Avant la démo, sur vmran : `sudo systemctl stop 6g-gnb`, puis `sudo python3 ~/at28v2/vmran_actions.py preparer`, puis `sudo systemctl start 6g-gnb`. Poser une qdisc pendant que le RAN tourne a fait planter `systemd-networkd` (05/12 13:50).

## Services désactivés (05/12/2026)
Ces services redémarraient en boucle, plus de 1000 fois, et ne sont pas utilisés en 5G SA :
- `open5gs-hssd` et `open5gs-pcrfd` sur vmcp et vmupf (4G, pas de MongoDB local) ;
- `open5gs-upfd` sur 6g (ancien cœur sur 127.0.0.7, TUN refusé).

Pour revenir en arrière : `sudo systemctl enable --now <unité>`.

## Test
Les 4 VM ont été redémarrées en même temps, deux fois :
- **1er essai :** 17/18. Une UE n'avait pas d'interface TUN (course entre UE au démarrage), d'où l'ajout de `6g-ue-watch` et de l'espacement des démarrages.
- **2e essai :** 18/18, sans aucune intervention, et aucune relance par les watchdogs.
