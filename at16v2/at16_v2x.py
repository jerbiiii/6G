#!/usr/bin/env python3
"""AT16 v2 : communications V2X MESUREES sur le vrai chemin 5G (a executer sur vmran).
Deux UE de la slice V2X (SST 4) : vehicule A et vehicule B, adresses decouvertes (sous-reseau V2X de slices.yaml).
  V2N2V : A envoie 50 msg/s de 300 o au serveur V2X (passerelle V2X, cote UPF) qui les relaie a B.
          Les deux extremites sont sur la meme machine : latence UNE VOIE exacte (meme horloge), PDR.
  V2I   : A <-> serveur (echo, 20 msg/s) : RTT vehicule -> infrastructure.
Scenarios (cellule emulee de l'UPF, 100 Mbit/s) : nominal (statique) ; crise sans slicing (fifo) ;
crise, slicing statique ; crise, controleur dynamique (slice_controller AT6-bis v2, boucle 1 s).
Usage : at16_v2x.py <dossier> [runs=3]  (le serveur v2x_server.py doit tourner sur l'UPF)."""
import ipaddress, json, os, socket, statistics as st, struct, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slice_controller as sc

OUT = sys.argv[1]
RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 3
AG, SL, CAP = sc.AG, sc.SL, sc.CAP
V2X = next(s for s in SL if s["name"] == "V2X")
GW = V2X["gw"]
NOMINAL = {"eMBB": (60, "tcp", 2), "XR": (15, "udp", 1), "HDLLC": (10, "udp", 1), "V2X": (4, "udp", 1),
           "URLLC": (2, "udp", 1), "ISAC": (3, "udp", 1), "HMTC": (3, "udp", 1), "mMTC": (0.5, "udp", 1)}
CRISE = {"eMBB": (200, "tcp", 4), "XR": (30, "udp", 1), "HDLLC": (15, "udp", 1), "V2X": (20, "udp", 1),
         "URLLC": (2, "udp", 1), "ISAC": (8, "udp", 1), "HMTC": (3, "udp", 1), "mMTC": (0.5, "udp", 1)}
SCEN = [("nominal", "static", NOMINAL), ("crise_fifo", "fifo", CRISE), ("crise_statique", "static", CRISE),
        ("crise_dynamique", "dynamic", CRISE)]
SETTLE, WIN = 8, 20
V2V_HZ, V2V_SIZE, V2I_HZ = 50, 300, 20

def ues():
    net = ipaddress.ip_network(V2X["subnet"])
    out = subprocess.run(["ip", "-o", "-4", "addr"], capture_output=True, text=True).stdout
    ips = sorted({l.split()[3].split("/")[0] for l in out.splitlines() if "uesimtun" in l
                  and ipaddress.ip_address(l.split()[3].split("/")[0]) in net}, key=ipaddress.ip_address)
    if len(ips) < 2:
        raise SystemExit(f"il faut 2 UE V2X actives, trouvees : {ips}")
    return ips[0], ips[1]

def set_cell(mode):
    if mode == "fifo":
        return sc.post(AG["upf"] + "/cell", {"mode": "fifo", "capacity_mbps": CAP})
    ceil = (lambda s: s["rate_mbps"]) if mode == "static" else (lambda s: CAP)
    return sc.post(AG["upf"] + "/cell", {"mode": "sliced", "capacity_mbps": CAP,
                                          "rates": {s["name"]: {"rate": s["rate_mbps"], "ceil": ceil(s)} for s in SL}})

