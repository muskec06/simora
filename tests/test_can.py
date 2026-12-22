# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
import socket
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import runner  # noqa: E402
from simora.services.can import CanBus  # noqa: E402


def frame(cid, data, ext=False):
    return struct.pack("<IB3x", cid | (1 << 31 if ext else 0), len(data)) + bytes(data).ljust(8, b"\0")


def test_frames_both_ways_and_replies():
    bus = CanBus(lambda: 0.5, {"replies": [{"when": 0x7E0, "send": {"id": 0x7E8, "data": [4, 0x41]}}]})
    s = socket.create_connection(("127.0.0.1", bus.port))
    s.sendall(frame(0x7E0, [2, 1, 0x0C]) + frame(0x18FEF100, [1], ext=True))
    got = s.recv(16)
    assert got == frame(0x7E8, [4, 0x41])
    for _ in range(50):
        if len([f for f in bus.frames if f["dir"] == "rx"]) == 2:
            break
        time.sleep(0.01)
    rx = [f for f in bus.frames if f["dir"] == "rx"]
    assert rx[0]["id"] == 0x7E0 and rx[0]["data"] == [2, 1, 0x0C]
    assert rx[1]["ext"] and rx[1]["id"] == 0x18FEF100
    assert bus.send({"id": 0x200, "data": [42]})
    assert s.recv(16) == frame(0x200, [42])
    bus.close()
    s.close()


def test_describe_can():
    assert runner._describe({"send": {"can": {"id": 0x200, "data": [42]}}}) == "send can 200 2a"
    assert runner._describe({"expect": {"can": {"id": 0x201, "data": [42]}}}) == "can 201 2a"
