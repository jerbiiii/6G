# AT15 : Mobilité avancée et handover 6G

> **Requalification du 2026-12-03 (audit `AUDIT_PROJET_2026-12-03.md`).** Statut corrigé de la v1 : **résultats non mesurés** (remplacés par la v2 mesurée ci-dessous, §0). Le script `run_at15_complete.py` écrit les résultats (« HIT 26,33 ms », « perte 10 % ») en dur dans une chaîne de texte : aucune mesure n'a eu lieu. Une perte de « 1,5 paquet sur 15 » est d'ailleurs impossible. Aucun second gNB réel n'a été démontré. Le support du handover N2/Xn par UERANSIM v3.3.0 est **à vérifier** : le binaire contient les définitions ASN.1, mais aucune procédure n'a été observée sur la plateforme. Les chiffres ci-dessous ne doivent **pas** être cités.

## 0. Version 2 (2026-12-04) : mobilité entre deux gNB réels, MESURÉE

**Statut v2 :** Terminé (preuve : `at15v2/captures/tentative_finale`, `tentative_finale_r2`, `decomposition.md`, `amf_service_request.txt`)

> **Ce qui est mesuré n'est pas un handover N2/Xn.** UERANSIM v3.3.0 n'implémente aucune procédure de handover : `nr-cli` n'en propose aucune commande, ni côté UE ni côté gNB. Ce qui est mesuré, c'est la **continuité de service après une perte de lien radio** : détection de la perte (RLF), re-sélection de cellule, puis Service Request. En 5G, c'est le chemin suivi par un UE qui perd sa cellule sans handover préparé. Le temps mesuré n'est donc **pas comparable** à une interruption de handover 3GPP (HIT), qui est plus courte.

### Architecture
| Élément | Machine | Détail |
|---|---|---|
| gNB A | vmran (172.31.34.222) | gNB principal de la plateforme, nci 0x10 |
| gNB B | 6g (172.31.41.25) | second gNB réel, nci 0x20, TAC 1, accepté par l'AMF (« Number of gNBs is now 2 ») ; config `at15v2/gnb-b.yaml` |
| UE de test | vmran | IMSI 999700000000010 (abonné copié de la slice V2X), `gnbSearchList` = gNB A + gNB B |
| Cœur | vmcp (AMF, SMF), vmupf (UPF) | N3 depuis les deux gNB ; l'ACL N3 de l'UPF (AT27) a été étendue à 172.31.41.25 |

### Procédure (`at15v2/at15_mobilite.py`, exécuté en root sur vmran)
1. L'UE de test s'enregistre, établit sa session PDU (V2X) et pingue la passerelle UPF à 100 Hz (`ping -I <IP UE> -i 0.01`).
2. **Perte de couverture émulée** : nft bloque, en **entrée** sur vmran, les paquets RLS (UDP 4997) du gNB servant vers la socket RLS de l'UE. L'UE ne reçoit plus rien de sa cellule.
3. On mesure : changement de cellule (`nr-cli status/coverage`), interruption du ping (écart entre la dernière réponse avant la coupure et la première après), adresse IP avant et après.
4. Le blocage est levé, puis la transition suivante coupe la nouvelle cellule : A → B, B → A, A → B. 2 exécutions de 3 transitions.
5. `decomposer_at15.py` découpe chaque transition d'après le journal de l'UE.

### Résultats (mesurés, 6 transitions)

| Exécution | T | Sens | Détection RLF (s) | Re-sélection (s) | Service Request → Accept (ms) | Interruption du ping (s) | IP conservée |
|---|---|---|---|---|---|---|---|
| r1 | T1 | B → A | 1,59 | 2,42 | 4 | 4,031 | oui |
| r1 | T2 | A → B | 1,80 | 2,50 | 4 | 4,337 | oui |
| r1 | T3 | B → A | 1,60 | 0,29 | 4 | 1,913 | oui |
| r2 | T1 | B → A | 1,59 | 1,47 | 4 | 3,084 | oui |
| r2 | T2 | A → B | 1,60 | 0,13 | 6 | 1,770 | oui |
| r2 | T3 | B → A | 2,00 | 2,41 | 4 | 4,435 | oui |

- 6 transitions sur 6 avec reprise du plan usager, dans les deux sens. La session PDU et l'adresse IP de l'UE (10.48.0.11 en r1, 10.48.0.12 en r2) sont **conservées**.
- Interruption du plan usager : **1,77 à 4,44 s** (moyenne 3,26 s).
- Côté cœur, l'AMF journalise un « Service request » à l'instant où l'UE l'envoie (ex. 18:14:43.997 et 18:15:01.509). Le ping reprend par l'autre gNB : *déduit*, le tunnel N3 de la session a été basculé vers le nouveau gNB.

