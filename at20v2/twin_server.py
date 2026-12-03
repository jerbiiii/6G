#!/usr/bin/env python3
"""AT20 v2 : jumeau numerique TEMPS REEL du reseau 6G (8 slices) - serveur (VM principale, port 8090).

1. Synchronisation : toutes les secondes, lecture des agents reels (RAN : RTT/pertes par slice sur le chemin
   UE->UPF, flux ; UPF : debit offert/servi, file, rejets par slice, CPU ; CP : sessions par S-NSSAI depuis
   les metriques Prometheus du SMF, gNB, enregistrements). Historique 15 min en memoire + CSV journalier.
2. Modele (la "physique" du jumeau) : cellule emulee = HTB sur N3 (voir agent_upf.py) ; par slice,
   repartition du service (fifo partagee ou HTB rate/ceil/prio), file M/M/1 bornee par le tampon, pertes en
   saturation, flux TCP elastiques qui remplissent leur tampon. Calibration EN LIGNE : RTT de base par slice
   (EWMA a vide) et facteur de file k_i (EWMA du rapport attente mesuree / attente predite).
3. Fidelite : a chaque seconde le jumeau predit les KPI a partir des entrees mesurees (nowcast) et compare
   a la mesure ; MAPE glissant sur 60 s, affiche en direct.
4. What-if : prediction d'un scenario (charges, mode, capacite, allocations) AVANT application ; option
   "appliquer" = configuration reelle de l'UPF + trafic reel depuis les UE, puis comparaison prevu/mesure
   enregistree (data/validations.csv).
API : GET / (tableau de bord) | GET /stream (SSE 1 Hz) | GET /api/state | GET /api/history?s=300
      POST /api/whatif {..} | POST /api/apply {.., "duration": 30} | GET /api/validations | GET /api/scenarios
"""
import csv, json, math, os, queue, statistics, threading, time, urllib.request, yaml, copy
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
os.makedirs(DATA, exist_ok=True)
CAT = yaml.safe_load(open(os.environ.get("SLICES", "/etc/6g/slices.yaml")))
AG = yaml.safe_load(open(os.environ.get("AGENTS", "/etc/6g/agents.yaml")))
SL = CAT["slices"]
NAMES = [s["name"] for s in SL]
BY = {s["name"]: s for s in SL}
PORT = int(os.environ.get("PORT", "8090"))
PKT_TCP = 1350.0   # o/paquet TCP dans la file N3 (mesure : backlog 83748 o / 62 paquets, tc -s class, 03/12/2026)
PKT_UDP = 1286.0   # o/paquet UDP trafgen : 1200 + 28 (UDP/IP interne) + 44 (GTP-U ext./UDP/IP) + 14 (Ethernet)
PKT_BYTES = PKT_TCP
WIRE_OH = PKT_UDP / 1228.0   # rapport octets sur le fil / octets IP internes (UDP trafgen : 1286 / 1228 = 1,047)
BUF_FIFO, BUF_SLICE = 1000, 300   # tampons configures par agent_upf.py (pfifo)
RAN_CAP = 187.0               # capacite mesuree du simulateur radio seul (TCP, 03/12/2026, capacite_base.txt)


def get(url, t=2.0):
    return json.loads(urllib.request.urlopen(url, timeout=t).read())

def post(url, obj, t=6.0):
    r = urllib.request.Request(url, data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=t).read())

# ------------------------------------------------------------------ modele
WIN = 5            # s : fenetre des sondes RTT de l'agent RAN (moyenne glissante 5 s) -> meme fenetre cote jumeau
TICK_S = 0.002     # s : periode d'emission par rafales du generateur (trafgen.py) -> file residuelle meme a rho < 1

