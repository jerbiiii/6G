#!/usr/bin/env bash
# AT9 v2 + AT8 v2 : deploiement de la CNF slice-api (image locale importee) avec HPA. A lancer sur vmcp. Relancable (apply).
# Prerequis : image cnf-slice-api:<TAG> importee dans containerd de chaque noeud (k3s ctr images import).
set -euo pipefail
TAG=${1:?usage: $0 <tag_image>}; NS=at9v2-cnf; K="sudo k3s kubectl"; IMG="docker.io/library/cnf-slice-api:$TAG"
for n in $($K get nodes -o jsonpath='{.items[*].metadata.name}'); do echo "noeud $n"; done
python3 -c "import yaml,json;json.dump(yaml.safe_load(open('/etc/6g/slices.yaml')),open('/tmp/at9v2_slices.json','w'))"
$K create namespace $NS --dry-run=client -o yaml | $K apply -f -
$K -n $NS create configmap catalogue --from-file=slices.json=/tmp/at9v2_slices.json --dry-run=client -o yaml | $K apply -f -
cat <<EOF | $K apply -f -
apiVersion: apps/v1
kind: Deployment
metadata: {name: slice-api, namespace: $NS}
spec:
  replicas: 1
  selector: {matchLabels: {app: slice-api}}
  template:
    metadata: {labels: {app: slice-api}}
    spec:
      containers:
      - name: api
        image: $IMG
        imagePullPolicy: Never
        ports: [{containerPort: 8080}]
        volumeMounts: [{name: cat, mountPath: /catalogue}]
        readinessProbe: {httpGet: {path: /health, port: 8080}, periodSeconds: 2}
        resources: {requests: {cpu: 100m, memory: 32Mi}, limits: {cpu: 200m, memory: 96Mi}}
      volumes: [{name: cat, configMap: {name: catalogue}}]
---
apiVersion: v1
kind: Service
metadata: {name: slice-api, namespace: $NS}
spec: {type: NodePort, selector: {app: slice-api}, ports: [{port: 8080, targetPort: 8080, nodePort: 30190}]}
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata: {name: slice-api, namespace: $NS}
spec:
  scaleTargetRef: {apiVersion: apps/v1, kind: Deployment, name: slice-api}
  minReplicas: 1
  maxReplicas: 4
  metrics: [{type: Resource, resource: {name: cpu, target: {type: Utilization, averageUtilization: 50}}}]
  behavior: {scaleDown: {stabilizationWindowSeconds: 60}}
EOF
$K -n $NS rollout status deploy/slice-api --timeout=120s
$K -n $NS get deploy,svc,hpa,pods -o wide
