#!/usr/bin/env python3
"""
AT21 - Collecteur de métriques réseau réelles
Collecte toutes les 30s et insère dans la blockchain via l'API REST
"""
import json
import subprocess
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

API_BASE = "http://localhost:8021"
VMCP_IP = "172.31.47.81"
VMRAN_IP = "172.31.34.222"
UPF_GW = "10.45.0.1"
INTERVAL = 30
SSH_KEY = "/home/ubuntu/.ssh/6g-team-key.pem"


def post_json(endpoint, payload):
    """POST JSON vers l'API blockchain locale."""
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{API_BASE}{endpoint}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read())
    except Exception as e:
        print(f"[ERR] POST {endpoint}: {e}")
        return None


def ping_upf():
    """Ping UPF gateway — retourne latence en ms ou None."""
    try:
        out = subprocess.check_output(
            ["ping", "-c", "3", "-W", "2", "-I", "ogstun", UPF_GW],
            stderr=subprocess.DEVNULL, timeout=10
        ).decode()
        for line in out.splitlines():
            if "avg" in line or "rtt" in line:
                # format: rtt min/avg/max/mdev = x/y/z/w ms
                parts = line.split("=")[-1].strip().split("/")
                return float(parts[1])
    except Exception:
        pass
    # Fallback sans interface
    try:
        out = subprocess.check_output(
            ["ping", "-c", "3", "-W", "2", UPF_GW],
            stderr=subprocess.DEVNULL, timeout=10
        ).decode()
        for line in out.splitlines():
            if "avg" in line or "rtt" in line:
                parts = line.split("=")[-1].strip().split("/")
                return float(parts[1])
    except Exception:
        pass
    return None


def kubectl_top_nodes():
    """kubectl top nodes via ssh sur vmcp — retourne liste de dicts."""
    try:
        cmd = [
            "ssh", "-o", "StrictHostKeyChecking=no",
            "-o", "ConnectTimeout=5",
            "-i", SSH_KEY,
            f"ubuntu@{VMCP_IP}",
            "sudo k3s kubectl top nodes --no-headers 2>/dev/null"
        ]
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=15).decode()
        nodes = []
        for line in out.strip().splitlines():
            parts = line.split()
            if len(parts) >= 5:
                nodes.append({
                    "name": parts[0],
                    "cpu": parts[1],
                    "cpu_pct": parts[2],
                    "mem": parts[3],
                    "mem_pct": parts[4]
                })
        return nodes
    except Exception as e:
        print(f"[WARN] kubectl top nodes: {e}")
        return []


def count_ue_tunnels():
    """Compte les interfaces uesimtun actives sur vmran via ssh."""
    try:
        cmd = [
            "ssh", "-o", "StrictHostKeyChecking=no",
            "-o", "ConnectTimeout=5",
            "-i", SSH_KEY,
            f"ubuntu@{VMRAN_IP}",
            "ip -br a | grep uesimtun | wc -l"
        ]
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=10).decode()
        return int(out.strip())
    except Exception as e:
        print(f"[WARN] count ue tunnels: {e}")
        return -1


def collect_once():
    ts = datetime.now(timezone.utc).isoformat()
    print(f"\n[{ts}] Collecte...")

    # 1. Latence UPF
    latency = ping_upf()
    if latency is not None:
        r = post_json("/log_metric", {
            "metric_name": "upf_latency_ms",
            "value": latency,
            "unit": "ms",
            "source": "ping",
            "node": "6g->ogstun->UPF"
        })
        print(f"  Latence UPF: {latency}ms → bloc #{r.get('block_index','?') if r else 'err'}")
    else:
        print("  Latence UPF: indisponible (ogstun down?)")

    # 2. kubectl top nodes
    nodes = kubectl_top_nodes()
    for n in nodes:
        r = post_json("/log_metric", {
            "metric_name": "node_resources",
            "value": {"cpu": n["cpu"], "cpu_pct": n["cpu_pct"],
                      "mem": n["mem"], "mem_pct": n["mem_pct"]},
            "unit": "k3s_top",
            "source": "kubectl_top",
            "node": n["name"]
        })
        print(f"  Node {n['name']}: CPU={n['cpu_pct']} MEM={n['mem_pct']} → bloc #{r.get('block_index','?') if r else 'err'}")

    if not nodes:
        # Métriques locales fallback
        try:
            with open("/proc/loadavg") as f:
                load = f.read().split()[0]
            r = post_json("/log_metric", {
                "metric_name": "host_load1",
                "value": float(load),
                "unit": "load_avg",
                "source": "proc",
                "node": "6G-team"
            })
            print(f"  Load avg: {load} → bloc #{r.get('block_index','?') if r else 'err'}")
        except Exception:
            pass

    # 3. UE actifs
    nb_ue = count_ue_tunnels()
    r = post_json("/log_metric", {
        "metric_name": "active_ue_count",
        "value": nb_ue,
        "unit": "count",
        "source": "ssh_vmran",
        "node": "vmran"
    })
    print(f"  UE actifs: {nb_ue} → bloc #{r.get('block_index','?') if r else 'err'}")

    # 4. Décision simulée AMF (toutes les 3 cycles)
    collect_once._cycle = getattr(collect_once, '_cycle', 0) + 1
    if collect_once._cycle % 3 == 0:
        r = post_json("/log_decision", {
            "component": "AMF",
            "decision": "slice_rebalance",
            "target": f"UE_batch_{collect_once._cycle}",
            "reason": f"load_check cycle {collect_once._cycle}"
        })
        print(f"  Decision AMF → bloc #{r.get('block_index','?') if r else 'err'}")


def main():
    print("[AT21-collector] Démarrage collecteur. Intervalle: 30s")
    # Attente API disponible
    for _ in range(10):
        try:
            urllib.request.urlopen(f"{API_BASE}/health", timeout=3)
            print("[AT21-collector] API disponible")
            break
        except Exception:
            print("[AT21-collector] Attente API...")
            time.sleep(3)

    while True:
        try:
            collect_once()
        except Exception as e:
            print(f"[ERR] collect_once: {e}")
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