class TwinModel:
    """Modele fluide de la cellule HTB (tampons pfifo par slice) :
      - partage du debit : HTB rate/ceil + emprunt par priorite (waterfill) ;
      - attente par slice : (a) trafic UDP a debit constant emis par rafales : file D/D/1 avec rafales + terme M/D/1 ;
        (b) slice saturee en UDP : tampon plein -> attente = tampon / debit, pertes = 1 - m/lambda ;
        (c) TCP elastique sature : la fenetre remplit une fraction k_tcp du tampon (fraction CALIBREE, depend du mode
            car les pertes du simulateur radio limitent la fenetre) ;
      - RTT = base (chemin a vide, calibre a vide) + k * attente (k calibre en regime etabli)."""
    def __init__(self):
        self.base = {n: 0.75 for n in NAMES}       # RTT de base reseau a vide (charge totale < 3 Mbit/s)
        self.base_load = {n: 0.75 for n in NAMES}  # RTT de base reseau charge (mesure : plus BAS qu a vide, ~0,45 ms)
        self.k = {n: 1.0 for n in NAMES}
        # valeurs initiales = remplissage du tampon par TCP mesure apres correctif UPF (campagnes e/f) ; ensuite calibration en ligne
        self.k_tcp = {"fifo": 0.95, "sliced": 1.0}   # mesure : 103/108 ms (fifo), 131,7/129,6 et 217/220 ms (eMBB slice)

    @staticmethod
    def share(loads, cell, tcp=None):
        """Debit maximal disponible m_i pour chaque slice et debit servi s_i (Mbit/s)."""
        mode, C = cell.get("mode", "none"), float(cell.get("capacity_mbps") or RAN_CAP)
        if mode != "none":
            C = C / WIRE_OH                                   # HTB compte les octets sur le fil : capacite en debit utile
        if mode in ("none", "fifo"):
            C = RAN_CAP if mode == "none" else C
            tot = sum(loads.values())
            f = 1.0 if tot <= C else C / tot
            served = {n: loads[n] * f for n in NAMES}
            el = [n for n in NAMES if (tcp or {}).get(n) and loads[n] > 0.5]
            udp = sum(loads[n] for n in NAMES if n not in el)
            if mode == "fifo" and el and udp < C:
                # file commune a perte en queue : les flux UDP a debit constant gardent leur debit, TCP prend le reste
                served = {n: loads[n] for n in NAMES if n not in el}
                tl = sum(loads[n] for n in el)
                served.update({n: min(loads[n], (C - udp) * loads[n] / tl) for n in el})
            return {n: C for n in NAMES}, served, C, tot
        rates = cell.get("rates") or {}
        g = {n: float(rates.get(n, {}).get("rate", BY[n]["rate_mbps"])) / WIRE_OH for n in NAMES}
        c = {n: float(rates.get(n, {}).get("ceil", C * WIRE_OH)) / WIRE_OH for n in NAMES}

        def waterfill(dem):
            s = {n: min(dem[n], g[n]) for n in NAMES}
            rest = C - sum(s.values())
            for p in sorted({BY[n]["prio"] for n in NAMES}):
                grp = [n for n in NAMES if BY[n]["prio"] == p]
                while rest > 1e-6:
                    want = {n: min(dem[n], c[n]) - s[n] for n in grp if min(dem[n], c[n]) - s[n] > 1e-6}
                    if not want:
                        break
                    w = sum(g[n] for n in want) or 1.0
                    give = {n: min(want[n], rest * g[n] / w) for n in want}
                    for n, v in give.items():
                        s[n] += v
                    rest -= sum(give.values())
                    if sum(give.values()) < 1e-6:
                        break
            return s
        served = waterfill(loads)
        avail = {}
        for n in NAMES:
            d = dict(loads)
            d[n] = c[n]
            avail[n] = max(0.05, waterfill(d)[n])
        return avail, served, C, sum(loads.values())

    def queue(self, loads, cell, tcp):
        """Attente brute (ms, avant facteur k) et regime de chaque slice."""
        tcp = tcp or {}
        mode = cell.get("mode", "none")
        avail, served, C, tot = self.share(loads, cell, tcp)
        out = {}
        tcp_any = any(tcp.get(x) and loads[x] > 0.5 for x in NAMES)
        for n in NAMES:
            if mode == "none":
                loss = max(0.0, 1 - RAN_CAP / tot) * 100 if tot > RAN_CAP else 0.0
                out[n] = (0.0, loss, "libre", avail[n], served[n], 0.0)
                continue
            lam, m = (tot, C) if mode == "fifo" else (loads[n], avail[n])
            buf = BUF_FIFO if mode == "fifo" else BUF_SLICE
            pkt = PKT_TCP if ((mode == "fifo" and tcp_any) or (mode != "fifo" and tcp.get(n))) else PKT_UDP
            tpk = pkt * 8 / (m * WIRE_OH * 1e6) * 1000.0        # ms pour servir un paquet (octets fil) au debit m (utile)
            rho = lam / m if m > 0 else 9.9
            elastic = (tcp_any and tot >= 0.9 * C) if mode == "fifo" else (tcp.get(n) and loads[n] >= 0.8 * m and loads[n] > 0.5)
            if elastic:
                wq, loss, reg = self.k_tcp[mode] * buf * tpk, 0.0, "tcp_sature"
            elif rho < 0.98:
                burst = lam * TICK_S / (2.0 * m) * 1000.0           # demi-rafale de 2 ms a ecouler
                wq, loss, reg = min(buf * tpk, burst + rho / (2 * (1 - rho)) * tpk), 0.0, "stable"
            else:
                wq, loss, reg = buf * tpk, max(0.0, (1 - m / lam) * 100) if lam > 0 else 0.0, "udp_sature"
            out[n] = (wq, loss, reg, m, served[n], rho)
        return out

    def b(self, n, loads):
        return self.base_load[n] if sum(loads.values()) >= 3.0 else self.base[n]

    def predict(self, loads, cell, tcp=None, calibrated=True):
        q = self.queue(loads, cell, tcp)
        out = {}
        for n in NAMES:
            wq, loss, reg, m, sv, rho = q[n]
            k = self.k[n] if calibrated and reg == "stable" else 1.0
            lat = (self.b(n, loads) if calibrated else 0.75) + k * wq
            out[n] = {"pred_rtt_ms": round(lat, 3), "pred_served_mbps": round(sv, 3), "pred_loss_pct": round(loss, 2),
                      "avail_mbps": round(m, 2), "rho": round(min(rho, 9.99), 3), "regime": reg, "wq_raw_ms": round(wq, 3),
                      "sla_ms": BY[n]["lat_sla_ms"], "sla_ok": lat <= BY[n]["lat_sla_ms"]}
        return out

    def calibrate(self, window, measured):
        """Calibration en ligne sur une fenetre de WIN secondes (la meme que la sonde) et seulement en regime etabli :
        meme mode, memes regimes et charges stables (+-15 %) sur toute la fenetre."""
        if len(window) < WIN:
            return False
        modes = {w["cell"].get("mode") for w in window}
        if len(modes) != 1:
            return False
        mode = modes.pop()
        tot = [sum(w["loads"].values()) for w in window]
        if max(tot) - min(tot) > 0.15 * max(1.0, max(tot)) + 0.5:
            return False
        if max(tot) < 3.0:                                   # reseau a vide : RTT de base
            for n in NAMES:
                m = measured.get(n, {}).get("rtt_ms")
                if m:
                    self.base[n] = 0.8 * self.base[n] + 0.2 * m
            return True
        for n in NAMES:
            m = measured.get(n, {}).get("rtt_ms")
            regs = {w["pred"][n]["regime"] for w in window}
            if not m or len(regs) != 1:
                continue
            reg = regs.pop()
            wq = statistics.mean(w["pred"][n]["wq_raw_ms"] for w in window)
            bl = self.base_load[n]
            if reg == "stable" and wq < 0.5:             # file negligeable : le RTT mesure est la base « reseau charge »
                # borne : sans file, le RTT charge ne peut depasser nettement la base a vide (evite d apprendre une transition)
                self.base_load[n] = 0.8 * bl + 0.2 * max(0.05, min(m - self.k[n] * wq, 1.5 * self.base[n]))
            elif reg == "stable":
                self.k[n] = 0.85 * self.k[n] + 0.15 * max(0.1, min(5.0, (m - bl) / wq))
            elif reg == "tcp_sature" and mode in self.k_tcp and wq > 0.2:
                frac = self.k_tcp[mode] * max(0.02, (m - bl)) / wq
                self.k_tcp[mode] = 0.9 * self.k_tcp[mode] + 0.1 * max(0.01, min(1.0, frac))
        return True

    def nowcast(self, window, n):
        """Estimation d'etat (pas une prediction) : RTT = base + backlog mesure / debit de service (loi de Little),
        moyennee sur la fenetre de la sonde."""
        v = []
        for w in window:
            u = w["upf"].get(n, {})
            mode = w["cell"].get("mode")
            bb = u.get("cell_backlog_bytes")
            sr = (u.get("served_dl_mbps") if mode == "sliced" else w.get("cell_served_mbps"))
            if mode == "none":
                v.append(0.0)
            elif bb is not None and sr and sr > 0.05:
                v.append(bb * 8 / (sr * 1e6) * 1000.0)
            elif bb == 0:
                v.append(0.0)
        return round(self.b(n, window[-1]["loads"]) + statistics.mean(v), 3) if v else None

