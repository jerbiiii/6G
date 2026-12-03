#!/usr/bin/env python3
"""AT6-bis : synthese d'une campagne (summary.json de chaque <mode>_r<i>) -> tableau markdown + json.
Usage : analyse_campagne.py <dossier_campagne>
Pour chaque mode et chaque slice, phase « crise » : p95 RTT median, % de secondes hors SLA, debit recu UE,
avec la valeur de CHAQUE execution (pas seulement la moyenne)."""
import glob, json, os, statistics as st, sys

D = sys.argv[1]
runs = {}
for f in sorted(glob.glob(os.path.join(D, "*_r*/summary.json"))):
    mode, r = os.path.basename(os.path.dirname(f)).rsplit("_r", 1)
    runs.setdefault(mode, {})[int(r)] = json.load(open(f))
modes = [m for m in ("fifo", "static", "dynamic") if m in runs]
BYSLA = {n: v["nominal"]["sla_ms"] for n, v in next(iter(next(iter(runs.values())).values()))["slices"].items()}
names = list(next(iter(next(iter(runs.values())).values()))["slices"].keys())
out, res = [], {}
for ph in ("nominal", "crise", "retour"):
    out.append(f"\n### Phase {ph}\n")
    out.append("| Slice (SLA) | " + " | ".join(f"{m} : p95 ms / hors SLA % / recu Mbit/s" for m in modes) + " |")
    out.append("|---|" + "---|" * len(modes))
    sla_ok = {m: 0 for m in modes}
    sla_p95 = {m: 0 for m in modes}
    for n in names:
        cells = []
        for m in modes:
            v = [runs[m][r]["slices"][n][ph] for r in sorted(runs[m])]
            p95 = [x["rtt_p95_med_ms"] for x in v if x.get("rtt_p95_med_ms") is not None]
            vio = [x["sla_violation_pct"] for x in v if x.get("sla_violation_pct") is not None]
            rx = [x["rx_ue_mbps"] for x in v if x.get("rx_ue_mbps") is not None]
            res.setdefault(ph, {}).setdefault(n, {})[m] = {"p95_runs": p95, "viol_runs": vio, "rx_runs": rx}
            if p95 and st.mean(p95) <= BYSLA[n]:
                sla_p95[m] += 1
            if vio and st.mean(vio) < 5:
                sla_ok[m] += 1
            fmt = lambda a, d=1: "/".join(f"{x:.{d}f}" for x in a)
            cells.append(f"{st.mean(p95):.1f} ({fmt(p95)}) / {st.mean(vio):.0f} ({fmt(vio, 0)}) / {st.mean(rx):.1f}" if p95 else "-")
        sla = next(iter(next(iter(runs.values())).values()))["slices"][n][ph].get("sla_ms")
        out.append(f"| {n} ({sla} ms) | " + " | ".join(cells) + " |")
    out.append("\nSlices respectant leur SLA (< 5 % des secondes hors SLA, moyenne des executions) : "
               + ", ".join(f"{m} = {sla_ok[m]}/{len(names)}" for m in modes))
    out.append("Slices dont le p95 median (regime, moyenne des executions) respecte le SLA : "
               + ", ".join(f"{m} = {sla_p95[m]}/{len(names)}" for m in modes))
    res.setdefault("_sla_ok", {})[ph] = sla_ok
    res.setdefault("_sla_p95", {})[ph] = sla_p95
hdr = f"# Synthese campagne {os.path.basename(D.rstrip('/'))}\nExecutions : " + ", ".join(f"{m} x{len(runs[m])}" for m in modes)
txt = hdr + "\n" + "\n".join(out) + "\n\nFormat : moyenne (valeur de chaque execution).\n"
open(os.path.join(D, "synthese.md"), "w").write(txt)
json.dump(res, open(os.path.join(D, "synthese.json"), "w"), indent=1)
print(txt)
