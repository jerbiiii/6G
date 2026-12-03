#!/usr/bin/env python3
"""AT6-bis : gestionnaire de slices 6G (role SMO / NSMF simplifie) execute sur la VM principale.
Lit la telemetrie reelle (agents RAN et UPF), calcule une allocation de la cellule emulee et l'applique a l'UPF.

Politique "dynamic" (boucle 1 s) :
  1. demande_i = EWMA du debit offert descendant de la slice (compteur de sa tun sur l'UPF) x 1,15 ;
  2. si le RTT p95 mesure de la slice depasse son SLA, la demande est majoree (x1,5 cumulatif, plafond x4) ;
  3. remplissage par priorite : chaque slice recoit d'abord min(demande, garantie catalogue), puis la capacite
     restante est donnee aux demandes non servies par ordre de priorite (prio 1 = la plus haute) ;
  4. rate HTB = allocation (garantie effective), ceil = capacite (travail conserve : emprunt possible).
Utilisable comme module (allocate) ou en boucle : slice_controller.py run [--dry]
"""
import json, os, sys, time, urllib.request, yaml

CAT = yaml.safe_load(open(os.environ.get("SLICES", "/etc/6g/slices.yaml")))
SL = CAT["slices"]
CAP = float(CAT["capacity_mbps"])
AG = yaml.safe_load(open(os.environ.get("AGENTS", "/etc/6g/agents.yaml")))

def get(url, timeout=2):
    return json.loads(urllib.request.urlopen(url, timeout=timeout).read())

def post(url, obj, timeout=5):
    req = urllib.request.Request(url, data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())

class Controller:
    def __init__(self, alpha=0.5, headroom=1.15, floor=0.3):
        self.alpha, self.headroom, self.floor = alpha, headroom, floor
        self.ewma = {s["name"]: 0.0 for s in SL}
        self.boost = {s["name"]: 1.0 for s in SL}

    def allocate(self, offered, p95):
        need = {}
        for s in SL:
            n = s["name"]
            self.ewma[n] = self.alpha * offered.get(n, 0.0) + (1 - self.alpha) * self.ewma[n]
            lat = p95.get(n)
            # boost borne a x1,3 (besoin <= ~1,5 x debit offert) : au-dela, un flux a debit constant n'en profite pas
            # et la slice boostee prive les autres (constat campagne e, 03/12/2026)
            if lat is not None and lat > s["lat_sla_ms"]:
                self.boost[n] = min(1.3, self.boost[n] * 1.15)
            else:
                self.boost[n] = max(1.0, self.boost[n] * 0.95)
            need[n] = max(0.5, self.ewma[n] * self.headroom * self.boost[n])
        # 1) plancher garanti a toutes les slices (30 % de la garantie catalogue) : aucune famine ;
        # 2) puis remplissage STRICT par priorite jusqu'au besoin. Avant : la garantie catalogue entiere (somme = 100 %
        #    de la cellule) etait donnee d'abord, si bien qu'eMBB (prio 6) gardait 25 Mbit/s pendant que XR (prio 5) saturait.
        alloc = {s["name"]: min(need[s["name"]], self.floor * float(s["rate_mbps"])) for s in SL}
        rest = CAP - sum(alloc.values())
        for s in sorted(SL, key=lambda x: x["prio"]):
            n = s["name"]
            extra = min(max(0.0, need[n] - alloc[n]), max(0.0, rest))
            alloc[n] += extra
            rest -= extra
        if rest > 0:   # capacite libre : repartie au prorata des garanties (reste empruntable via ceil)
            tot = sum(float(s["rate_mbps"]) for s in SL)
            for s in SL:
                alloc[s["name"]] += rest * float(s["rate_mbps"]) / tot
        return {n: {"rate": round(max(0.2, a), 2), "ceil": CAP} for n, a in alloc.items()}, need

def read_inputs():
    ran = get(AG["ran"] + "/state")
    upf = get(AG["upf"] + "/state")
    offered = {n: d.get("offered_dl_mbps", 0.0) or 0.0 for n, d in upf["slices"].items()}
    p95 = {n: d.get("rtt_p95_ms") for n, d in ran["slices"].items()}
    return ran, upf, offered, p95

def run(dry=False, period=1.0):
    c = Controller()
    while True:
        t0 = time.time()
        try:
            _, _, offered, p95 = read_inputs()
            alloc, need = c.allocate(offered, p95)
            if not dry:
                post(AG["upf"] + "/alloc", alloc)
            print(json.dumps({"t": round(t0, 1), "alloc": {k: v["rate"] for k, v in alloc.items()}}), flush=True)
        except Exception as e:
            print("erreur:", e, file=sys.stderr, flush=True)
        time.sleep(max(0.0, period - (time.time() - t0)))

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        run(dry="--dry" in sys.argv)
    else:
        print(__doc__)