# ------------------------------------------------------------------ synchronisation
MODEL = TwinModel()
CALIB_FILE = os.path.join(DATA, "calib.json")     # calibration persistante (un jumeau ne doit pas oublier au redemarrage)
if os.path.exists(CALIB_FILE):
    try:
        _c = json.load(open(CALIB_FILE))
        for _k in ("base", "base_load", "k", "k_tcp"):
            getattr(MODEL, _k).update(_c.get(_k, {}))
    except Exception as _e:
        print("calibration non relue :", _e)

def save_calib():
    tmp = CALIB_FILE + ".tmp"
    json.dump({"ts": time.time(), "base": MODEL.base, "base_load": MODEL.base_load, "k": MODEL.k, "k_tcp": MODEL.k_tcp}, open(tmp, "w"))
    os.replace(tmp, CALIB_FILE)
WINDOW = deque(maxlen=WIN)
HIST = deque(maxlen=900)
LOCK = threading.Lock()
SUBS = []
CUR = {}
APPLY = {"running": False}

def snapshot():
    ran = get(AG["ran"] + "/state")
    upf = get(AG["upf"] + "/state")
    try:
        cp = get(AG["cp"] + "/state")
    except Exception as e:
        cp = {"error": str(e)}
    try:
        cell = get(AG["upf"] + "/cell")
    except Exception:
        cell = {"mode": "none"}
    return ran, upf, cp, cell

