"""
AT23 - Module LLM pour analyse reseau 6G
Backend: Ollama/TinyLlama (CPU-only) avec fallback rule_based
"""
import requests
import json
import time
from datetime import datetime

OLLAMA_URL = "http://127.0.0.1:11434"
OLLAMA_MODEL = "tinyllama"

def _query_ollama(prompt: str, timeout: int = 60) -> str | None:
    """Envoie un prompt a Ollama, retourne la reponse ou None si erreur."""
    try:
        r = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
            timeout=timeout
        )
        r.raise_for_status()
        return r.json().get("response", "").strip()
    except Exception as e:
        return None

def _ollama_available() -> bool:
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        data = r.json()
        models = [m["name"] for m in data.get("models", [])]
        return any(OLLAMA_MODEL in m for m in models)
    except Exception:
        return False

# --- Moteur de regles (fallback garanti) ---

def _rule_analyze(metrics: dict) -> dict:
    lat = float(metrics.get("latency_ms", 0))
    thr = float(metrics.get("throughput_mbps", 100))
    loss = float(metrics.get("loss_pct", 0))
    cpu = float(metrics.get("cpu_pct", 0))
    slice_type = metrics.get("slice", "eMBB")

    seuils = {
        "URLLC": {"lat_warn": 5, "lat_crit": 10, "loss_crit": 0.01},
        "eMBB":  {"lat_warn": 20, "lat_crit": 50, "loss_crit": 1.0},
        "mMTC":  {"lat_warn": 100, "lat_crit": 500, "loss_crit": 5.0},
    }
    s = seuils.get(slice_type, seuils["eMBB"])

    problems = []
    severity = "OK"

    if lat > s["lat_crit"]:
        problems.append(f"Latence critique {lat}ms (seuil {s['lat_crit']}ms pour {slice_type})")
        severity = "CRITICAL"
    elif lat > s["lat_warn"]:
        problems.append(f"Latence elevee {lat}ms (seuil {s['lat_warn']}ms pour {slice_type})")
        if severity == "OK": severity = "WARNING"

    if loss > s["loss_crit"]:
        problems.append(f"Perte paquets {loss}% depasse seuil {s['loss_crit']}% pour {slice_type}")
        severity = "CRITICAL"

    if thr < 10:
        problems.append(f"Debit faible {thr} Mbps")
        if severity == "OK": severity = "WARNING"

    if cpu > 90:
        problems.append(f"CPU sature {cpu}%")
        severity = "CRITICAL"
    elif cpu > 75:
        problems.append(f"CPU eleve {cpu}%")
        if severity == "OK": severity = "WARNING"

    if not problems:
        explanation = f"[RULE_BASED] Metriques slice {slice_type} dans les normes. Latence={lat}ms, Debit={thr}Mbps, Perte={loss}%, CPU={cpu}%."
        action = "Aucune action requise. Supervision continue."
    else:
        explanation = f"[RULE_BASED] Problemes detectes sur slice {slice_type}: " + "; ".join(problems)
        actions_map = {
            "CRITICAL": "ACTION IMMEDIATE: Verifier UPF/AMF, envisager failover, alerter NOC.",
            "WARNING": "SURVEILLANCE: Augmenter priorite QoS, verifier charge gNB, monitorer 5 min.",
        }
        action = actions_map.get(severity, "Surveiller.")

    return {
        "source": "rule_based",
        "severity": severity,
        "explanation": explanation,
        "action": action,
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }

def _rule_generate_config(scenario: str, constraints: dict) -> dict:
    templates = {
        "embb_overload": {
            "description": "[RULE_BASED] Configuration Open5GS pour surcharge eMBB",
            "yaml_config": {
                "smf": {
                    "slice": [{"sst": 1, "default_indicator": True,
                               "session": [{"type": "IPv4",
                                            "ambr": {"uplink": {"value": constraints.get("min_throughput_mbps", 100), "unit": "Mbps"},
                                                     "downlink": {"value": constraints.get("min_throughput_mbps", 100)*2, "unit": "Mbps"}}}]}],
                },
                "upf": {"pfcp": {"server": [{"address": "172.31.38.166"}]}},
                "recommendation": "Activer NSSAI prioritaire SST=1, augmenter AMBR uplink/downlink, activer admission control."
            }
        },
        "upf_failure": {
            "description": "[RULE_BASED] Configuration failover UPF",
            "yaml_config": {
                "smf": {"upf": {"pfcp": {"server": [{"address": "172.31.38.166", "priority": 1}]}}},
                "recommendation": "Rediriger flux vers UPF secondaire, re-etablir sessions PDU, notifier AMF."
            }
        },
        "dense_handover": {
            "description": "[RULE_BASED] Configuration handover dense urbain",
            "yaml_config": {
                "amf": {"guami": [{"plmn_id": {"mcc": "001", "mnc": "01"}}],
                        "handover": {"xn_ho": True, "max_latency_ms": constraints.get("max_latency_ms", 10)}},
                "recommendation": "Activer Xn-handover, reduire TTT (Time-To-Trigger), activer A3 event."
            }
        }
    }
    result = templates.get(scenario, templates["embb_overload"])
    return {
        "source": "rule_based",
        "scenario": scenario,
        "constraints": constraints,
        "config": result,
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }

