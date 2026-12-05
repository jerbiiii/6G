#!/bin/bash
set -euo pipefail
echo "=== Diagnostic VM-RAN ==="
ssh -o StrictHostKeyChecking=no -i ~/.ssh/6g-team-key.pem ubuntu@172.31.34.222 '
    echo "Hostname: $(hostname)"
    echo "--- Interfaces réseau ---"
    ip -br a
    echo "--- Processus UERANSIM ---"
    ps aux | grep -E "nr-gnb|nr-ue" | grep -v grep || echo "Aucun processus UERANSIM en cours"
    echo "--- Sessions tmux ---"
    tmux ls 2>/dev/null || echo "Aucune session tmux"
'