def sync_loop():
    prev_pred = None
    day = None
    fcsv = w = None
    while True:
        t0 = time.time()
        try:
            ran, upf, cp, cell = snapshot()
            loads = {n: float(upf["slices"].get(n, {}).get("offered_dl_mbps") or 0.0) for n in NAMES}
            tcp = {n: (ran["flows"].get(n, {}).get("running") and ran["flows"][n].get("proto") == "tcp") for n in NAMES}
            meas = {}
            for n in NAMES:
                r, u = ran["slices"].get(n, {}), upf["slices"].get(n, {})
                fl = ran["flows"].get(n, {})
                meas[n] = {"rtt_ms": r.get("rtt_ms"), "rtt_p95_ms": r.get("rtt_p95_ms"), "loss_pct": r.get("loss_pct"),
                           "jitter_ms": r.get("jitter_ms"), "offered_mbps": loads[n],
                           "served_mbps": u.get("served_dl_mbps") if cell.get("mode") == "sliced" else loads[n],
                           "rx_ue_mbps": fl.get("mbps_now") if fl.get("running") else 0.0,
                           "sessions": (cp.get("sessions_per_slice") or {}).get(n, r.get("sessions")),
                           "backlog": u.get("cell_backlog_pkts"), "drop_pps": u.get("cell_drop_pps"),
                           "alloc": u.get("alloc")}
            inst = MODEL.predict(loads, cell, tcp)
            WINDOW.append({"cell": cell, "loads": loads, "pred": inst, "upf": upf["slices"],
                           "cell_served_mbps": upf.get("cell_served_mbps")})
            win5 = list(WINDOW)
            # prediction comparee a la sonde : moyenne des predictions sur la MEME fenetre de 5 s que la sonde RTT
            pred = {}
            for n in NAMES:
                pred[n] = dict(inst[n])
                pred[n]["pred_rtt_ms"] = round(statistics.mean(w["pred"][n]["pred_rtt_ms"] for w in win5), 3)
                pred[n]["now_rtt_ms"] = MODEL.nowcast(win5, n)
                meas[n]["backlog_bytes"] = upf["slices"].get(n, {}).get("cell_backlog_bytes")
            # fidelite : calculee AVANT calibration sur cette seconde ; « etabli » = fenetre sans changement de regime
            steady = (len(win5) == WIN and len({w["cell"].get("mode") for w in win5}) == 1
                      and all(len({w["pred"][n]["regime"] for w in win5}) == 1 for n in NAMES)
                      and max(sum(w["loads"].values()) for w in win5) - min(sum(w["loads"].values()) for w in win5)
                      <= 0.15 * max(1.0, max(sum(w["loads"].values()) for w in win5)) + 0.5)
            err, err_now = {}, {}
            for n in NAMES:
                m = meas[n]["rtt_ms"]
                if m:
                    err[n] = abs(pred[n]["pred_rtt_ms"] - m) / m * 100
                    if pred[n]["now_rtt_ms"] is not None:
                        err_now[n] = abs(pred[n]["now_rtt_ms"] - m) / m * 100
            if MODEL.calibrate(win5, meas) and int(t0) % 30 == 0:
                save_calib()
            rec = {"ts": t0, "cell": {k: cell.get(k) for k in ("mode", "capacity_mbps")}, "meas": meas, "pred": pred, "err": err,
                   "err_now": err_now, "steady": steady,
                   "infra": {"gnb_up": ran.get("gnb_up"), "ue_ifaces": ran.get("ue_ifaces"), "cpu_ran": ran.get("cpu_pct"),
                             "cpu_upf": upf.get("cpu_pct"), "mem_upf": upf.get("mem_used_mb"), "cpu_cp": cp.get("cpu_pct"),
                             "gnb_amf": cp.get("gnb"), "ues_active": cp.get("ues_active"), "pfcp_sessions": cp.get("pfcp_sessions"),
                             "services": cp.get("services"), "cell_served_mbps": upf.get("cell_served_mbps")},
                   "flows": {n: {k: f.get(k) for k in ("proto", "target_mbps", "mbps_now", "running")} for n, f in ran["flows"].items()},
                   "calib": {"base": {n: round(v, 3) for n, v in MODEL.base.items()}, "base_load": {n: round(v, 3) for n, v in MODEL.base_load.items()}, "k": {n: round(v, 3) for n, v in MODEL.k.items()},
                             "k_tcp": {m: round(v, 3) for m, v in MODEL.k_tcp.items()}},
                   "apply": {k: v for k, v in APPLY.items() if k in ("running", "name", "t_end")}, "sync": "OK"}
            with LOCK:
                HIST.append(rec)
                win = [h for h in HIST if h["ts"] > t0 - 60]
            def mape(key, only_steady=False):
                f = {}
                for n in NAMES:
                    e = [h[key][n] for h in win if n in h.get(key, {}) and (h.get("steady") or not only_steady)]
                    f[n] = round(statistics.mean(e), 1) if e else None
                v = [x for x in f.values() if x is not None]
                return f, (round(statistics.mean(v), 1) if v else None)
            rec["fidelity_mape_60s"], rec["fidelity_global"] = mape("err")
            rec["fidelity_steady_mape_60s"], rec["fidelity_steady_global"] = mape("err", True)
            rec["nowcast_mape_60s"], rec["nowcast_global"] = mape("err_now")
            CUR.clear()
            CUR.update(rec)
            d = time.strftime("%Y%m%d")
            if d != day:
                day = d
                path = os.path.join(DATA, f"twin3_{d}.csv")      # v3 : colonnes now_rtt et steady ajoutees
                new = not os.path.exists(path)
                fcsv = open(path, "a", newline="")
                w = csv.writer(fcsv)
                if new:
                    w.writerow(["ts", "mode", "capacity", "slice", "offered", "served", "rx_ue", "rtt", "rtt_p95", "loss",
                                "pred_rtt", "pred_served", "pred_loss", "err_rtt_pct", "sessions", "cpu_ran", "cpu_upf",
                                "now_rtt", "steady", "regime", "backlog_bytes"])
            for n in NAMES:
                m, p = meas[n], pred[n]
                w.writerow([round(t0, 1), cell.get("mode"), cell.get("capacity_mbps"), n, m["offered_mbps"], m["served_mbps"],
                            m["rx_ue_mbps"], m["rtt_ms"], m["rtt_p95_ms"], m["loss_pct"], p["pred_rtt_ms"], p["pred_served_mbps"],
                            p["pred_loss_pct"], round(err.get(n, float("nan")), 1), m["sessions"], ran.get("cpu_pct"), upf.get("cpu_pct"),
                            p["now_rtt_ms"], int(steady), p["regime"], m["backlog_bytes"]])
            fcsv.flush()
        except Exception as e:
            rec = {"ts": t0, "sync": f"ERREUR {e}"}
            CUR.clear()
            CUR.update(rec)
        msg = "data: " + json.dumps(CUR) + "\n\n"
        for q in list(SUBS):
            try:
                q.put_nowait(msg)
            except queue.Full:
                pass
        time.sleep(max(0.05, 1.0 - (time.time() - t0)))

