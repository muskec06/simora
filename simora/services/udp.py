# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""UDP services (S2-02): SNTP and DNS answered by the runner; DHCP for the W5500 part (S2-08).

Services register a handler per (address, port) in a UdpHandlers table. Two ways reach the table:
  - QEMU (UdpNet below): Ethernet frames through the runner;
  - the W5500 model (models/w5500.py): its UDP sockets call the handlers directly.

QEMU's user network (slirp) forwards only TCP to the runner (guestfwd), so UDP takes another path: two QEMU
filter-redirectors put the guest's Ethernet frames through this process. Frames to a UDP service (and ARP for
its address) are answered here and injected towards the guest; every other frame goes back to slirp untouched.

  guest --frames--> [filter-redirector queue=rx, outdev=tz-udp-out, indev=tz-udp-back] --> slirp
  guest <--replies-- [filter-redirector queue=tx, indev=tz-udp-in] <-- slirp

QEMU's redirector framing on each chardev: a 4-byte big-endian length, then the frame (no vnet header).
"""
import socket
import struct
import threading
import time
from datetime import datetime

from . import GUEST_IP

DNS_IP = "10.0.2.3"                 # slirp's DNS address (handed out by its DHCP)
NTP_EPOCH = 2208988800              # seconds from 1900-01-01 to 1970-01-01


def slirp_mac(ip: bytes) -> bytes:
    """The MAC slirp answers ARP with for its own addresses: 52:55 followed by the IPv4 address."""
    return b"\x52\x55" + ip


def ip_checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    s = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def udp_frame(dst_mac: bytes, src_ip: bytes, dst_ip: bytes, sport: int, dport: int, payload: bytes) -> bytes:
    udp = struct.pack("!HHHH", sport, dport, 8 + len(payload), 0) + payload   # checksum 0: none (IPv4)
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 0, 0x4000, 64, 17, 0, src_ip, dst_ip)
    ip = ip[:10] + struct.pack("!H", ip_checksum(ip)) + ip[12:]
    return dst_mac + slirp_mac(src_ip) + b"\x08\x00" + ip + udp


class UdpHandlers:
    """The services' table: (ip bytes, port) -> fn(payload) -> reply payload, (payload, source ip) or None."""

    def __init__(self):
        self.handlers = {}

    def push(self, src: tuple, payload: bytes) -> bool:
        """A datagram from a service (ip bytes, port) to the device that last wrote to it; False when no device
        has written to it yet. Only the QEMU frame path can do this (ESP-NOW, S2-12)."""
        return False

    def close(self):
        pass


