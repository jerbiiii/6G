#!/usr/bin/env python3
"""AT20 v3 : fidelite du jumeau sur une periode (CSV twin3) : MAPE RTT du modele (toutes secondes / regime etabli)
et de l'estimation d'etat, par mode de cellule. Usage : fidelite_campagne.py <csv> <debut ISO UTC> <fin ISO UTC>"""
import csv, sys, statistics as st, collections, calendar, time
f, a, b = sys.argv[1], sys.argv[2], sys.argv[3]
iso = lambda s: calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))
t0, t1 = iso(a), iso(b)
rows = [r for r in csv.DictReader(open(f)) if t0 <= float(r["ts"]) <= t1 and r["rtt"] not in ("", "None")]
g = collections.defaultdict(lambda: {"all": [], "steady": [], "now": [], "abs_ms": []})
for r in rows:
    m, p = float(r["rtt"]), float(r["pred_rtt"])
    if m <= 0:
        continue
    for k in (r["mode"], "TOTAL"):
        e = abs(p - m) / m * 100
        g[k]["all"].append(e)
        g[k]["abs_ms"].append(abs(p - m))
        if r["steady"] == "1":
            g[k]["steady"].append(e)
        if r["now_rtt"] not in ("", "None"):
            g[k]["now"].append(abs(float(r["now_rtt"]) - m) / m * 100)
med = lambda v: f"{st.median(v):.1f}" if v else "-"
mean = lambda v: f"{st.mean(v):.1f}" if v else "-"
print(f"periode {a} -> {b} : {len(rows)} echantillons (slice x seconde)")
print("| Mode | n | MAPE modele (toutes s) moy / med | MAPE modele (etabli) moy / med (n) | erreur abs med (ms) | MAPE estimation d'etat moy / med |")
print("|---|---|---|---|---|---|")
for k in sorted(g, key=lambda x: (x == "TOTAL", x)):
    v = g[k]
    print(f"| {k} | {len(v['all'])} | {mean(v['all'])} / {med(v['all'])} | {mean(v['steady'])} / {med(v['steady'])} ({len(v['steady'])}) | "
          f"{med(v['abs_ms'])} | {mean(v['now'])} / {med(v['now'])} |")