# ------------------------------------------------------------------ what-if et validation
def scenario_inputs(sc):
    """Complete un scenario partiel avec l'etat courant mesure."""
    cur_loads = {n: (CUR.get("meas", {}).get(n, {}).get("offered_mbps") or 0.0) for n in NAMES}
    loads = {n: float(sc.get("loads", {}).get(n, cur_loads[n])) for n in NAMES}
    proto = {n: sc.get("proto", {}).get(n, "tcp" if n == "eMBB" else "udp") for n in NAMES}
    cell = {"mode": sc.get("mode", CUR.get("cell", {}).get("mode") or "none"),
            "capacity_mbps": float(sc.get("capacity_mbps") or CAT["capacity_mbps"])}
    if cell["mode"] == "sliced":
        st = sc.get("rates") or "catalog"
        if st == "static":
            cell["rates"] = {n: {"rate": BY[n]["rate_mbps"], "ceil": BY[n]["rate_mbps"]} for n in NAMES}
        elif isinstance(st, dict):
            cell["rates"] = st
        else:
            cell["rates"] = {n: {"rate": BY[n]["rate_mbps"], "ceil": cell["capacity_mbps"]} for n in NAMES}
    return loads, proto, cell

def whatif(sc):
    loads, proto, cell = scenario_inputs(sc)
    pred = MODEL.predict(loads, cell, {n: proto[n] == "tcp" for n in NAMES})
    viol = [n for n in NAMES if not pred[n]["sla_ok"] and loads[n] > 0]
    return {"inputs": {"loads": loads, "proto": proto, "cell": cell}, "pred": pred, "sla_violations": viol,
            "calib": CUR.get("calib")}

