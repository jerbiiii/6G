#!/usr/bin/env python3
"""AT28 v2 : demonstration finale, integre TOUS les ateliers sur une seule ligne de temps (plateforme reelle).
Orchestrateur (VM 6g). Les actions locales a vmran (sonde V2X AT16, liaison satellite AT17, mobilite AT15) sont
faites par vmran_actions.py, lance avec la meme heure de depart T0.
  0-20 s    nominal, 8 slices (AT6-bis)                       | cerveau : boucle MAPE-K + jumeau (AT26, AT20)
  20-45 s   un convoi arrive, annonce par le predicteur (AT18) -> ressources preparees (AT19)
  45-100 s  crise eMBB 200 Mbit/s (+ HDLLC, ISAC) : plan par glouton marginal (AT22) verifie par le jumeau
  75-100 s  incident : test de charge montante mMTC 12 Mbit/s -> capteur (AT27) -> limiteur automatique
  100-125 s liaison satellite LEO sur le transport N3 de vmran (AT17, vmran_actions)
  126-170 s mobilite d'une UE de test entre les 2 gNB reels (AT15, vmran_actions)
Modes : integre (tout le systeme 6G) | base (reference « 5G » : slicing statique, ni prediction, ni jumeau,
        ni mitigation automatique ; memes evenements).
Usage : demo_finale.py <dossier> <integre|base> <T0_epoch>"""
import json, os, statistics as st, sys, time, urllib.parse, urllib.request
for p in ("~/6G/at6bis", "~/6G/at20v2", "~/6G/at22v2", "~/6G/at26v2", "~/6G/at18v2"):
    sys.path.insert(0, os.path.expanduser(p))
import slice_controller as sc
import qubo_slices as qs
import predicteur as pr
import mapek as mk

OUT, MODE, T0 = sys.argv[1], sys.argv[2], float(sys.argv[3])
os.makedirs(OUT, exist_ok=True)
AG, SL, CAP = sc.AG, sc.SL, sc.CAP
NAMES = [s["name"] for s in SL]
BY = {s["name"]: s for s in SL}
TWIN = "http://127.0.0.1:8090"
SEC = "http://%s:9101" % urllib.parse.urlparse(AG["upf"]).hostname   # capteur AT27 sur la VM de l'UPF
END = 180
NOMINAL = {"eMBB": 60, "XR": 15, "HDLLC": 10, "V2X": 4, "URLLC": 2, "ISAC": 3, "HMTC": 3, "mMTC": 0.5}
CRISE = {"eMBB": 200, "HDLLC": 15, "ISAC": 8}
CONVOI = pr.convoi(int(os.environ.get("SEED", "1")), t_min=22, t_max=34)
PAR_VEH = 0.8
PHASES = [(0, "1_nominal"), (20, "2_convoi"), (45, "3_crise"), (75, "4_incident_securite"), (100, "5_satellite_LEO"),
          (125, "6_mobilite"), (170, "7_retour")]
LOG = open(os.path.join(OUT, "timeline.jsonl"), "w")
EVENTS = []

def get(u, t=3):
    return json.loads(urllib.request.urlopen(u, timeout=t).read())

def post(u, o, t=8):
    r = urllib.request.Request(u, data=json.dumps(o).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=t).read())

def now():
    return time.time() - T0

def phase(t):
    return [p for s, p in PHASES if t >= s][-1]

def event(kind, **kw):
    e = {"t": round(now(), 2), "type": kind, **kw}
    EVENTS.append(e)
    print(json.dumps(e), flush=True)

def udp_loads(t):
    n = pr.charge_reelle(CONVOI, t)
    L = dict(NOMINAL)
    L["V2X"] += PAR_VEH * n
    L["XR"] += PAR_VEH * n
    if 45 <= t < 100:
        L.update({k: v for k, v in CRISE.items() if k != "eMBB"})
    return L, n

