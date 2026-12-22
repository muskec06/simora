# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""W5500 behaviour (WIZnet datasheet v1.1.0): SPI frames, common registers, 8 sockets with their buffers.

SPI frame (section 2.2): address (2 bytes), control byte (BSB[4:0] block, RWB, OM[1:0]), then data while chip
select stays low; the address counts up within the block. Blocks: 0 common registers, 1+4n socket n
registers, 2+4n its TX buffer, 3+4n its RX buffer. During the three header bytes MISO carries 01h 02h 03h.

Sockets are carried to the scenario, not to a real network (the simulation stays closed):
  - TCP CONNECT to a service address (services GUEST_IP:80 http, :1883 mqtt) opens a host connection to that
    service; any other address ends in TIMEOUT, as an unreachable host does on the part (without the RTR x RCR
    wait). Data the service sends lands in the RX buffer when the firmware polls Sn_RX_RSR, Sn_SR or Sn_IR.
    The service closing its side gives CLOSE_WAIT and the DISCON interrupt bit.
  - UDP SEND goes to the runner's UDP handlers (sntp, dns, and the DHCP server that comes with this part);
    an answer lands in the RX buffer with the part's 8-byte header (source IP, port, length). Datagrams to
    other addresses are dropped, as on a network where nobody listens.
  - Input `link` 0 pulls the cable: PHYCFGR.LNK reads 0 and CONNECT times out.
  - MACRAW (socket 0, S2-11; ESP-IDF's W5500 driver uses it, lwIP on the ESP32 does TCP/IP): each frame the
    firmware sends goes to EthNet (simora/services/ethnet.py: ARP, DHCP, the UDP services, a TCP proxy to
    the TCP services); frames for the device land in the RX buffer with the part's 2-byte length header
    when the firmware polls Sn_IR, Sn_SR or Sn_RX_RSR, as many as fit.
  - TCP LISTEN on a port in the board's `serve` list: the runner's requests come in through a host listener
    (attach_serve); a pending one is taken when the firmware polls the listening socket (Sn_SR, Sn_IR,
    Sn_RX_RSR), which then reads ESTABLISHED with the CON interrupt bit, as on the part.
Not modelled: PPPoE, interrupts on the INTn pin (firmware polls; ESP-IDF's
driver has a polling mode), timing (every command completes at once), wake-on-LAN, the IP conflict and
unreachable registers.
"""
import select
import socket
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

VERSION = 0x04
# Sn_SR values (section 4.2)
CLOSED, INIT, LISTEN, ESTABLISHED, CLOSE_WAIT, UDP, MACRAW = 0x00, 0x13, 0x14, 0x17, 0x1C, 0x22, 0x42
# Sn_IR bits
IR_CON, IR_DISCON, IR_RECV, IR_TIMEOUT, IR_SENDOK = 0x01, 0x02, 0x04, 0x08, 0x10
# Sn_CR commands
OPEN, CMD_LISTEN, CONNECT, DISCON, CLOSE, SEND, SEND_MAC, SEND_KEEP, RECV = (
    0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x21, 0x22, 0x40)
# socket register offsets
S_MR, S_CR, S_IR, S_SR, S_PORT, S_DIPR, S_DPORT = 0x00, 0x01, 0x02, 0x03, 0x04, 0x0C, 0x10
S_RXBUF_SIZE, S_TXBUF_SIZE, S_TX_FSR, S_TX_RD, S_TX_WR = 0x1E, 0x1F, 0x20, 0x22, 0x24
S_RX_RSR, S_RX_RD, S_RX_WR = 0x26, 0x28, 0x2A
PHYCFGR = 0x2E


class Socket:
    def __init__(self, n: int):
        self.n = n
        self.regs = bytearray(0x30)
        self.regs[0x06:0x0C] = b"\xff" * 6     # Sn_DHAR
        self.regs[0x12:0x14] = b"\xff\xff"     # Sn_MSSR
        self.regs[0x16] = 0x80                 # Sn_TTL
        self.regs[S_RXBUF_SIZE] = self.regs[S_TXBUF_SIZE] = 2
        self.regs[0x2C] = 0xFF                 # Sn_IMR
        self.regs[0x2F] = 0
        self.tx = bytearray(16 * 1024)
        self.rx = bytearray(16 * 1024)
        self.conn = None          # host socket of a TCP connection
        self.peer_closed = False
        self.awaiting = False     # a TCP SEND went out and no answer came yet (see W5500.pump)
        self.served = False       # the connection came in on a served port: the device is the server

    def u16(self, off: int) -> int:
        return (self.regs[off] << 8) | self.regs[off + 1]

    def set_u16(self, off: int, v: int):
        self.regs[off], self.regs[off + 1] = (v >> 8) & 0xFF, v & 0xFF

    def tx_size(self) -> int:
        return self.regs[S_TXBUF_SIZE] * 1024

    def rx_size(self) -> int:
        return self.regs[S_RXBUF_SIZE] * 1024

    def rsr(self) -> int:
        return (self.u16(S_RX_WR) - self.u16(S_RX_RD)) & 0xFFFF

    def rx_free(self) -> int:
        return self.rx_size() - self.rsr()

    def put_rx(self, data: bytes) -> int:
        """Append to the RX buffer (as much as fits); returns the bytes taken."""
        size = self.rx_size()
        if not size:
            return 0
        data = data[:self.rx_free()]
        wr = self.u16(S_RX_WR)
        for i, b in enumerate(data):
            self.rx[(wr + i) % size] = b
        self.set_u16(S_RX_WR, (wr + len(data)) & 0xFFFF)
        if data:
            self.regs[S_IR] |= IR_RECV
        return len(data)

    def close_conn(self):
        if self.conn:
            try:
                self.conn.close()
            except OSError:
                pass
        self.conn, self.peer_closed, self.awaiting, self.served = None, False, False, False


class W5500(RegisterDevice):
    """Network side: attach_network() is called by the runner once the scenario's services exist."""

    tcp_targets: dict = {}    # (ip str, port) -> (host, port) of the service
    udp_handlers: dict = {}   # (ip bytes, port) -> fn(payload) -> reply | None
    wait_s = 0.5              # host wait for a service's answer after a TCP SEND

    ethnet = None             # frame path for MACRAW, made by attach_network

    listeners: dict = {}      # device port -> host listening socket (the board's serve list)

    def attach_serve(self, served: dict):
        """served: device port -> host port; the runner's requests to the device connect there."""
        self.listeners = {}
        for port, host_port in served.items():
            ls = socket.socket()
            ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            ls.bind(("127.0.0.1", host_port))
            ls.listen(4)
            ls.setblocking(False)
            self.listeners[port] = ls
        if self.ethnet:   # MACRAW (ESP-IDF): lwIP on the device listens; EthNet opens the connections to it
            self.ethnet.listeners = self.listeners

    def take_incoming(self, s: "Socket"):
        """A LISTEN socket: a connection waiting on its port becomes this socket's connection."""
        ls = self.listeners.get(s.u16(S_PORT))
        if not ls or not self.inputs.get("link", 1):
            return
        try:
            conn, _ = ls.accept()
        except (BlockingIOError, OSError):
            return
        conn.setblocking(False)
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.conn, s.peer_closed, s.awaiting, s.served = conn, False, True, True   # wait once for the request
        s.regs[S_SR] = ESTABLISHED
        s.regs[S_IR] |= IR_CON
        self.log(f"tcp {s.n} accepted on port {s.u16(S_PORT)}")

    def attach_network(self, tcp_targets: dict, udp_handlers: dict, clock):
        self.tcp_targets, self.udp_handlers, self.clock = tcp_targets, udp_handlers, clock
        from simora.services.ethnet import EthNet
        self.ethnet = EthNet(udp_handlers, tcp_targets, self.log)

    def on_reset(self):
        for s in getattr(self, "sockets", []):
            s.close_conn()
        self.common = bytearray(0x40)
        self.common[0x19:0x1B] = b"\x07\xd0"    # RTR 200 ms
        self.common[0x1B] = 0x08                # RCR
        self.common[0x1C:0x1E] = b"\x00\x28"    # PTIMER
        self.common[0x1E] = 0x5A                # PMAGIC
        self.common[0x39] = VERSION
        self.sockets = [Socket(n) for n in range(8)]
        self.events = getattr(self, "events", [])   # (virtual s, text): connections, datagrams, link
        if not hasattr(self, "clock"):
            self.clock = lambda: 0.0
        self.inputs.setdefault("link", 1.0)
        self.spi_select()

    def log(self, text: str):
        self.events.append((self.clock(), text))

    # --- SPI frame ---
    def spi_select(self):
        self._hdr = bytearray()

    def spi_exchange(self, byte: int) -> int:
        if len(self._hdr) < 3:
            self._hdr.append(byte)
            if len(self._hdr) == 3:
                self._addr = (self._hdr[0] << 8) | self._hdr[1]
                self._bsb = self._hdr[2] >> 3
                self._write = bool(self._hdr[2] & 0x04)
            return len(self._hdr)          # 01h 02h 03h
        a = self._addr
        self._addr = (self._addr + 1) & 0xFFFF
        if self._write:
            self.write(self._bsb, a, byte)
            return 0x00
        return self.read(self._bsb, a)

    def spi_deselect(self):
        pass

    # --- register file ---
    def phycfgr(self) -> int:
        cfg = self.common[PHYCFGR] | 0xB8          # RST=1, OPMD/OPMDC: all capable, auto-negotiation
        return cfg | 0x07 if self.inputs.get("link", 1) else cfg & ~0x07   # LNK, SPD 100M, DPX full

    def read(self, bsb: int, a: int) -> int:
        if bsb == 0:
            if a == PHYCFGR:
                return self.phycfgr()
            return self.common[a] if a < len(self.common) else 0
        n, kind = (bsb - 1) // 4, (bsb - 1) % 4
        if n > 7:
            return 0
        s = self.sockets[n]
        if kind == 0:
            if a >= len(s.regs):
                return 0
            if a in (S_SR, S_IR, S_RX_RSR):
                if s.regs[S_SR] == LISTEN:
                    self.take_incoming(s)
                self.pump(s, wait=a == S_RX_RSR)
            if a in (S_TX_FSR, S_TX_FSR + 1):
                free = s.tx_size() - ((s.u16(S_TX_WR) - s.u16(S_TX_RD)) & 0xFFFF)
                return (free >> 8) & 0xFF if a == S_TX_FSR else free & 0xFF
            if a in (S_RX_RSR, S_RX_RSR + 1):
                rsr = s.rsr()
                return (rsr >> 8) & 0xFF if a == S_RX_RSR else rsr & 0xFF
            if a == S_CR:
                return 0                   # commands complete at once
            return s.regs[a]
        if kind == 1:                      # TX buffer reads back what was written
            return s.tx[a % s.tx_size()] if s.tx_size() else 0
        if kind == 2:
            return s.rx[a % s.rx_size()] if s.rx_size() else 0
        return 0

    def write(self, bsb: int, a: int, v: int):
        if bsb == 0:
            if a == 0x00 and v & 0x80:     # MR.RST: software reset, self-clearing
                events, clock, link = self.events, self.clock, self.inputs.get("link", 1.0)
                self.on_reset()
                self.events, self.clock, self.inputs["link"] = events, clock, link
                return
            if a in (0x15, 0x17):          # IR, SIR: write 1 to clear (SIR is read-only on the part)
                self.common[a] &= ~v
                return
            if a in (0x39,):
                return
            if a < len(self.common):
                self.common[a] = v
            return
        n, kind = (bsb - 1) // 4, (bsb - 1) % 4
        if n > 7:
            return
        s = self.sockets[n]
        if kind == 0:
            if a == S_CR:
                self.command(s, v)
            elif a == S_IR:
                s.regs[S_IR] &= ~v
            elif a in (S_SR, S_TX_FSR, S_TX_FSR + 1, S_TX_RD, S_TX_RD + 1, S_RX_RSR, S_RX_RSR + 1,
                       S_RX_WR, S_RX_WR + 1):
                pass                       # read-only
            elif a < len(s.regs):
                s.regs[a] = v
        elif kind == 1 and s.tx_size():
            s.tx[a % s.tx_size()] = v

    # --- commands ---
    def command(self, s: Socket, cmd: int):
        proto = s.regs[S_MR] & 0x0F
        if cmd == OPEN:
            s.close_conn()
            for off in (S_TX_RD, S_TX_WR, S_RX_RD, S_RX_WR):
                s.set_u16(off, 0)
            s.regs[S_IR] = 0
            s.regs[S_SR] = {1: INIT, 2: UDP, 4: MACRAW}.get(proto, CLOSED)
        elif cmd == CONNECT and s.regs[S_SR] == INIT:
            self.connect(s)
        elif cmd == CMD_LISTEN and s.regs[S_SR] == INIT:
            s.regs[S_SR] = LISTEN
        elif cmd == DISCON:
            if s.conn:
                self.log(f"tcp {s.n} closed by firmware")
            s.close_conn()
            s.regs[S_SR] = CLOSED
            s.regs[S_IR] |= IR_DISCON
        elif cmd == CLOSE:
            s.close_conn()
            s.regs[S_SR] = CLOSED
        elif cmd in (SEND, SEND_MAC):
            self.send(s)
        elif cmd == RECV:
            pass                           # Sn_RX_RD as written frees the space
        # SEND_KEEP: nothing to do

    def dest(self, s: Socket):
        return socket.inet_ntoa(bytes(s.regs[S_DIPR:S_DIPR + 4])), s.u16(S_DPORT)

    def connect(self, s: Socket):
        ip, port = self.dest(s)
        target = self.tcp_targets.get((ip, port)) if self.inputs.get("link", 1) else None
        if target:
            try:
                s.conn = socket.create_connection(target, timeout=2)
                s.conn.setblocking(False)
                s.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                s.regs[S_SR] = ESTABLISHED
                s.regs[S_IR] |= IR_CON
                self.log(f"tcp {s.n} connected {ip}:{port}")
                return
            except OSError:
                s.conn = None
        self.log(f"tcp {s.n} timeout {ip}:{port}")
        s.regs[S_SR] = CLOSED
        s.regs[S_IR] |= IR_TIMEOUT

    def take_tx(self, s: Socket) -> bytes:
        size, rd, wr = s.tx_size(), s.u16(S_TX_RD), s.u16(S_TX_WR)
        n = (wr - rd) & 0xFFFF
        data = bytes(s.tx[(rd + i) % size] for i in range(n)) if size else b""
        s.set_u16(S_TX_RD, wr)
        return data

    def send(self, s: Socket):
        data = self.take_tx(s)
        if s.regs[S_SR] == MACRAW:
            s.regs[S_IR] |= IR_SENDOK
            if self.ethnet and self.inputs.get("link", 1):
                self.ethnet.handle(data)
                self.deliver(s)
            return
        if s.regs[S_SR] in (ESTABLISHED, CLOSE_WAIT) and s.conn:
            try:
                s.conn.setblocking(True)
                s.conn.sendall(data)
                s.conn.setblocking(False)
                # the device as a client waits for the service's answer; as a server its replies and pushes
                # (WebSocket) get none, so waiting would stall the simulation 0.5 s per SEND
                s.awaiting = not s.served
            except OSError:
                s.close_conn()
                s.regs[S_SR] = CLOSED
                s.regs[S_IR] |= IR_DISCON
                return
            s.regs[S_IR] |= IR_SENDOK
        elif s.regs[S_SR] == UDP:
            ip, port = self.dest(s)
            s.regs[S_IR] |= IR_SENDOK
            fn = self.udp_handlers.get((socket.inet_aton(ip), port)) if self.inputs.get("link", 1) else None
            self.log(f"udp {s.n} {s.u16(S_PORT)} -> {ip}:{port} {len(data)} B" + ("" if fn else " (nobody)"))
            if not fn:
                return
            reply = fn(data)
            if reply is None:
                return
            src_ip, src_port = ip, port
            if isinstance(reply, tuple):   # (payload, source address): DHCP answers from the server address
                reply, src_ip = reply
            head = socket.inet_aton(src_ip) + struct.pack("!HH", src_port, len(reply))
            if s.rx_free() >= len(head) + len(reply):   # a datagram that does not fit is dropped
                s.put_rx(head + reply)

    def deliver(self, s: Socket, wait: bool = False):
        """MACRAW: frames from EthNet into the RX buffer, each with its 2-byte length (frame + 2)."""
        if wait and s.rsr() == 0:
            self.ethnet.wait_for_services(self.wait_s)
        for f in self.ethnet.poll(s.rx_free() - 64):   # room for padding
            f = f.ljust(60, b"\0")   # the wire's minimum frame (64 with the FCS, which MACRAW strips)
            s.put_rx(struct.pack("!H", len(f) + 2) + f)

    def pump(self, s: Socket, wait: bool = False):
        """Move what a TCP service sent into the RX buffer. Right after a SEND the first poll of Sn_RX_RSR
        waits up to wait_s (host time) for the answer, so a reply arrives on the same poll in every run
        instead of after some number of polls that depends on host load. Only that first poll: data that
        comes later (MQTT messages, a FIN) is taken when it is there. On a served port (the device is the
        server) the wait is for the request right after the connection came in, never after a SEND."""
        if s.regs[S_SR] == MACRAW:
            if self.ethnet and self.inputs.get("link", 1):
                self.deliver(s, wait)
            return
        if not s.conn or s.peer_closed:
            return
        if wait and s.awaiting and s.rsr() == 0:
            select.select([s.conn], [], [], self.wait_s)
            s.awaiting = False    # once per SEND: a protocol without an answer (MQTT QoS 0) must not wait on every poll
        while s.rx_free() > 0:
            try:
                data = s.conn.recv(s.rx_free())
            except BlockingIOError:
                break
            except OSError:
                data = b""
            if not data:
                s.peer_closed = True
                s.regs[S_SR] = CLOSE_WAIT
                s.regs[S_IR] |= IR_DISCON
                self.log(f"tcp {s.n} closed by service")
                break
            s.awaiting = False
            s.put_rx(data)

    def on_input(self, name: str, value: float):
        if name == "link":
            self.log("link up" if value else "link down")
