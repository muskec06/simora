# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Modbus RTU devices on a UART (S2-15): the runner plays the slaves a firmware's Modbus master talks to.

Scenario:
    services:
      modbus:
        uart: 2                                   # the device's UART (ESP32 UART2 / STM32 USART2)
        devices:
          meter: {unit: 1, input: {start: 0, values: [2301, 52]}, holding: {start: 16, values: [0, 0]},
                  coils: {start: 0, values: [0, 0, 0, 0]}}
    steps:
      - modbus: {device: meter, input: {start: 0, values: [2450]}}         # the meter's reading changes
      - expect: {modbus: {device: meter, write: holding, addr: 16, value: 1}}
      - expect: {modbus: {device: meter, read: input}}

Frames are found by length (function code and byte count), as Verino's slave does, so bunched bytes do not
matter; a CRC error or a unit nobody has gets no answer (the master times out), as on a real bus. Function
codes 1, 2, 3, 4, 5, 6, 15, 16; others get exception 1; addresses outside a table exception 2. Unit 0 is a
broadcast: every device takes the write, nobody answers. Not modelled: timing (answers come at once, no
3.5-character silence is checked), parity and framing errors, more than one master.
"""
import struct

from .serial import SerialLink

TABLES = ("coils", "discrete", "holding", "input")
FC_TABLE = {1: "coils", 2: "discrete", 3: "holding", 4: "input", 5: "coils", 6: "holding", 15: "coils", 16: "holding"}


def crc16(data: bytes) -> int:
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return c


def seal(frame: bytes) -> bytes:
    return frame + struct.pack("<H", crc16(frame))


class Device:
    def __init__(self, name: str, spec: dict):
        self.name, self.unit = name, spec["unit"]
        self.tables = {t: {} for t in TABLES}
        for t in TABLES:
            self.load(t, spec.get(t))

    def load(self, table: str, block: dict | None):
        if block:
            for i, v in enumerate(block["values"]):
                self.tables[table][block["start"] + i] = int(v) & (1 if table in ("coils", "discrete") else 0xFFFF)

    def has(self, table: str, addr: int, count: int) -> bool:
        return count > 0 and all(a in self.tables[table] for a in range(addr, addr + count))


class ModbusBus(SerialLink):
    def __init__(self, clock, spec: dict):
        super().__init__()
        self.clock = clock
        self.uart = spec["uart"]
        self.baud = spec.get("baud")   # its own rate, for the engine; none: it takes the firmware's
        self.de = spec.get("de")   # the transceiver's direction pin, for the engine
        self.devices = {name: Device(name, d) for name, d in spec.get("devices", {}).items()}
        self.events = []        # at_s, device, kind (read / write / exception / crc), table, addr, count, values
        self.rx = b""

    def set(self, name: str, block: dict):
        with self.lock:
            dev = self.devices[name]
            for t in TABLES:
                dev.load(t, block.get(t))

    def log(self, **kw):
        self.events.append({"at_s": round(self.clock(), 3), **kw})

    @staticmethod
    def length(buf: bytes) -> int:
        if len(buf) < 2:
            return 0
        fc = buf[1]
        if fc in (1, 2, 3, 4, 5, 6):
            return 8
        if fc in (15, 16):
            return 9 + buf[6] if len(buf) >= 7 else 0
        return len(buf) if len(buf) >= 4 and crc16(buf[:-2]) == struct.unpack("<H", buf[-2:])[0] else 0

    def on_bytes(self, data: bytes):
        self.rx += data
        while True:
            n = self.length(self.rx)
            if n == 0 or len(self.rx) < n:
                if len(self.rx) > 256:
                    self.rx = b""
                return
            frame, self.rx = self.rx[:n], self.rx[n:]
            if crc16(frame[:-2]) != struct.unpack("<H", frame[-2:])[0]:
                self.log(device=None, kind="crc", frame=frame.hex())
                self.rx = b""   # resync: a real slave waits for the silence
                return
            self.request(frame[:-2])

    def request(self, f: bytes):
        unit, fc = f[0], f[1]
        targets = [d for d in self.devices.values() if unit in (0, d.unit)]
        for dev in targets:
            answer = self.serve(dev, fc, f)
            if unit != 0 and answer is not None:
                self.send(seal(bytes([unit]) + answer))

    def serve(self, dev: Device, fc: int, f: bytes):
        table = FC_TABLE.get(fc)
        if table is None:
            self.log(device=dev.name, kind="exception", fc=fc, code=1)
            return bytes([fc | 0x80, 1])
        addr, val = struct.unpack(">HH", f[2:6])
        t = dev.tables[table]
        if fc in (1, 2, 3, 4):
            if not dev.has(table, addr, val):
                return self.refuse(dev, fc, 2 if val else 3, addr)
            self.log(device=dev.name, kind="read", table=table, addr=addr, count=val)
            if fc in (3, 4):
                data = b"".join(struct.pack(">H", t[a]) for a in range(addr, addr + val))
            else:
                bits = [t[a] for a in range(addr, addr + val)]
                data = bytes(sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, val, 8))
            return bytes([fc, len(data)]) + data
        if fc in (5, 6):
            if fc == 5 and val not in (0xFF00, 0):
                return self.refuse(dev, fc, 3, addr)
            if not dev.has(table, addr, 1):
                return self.refuse(dev, fc, 2, addr)
            t[addr] = (1 if val else 0) if fc == 5 else val
            self.log(device=dev.name, kind="write", table=table, addr=addr, count=1, values=[t[addr]])
            return f[1:6]
        data = f[7:]
        if not dev.has(table, addr, val):
            return self.refuse(dev, fc, 2, addr)
        if fc == 16:
            vals = [struct.unpack(">H", data[2 * i:2 * i + 2])[0] for i in range(val)]
        else:
            vals = [(data[i // 8] >> (i % 8)) & 1 for i in range(val)]
        for i, v in enumerate(vals):
            t[addr + i] = v
        self.log(device=dev.name, kind="write", table=table, addr=addr, count=val, values=vals)
        return f[1:6]

    def refuse(self, dev, fc, code, addr):
        self.log(device=dev.name, kind="exception", fc=fc, code=code, addr=addr)
        return bytes([fc | 0x80, code])
