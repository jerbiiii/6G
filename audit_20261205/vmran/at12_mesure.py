#!/usr/bin/env python3
"""Audit AT12 : RTT POST /predict Edge (NodePort 30120 sur noeud ran) vs Cloud (30121 sur noeud cp),
depuis une UE reelle (decouverte par sous-reseau de slice) et depuis l'hote. Usage : at12_mesure.py <sortie.json> [runs=3] [n=50] [slice=eMBB]"""
import http.client, ipaddress, json, statistics as st, subprocess, sys, time, yaml
from urllib.parse import urlparse
OUT=sys.argv[1]; RUNS=int(sys.argv[2]) if len(sys.argv)>2 else 3; N=int(sys.argv[3]) if len(sys.argv)>3 else 50; SL=sys.argv[4] if len(sys.argv)>4 else "eMBB"
AG=yaml.safe_load(open("/etc/6g/agents.yaml")); h=lambda k: urlparse(AG[k]).hostname
T={"Edge (vm-ran)":(h("ran"),30120),"Cloud (vm-cp)":(h("cp"),30121)}
net=ipaddress.ip_network(next(s for s in yaml.safe_load(open("/etc/6g/slices.yaml"))["slices"] if s["name"]==SL)["subnet"])
ue=None
for l in subprocess.run(["ip","-o","-4","addr"],capture_output=True,text=True).stdout.splitlines():
    f=l.split()
    if f[1].startswith("uesimtun") and ipaddress.ip_address(f[3].split("/")[0]) in net: ue=(f[1],f[3].split("/")[0]); break
if not ue: sys.exit("pas d'UE "+SL)
B=json.dumps({"latence_ms":2,"debit_mbps":150,"pertes_pct":0.1})
def req(ip,p,src):
    t0=time.perf_counter(); c=http.client.HTTPConnection(ip,p,timeout=3,source_address=(src,0) if src else None)
    c.request("POST","/predict",B,{"Content-Type":"application/json"}); r=c.getresponse(); d=json.loads(r.read()); c.close()
    return (time.perf_counter()-t0)*1000, d
res={"ue":ue,"cibles":T,"runs":[]}
for k in range(RUNS):
    run={}
    for nom,src in (("depuis_UE",ue[1]),("depuis_hote",None)):
        lat={t:[] for t in T}; inf={t:[] for t in T}; err={t:0 for t in T}; pred={}
        for t,(ip,p) in T.items():
            for _ in range(5):
                try: req(ip,p,src)
                except Exception: pass
        for _ in range(N):
            for t,(ip,p) in T.items():
                try: ms,d=req(ip,p,src); lat[t].append(ms); inf[t].append(d.get("inference_ms",0)); pred[t]=d.get("prediction")
                except Exception: err[t]+=1
        run[nom]={t:{"n":len(v),"err":err[t],"p50":round(st.median(v),3),"moy":round(st.mean(v),3),"inf_moy":round(st.mean(inf[t]),3),"pred":pred.get(t),"brut":[round(x,3) for x in v]} for t,v in lat.items()}
    res["runs"].append(run)
    print("run",k+1,{s:{t:(d["p50"],d["moy"],d["inf_moy"],d["err"]) for t,d in v.items()} for s,v in run.items()},flush=True)
json.dump(res,open(OUT,"w"),indent=1); print("UE",ue,"->",OUT)
