#!/usr/bin/env bash
# AT6-bis : cree les interfaces tun des 8 slices sur l'UPF (lu depuis slices.yaml), active le routage et le NAT.
# Idempotent. Appele par l'unite systemd 6g-slices-tun.service avant open5gs-upfd.
set -euo pipefail
CONF=${1:-/etc/6g/slices.yaml}
WAN=$(ip route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="dev"){print $(i+1); exit}}')
[ -n "$WAN" ] || { echo "interface de sortie introuvable" >&2; exit 1; }
sysctl -qw net.ipv4.ip_forward=1
python3 - "$CONF" <<'PY' | while read -r dev gw prefix subnet; do
import sys, yaml, ipaddress
c = yaml.safe_load(open(sys.argv[1]))
for s in c["slices"]:
    n = ipaddress.ip_network(s["subnet"])
    print(s["dev"], s["gw"], n.prefixlen, s["subnet"])
PY
  ip link show "$dev" >/dev/null 2>&1 || ip tuntap add name "$dev" mode tun
  ip addr show dev "$dev" | grep -q "inet $gw/" || ip addr add "$gw/$prefix" dev "$dev"
  ip link set "$dev" up
  iptables -t nat -C POSTROUTING -s "$subnet" -o "$WAN" -j MASQUERADE 2>/dev/null || \
    iptables -t nat -A POSTROUTING -s "$subnet" -o "$WAN" -j MASQUERADE
  iptables -C INPUT -i "$dev" -j ACCEPT 2>/dev/null || iptables -I INPUT -i "$dev" -j ACCEPT
  iptables -C FORWARD -i "$dev" -j ACCEPT 2>/dev/null || iptables -I FORWARD -i "$dev" -j ACCEPT
  echo "OK $dev $gw/$prefix"
done
