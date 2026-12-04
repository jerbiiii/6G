#!/usr/bin/env python3
"""AT26 v2 : boucle fermee « AI-native » MAPE-K avec le jumeau numerique, MESUREE sur la plateforme reelle.
Toutes les 2 s :
  M (Monitor)  : etat mesure par le jumeau (GET /api/state : debit offert, RTT p95 par slice, allocation en place) ;
  A (Analyze)  : demande = EWMA du debit offert ; le jumeau predit les violations de SLA de l'allocation EN PLACE
                 (POST /api/whatif) ; on agit s'il prevoit ou mesure au moins une violation ;
  P (Plan)     : allocation par glouton a utilite marginale (AT22), utilite = modele calibre du jumeau ;
                 rate = allocation, ceil = capacite (emprunt) ;
  verification : le jumeau predit les violations du PLAN ; il n'est applique que s'il en prevoit moins
                 (ou autant avec une utilite superieure) : action « sure » ;
  E (Execute)  : POST /alloc a l'agent UPF ;
  K (Knowledge): calibration en ligne du jumeau (AT20), journal des decisions.
Modes compares sur le scenario AT6-bis (nominal -> crise -> retour, 30 s chacun) :
  statique | reactif (slice_controller AT6-bis v2, boucle 1 s) | mapek
Usage : mapek.py <statique|reactif|mapek> <dossier>  |  mapek.py analyse <campagne>"""
import csv, glob, json, os, statistics as st, sys, time, urllib.request
for p in ("~/6G/at6bis", "~/6G/at20v2", "~/6G/at22v2"):
    sys.path.insert(0, os.path.expanduser(p))
import slice_controller as sc
import qubo_slices as qs
import twin_server as tws

AG, SL, CAP = sc.AG, sc.SL, sc.CAP
NAMES = [s["name"] for s in SL]
BY = {s["name"]: s for s in SL}
TWIN = os.environ.get("TWIN", "http://127.0.0.1:8090")
PH = 30
PERIOD = 2.0
PHASES = [
    ("nominal", {"eMBB": (60, "tcp", 2), "XR": (15, "udp", 1), "HDLLC": (10, "udp", 1), "V2X": (4, "udp", 1),
                 "URLLC": (2, "udp", 1), "ISAC": (3, "udp", 1), "HMTC": (3, "udp", 1), "mMTC": (0.5, "udp", 1)}),
    ("crise", {"eMBB": (200, "tcp", 4), "XR": (30, "udp", 1), "HDLLC": (15, "udp", 1), "V2X": (20, "udp", 1),
               "URLLC": (2, "udp", 1), "ISAC": (8, "udp", 1), "HMTC": (3, "udp", 1), "mMTC": (0.5, "udp", 1)}),
]
PHASES.append(("retour", PHASES[0][1]))

def get(u, t=3):
    return json.loads(urllib.request.urlopen(u, timeout=t).read())

def post(u, o, t=8):
    r = urllib.request.Request(u, data=json.dumps(o).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=t).read())

