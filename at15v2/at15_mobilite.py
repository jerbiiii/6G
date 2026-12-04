#!/usr/bin/env python3
"""AT15 v2 : mobilite entre deux gNB REELS, mesuree (a executer en root sur vmran).
UERANSIM v3.3.0 n'implemente pas le handover N2/Xn (nr-cli n'a aucune commande de handover). On emule donc une
PERTE DE COUVERTURE : le lien radio simule (RLS, UDP 4997) entre l'UE de test et son gNB servant est coupe par nft ;
l'UE doit detecter la perte, re-selectionner l'autre gNB de sa gnbSearchList et retrouver sa session.
Mesures par transition : delai de changement de cellule, interruption du plan usager (ping 100 Hz UE -> passerelle UPF,
ecart entre la derniere reponse avant et la premiere apres), adresse IP conservee ou non, etat final.
Usage : sudo at15_mobilite.py <dossier> <nb_transitions> <nci_gnbB>=<ip_gnbB>
  gNB A = gNB local (nci et linkIp lus dans ~ubuntu/UERANSIM/config/gnb-6g.yaml)."""
import json, os, re, subprocess, sys, time, yaml

OUT, N = sys.argv[1], int(sys.argv[2])
os.makedirs(OUT, exist_ok=True)
U = os.path.expanduser("~ubuntu/UERANSIM")
CFG = f"{U}/config/at15/ue-mob.yaml"
SUPI = yaml.safe_load(open(CFG))["supi"]
ga = yaml.safe_load(open(f"{U}/config/gnb-6g.yaml"))
nb, ipb = sys.argv[3].split("=")
CELLS = {int(str(ga["nci"]), 16): ga["linkIp"], int(nb, 16): ipb}
LOG = open(os.path.join(OUT, "at15.log"), "w")

def log(*a):
    m = f"{time.time():.3f} " + " ".join(map(str, a))
    print(m, file=LOG, flush=True)
    print(m, flush=True)

def sh(cmd, check=False):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"{cmd}: {r.stderr.strip()}")
    return r.stdout

def cli(c):
    return sh(f"{U}/build/nr-cli {SUPI} -e {c}")

def serving():
    """(nci de la cellule servante ou None, cm-state, adresse PDU ou None)"""
    st = cli("status")
    cm = re.search(r"cm-state: (\S+)", st)
    cur = re.search(r"current-cell: (\d+)", st)
    nci = None
    if cur and cur.group(1) != "0":
        cov = cli("coverage")
        for blk in re.split(r"\n(?=\[\d+\]:)", cov):
            if blk.startswith(f"[{cur.group(1)}]:"):
                m = re.search(r"nr-cell-id: ([0-9a-fA-F]+)", blk)
                nci = int(m.group(1), 16) if m else None
    ad = re.search(r"address: (\d+\.\d+\.\d+\.\d+)", cli("ps-list"))   # pas "null" avant la session
    return nci, (cm.group(1) if cm else None), (ad.group(1) if ad else None)

def rls_port(pid):
    for l in sh("ss -uanpH").splitlines():
        if f"pid={pid}," in l and not l.split()[3].startswith("127."):   # socket RLS (la socket CLI est sur 127.0.0.1)
            return int(l.split()[3].rsplit(":", 1)[1])
    return None

def block(port, ip):
    """Coupure en ENTREE seulement : l'UE ne recoit plus rien du gNB servant (perte de signal).
    Un drop en sortie fait echouer sendto et planter nr-ue (essai 3 du 2026-12-04)."""
    sh("nft delete table inet at15")
    sh("nft add table inet at15", True)
    sh("nft add chain inet at15 i '{ type filter hook input priority 0; }'", True)
    sh(f"nft add rule inet at15 i ip saddr {ip} udp sport 4997 udp dport {port} counter drop", True)

def unblock():
    sh("nft delete table inet at15")

def wait(pred, timeout, step=0.2):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return None

