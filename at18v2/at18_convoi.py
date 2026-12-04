#!/usr/bin/env python3
"""AT18 v2 : la prediction de mobilite (predicteur.py) pilote l'allocation de la cellule REELLE.
Un convoi synthetique de 24 vehicules (graine = SEED) franchit la frontiere A -> B/C entre t = 12 et 24 s.
Chaque vehicule entre dans la cellule B ajoute 1 Mbit/s a V2X et 1 Mbit/s a XR (base 4 et 10 Mbit/s) : la charge
REELLE envoyee sur le reseau suit les instants de franchissement reels (debit modifie a chaud, POST /src/rate).
Le controleur (slice_controller AT6-bis v2, boucle 1 s) recoit selon le mode :
  reactif : le debit offert mesure ;
  at18    : max(mesure, charge annoncee a H = 3 s par le predicteur par regression, a partir des seules positions
            GPS bruitees observees jusqu'a t) ;
  oracle  : max(mesure, charge reelle a t + 3 s) : borne superieure (prediction parfaite).
Usage : at18_convoi.py <reactif|at18|oracle> <dossier>  (env SEED)  |  at18_convoi.py analyse <campagne>"""
import csv, glob, json, os, statistics as st, sys, time
sys.path.insert(0, os.path.expanduser("~/6G/at6bis"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slice_controller as sc
import predicteur as pr

AG, SL, CAP = sc.AG, sc.SL, sc.CAP
BY = {s["name"]: s for s in SL}
SEED = int(os.environ.get("SEED", "1"))
H = 3
BASE = {"eMBB": (200, "tcp", 4), "XR": (10, "udp", 1), "HDLLC": (10, "udp", 1), "V2X": (4, "udp", 1),
        "URLLC": (2, "udp", 1), "ISAC": (3, "udp", 1), "HMTC": (3, "udp", 1), "mMTC": (0.5, "udp", 1)}
PAR_VEH = {"V2X": 1.0, "XR": 1.0}
DUR = 45
V = pr.convoi(SEED)

def charge(n):
    return {s: BASE[s][0] + PAR_VEH[s] * n for s in PAR_VEH}

def run(mode, out):
    os.makedirs(out, exist_ok=True)
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    time.sleep(2)
    sc.post(AG["upf"] + "/cell", {"mode": "sliced", "capacity_mbps": CAP,
                                   "rates": {s["name"]: {"rate": s["rate_mbps"], "ceil": CAP} for s in SL}})
    ctrl = sc.Controller()
    keys = {}
    for n, (mbps, proto, par) in BASE.items():
        r = sc.post(AG["ran"] + "/traffic", {"slice": n, "mbps": mbps, "proto": proto, "duration": DUR + 3, "parallel": par})
        if n in PAR_VEH:
            keys[n] = f'{r["ip"]}:{6000 + BY[n]["id"]}'
    time.sleep(3)
    f = open(os.path.join(out, "samples.csv"), "w", newline="")
    w = csv.writer(f)
    w.writerow(["t", "mode", "slice", "n_reel", "n_annonce", "target_mbps", "offered_mbps", "input_mbps", "rtt_p95_ms", "alloc_rate"])
    t0 = time.time()
    while (t := time.time() - t0) < DUR:
        ts = time.time()
        ti = int(t)
        n_reel = pr.charge_reelle(V, t)
        for s, k in keys.items():
            sc.post(AG["upf"] + "/src/rate", {"key": k, "mbps": round(charge(n_reel)[s], 2)})
        ran, upf, offered, p95 = sc.read_inputs()
        inp = dict(offered)
        n_ann = None
        if mode == "at18":
            n_ann = pr.charge_annoncee(V, ti, H)
        elif mode == "oracle":
            n_ann = pr.charge_reelle(V, t + H)
        if n_ann is not None:
            for s in PAR_VEH:
                inp[s] = max(offered.get(s, 0.0), charge(n_ann)[s])
        alloc, _ = ctrl.allocate(inp, p95)
        sc.post(AG["upf"] + "/alloc", alloc)
        for s in SL:
            n = s["name"]
            w.writerow([round(t, 1), mode, n, n_reel, n_ann, round(charge(n_reel)[n], 2) if n in PAR_VEH else BASE[n][0],
                        offered.get(n), round(inp.get(n, 0.0), 2), ran["slices"].get(n, {}).get("rtt_p95_ms"),
                        (upf["slices"].get(n, {}).get("alloc") or {}).get("rate")])
        f.flush()
        time.sleep(max(0.0, 1.0 - (time.time() - ts)))
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    f.close()
    rows = list(csv.DictReader(open(os.path.join(out, "samples.csv"))))
    fl = lambda x: float(x) if x not in ("", "None", None) else None
    res = {"mode": mode, "seed": SEED, "slices": {}}
    for s in SL:
        n = s["name"]
        p = [fl(r["rtt_p95_ms"]) for r in rows if r["slice"] == n and 12 <= float(r["t"]) < DUR and fl(r["rtt_p95_ms"]) is not None]
        res["slices"][n] = {"viol_pct": round(100 * sum(x > s["lat_sla_ms"] for x in p) / len(p), 1) if p else None,
                            "p95_max_ms": round(max(p), 1) if p else None}
    res["slices_sans_violation"] = sum(1 for v in res["slices"].values() if v["viol_pct"] == 0)
    json.dump(res, open(os.path.join(out, "summary.json"), "w"), indent=1)
    print(mode, SEED, res["slices_sans_violation"], "/ 8 |", " ".join(f'{n}:{res["slices"][n]["viol_pct"]}%/{res["slices"][n]["p95_max_ms"]}ms' for n in ("V2X", "XR")), flush=True)

def analyse(d):
    runs = {}
    for f in sorted(glob.glob(os.path.join(d, "*_s*/summary.json"))):
        m, s = os.path.basename(os.path.dirname(f)).rsplit("_s", 1)
        runs.setdefault(m, {})[int(s)] = json.load(open(f))
    modes = [m for m in ("reactif", "at18", "oracle") if m in runs]
    L = ["| Slice (SLA) | " + " | ".join(f"{m} : % s hors SLA / p95 max ms (par convoi)" for m in modes) + " |", "|---|" + "---|" * len(modes)]
    for n in ("V2X", "XR"):
        cells = []
        for m in modes:
            v = [runs[m][s]["slices"][n] for s in sorted(runs[m])]
            cells.append(" ; ".join(f"{x['viol_pct']} / {x['p95_max_ms']}" for x in v))
        L.append(f"| {n} ({BY[n]['lat_sla_ms']} ms) | " + " | ".join(cells) + " |")
    L.append("\nSlices sans aucune seconde hors SLA (par convoi) : " + " ; ".join(
        f"{m} = " + "/".join(str(runs[m][s]["slices_sans_violation"]) for s in sorted(runs[m])) for m in modes))
    open(os.path.join(d, "synthese.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))

if __name__ == "__main__":
    if sys.argv[1] == "analyse":
        analyse(sys.argv[2])
    else:
        run(sys.argv[1], sys.argv[2])