class MapeK:
    def __init__(self):
        self.ewma = {}
        self.log = []

    def calibrer(self, calib):
        tws.MODEL.base.update(calib["base"]); tws.MODEL.k.update(calib["k"])
        tws.MODEL.k_tcp.update(calib["k_tcp"]); tws.MODEL.base_load.update(calib.get("base_load", {}))

    def utility(self, name, bw, d):
        loads = {n: 0.0 for n in NAMES}
        loads[name] = d
        c = {"mode": "sliced", "capacity_mbps": 1000.0,
             "rates": {n: {"rate": (bw if n == name else 1.0), "ceil": (bw if n == name else 1.0)} for n in NAMES}}
        p = tws.MODEL.predict(loads, c, {name: name == "eMBB"})[name]
        return 1.0 if p["sla_ok"] and bw >= d * 0.999 else 0.5 * min(1.0, bw / d)

    def step(self, t, extra=None):
        """extra : demande annoncee (ex. prediction de mobilite AT18), prise en compte par max()."""
        tim = {}
        t0 = time.time()
        s = get(TWIN + "/api/state")                                             # M
        meas, rates = s["meas"], (s.get("cell") or {}).get("rates") or {}
        tim["M_ms"] = (time.time() - t0) * 1000
        t1 = time.time()
        for n in NAMES:                                                          # A
            o = meas[n].get("offered_mbps") or 0.0
            self.ewma[n] = 0.5 * o + 0.5 * self.ewma.get(n, o)
        dem = {n: round(max(0.5, self.ewma[n] * 1.1, (extra or {}).get(n, 0.0) * 1.1), 2) for n in NAMES}
        cur = {n: {"rate": float(rates[n]["rate"]), "ceil": float(rates[n]["ceil"])} for n in NAMES if n in rates}
        wi_cur = post(TWIN + "/api/whatif", {"mode": "sliced", "rates": cur, "loads": dem})
        mes_viol = [n for n in NAMES if (meas[n].get("rtt_p95_ms") or 0) > BY[n]["lat_sla_ms"]]
        tim["A_ms"] = (time.time() - t1) * 1000
        rec = {"t": round(t, 1), "demande": dem, "pred_viol": wi_cur["sla_violations"], "mes_viol": mes_viol, "action": "aucune"}
        if wi_cur["sla_violations"] or mes_viol:
            t2 = time.time()                                                     # P
            self.calibrer(s["calib"])
            prob = qs.load_inputs(dem, capacity=CAP, utility_fn=self.utility)
            gm, _ = qs.greedy_marginal(prob)
            plan = {n: {"rate": float(gm["alloc_mbps"][n]), "ceil": CAP} for n in NAMES}
            wi_plan = post(TWIN + "/api/whatif", {"mode": "sliced", "rates": plan, "loads": dem})
            tim["P_ms"] = (time.time() - t2) * 1000
            ok = len(wi_plan["sla_violations"]) < len(wi_cur["sla_violations"]) or \
                 (len(wi_plan["sla_violations"]) == len(wi_cur["sla_violations"]) and mes_viol and plan != cur)
            rec.update({"plan": gm["alloc_mbps"], "plan_pred_viol": wi_plan["sla_violations"]})
            if ok:
                t3 = time.time()                                                 # E
                post(AG["upf"] + "/alloc", plan)
                tim["E_ms"] = (time.time() - t3) * 1000
                rec["action"] = "appliquee"
            else:
                rec["action"] = "rejetee par le jumeau"
        rec["temps_ms"] = {k: round(v, 1) for k, v in tim.items()}
        rec["cycle_ms"] = round((time.time() - t0) * 1000, 1)
        self.log.append(rec)
        return rec