class UdpNet(UdpHandlers):
    """The frame path between QEMU and the UDP services. QEMU connects to the three listening sockets."""

    def __init__(self):
        super().__init__()
        self.lsocks = {}
        for name in ("out", "back", "in"):
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            s.listen(1)
            s.settimeout(30)
            self.lsocks[name] = s
        self.socks = {}
        self.lock = threading.Lock()
        self.closed = False
        self.clients = {}   # (service ip, port) -> (device mac, device ip, device port): who to push() to

    def port(self, name: str) -> int:
        return self.lsocks[name].getsockname()[1]

    def qemu_args(self, netdev: str) -> list:
        args = []
        for name in ("out", "back", "in"):
            args += ["-chardev", f"socket,id=tz-udp-{name},host=127.0.0.1,port={self.port(name)},nodelay=on"]
        return args + [
            "-object", f"filter-redirector,id=tz-udp-r1,netdev={netdev},queue=rx,outdev=tz-udp-out,indev=tz-udp-back",
            "-object", f"filter-redirector,id=tz-udp-r2,netdev={netdev},queue=tx,indev=tz-udp-in"]

    def accept(self):
        """After QEMU started: take its three connections, then relay frames in a thread."""
        for name, s in self.lsocks.items():
            self.socks[name], _ = s.accept()
            s.close()
            self.socks[name].setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        threading.Thread(target=self._relay, daemon=True).start()

    def _send(self, name: str, frame: bytes):
        with self.lock:
            self.socks[name].sendall(struct.pack("!I", len(frame)) + frame)

    def _read(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.socks["out"].recv(n - len(buf))
            if not chunk:
                raise EOFError
            buf += chunk
        return buf

    def _relay(self):
        try:
            while True:
                (n,) = struct.unpack("!I", self._read(4))
                frame = self._read(n)
                if not self._handle(frame):
                    self._send("back", frame)
        except (EOFError, OSError):
            pass

    def _handle(self, frame: bytes) -> bool:
        if len(frame) < 42:
            return False
        etype = frame[12:14]
        if etype == b"\x08\x06":   # ARP request for a service address: answer as slirp would
            op, sha, spa, tpa = struct.unpack("!6xH6s4s6x4s", frame[14:42])
            if op == 1 and any(ip == tpa for ip, _ in self.handlers):
                arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 2, slirp_mac(tpa), tpa, sha, spa)
                self._send("in", sha + slirp_mac(tpa) + b"\x08\x06" + arp)
                return True
            return False
        if etype != b"\x08\x00" or frame[23] != 17:
            return False
        ihl = (frame[14] & 0x0F) * 4
        src_ip, dst_ip = frame[26:30], frame[30:34]
        u = 14 + ihl
        sport, dport, length = struct.unpack("!HHH", frame[u:u + 6])
        fn = self.handlers.get((dst_ip, dport))
        if not fn:
            return False
        self.clients[(dst_ip, dport)] = (frame[6:12], src_ip, sport)
        reply = fn(frame[u + 8:u + length])
        if isinstance(reply, tuple):
            reply = reply[0]
        if reply is not None:
            self._send("in", udp_frame(frame[6:12], dst_ip, src_ip, dport, sport, reply))
        return True

    def push(self, src: tuple, payload: bytes) -> bool:
        client = self.clients.get(src)
        if not client or "in" not in self.socks:
            return False
        mac, ip, port = client
        self._send("in", udp_frame(mac, src[0], ip, src[1], port, payload))
        return True

    def close(self):
        for s in list(self.socks.values()) + list(self.lsocks.values()):
            try:
                s.close()
            except OSError:
                pass


class SntpServer:
    """SNTP at GUEST_IP:123: the time is the scenario's start time plus the virtual time since the start."""

    def __init__(self, net: UdpNet, clock, start: str | None = None):
        self.clock = clock
        if start:
            self.start = datetime.fromisoformat(start.replace("Z", "+00:00")).timestamp()
        else:
            self.start = time.time()
        self.requests = []   # dicts: at_s, time (Unix seconds answered)
        net.handlers[(socket.inet_aton(GUEST_IP), 123)] = self._answer

    def _answer(self, data: bytes):
        if len(data) < 48 or data[0] & 7 != 3:   # client mode only
            return None
        now = self.start + self.clock()
        self.requests.append({"at_s": self.clock(), "time": round(now, 3)})
        secs = int(now) + NTP_EPOCH
        frac = int((now % 1) * 2**32)
        ts = struct.pack("!II", secs, frac)
        vn = (data[0] >> 3) & 7
        head = struct.pack("!BBbb", (vn << 3) | 4, 1, 4, -20) + struct.pack("!II", 0, 0) + b"LOCL"
        return head + ts + data[40:48] + ts + ts   # reference, originate (client's transmit), receive, transmit

    def close(self):
        pass


