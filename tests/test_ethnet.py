# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""W5500 MACRAW + EthNet (S2-11): raw frames from the device answered like slirp: ARP, DHCP, TCP proxy."""
import socket
import struct
import threading
import time

from simora.services import GUEST_IP
from simora.services.ethnet import ACK, FIN, PSH, SYN, ip_packet, tcp_segment
from simora.services.udp import DhcpServer, UdpHandlers

from test_w5500 import Chip, dhcp_packet

DEV_MAC = bytes.fromhex("020000a1b2c3")
DEV_IP = socket.inet_aton("10.0.2.15")
SVC_IP = socket.inet_aton(GUEST_IP)


def macraw(handlers=None, tcp=None):
    c = Chip()
    c.m.attach_network(tcp or {}, (handlers or UdpHandlers()).handlers, lambda: 0.0)
    c.w(0x1E, c.sock(0), [16])                 # socket 0: 16 KB RX/TX, as ESP-IDF's driver sets
    c.w(0x1F, c.sock(0), [16])
    c.w(0x00, c.sock(0), [0x84])               # MACRAW + MAC filter
    c.w(0x01, c.sock(0), [0x01])
    assert c.r(0x03, c.sock(0)) == b"\x42"
    return c


def frames(c) -> list:
    """All frames in socket 0's RX buffer (MACRAW: 2-byte length including itself, then the frame)."""
    data, out = c.recv(0), []
    while data:
        n = struct.unpack("!H", data[:2])[0]
        out.append(data[2:n])
        data = data[n:]
    return out


def eth(dst_mac, etype, payload):
    return dst_mac + DEV_MAC + etype + payload


def test_arp_for_gateway_and_services_not_for_the_device():
    c = macraw()
    for target, answered in (("10.0.2.2", True), (GUEST_IP, True), ("10.0.2.15", False)):
        arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 1, DEV_MAC, DEV_IP, b"\0" * 6, socket.inet_aton(target))
        c.send(0, eth(b"\xff" * 6, b"\x08\x06", arp))
        got = frames(c)
        assert bool(got) == answered
        if answered:
            assert got[0][:6] == DEV_MAC and got[0][28:32] == socket.inet_aton(target)
            assert len(got[0]) == 60                       # padded to the minimum frame
            assert got[0][6:12] == b"\x52\x55" + socket.inet_aton(target)


def test_dhcp_discover_gets_an_offer_by_broadcast():
    net = UdpHandlers()
    DhcpServer(net, lambda: 0.0)
    c = macraw(net)
    payload = dhcp_packet(1, b"\x01\x02\x03\x04", DEV_MAC)
    udp = struct.pack("!HHHH", 68, 67, 8 + len(payload), 0) + payload
    c.send(0, eth(b"\xff" * 6, b"\x08\x00", ip_packet(b"\0" * 4, b"\xff" * 4, 17, udp)))
    (f,) = frames(c)
    assert f[:6] == b"\xff" * 6 and f[26:30] == socket.inet_aton("10.0.2.2")
    body = f[42:]
    assert socket.inet_ntoa(body[16:20]) == "10.0.2.15" and DhcpServer.options(body)[53] == b"\x02"


def tcp_frame(seq, ack, flags, data=b"", sport=50000, dport=80):
    return eth(b"\x52\x55" + SVC_IP, b"\x08\x00", ip_packet(DEV_IP, SVC_IP, 6, tcp_segment(
        DEV_IP, SVC_IP, sport, dport, seq, ack, flags, data, window=5744)))


def parse_tcp(f):
    ip = f[14:14 + struct.unpack("!H", f[16:18])[0]]   # IP total length: the frame may carry padding
    t = ip[(ip[0] & 0x0F) * 4:]
    _, _, seq, ack, off, flags = struct.unpack("!HHIIBB", t[:14])
    return seq, ack, flags, t[(off >> 4) * 4:]