def apply_and_validate(sc):
    if APPLY["running"]:
        raise RuntimeError("une validation est deja en cours")
    dur = int(sc.get("duration", 30))
    wi = whatif(sc)
    loads, proto, cell = wi["inputs"]["loads"], wi["inputs"]["proto"], wi["inputs"]["cell"]
    APPLY.update({"running": True, "name": sc.get("name", "manuel"), "t_end": time.time() + dur})

    def worker():
        try:
            post(AG["upf"] + "/cell", {"mode": cell["mode"], "capacity_mbps": cell["capacity_mbps"], "rates": cell.get("rates")})
            post(AG["ran"] + "/traffic/stop", {"slice": "all"})
            for n in NAMES:
                if loads[n] > 0.05:
                    par = 4 if proto[n] == "tcp" and loads[n] > 80 else 1
                    post(AG["ran"] + "/traffic", {"slice": n, "mbps": loads[n], "proto": proto[n], "duration": dur + 2, "parallel": par})
            t_start = time.time()
            time.sleep(dur)
            post(AG["ran"] + "/traffic/stop", {"slice": "all"})
            with LOCK:
                win = [h for h in HIST if t_start + 8 <= h["ts"] <= t_start + dur and "meas" in h]
            res = {}
            for n in NAMES:
                rt = [h["meas"][n]["rtt_ms"] for h in win if h["meas"][n]["rtt_ms"]]
                sv = [h["meas"][n]["served_mbps"] for h in win if h["meas"][n]["served_mbps"] is not None]
                mr, ms = (statistics.mean(rt) if rt else None), (statistics.mean(sv) if sv else None)
                p = wi["pred"][n]
                res[n] = {"pred_rtt_ms": p["pred_rtt_ms"], "meas_rtt_ms": round(mr, 3) if mr else None,
                          "err_rtt_pct": round(abs(p["pred_rtt_ms"] - mr) / mr * 100, 1) if mr else None,
                          "pred_served_mbps": p["pred_served_mbps"], "meas_served_mbps": round(ms, 2) if ms is not None else None,
                          "err_served_pct": round(abs(p["pred_served_mbps"] - ms) / ms * 100, 1) if ms and ms > 0.5 else None,
                          "pred_sla_ok": p["sla_ok"], "meas_sla_ok": (mr <= BY[n]["lat_sla_ms"]) if mr else None}
            er = [v["err_rtt_pct"] for v in res.values() if v["err_rtt_pct"] is not None]
            es = [v["err_served_pct"] for v in res.values() if v["err_served_pct"] is not None]
            agree = [v["pred_sla_ok"] == v["meas_sla_ok"] for v in res.values() if v["meas_sla_ok"] is not None]
            out = {"name": APPLY["name"], "ts": t_start, "duration": dur, "cell": cell, "loads": loads, "proto": proto,
                   "per_slice": res, "mape_rtt_pct": round(statistics.mean(er), 1) if er else None,
                   "mape_served_pct": round(statistics.mean(es), 1) if es else None,
                   "sla_decision_agreement_pct": round(100 * sum(agree) / len(agree), 1) if agree else None}
            with open(os.path.join(DATA, "validations.jsonl"), "a") as f:
                f.write(json.dumps(out) + "\n")
            APPLY["last"] = out
        except Exception as e:
            APPLY["last"] = {"error": str(e)}
        finally:
            APPLY["running"] = False
    threading.Thread(target=worker, daemon=True).start()
    return {"started": True, "prediction": wi}