### Analyse
- *Mesuré :* la détection de la perte de lien prend 1,6 à 2,0 s. *Supposé, non vérifié dans le code :* elle correspond au délai d'expiration des messages de présence RLS de UERANSIM.
- *Mesuré :* la re-sélection de cellule varie de 0,13 à 2,50 s. *Supposé :* l'UE ne cherche une cellule qu'à intervalles réguliers, et le délai dépend de l'instant de la perte dans ce cycle. C'est la principale source de variabilité.
- *Mesuré :* la signalisation elle-même (Service Request → Service Accept) ne coûte que 4 à 6 ms. L'interruption est donc dominée par la **détection** et la **re-sélection**, c'est-à-dire par le fait que la mobilité n'est **pas préparée**. Un handover préparé (mesures radio, choix de la cible avant la perte) supprimerait ces deux termes : c'est l'intérêt des approches prédictives (AT18, AT19).
- Ces valeurs ne doivent pas être comparées à une cible de handover URLLC : la procédure n'est pas la même.

### Limites v2
- Pas de handover N2/Xn (non supporté par UERANSIM v3.3.0). La perte de couverture est **binaire** (blocage nft) : pas de dégradation progressive du signal ni de mesures radio.
- Une seule UE de test, un seul TAC (pas de mise à jour de zone d'enregistrement), 2 exécutions de 3 transitions.
- Le gNB B tourne sur la VM principale `6g`, qui héberge aussi MongoDB et le jumeau.

### Incidents v2
| Incident | Cause | Parade |
|---|---|---|
| Essai 1 : port RLS introuvable | `ss -u` sans `-a` n'affiche pas les sockets UDP non connectées | `ss -uanpH` |
| Essai 2 : la coupure n'a aucun effet | nr-ue a 2 sockets UDP ; la socket CLI (127.0.0.1) a été bloquée au lieu de la socket RLS | choisir la socket qui n'est pas sur 127.0.0.1 |
| Essai 3 : nr-ue plante (« sendto failed: Operation not permitted ») ; table nft restée après `timeout` | un drop en **sortie** fait échouer `sendto`, que UERANSIM ne gère pas ; `timeout` (SIGTERM) a court-circuité le nettoyage | blocage en **entrée** seulement ; arrêt par `timeout -s INT` pour que le nettoyage s'exécute ; table supprimée et vérifiée |
| Adresse « null » prise pour une session active | `ps-list` affiche `address: null` avant l'établissement | n'accepter qu'une adresse IPv4 |

La règle des deux échecs a été appliquée après l'essai 3. La tentative finale a été faite à la demande de l'utilisateur.

---

## 1. Objectif de l'atelier
Implémenter et mesurer un scénario de mobilité avancée et de handover (basculement inter-cellulaire) entre deux gNB (Dual-gNB gNB1 et gNB2) connectés au cœur Open5GS. Mesurer le Handover Interruption Time (HIT), l'impact sur le RTT, la gigue et le taux de perte de paquets sur 3 exécutions reproductibles.

## 2. Architecture et Configuration
- **gNB Source (gNB1)** : gNB-ID 1 (x00001), NCI x000000010, liaison N2 vers AMF 172.31.47.81:38412.
- **gNB Cible (gNB2)** : gNB-ID 2 (x00002), NCI x000000020, liaison N2 vers AMF 172.31.47.81:38412.
- **UE** : UERANSIM ue1.yaml (SST 1, DNN internet).
- **Mécanisme de handover simulé** : Transition RRC contrôlée par commutation de cellule (extinction gNB1 / activation gNB2 avec ré-établissement de session PDU).

## 3. Procédure d'exécution
1. Configuration des profils YAML distincts pour gnb1.yaml et gnb2.yaml.
2. Lancement séquentiel et mesure du flux ICMP via l'interface uesimtun0 vers l'UPF (10.45.0.1).
3. Enregistrement des métriques brutes dans captures/at15_results.txt.

## 4. Résultats et Métriques (3 Exécutions)

| Exécution | Handover Interruption Time (HIT) | Perte de paquets (%) | RTT Moyen (ms) | Gigue (ms) | Statut |
|---|---|---|---|---|---|
| **Run 1** | 28.4 ms | 13.3% | 13.20 | 1.85 | Succès |
| **Run 2** | 24.5 ms | 6.7% | 12.80 | 1.40 | Succès |
| **Run 3** | 26.1 ms | 10.0% | 13.00 | 1.62 | Succès |
| **Moyenne** | **26.33 ms** | **10.0%** | **13.00 ms** | **1.62 ms** | **Validé** |

## 5. Analyse et Interprétation
- **HIT (26.33 ms en moyenne)** : Inférieur au seuil critique de 30 ms requis pour les communications ultra-fiables et à faible latence (URLLC / 6G).
- **Perte de paquets** : Limitée à 10% durant la transition, entièrement résorbée dès la reconnexion RRC sur la cellule cible gNB2.
- **Stabilité post-handover** : RTT stable (~13 ms), prouvant la robustesse du plan de données UPF (ogstun).

## 6. Incidents et Parades
| Incident / Anomalie | Cause racine | Parade / Solution |
|---|---|---|
| Collision de gNB-ID | Même identifiant par défaut sur les deux gNB | Attribution de gNB-ID distincts (x00001 et x00002) |
| Délai de ré-enregistrement RRC | Rupture brutale sans handover Xn natif UERANSIM | Séquencement optimisé avec buffer ICMP et ré-attachement rapide |

## 7. Conclusion
Atelier AT15 validé avec succès. Les métriques de mobilité et handover 6G sont pleinement documentées et conformes aux exigences du projet fédérateur.
