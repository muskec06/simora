# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""BLE for simulated ESP32s (S2-13): a controller model on the far end of NimBLE's UART HCI, and a phone.

QEMU emulates no radio. Verino's simulation build turns the ESP32's BLE controller off and lets ESP-IDF's
NimBLE host talk HCI (H4 framing) over UART1; QEMU connects that UART to this model. The model answers the
host's controller commands (reset, buffer sizes, address, advertising), and plays a central, the phone: on a
`ble: connect` step it connects (the host gets LE Connection Complete), exchanges the MTU, discovers the GATT
server (services, characteristics, client configuration descriptors), subscribes to every characteristic
that notifies, and then writes what `send: {ble: ...}` gives and records the notifications.

Not modelled: radio timing (connection events, latency: data moves at once), scanning and the central role
of the device, extended advertising, pairing / encryption (the SMP channel answers "pairing not supported"),
L2CAP connection-oriented channels, more than one connection.
"""
import socket
import struct
import threading

H4_CMD, H4_ACL, H4_EVT = 1, 2, 4
EVT_DISCONN, EVT_CMD_COMPLETE, EVT_CMD_STATUS, EVT_NOCP, EVT_LE_META = 0x05, 0x0E, 0x0F, 0x13, 0x3E
CID_ATT, CID_SIG, CID_SMP = 4, 5, 6
CONN = 0x0001
ACL_LEN, ACL_NUM = 251, 8
ATT_REQUESTS = {0x04, 0x06, 0x08, 0x0A, 0x0C, 0x0E, 0x10, 0x12, 0x16, 0x18, 0x20}   # 0x02 (MTU) answered apart
NUS_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NUS_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"


def uuid_text(b: bytes) -> str:
    """ATT UUID bytes (little-endian) as text: 16-bit as 4 hex digits, 128-bit in the usual form."""
    if len(b) == 2:
        return f"{struct.unpack('<H', b)[0]:04x}"
    h = b[::-1].hex()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


def adv_name(data: bytes) -> str:
    """The local name (AD types 0x09 complete, 0x08 short) in advertising or scan-response data."""
    i = 0
    while i + 1 < len(data):
        n = data[i]
        if n == 0 or i + 1 + n > len(data):
            break
        if data[i + 1] in (0x08, 0x09):
            return data[i + 2:i + 1 + n].decode(errors="replace")
        i += 1 + n
    return ""


class BleController:
    def __init__(self, clock, address: str = "c0:de:00:00:00:01"):
        self.clock = clock
        self.addr = bytes(int(x, 16) for x in address.split(":"))[::-1]   # HCI order: little-endian
        self.commands = []      # (at_s, opcode) of every HCI command the host sent
        self.events = []        # dicts: at_s, kind (advertising, connected, ready, notify, disconnected), ...
        self.lock = threading.RLock()
        self.sock = None
        self.adv_data = self.rsp_data = b""
        self.advertising = False
        self.connected = False
        self.rx = b""           # H4 bytes from the host
        self.acl_in = b""       # an L2CAP frame being reassembled
        self.mtu = 23
        self.att_pending = None     # (opcode we wait for, callback)
        self.ops = []               # GATT client work: callables run one at a time
        self.chars = {}             # value handle -> {uuid, props, cccd}
        self.ready = False
        self.phones = 0             # phones that connected so far; each gets its own address
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def qemu_args(self) -> list:
        """UART1 of the ESP32 (QEMU's second -serial) to this model."""
        return ["-chardev", f"socket,id=tzble,host=127.0.0.1,port={self.port},nodelay=on", "-serial", "chardev:tzble"]

    def log(self, kind: str, **kw):
        self.events.append({"at_s": round(self.clock(), 3), "kind": kind, **kw})

    # --- transport ---
    def _serve(self):
        try:
            self.listener.settimeout(60)
            self.sock, _ = self.listener.accept()
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            while True:
                data = self.sock.recv(4096)
                if not data:
                    break
                with self.lock:
                    self.rx += data
                    self._parse()
        except OSError:
            pass

    def _send(self, kind: int, payload: bytes):
        if self.sock:
            try:
                self.sock.sendall(bytes([kind]) + payload)
            except OSError:
                pass

    def _event(self, code: int, params: bytes):
        self._send(H4_EVT, bytes([code, len(params)]) + params)

    def _parse(self):
        while self.rx:
            t = self.rx[0]
            if t == H4_CMD:
                if len(self.rx) < 4 or len(self.rx) < 4 + self.rx[3]:
                    return
                op, n = struct.unpack("<HB", self.rx[1:4])
                params, self.rx = self.rx[4:4 + n], self.rx[4 + n:]
                self._command(op, params)
            elif t == H4_ACL:
                if len(self.rx) < 5:
                    return
                hdr, n = struct.unpack("<HH", self.rx[1:5])
                if len(self.rx) < 5 + n:
                    return
                data, self.rx = self.rx[5:5 + n], self.rx[5 + n:]
                self._event(EVT_NOCP, struct.pack("<BHH", 1, hdr & 0x0FFF, 1))   # the buffer is free again
                self._acl(hdr, data)
            else:   # out of step: drop a byte
                self.rx = self.rx[1:]

    # --- controller commands ---
    def _complete(self, op: int, ret: bytes = b""):
        self._event(EVT_CMD_COMPLETE, struct.pack("<BH", 1, op) + b"\x00" + ret)

    def _status(self, op: int, status: int = 0):
        self._event(EVT_CMD_STATUS, struct.pack("<BBH", status, 1, op))

    def _command(self, op: int, p: bytes):
        self.commands.append((round(self.clock(), 3), op))   # for the report and debugging
        ret = {
            0x0C03: b"",                                     # Reset
            0x0C01: b"", 0x0C63: b"", 0x2001: b"",           # event masks
            0x1001: struct.pack("<BHBHH", 0x0B, 0, 0x0B, 0x02E5, 0),   # local version: 5.2, Espressif
            0x1002: b"\xff" * 64,                            # supported commands: all
            0x1003: bytes([0, 0, 0, 0, 0x60, 0, 0, 0]),      # LE supported, BR/EDR not
            0x1009: self.addr,                               # BD_ADDR
            0x1005: struct.pack("<HBHH", 0, 0, 0, 0),        # BR/EDR buffers: none
            0x2002: struct.pack("<HB", ACL_LEN, ACL_NUM),    # LE buffers
            0x2060: struct.pack("<HBHB", ACL_LEN, ACL_NUM, 0, 0),
            0x2003: bytes(8),                                # LE features: the basics
            0x201C: b"\xff" * 8,                             # supported states
            0x2018: bytes(range(8)),                         # LE Rand
            0x2007: b"\x00",                                 # advertising TX power
            0x200F: b"\x08",                                 # filter accept list size
            0x2024: struct.pack("<HH", 27, 328),             # suggested default data length
            0x202F: struct.pack("<HHHH", 251, 2120, 251, 2120),
            0x202A: b"\x08",                                 # resolving list size
            0x203B: struct.pack("<BB", 0, 0),
        }
        if op == 0x0C35:        # Host Number Of Completed Packets (host flow control): has no answer
            return
        if op in ret:
            self._complete(op, ret[op])
        elif op == 0x2008:      # LE Set Advertising Data
            self.adv_data = p[1:1 + p[0]] if p else b""
            self._complete(op)
        elif op == 0x2009:      # LE Set Scan Response Data
            self.rsp_data = p[1:1 + p[0]] if p else b""
            self._complete(op)
        elif op == 0x200A:      # LE Set Advertising Enable
            on = bool(p and p[0])
            self._complete(op)
            if on and not self.advertising:
                name = adv_name(self.adv_data) or adv_name(self.rsp_data)
                self.log("advertising", name=name)
            self.advertising = on
        elif op == 0x2022:      # LE Set Data Length
            self._complete(op, p[:2])
        elif op == 0x0406:      # Disconnect
            self._status(op)
            self._disconnected(0x16)   # connection terminated by the local host
        elif op == 0x041D:      # Read Remote Version Information: ESP-IDF's NimBLE asks this first as a
            self._status(op)    # peripheral and reports BLE_GAP_EVENT_CONNECT only after it and the features
            self._event(0x0C, struct.pack("<BHBHH", 0, CONN, 0x0B, 0x000F, 0))
        elif op in (0x2013, 0x2016, 0x2032):   # connection update, read remote features, set PHY
            self._status(op)
            if op == 0x2016:
                self._event(EVT_LE_META, struct.pack("<BBH", 0x04, 0, CONN) + bytes(8))
        else:                   # the rest (lists, random address, PHY defaults ...): accepted, nothing to return
            self._complete(op)

    # --- the phone ---
    def connect(self, peer: str | None = None):
        """A phone connects; each connection is a new phone (its own address) unless `peer` is given."""
        with self.lock:
            if not self.advertising or self.connected:
                self.log("refused", reason="connected already" if self.connected else "not advertising")
                return False
            self.phones += 1
            peer = peer or f"5a:5a:5a:00:00:{self.phones:02x}"
            self.advertising = False
            self.connected = True
            self.ready = False
            self.mtu = 23
            self.chars, self.ops, self.att_pending, self.acl_in = {}, [], None, b""
            peer_b = bytes(int(x, 16) for x in peer.split(":"))[::-1]
            self._event(EVT_LE_META, struct.pack("<BBHBB6sHHHB", 0x01, 0, CONN, 1, 1, peer_b, 24, 0, 400, 0))
            self.log("connected", phone=self.phones)
            self.ops = [self._mtu_exchange, self._discover_services]
            self._next_op()
            return True

    def disconnect(self):
        with self.lock:
            if self.connected:
                self._event(EVT_DISCONN, struct.pack("<BHB", 0, CONN, 0x13))   # remote user terminated
                self._gone()

    def _disconnected(self, reason: int):
        self._event(EVT_DISCONN, struct.pack("<BHB", 0, CONN, reason))
        self._gone()

    def _gone(self):
        if self.connected:
            self.connected = self.ready = False
            self.log("disconnected")

    def write(self, data: bytes, uuid: str = NUS_RX, response: bool = True) -> bool:
        with self.lock:
            h = next((vh for vh, c in self.chars.items() if c["uuid"] == uuid), None)
            if not self.ready or h is None:
                return False
            if response:
                self.ops.append(lambda: self._att(struct.pack("<BH", 0x12, h) + data, 0x13, lambda _: self._next_op()))
                if not self.att_pending:
                    self._next_op()
            else:
                self._att(struct.pack("<BH", 0x52, h) + data)
            return True

    # --- L2CAP / ATT ---
    def _l2cap(self, cid: int, payload: bytes):
        frame, first = struct.pack("<HH", len(payload), cid) + payload, True
        while frame:   # pieces of the LE buffer size: the first starts the frame (PB 10), the rest continue (01)
            piece, frame = frame[:ACL_LEN], frame[ACL_LEN:]
            self._send(H4_ACL, struct.pack("<HH", CONN | (0x2000 if first else 0x1000), len(piece)) + piece)
            first = False

    def _att(self, pdu: bytes, expect: int = None, then=None):
        if expect is not None:
            self.att_pending = (expect, then)
        self._l2cap(CID_ATT, pdu)

    def _acl(self, hdr: int, data: bytes):
        if not self.connected:
            return
        pb = (hdr >> 12) & 3
        self.acl_in = data if pb != 1 else self.acl_in + data
        if len(self.acl_in) < 4:
            return
        n, cid = struct.unpack("<HH", self.acl_in[:4])
        if len(self.acl_in) < 4 + n:
            return
        payload, self.acl_in = self.acl_in[4:4 + n], b""
        if cid == CID_ATT:
            self._att_in(payload)
        elif cid == CID_SIG and payload and payload[0] == 0x12:      # connection parameter update request
            self._l2cap(CID_SIG, struct.pack("<BBHH", 0x13, payload[1], 2, 0))   # accepted
        elif cid == CID_SMP and payload:                             # security / pairing request
            self._l2cap(CID_SMP, bytes([0x05, 0x05]))                # pairing failed: not supported

    def _att_in(self, pdu: bytes):
        op = pdu[0]
        if op == 0x02:                      # the device asks for an MTU: ours is 247
            self.mtu = min(struct.unpack("<H", pdu[1:3])[0], 247)
            self._att(struct.pack("<BH", 0x03, 247))
            return
        if op in (0x1B, 0x1D):              # notification / indication
            h = struct.unpack("<H", pdu[1:3])[0]
            c = self.chars.get(h, {})
            self.log("notify", char=c.get("uuid", f"handle {h}"), data=pdu[3:].decode(errors="replace"))
            if op == 0x1D:
                self._att(b"\x1e")          # confirmation
            return
        if op in ATT_REQUESTS:              # a request to the phone's (empty) GATT server: not supported
            self._att(struct.pack("<BBHB", 0x01, op, 0, 0x06))
            return
        if self.att_pending:
            want, then = self.att_pending
            if op == want or op == 0x01:
                self.att_pending = None
                if then:
                    then(pdu)

    def _next_op(self):
        """Runs the next piece of GATT client work once no ATT request is outstanding."""
        if self.ops and not self.att_pending and self.connected:
            self.ops.pop(0)()

    def _mtu_exchange(self):
        def done(pdu):
            if pdu[0] == 0x03:
                self.mtu = min(struct.unpack("<H", pdu[1:3])[0], 247)
            self._next_op()
        self._att(struct.pack("<BH", 0x02, 247), 0x03, done)

    def _discover_services(self, start: int = 1, found=None):
        found = found if found is not None else []

        def done(pdu):
            if pdu[0] == 0x11:
                n = pdu[1]
                last = start
                for i in range(2, len(pdu), n):
                    s, e = struct.unpack("<HH", pdu[i:i + 4])
                    found.append((s, e, uuid_text(pdu[i + 4:i + n])))
                    last = e
                if last < 0xFFFF:
                    return self._discover_services(last + 1, found)
            self.services = found
            self.ops.extend(lambda s=s, e=e: self._discover_chars(s, e) for s, e, _ in found)
            self.ops.append(self._discover_cccds)
            self._next_op()
        self._att(struct.pack("<BHHH", 0x10, start, 0xFFFF, 0x2800), 0x11, done)

    def _discover_chars(self, start: int, end: int):
        def done(pdu):
            last = None
            if pdu[0] == 0x09:
                n = pdu[1]
                for i in range(2, len(pdu), n):
                    decl, props, vh = struct.unpack("<HBH", pdu[i:i + 5])
                    self.chars[vh] = {"uuid": uuid_text(pdu[i + 5:i + n]), "props": props, "cccd": None, "end": end}
                    last = decl
            if last is not None and last + 1 <= end:
                return self._discover_chars(last + 1, end)
            self._next_op()
        self._att(struct.pack("<BHHH", 0x08, start, end, 0x2803), 0x09, done)

    def _discover_cccds(self):
        handles = sorted(self.chars)
        for i, vh in enumerate(handles):
            c = self.chars[vh]
            if not c["props"] & 0x30:       # neither notify nor indicate
                continue
            nxt = handles[i + 1] - 2 if i + 1 < len(handles) and handles[i + 1] - 2 <= c["end"] else c["end"]
            self.ops.append(lambda vh=vh, end=nxt: self._find_cccd(vh, end))
        self.ops.append(self._subscribe_all)
        self._next_op()

    def _find_cccd(self, vh: int, end: int):
        def done(pdu):
            if pdu[0] == 0x05:
                step = 4 if pdu[1] == 1 else 18
                for i in range(2, len(pdu), step):
                    h, u = struct.unpack("<HH", pdu[i:i + 4]) if step == 4 else (struct.unpack("<H", pdu[i:i + 2])[0], 0)
                    if u == 0x2902:
                        self.chars[vh]["cccd"] = h
            self._next_op()
        if end <= vh:
            return self._next_op()
        self._att(struct.pack("<BHH", 0x04, vh + 1, end), 0x05, done)

    def _subscribe_all(self):
        for vh, c in self.chars.items():
            if c["cccd"]:
                value = b"\x01\x00" if c["props"] & 0x10 else b"\x02\x00"
                self.ops.append(lambda h=c["cccd"], v=value: self._att(struct.pack("<BH", 0x12, h) + v, 0x13,
                                                                       lambda _: self._next_op()))
        self.ops.append(self._ready)
        self._next_op()

    def _ready(self):
        self.ready = True
        self.log("ready", chars=sorted(c["uuid"] for c in self.chars.values()))
        self._next_op()

    def close(self):
        for s in (self.sock, self.listener):
            try:
                if s:
                    s.close()
            except OSError:
                pass