SCENARIOS = [
    {"name": "S1 rafale eMBB sans slicing (fifo)", "mode": "fifo",
     "loads": {"eMBB": 200, "XR": 15, "HDLLC": 10, "V2X": 4, "URLLC": 2, "ISAC": 3, "HMTC": 3, "mMTC": 0.5}},
    {"name": "S2 rafale eMBB, slicing statique", "mode": "sliced", "rates": "static",
     "loads": {"eMBB": 200, "XR": 15, "HDLLC": 10, "V2X": 4, "URLLC": 2, "ISAC": 3, "HMTC": 3, "mMTC": 0.5}},
    {"name": "S3 accident V2X (V2X 20 Mbit/s), slicing statique", "mode": "sliced", "rates": "static",
     "loads": {"eMBB": 60, "XR": 15, "HDLLC": 10, "V2X": 20, "URLLC": 2, "ISAC": 3, "HMTC": 3, "mMTC": 0.5}},
    {"name": "S4 accident V2X, HTB avec emprunt (ceil = capacite)", "mode": "sliced", "rates": "catalog",
     "loads": {"eMBB": 60, "XR": 15, "HDLLC": 10, "V2X": 20, "URLLC": 2, "ISAC": 3, "HMTC": 3, "mMTC": 0.5}},
    {"name": "S5 degradation de cellule 100 -> 50 Mbit/s", "mode": "sliced", "rates": "catalog", "capacity_mbps": 50,
     "loads": {"eMBB": 60, "XR": 15, "HDLLC": 10, "V2X": 4, "URLLC": 2, "ISAC": 3, "HMTC": 3, "mMTC": 0.5}},
]

# ------------------------------------------------------------------ HTTP
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/dashboard"):
            b = open(os.path.join(HERE, "dashboard.html"), "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if p == "/stream":
            q = queue.Queue(maxsize=5)
            SUBS.append(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                while True:
                    self.wfile.write(q.get().encode())
                    self.wfile.flush()
            except Exception:
                pass
            finally:
                SUBS.remove(q)
            return
        if p == "/api/state":
            return self._json(200, CUR)
        if p == "/api/catalog":
            return self._json(200, CAT)
        if p == "/api/history":
            s = 300
            if "s=" in self.path:
                s = int(self.path.split("s=")[1].split("&")[0])
            with LOCK:
                h = [x for x in HIST if x["ts"] > time.time() - s]
            return self._json(200, h)
        if p == "/api/scenarios":
            return self._json(200, SCENARIOS)
        if p == "/api/validations":
            path = os.path.join(DATA, "validations.jsonl")
            v = [json.loads(l) for l in open(path)] if os.path.exists(path) else []
            return self._json(200, {"running": APPLY["running"], "last": APPLY.get("last"), "all": v[-50:]})
        self._json(404, {"error": "inconnu"})

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/api/whatif":
                return self._json(200, whatif(body))
            if self.path == "/api/apply":
                return self._json(200, apply_and_validate(body))
            self._json(404, {"error": "inconnu"})
        except Exception as e:
            self._json(400, {"error": str(e)})

if __name__ == "__main__":
    threading.Thread(target=sync_loop, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    srv.serve_forever()
