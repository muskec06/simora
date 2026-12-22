# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.services.modbus import ModbusBus, crc16, seal  # noqa: E402


def bus():
    b = ModbusBus(lambda: 0.0, {"uart": 2, "devices": {
        "meter": {"unit": 1, "input": {"start": 0, "values": [2301, 52]}, "holding": {"start": 16, "values": [0, 0]},
                  "coils": {"start": 0, "values": [0] * 10}}}})
    b.sent = []
    b.send = b.sent.append
    return b


def test_crc():
    assert crc16(bytes([1, 3, 0, 0, 0, 10])) == 0xCDC5


def test_read_input_in_pieces():
    b = bus()
    q = seal(bytes([1, 4, 0, 0, 0, 2]))
    b.on_bytes(q[:3])
    assert b.sent == []
    b.on_bytes(q[3:])
    assert b.sent == [seal(bytes([1, 4, 4]) + struct.pack(">HH", 2301, 52))]
    assert b.events[-1]["kind"] == "read" and b.events[-1]["table"] == "input"


def test_writes_and_coils():
    b = bus()
    b.on_bytes(seal(bytes([1, 6, 0, 16, 0x04, 0xD2])))
    assert b.devices["meter"].tables["holding"][16] == 1234 and b.sent[-1] == seal(bytes([1, 6, 0, 16, 0x04, 0xD2]))
    b.on_bytes(seal(bytes([1, 15, 0, 0, 0, 10, 2, 0xA5, 0x02])))
    t = b.devices["meter"].tables["coils"]
    assert [t[i] for i in range(10)] == [1, 0, 1, 0, 0, 1, 0, 1, 0, 1]
    b.on_bytes(seal(bytes([1, 1, 0, 0, 0, 10])))
    assert b.sent[-1] == seal(bytes([1, 1, 2, 0xA5, 0x02]))


def test_exceptions_crc_other_unit_broadcast():
    b = bus()
    b.on_bytes(seal(bytes([1, 3, 0, 17, 0, 2])))      # 18 is outside
    assert b.sent[-1] == seal(bytes([1, 0x83, 2]))
    n = len(b.sent)
    bad = bytearray(seal(bytes([1, 4, 0, 0, 0, 1])))
    bad[-1] ^= 1
    b.on_bytes(bytes(bad))
    b.on_bytes(seal(bytes([9, 4, 0, 0, 0, 1])))      # nobody is unit 9
    assert len(b.sent) == n and b.events[-1]["kind"] != "read"
    b.on_bytes(seal(bytes([0, 6, 0, 17, 0, 7])))     # broadcast: taken, not answered
    assert b.devices["meter"].tables["holding"][17] == 7 and len(b.sent) == n
    b.set("meter", {"input": {"start": 1, "values": [60]}})
    b.on_bytes(seal(bytes([1, 4, 0, 1, 0, 1])))
    assert b.sent[-1] == seal(bytes([1, 4, 2, 0, 60]))
