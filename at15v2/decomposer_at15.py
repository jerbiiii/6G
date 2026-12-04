#!/usr/bin/env python3
"""AT15 v2 : decompose chaque transition (at15.json + at15.log + nr-ue.log) en
detection de la perte de lien radio (RLF) / re-selection de cellule / Service Request -> Service Accept.
Les horodatages de nr-ue.log sont en UTC (horloge des VM).  Usage : decomposer_at15.py <dossier> [<dossier> ...]"""
import datetime as dt, json, os, re, sys

EV = ("Radio link failure detected", "Selected cell plmn", "Sending Service Request", "Service Accept received")
L = ["| Execution | T | Sens | Detection RLF (s) | Re-selection (s) | Service Request -> Accept (ms) | Interruption ping (s) | IP conservee |",
     "|---|---|---|---|---|---|---|---|"]
for d in sys.argv[1:]:
    res = json.load(open(os.path.join(d, "at15.json")))
    cuts = [float(l.split()[0]) for l in open(os.path.join(d, "at15.log")) if " coupure RLS " in l]
    ev = []
    for l in open(os.path.join(d, "nr-ue.log")):
        m = re.match(r"\[(\S+ \S+)\] .*?(" + "|".join(EV) + ")", l)
        if m:
            t = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=dt.timezone.utc).timestamp()
            ev.append((t, m.group(2)))
    first = lambda name, after: next((t for t, e in ev if e == name and after is not None and t >= after), None)
    for tr, c in zip(res["transitions"], cuts):
        rlf = first(EV[0], c)
        sel = first(EV[1], rlf)
        sr = first(EV[2], sel)
        acc = first(EV[3], sr)
        f = lambda x, fmt: format(x, fmt) if x is not None else "?"
        L.append(f"| {os.path.basename(d.rstrip('/'))} | T{tr['k']} | {tr['de']}->{tr['vers']} | "
                 f"{f(rlf - c if rlf else None, '.2f')} | {f(sel - rlf if sel and rlf else None, '.2f')} | "
                 f"{f((acc - sr) * 1000 if acc and sr else None, '.0f')} | {f(tr['interruption_ping_s'], '.3f')} | "
                 f"{tr['adresse_avant'] == tr['adresse_apres']} |")
print("\n".join(L))
