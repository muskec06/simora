# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402


def cmd(m, c, arg=0, extra=0):
    m.spi_select()
    for b in bytes([0x40 | c]) + arg.to_bytes(4, "big") + b"\x95":
        m.spi_exchange(b)
    r = 0xFF
    for _ in range(8):
        r = m.spi_exchange(0xFF)
        if r != 0xFF:
            break
    return r, bytes(m.spi_exchange(0xFF) for _ in range(extra))


def init(m):
    assert cmd(m, 0)[0] == 1
    assert cmd(m, 8, 0x1AA, 4) == (1, b"\x00\x00\x01\xAA")
    for _ in range(3):
        cmd(m, 55)
        r = cmd(m, 41, 0x40000000)[0]
    assert r == 0
    r, ocr = cmd(m, 58, 0, 4)
    assert r == 0 and ocr[0] & 0x40


def read_block(m, lba):
    assert cmd(m, 17, lba)[0] == 0
    while m.spi_exchange(0xFF) != 0xFE:
        pass
    data = bytes(m.spi_exchange(0xFF) for _ in range(512))
    m.spi_exchange(0xFF), m.spi_exchange(0xFF)
    return data


def write_block(m, lba, data):
    assert cmd(m, 24, lba)[0] == 0
    m.spi_exchange(0xFF)
    m.spi_exchange(0xFE)
    for b in data + b"\0\0":
        m.spi_exchange(b)
    assert m.spi_exchange(0xFF) & 0x1F == 0x05


def test_init_read_boot_sector_and_csd():
    m = model.load("sdcard")
    assert cmd(m, 17, 0)[0] & 0x04   # not initialized yet
    init(m)
    boot = read_block(m, 0)
    assert boot[54:62] == b"FAT16   " and boot[510:] == b"\x55\xAA"
    assert cmd(m, 9)[0] == 0
    while m.spi_exchange(0xFF) != 0xFE:
        pass
    csd = bytes(m.spi_exchange(0xFF) for _ in range(16))
    assert csd[0] >> 6 == 1 and ((csd[7] & 0x3F) << 16 | csd[8] << 8 | csd[9]) == 127


def test_files_both_ways():
    m = model.load("sdcard")
    init(m)
    m.write_file("/CONFIG.TXT", b"interval=5\n")
    assert m.read_file("/config.txt") == b"interval=5\n"
    assert m.read_file("/NOPE.TXT") is None
    write_block(m, 1000, bytes(range(256)) * 2)
    assert read_block(m, 1000) == bytes(range(256)) * 2


def test_no_card():
    m = model.load("sdcard")
    m.set_input("present", 0)
    assert cmd(m, 0)[0] == 0xFF