def main():
    log("cellules", {hex(k): v for k, v in CELLS.items()}, "UE", SUPI)
    ue = subprocess.Popen([f"{U}/build/nr-ue", "-c", CFG], stdout=open(os.path.join(OUT, "nr-ue.log"), "w"),
                          stderr=subprocess.STDOUT)
    res = {"cells": {hex(k): v for k, v in CELLS.items()}, "supi": SUPI, "transitions": []}
    try:
        s = wait(lambda: (lambda x: x if x[0] and x[2] else None)(serving()), 30)
        if not s:
            raise RuntimeError("UE de test non enregistree / pas de session en 30 s")
        port = wait(lambda: rls_port(ue.pid), 5)
        log("enregistree : cellule", hex(s[0]), "adresse", s[2], "port RLS", port)
        gw = s[2].rsplit(".", 1)[0] + ".1"
        for k in range(1, N + 1):
            nci0, _, addr0 = serving()
            ping = subprocess.Popen(["ping", "-I", addr0, "-i", "0.01", "-W", "1", "-D", "-n", gw],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            time.sleep(3)
            t_cut = time.time()
            block(port, CELLS[nci0])
            log(f"T{k} coupure RLS vers {CELLS[nci0]} (cellule {hex(nci0)})")
            t_cell = wait(lambda: (lambda x: time.time() if x[0] not in (None, nci0) else None)(serving()), 40)
            t_sess = wait(lambda: (lambda x: time.time() if x[0] not in (None, nci0) and x[1] == "CM-CONNECTED" and x[2] else None)(serving()), 40)
            time.sleep(4)
            ping.terminate()
            out = ping.communicate()[0]
            ts = [float(m.group(1)) for m in re.finditer(r"^\[(\d+\.\d+)\] \d+ bytes from", out, re.M)]
            before = [t for t in ts if t < t_cut + 0.05]
            after = [t for t in ts if t > t_cut + 0.05]
            gap = None
            if before and after:
                # premiere reponse apres un trou de plus de 50 ms consecutif a la coupure
                prev = before[-1]
                for t in after:
                    if t - prev > 0.05:
                        gap = (prev, t)
                        break
                    prev = t
            nci1, cm1, addr1 = serving()
            vivant = ue.poll() is None
            rec = {"k": k, "de": hex(nci0), "vers": hex(nci1) if nci1 else None, "cm_final": cm1,
                   "adresse_avant": addr0, "adresse_apres": addr1,
                   "changement_cellule_s": round(t_cell - t_cut, 2) if t_cell else None,
                   "session_active_s": round(t_sess - t_cut, 2) if t_sess else None,
                   "interruption_ping_s": round(gap[1] - gap[0], 3) if gap else None,
                   "premiere_reponse_apres_coupure_s": round(gap[1] - t_cut, 3) if gap else None,
                   "pings_ok": len(ts), "nr_ue_vivant": vivant}
            res["transitions"].append(rec)
            log(json.dumps(rec))
            open(os.path.join(OUT, f"ping_T{k}.txt"), "w").write(out)
            unblock()           # l'ancienne cellule redevient visible (l'UE y reviendra a la transition suivante)
            time.sleep(6)
            if not nci1 or not vivant:
                log("UE sans cellule ou nr-ue arrete apres la transition : arret")
                break
    finally:
        unblock()
        cli("deregister")
        time.sleep(2)
        ue.terminate()
        try:
            ue.wait(5)
        except subprocess.TimeoutExpired:
            ue.kill()
        json.dump(res, open(os.path.join(OUT, "at15.json"), "w"), indent=1)
    ok = [t for t in res["transitions"] if t["interruption_ping_s"] is not None]
    print(f"transitions : {len(res['transitions'])}, avec reprise du plan usager : {len(ok)}")
    for t in res["transitions"]:
        print(f"  T{t['k']} {t['de']}->{t['vers']} cellule {t['changement_cellule_s']} s, session {t['session_active_s']} s, "
              f"interruption ping {t['interruption_ping_s']} s, IP {t['adresse_avant']}->{t['adresse_apres']}")

if __name__ == "__main__":
    main()
