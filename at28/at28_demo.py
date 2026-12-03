#!/usr/bin/env python3
"""AT28 : demonstration integree de bout en bout sur la plateforme reelle (8 slices).
Enchaine, avec du trafic reel UE <-> UPF :
  A nominal (slicing statique, partition = catalogue)        -> mesure
  B crise (meme partition statique)                           -> mesure + prediction du jumeau (what-if)
  C decision : demande mesuree a l'UPF -> QUBO (utilite = modele calibre du jumeau) -> optimum exact
     (+ QAOA p=1 en option, --qaoa) -> application de l'allocation a la cellule (agent UPF)  -> mesure
  D incident : test de charge montante sur la slice mMTC -> alerte slice_flood du capteur AT27
     -> l'orchestrateur active automatiquement le limiteur de la slice -> mesure (autres slices)
  E retour a l'etat initial (flux arretes, limiteur retire, cellule libre)
Sorties : <dossier>/timeline.jsonl (1 ligne / s), resume.json, resume.md
Usage : at28_demo.py <dossier> [--phase 25] [--qaoa]"""
import json, os, statistics, sys, time, urllib.request
from urllib.parse import urlparse
import yaml

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
A = sys.argv[2:]
PH = int(A[A.index("--phase") + 1]) if "--phase" in A else 25
QAOA_ON = "--qaoa" in A
BORROW = "--emprunt" in A     # garanties = allocation QUBO, mais ceil = capacite (HTB conservateur de travail)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/6G/at22v2"))
sys.path.insert(0, os.path.expanduser("~/6G/at20v2"))
CAT = yaml.safe_load(open("/etc/6g/slices.yaml"))
AG = yaml.safe_load(open("/etc/6g/agents.yaml"))
SL = CAT["slices"]
NAMES = [s["name"] for s in SL]
BY = {s["name"]: s for s in SL}
CAP = float(CAT["capacity_mbps"])
SEC_UPF = f"http://{urlparse(AG['upf']).hostname}:9101"
TWIN = "http://127.0.0.1:8090"
NOMINAL = {"eMBB": (60, "tcp"), "XR": (15, "udp"), "HDLLC": (10, "udp"), "V2X": (4, "udp"), "URLLC": (2, "udp"),
           "ISAC": (3, "udp"), "HMTC": (3, "udp"), "mMTC": (0.5, "udp")}
CRISE = {"eMBB": (200, "tcp"), "XR": (30, "udp"), "HDLLC": (15, "udp"), "V2X": (20, "udp"), "URLLC": (2, "udp"),
         "ISAC": (8, "udp"), "HMTC": (3, "udp"), "mMTC": (0.5, "udp")}
LOG = open(os.path.join(OUT, "timeline.jsonl"), "w")
T0 = time.time()

def get(u, t=3):
    return json.loads(urllib.request.urlopen(u, timeout=t).read())

def post(u, o, t=8):
    r = urllib.request.Request(u, data=json.dumps(o).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=t).read())

def say(*a):
    print(f"[{time.time() - T0:6.1f} s]", *a, flush=True)

def event(kind, **kw):
    LOG.write(json.dumps({"t": round(time.time() - T0, 2), "event": kind, **kw}) + "\n")
    LOG.flush()

def sample(phase):
    ran, upf = get(AG["ran"] + "/state"), get(AG["upf"] + "/state")
    try:
        tw = get(TWIN + "/api/state")
    except Exception:
        tw = {}
    rec = {"t": round(time.time() - T0, 2), "phase": phase, "slices": {}}
    for n in NAMES:
        r, u = ran["slices"].get(n, {}), upf["slices"].get(n, {})
        f = ran["flows"].get(n, {})
        rec["slices"][n] = {"rtt": r.get("rtt_ms"), "p95": r.get("rtt_p95_ms"), "loss": r.get("loss_pct"),
                            "offered": u.get("offered_dl_mbps"), "ul": u.get("ul_mbps"),
                            "rx": f.get("mbps_now") if f.get("running") else 0.0,
                            "pred": (tw.get("pred") or {}).get(n, {}).get("pred_rtt_ms")}
    rec["twin"] = {"fid": tw.get("fidelity_global"), "fid_steady": tw.get("fidelity_steady_global"), "steady": tw.get("steady")}
    LOG.write(json.dumps(rec) + "\n")
    LOG.flush()
    return rec

def run_phase(name, secs, hook=None):
    say(f"phase {name} ({secs} s)")
    recs, end = [], time.time() + secs
    while time.time() < end:
        t = time.time()
        recs.append(sample(name))
        if hook:
            hook(recs[-1])
        time.sleep(max(0.05, 1.0 - (time.time() - t)))
    return recs

