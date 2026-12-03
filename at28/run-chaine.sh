#!/usr/bin/env bash
# Chaine apres redemarrage des VM (04/12/2026) : mode dynamique x3 (controleur v2), puis validations
# AT20 scenarios x2, AT22 --apply, AT28 x2. Une seule experience a la fois sur la cellule.
set -euo pipefail
D=$HOME/6G/at6bis/captures/campagne_20261204f_dynamique_v2
mkdir -p "$D"
for r in 1 2 3; do
  echo "== dynamic r$r $(date -u +%FT%TZ)" | tee -a "$D/campagne.log"
  python3 ~/6G/at6bis/at6bis_experiment.py dynamic "$D/dynamic_r$r" 30 | tee -a "$D/campagne.log"
  sleep 5
done
python3 ~/6G/at6bis/analyse_campagne.py "$D" > /dev/null
echo "FIN DYNAMIQUE $(date -u +%T)"
sed -i 's|^while ! grep -q .*at6camp_e.log.*$|true|' ~/6G/at28/run-validations.sh
bash ~/6G/at28/run-validations.sh
