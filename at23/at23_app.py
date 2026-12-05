"""
AT23 - Application Flask LLM pour reseau 6G
Port: 8023
Endpoints: /analyze, /generate_config, /chat, /dashboard, /health
"""
import sys
sys.path.insert(0, "/home/ubuntu/at23")

from flask import Flask, request, jsonify, Response
import json
from datetime import datetime
from collections import deque
import at23_llm as llm

app = Flask(__name__)
history = deque(maxlen=10)

def _add_history(htype, inp, out):
    history.appendleft({
        "ts": datetime.utcnow().strftime("%H:%M:%S"),
        "type": htype,
        "input": str(inp)[:80],
        "output": str(out)[:120]
    })

@app.route("/health")
def health():
    status = llm.get_backend_status()
    return jsonify(status)

@app.route("/analyze", methods=["POST"])
def analyze():
    data = request.get_json(force=True)
    result = llm.analyze_alert(data)
    _add_history("analyze", data, result.get("explanation",""))
    return jsonify(result)

@app.route("/generate_config", methods=["POST"])
def generate_config():
    data = request.get_json(force=True)
    scenario = data.get("scenario", "embb_overload")
    constraints = data.get("constraints", {})
    result = llm.generate_config(scenario, constraints)
    _add_history("config", scenario, result.get("config",{}).get("description",""))
    return jsonify(result)