def main():
    print("mode", MODE, "T0", T0, flush=True)
    post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    ceil = (lambda s: s["rate_mbps"]) if MODE == "base" else (lambda s: CAP)
    post(AG["upf"] + "/cell", {"mode": "sliced", "capacity_mbps": CAP,
                                "rates": {s["name"]: {"rate": s["rate_mbps"], "ceil": ceil(s)} for s in SL}})
    brain = mk.MapeK() if MODE == "integre" else None
    while now() < 0:
        time.sleep(0.05)
    keys = {}
    for n, v in NOMINAL.items():
        proto = "tcp" if n == "eMBB" else "udp"
        r = post(AG["ran"] + "/traffic", {"slice": n, "mbps": v, "proto": proto, "duration": END + 2, "parallel": 2 if proto == "tcp" else 1})
        if proto == "udp":
            keys[n] = f'{r["ip"]}:{6000 + BY[n]["id"]}'
    event("debut", mode=MODE)
    st_ = {"crise": False, "fin_crise": False, "incident": False, "mitig": None, "since": None, "last_brain": -9,
           "exact_check": False}
    while (t := now()) < END:
        ts = time.time()
        L, nveh = udp_loads(t)
        for n, k in keys.items():
            post(AG["upf"] + "/src/rate", {"key": k, "mbps": round(L[n], 2)})
        if t >= 45 and not st_["crise"]:
            st_["crise"] = True
            post(AG["ran"] + "/traffic", {"slice": "eMBB", "mbps": 200, "proto": "tcp", "duration": 100 - 45 + 1, "parallel": 4})
            event("crise_debut", eMBB_mbps=200)
        if t >= 100 and not st_["fin_crise"]:
            st_["fin_crise"] = True
            post(AG["ran"] + "/traffic", {"slice": "eMBB", "mbps": 60, "proto": "tcp", "duration": END - 100 + 1, "parallel": 2})
            event("crise_fin")
        if t >= 75 and not st_["incident"]:
            st_["incident"], st_["since"] = True, time.time()
            post(AG["ran"] + "/traffic", {"slice": "mMTC", "mbps": 12, "proto": "udp", "direction": "ul", "duration": 25})
            event("incident_debut", slice="mMTC", direction="montant", mbps=12)
        if st_["incident"] and st_["mitig"] is None and t < 100:
            try:
                al = [a for a in get(SEC + f"/alerts?since={st_['since']}") if a["type"] == "slice_flood" and a["src"] == "mMTC"]
                if al:
                    event("alerte_securite", detection_s=round(al[0]["ts"] - st_["since"], 2), alerte=al[0])
                    if MODE == "integre":
                        post(SEC + "/mitigate", {"action": "slice_policer", "slice": "mMTC", "mbps": 2})
                        event("mitigation", limiteur_mbps=2, apres_s=round(time.time() - st_["since"], 2))
                    st_["mitig"] = True
            except Exception as e:
                event("erreur_capteur", erreur=str(e))
        if t >= 100 and st_["mitig"] is True and MODE == "integre":
            post(SEC + "/mitigate", {"action": "slice_policer", "slice": "mMTC", "enable": False})
            st_["mitig"] = "retire"
            event("mitigation_retiree")
        dec = None
        if brain and ts - st_["last_brain"] >= 2.0:
            st_["last_brain"] = ts
            try:
                # trajectoires du predicteur definies pour t = 0..60 s (convoi entierement passe a 34 s)
                ann = pr.charge_annoncee(CONVOI, min(int(t), len(CONVOI[0]["pos"]) - 1), 3)
                extra = {"V2X": NOMINAL["V2X"] + PAR_VEH * ann, "XR": NOMINAL["XR"] + PAR_VEH * ann}
                dec = brain.step(t, extra)
                if st_["crise"] and not st_["exact_check"] and dec.get("plan"):
                    st_["exact_check"] = True
                    prob = qs.load_inputs(dec["demande"], capacity=CAP, utility_fn=brain.utility)
                    ex, _ = qs.exact(prob)
                    gm, _ = qs.greedy_marginal(prob)
                    event("verification_qubo", utilite_exact=ex["utility"], utilite_glouton=gm["utility"],
                          ratio=round(gm["utility"] / ex["utility"], 4))
            except Exception as e:
                dec = {"erreur": str(e)}
        ran, upf = get(AG["ran"] + "/state"), get(AG["upf"] + "/state")
        try:
            tw = get(TWIN + "/api/state")
        except Exception:
            tw = {}
        rec = {"t": round(t, 2), "phase": phase(t), "vehicules_B": nveh, "slices": {}}
        for n in NAMES:
            r, u = ran["slices"].get(n, {}), upf["slices"].get(n, {})
            rec["slices"][n] = {"rtt": r.get("rtt_ms"), "p95": r.get("rtt_p95_ms"), "offered": u.get("offered_dl_mbps"),
                                "served": u.get("served_dl_mbps"), "ul": u.get("ul_mbps"),
                                "alloc": (u.get("alloc") or {}).get("rate"),
                                "pred": (tw.get("pred") or {}).get(n, {}).get("pred_rtt_ms")}
        rec["sessions"] = sum((tw.get("meas") or {}).get(n, {}).get("sessions") or 0 for n in NAMES) if tw else None
        rec["jumeau"] = {"fidelite_60s": tw.get("fidelity_mape_60s"), "regime_etabli": tw.get("steady")}
        if dec:
            rec["decision"] = dec
        LOG.write(json.dumps(rec) + "\n")
        LOG.flush()
        time.sleep(max(0.0, 1.0 - (time.time() - ts)))
    post(AG["ran"] + "/traffic/stop", {"slice": "all"})
    post(SEC + "/mitigate", {"action": "slice_policer", "slice": "mMTC", "enable": False})
    event("fin")
    LOG.close()
    json.dump(EVENTS, open(os.path.join(OUT, "evenements.json"), "w"), indent=1)
    resume()

def resume():
    recs = [json.loads(l) for l in open(os.path.join(OUT, "timeline.jsonl"))]
    res = {"mode": MODE, "phases": {}}
    for _, p in PHASES:
        rr = [r for r in recs if r["phase"] == p][3:]
        ok, sl = 0, {}
        for n in NAMES:
            v = [r["slices"][n]["p95"] for r in rr if r["slices"][n]["p95"] is not None]
            med = st.median(v) if v else None
            ok += med is not None and med <= BY[n]["lat_sla_ms"]
            sl[n] = {"p95_med_ms": round(med, 2) if med is not None else None,
                     "hors_sla_pct": round(100 * sum(x > BY[n]["lat_sla_ms"] for x in v) / len(v), 1) if v else None}
        res["phases"][p] = {"sla_tenus": ok, "slices": sl, "n": len(rr)}
    dec = [r["decision"] for r in recs if "decision" in r and "cycle_ms" in r["decision"]]
    if dec:
        res["mapek"] = {"cycles": len(dec), "cycle_ms_med": round(st.median(d["cycle_ms"] for d in dec), 1),
                        "actions": sum(d["action"] == "appliquee" for d in dec),
                        "rejets_jumeau": sum(d["action"] == "rejetee par le jumeau" for d in dec)}
    json.dump(res, open(os.path.join(OUT, "resume.json"), "w"), indent=1)
    print(MODE, " ".join(f"{p}={v['sla_tenus']}/8" for p, v in res["phases"].items()), json.dumps(res.get("mapek", {})), flush=True)

if __name__ == "__main__":
    main()
