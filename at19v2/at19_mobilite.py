#!/usr/bin/env python3
"""AT19 v2 : optimisation pour la mobilite, controleur REACTIF contre PREDICTIF sur la plateforme reelle.
Scenario « convoi » : un groupe de vehicules entre dans la cellule, la charge des slices V2X (4 -> 24 Mbit/s) et XR
(passagers, 10 -> 30 Mbit/s) monte en rampe pendant 20 s, reste 15 s, puis redescend en 15 s. eMBB (TCP, 200 Mbit/s
demandes) occupe toute la capacite restante de la cellule emulee (HTB 100 Mbit/s sur N3 de l'UPF). Trafic reel
(trafgen, descendant UPF -> UE), debit modifie a chaud par POST /src/rate de l'agent UPF (pas de coupure de flux).
Modes :
  reactif   = slice_controller.Controller (AT6-bis v2) alimente par le debit offert MESURE (EWMA, boucle 1 s)
  predictif = le meme controleur alimente par max(mesure, prevision a H s) ; prevision de Holt (niveau + tendance)
              sur le debit offert mesure de chaque slice. Seule l'entree change : comparaison a controleur egal.
  mobilite  = le meme controleur alimente par max(mesure, charge ANNONCEE a H s) : emule une prediction de mobilite
              (trajectoires du convoi -> arrivee dans la cellule) avec erreur : instant d'arrivee +/-1 s et amplitude
              +/-20 % (tirage uniforme, graine = SEED, valeurs enregistrees). Ce n'est PAS le predicteur de l'AT18.
  statique  = partition fixe du catalogue (rate = ceil), reference
Usage : at19_mobilite.py <reactif|predictif|mobilite|statique> <dossier>   |   at19_mobilite.py analyse <dossier_campagne>
Env : HORIZON (s, defaut 3), RAMPE (duree de montee/descente en s, defaut 20), SEED (mode mobilite)."""
import csv, glob, json, os, random, statistics as st, sys, time
sys.path.insert(0, os.path.expanduser("~/6G/at6bis"))
import slice_controller as sc

AG, SL, CAP = sc.AG, sc.SL, sc.CAP
BY = {s["name"]: s for s in SL}
H = float(os.environ.get("HORIZON", 3))
BASE = {"eMBB": (200, "tcp", 4), "XR": (10, "udp", 1), "HDLLC": (10, "udp", 1), "V2X": (4, "udp", 1),
        "URLLC": (2, "udp", 1), "ISAC": (3, "udp", 1), "HMTC": (3, "udp", 1), "mMTC": (0.5, "udp", 1)}
RAMP = {"V2X": (4, 24), "XR": (10, 30)}
T_WARM, T_HOLD, T_TAIL = 10, 15, 5
T_UP = T_DOWN = float(os.environ.get("RAMPE", 20))   # duree de la montee et de la descente (s)
T1, T2, T3, T4 = T_WARM, T_WARM + T_UP, T_WARM + T_UP + T_HOLD, T_WARM + T_UP + T_HOLD + T_DOWN
DUR = T4 + T_TAIL
_rng = random.Random(int(os.environ.get("SEED", "0") or 0))
ANN = {"shift_s": round(_rng.uniform(-1, 1), 2), "amp": round(_rng.uniform(0.8, 1.2), 3)}   # erreur de l'annonce (mode mobilite)

def target(n, t, shift=0.0, amp=1.0):
    """Debit offert de la slice n a l'instant t. shift/amp : profil ANNONCE (mode mobilite) decale et mis a l'echelle."""
    lo, hi = RAMP[n]
    hi = lo + (hi - lo) * amp
    t = t - shift
    if t < T1 or t >= T4:
        return lo
    if t < T2:
        return lo + (hi - lo) * (t - T1) / T_UP
    if t < T3:
        return hi
    return hi - (hi - lo) * (t - T3) / T_DOWN

