#!/usr/bin/env bash
# AT18 v2 : 3 convois (graines 1..3) x 3 modes (reactif, at18, oracle) sur la plateforme reelle. Sur la VM 6g.
set -euo pipefail
D=$(dirname "$(readlink -f "$0")")
C="$D/captures/campagne_$(date +%Y%m%d_%H%M)"
mkdir -p "$C"
for s in ${SEEDS:-1 2 3}; do
  for m in reactif at18 oracle; do
    SEED=$s python3 "$D/at18_convoi.py" "$m" "$C/${m}_s$s"
    sleep 5
  done
done
python3 "$D/at18_convoi.py" analyse "$C"
