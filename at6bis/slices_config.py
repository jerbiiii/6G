#!/usr/bin/env python3
"""AT6-bis : applique le catalogue /etc/6g/slices.yaml a un fichier de config Open5GS ou UERANSIM.
Usage : slices_config.py <upf|smf|amf|nssf|gnb> <fichier>      (modifie en place, cle par cle)
        slices_config.py ue <gabarit_ue.yaml> <dossier_sortie>  (un fichier par slice + UE multi-slices)
Ne touche que les cles listees ; tout le reste du fichier est conserve (commentaires perdus : PyYAML)."""
import sys, yaml, copy, os

CAT = yaml.safe_load(open(os.environ.get("SLICES", "/etc/6g/slices.yaml")))
SL = CAT["slices"]

def snssai(s, hexsd=False):
    d = {"sst": s["sst"]}
    if s.get("sd"):
        d["sd"] = ("0x" + s["sd"]) if hexsd else s["sd"]
    return d

def load(p): return yaml.safe_load(open(p))
def save(p, d):
    with open(p, "w") as f: yaml.safe_dump(d, f, sort_keys=False, default_flow_style=False)

role, path = sys.argv[1], sys.argv[2]
if role == "upf":
    d = load(path)
    d["upf"]["session"] = [{"subnet": s["subnet"], "gateway": s["gw"], "dnn": s["dnn"], "dev": s["dev"]} for s in SL]
    save(path, d)
elif role == "smf":
    d = load(path)
    d["smf"]["session"] = [{"subnet": s["subnet"], "gateway": s["gw"], "dnn": s["dnn"]} for s in SL]
    save(path, d)
elif role == "amf":
    d = load(path)
    for p in d["amf"]["plmn_support"]:
        p["s_nssai"] = [snssai(s) for s in SL]
    save(path, d)
elif role == "nssf":
    d = load(path)
    nsi = d["nssf"]["sbi"]["client"]["nsi"]
    uri = nsi[0]["uri"]
    d["nssf"]["sbi"]["client"]["nsi"] = [{"uri": uri, "s_nssai": snssai(s)} for s in SL]
    save(path, d)
elif role == "gnb":
    d = load(path)
    d["slices"] = [{"sst": s["sst"], **({"sd": int(s["sd"], 16)} if s.get("sd") else {})} for s in SL]
    save(path, d)
elif role == "ue":
    tpl, out = load(path), sys.argv[3]
    os.makedirs(out, exist_ok=True)
    def ue(imsi, slices):
        u = copy.deepcopy(tpl)
        u["supi"] = "imsi-" + imsi
        ns = [{"sst": s["sst"], **({"sd": int(s["sd"], 16)} if s.get("sd") else {})} for s in slices]
        u["sessions"] = [{"type": "IPv4", "apn": s["dnn"], "slice": dict(n)} for s, n in zip(slices, ns)]
        u["configured-nssai"] = [dict(n) for n in ns]
        u["default-nssai"] = [dict(ns[0])]
        return u
    for s in SL:
        save(f"{out}/ue-{s['name'].lower()}.yaml", ue(s["imsi"], [s]))
    m = CAT["multi_ue"]
    save(f"{out}/ue-multi.yaml", ue(m["imsi"], [x for x in SL if x["id"] in m["slices"]]))
else:
    sys.exit("role inconnu")
print("OK", role, path)
