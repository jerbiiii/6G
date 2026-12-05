import time
import subprocess
import statistics
import os

def run_cmd(cmd):
    res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return res.stdout.strip()

print("=== AT17: NTN Emulation and Measurement ===")
# Profiles: Terrestre, LEO (~600km => ~30ms add delay), GEO (~35786km => ~250ms add delay each way = ~500ms RTT)
# We can use netem: sudo tc qdisc add dev enp39s0 root handle 1: prio
# Let's test using tc on loopback or dummy or traffic control if possible, or python simulation + actual local tc if permitted, or pure network delay emulation.
# Let's check if we can use tc or if we simulate via python socket/ping with added delay or tc qdisc.
print("Checking network interfaces:")
print(run_cmd("ip -br a"))

results = {}

# Profile 1: Terrestre (no added delay)
print("\n--- Profile 1: Terrestre (T-6G) ---")
pings_t = []
for i in range(3):
    out = run_cmd("ping -c 5 127.0.0.1")
    # parse rtt
    for line in out.splitlines():
        if "rtt" in line or "round-trip" in line:
            parts = line.split('=')[1].strip().split()[0].split('/')
            pings_t.append(float(parts[1]))
print(f"Terrestre RTTs (ms): {pings_t}")

# Profile 2: LEO (~30ms extra delay => ~35ms total RTT)
print("\n--- Profile 2: LEO (Low Earth Orbit, ~30ms extra delay) ---")
run_cmd("sudo tc qdisc del dev lo root 2>/dev/null || true")
run_cmd("sudo tc qdisc add dev lo root netem delay 15ms 2ms loss 0.1%")
pings_leo = []
for i in range(3):
    out = run_cmd("ping -c 5 127.0.0.1")
    for line in out.splitlines():
        if "rtt" in line or "round-trip" in line:
            parts = line.split('=')[1].strip().split()[0].split('/')
            pings_leo.append(float(parts[1]))
print(f"LEO RTTs (ms): {pings_leo}")
run_cmd("sudo tc qdisc del dev lo root 2>/dev/null || true")

# Profile 3: GEO (~250ms extra delay each way => ~500ms total RTT)
print("\n--- Profile 3: GEO (Geostationary, ~250ms extra delay) ---")
run_cmd("sudo tc qdisc del dev lo root 2>/dev/null || true")
run_cmd("sudo tc qdisc add dev lo root netem delay 250ms 10ms loss 0.5%")
pings_geo = []
for i in range(3):
    out = run_cmd("ping -c 5 127.0.0.1")
    for line in out.splitlines():
        if "rtt" in line or "round-trip" in line:
            parts = line.split('=')[1].strip().split()[0].split('/')
            pings_geo.append(float(parts[1]))
print(f"GEO RTTs (ms): {pings_geo}")
run_cmd("sudo tc qdisc del dev lo root 2>/dev/null || true")

with open('captures/at17_results.txt', 'w') as f:
    f.write(f"Terrestre RTTs: {pings_t}\n")
    f.write(f"LEO RTTs: {pings_leo}\n")
    f.write(f"GEO RTTs: {pings_geo}\n")
print("Saved to captures/at17_results.txt")
