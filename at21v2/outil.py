#!/usr/bin/env python3
"""AT21 v2 : outil de verification du registre.
  outil.py stats    <registre> <cles>            : nombre de blocs par participant et par type, periode
  outil.py valider  <registre> <cles>            : verification complete (chainage, hash, signature par participant)
  outil.py tracer   <registre> <cles> <slice>    : historique d'une slice (violations, allocations, decisions)
  outil.py alterer  <registre> <cles>            : 4 attaques simulees SUR UNE COPIE EN MEMOIRE (le fichier n'est jamais modifie)"""
import collections, copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chain import Chain

cmd, reg, keys = sys.argv[1:4]; ch = Chain(reg, keys); B = ch.blocks
if cmd == "stats":
    print(json.dumps({"blocs": len(B), "par_participant": collections.Counter(b["participant"] for b in B),
                      "par_type": collections.Counter(b["type"] for b in B), "periode_ts": [B[0]["ts"], B[-1]["ts"]]}, indent=1))
elif cmd == "valider":
    print(json.dumps(ch.validate(), indent=1))
elif cmd == "tracer":
    s = sys.argv[4]
    for b in B:
        d = b["data"]
        if d.get("slice") == s or s in (d.get("rates") or {}) or s in (d.get("plan_mbps") or {}):
            x = d.get("rates", {}).get(s) if "rates" in d else (d.get("plan_mbps") or {}).get(s, d.get("p95_ms"))
            print(b["index"], b["ts"], b["participant"], b["type"], x)
elif cmd == "alterer":
    res = {}
    i = next(b["index"] for b in B if b["type"] == "DECISION_ORCHESTRATION") if any(b["type"] == "DECISION_ORCHESTRATION" for b in B) else len(B) // 2
    a = copy.deepcopy(B); a[i]["data"]["falsifie"] = True
    res["1_modification_donnees_bloc_%d" % i] = ch.validate(a)
    a = copy.deepcopy(B); a[i]["data"]["falsifie"] = True; a[i]["hash"] = Chain.digest(a[i])
    res["2_modification_et_recalcul_du_hash"] = ch.validate(a)
    a = copy.deepcopy(B); del a[i]
    res["3_suppression_du_bloc"] = ch.validate(a)
    a = copy.deepcopy(B); a[i]["participant"] = "capteur-securite"
    res["4_usurpation_de_participant"] = ch.validate(a)
    print(json.dumps({k: {"valide": v["valide"], "nb_erreurs": len(v["erreurs"]), "premieres": v["erreurs"][:2]} for k, v in res.items()}, indent=1, ensure_ascii=False))
