#!/usr/bin/env python3
"""Verification rapide de la plateforme 6G (a lancer sur la VM 6g, sans SSH vers les autres VM) : OK/KO par point.
Interroge les agents HTTP (/etc/6g/agents.yaml), le jumeau (127.0.0.1:8090), le capteur AT27 (port 9101 de l'UPF)
et l'etat local (MongoDB, gNB B). Detail dans /tmp/verif_plateforme_<date>.log.
Usage : verif_plateforme.py [nb_UE_attendu=11]      code retour 0 si tout est OK, 1 sinon."""
import datetime, json, subprocess, sys, urllib.parse, urllib.request, yaml

UE_ATTENDU = int(sys.argv[1]) if len(sys.argv) > 1 else 11
AG = yaml.safe_load(open("/etc/6g/agents.yaml"))
SLICES = [s["name"] for s in yaml.safe_load(open("/etc/6g/slices.yaml"))["slices"]]
LOG = f"/tmp/verif_plateforme_{datetime.datetime.now():%Y%m%d_%H%M%S}.log"
res, detail = [], []

def get(u):
    return json.loads(urllib.request.urlopen(u, timeout=4).read())

def sh(c):
    return subprocess.run(c, shell=True, capture_output=True, text=True).stdout

def check(nom, f):
    try:
        ok, info = f()
    except Exception as e:
        ok, info = False, f"erreur : {e}"
    res.append((ok, nom, info))
    detail.append(f"{'OK' if ok else 'KO'} | {nom} | {info}")

ran = {}
def agent_ran():
    ran.update(get(AG["ran"] + "/state"))
    return True, f"{AG['ran']} repond (hote {ran.get('host')})"
check("Agent RAN (vmran)", agent_ran)
check("Agent UPF (vmupf)", lambda: (lambda s: (True, f"hote {s.get('host')}"))(get(AG["upf"] + "/state")))
check("Agent CP (vmcp)", lambda: (lambda s: (True, f"hote {s.get('host')}"))(get(AG["cp"] + "/state")))
check("gNB A connecte a l'AMF (N2)", lambda: (bool(ran.get("gnb_up")), f"gnb_up={ran.get('gnb_up')}"))
check(f"Sessions UE ({UE_ATTENDU} attendues)", lambda: (ran.get("ue_ifaces") == UE_ATTENDU, f"uesimtun={ran.get('ue_ifaces')}"))
for n in SLICES:
    def sl(n=n):
        s = (ran.get("slices") or {}).get(n) or {}
        ok = s.get("rtt_ms") is not None and (s.get("loss_pct") or 0) < 50
        return ok, f"RTT UE->UPF {s.get('rtt_ms')} ms, pertes {s.get('loss_pct')} %, sonde {(s.get('probe') or {}).get('dev')}"
    check(f"Ping slice {n}", sl)
def gnb_b():
    act = sh("systemctl is-active 6g-gnb-b").strip()
    ng = "NG Setup OK" in sh("journalctl -u 6g-gnb-b -b --no-pager -o cat | grep '6g-gnb-watch' | tail -1")
    return act == "active" and ng, f"6g-gnb-b {act}, NG Setup {'OK' if ng else 'absent'}"
check("gNB B (6g, mobilite AT15)", gnb_b)
check("Jumeau numerique (6g-twin)", lambda: (lambda s: (bool(s.get("meas")), f"sessions={sum((v.get('sessions') or 0) for v in s['meas'].values())}, regime etabli={s.get('steady')}"))(get("http://127.0.0.1:8090/api/state")))
sec = "http://%s:9101" % urllib.parse.urlparse(AG["upf"]).hostname
check("Capteur securite AT27 (6g-sec)", lambda: (lambda s: (True, f"{s.get('pkts')} paquets observes"))(get(sec + "/stats")))
def mongo():
    l = sh("ss -tlnH 'sport = :27017'")
    ip = yaml.safe_load(open("/etc/mongod.conf")).get("net", {}).get("bindIp", "")
    priv = sh("ip -4 route get 1.1.1.1").split(" src ")[1].split()[0]    # IP privee de 6g (interface de sortie)
    ok = f"{priv}:27017" in l
    return ok, f"bindIp={ip} ; ecoute : {' '.join(x.split()[3] for x in l.splitlines())}"
check("MongoDB ecoute sur l'IP privee de 6g", mongo)
def boucles():
    bad = []
    for u in sh("systemctl list-units 'open5gs-*' --all --no-legend --plain | awk '{print $1}'").split():
        if int(sh(f"systemctl show {u} -p NRestarts --value").strip() or 0) > 20 and sh(f"systemctl is-active {u}").strip() != "active":
            bad.append(u)
    return not bad, "aucune unite Open5GS en boucle sur 6g" if not bad else "en boucle : " + " ".join(bad)
check("Pas de service Open5GS en boucle (6g)", boucles)

open(LOG, "w").write("\n".join(detail) + "\n")
for ok, nom, info in res:
    print(f"[{'OK' if ok else 'KO'}] {nom}" + ("" if ok else f"  -> {info}"))
nko = sum(not r[0] for r in res)
print(f"\n{len(res) - nko}/{len(res)} OK ; detail : {LOG}")
sys.exit(1 if nko else 0)
