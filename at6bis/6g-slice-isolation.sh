#!/usr/bin/env bash
# AT6-bis : isolation inter-slices sur l'UPF (nftables, table dediee "inet slice_iso" : supprimable sans toucher au reste).
# Un paquet entrant par la tun d'une slice vers le sous-reseau (ou la passerelle) d'une AUTRE slice est rejete et compte.
# Usage : 6g-slice-isolation.sh apply|remove|show   [catalogue, defaut /etc/6g/slices.yaml]
set -euo pipefail
ACT=${1:-show}; CONF=${2:-/etc/6g/slices.yaml}
case "$ACT" in
remove) nft delete table inet slice_iso 2>/dev/null || true; echo "table slice_iso supprimee";;
show) nft list table inet slice_iso 2>/dev/null || echo "table slice_iso absente";;
apply)
  RULES=$(python3 - "$CONF" <<'PY'
import sys, yaml
sl = yaml.safe_load(open(sys.argv[1]))["slices"]
allnets = ", ".join(s["subnet"] for s in sl)
print("table inet slice_iso {")
print("  set slice_nets { type ipv4_addr; flags interval; elements = { %s } }" % allnets)
for hook in ("input", "forward"):
    print("  chain %s { type filter hook %s priority -10; policy accept;" % (hook, hook))
    for s in sl:
        print('    iifname "%s" ip daddr @slice_nets ip daddr != %s counter drop comment "iso-%s"' % (s["dev"], s["subnet"], s["name"]))
    print("  }")
print("}")
PY
)
  nft delete table inet slice_iso 2>/dev/null || true
  echo "$RULES" | nft -f -
  echo "table slice_iso appliquee ($(echo "$RULES" | grep -c ' drop ') regles)";;
*) echo "usage: $0 apply|remove|show" >&2; exit 2;;
esac
