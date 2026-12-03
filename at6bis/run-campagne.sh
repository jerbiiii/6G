#!/usr/bin/env bash
# AT6-bis : campagne fifo/static/dynamic x N executions (entrelacees pour limiter la derive temporelle)
set -euo pipefail
N=${1:-2}; PH=${2:-30}; D=${3:-$HOME/6G/at6bis/captures/campagne_$(date +%Y%m%d_%H%M)}
mkdir -p "$D"; cd "$(dirname "$0")"
for r in $(seq 1 "$N"); do for m in fifo static dynamic; do
  echo "== $m r$r $(date -u +%FT%TZ)" | tee -a "$D/campagne.log"
  python3 at6bis_experiment.py "$m" "$D/${m}_r$r" "$PH" | tee -a "$D/campagne.log"
  sleep 5
done; done
curl -s -XPOST "$(python3 -c "import yaml;print(yaml.safe_load(open(\"/etc/6g/agents.yaml\"))[\"upf\"])")/cell" -d "{\"mode\":\"none\"}" >/dev/null
echo "FIN $(date -u +%FT%TZ) $D" | tee -a "$D/campagne.log"
