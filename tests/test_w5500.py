# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""W5500 model (S2-08): SPI frames, registers, TCP to a service, UDP to the handlers, DHCP, link input."""
import socket
import struct
import threading
import time

from simora import model
from simora.services import GUEST_IP
from simora.services.udp import DhcpServer, DnsServer, UdpHandlers

COMMON, SREG, STX, SRX = 0, 1, 2, 3


class Chip:
    def __init__(self):
        self.m = model.load("w5500")

    def frame(self, addr: int, bsb: int, write: bool, data: bytes = b"", n: int = 0) -> bytes:
        self.m.spi_select()
        hdr = [self.m.spi_exchange(b) for b in (addr >> 8, addr & 0xFF, (bsb << 3) | (4 if write else 0))]
        assert hdr == [1, 2, 3]
        out = bytes(self.m.spi_exchange(b) for b in (data if write else b"\0" * n))
        self.m.spi_deselect()
        return out

    def w(self, addr, bsb, data):
        self.frame(addr, bsb, True, bytes(data))

    def r(self, addr, bsb, n=1) -> bytes:
        return self.frame(addr, bsb, False, n=n)

    def r16(self, addr, bsb) -> int:
        return struct.unpack("!H", self.r(addr, bsb, 2))[0]

    def sock(self, n, kind=SREG):
        return 1 + 4 * n + kind - 1

    def open(self, n, proto, port, ip, dport):
        b = self.sock(n)
        self.w(0x00, b, [proto])
        self.w(0x04, b, struct.pack("!H", port))
        self.w(0x0C, b, socket.inet_aton(ip) + struct.pack("!H", dport))
        self.w(0x01, b, [0x01])

    def send(self, n, data: bytes):
        b = self.sock(n)
        wr = self.r16(0x24, b)
        self.w(wr, self.sock(n, STX), data)
        self.w(0x24, b, struct.pack("!H", (wr + len(data)) & 0xFFFF))
        self.w(0x01, b, [0x20])

    def recv(self, n) -> bytes:
        b = self.sock(n)
        size, rd = self.r16(0x26, b), self.r16(0x28, b)
        data = self.r(rd, self.sock(n, SRX), size) if size else b""
        self.w(0x28, b, struct.pack("!H", (rd + size) & 0xFFFF))
        self.w(0x01, b, [0x40])
        return data


def test_version_phy_and_common_registers():
    c = Chip()
    assert c.r(0x39, COMMON) == b"\x04"
    assert c.r(0x2E, COMMON)[0] & 1 == 1
    c.w(0x09, COMMON, bytes.fromhex("020000a1b2c3"))
    assert c.r(0x09, COMMON, 6) == bytes.fromhex("020000a1b2c3")
    c.w(0x00, COMMON, [0x80])                  # software reset clears it
    assert c.r(0x09, COMMON, 6) == b"\0" * 6 and c.r(0x00, COMMON) == b"\0"
    assert c.r16(0x20, c.sock(0)) == 2048      # TX free size: 2 KB buffer


def test_tcp_to_service_and_close_wait():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def serve():
        conn, _ = srv.accept()
        req = conn.recv(100)
        conn.sendall(b"echo:" + req)
        conn.close()

    threading.Thread(target=serve, daemon=True).start()
    c = Chip()
    c.m.attach_network({(GUEST_IP, 80): srv.getsockname()}, {}, lambda: 1.5)
    c.open(0, 1, 50000, GUEST_IP, 80)
    assert c.r(0x03, c.sock(0)) == b"\x13"     # INIT
    c.w(0x01, c.sock(0), [0x04])               # CONNECT
    assert c.r(0x03, c.sock(0)) == b"\x17" and c.r(0x02, c.sock(0))[0] & 0x01
    c.send(0, b"hi")
    assert c.r(0x02, c.sock(0))[0] & 0x10      # SENDOK
    data = b""
    deadline = time.monotonic() + 2   # the service's FIN may come a little after its data, as firmware polls
    while time.monotonic() < deadline:
        data += c.recv(0)
        if c.r(0x03, c.sock(0)) == b"\x1c" and c.r16(0x26, c.sock(0)) == 0:
            break
        time.sleep(0.005)
    assert data == b"echo:hi"
    assert c.r(0x03, c.sock(0)) == b"\x1c"     # CLOSE_WAIT after the service closed
    c.w(0x01, c.sock(0), [0x08])
    assert c.r(0x03, c.sock(0)) == b"\x00"
    assert [e for _, e in c.m.events][:1] == [f"tcp 0 connected {GUEST_IP}:80"]
    srv.close()


def test_tcp_unknown_host_times_out():
    c = Chip()
    c.open(1, 1, 50001, "93.184.216.34", 80)
    c.w(0x01, c.sock(1), [0x04])
    assert c.r(0x03, c.sock(1)) == b"\x00" and c.r(0x02, c.sock(1))[0] & 0x08


def test_link_input():
    c = Chip()
    c.m.set_input("link", 0)
    assert c.r(0x2E, COMMON)[0] & 1 == 0
    c.m.set_input("link", 1)
    assert c.r(0x2E, COMMON)[0] & 1 == 1


