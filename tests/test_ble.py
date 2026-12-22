# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""BLE controller model (S2-13): HCI answers NimBLE depends on, advertising name, the phone's first steps."""
import socket
import struct
import time

from simora.services.ble import BleController, adv_name, uuid_text


def host():
    c = BleController(lambda: 0.0)
    s = socket.create_connection(("127.0.0.1", c.port))
    s.settimeout(1)
    return c, s


def cmd(s, op, params=b""):
    s.sendall(bytes([1]) + struct.pack("<HB", op, len(params)) + params)


def events(s, wait=0.2) -> list:
    time.sleep(wait)
    data = b""
    try:
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
            if len(chunk) < 4096:
                break
    except socket.timeout:
        pass
    out, i = [], 0
    while i < len(data):
        if data[i] == 4:
            n = data[i + 2]
            out.append(("evt", data[i + 1], data[i + 3:i + 3 + n]))
            i += 3 + n
        elif data[i] == 2:
            hdr, n = struct.unpack("<HH", data[i + 1:i + 5])
            out.append(("acl", hdr, data[i + 5:i + 5 + n]))
            i += 5 + n
        else:
            break
    return out


def test_helpers():
    assert adv_name(bytes([2, 1, 6, 11, 9]) + b"verino-ble") == "verino-ble"
    assert uuid_text(b"\x00\x2a") == "2a00"
    assert uuid_text(bytes.fromhex("9ecadc240ee5a9e093f3a3b502004 06e".replace(" ", ""))) == \
        "6e400002-b5a3-f393-e0a9-e50e24dcca9e"


def test_init_commands_and_flow_control():
    c, s = host()
    cmd(s, 0x0C03)
    cmd(s, 0x2002)
    cmd(s, 0x0C35, b"\x01\x01\x00\x01\x00")   # host flow control: no answer (a stale one breaks NimBLE)
    cmd(s, 0x1009)
    ev = events(s)
    assert [(e[1], struct.unpack("<H", e[2][1:3])[0]) for e in ev] == [(0x0E, 0x0C03), (0x0E, 0x2002), (0x0E, 0x1009)]
    assert struct.unpack("<HB", ev[1][2][4:7]) == (251, 8)
    assert ev[2][2][4:10] == bytes.fromhex("01000000dec0")   # c0:de:00:00:00:01 little-endian
    c.close()


def test_advertising_connect_and_remote_version():
    c, s = host()
    assert not c.connect()                     # not advertising yet
    data = bytes([11, 9]) + b"verino-ble"
    cmd(s, 0x2008, bytes([len(data)]) + data.ljust(31, b"\0"))
    cmd(s, 0x200A, b"\x01")
    events(s)
    assert c.events[-1] == {"at_s": 0.0, "kind": "advertising", "name": "verino-ble"}
    assert c.connect()
    ev = events(s)
    meta = [e for e in ev if e[0] == "evt" and e[1] == 0x3E]
    assert meta and meta[0][2][0] == 0x01 and meta[0][2][4] == 1   # connection complete, we are the peripheral
    mtu = [e for e in ev if e[0] == "acl"]
    assert mtu and mtu[0][2][4:] == b"\x02\xf7\x00"                # the phone asks for MTU 247
    cmd(s, 0x041D, struct.pack("<H", 1))       # NimBLE's first question as a peripheral
    ev = events(s)
    assert [e[1] for e in ev] == [0x0F, 0x0C]  # command status, then read remote version complete
    c.disconnect()
    assert c.events[-1]["kind"] == "disconnected"
    c.close()


def test_one_phone_at_a_time_each_with_its_own_address():
    c, s = host()
    data = bytes([11, 9]) + b"verino-ble"
    cmd(s, 0x2008, bytes([len(data)]) + data.ljust(31, b"\0"))
    cmd(s, 0x200A, b"\x01")
    events(s)
    assert c.connect()
    meta = [e for e in events(s) if e[0] == "evt" and e[1] == 0x3E][0][2]
    assert not c.connect() and c.events[-1] == {"at_s": 0.0, "kind": "refused", "reason": "connected already"}
    c.disconnect()
    cmd(s, 0x200A, b"\x01")                    # the device advertises again
    events(s)
    assert c.connect() and c.events[-1]["phone"] == 2
    meta2 = [e for e in events(s) if e[0] == "evt" and e[1] == 0x3E][0][2]
    assert meta[6:12] != meta2[6:12]           # peer address of the connection complete event
    c.close()
