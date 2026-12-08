#!/usr/bin/env python3
"""AT13 v2 : campagne sur la plateforme reelle (a lancer sur 6g). Scenario identique a AT26 v2 (nominal -> crise -> retour, 30 s).
Deux modes, meme cellule de depart (sliced, rates et ceil = catalogue, isolation stricte) :
  statique : aucune boucle de controle ;
  ric      : l'xApp du Near-RT RIC (k3s) pilote les allocations via E2 (noeud E2 -> agent UPF).
Le RIC est joint par son NodePort ; son adresse est passee en argument (pas d'IP en dur).
Usage : run_at13.py <statique|ric> <dossier> <url_ric>   |   run_at13.py analyse <campagne>"""
import csv, glob, json, os, statistics as st, sys, time
sys.path.insert(0, os.path.expanduser("~/6G/at6bis")); sys.path.insert(0, os.path.expanduser("~/6G/at26v2"))
import slice_controller as sc
from mapek import PHASES, PH

AG, SL, CAP = sc.AG, sc.SL, sc.CAP

def run(mode, out, ric):
    os.makedirs(out, exist_ok=True)
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"}); sc.post(ric + "/xapp/stop", {}); time.sleep(2)
    sc.post(AG["upf"] + "/cell", {"mode": "sliced", "capacity_mbps": CAP,
                                   "rates": {s["name"]: {"rate": s["rate_mbps"], "ceil": s["rate_mbps"]} for s in SL}})
    time.sleep(3)
    if mode == "ric":
        sc.post(ric + "/xapp/start", {})
    f = open(os.path.join(out, "samples.csv"), "w", newline=""); w = csv.writer(f)
    w.writerow(["t", "phase", "slice", "offered_mbps", "rtt_p95_ms", "alloc_rate"])
    t0 = time.time()
    for pname, load in PHASES:
        for n, (mbps, proto, par) in load.items():
            sc.post(AG["ran"] + "/traffic", {"slice": n, "mbps": mbps, "proto": proto, "duration": PH + 1, "parallel": par})
        t_end = time.time() + PH
        while time.time() < t_end:
            ts = time.time(); ran, upf, offered, p95 = sc.read_inputs()
            for s in SL:
                n = s["name"]
                w.writerow([round(ts - t0, 1), pname, n, offered.get(n), p95.get(n), (upf["slices"].get(n, {}).get("alloc") or {}).get("rate")])
            f.flush(); time.sleep(max(0.0, 1.0 - (time.time() - ts)))
    sc.post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    log = sc.get(ric + "/xapp/log", timeout=5) if mode == "ric" else []
    sc.post(ric + "/xapp/stop", {}); f.close()
    json.dump(log, open(os.path.join(out, "xapp_log.json"), "w"), indent=1)
    rows = list(csv.DictReader(open(os.path.join(out, "samples.csv"))))
    fl = lambda x: float(x) if x not in ("", "None", None) else None
    res = {"mode": mode, "phases": {}}
    for pname, _ in PHASES:
        ok, d = 0, {}
        for s in SL:
            n = s["name"]
            p = [fl(r["rtt_p95_ms"]) for r in rows if r["slice"] == n and r["phase"] == pname and fl(r["rtt_p95_ms"]) is not None][5:]
            med = st.median(p) if p else None; ok += med is not None and med <= s["lat_sla_ms"]
            d[n] = {"p95_med_ms": round(med, 2) if med is not None else None,
                    "viol_pct": round(100 * sum(x > s["lat_sla_ms"] for x in p) / len(p), 1) if p else None}
        res["phases"][pname] = {"sla_tenus": ok, "slices": d}
    if mode == "ric":
        cyc = [r["cycle_ms"] for r in log if "cycle_ms" in r]
        res["xapp"] = {"cycles": len(cyc), "cycle_ms_med": round(st.median(cyc), 1) if cyc else None, "cycle_ms_max": max(cyc) if cyc else None,
                       "e2_control": sum(r.get("action") == "e2_control" for r in log), "erreurs": sum("erreur" in r for r in log)}
    json.dump(res, open(os.path.join(out, "summary.json"), "w"), indent=1)
    print(mode, "| SLA tenus nominal/crise/retour :", "/".join(str(res["phases"][p]["sla_tenus"]) for p, _ in PHASES), "|", json.dumps(res.get("xapp", {})), flush=True)

def analyse(c):
    runs = {}
    for p in sorted(glob.glob(os.path.join(c, "*_r*/summary.json"))):
        m, r = os.path.basename(os.path.dirname(p)).split("_r"); runs.setdefault(m, {})[r] = json.load(open(p))
    L = ["| Phase | " + " | ".join(f"{m} : SLA tenus /8 (par execution)" for m in runs) + " |", "|---|" + "---|" * len(runs)]
    for p, _ in PHASES:
        L.append(f"| {p} | " + " | ".join("/".join(str(runs[m][r]["phases"][p]["sla_tenus"]) for r in sorted(runs[m])) for m in runs) + " |")
    L += ["", "| Slice (SLA), crise | " + " | ".join(f"{m} : p95 median ms" for m in runs) + " |", "|---|" + "---|" * len(runs)]
    for s in SL:
        n = s["name"]
        L.append(f"| {n} ({s['lat_sla_ms']} ms) | " + " | ".join(" / ".join(str(runs[m][r]["phases"]["crise"]["slices"][n]["p95_med_ms"]) for r in sorted(runs[m])) for m in runs) + " |")
    if "ric" in runs:
        L += ["", "xApp : " + " ; ".join(f"r{r} {json.dumps(runs['ric'][r]['xapp'])}" for r in sorted(runs["ric"]))]
    open(os.path.join(c, "synthese.md"), "w").write("\n".join(L) + "\n"); print("\n".join(L))

if __name__ == "__main__":
    if sys.argv[1] == "analyse":
        analyse(sys.argv[2])
    else:
        run(sys.argv[1], sys.argv[2], sys.argv[3])
