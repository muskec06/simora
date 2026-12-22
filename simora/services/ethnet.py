# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Ethernet frames to the scenario's services (S2-11): the network behind a W5500 in MACRAW mode.

ESP-IDF's W5500 driver runs the chip as a raw Ethernet MAC (socket 0, MACRAW) and lwIP on the ESP32 does
TCP/IP. The W5500 model hands each frame the firmware sends to EthNet.handle() and asks EthNet.poll() for
frames to deliver. EthNet plays slirp's part (same addresses, so scenarios read the same as on QEMU):
  - ARP: answers for every 10.0.2.x but the device's own address (gateway 10.0.2.2, DNS 10.0.2.3, services
    10.0.2.100), with slirp's MAC 52:55:<ip>;
  - UDP: DHCP (port 67) and the UDP services (sntp, dns) through the runner's handler table;
  - TCP: to a service address (http :80, mqtt :1883) a small proxy: the guest's connection ends here and the
    data goes over a host connection to the service. Other addresses get a reset (closed network).
  - TCP to the device (board.serve): a host connection taken from the model's listener opens a connection to
    the device's port from the gateway 10.0.2.2, as QEMU's hostfwd does; after the device's SYN-ACK it is the
    same proxy in the other direction.
The proxy needs no retransmission: the path to the guest is the model's RX buffer, and poll() only makes
frames that fit in it and in the guest's TCP window. The guest's repeated or early segments get the
current ACK again. Not handled: IP fragments, TCP options beyond MSS, urgent data, ICMP, IPv6.
"""
import random
import select
import socket
import struct

from .udp import ip_checksum, slirp_mac

GUEST = socket.inet_aton("10.0.2.15")
GATEWAY = socket.inet_aton("10.0.2.2")
NET = socket.inet_aton("10.0.2.0")
BROADCAST_MAC = b"\xff" * 6
MSS = 1460
FIN, SYN, RST, PSH, ACK = 0x01, 0x02, 0x04, 0x08, 0x10


def ip_packet(src: bytes, dst: bytes, proto: int, payload: bytes, ident: int = 0) -> bytes:
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), ident & 0xFFFF, 0x4000, 64, proto, 0, src, dst)
    return ip[:10] + struct.pack("!H", ip_checksum(ip)) + ip[12:] + payload


def tcp_segment(src: bytes, dst: bytes, sport: int, dport: int, seq: int, ack: int, flags: int, data: bytes = b"",
                window: int = 65535, mss: bool = False) -> bytes:
    opts = struct.pack("!BBH", 2, 4, MSS) if mss else b""
    off = (20 + len(opts)) // 4
    hdr = struct.pack("!HHIIBBHHH", sport, dport, seq & 0xFFFFFFFF, ack & 0xFFFFFFFF, off << 4, flags,
                      window, 0, 0) + opts
    pseudo = src + dst + struct.pack("!BBH", 0, 6, len(hdr) + len(data))
    csum = ip_checksum(pseudo + hdr + data)
    return hdr[:16] + struct.pack("!H", csum) + hdr[18:] + data


class TcpConn:
    def __init__(self, key, host_sock, isn, guest_isn, guest_mac):
        self.key = key                 # (guest ip, guest port, service ip, service port)
        self.sock = host_sock
        self.snd_una = self.snd_nxt = isn + 1      # our side: after the SYN
        self.rcv_nxt = guest_isn + 1               # what we expect from the guest next
        self.wnd = 0                               # the guest's window
        self.guest_mac = guest_mac
        self.pending = b""                         # read from the service, not yet acknowledged by the guest
        self.host_eof = False                      # the service closed: send FIN when pending is out
        self.fin_sent = False
        self.guest_fin = False
        self.ack_due = False
        self.opening = False                       # we sent the SYN (a connection to the device's server)
        self.served = False                        # a connection to the device's server (board.serve)


class EthNet:
    def __init__(self, udp_handlers: dict, tcp_targets: dict, log=lambda text: None):
        self.udp = udp_handlers        # (ip bytes, port) -> fn(payload) -> reply | (reply, source ip) | None
        self.tcp_targets = tcp_targets  # (ip str, port) -> (host, port)
        self.log = log
        self.conns = {}
        self.out = []                  # frames ready for the guest
        self.ident = 0
        self.expect_reply = False      # data went to a service: its answer is on the way
        self.rng = random.Random(0x7E29)   # fixed: the same sequence numbers in every run
        self.listeners = {}            # device port -> host listening socket (board.serve; the model's)
        self.guest_mac = None          # learned from the device's frames
        self.next_port = 40000         # gateway-side ports of connections to the device

    # --- from the guest ---
    def handle(self, frame: bytes):
        if len(frame) < 14:
            return
        etype = frame[12:14]
        if self.guest_mac is None and frame[6] & 1 == 0:
            self.guest_mac = frame[6:12]
        if etype == b"\x08\x06" and len(frame) >= 42:
            self._arp(frame)
        elif etype == b"\x08\x00" and len(frame) >= 34:
            ihl = (frame[14] & 0x0F) * 4
            total = struct.unpack("!H", frame[16:18])[0]
            ip = frame[14:14 + total]
            if len(ip) < ihl or struct.unpack("!H", ip[6:8])[0] & 0x3FFF:   # fragments: not handled
                return
            src, dst, proto = ip[12:16], ip[16:20], ip[9]
            if proto == 17:
                self._udp(frame[6:12], src, dst, ip[ihl:])
            elif proto == 6:
                self._tcp(frame[6:12], src, dst, ip[ihl:])

    def _ours(self, ip: bytes) -> bool:
        """Addresses the runner answers for: the 10.0.2.0/24 network except the device itself."""
        return ip[:3] == NET[:3] and ip != GUEST and ip[3] not in (0, 255)

    def _arp(self, frame: bytes):
        op, sha, spa, tpa = struct.unpack("!6xH6s4s6x4s", frame[14:42])
        if op == 1 and self._ours(tpa):
            arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 2, slirp_mac(tpa), tpa, sha, spa)
            self.out.append(sha + slirp_mac(tpa) + b"\x08\x06" + arp)

    def _frame(self, dst_mac: bytes, src_ip: bytes, dst_ip: bytes, proto: int, payload: bytes) -> bytes:
        self.ident += 1
        return dst_mac + slirp_mac(src_ip) + b"\x08\x00" + ip_packet(src_ip, dst_ip, proto, payload, self.ident)

    def _udp(self, mac: bytes, src: bytes, dst: bytes, u: bytes):
        if len(u) < 8:
            return
        sport, dport, length = struct.unpack("!HHH", u[:6])
        fn = self.udp.get((dst, dport))
        if not fn:
            return
        reply = fn(u[8:length])
        if reply is None:
            return
        rsrc = dst
        if isinstance(reply, tuple):
            reply, rsrc_text = reply
            rsrc = socket.inet_aton(rsrc_text)
        to_ip, to_mac = src, mac
        if src == b"\0\0\0\0":         # DHCP before the device has an address: broadcast
            to_ip, to_mac = b"\xff" * 4, BROADCAST_MAC
        udp = struct.pack("!HHHH", dport, sport, 8 + len(reply), 0) + reply
        self.out.append(self._frame(to_mac, rsrc, to_ip, 17, udp))

    def _tcp(self, mac: bytes, src: bytes, dst: bytes, t: bytes):
        if len(t) < 20:
            return
        sport, dport, seq, ack, off, flags, wnd = struct.unpack("!HHIIBBH", t[:16])
        data = t[(off >> 4) * 4:]
        key = (src, sport, dst, dport)
        c = self.conns.get(key)
        if flags & RST:
            if c:
                self._drop(c, "reset by the device")
            return
        if c and c.opening:            # our SYN to the device's server: its SYN-ACK
            if flags & SYN and flags & ACK and ack == c.snd_una:
                c.rcv_nxt, c.wnd, c.opening = (seq + 1) & 0xFFFFFFFF, wnd, False
                self.log(f"tcp to the device's port {sport} connected")
                self._send_ack(c)
            return
        if flags & SYN and not flags & ACK:
            if c:                       # the guest repeats its SYN: the SYN-ACK again
                self.out.append(self._frame(mac, dst, src, 6, tcp_segment(dst, src, dport, sport, c.snd_una - 1,
                                                                          c.rcv_nxt, SYN | ACK, mss=True)))
                return
            target = self.tcp_targets.get((socket.inet_ntoa(dst), dport))
            host = None
            if target:
                try:
                    host = socket.create_connection(target, timeout=2)
                    host.setblocking(False)
                    host.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                except OSError:
                    host = None
            if not host:
                self.log(f"tcp {socket.inet_ntoa(dst)}:{dport} refused (no service)")
                self.out.append(self._frame(mac, dst, src, 6, tcp_segment(dst, src, dport, sport, 0, seq + 1, RST | ACK)))
                return
            isn = self.rng.getrandbits(32)
            c = TcpConn(key, host, isn, seq, mac)
            c.wnd = wnd
            self.conns[key] = c
            self.log(f"tcp {socket.inet_ntoa(dst)}:{dport} connected")
            self.out.append(self._frame(mac, dst, src, 6, tcp_segment(dst, src, dport, sport, isn, c.rcv_nxt,
                                                                      SYN | ACK, mss=True)))
            return
        if not c:
            if not flags & RST:         # unknown connection: reset it
                self.out.append(self._frame(mac, dst, src, 6, tcp_segment(dst, src, dport, sport, ack, seq + len(data),
                                                                          RST | ACK)))
            return
        if flags & ACK:
            adv = (ack - c.snd_una) & 0xFFFFFFFF
            in_flight = (c.snd_nxt - c.snd_una) & 0xFFFFFFFF
            if 0 < adv <= in_flight:
                data_acked = adv - (1 if c.fin_sent and ack == c.snd_nxt else 0)   # the FIN counts one
                c.pending = c.pending[data_acked:]
                c.snd_una = ack
            c.wnd = wnd
        if data or flags & FIN:
            if seq == c.rcv_nxt:
                if data:
                    try:
                        c.sock.setblocking(True)
                        c.sock.sendall(data)
                        c.sock.setblocking(False)
                    except OSError:
                        self._drop(c, "service went away", reset=True)
                        return
                    c.rcv_nxt = (c.rcv_nxt + len(data)) & 0xFFFFFFFF
                    if not c.served:   # the device's server replying or pushing (WebSocket): no answer comes
                        self.expect_reply = True
                if flags & FIN and not c.guest_fin:
                    c.guest_fin = True
                    c.rcv_nxt = (c.rcv_nxt + 1) & 0xFFFFFFFF
                    try:
                        c.sock.shutdown(socket.SHUT_WR)
                    except OSError:
                        pass
            c.ack_due = True            # in order: ACK it; repeated or early: the current ACK again
        if c.guest_fin and c.fin_sent and c.snd_una == c.snd_nxt:
            self._send_ack(c)
            self._drop(c, "closed")

    def _drop(self, c: TcpConn, why: str, reset: bool = False):
        if reset:
            src, sport, dst, dport = c.key
            self.out.append(self._frame(c.guest_mac, dst, src, 6, tcp_segment(dst, src, dport, sport, c.snd_nxt,
                                                                              c.rcv_nxt, RST | ACK)))
        try:
            c.sock.close()
        except OSError:
            pass
        self.conns.pop(c.key, None)
        self.log(f"tcp {socket.inet_ntoa(c.key[2])}:{c.key[3]} {why}")

    def _send_ack(self, c: TcpConn, flags: int = ACK, data: bytes = b""):
        src, sport, dst, dport = c.key
        self.out.append(self._frame(c.guest_mac, dst, src, 6, tcp_segment(dst, src, dport, sport, c.snd_nxt,
                                                                          c.rcv_nxt, flags, data)))
        c.ack_due = False

    def _accept(self):
        """Connections waiting on a served port become connections to the device (needs its address and MAC)."""
        if not self.guest_mac:
            return
        for port, ls in self.listeners.items():
            try:
                host, _ = ls.accept()
            except (BlockingIOError, OSError):
                continue
            host.setblocking(False)
            host.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            eph, self.next_port = self.next_port, self.next_port + 1 if self.next_port < 60999 else 40000
            isn = self.rng.getrandbits(32)
            c = TcpConn((GUEST, port, GATEWAY, eph), host, isn, 0, self.guest_mac)
            c.opening = c.served = True
            self.conns[c.key] = c
            self.out.append(self._frame(self.guest_mac, GATEWAY, GUEST, 6,
                                        tcp_segment(GATEWAY, GUEST, eph, port, isn, 0, SYN, mss=True)))

    # --- to the guest ---
    def poll(self, room: int) -> list:
        """Frames for the guest that fit in `room` bytes of the model's RX buffer (each frame takes its
        length + 2). Reads what the services sent and turns it into segments within the guest's window."""
        self._accept()
        for c in list(self.conns.values()):
            if c.opening:
                continue
            if not c.host_eof:
                try:
                    while len(c.pending) < 65536:
                        chunk = c.sock.recv(4096)
                        if not chunk:
                            c.host_eof = True
                            break
                        c.pending += chunk
                except BlockingIOError:
                    pass
                except OSError:
                    c.host_eof = True
            in_flight = (c.snd_nxt - c.snd_una) & 0xFFFFFFFF
            data_in_flight = in_flight - (1 if c.fin_sent and in_flight else 0)
            new = c.pending[data_in_flight:] if not c.fin_sent else b""
            while new and in_flight < c.wnd:
                k = min(len(new), MSS, c.wnd - in_flight)
                self._send_ack(c, ACK | PSH, new[:k])
                c.snd_nxt = (c.snd_nxt + k) & 0xFFFFFFFF
                in_flight += k
                data_in_flight += k
                new = new[k:]
            if c.host_eof and not c.fin_sent and data_in_flight == len(c.pending):
                self._send_ack(c, ACK | FIN)
                c.snd_nxt = (c.snd_nxt + 1) & 0xFFFFFFFF
                c.fin_sent = True
            if c.ack_due:
                self._send_ack(c)
        frames, used = [], 0
        while self.out and used + len(self.out[0]) + 2 <= room:
            f = self.out.pop(0)
            frames.append(f)
            used += len(f) + 2
        return frames

    def wait_for_services(self, timeout_s: float):
        """Once after data went to a service: wait (host time, bounded) until one of them has something, so
        the answer reaches the guest on the same poll in every run (see the W5500 model)."""
        if not self.expect_reply:
            return
        self.expect_reply = False
        socks = [c.sock for c in self.conns.values() if not c.host_eof]
        if socks:
            select.select(socks, [], [], timeout_s)

    def close(self):
        for c in list(self.conns.values()):
            try:
                c.sock.close()
            except OSError:
                pass
        self.conns.clear()
