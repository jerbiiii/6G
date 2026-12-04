#!/usr/bin/env bash
# AT26 v2 : 3 executions x (statique, reactif, mapek) sur le scenario AT6-bis. Sur la VM 6g (jumeau 6g-twin actif).
set -euo pipefail
D=$(dirname "$(readlink -f "$0")")
C="$D/captures/campagne_$(date +%Y%m%d_%H%M)"
mkdir -p "$C"
for r in $(seq 1 "${1:-3}"); do
  for m in statique reactif mapek; do
    python3 "$D/mapek.py" "$m" "$C/${m}_r$r"
    sleep 5
  done
done
python3 "$D/mapek.py" analyse "$C"
