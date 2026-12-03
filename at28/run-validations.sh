#!/usr/bin/env bash
# Enchainement des validations sur le reseau reel (une seule experience a la fois sur la cellule) :
# AT20 scenarios S1..S5 x2, AT22 --apply (crise), AT28 demonstration x2.
set -euo pipefail
D=$(date +%Y%m%d_%H%M)
true
while tmux has-session -t at22 2>/dev/null; do sleep 10; done
echo "== AT20 scenarios $(date -u +%T)"
python3 ~/6G/at20v2/run_scenarios.py ~/6G/at20v2/captures/scenarios_$D 2
echo "== AT22 apply $(date -u +%T)"
cd ~/6G/at22v2 && python3 run_at22v2.py captures/apply_crise_$D --scenario crise --p 1 --seed 1 --apply
for r in 1 2; do
  echo "== AT28 r$r $(date -u +%T)"
  python3 ~/6G/at28/at28_demo.py ~/6G/at28/captures/demo_${D}_r$r --phase 25 $([ $r = 1 ] && echo --qaoa)
  sleep 10
done
echo "FIN VALIDATIONS $(date -u +%T)"
