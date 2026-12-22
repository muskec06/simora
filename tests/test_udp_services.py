# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""UDP services (S2-02): frames, SNTP and DNS answers, without QEMU."""
import socket
import struct

from simora.services import GUEST_IP
from simora.services.udp import NTP_EPOCH, DnsServer, SntpServer, UdpNet, ip_checksum, udp_frame

GUEST_MAC = bytes.fromhex("020000000001")
GUEST = socket.inet_aton("10.0.2.15")


class Net(UdpNet):
    def __init__(self):   # no sockets: frames sent are collected
        self.handlers, self.sent, self.clients, self.socks = {}, [], {}, {"in": None}

    def _send(self, name, frame):
        self.sent.append((name, frame))


def guest_udp(dst_ip: str, dport: int, payload: bytes) -> bytes:
    f = udp_frame(b"\x52\x55" + socket.inet_aton(dst_ip), GUEST, socket.inet_aton(dst_ip), 4000, dport, payload)
    return f[:6] + GUEST_MAC + f[12:]   # from the guest's MAC


def test_frame_checksum_and_layout():
    f = udp_frame(GUEST_MAC, socket.inet_aton(GUEST_IP), GUEST, 123, 4000, b"x" * 5)
    assert f[:6] == GUEST_MAC and f[6:12] == b"\x52\x55" + socket.inet_aton(GUEST_IP)
    assert ip_checksum(f[14:34]) == 0
    assert struct.unpack("!HHH", f[34:40]) == (123, 4000, 13)


def test_sntp_answer():
    net = Net()
    sntp = SntpServer(net, lambda: 2.5, "2026-11-20T09:00:00Z")
    req = bytes([0x23]) + bytes(39) + b"ORIGINAL"
    assert net._handle(guest_udp(GUEST_IP, 123, req))
    name, frame = net.sent[0]
    assert name == "in" and frame[:6] == GUEST_MAC
    data = frame[42:]
    assert data[0] & 7 == 4 and data[1] == 1 and data[24:32] == b"ORIGINAL"
    secs = struct.unpack("!I", data[40:44])[0] - NTP_EPOCH
    assert secs == 1795165202   # 2026-11-20T09:00:02Z
    assert sntp.requests[0]["at_s"] == 2.5


def test_dns_names_and_nxdomain():
    net = Net()
    dns = DnsServer(net, lambda: 1.0, ["pool.ntp.org"])

    def query(name, qtype=1):
        q = struct.pack("!HHHHHH", 7, 0x0100, 1, 0, 0, 0)
        q += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0" + struct.pack("!HH", qtype, 1)
        net.sent.clear()
        assert net._handle(guest_udp("10.0.2.3", 53, q))
        return net.sent[0][1][42:]

    a = query("pool.ntp.org")
    assert struct.unpack("!HHHH", a[:8]) == (7, 0x8180, 1, 1) and a[-4:] == socket.inet_aton(GUEST_IP)
    assert struct.unpack("!H", query("example.com")[2:4])[0] & 0xF == 3
    assert struct.unpack("!HHHH", query("pool.ntp.org", 28)[:8])[3] == 0   # AAAA: no answer
    assert [q["name"] for q in dns.queries] == ["pool.ntp.org", "example.com", "pool.ntp.org"]


def test_arp_for_service_address_and_passthrough():
    net = Net()
    SntpServer(net, lambda: 0.0, None)
    arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 1, GUEST_MAC, GUEST, bytes(6), socket.inet_aton(GUEST_IP))
    assert net._handle(b"\xff" * 6 + GUEST_MAC + b"\x08\x06" + arp)
    reply = net.sent[0][1]
    assert reply[:6] == GUEST_MAC and reply[22:28] == b"\x52\x55" + socket.inet_aton(GUEST_IP)
    assert not net._handle(guest_udp("10.0.2.2", 9999, b"other"))   # not a service: back to slirp


def test_espnow_hello_send_ack_and_push():
    from simora.services.espnow import EspNowService
    net = Net()
    n = EspNowService(net, lambda: 1.25, peers=["24:6f:28:aa:bb:cc"])
    me = bytes.fromhex("246f28010203")
    assert not n.send("24:6f:28:aa:bb:cc", "early")          # nobody listens yet
    assert net._handle(guest_udp(GUEST_IP, 7700, b"H" + me))  # hello: no answer
    assert net.sent == [] and n.device == me
    peer, other = bytes.fromhex("246f28aabbcc"), bytes.fromhex("246f28999999")
    net._handle(guest_udp(GUEST_IP, 7700, b"S" + peer + me + b"ping"))
    assert net.sent[-1][1][42:] == b"A" + peer               # a peer in range acknowledges
    sent = len(net.sent)
    net._handle(guest_udp(GUEST_IP, 7700, b"S" + other + me + b"lost"))
    net._handle(guest_udp(GUEST_IP, 7700, b"S" + b"\xff" * 6 + me + b"all"))
    assert len(net.sent) == sent                              # no ack: not in range / broadcast
    assert [(p["to"], p["data"], p["acked"]) for p in n.packets] == [
        ("24:6f:28:aa:bb:cc", "ping", True), ("24:6f:28:99:99:99", "lost", False), ("broadcast", "all", False)]
    assert n.send("24:6f:28:aa:bb:cc", "hello")              # pushed to the device's port
    f = net.sent[-1][1]
    assert f[:6] == GUEST_MAC and f[34:36] == struct.pack("!H", 7700) and f[36:38] == struct.pack("!H", 4000)
    assert f[42:] == b"D" + peer + b"hello"