def _rule_chat(message: str, context: dict = None) -> str:
    msg_lower = message.lower()
    if any(w in msg_lower for w in ["latence", "latency", "urllc", "delai"]):
        return "[RULE_BASED] En 6G, la latence URLLC cible est < 1ms (vs 1ms en 5G). Sur ce reseau emule, nous mesurons ~2-5ms sur uesimtun0. Les seuils Open5GS sont configurables dans smf.yaml (QoS Flow descriptor)."
    elif any(w in msg_lower for w in ["debit", "throughput", "embb", "bande"]):
        return "[RULE_BASED] Le debit eMBB 6G vise > 1 Tbps theorique. Sur ce testbed UERANSIM, le debit est limite par la VM AWS (iperf3 mesure ~500 Mbps en UDP sur la slice eMBB SST=1)."
    elif any(w in msg_lower for w in ["upf", "slice", "nssai"]):
        return "[RULE_BASED] Ce reseau dispose de 3 slices: SST=1 (eMBB, ogstun), SST=2 (URLLC, ogstun2), SST=3 (mMTC, ogstun3). Chaque slice a son UPF dedie configure dans smf.yaml."
    elif any(w in msg_lower for w in ["k3s", "kubernetes", "pod", "deploy"]):
        return "[RULE_BASED] Le cluster k3s est compose de 3 noeuds: vmcp (master), vmran (agent), vmupf (agent). Les pods Open5GS tournent dans le namespace open5gs. Commande: sudo k3s kubectl get pods -n open5gs."
    elif any(w in msg_lower for w in ["alerte", "alert", "probleme", "panne"]):
        return "[RULE_BASED] Pour analyser une alerte: POST /analyze avec {latency_ms, throughput_mbps, loss_pct, cpu_pct, slice}. Le moteur evalue selon les seuils 3GPP et retourne severite + action recommandee."
    else:
        return f"[RULE_BASED] Je suis l'assistant AT23 du reseau 6G. Je peux repondre sur: latence/URLLC, debit/eMBB, slices/NSSAI, cluster k3s, alertes reseau. Votre question: '{message}'. Reformulez avec un de ces themes."

# --- API publique ---

def analyze_alert(metrics: dict) -> dict:
    """Recoit des metriques QoS et retourne: explication, severite, action recommandee."""
    if _ollama_available():
        prompt = f"""You are a 6G network expert. Analyze these QoS metrics and respond in French with:
1. SEVERITE: OK/WARNING/CRITICAL
2. EXPLICATION: brief technical explanation
3. ACTION: recommended action

Metrics:
- Slice: {metrics.get('slice','eMBB')}
- Latency: {metrics.get('latency_ms',0)}ms
- Throughput: {metrics.get('throughput_mbps',0)}Mbps
- Packet loss: {metrics.get('loss_pct',0)}%
- CPU: {metrics.get('cpu_pct',0)}%

Respond concisely in JSON: {{"severity":"..","explanation":"..","action":".."}}"""
        raw = _query_ollama(prompt, timeout=90)
        if raw:
            try:
                start = raw.find("{")
                end = raw.rfind("}") + 1
                parsed = json.loads(raw[start:end])
                parsed["source"] = f"ollama/{OLLAMA_MODEL}"
                parsed["timestamp"] = datetime.utcnow().isoformat() + "Z"
                return parsed
            except Exception:
                pass
    # Fallback rule_based
    return _rule_analyze(metrics)

def generate_config(scenario: str, constraints: dict) -> dict:
    """Genere une suggestion de config reseau pour un scenario donne."""
    if _ollama_available():
        prompt = f"""You are a 6G network configuration expert. Generate an Open5GS YAML configuration snippet for this scenario in French.

Scenario: {scenario}
Constraints: {json.dumps(constraints)}

Respond with JSON: {{"description":"..","recommendation":"..","key_parameters":{{..}}}}"""
        raw = _query_ollama(prompt, timeout=90)
        if raw:
            try:
                start = raw.find("{")
                end = raw.rfind("}") + 1
                parsed = json.loads(raw[start:end])
                parsed["source"] = f"ollama/{OLLAMA_MODEL}"
                parsed["scenario"] = scenario
                parsed["timestamp"] = datetime.utcnow().isoformat() + "Z"
                return parsed
            except Exception:
                pass
    return _rule_generate_config(scenario, constraints)

def chat(message: str, context: dict = None) -> str:
    """Interface conversationnelle sur l etat du reseau."""
    if _ollama_available():
        ctx_str = json.dumps(context) if context else "aucun"
        prompt = f"""Tu es un assistant expert en reseaux 6G. Reponds en francais de facon concise et technique.
Contexte reseau: {ctx_str}
Question: {message}
Reponse:"""
        raw = _query_ollama(prompt, timeout=90)
        if raw:
            return f"[ollama/{OLLAMA_MODEL}] " + raw
    return _rule_chat(message, context)

def get_backend_status() -> dict:
    available = _ollama_available()
    return {
        "backend": f"ollama/{OLLAMA_MODEL}" if available else "rule_based",
        "ollama_available": available,
        "ollama_url": OLLAMA_URL,
        "model": OLLAMA_MODEL if available else "N/A",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
