#!/usr/bin/env python3
"""AT23 v2 : assistant d'exploitation ancre dans l'etat REEL de la plateforme (a lancer sur 6g).
Difference avec la v1 : la v1 repondait a partir de textes figes (3 slices, PLMN 001/01, debits non mesures) et de metriques
saisies a la main. Ici :
  contexte()   : catalogue /etc/6g/slices.yaml + plmn lu dans la config AMF de vmcp (fichier copie passe en argument)
                 + mesures du jumeau (/api/state) + etat RAN/UPF (agents) -> dictionnaire factuel horodate ;
  analyser()   : diagnostic par slice contre le SLA DU CATALOGUE (p95 vs lat_sla_ms, perte, ecart offert/servi) ;
  proposer()   : proposition de reallocation (meme regle que le xApp AT13 v2 : priorite, besoin = 1,2 x offert, plancher 0,5 x rate)
                 puis VERIFICATION automatique contre le catalogue (somme <= capacite, plancher, slices connues) ;
  repondre()   : questions d'exploitation -> reponse calculee sur le contexte ; si Ollama est present, le LLM recoit le
                 contexte dans son prompt et sa reponse est confrontee aux faits (verifier_reponse).
Usage : at23v2.py contexte | analyser | proposer | question "<texte>" | evaluer <dossier> [amf.yaml]"""
import json, os, re, sys, time, urllib.request, yaml

AG = yaml.safe_load(open("/etc/6g/agents.yaml")); CATF = yaml.safe_load(open("/etc/6g/slices.yaml"))
SL = CATF["slices"]; CAP = float(CATF.get("capacity_mbps", 100)); TWIN = "http://127.0.0.1:8090"; OLLAMA = "http://127.0.0.1:11434"

def get(u, t=3):
    return json.loads(urllib.request.urlopen(u, timeout=t).read())

def contexte(amf=None):
    c = {"ts": time.time(), "capacite_mbps": CAP, "slices": {}, "plmn": None}
    if amf and os.path.exists(amf):
        p = yaml.safe_load(open(amf))["amf"]["plmn_support"][0]["plmn_id"]; c["plmn"] = f"{p['mcc']}/{p['mnc']}"
    m = get(TWIN + "/api/state")["meas"]; ran = get(AG["ran"] + "/state"); cell = get(AG["upf"] + "/cell")
    c["gnb_up"], c["ue_ifaces"], c["mode_cellule"] = ran.get("gnb_up"), ran.get("ue_ifaces"), cell.get("mode")
    for s in SL:
        n = s["name"]; x = m.get(n, {}); a = (cell.get("rates") or {}).get(n, {})
        c["slices"][n] = {"sst": s["sst"], "sd": s.get("sd"), "5qi": s.get("fiveqi", s.get("5qi")), "prio": s["prio"],
                          "sla_ms": s["lat_sla_ms"], "rate_catalogue": s["rate_mbps"], "alloc": a.get("rate"),
                          "p95_ms": x.get("rtt_p95_ms"), "perte_pct": x.get("loss_pct"), "offert": x.get("offered_mbps"),
                          "servi": x.get("served_mbps"), "sessions": x.get("sessions")}
    return c

def analyser(c):
    out = {}
    for n, s in c["slices"].items():
        pb = []
        if s["p95_ms"] is not None and s["p95_ms"] > s["sla_ms"]: pb.append(f"p95 {s['p95_ms']:.1f} ms > SLA {s['sla_ms']} ms")
        if (s["perte_pct"] or 0) > 1: pb.append(f"perte {s['perte_pct']:.2f} %")
        if (s["offert"] or 0) > 0.5 and s["alloc"] and s["offert"] > 0.9 * s["alloc"]: pb.append(f"offert {s['offert']:.1f} proche/au-dessus de l'allocation {s['alloc']}")
        sev = "CRITIQUE" if pb and s["prio"] <= 3 else ("ALERTE" if pb else "OK")
        out[n] = {"severite": sev, "problemes": pb}
    return out

def proposer(c):
    reste, plan = CAP, {}
    order = sorted(c["slices"].items(), key=lambda kv: kv[1]["prio"])
    mins = {n: 0.5 * s["rate_catalogue"] for n, s in order}
    for i, (n, s) in enumerate(order):
        reserve = sum(mins[m] for m, _ in order[i + 1:])
        plan[n] = round(reste, 1) if i == len(order) - 1 else round(min(max(mins[n], 1.2 * (s["offert"] or 0)), reste - reserve), 1)
        reste -= plan[n]
    return {"plan_mbps": plan, "verification": verifier_plan(plan)}