def kpi(recs, keep=15):
    """Par slice, sur les `keep` dernieres secondes : p95 median, RTT moyen, debit recu moyen, SLA."""
    w = recs[-keep:]
    out = {}
    for n in NAMES:
        p95 = [r["slices"][n]["p95"] for r in w if r["slices"][n]["p95"] is not None]
        rx = [r["slices"][n]["rx"] for r in w if r["slices"][n]["rx"] is not None]
        pm = statistics.median(p95) if p95 else None
        out[n] = {"p95_med_ms": round(pm, 2) if pm is not None else None, "rx_mbps": round(statistics.mean(rx), 2) if rx else None,
                  "sla_ms": BY[n]["lat_sla_ms"], "sla_ok": pm is not None and pm <= BY[n]["lat_sla_ms"]}
    out["_sla_ok"] = sum(1 for n in NAMES if out[n]["sla_ok"])
    return out

def start_traffic(loads, dur):
    post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    for n, (mbps, proto) in loads.items():
        post(AG["ran"] + "/traffic", {"slice": n, "mbps": mbps, "proto": proto, "duration": dur})
    event("traffic", loads={n: v[0] for n, v in loads.items()}, duration=dur)

def cell(rates, label):
    r = post(AG["upf"] + "/cell", {"mode": "sliced", "capacity_mbps": CAP, "rates": rates})
    event("cell", label=label, rates=rates)
    return r