def test_tcp_proxy_request_reply_and_close():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    got = {}

    def serve():
        conn, _ = srv.accept()
        got["req"] = conn.recv(100)
        conn.sendall(b"HTTP/1.0 200 OK\r\n\r\nhello")
        conn.close()

    threading.Thread(target=serve, daemon=True).start()
    c = macraw(tcp={(GUEST_IP, 80): srv.getsockname()})
    c.send(0, tcp_frame(1000, 0, SYN))
    (synack,) = frames(c)
    sseq, sack, sflags, _ = parse_tcp(synack)
    assert sflags == SYN | ACK and sack == 1001
    c.send(0, tcp_frame(1001, sseq + 1, ACK))
    c.send(0, tcp_frame(1001, sseq + 1, ACK | PSH, b"GET / HTTP/1.0\r\n\r\n"))
    data, fin_seq, deadline = b"", None, time.monotonic() + 2
    while time.monotonic() < deadline and fin_seq is None:
        for f in frames(c):
            seq, ack, flags, payload = parse_tcp(f)
            data += payload
            if flags & FIN:
                fin_seq = seq + len(payload)
        time.sleep(0.01)
    assert got["req"] == b"GET / HTTP/1.0\r\n\r\n"
    assert data == b"HTTP/1.0 200 OK\r\n\r\nhello"
    assert ack == 1001 + 18                    # the request acknowledged
    c.send(0, tcp_frame(1019, fin_seq + 1, ACK | FIN))   # the device closes too
    (last,) = frames(c)
    assert parse_tcp(last)[2] == ACK and parse_tcp(last)[1] == 1020
    assert not c.m.ethnet.conns
    srv.close()


def test_tcp_to_an_address_without_service_is_reset():
    c = macraw()
    c.send(0, tcp_frame(5, 0, SYN, dport=8080))
    (rst,) = frames(c)
    assert parse_tcp(rst)[2] & 0x04


def from_device(seq, ack, flags, data=b"", sport=80, dport=40000):
    gw = socket.inet_aton("10.0.2.2")
    return eth(b"\x52\x55" + gw, b"\x08\x00", ip_packet(DEV_IP, gw, 6, tcp_segment(
        DEV_IP, gw, sport, dport, seq, ack, flags, data, window=5744)))


def served_chip():
    c = macraw()
    free = socket.socket()
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    c.m.attach_serve({80: port})
    return c, port


def test_requests_reach_a_server_on_the_device():
    # board.serve in MACRAW: lwIP on the device listens; EthNet opens the connection from the gateway
    c, port = served_chip()
    arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 1, DEV_MAC, DEV_IP, b"\0" * 6, socket.inet_aton("10.0.2.2"))
    c.send(0, eth(b"\xff" * 6, b"\x08\x06", arp))   # any frame: EthNet learns the device's MAC
    frames(c)
    host = socket.create_connection(("127.0.0.1", port))
    time.sleep(0.05)
    (syn,) = frames(c)
    sseq, _, sflags, _ = parse_tcp(syn)
    assert sflags == SYN and syn[:6] == DEV_MAC
    c.send(0, from_device(5000, sseq + 1, SYN | ACK))
    (ack,) = frames(c)
    assert parse_tcp(ack)[1] == 5001
    host.sendall(b"GET /status HTTP/1.0\r\n\r\n")
    time.sleep(0.05)
    req = b"".join(parse_tcp(f)[3] for f in frames(c))
    assert req == b"GET /status HTTP/1.0\r\n\r\n"
    c.send(0, from_device(5001, sseq + 1 + len(req), ACK | PSH | FIN, b"HTTP/1.0 200 OK\r\n\r\nok"))
    frames(c)
    host.settimeout(2)
    assert host.recv(100) == b"HTTP/1.0 200 OK\r\n\r\nok"


def test_a_device_that_does_not_listen_resets_the_request():
    c, port = served_chip()
    c.send(0, eth(b"\xff" * 6, b"\x08\x06", struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 1, DEV_MAC, DEV_IP,
                                                         b"\0" * 6, socket.inet_aton("10.0.2.2"))))
    frames(c)
    host = socket.create_connection(("127.0.0.1", port))
    time.sleep(0.05)
    (syn,) = frames(c)
    from simora.services.ethnet import RST
    c.send(0, from_device(0, parse_tcp(syn)[0] + 1, RST | ACK))
    host.settimeout(2)
    try:
        assert host.recv(100) == b""
    except ConnectionResetError:
        pass
    assert not c.m.ethnet.conns