def measure(a, b, dur):
    """V2N2V A -> serveur -> B et V2I A <-> serveur pendant dur s. Retourne latences (ms) et compteurs."""
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); rx.bind((b, 9501)); rx.settimeout(0.2)
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); tx.bind((a, 0))
    ei = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); ei.bind((a, 0)); ei.settimeout(0.2)
    hdr = socket.inet_aton(b) + struct.pack("!H", 9501)
    v2v, v2i, stop = {}, {}, threading.Event()
    sent = {"v2v": 0, "v2i": 0}

    def recv(sock, store):
        while not stop.is_set():
            try:
                d = sock.recv(4096)
            except socket.timeout:
                continue
            t = time.time()
            seq, t0 = struct.unpack("!Id", d[6:18])
            store.setdefault(seq, (t - t0) * 1000)

    th = [threading.Thread(target=recv, args=(rx, v2v)), threading.Thread(target=recv, args=(ei, v2i))]
    for x in th:
        x.start()
    t_end, k, nxt = time.time() + dur, 0, time.time()
    pad = b"\0" * (V2V_SIZE - 18)
    while time.time() < t_end:
        now = time.time()
        tx.sendto(hdr + struct.pack("!Id", k, now) + pad, (GW, 9500)); sent["v2v"] += 1
        if k % (V2V_HZ // V2I_HZ) == 0:
            ei.sendto(hdr + struct.pack("!Id", k, now) + pad, (GW, 9502)); sent["v2i"] += 1
        k += 1
        nxt += 1.0 / V2V_HZ
        time.sleep(max(0.0, nxt - time.time()))
    time.sleep(1.0)
    stop.set()
    for x in th:
        x.join()
    for s in (rx, tx, ei):
        s.close()
    return v2v, v2i, sent

def stats(lat, n):
    v = sorted(lat.values())
    q = lambda p: round(v[min(len(v) - 1, int(p * len(v)))], 3) if v else None
    return {"pdr_pct": round(100 * len(v) / n, 2) if n else None, "p50_ms": q(0.5), "p95_ms": q(0.95),
            "p99_ms": q(0.99), "max_ms": round(v[-1], 3) if v else None, "n_envoyes": n, "n_recus": len(v)}

def main():
    os.makedirs(OUT, exist_ok=True)
    a, b = ues()
    print("vehicule A", a, "vehicule B", b, "serveur V2X", GW, flush=True)
    res = {"A": a, "B": b, "serveur": GW, "runs": []}
    try:
        for r in range(1, RUNS + 1):
            for name, mode, load in SCEN:
                sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
                time.sleep(2)
                set_cell(mode)
                for n, (mbps, proto, par) in load.items():
                    sc.post(AG["ran"] + "/traffic", {"slice": n, "mbps": mbps, "proto": proto,
                                                     "duration": SETTLE + WIN + 5, "parallel": par})
                stop = threading.Event()
                if mode == "dynamic":
                    def loop():
                        c = sc.Controller()
                        while not stop.is_set():
                            t0 = time.time()
                            try:
                                _, _, off, p95 = sc.read_inputs()
                                sc.post(AG["upf"] + "/alloc", c.allocate(off, p95)[0])
                            except Exception as e:
                                print("controleur :", e, flush=True)
                            time.sleep(max(0.0, 1.0 - (time.time() - t0)))
                    threading.Thread(target=loop, daemon=True).start()
                time.sleep(SETTLE)
                v2v, v2i, sent = measure(a, b, WIN)
                stop.set()
                rec = {"run": r, "scenario": name, "v2n2v_une_voie": stats(v2v, sent["v2v"]), "v2i_rtt": stats(v2i, sent["v2i"])}
                res["runs"].append(rec)
                json.dump(rec | {"v2v_ms": list(v2v.values())}, open(os.path.join(OUT, f"{name}_r{r}.json"), "w"))
                print(json.dumps(rec), flush=True)
    finally:
        sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
        sc.post(AG["upf"] + "/cell", {"mode": "none"})
        json.dump(res, open(os.path.join(OUT, "at16_v2x.json"), "w"), indent=1)
    L = ["| Scenario | V2N2V une voie p50 / p95 / max (ms), par execution | PDR V2N2V (%) | V2I RTT p95 (ms) | PDR V2I (%) |",
         "|---|---|---|---|---|"]
    for name, _, _ in SCEN:
        rr = [x for x in res["runs"] if x["scenario"] == name]
        L.append(f"| {name} | " + " ; ".join(f"{x['v2n2v_une_voie']['p50_ms']} / {x['v2n2v_une_voie']['p95_ms']} / {x['v2n2v_une_voie']['max_ms']}" for x in rr)
                 + " | " + " / ".join(str(x["v2n2v_une_voie"]["pdr_pct"]) for x in rr)
                 + " | " + " / ".join(str(x["v2i_rtt"]["p95_ms"]) for x in rr)
                 + " | " + " / ".join(str(x["v2i_rtt"]["pdr_pct"]) for x in rr) + " |")
    open(os.path.join(OUT, "at16_v2x.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))

if __name__ == "__main__":
    main()