def main():
    res = {"date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "phase_s": PH, "emprunt": BORROW}
    # ---- 0. etat de sante
    ran, cp = get(AG["ran"] + "/state"), get(AG["cp"] + "/state")
    tw = get(TWIN + "/api/state")
    sec = get(SEC_UPF + "/mitigation")
    res["health"] = {"gnb_up": ran["gnb_up"], "ue_ifaces": ran["ue_ifaces"],
                     "sessions": {n: ran["slices"][n]["sessions"] for n in NAMES},
                     "services_cp": cp.get("services"), "twin_sync": tw.get("sync"), "sec_active": sec.get("active")}
    say("sante :", json.dumps(res["health"])[:300])
    if not ran["gnb_up"] or any(v < 1 for v in res["health"]["sessions"].values()) or tw.get("sync") != "OK":
        raise SystemExit("plateforme incomplete : arret")
    static = {n: {"rate": BY[n]["rate_mbps"], "ceil": BY[n]["rate_mbps"]} for n in NAMES}
    cell(static, "statique (catalogue)")
    # ---- A nominal
    start_traffic(NOMINAL, PH + 2)
    time.sleep(2)
    res["A_nominal"] = kpi(run_phase("A_nominal", PH))
    # ---- B crise, partition statique
    dur_crise = 3 * PH + 60
    start_traffic(CRISE, dur_crise)
    recB = run_phase("B_crise_statique", PH)
    res["B_crise_statique"] = kpi(recB)
    # ---- C decision
    t_dec = time.time()
    dem = {}
    for n in NAMES:
        v = [r["slices"][n]["offered"] for r in recB[-10:] if r["slices"][n]["offered"] is not None]
        dem[n] = round(max(0.5, statistics.mean(v)) if v else CRISE[n][0], 2)
    # le debit TCP offert est borne par la partition statique : on prend la demande declaree de la slice (cible du flux)
    dem["eMBB"] = max(dem["eMBB"], CRISE["eMBB"][0])
    wi = post(TWIN + "/api/whatif", {"mode": "sliced", "rates": "static", "loads": dem})
    import qubo_slices as qs
    import twin_server as tws
    calib = get(TWIN + "/api/state")["calib"]
    tws.MODEL.base.update(calib["base"]); tws.MODEL.k.update(calib["k"]); tws.MODEL.k_tcp.update(calib["k_tcp"]); tws.MODEL.base_load.update(calib.get("base_load", {}))

    def utility(name, bw, d):
        loads = {n: 0.0 for n in NAMES}
        loads[name] = d
        c = {"mode": "sliced", "capacity_mbps": 1000.0,
             "rates": {n: {"rate": (bw if n == name else 1.0), "ceil": (bw if n == name else 1.0)} for n in NAMES}}
        p = tws.MODEL.predict(loads, c, {name: name == "eMBB"})[name]
        return 1.0 if p["sla_ok"] and bw >= d * 0.999 else 0.5 * min(1.0, bw / d)
    prob = qs.load_inputs(dem, capacity=CAP, utility_fn=utility)
    ex, _ = qs.exact(prob)
    gm, _ = qs.greedy_marginal(prob)
    dec = {"demand_mbps": dem, "twin_static_violations": wi["sla_violations"], "exact": ex, "greedy_marginal": gm}
    if QAOA_ON:
        import numpy as np
        from qaoa_sim import QAOA
        qb = qs.build_qubo(prob)
        q = QAOA(qs.energies_all(qb), qb["n"])
        r, dtq = q.optimize(1, starts=2, maxiter=60)
        pr, shots = q.sample(r.x, 1024)
        best = None
        for z in np.unique(shots):
            d = qs.decode(prob, [(int(z) >> j) & 1 for j in range(qb["n_x"])])
            if d["feasible"] and (best is None or d["utility"] > best["utility"]):
                best = d
        dec["qaoa_p1"] = {"best": best, "time_s": round(dtq, 1), "ratio": round(best["utility"] / ex["utility"], 4) if best else None}
    alloc = ex["alloc_mbps"]
    # partition stricte (rate = ceil = niveau choisi), coherente avec le modele d'utilite utilise par le QUBO
    rates = {n: {"rate": alloc[n], "ceil": (CAP if BORROW else alloc[n])} for n in NAMES}
    cell(rates, "optimisee (QUBO exact, utilite = jumeau)" + (" + emprunt" if BORROW else ""))
    dec["decision_s"] = round(time.time() - t_dec, 2)
    res["C_decision"] = dec
    say("decision :", json.dumps({k: v for k, v in dec.items() if k in ("demand_mbps", "twin_static_violations", "decision_s")}),
        "alloc", alloc)
    recC = run_phase("C_crise_optimisee", PH)
    res["C_crise_optimisee"] = kpi(recC)
    # ---- D incident de securite (test de charge montante, notre propre slice mMTC)
    since = time.time()
    post(AG["ran"] + "/traffic", {"slice": "mMTC", "mbps": 12, "proto": "udp", "direction": "ul", "duration": PH + 5})
    event("load_test_ul", slice="mMTC", mbps=12)
    st = {"alert_t": None, "mitig_t": None}

    def hook(rec):
        if st["mitig_t"] is None:
            al = [a for a in get(SEC_UPF + f"/alerts?since={since}") if a["type"] == "slice_flood" and a["src"] == "mMTC"]
            if al:
                st["alert_t"] = round(al[0]["ts"] - since, 2)
                post(SEC_UPF + "/mitigate", {"action": "slice_policer", "slice": "mMTC", "mbps": 2})
                st["mitig_t"] = round(time.time() - since, 2)
                event("mitigation", alert=al[0], policer_mbps=2)
                say(f"alerte slice_flood a +{st['alert_t']} s, limiteur actif a +{st['mitig_t']} s")
    recD = run_phase("D_incident", PH, hook)
    ul = [r["slices"]["mMTC"]["ul"] for r in recD if r["slices"]["mMTC"]["ul"] is not None]
    res["D_incident"] = dict(kpi(recD), detection_s=st["alert_t"], mitigation_s=st["mitig_t"],
                             mmtc_ul_series=ul, policer=get(SEC_UPF + "/mitigation")["counters"])
    # ---- E retour
    post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    post(SEC_UPF + "/mitigate", {"action": "slice_policer", "slice": "mMTC", "enable": False})
    post(AG["upf"] + "/cell", {"mode": "none"})
    event("reset")
    json.dump(res, open(os.path.join(OUT, "resume.json"), "w"), indent=1)
    L = [f"# AT28 demonstration integree {res['date']} (phase C : {'garanties QUBO + emprunt ceil=C' if BORROW else 'partition stricte rate=ceil'})", "",
         "| Slice (SLA ms) | A nominal p95 | B crise statique p95 | C crise optimisee p95 | D incident p95 |", "|---|---|---|---|---|"]
    for n in NAMES:
        c = [res[p][n] for p in ("A_nominal", "B_crise_statique", "C_crise_optimisee", "D_incident")]
        L.append(f"| {n} ({BY[n]['lat_sla_ms']}) | " + " | ".join(f"{x['p95_med_ms']} {'OK' if x['sla_ok'] else 'KO'} ({x['rx_mbps']} Mb/s)" for x in c) + " |")
    L.append(f"| **SLA tenus** | {res['A_nominal']['_sla_ok']}/8 | {res['B_crise_statique']['_sla_ok']}/8 | "
             f"{res['C_crise_optimisee']['_sla_ok']}/8 | {res['D_incident']['_sla_ok']}/8 |")
    L += ["", f"Decision : demande {dec['demand_mbps']} ; violations predites par le jumeau en statique : {dec['twin_static_violations']}",
          f"Allocation (exact) : {alloc} ; utilite exact={ex['utility']} glouton marginal={gm['utility']} ; temps de decision {dec['decision_s']} s",
          f"QAOA p=1 : {dec.get('qaoa_p1')}" if QAOA_ON else "QAOA : non lance",
          f"Incident : detection +{st['alert_t']} s, limiteur +{st['mitig_t']} s, compteurs {res['D_incident']['policer']}"]
    open(os.path.join(OUT, "resume.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))

if __name__ == "__main__":
    try:
        main()
    finally:
        try:
            post(AG["ran"] + "/traffic/stop", {"slice": "all"})
            post(SEC_UPF + "/mitigate", {"action": "slice_policer", "slice": "mMTC", "enable": False})
            post(AG["upf"] + "/cell", {"mode": "none"})
        except Exception as e:
            print("nettoyage :", e)