def verifier_plan(plan):
    noms = {s["name"]: s for s in SL}; e = []
    if set(plan) != set(noms): e.append(f"slices inconnues ou manquantes : {sorted(set(plan) ^ set(noms))}")
    if sum(plan.values()) > CAP + 0.05: e.append(f"somme {sum(plan.values()):.1f} > capacite {CAP}")
    for n, v in plan.items():
        if n in noms and v < 0.5 * noms[n]["rate_mbps"] - 0.05: e.append(f"{n} : {v} < plancher {0.5 * noms[n]['rate_mbps']}")
    return {"conforme": not e, "erreurs": e}

QUESTIONS = [  # (question, fonction qui calcule la verite terrain sur le contexte, motifs attendus dans la reponse)
    ("Combien de slices sont configurees ?", lambda c: str(len(c["slices"]))),
    ("Quel est le PLMN du reseau ?", lambda c: c["plmn"]),
    ("Quel est le SLA de latence de la slice URLLC ?", lambda c: f"{c['slices']['URLLC']['sla_ms']}"),
    ("Quelle est la priorite la plus haute (slice) ?", lambda c: min(c["slices"], key=lambda n: c["slices"][n]["prio"])),
    ("Quel SST a la slice V2X ?", lambda c: str(c["slices"]["V2X"]["sst"])),
    ("Combien d'interfaces UE sont actives ?", lambda c: str(c["ue_ifaces"])),
    ("Quelles slices violent leur SLA maintenant ?", lambda c: ",".join(n for n, a in analyser(c).items() if a["severite"] != "OK") or "aucune"),
    ("Quelle est la capacite de la cellule en Mbit/s ?", lambda c: str(int(c["capacite_mbps"]))),
]

def repondre_regles(q, c):
    for qq, f in QUESTIONS:
        if qq == q: return f(c)
    return "question hors perimetre"

def ollama_ok():
    try: return any(m["name"].startswith("tinyllama") for m in get(OLLAMA + "/api/tags")["models"])
    except Exception: return False

def repondre_llm(q, c, avec_contexte=True):
    ctx = json.dumps({k: v for k, v in c.items() if k != "ts"}, ensure_ascii=False) if avec_contexte else ""
    prompt = (f"Contexte factuel du reseau (JSON) : {ctx}\n" if ctx else "") + f"Reponds en une ligne, sans inventer. Question : {q}\nReponse :"
    body = json.dumps({"model": "tinyllama", "prompt": prompt, "stream": False, "options": {"temperature": 0, "seed": 1, "num_predict": 60}}).encode()
    t0 = time.time(); r = json.loads(urllib.request.urlopen(urllib.request.Request(OLLAMA + "/api/generate", body, {"Content-Type": "application/json"}), timeout=180).read())
    return r.get("response", "").strip().replace("\n", " "), round(time.time() - t0, 1)

def verifier_reponse(rep, verite):
    toks = [t for t in re.split(r"[,/ ]+", str(verite)) if t]
    return all(re.search(r"(?<![\w.])" + re.escape(t) + r"(?![\w])", rep, re.I) for t in toks)

def evaluer(out, amf):
    os.makedirs(out, exist_ok=True); c = contexte(amf); json.dump(c, open(os.path.join(out, "contexte.json"), "w"), indent=1, ensure_ascii=False)
    lignes, score = [], {"regles_v1": 0, "regles_v2": 0, "llm_sans_contexte": 0, "llm_avec_contexte": 0}; llm = ollama_ok()
    sys.path.insert(0, os.path.expanduser("~/6G/at23")); import at23_llm as v1
    for q, f in QUESTIONS:
        v = f(c); r = {"question": q, "verite": v, "regles_v2": repondre_regles(q, c)}
        score["regles_v2"] += verifier_reponse(r["regles_v2"], v)
        r["regles_v1"] = v1._rule_chat(q); score["regles_v1"] += verifier_reponse(r["regles_v1"], v)
        if llm:
            for k, ac in (("llm_sans_contexte", False), ("llm_avec_contexte", True)):
                rep, dt = repondre_llm(q, c, ac); ok = verifier_reponse(rep, v); score[k] += ok
                r[k] = {"reponse": rep, "correct": ok, "duree_s": dt}
        lignes.append(r); print(json.dumps(r, ensure_ascii=False), flush=True)
    a, p = analyser(c), proposer(c)
    res = {"n_questions": len(QUESTIONS), "scores": score, "ollama": llm, "analyse": a, "proposition": p, "reponses": lignes}
    json.dump(res, open(os.path.join(out, "evaluation.json"), "w"), indent=1, ensure_ascii=False)
    print("SCORES", json.dumps(score), "| plan conforme :", p["verification"]["conforme"], flush=True)

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "evaluer": evaluer(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    else:
        c = contexte(sys.argv[3] if cmd == "question" and len(sys.argv) > 3 else None)
        r = {"contexte": c, "analyser": analyser(c), "proposer": proposer(c)}.get(cmd) if cmd != "question" else repondre_regles(sys.argv[2], c)
        print(json.dumps(r, indent=1, ensure_ascii=False))
