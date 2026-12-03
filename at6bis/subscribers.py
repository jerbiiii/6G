#!/usr/bin/env python3
"""AT6-bis : genere le script mongosh qui cree/met a jour les abonnes des 8 slices (+ UE multi-slices).
Copie le document de l'abonne gabarit (cle, OPc, AMF) et ne remplace que imsi + slice[]. Idempotent (upsert)."""
import yaml, json, sys
c = yaml.safe_load(open("/etc/6g/slices.yaml"))
SL = {s["id"]: s for s in c["slices"]}
def sl(s, default):
    d = {"sst": s["sst"], "default_indicator": default, "session": [{
        "name": s["dnn"], "type": 3, "pcc_rule": [],
        "qos": {"index": s["fiveqi"], "arp": {"priority_level": s["arp"], "pre_emption_capability": 1, "pre_emption_vulnerability": 1}},
        "ambr": {"downlink": {"value": s["ambr_dl"], "unit": 2}, "uplink": {"value": s["ambr_ul"], "unit": 2}}}]}
    if s.get("sd"): d["sd"] = s["sd"]
    return d
plan = {s["imsi"]: [sl(s, True)] for s in c["slices"]}
m = c["multi_ue"]
plan[m["imsi"]] = [sl(SL[i], k == 0) for k, i in enumerate(m["slices"])]
print("const tpl = db.subscribers.findOne({imsi: '%s'}); if (!tpl) { throw 'gabarit absent'; }" % sys.argv[1])
print("delete tpl._id;")
print("const plan = %s;" % json.dumps(plan))
print("""for (const [imsi, slices] of Object.entries(plan)) {
  const doc = Object.assign({}, tpl, {imsi: imsi, slice: slices});
  const r = db.subscribers.replaceOne({imsi: imsi}, doc, {upsert: true});
  print(imsi + ' matched=' + r.matchedCount + ' upserted=' + (r.upsertedId ? 1 : 0) + ' slices=' + slices.map(s => s.sst + (s.sd ? '/' + s.sd : '') + ':' + s.session[0].name).join(','));
}""")
