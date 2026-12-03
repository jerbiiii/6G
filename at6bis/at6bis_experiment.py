#!/usr/bin/env python3
"""AT6-bis : experience de slicing dynamique sur la plateforme reelle (8 slices, cellule emulee sur N3 de l'UPF).
Scenario en 3 phases (nominal -> crise -> retour), trafic reel (trafgen.py) descendant par slice depuis les UE de vm-ran.
Modes compares :  fifo    = cellule sans slicing (une file commune, reference "5G sans slicing")
                  static  = partition fixe (rate = ceil = garantie du catalogue)
                  dynamic = gestionnaire de slices (slice_controller.Controller, boucle 1 s, telemetrie reelle)
Usage : at6bis_experiment.py <mode> <dossier_sortie> [duree_phase_s]
Sorties : samples.csv (1 ligne/s/slice), summary.json, run.log. Resume OK/KO affiche a la fin.
"""
import csv, json, os, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slice_controller as sc

MODE, OUT = sys.argv[1], sys.argv[2]
PH = int(sys.argv[3]) if len(sys.argv) > 3 else 30
AG, SL, CAP = sc.AG, sc.SL, sc.CAP
os.makedirs(OUT, exist_ok=True)
LOG = open(f"{OUT}/run.log", "w")

def log(*a):
    msg = time.strftime("%H:%M:%S ") + " ".join(map(str, a))
    print(msg, file=LOG, flush=True)

# charge offerte par phase (Mbit/s, protocole) : la crise depasse largement la cellule (100 Mbit/s)
PHASES = [
    ("nominal", {"eMBB": (60, "tcp", 2), "XR": (15, "udp", 1), "HDLLC": (10, "udp", 1), "V2X": (4, "udp", 1),
                 "URLLC": (2, "udp", 1), "ISAC": (3, "udp", 1), "HMTC": (3, "udp", 1), "mMTC": (0.5, "udp", 1)}),
    ("crise",   {"eMBB": (200, "tcp", 4), "XR": (30, "udp", 1), "HDLLC": (15, "udp", 1), "V2X": (20, "udp", 1),
                 "URLLC": (2, "udp", 1), "ISAC": (8, "udp", 1), "HMTC": (3, "udp", 1), "mMTC": (0.5, "udp", 1)}),
    ("retour",  None),
]
PHASES[2] = ("retour", PHASES[0][1])

def set_mode():
    if MODE == "fifo":
        return sc.post(AG["upf"] + "/cell", {"mode": "fifo", "capacity_mbps": CAP})
    if MODE == "static":
        rates = {s["name"]: {"rate": s["rate_mbps"], "ceil": s["rate_mbps"]} for s in SL}
        return sc.post(AG["upf"] + "/cell", {"mode": "sliced", "capacity_mbps": CAP, "rates": rates})
    if MODE == "dynamic":
        rates = {s["name"]: {"rate": s["rate_mbps"], "ceil": CAP} for s in SL}
        return sc.post(AG["upf"] + "/cell", {"mode": "sliced", "capacity_mbps": CAP, "rates": rates})
    raise SystemExit("mode inconnu")

def start_phase(load):
    for name, (mbps, proto, par) in load.items():
        r = sc.post(AG["ran"] + "/traffic", {"slice": name, "mbps": mbps, "proto": proto, "duration": PH + 1, "parallel": par})
        log("trafic", name, mbps, proto, "->", r.get("dev"), r.get("error", ""))

