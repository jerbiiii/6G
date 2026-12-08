#!/usr/bin/env bash
# AT13 v2 : deploiement O-RAN (noeud E2 reel, Near-RT RIC + xApp, rApp A1) dans le namespace at13v2-oran. A lancer sur vmcp.
# Les adresses des agents sont lues dans /etc/6g/agents.yaml ; le catalogue dans /etc/6g/slices.yaml. Relancable (apply).
set -euo pipefail
D=$(dirname "$(readlink -f "$0")"); NS=at13v2-oran; K="sudo k3s kubectl"
AG=${1:-/etc/6g/agents.yaml}          # sur vmcp : copie de /etc/6g/agents.yaml de la VM 6g (source unique)
[ -f "$AG" ] || { echo "fichier des agents absent : $AG (usage : $0 <agents.yaml>)"; exit 1; }
RAN=$(python3 -c "import yaml,sys;print(yaml.safe_load(open(sys.argv[1]))['ran'])" "$AG")
UPF=$(python3 -c "import yaml,sys;print(yaml.safe_load(open(sys.argv[1]))['upf'])" "$AG")
[ -n "$RAN" ] && [ -n "$UPF" ] || { echo "agents introuvables"; exit 1; }
python3 -c "import yaml,json;json.dump(yaml.safe_load(open('/etc/6g/slices.yaml')),open('/tmp/slices.json','w'))"
$K create namespace $NS --dry-run=client -o yaml | $K apply -f -
$K -n $NS create configmap at13v2-code --from-file="$D/e2node.py" --from-file="$D/ric.py" --from-file="$D/rapp_a1.py" --dry-run=client -o yaml | $K apply -f -
$K -n $NS create configmap catalogue --from-file=slices.json=/tmp/slices.json --dry-run=client -o yaml | $K apply -f -
cat <<EOF | $K apply -f -
apiVersion: apps/v1
kind: Deployment
metadata: {name: e2-node, namespace: $NS}
spec:
  replicas: 1
  selector: {matchLabels: {app: e2-node}}
  template:
    metadata: {labels: {app: e2-node}, annotations: {code: "$(md5sum "$D/e2node.py" | cut -c1-12)"}}
    spec:
      nodeSelector: {kubernetes.io/hostname: vm-ran}
      containers:
      - name: e2
        image: python:3.11-alpine
        command: ["python3", "-u", "/code/e2node.py"]
        env: [{name: RAN_AGENT, value: "$RAN"}, {name: UPF_AGENT, value: "$UPF"}]
        ports: [{containerPort: 8080}]
        volumeMounts: [{name: code, mountPath: /code}]
        resources: {requests: {cpu: 50m, memory: 32Mi}, limits: {cpu: 300m, memory: 96Mi}}
      volumes: [{name: code, configMap: {name: at13v2-code}}]
---
apiVersion: v1
kind: Service
metadata: {name: e2-node, namespace: $NS}
spec: {type: NodePort, selector: {app: e2-node}, ports: [{port: 8080, targetPort: 8080, nodePort: 30130}]}
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: near-rt-ric, namespace: $NS}
spec:
  replicas: 1
  selector: {matchLabels: {app: near-rt-ric}}
  template:
    metadata: {labels: {app: near-rt-ric}, annotations: {code: "$(md5sum "$D/ric.py" | cut -c1-12)"}}
    spec:
      nodeSelector: {kubernetes.io/hostname: vm-cp}
      containers:
      - name: ric
        image: python:3.11-alpine
        command: ["python3", "-u", "/code/ric.py"]
        env: [{name: E2_NODE, value: "http://e2-node.$NS.svc.cluster.local:8080"}]
        ports: [{containerPort: 8081}]
        volumeMounts: [{name: code, mountPath: /code}]
        resources: {requests: {cpu: 50m, memory: 32Mi}, limits: {cpu: 300m, memory: 96Mi}}
      volumes: [{name: code, configMap: {name: at13v2-code}}]
---
apiVersion: v1
kind: Service
metadata: {name: near-rt-ric, namespace: $NS}
spec: {type: NodePort, selector: {app: near-rt-ric}, ports: [{port: 8081, targetPort: 8081, nodePort: 30131}]}
EOF
$K -n $NS rollout status deploy/e2-node --timeout=120s
$K -n $NS rollout status deploy/near-rt-ric --timeout=120s
$K -n $NS delete job rapp-a1 --ignore-not-found
cat <<EOF | $K apply -f -
apiVersion: batch/v1
kind: Job
metadata: {name: rapp-a1, namespace: $NS}
spec:
  backoffLimit: 2
  template:
    spec:
      restartPolicy: Never
      nodeSelector: {kubernetes.io/hostname: vm-upf}
      containers:
      - name: rapp
        image: python:3.11-alpine
        command: ["python3", "-u", "/code/rapp_a1.py"]
        env: [{name: RIC, value: "http://near-rt-ric.$NS.svc.cluster.local:8081"}]
        volumeMounts: [{name: code, mountPath: /code}, {name: cat, mountPath: /catalogue}]
      volumes: [{name: code, configMap: {name: at13v2-code}}, {name: cat, configMap: {name: catalogue}}]
EOF
$K -n $NS wait --for=condition=complete job/rapp-a1 --timeout=120s
$K -n $NS logs job/rapp-a1 | tail -2
$K -n $NS get pods,svc -o wide
