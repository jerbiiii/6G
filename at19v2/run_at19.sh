#!/usr/bin/env bash
# AT19 v2 : campagne de controleurs sur le scenario « convoi », convoi lent (RAMPE=20 s) et rapide (RAMPE=5 s).
# Usage : [MODES="reactif predictif statique"] [RAMPES="20 5"] run_at19.sh [runs=3]
# (sur la VM 6g ; sorties dans ~/6G/at19v2/captures/campagne_<date>_rampe<R> ; SEED = numero d'execution)
set -euo pipefail
RUNS=${1:-3}
MODES=${MODES:-"reactif predictif statique"}
RAMPES=${RAMPES:-"20 5"}
D=$(dirname "$(readlink -f "$0")")
STAMP=$(date +%Y%m%d_%H%M)
for R in $RAMPES; do
  C="$D/captures/campagne_${STAMP}_rampe${R}"
  mkdir -p "$C"
  for r in $(seq 1 "$RUNS"); do
    for m in $MODES; do
      SEED=$r RAMPE=$R python3 "$D/at19_mobilite.py" "$m" "$C/${m}_r$r"
      sleep 5
    done
  done
  python3 "$D/at19_mobilite.py" analyse "$C"
done
