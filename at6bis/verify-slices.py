#!/usr/bin/env python3
"""AT6-bis : verifie chaque session PDU de vm-ran : slice (par sous-reseau), ping vers la passerelle de sa slice
via l'interface uesimtun, et isolation (ping vers la passerelle d'une AUTRE slice depuis cette interface).
Affiche un resume OK/KO ; detail brut sur la sortie d'erreur."""
import yaml, ipaddress, subprocess, re, sys, datetime
cat = yaml.safe_load(open("/etc/6g/slices.yaml"))["slices"]
out = subprocess.run(["ip", "-o", "-4", "addr", "show"], capture_output=True, text=True).stdout
tuns = re.findall(r"\d+: (uesimtun\d+)\s+inet (\S+)/", out)
def slice_of(ip):
    for s in cat:
        if ipaddress.ip_address(ip) in ipaddress.ip_network(s["subnet"]): return s
def ping(dev, dst, n=5):
    r = subprocess.run(["ping", "-I", dev, "-c", str(n), "-i", "0.2", "-W", "1", dst], capture_output=True, text=True)
    print(r.stdout, file=sys.stderr)
    m = re.search(r"(\d+)% packet loss", r.stdout); a = re.search(r"= [\d.]+/([\d.]+)/", r.stdout)
    return (int(m.group(1)) if m else 100), (float(a.group(1)) if a else None)
print("date", datetime.datetime.utcnow().isoformat() + "Z")
print(f"{'tun':11} {'ip':11} {'slice':6} {'sst/sd':10} {'perte%':6} {'rtt_ms':7} isolation")
ok = 0
for dev, ip in sorted(tuns, key=lambda t: int(t[0][8:])):
    s = slice_of(ip); loss, rtt = ping(dev, s["gw"])
    other = next(x for x in cat if x["id"] != s["id"])
    l2, _ = ping(dev, other["gw"], 3)
    iso = "OK (autre slice injoignable)" if l2 == 100 else f"KO ({other['name']} joignable)"
    good = loss == 0 and l2 == 100; ok += good
    print(f"{dev:11} {ip:11} {s['name']:6} {str(s['sst'])+'/'+str(s.get('sd','-')):10} {loss:<6} {rtt!s:7} {iso}")
print(f"RESUME {ok}/{len(tuns)} sessions OK ; slices couvertes : {len({slice_of(ip)['id'] for _, ip in tuns})}/{len(cat)}")