def run(mode, out):
    os.makedirs(out, exist_ok=True)
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    time.sleep(2)
    ceil = (lambda s: s["rate_mbps"]) if mode == "statique" else (lambda s: CAP)
    sc.post(AG["upf"] + "/cell", {"mode": "sliced", "capacity_mbps": CAP,
                                   "rates": {s["name"]: {"rate": s["rate_mbps"], "ceil": ceil(s)} for s in SL}})
    ctrl = sc.Controller() if mode == "reactif" else None
    mk = MapeK() if mode == "mapek" else None
    time.sleep(3)
    f = open(os.path.join(out, "samples.csv"), "w", newline="")
    w = csv.writer(f)
    w.writerow(["t", "phase", "slice", "offered_mbps", "rtt_p95_ms", "alloc_rate"])
    t_start, last = time.time(), 0.0
    for pname, load in PHASES:
        for n, (mbps, proto, par) in load.items():
            sc.post(AG["ran"] + "/traffic", {"slice": n, "mbps": mbps, "proto": proto, "duration": PH + 1, "parallel": par})
        t_end = time.time() + PH
        while time.time() < t_end:
            ts = time.time()
            t = ts - t_start
            ran, upf, offered, p95 = sc.read_inputs()
            if ctrl:
                sc.post(AG["upf"] + "/alloc", ctrl.allocate(offered, p95)[0])
            if mk and ts - last >= PERIOD:
                last = ts
                try:
                    r = mk.step(t)
                    r["phase"] = pname
                except Exception as e:
                    mk.log.append({"t": round(t, 1), "erreur": str(e)})
            for s in SL:
                n = s["name"]
                w.writerow([round(t, 1), pname, n, offered.get(n), p95.get(n),
                            (upf["slices"].get(n, {}).get("alloc") or {}).get("rate")])
            f.flush()
            time.sleep(max(0.0, 1.0 - (time.time() - ts)))
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    f.close()
    if mk:
        json.dump(mk.log, open(os.path.join(out, "decisions.json"), "w"), indent=1)
    rows = list(csv.DictReader(open(os.path.join(out, "samples.csv"))))
    fl = lambda x: float(x) if x not in ("", "None", None) else None
    res = {"mode": mode, "phases": {}}
    for pname, _ in PHASES:
        ok, vio = 0, {}
        for s in SL:
            n = s["name"]
            p = [fl(r["rtt_p95_ms"]) for r in rows if r["slice"] == n and r["phase"] == pname and fl(r["rtt_p95_ms"]) is not None][5:]
            med = st.median(p) if p else None
            ok += med is not None and med <= s["lat_sla_ms"]
            vio[n] = {"p95_med_ms": round(med, 2) if med is not None else None,
                      "viol_pct": round(100 * sum(x > s["lat_sla_ms"] for x in p) / len(p), 1) if p else None}
        res["phases"][pname] = {"sla_tenus": ok, "slices": vio}
    if mk:
        cyc = [d["cycle_ms"] for d in mk.log if "cycle_ms" in d]
        res["mapek"] = {"cycles": len(cyc), "cycle_ms_med": round(st.median(cyc), 1) if cyc else None,
                        "cycle_ms_max": round(max(cyc), 1) if cyc else None,
                        "actions_appliquees": sum(1 for d in mk.log if d.get("action") == "appliquee"),
                        "plans_rejetes": sum(1 for d in mk.log if d.get("action") == "rejetee par le jumeau"),
                        "erreurs": sum(1 for d in mk.log if "erreur" in d)}
    json.dump(res, open(os.path.join(out, "summary.json"), "w"), indent=1)
    print(mode, "| SLA tenus nominal/crise/retour :", "/".join(str(res["phases"][p]["sla_tenus"]) for p, _ in PHASES),
          "|", json.dumps(res.get("mapek", {})), flush=True)

def analyse(d):
    runs = {}
    for f in sorted(glob.glob(os.path.join(d, "*_r*/summary.json"))):
        m, r = os.path.basename(os.path.dirname(f)).rsplit("_r", 1)
        runs.setdefault(m, {})[int(r)] = json.load(open(f))
    modes = [m for m in ("statique", "reactif", "mapek") if m in runs]
    L = ["| Phase | " + " | ".join(f"{m} : SLA tenus (par execution)" for m in modes) + " |", "|---|" + "---|" * len(modes)]
    for p, _ in PHASES:
        L.append(f"| {p} | " + " | ".join("/".join(str(runs[m][r]["phases"][p]["sla_tenus"]) for r in sorted(runs[m])) for m in modes) + " |")
    L += ["", "| Slice (SLA), crise | " + " | ".join(f"{m} : p95 median ms (par execution)" for m in modes) + " |", "|---|" + "---|" * len(modes)]
    for n in NAMES:
        L.append(f"| {n} ({BY[n]['lat_sla_ms']} ms) | " + " | ".join(" / ".join(str(runs[m][r]["phases"]["crise"]["slices"][n]["p95_med_ms"]) for r in sorted(runs[m])) for m in modes) + " |")
    if "mapek" in runs:
        L += ["", "MAPE-K par execution : " + " ; ".join(json.dumps(runs["mapek"][r]["mapek"]) for r in sorted(runs["mapek"]))]
    open(os.path.join(d, "synthese.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))

if __name__ == "__main__":
    if sys.argv[1] == "analyse":
        analyse(sys.argv[2])
    else:
        run(sys.argv[1], sys.argv[2])