def main():
    log("mode", MODE, "phase", PH, "s ; cellule", CAP, "Mbit/s ; agents", AG)
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    log("cellule", json.dumps(set_mode()))
    ctrl = sc.Controller() if MODE == "dynamic" else None
    time.sleep(3)
    f = open(f"{OUT}/samples.csv", "w", newline="")
    w = csv.writer(f)
    w.writerow(["t", "phase", "mode", "slice", "offered_mbps", "served_mbps", "rx_ue_mbps", "rtt_ms", "rtt_p95_ms",
                "loss_pct", "cell_drop_pps", "backlog_pkts", "alloc_rate", "alloc_ceil", "cpu_ran", "cpu_upf"])
    t_start = time.time()
    for pname, load in PHASES:
        start_phase(load)
        t_end = time.time() + PH
        while time.time() < t_end:
            t0 = time.time()
            ran, upf, offered, p95 = sc.read_inputs()
            if ctrl:
                alloc, _ = ctrl.allocate(offered, p95)
                sc.post(AG["upf"] + "/alloc", alloc)
            for s in SL:
                n = s["name"]
                r, u = ran["slices"].get(n, {}), upf["slices"].get(n, {})
                fl = ran["flows"].get(n, {})
                al = u.get("alloc") or {}
                w.writerow([round(t0 - t_start, 1), pname, MODE, n, u.get("offered_dl_mbps"), u.get("served_dl_mbps"),
                            fl.get("mbps_now") if fl.get("running") else 0, r.get("rtt_ms"), r.get("rtt_p95_ms"),
                            r.get("loss_pct"), u.get("cell_drop_pps"), u.get("cell_backlog_pkts"), al.get("rate"),
                            al.get("ceil"), ran.get("cpu_pct"), upf.get("cpu_pct")])
            f.flush()
            time.sleep(max(0.0, 1.0 - (time.time() - t0)))
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    f.close()
    summarize()

def summarize():
    rows = list(csv.DictReader(open(f"{OUT}/samples.csv")))
    fl = lambda x: float(x) if x not in ("", "None", None) else None
    res = {}
    for s in SL:
        n = s["name"]
        res[n] = {}
        for pname, _ in PHASES:
            # on ignore les 5 premieres secondes de chaque phase (regime transitoire du trafic et des fenetres de 5 s)
            rr = [r for r in rows if r["slice"] == n and r["phase"] == pname]
            rr = rr[5:]
            lat = [fl(r["rtt_p95_ms"]) for r in rr if fl(r["rtt_p95_ms"]) is not None]
            avg = [fl(r["rtt_ms"]) for r in rr if fl(r["rtt_ms"]) is not None]
            loss = [fl(r["loss_pct"]) for r in rr if fl(r["loss_pct"]) is not None]
            rx = [fl(r["rx_ue_mbps"]) for r in rr if fl(r["rx_ue_mbps"]) is not None]
            viol = sum(1 for x in lat if x > s["lat_sla_ms"])
            active = round(100 * sum(1 for x in rx if x and x > 0) / len(rx), 0) if rx else 0
            res[n][pname] = {"rtt_avg_ms": round(statistics.mean(avg), 3) if avg else None,
                             "rtt_p95_med_ms": round(statistics.median(lat), 3) if lat else None,
                             "rtt_p95_max_ms": round(max(lat), 3) if lat else None,
                             "probe_loss_pct": round(statistics.mean(loss), 2) if loss else None,
                             "rx_ue_mbps": round(statistics.mean(rx), 2) if rx else None,
                             "sla_ms": s["lat_sla_ms"], "sla_violation_pct": round(100 * viol / len(lat), 1) if lat else None,
                             "flow_active_pct": active}
    json.dump({"mode": MODE, "phase_s": PH, "capacity_mbps": CAP, "slices": res}, open(f"{OUT}/summary.json", "w"), indent=1)
    print(f"mode={MODE}  (RTT p95 median en phase de crise / violation SLA % / debit recu UE Mbit/s)")
    for n, d in res.items():
        c = d["crise"]
        bad = [p for p, v in d.items() if v["flow_active_pct"] < 80]
        print(f"  {n:6} p95={c['rtt_p95_med_ms']!s:>8} ms  SLA {c['sla_ms']:>3} ms  viol={c['sla_violation_pct']!s:>5} %  rx={c['rx_ue_mbps']}"
              + (f"  FLUX INVALIDE {bad}" if bad else ""))

if __name__ == "__main__":
    if MODE == "summary":
        MODE = json.load(open(f"{OUT}/summary.json"))["mode"] if os.path.exists(f"{OUT}/summary.json") else "?"
        summarize()
    else:
        main()