def phase(t):
    return "avant" if t < T1 else "montee" if t < T2 else "palier" if t < T3 else "descente" if t < T4 else "apres"

class Holt:
    """Lissage exponentiel double (niveau + tendance) : prevision a h pas de 1 s."""
    def __init__(self, a=0.5, b=0.3):
        self.a, self.b, self.level, self.trend = a, b, None, 0.0

    def update(self, x):
        if self.level is None:
            self.level = x
            return
        prev = self.level
        self.level = self.a * x + (1 - self.a) * (self.level + self.trend)
        self.trend = self.b * (self.level - prev) + (1 - self.b) * self.trend

    def forecast(self, h):
        return max(0.0, (self.level or 0.0) + h * self.trend)

def set_cell(mode):
    if mode == "statique":
        rates = {s["name"]: {"rate": s["rate_mbps"], "ceil": s["rate_mbps"]} for s in SL}
    else:
        rates = {s["name"]: {"rate": s["rate_mbps"], "ceil": CAP} for s in SL}
    return sc.post(AG["upf"] + "/cell", {"mode": "sliced", "capacity_mbps": CAP, "rates": rates})

def run(mode, out):
    os.makedirs(out, exist_ok=True)
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    time.sleep(2)
    set_cell(mode)
    ctrl = sc.Controller() if mode != "statique" else None
    holt = {s["name"]: Holt() for s in SL}
    keys = {}
    for n, (mbps, proto, par) in BASE.items():
        r = sc.post(AG["ran"] + "/traffic", {"slice": n, "mbps": mbps, "proto": proto, "duration": DUR + 3, "parallel": par})
        if n in RAMP:
            keys[n] = f'{r["ip"]}:{6000 + BY[n]["id"]}'
    time.sleep(3)
    f = open(os.path.join(out, "samples.csv"), "w", newline="")
    w = csv.writer(f)
    w.writerow(["t", "phase", "mode", "slice", "target_mbps", "offered_mbps", "input_mbps", "served_mbps", "rtt_ms",
                "rtt_p95_ms", "backlog_bytes", "alloc_rate"])
    t0 = time.time()
    while (t := time.time() - t0) < DUR:
        ts = time.time()
        for n, k in keys.items():
            sc.post(AG["upf"] + "/src/rate", {"key": k, "mbps": round(target(n, t), 2)})
        ran, upf, offered, p95 = sc.read_inputs()
        inp = dict(offered)
        for n in holt:
            holt[n].update(offered.get(n, 0.0))
            if mode == "predictif":
                inp[n] = max(offered.get(n, 0.0), holt[n].forecast(H))
            elif mode == "mobilite" and n in RAMP:
                inp[n] = max(offered.get(n, 0.0), target(n, t + H, ANN["shift_s"], ANN["amp"]))
        if ctrl:
            alloc, _ = ctrl.allocate(inp, p95)
            sc.post(AG["upf"] + "/alloc", alloc)
        for s in SL:
            n = s["name"]
            r, u = ran["slices"].get(n, {}), upf["slices"].get(n, {})
            w.writerow([round(t, 1), phase(t), mode, n, round(target(n, t), 2) if n in RAMP else BASE[n][0],
                        offered.get(n), round(inp.get(n, 0.0), 2), u.get("served_dl_mbps"), r.get("rtt_ms"),
                        r.get("rtt_p95_ms"), u.get("cell_backlog_bytes"), (u.get("alloc") or {}).get("rate")])
        f.flush()
        time.sleep(max(0.0, 1.0 - (time.time() - ts)))
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    f.close()
    summarize(out, mode)

