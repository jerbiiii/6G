#!/usr/bin/env bash
# AT6-bis : demarre la gNB 6G (8 slices) et les UE par slice dans tmux sur vm-ran. Idempotent.
# Usage : start-ran-6g.sh [start|stop|status]
set -euo pipefail
U=${UERANSIM:-$HOME/UERANSIM}; C=$U/config; L=$HOME/6g/logs; mkdir -p "$L"
UES=$(ls "$C"/slices/ue-*.yaml | xargs -n1 basename | sed 's/\.yaml$//')
case "${1:-start}" in
start)
  tmux has-session -t gnb6g 2>/dev/null || { tmux new -d -s gnb6g "cd $U && ./build/nr-gnb -c config/gnb-6g.yaml 2>&1 | tee $L/gnb.log"; sleep 3; }
  for u in $UES; do
    tmux has-session -t "$u" 2>/dev/null || tmux new -d -s "$u" "cd $U && sudo ./build/nr-ue -c config/slices/$u.yaml 2>&1 | tee $L/$u.log"
    sleep 1
  done ;;
stop)
  for u in $UES gnb6g; do tmux kill-session -t "$u" 2>/dev/null || true; done ;;
status) ;;
esac
sleep 2
tmux ls 2>/dev/null || true
ip -br a | grep uesimtun || echo "aucune uesimtun"
