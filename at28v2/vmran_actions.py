#!/usr/bin/env python3
"""AT28 v2 : actions locales a vmran pendant la demonstration finale (root, meme T0 que demo_finale.py).
  - sonde V2X V2N2V (AT16) pendant toute la demo : 50 msg/s, latence une voie et pertes, horodatees ;
  - 100-125 s : liaison satellite LEO (AT17) : netem 26 ms +/- 2 ms sur le GTP-U montant de l'interface N3 ;
  - 126 s : mobilite (AT15) : UE de test, 2 transitions entre gNB A (vmran) et gNB B (6g).
Usage : sudo vmran_actions.py preparer        (une fois, RAN arrete : pose la file netem a delai 0)
        sudo vmran_actions.py <dossier> <T0_epoch> <nci=IP_gNB_B>"""
import ipaddress, json, os, socket, struct, subprocess, sys, threading, time, yaml
from urllib.parse import urlparse

if sys.argv[1] != "preparer":
    OUT, T0, GNB_B = sys.argv[1], float(sys.argv[2]), sys.argv[3]   # GNB_B : nci=IP du gNB B (ip.txt), ex. 0x20=<IP>
    os.makedirs(OUT, exist_ok=True)
END = 180
CAT = yaml.safe_load(open("/etc/6g/slices.yaml"))
V2X = next(s for s in CAT["slices"] if s["name"] == "V2X")
UPF_IP = urlparse(yaml.safe_load(open("/etc/6g/agents.yaml"))["upf"]).hostname
EV = []

def sh(*c, check=True):
    r = subprocess.run(c, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(c)} : {r.stderr.strip()}")
    return r.stdout

def ev(kind, **kw):
    e = {"t": round(time.time() - T0, 2), "type": kind, **kw}
    EV.append(e)
    print(json.dumps(e), flush=True)

def v2x_ues():
    net = ipaddress.ip_network(V2X["subnet"])
    ips = sorted({l.split()[3].split("/")[0] for l in sh("ip", "-o", "-4", "addr").splitlines() if "uesimtun" in l
                  and ipaddress.ip_address(l.split()[3].split("/")[0]) in net}, key=ipaddress.ip_address)
    return ips[0], ips[1]

def sonde_v2x():
    a, b = v2x_ues()
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); rx.bind((b, 9511)); rx.settimeout(0.2)
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); tx.bind((a, 0))
    hdr = socket.inet_aton(b) + struct.pack("!H", 9511)
    lat, sent, stop = {}, {}, threading.Event()

    def recv():
        while not stop.is_set():
            try:
                d = rx.recv(4096)
            except socket.timeout:
                continue
            seq, t0 = struct.unpack("!Id", d[6:18])
            lat.setdefault(seq, round((time.time() - t0) * 1000, 3))
    th = threading.Thread(target=recv); th.start()
    k, nxt = 0, max(time.time(), T0)
    pad = b"\0" * 282
    while time.time() < T0 + END:
        now = time.time()
        try:
            tx.sendto(hdr + struct.pack("!Id", k, now) + pad, (V2X["gw"], 9500))
        except OSError as e:                         # envoi impossible = message perdu (compte), la sonde continue
            if k % 50 == 0:
                ev("sonde_v2x_envoi_impossible", erreur=str(e))
        sent[k] = round(now - T0, 3)
        k += 1
        nxt += 0.02
        time.sleep(max(0.0, nxt - time.time()))
    time.sleep(1.5); stop.set(); th.join()
    json.dump({"A": a, "B": b, "serie": [[sent[i], lat.get(i)] for i in sorted(sent)]}, open(os.path.join(OUT, "v2x.json"), "w"))
    ev("sonde_v2x_fin", envoyes=len(sent), recus=len(lat))

def dev_n3():
    out = sh("ip", "route", "get", UPF_IP)
    return out.split(" dev ")[1].split()[0]

def netem(dev, *args):
    sh("tc", "qdisc", "change", "dev", dev, "parent", "1:3", "handle", "30:", "netem", *args, "limit", "100000")

def preparer():
    """A lancer UNE fois, RAN arrete : file prio + netem (delai 0) sur le GTP-U montant (port 2152)."""
    dev = dev_n3()
    sh("tc", "qdisc", "del", "dev", dev, "root", check=False)
    sh("tc", "qdisc", "add", "dev", dev, "root", "handle", "1:", "prio")
    sh("tc", "qdisc", "add", "dev", dev, "parent", "1:3", "handle", "30:", "netem", "delay", "0ms", "limit", "100000")
    sh("tc", "filter", "add", "dev", dev, "parent", "1:", "protocol", "ip", "prio", "1", "u32",
       "match", "ip", "protocol", "17", "0xff", "match", "ip", "dport", "2152", "0xffff", "flowid", "1:3")
    print(sh("tc", "qdisc", "show", "dev", dev))

def satellite():
    # La file prio + netem (delai 0) est posee AVANT la demo (« vmran_actions.py preparer », RAN arrete) : creer ou
    # supprimer une qdisc pendant la demo a fait planter systemd-networkd (segfault, 05/12 13:50), donc le gNB.
    # Ici on ne fait que CHANGER le delai de la netem existante.
    dev = dev_n3()
    if "netem 30:" not in sh("tc", "qdisc", "show", "dev", dev):
        ev("satellite_erreur", detail="file netem 30: absente : lancer d'abord « vmran_actions.py preparer »")
        return
    while time.time() < T0 + 100:
        time.sleep(0.05)
    netem(dev, "delay", "26ms", "2ms")
    ev("satellite_LEO_actif", dev=dev, delai_ms=26, gigue_ms=2)
    while time.time() < T0 + 125:
        time.sleep(0.05)
    netem(dev, "delay", "0ms")
    ev("satellite_LEO_retire", qdisc=[l for l in sh("tc", "qdisc", "show", "dev", dev).splitlines() if "netem" in l][0])

def mobilite():
    while time.time() < T0 + 126:
        time.sleep(0.05)
    ev("mobilite_debut")
    r = subprocess.run(["python3", os.path.expanduser("~ubuntu/at15v2/at15_mobilite.py"), os.path.join(OUT, "mobilite"),
                        "2", GNB_B], capture_output=True, text=True, timeout=120)
    ev("mobilite_fin", code=r.returncode, sortie=r.stdout.strip().splitlines()[-3:])

def main():
    th = [threading.Thread(target=f) for f in (sonde_v2x, satellite, mobilite)]
    for x in th:
        x.start()
    try:
        for x in th:
            x.join()
    finally:
        try:
            netem(dev_n3(), "delay", "0ms")          # jamais de suppression de qdisc pendant que le RAN tourne
        except Exception as e:
            ev("netem_reset_erreur", erreur=str(e))
        sh("nft", "delete", "table", "inet", "at15", check=False)
        json.dump(EV, open(os.path.join(OUT, "evenements_vmran.json"), "w"), indent=1)

if __name__ == "__main__":
    if sys.argv[1] == "preparer":
        preparer()
    else:
        main()
