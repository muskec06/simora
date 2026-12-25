# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The other nodes on a CAN bus (S2-17): the runner sends, receives and acknowledges classic CAN frames.

QEMU: the ESP32's TWAI joins a CAN bus whose other client is Simora's bridge (patch hw/misc/simora_can.c), which
connects to this service's port (SIMORA_CAN_PORT). Renode: Simora's SimoraCanBridge (engines/CanBridge.cs) on the
machine's CAN hub connects the same way. esp-emulator: its adapter (engines/espemu.py) hands the frames over itself. Wire format both ways: 16 bytes per frame, can_id (u32 LE; bit 31 =
29-bit id, bit 30 = remote frame), dlc, 3 zero bytes, 8 data bytes.

Scenario:
    services:
      can:
        replies:                                  # answer a frame at once (a node that responds)
          - {when: 0x7E0, send: {id: 0x7E8, data: [0x02, 0x41, 0x0C]}}
    steps:
      - send: {can: {id: 0x100, data: [1, 2, 3]}}            # ext: true for a 29-bit id
      - expect: {can: {id: 0x200, data: [0x2A]}}             # data optional; prefix match

Not modelled: arbitration and timing (frames move at once), error frames, bus-off, acknowledgement failures
(every frame the device sends counts as acknowledged).
"""
import socket
import struct
import threading

EFF, RTR = 1 << 31, 1 << 30


class CanBus:
    def __init__(self, clock, spec: dict | None = None):
        self.clock = clock
        self.replies = (spec or {}).get("replies", [])
        self.frames = []        # at_s, dir ("rx": from the device / "tx": to it), id, ext, rtr, data (list)
        self.lock = threading.RLock()
        self.sock = None
        self.rx = b""
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        """Takes the engine's bridge; when it goes away (a hibernated Renode session) waits for the next one."""
        self.listener.settimeout(60)   # the first connection comes with the engine's start
        while True:
            try:
                s, _ = self.listener.accept()
            except OSError:
                return
            self.listener.settimeout(None)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            with self.lock:
                self.sock, self.rx = s, b""
            try:
                while True:
                    data = s.recv(4096)
                    if not data:
                        break
                    with self.lock:
                        self.rx += data
                        while len(self.rx) >= 16:
                            self.on_frame(self.rx[:16])
                            self.rx = self.rx[16:]
            except OSError:
                pass
            with self.lock:
                if self.sock is s:
                    self.sock = None
            s.close()

    def on_frame(self, b: bytes):
        cid, dlc = struct.unpack_from("<IB", b)
        ext, rtr = bool(cid & EFF), bool(cid & RTR)
        fid = cid & (0x1FFFFFFF if ext else 0x7FF)
        data = [] if rtr else list(b[8:8 + min(dlc, 8)])
        self.frames.append({"at_s": round(self.clock(), 3), "dir": "rx", "id": fid, "ext": ext, "rtr": rtr,
                            "data": data})
        for r in self.replies:
            if r["when"] == fid and r.get("ext", False) == ext:
                self.send(r["send"])

    def send(self, f: dict) -> bool:
        data = bytes(f.get("data", []))[:8]
        cid = f["id"] | (EFF if f.get("ext") else 0) | (RTR if f.get("rtr") else 0)
        b = struct.pack("<IB3x", cid, len(data) if not f.get("rtr") else f.get("len", 0)) + data.ljust(8, b"\0")
        with self.lock:
            self.frames.append({"at_s": round(self.clock(), 3), "dir": "tx", "id": f["id"], "ext": bool(f.get("ext")),
                                "rtr": bool(f.get("rtr")), "data": list(data)})
            if not self.sock:
                return False
            try:
                self.sock.sendall(b)
                return True
            except OSError:
                return False

    def close(self):
        for s in (self.sock, self.listener):
            try:
                if s:
                    s.close()
            except OSError:
                pass
