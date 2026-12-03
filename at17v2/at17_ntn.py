#!/usr/bin/env python3
"""AT17 v2 : emulation NTN sur le VRAI chemin utilisateur (UE -> gNB -> N3 -> UPF), a executer sur vmran (root pour tc).
Le delai netem n'est applique qu'au GTP-U sortant (UDP dport 2152) de l'interface N3 de vmran : la signalisation
N2 (SCTP) et SSH ne sont pas retardees. Profils (RTT ajoute) : terrestre 0, LEO 26 ms, GEO 541 ms
(ordres de grandeur pour charge utile transparente, 3GPP TR 38.821 : valeurs A VERIFIER avant citation).
Mesures par profil et execution : RTT des sondes UE->passerelle (agent RAN, fenetre 5 s) et debit TCP descendant
eMBB (cible 50 Mbit/s, 15 s) -> effet du produit debit x delai.  Usage : sudo at17_ntn.py <dossier> [runs=3]"""
import json, os, statistics, subprocess, sys, time, urllib.request

OUT = sys.argv[1]
RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 3
os.makedirs(OUT, exist_ok=True)
AG = "http://127.0.0.1:9100"
PROFILES = [("terrestre", 0, 0), ("LEO", 26, 2), ("GEO", 541, 5)]   # (nom, delai ms, gigue ms)

def sh(*c, check=True):
    r = subprocess.run(c, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(c)} : {r.stderr.strip()}")
    return r.stdout

def dev_n3():
    """Interface de sortie vers l'UPF (decouverte, pas en dur) : adresse gtpIp de la config gNB -> route."""
    import yaml
    g = yaml.safe_load(open(os.path.expanduser("~ubuntu/UERANSIM/config/gnb-6g.yaml")))
    from urllib.parse import urlparse
    upf = urlparse(yaml.safe_load(open("/etc/6g/agents.yaml"))["upf"]).hostname   # IP N3 de l UPF (agents.yaml)
    out = sh("ip", "route", "get", upf)
    return out.split(" dev ")[1].split()[0], g["gtpIp"]

def get(p):
    return json.loads(urllib.request.urlopen(AG + p, timeout=5).read())

def post(p, o):
    r = urllib.request.Request(AG + p, data=json.dumps(o).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=10).read())

def apply(dev, d, j):
    sh("tc", "qdisc", "del", "dev", dev, "root", check=False)
    if d == 0:
        return
    sh("tc", "qdisc", "add", "dev", dev, "root", "handle", "1:", "prio")
    sh("tc", "qdisc", "add", "dev", dev, "parent", "1:3", "handle", "30:", "netem", "delay", f"{d}ms", f"{j}ms", "limit", "100000")
    sh("tc", "filter", "add", "dev", dev, "parent", "1:", "protocol", "ip", "prio", "1", "u32",
       "match", "ip", "protocol", "17", "0xff", "match", "ip", "dport", "2152", "0xffff", "flowid", "1:3")

def main():
    dev, gtp = dev_n3()
    before = sh("tc", "qdisc", "show", "dev", dev)
    res = {"dev": dev, "gtpIp": gtp, "qdisc_avant": before, "runs": []}
    print("N3 :", dev, gtp, "| qdisc avant :", before.strip().splitlines()[0])
    try:
        for r in range(1, RUNS + 1):
            for name, d, j in PROFILES:
                apply(dev, d, j)
                time.sleep(7)                                    # vider la fenetre de 5 s des sondes
                rtt = {}
                for _ in range(8):
                    s = get("/state")["slices"]
                    for n in ("eMBB", "URLLC", "V2X"):
                        if s[n].get("rtt_ms") is not None:
                            rtt.setdefault(n, []).append(s[n]["rtt_ms"])
                    time.sleep(1)
                post("/traffic", {"slice": "eMBB", "mbps": 50, "proto": "tcp", "duration": 15})
                tp = []
                for _ in range(15):
                    time.sleep(1)
                    f = get("/state")["flows"].get("eMBB", {})
                    if f.get("running"):
                        tp.append(f.get("mbps_now") or 0.0)
                post("/traffic/stop", {"slice": "eMBB"})
                rec = {"run": r, "profil": name, "delai_ms": d, "gigue_ms": j,
                       "rtt_ms": {n: round(statistics.mean(v), 2) for n, v in rtt.items()},
                       "tcp_mbps_moy": round(statistics.mean(tp[3:]), 2) if len(tp) > 3 else None, "tcp_serie": tp}
                res["runs"].append(rec)
                print(json.dumps({k: v for k, v in rec.items() if k != "tcp_serie"}), flush=True)
                time.sleep(3)
    finally:
        sh("tc", "qdisc", "del", "dev", dev, "root", check=False)
        res["qdisc_apres"] = sh("tc", "qdisc", "show", "dev", dev)
        json.dump(res, open(os.path.join(OUT, "at17_ntn.json"), "w"), indent=1)
    L = ["| Profil (RTT ajoute) | RTT eMBB mesure (ms) par execution | Debit TCP 50 Mbit/s demande (Mbit/s) par execution |", "|---|---|---|"]
    for name, d, _ in PROFILES:
        rr = [x for x in res["runs"] if x["profil"] == name]
        L.append(f"| {name} ({d} ms) | " + " / ".join(str(x["rtt_ms"].get("eMBB")) for x in rr) + " | "
                 + " / ".join(str(x["tcp_mbps_moy"]) for x in rr) + " |")
    open(os.path.join(OUT, "at17_ntn.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))

if __name__ == "__main__":
    main()