def summarize(out, mode):
    rows = list(csv.DictReader(open(os.path.join(out, "samples.csv"))))
    fl = lambda x: float(x) if x not in ("", "None", None) else None
    res = {"mode": mode, "horizon_s": H, "rampe_s": T_UP, "annonce": ANN if mode == "mobilite" else None, "slices": {}}
    # fenetre d'evaluation : montee + palier + descente, decalee de 3 s (fenetre glissante de 5 s des sondes)
    win = [r for r in rows if T1 + 3 <= float(r["t"]) < T4 + 3]
    for s in SL:
        n = s["name"]
        rr = [r for r in win if r["slice"] == n]
        p95 = [fl(r["rtt_p95_ms"]) for r in rr if fl(r["rtt_p95_ms"]) is not None]
        avg = [fl(r["rtt_ms"]) for r in rr if fl(r["rtt_ms"]) is not None]
        srv = [fl(r["served_mbps"]) for r in rr if fl(r["served_mbps"]) is not None]
        res["slices"][n] = {"sla_ms": s["lat_sla_ms"], "n": len(p95),
                            "viol_pct": round(100 * sum(x > s["lat_sla_ms"] for x in p95) / len(p95), 1) if p95 else None,
                            "p95_med_ms": round(st.median(p95), 2) if p95 else None,
                            "p95_max_ms": round(max(p95), 1) if p95 else None,
                            "rtt_moy_ms": round(st.mean(avg), 2) if avg else None,
                            "servi_moy_mbps": round(st.mean(srv), 2) if srv else None}
    res["slices_sans_violation"] = sum(1 for v in res["slices"].values() if v["viol_pct"] == 0)
    json.dump(res, open(os.path.join(out, "summary.json"), "w"), indent=1)
    print(mode, "| slices sans violation :", res["slices_sans_violation"], "/ 8 |",
          " ".join(f'{n}:{v["viol_pct"]}%/{v["p95_max_ms"]}ms' for n, v in res["slices"].items() if n in ("V2X", "XR", "eMBB")))

def analyse(d):
    runs = {}
    for f in sorted(glob.glob(os.path.join(d, "*_r*/summary.json"))):
        m, r = os.path.basename(os.path.dirname(f)).rsplit("_r", 1)
        runs.setdefault(m, {})[int(r)] = json.load(open(f))
    modes = [m for m in ("statique", "reactif", "predictif", "mobilite") if m in runs]
    L = [f"# AT19 v2 : synthese {os.path.basename(d.rstrip('/'))}", "",
         "Fenetre : montee + palier + descente du convoi (+3 s). Valeurs : moyenne (chaque execution).", "",
         "| Slice (SLA) | " + " | ".join(f"{m} : % s hors SLA / p95 max ms / servi Mbit/s" for m in modes) + " |",
         "|---|" + "---|" * len(modes)]
    fmt = lambda a, d=1: "/".join(f"{x:.{d}f}" for x in a)
    for s in SL:
        n = s["name"]
        cells = []
        for m in modes:
            v = [runs[m][r]["slices"][n] for r in sorted(runs[m])]
            vi, mx, sv = [x["viol_pct"] for x in v], [x["p95_max_ms"] for x in v], [x["servi_moy_mbps"] for x in v]
            cells.append(f"{st.mean(vi):.1f} ({fmt(vi, 0)}) / {st.mean(mx):.1f} ({fmt(mx)}) / {st.mean(sv):.1f}")
        L.append(f"| {n} ({s['lat_sla_ms']} ms) | " + " | ".join(cells) + " |")
    L.append("")
    L.append("Slices sans aucune seconde hors SLA, par execution : " + " ; ".join(
        f"{m} = " + "/".join(str(runs[m][r]["slices_sans_violation"]) for r in sorted(runs[m])) for m in modes))
    txt = "\n".join(L) + "\n"
    open(os.path.join(d, "synthese.md"), "w").write(txt)
    print(txt)

if __name__ == "__main__":
    if sys.argv[1] == "analyse":
        analyse(sys.argv[2])
    elif sys.argv[1] in ("reactif", "predictif", "mobilite", "statique"):
        run(sys.argv[1], sys.argv[2])
    else:
        print(__doc__)