def dhcp_packet(mtype: int, xid: bytes, mac: bytes, extra: bytes = b"") -> bytes:
    p = bytes([1, 1, 6, 0]) + xid + b"\0\x00\x80\x00" + b"\0" * 16 + mac + b"\0" * 10 + b"\0" * 192
    return p + b"\x63\x82\x53\x63" + bytes([53, 1, mtype]) + extra + b"\xff"


def test_dhcp_and_dns_over_udp_sockets():
    net = UdpHandlers()
    dhcp = DhcpServer(net, lambda: 0.2)
    DnsServer(net, lambda: 0.3, ["pool.ntp.org"])
    c = Chip()
    c.m.attach_network({}, net.handlers, lambda: 0.2)
    mac = bytes.fromhex("020000a1b2c3")
    c.open(7, 2, 68, "255.255.255.255", 67)
    c.send(7, dhcp_packet(1, b"\x12\x34\x56\x78", mac))
    got = c.recv(7)
    ip, port, n = socket.inet_ntoa(got[:4]), *struct.unpack("!HH", got[4:8])
    body = got[8:]
    assert (ip, port, n) == ("10.0.2.2", 67, len(body))
    assert body[4:8] == b"\x12\x34\x56\x78" and socket.inet_ntoa(body[16:20]) == "10.0.2.15"
    opts = DhcpServer.options(body)
    assert opts[53] == b"\x02" and socket.inet_ntoa(opts[6]) == "10.0.2.3"
    c.send(7, dhcp_packet(3, b"\x12\x34\x56\x78", mac, bytes([50, 4]) + socket.inet_aton("10.0.2.15")))
    assert DhcpServer.options(c.recv(7)[8:])[53] == b"\x05"
    assert [x["answer"] for x in dhcp.leases] == ["OFFER", "ACK"]
    # DNS: A query for pool.ntp.org
    c.open(6, 2, 40000, "10.0.2.3", 53)
    q = struct.pack("!HHHHHH", 7, 0x0100, 1, 0, 0, 0) + b"\x04pool\x03ntp\x03org\x00" + struct.pack("!HH", 1, 1)
    c.send(6, q)
    ans = c.recv(6)[8:]
    assert ans[:2] == b"\x00\x07" and socket.inet_ntoa(ans[-4:]) == GUEST_IP


def test_udp_to_nobody_is_dropped():
    c = Chip()
    c.open(2, 2, 40001, "10.0.2.3", 53)
    c.send(2, b"x")
    assert c.r(0x02, c.sock(2))[0] & 0x10 and c.r16(0x26, c.sock(2)) == 0
    assert c.m.events[-1][1].endswith("(nobody)")


def test_listen_takes_a_request_from_the_serve_port():
    c = Chip()
    with socket.socket() as t:   # a free host port, as the runner picks for board.serve
        t.bind(("127.0.0.1", 0))
        host_port = t.getsockname()[1]
    c.m.attach_serve({80: host_port})
    c.open(2, 0x01, 80, "0.0.0.0", 0)
    c.w(0x01, c.sock(2), [0x02])                 # LISTEN
    assert c.r(0x03, c.sock(2)) == b"\x14"
    c.open(3, 0x01, 81, "0.0.0.0", 0)            # another port: no listener behind it
    c.w(0x01, c.sock(3), [0x02])
    peer = socket.create_connection(("127.0.0.1", host_port), timeout=2)
    peer.sendall(b"GET / HTTP/1.0\r\n\r\n")
    time.sleep(0.05)
    assert c.r(0x03, c.sock(3)) == b"\x14"       # still listening: the request is for port 80
    assert c.r(0x03, c.sock(2)) == b"\x17"       # ESTABLISHED
    assert c.r(0x02, c.sock(2))[0] & 0x01        # CON
    assert c.recv(2) == b"GET / HTTP/1.0\r\n\r\n"
    c.send(2, b"HTTP/1.0 200 OK\r\n\r\nhi")
    c.w(0x01, c.sock(2), [0x08])                 # DISCON
    got = b""
    while chunk := peer.recv(100):
        got += chunk
    assert got == b"HTTP/1.0 200 OK\r\n\r\nhi"
    peer.close()


def test_a_server_push_does_not_wait_for_an_answer():
    """A device serving a page (or WebSocket pushes) sends without being asked: polling after its
    SEND must not hold the host for wait_s each time, or the simulation and the live page fall behind.
    Twin: a client socket (CONNECT) still waits once after its SEND for the service's answer."""
    c = Chip()
    with socket.socket() as t:
        t.bind(("127.0.0.1", 0))
        host_port = t.getsockname()[1]
    c.m.attach_serve({80: host_port})
    c.open(2, 0x01, 80, "0.0.0.0", 0)
    c.w(0x01, c.sock(2), [0x02])                 # LISTEN
    peer = socket.create_connection(("127.0.0.1", host_port), timeout=2)
    peer.sendall(b"GET /ws HTTP/1.1\r\n\r\n")
    time.sleep(0.05)
    assert c.r(0x03, c.sock(2)) == b"\x17"
    assert c.recv(2) == b"GET /ws HTTP/1.1\r\n\r\n"
    t0 = time.monotonic()
    for _ in range(5):                           # five pushes, each followed by a poll with nothing to read
        c.send(2, b"\x81\x02hi")
        assert c.r(0x26, c.sock(2), 2) == b"\x00\x00"   # RX_RSR
    assert time.monotonic() - t0 < c.m.wait_s     # no wait_s per push
    peer.close()