@app.route("/chat")
def chat():
    q = request.args.get("q", "")
    if not q:
        return jsonify({"error": "Parametre q requis"}), 400
    response = llm.chat(q)
    _add_history("chat", q, response)
    return jsonify({"question": q, "response": response, "timestamp": datetime.utcnow().isoformat()+"Z"})

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AT23 - LLM 6G Network Assistant</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:Arial,sans-serif;background:#0a0e1a;color:#e0e6ff;min-height:100vh}
header{background:linear-gradient(135deg,#1a237e,#283593);padding:16px 24px;display:flex;align-items:center;justify-content:space-between}
header h1{font-size:1.4em;color:#90caf9}
#llm-badge{font-size:0.8em;padding:4px 10px;border-radius:12px;font-weight:bold}
.badge-ai{background:#1b5e20;color:#a5d6a7}
.badge-rule{background:#bf360c;color:#ffccbc}
.container{display:grid;grid-template-columns:1fr 1fr;gap:16px;padding:16px;max-width:1400px;margin:auto}
.card{background:#0d1b2a;border:1px solid #1e3a5f;border-radius:8px;padding:16px}
.card h2{color:#42a5f5;font-size:1em;margin-bottom:12px;border-bottom:1px solid #1e3a5f;padding-bottom:6px}
.full-width{grid-column:1/-1}
label{font-size:0.85em;color:#90caf9;display:block;margin-top:8px}
input[type=range]{width:100%;accent-color:#42a5f5}
input[type=text],select,textarea{width:100%;background:#132030;color:#e0e6ff;border:1px solid #1e3a5f;border-radius:4px;padding:6px;font-size:0.9em;margin-top:4px}
button{margin-top:10px;padding:8px 18px;background:#1565c0;color:white;border:none;border-radius:4px;cursor:pointer;font-size:0.9em}
button:hover{background:#1976d2}
.result{background:#091520;border:1px solid #1e3a5f;border-radius:4px;padding:10px;margin-top:10px;font-size:0.85em;white-space:pre-wrap;word-break:break-word;min-height:60px;max-height:220px;overflow-y:auto}
.severity-ok{color:#69f0ae;font-weight:bold}
.severity-warn{color:#ffd740;font-weight:bold}
.severity-crit{color:#ff5252;font-weight:bold}
.hist-item{border-bottom:1px solid #1e3a5f;padding:6px 0;font-size:0.8em}
.hist-type{color:#42a5f5;font-size:0.75em}
#status-bar{background:#091520;border-top:1px solid #1e3a5f;padding:6px 24px;font-size:0.78em;color:#607d8b}
.spinner{display:inline-block;width:12px;height:12px;border:2px solid #42a5f5;border-top-color:transparent;border-radius:50%;animation:spin 0.8s linear infinite;vertical-align:middle;margin-left:6px}
@keyframes spin{to{transform:rotate(360deg)}}
</style>
</head>
<body>
<header>
  <h1>🤖 AT23 — IA Générative &amp; LLM pour Réseau 6G</h1>
  <div>
    <span id="llm-badge" class="badge-rule">Chargement...</span>
    <span id="status-ts" style="font-size:0.75em;color:#90caf9;margin-left:12px"></span>
  </div>
</header>

<div class="container">
  <!-- ANALYSE ALERTES -->
  <div class="card">
    <h2>🔍 Analyse d'Alerte Réseau</h2>
    <label>Latence (ms): <span id="lat-val">30</span></label>
    <input type="range" id="lat" min="0" max="200" value="30" oninput="document.getElementById('lat-val').textContent=this.value">
    <label>Débit (Mbps): <span id="thr-val">50</span></label>
    <input type="range" id="thr" min="0" max="500" value="50" oninput="document.getElementById('thr-val').textContent=this.value">
    <label>Perte paquets (%): <span id="loss-val">0.5</span></label>
    <input type="range" id="loss" min="0" max="20" step="0.1" value="0.5" oninput="document.getElementById('loss-val').textContent=this.value">
    <label>CPU (%): <span id="cpu-val">50</span></label>
    <input type="range" id="cpu" min="0" max="100" value="50" oninput="document.getElementById('cpu-val').textContent=this.value">
    <label>Slice:</label>
    <select id="slice"><option>URLLC</option><option>eMBB</option><option>mMTC</option></select>
    <button onclick="analyzeAlert()">Analyser <span id="spin-analyze" style="display:none" class="spinner"></span></button>
    <div class="result" id="analyze-result">Résultat affiché ici...</div>
  </div>

  <!-- GENERATION CONFIG -->
  <div class="card">
    <h2>⚙️ Génération de Configuration</h2>
    <label>Scénario:</label>
    <select id="scenario">
      <option value="embb_overload">Surcharge eMBB</option>
      <option value="upf_failure">Panne UPF</option>
      <option value="dense_handover">Handover dense</option>
    </select>
    <label>Latence max (ms):</label>
    <input type="text" id="max-lat" value="10">
    <label>Débit min (Mbps):</label>
    <input type="text" id="min-thr" value="100">
    <button onclick="generateConfig()">Générer Config <span id="spin-config" style="display:none" class="spinner"></span></button>
    <div class="result" id="config-result">Configuration YAML affichée ici...</div>
  </div>

  <!-- CHATBOT -->
  <div class="card">
    <h2>💬 Chatbot Réseau 6G</h2>
    <label>Question:</label>
    <input type="text" id="chat-q" placeholder="Ex: Quelle est la latence URLLC acceptable en 6G?" onkeydown="if(event.key==='Enter')chatSend()">
    <button onclick="chatSend()">Envoyer <span id="spin-chat" style="display:none" class="spinner"></span></button>
    <div class="result" id="chat-result">Réponse du LLM affichée ici...</div>
  </div>

  <!-- HISTORIQUE -->
  <div class="card">
    <h2>📋 Historique (10 dernières)</h2>
    <div id="history-list"><p style="color:#607d8b">Aucune interaction</p></div>
  </div>
</div>

<div id="status-bar">Statut: chargement...</div>

<script>
async function fetchStatus(){
  try{
    const r=await fetch('/health');
    const d=await r.json();
    const badge=document.getElementById('llm-badge');
    const isAI=d.ollama_available;
    badge.textContent=isAI?'AI: '+d.model:'RULE_BASED';
    badge.className='badge-'+( isAI?'ai':'rule');
    document.getElementById('status-ts').textContent=d.timestamp;
    document.getElementById('status-bar').textContent='Backend: '+d.backend+' | Ollama: '+(d.ollama_available?'OK':'indisponible');
  }catch(e){document.getElementById('status-bar').textContent='Erreur statut: '+e;}
}

async function analyzeAlert(){
  const sp=document.getElementById('spin-analyze');sp.style.display='inline-block';
  const body={latency_ms:parseFloat(document.getElementById('lat').value),
               throughput_mbps:parseFloat(document.getElementById('thr').value),
               loss_pct:parseFloat(document.getElementById('loss').value),
               cpu_pct:parseFloat(document.getElementById('cpu').value),
               slice:document.getElementById('slice').value};
  try{
    const r=await fetch('/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d=await r.json();
    const sv=d.severity||'OK';
    const cls=sv==='CRITICAL'?'severity-crit':sv==='WARNING'?'severity-warn':'severity-ok';
    document.getElementById('analyze-result').innerHTML=
      '<span class="'+cls+'">'+sv+'</span>\n'+
      (d.explanation||'')+'\n\n'+
      '→ '+( d.action||'')+'\n\n'+
      '<small style="color:#607d8b">Source: '+(d.source||'?')+'</small>';
    refreshHistory();
  }catch(e){document.getElementById('analyze-result').textContent='Erreur: '+e;}
  sp.style.display='none';
}

async function generateConfig(){
  const sp=document.getElementById('spin-config');sp.style.display='inline-block';
  const body={scenario:document.getElementById('scenario').value,
               constraints:{max_latency_ms:parseFloat(document.getElementById('max-lat').value),
                             min_throughput_mbps:parseFloat(document.getElementById('min-thr').value)}};
  try{
    const r=await fetch('/generate_config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d=await r.json();
    document.getElementById('config-result').textContent=JSON.stringify(d,null,2);
    refreshHistory();
  }catch(e){document.getElementById('config-result').textContent='Erreur: '+e;}
  sp.style.display='none';
}

async function chatSend(){
  const q=document.getElementById('chat-q').value.trim();
  if(!q)return;
  const sp=document.getElementById('spin-chat');sp.style.display='inline-block';
  try{
    const r=await fetch('/chat?q='+encodeURIComponent(q));
    const d=await r.json();
    document.getElementById('chat-result').textContent=d.response||d.error;
    refreshHistory();
  }catch(e){document.getElementById('chat-result').textContent='Erreur: '+e;}
  sp.style.display='none';
}

async function refreshHistory(){
  try{
    const r=await fetch('/history');
    const d=await r.json();
    const el=document.getElementById('history-list');
    if(d.length===0){el.innerHTML='<p style="color:#607d8b">Aucune interaction</p>';return;}
    el.innerHTML=d.map(h=>`<div class="hist-item"><span class="hist-type">[${h.ts}] ${h.type}</span><br><b>→</b> ${h.input}<br><span style="color:#a5d6a7">${h.output}</span></div>`).join('');
  }catch(e){}
}

fetchStatus();
setInterval(fetchStatus,10000);
setInterval(refreshHistory,15000);
</script>
</body>
</html>"""

@app.route("/dashboard")
def dashboard():
    return Response(DASHBOARD_HTML, mimetype="text/html")

@app.route("/history")
def get_history():
    return jsonify(list(history))

if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    app.run(host="0.0.0.0", port=8023, debug=False)