class DnsServer:
    """DNS at slirp's 10.0.2.3:53 (the address its DHCP hands out): A queries for the listed names (every
    name if none are listed) get the services' address, others NXDOMAIN."""

    def __init__(self, net: UdpNet, clock, names=None):
        self.clock = clock
        self.names = {n.lower().rstrip(".") for n in names} if names else None
        self.queries = []    # dicts: at_s, name, answer
        net.handlers[(socket.inet_aton(DNS_IP), 53)] = self._answer

    def _answer(self, data: bytes):
        if len(data) < 12:
            return None
        qid, flags, qd = struct.unpack("!HHH", data[:6])
        if flags & 0x8000 or qd != 1:
            return None
        i, labels = 12, []
        while i < len(data) and data[i]:
            labels.append(data[i + 1:i + 1 + data[i]].decode(errors="replace"))
            i += 1 + data[i]
        qend = i + 5
        if qend > len(data):
            return None
        qtype = struct.unpack("!H", data[i + 1:i + 3])[0]
        name = ".".join(labels).lower()
        known = self.names is None or name in self.names
        answer = GUEST_IP if known and qtype == 1 else None
        self.queries.append({"at_s": self.clock(), "name": name, "answer": answer})
        rcode = 0 if known else 3
        head = struct.pack("!HHHHHH", qid, 0x8180 | rcode, 1, 1 if answer else 0, 0, 0)
        body = data[12:qend]
        if answer:
            body += struct.pack("!HHHIH", 0xC00C, 1, 1, 60, 4) + socket.inet_aton(answer)
        return head + body

    def close(self):
        pass


class DhcpServer:
    """DHCP at 255.255.255.255:67 for the W5500 part, handing out what slirp's DHCP gives QEMU guests:
    10.0.2.15/24, gateway 10.0.2.2, DNS 10.0.2.3, a one-day lease. One client (the board) is enough."""

    CLIENT, SERVER, MASK, LEASE_S = "10.0.2.15", "10.0.2.2", "255.255.255.0", 86400

    def __init__(self, net: UdpHandlers, clock):
        self.clock = clock
        self.leases = []   # dicts: at_s, type (DISCOVER/REQUEST), answer (OFFER/ACK/NAK)
        net.handlers[(b"\xff\xff\xff\xff", 67)] = self._answer
        net.handlers[(socket.inet_aton(self.SERVER), 67)] = self._answer   # renewal: unicast to the server

    @staticmethod
    def options(data: bytes) -> dict:
        out, i = {}, 240
        while i < len(data) and data[i] != 255:
            if data[i] == 0:
                i += 1
                continue
            if i + 1 >= len(data):
                break
            out[data[i]] = data[i + 2:i + 2 + data[i + 1]]
            i += 2 + data[i + 1]
        return out

    def _answer(self, data: bytes):
        if len(data) < 240 or data[0] != 1 or data[236:240] != b"\x63\x82\x53\x63":
            return None
        opts = self.options(data)
        mtype = opts.get(53, b"\0")[0]
        if mtype == 1:
            answer, name = 2, "DISCOVER"
        elif mtype == 3:
            want = opts.get(50) or data[12:16]       # requested address, or ciaddr when renewing
            answer = 5 if want == socket.inet_aton(self.CLIENT) else 6
            name = "REQUEST"
        else:
            return None
        self.leases.append({"at_s": self.clock(), "type": name, "answer": {2: "OFFER", 5: "ACK", 6: "NAK"}[answer]})
        yiaddr = socket.inet_aton(self.CLIENT) if answer != 6 else b"\0" * 4
        head = bytes([2, 1, 6, 0]) + data[4:8] + b"\0\0" + data[10:12] + b"\0" * 4 + yiaddr
        head += socket.inet_aton(self.SERVER) + b"\0" * 4 + data[28:44] + b"\0" * 192 + b"\x63\x82\x53\x63"
        opt = bytes([53, 1, answer, 54, 4]) + socket.inet_aton(self.SERVER)
        if answer != 6:
            opt += bytes([1, 4]) + socket.inet_aton(self.MASK) + bytes([3, 4]) + socket.inet_aton(self.SERVER)
            opt += bytes([6, 4]) + socket.inet_aton(DNS_IP) + bytes([51, 4]) + struct.pack("!I", self.LEASE_S)
        return head + opt + b"\xff", self.SERVER

    def close(self):
        pass
