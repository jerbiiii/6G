#!/usr/bin/env python3
"""Generateur de trafic leger (remplace iperf3 3.16, dont l'emission cadencee fait de l'attente active :
~90 % d'un vCPU pour 1 Mbit/s, mesure le 03/12/2026).  Emission par rafales toutes les 2 ms (cout CPU
proportionnel au debit, pas au temps), reception avec debit par seconde et pertes UDP (numeros de sequence).
Paquet UDP : 8 octets sequence + 8 octets horodatage emetteur + bourrage."""
import socket, struct, threading, time

TICK = 0.002

class Flow:
    def __init__(self):
        self.stop_ev = threading.Event()
        self.bytes = 0
        self.mbps_now = 0.0
        self.running = True
        self.error = None
        self.t0 = time.time()

    def stop(self):
        self.stop_ev.set()

class UdpSender(Flow):
    def __init__(self, src, dst, dport, mbps, duration, size=1200):
        super().__init__()
        self.args = (src, dst, dport, float(mbps), float(duration), int(size))
        self.rate = float(mbps)   # modifiable a chaud (AT19 : rampe de charge sans couper le flux)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        src, dst, dport, mbps, dur, size = self.args
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind((src, 0))
            pad = b"\0" * (size - 16)
            seq, budget, last, t_end = 0, 0.0, time.time(), time.time() + dur
            sec_b, sec_t = 0, time.time()
            while not self.stop_ev.is_set() and time.time() < t_end:
                now = time.time()
                mbps = self.rate
                budget = min(budget + (now - last) * mbps * 1e6 / 8, max(size, mbps * 1e6 / 8 * 0.05))
                last = now
                while budget >= size:
                    try:
                        s.sendto(struct.pack("!Qd", seq, now) + pad, (dst, dport))
                    except OSError:
                        pass
                    seq += 1
                    budget -= size
                    sec_b += size
                if now - sec_t >= 1.0:
                    self.mbps_now, sec_b, sec_t = round(sec_b * 8 / (now - sec_t) / 1e6, 3), 0, now
                time.sleep(TICK)
            self.sent = seq
        except Exception as e:
            self.error = str(e)
        self.running = False

class TcpSender(Flow):
    def __init__(self, src, dst, dport, mbps, duration):
        super().__init__()
        self.args = (src, dst, dport, float(mbps), float(duration))
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        src, dst, dport, mbps, dur = self.args
        try:
            s = None
            for _ in range(20):                        # le recepteur peut demarrer un peu apres
                try:
                    s = socket.create_connection((dst, dport), timeout=2, source_address=(src, 0))
                    break
                except OSError:
                    time.sleep(0.2)
            if s is None:
                raise RuntimeError("connexion TCP impossible")
            s.settimeout(1.0)
            chunk = b"\0" * 65536
            budget, last, t_end = 0.0, time.time(), time.time() + dur
            while not self.stop_ev.is_set() and time.time() < t_end:
                now = time.time()
                budget = min(budget + (now - last) * mbps * 1e6 / 8, max(65536, mbps * 1e6 / 8 * 0.05))
                last = now
                while budget >= 1460 and not self.stop_ev.is_set():
                    n = int(min(budget, 65536))
                    try:
                        sent = s.send(chunk[:n])
                    except socket.timeout:
                        break
                    budget -= sent
                    self.bytes += sent
                time.sleep(TICK)
            s.close()
        except Exception as e:
            self.error = str(e)
        self.running = False

class UdpSink(Flow):
    def __init__(self, bind_ip, port, duration):
        super().__init__()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
        self.sock.bind((bind_ip, port))
        self.sock.settimeout(0.5)
        self.dur = duration
        self.loss_pct = None
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        t_end = time.time() + self.dur + 3
        sec_b, sec_t, rx, max_seq, min_seq = 0, time.time(), 0, -1, None
        win_rx, win_min, win_max = 0, None, -1
        while not self.stop_ev.is_set() and time.time() < t_end:
            try:
                d, _ = self.sock.recvfrom(65535)
                seq = struct.unpack("!Q", d[:8])[0] if len(d) >= 8 else 0
                rx += 1
                win_rx += 1
                sec_b += len(d)
                max_seq = max(max_seq, seq)
                min_seq = seq if min_seq is None else min(min_seq, seq)
                win_min = seq if win_min is None else min(win_min, seq)
                win_max = max(win_max, seq)
            except socket.timeout:
                pass
            now = time.time()
            if now - sec_t >= 1.0:
                self.mbps_now = round(sec_b * 8 / (now - sec_t) / 1e6, 3)
                if win_min is not None and win_max >= win_min:
                    exp = win_max - win_min + 1
                    self.loss_pct = round(100.0 * max(0, exp - win_rx) / exp, 2)
                else:
                    self.loss_pct = None
                sec_b, sec_t, win_rx, win_min, win_max = 0, now, 0, None, -1
        self.total_loss_pct = round(100.0 * (1 - rx / (max_seq - min_seq + 1)), 2) if min_seq is not None else None
        self.sock.close()
        self.running = False

class TcpSink(Flow):
    def __init__(self, bind_ip, port, duration):
        super().__init__()
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind((bind_ip, port))
        self.srv.listen(4)
        self.srv.settimeout(0.5)
        self.dur = duration
        self.loss_pct = None
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        t_end = time.time() + self.dur + 5
        conn = None
        sec_b, sec_t = 0, time.time()
        while not self.stop_ev.is_set() and time.time() < t_end:
            if conn is None:
                try:
                    conn, _ = self.srv.accept()
                    conn.settimeout(0.5)
                except socket.timeout:
                    pass
            else:
                try:
                    d = conn.recv(262144)
                    if not d:
                        conn.close()
                        conn = None
                    sec_b += len(d)
                except socket.timeout:
                    pass
            now = time.time()
            if now - sec_t >= 1.0:
                self.mbps_now, sec_b, sec_t = round(sec_b * 8 / (now - sec_t) / 1e6, 3), 0, now
        if conn:
            conn.close()
        self.srv.close()
        self.running = False
