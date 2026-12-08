#!/usr/bin/env bash
# AT12 v2 : deploie le serveur d'inference (modele AT24 v2) a l'Edge (vm-upf) et au Cloud (vm-cp). A lancer sur vmcp.
# Namespace distinct de la v1 (at12-edge-ia, laissee intacte). Relancable (apply).
set -euo pipefail
D=$(dirname "$(readlink -f "$0")"); NS=at12v2-edge-ia; K="sudo k3s kubectl"
[ -f "$D/modele.json" ] || { echo "modele.json absent dans $D"; exit 1; }
$K create namespace $NS --dry-run=client -o yaml | $K apply -f -
$K -n $NS create configmap code --from-file="$D/server_v2.py" --dry-run=client -o yaml | $K apply -f -
$K -n $NS create configmap modele --from-file="$D/modele.json" --dry-run=client -o yaml | $K apply -f -
H=$(cat "$D/server_v2.py" "$D/modele.json" | md5sum | cut -c1-12)
# Edge = noeud de l'UPF (MEC au point N6, joignable par le tunnel GTP de l'UE) ; Cloud = noeud du plan de controle.
# vm-ran n'est pas retenu : il heberge gNB et UE, la reponse a l'UE y serait locale et ne repasserait pas par l'UPF.
for T in edge:vm-upf:30122 cloud:vm-cp:30123; do
  IFS=: read -r TIER NODE PORT <<< "$T"
cat <<EOF | $K apply -f -
apiVersion: apps/v1
kind: Deployment
metadata: {name: ia-$TIER, namespace: $NS}
spec:
  replicas: 1
  selector: {matchLabels: {app: ia-v2, tier: $TIER}}
  template:
    metadata: {labels: {app: ia-v2, tier: $TIER}, annotations: {code: "$H"}}
    spec:
      nodeSelector: {kubernetes.io/hostname: $NODE}
      containers:
      - name: ia
        image: python:3.11-alpine
        command: ["python3", "-u", "/code/server_v2.py"]
        env: [{name: NODE_NAME, valueFrom: {fieldRef: {fieldPath: spec.nodeName}}}]
        ports: [{containerPort: 8080}]
        readinessProbe: {httpGet: {path: /health, port: 8080}, periodSeconds: 3}
        volumeMounts: [{name: code, mountPath: /code}, {name: modele, mountPath: /modele}]
        resources: {requests: {cpu: 50m, memory: 32Mi}, limits: {cpu: 500m, memory: 128Mi}}
      volumes: [{name: code, configMap: {name: code}}, {name: modele, configMap: {name: modele}}]
---
apiVersion: v1
kind: Service
metadata: {name: ia-$TIER, namespace: $NS}
spec: {type: NodePort, selector: {app: ia-v2, tier: $TIER}, ports: [{port: 8080, targetPort: 8080, nodePort: $PORT}]}
EOF
done
$K -n $NS rollout status deploy/ia-edge --timeout=120s; $K -n $NS rollout status deploy/ia-cloud --timeout=120s
$K -n $NS get pods,svc -o wide
