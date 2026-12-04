#!/usr/bin/env python3
"""AT16 v2 : serveur d'application V2X (cote UPF / reseau de donnees, adresse passerelle de la slice V2X).
- port 9500 : relais V2N2V. Chaque message porte en tete l'IP et le port du vehicule destinataire (6 octets) ;
  le serveur le renvoie tel quel a ce destinataire (chemin : UE A -> N3 -> UPF -> serveur -> UPF -> N3 -> UE B).
- port 9502 : echo V2I (infrastructure / MEC) : renvoie le message a l'expediteur.
Usage : v2x_server.py <ip_passerelle_V2X>   (lancer dans tmux, jamais via une session SSH qui se ferme)"""
import socket, struct, sys, threading

GW = sys.argv[1]

def relay():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((GW, 9500))
    while True:
        d, _ = s.recvfrom(4096)
        if len(d) >= 6:
            ip = socket.inet_ntoa(d[:4])
            port = struct.unpack("!H", d[4:6])[0]
            s.sendto(d, (ip, port))

def echo():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((GW, 9502))
    while True:
        d, a = s.recvfrom(4096)
        s.sendto(d, a)

threading.Thread(target=relay, daemon=True).start()
print("serveur V2X", GW, "relais 9500, echo 9502", flush=True)
echo()
