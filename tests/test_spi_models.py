# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SPI models and the bus server: routing by chip select, framing-independent devices, traces."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402
from simora.bridge import SpiBusServer  # noqa: E402


def cycle(srv, cs, data):
    srv.chip_select(cs, True)    # a chip select counts once driven high (pull-up until then)
    srv.chip_select(cs, False)
    r = srv.exchange(bytes(data))
    srv.chip_select(cs, True)
    return r


def bus():
    adc, flash = model.load("mcp3008"), model.load("w25q32")
    return SpiBusServer([("adc", "PB0", adc), ("flash", "PA4", flash)], lambda: 1.5), adc, flash


def test_mcp3008_8bit_segments_and_other_framing():
    srv, adc, _ = bus()
    try:
        adc.set_input("ch3_v", 1.0)
        r = cycle(srv, "PB0", [0x01, 0x80 | 0x30, 0x00])   # figure 6-1: start, SGL CH3, dummy
        assert ((r[1] & 3) << 8 | r[2]) == int(1024 * 1.0 / 3.3)
        # 5-bit command in one byte (start bit at bit 4): null bit, B9..B4 in byte 1, B3..B0 in byte 2
        r = cycle(srv, "PB0", [0b00011011, 0x00, 0x00])
        v = int(1024 * 1.0 / 3.3)
        assert r[0] == 0xFF and r[1] & 0x80 and not r[1] & 0x40   # high impedance, then the null bit
        assert ((r[1] & 0x3F) << 4 | r[2] >> 4) == v
    finally:
        srv.close()


def test_mcp3008_differential_negative_gives_zero():
    srv, adc, _ = bus()
    try:
        adc.set_input("ch0_v", 0.5)
        adc.set_input("ch1_v", 1.0)
        r = cycle(srv, "PB0", [0x01, 0x00, 0x00])   # DIFF pair 0: CH0 - CH1 < 0
        assert ((r[1] & 3) << 8 | r[2]) == 0
        r = cycle(srv, "PB0", [0x01, 0x10, 0x00])   # pair 1: CH1 - CH0
        assert ((r[1] & 3) << 8 | r[2]) == int(1024 * 0.5 / 3.3)
    finally:
        srv.close()


def test_flash_id_program_read_erase_and_routing():
    srv, _, flash = bus()
    flash.strict = False                       # its busy times: tests/test_max17048.py
    try:
        assert cycle(srv, "PA4", [0x9F, 0, 0, 0])[1:] == bytes([0xEF, 0x40, 0x16])
        cycle(srv, "PA4", [0x02, 0x00, 0x10, 0x00, 0xAA])              # no write enable: ignored
        assert cycle(srv, "PA4", [0x03, 0x00, 0x10, 0x00, 0])[4] == 0xFF
        cycle(srv, "PA4", [0x06])
        assert cycle(srv, "PA4", [0x05, 0])[1] & 0x02                  # WEL
        cycle(srv, "PA4", [0x02, 0x00, 0x10, 0xFF, 0x12, 0x34])        # wraps within the page
        assert cycle(srv, "PA4", [0x03, 0x00, 0x10, 0x00, 0])[4] == 0x34
        assert cycle(srv, "PA4", [0x03, 0x00, 0x10, 0xFF, 0])[4] == 0x12
        cycle(srv, "PA4", [0x06])
        cycle(srv, "PA4", [0x20, 0x00, 0x10, 0x00])
        assert cycle(srv, "PA4", [0x03, 0x00, 0x10, 0xFF, 0])[4] == 0xFF
        assert cycle(srv, "PB1", [0x9F, 0])[1] == 0xFF                 # nobody selected: MISO high
        assert srv.by_cs["PA4"].trace[0] == (1.5, "T 9F 00 00 00 > FF EF 40 16")
        assert srv.by_cs["PB0"].trace == []
    finally:
        srv.close()


def test_chip_select_low_from_reset_does_not_select():
    srv, _, _ = bus()
    try:
        srv.chip_select("PB0", False)        # output latch after reset, pin not yet driven by the firmware
        assert cycle(srv, "PA4", [0x9F, 0, 0, 0])[1:] == bytes([0xEF, 0x40, 0x16])
        assert srv.by_cs["PB0"].trace == []
    finally:
        srv.close()


def test_register_device_over_spi():
    spec = {"name": "acc", "bus": {"spi": {"read_bit": 0x80, "increment_bit": 0x40}},
            "registers": [{"addr": 0x0F, "name": "who_am_i", "reset": 0x33, "access": "ro"},
                          {"addr": 0x20, "name": "ctrl1", "reset": 0x07, "access": "rw"},
                          {"addr": 0x21, "name": "ctrl2", "access": "rw"}]}
    dev = model.RegisterDevice(spec)
    dev.spi_select()
    dev.spi_exchange(0x80 | 0x0F)
    assert dev.spi_exchange(0) == 0x33
    dev.spi_select()
    dev.spi_exchange(0x40 | 0x20)          # write, auto-increment
    dev.spi_exchange(0x57)
    dev.spi_exchange(0x09)
    assert dev.reg("ctrl1") == b"\x57" and dev.reg("ctrl2") == b"\x09"
    dev.spi_select()
    dev.spi_exchange(0x80 | 0x20)          # read without increment: the same register twice
    assert [dev.spi_exchange(0), dev.spi_exchange(0)] == [0x57, 0x57]


def _shift(dev, n):
    dev.spi_select()
    out = bytes(dev.spi_exchange(0xFF) for _ in range(n))
    dev.spi_deselect()
    return out


def test_max31855_frame_and_faults():
    m = model.load("max31855")
    m.set_input("thermocouple_c", 123.25)
    m.set_input("internal_c", 25.5)
    w = int.from_bytes(_shift(m, 4), "big")
    assert (w >> 18) * 0.25 == 123.25 and (w >> 4 & 0xFFF) * 0.0625 == 25.5
    assert w & 0x10007 == 0
    m.set_input("thermocouple_c", -20.5)
    m.set_input("internal_c", -1.0)
    m.set_input("fault", 4)
    w = int.from_bytes(_shift(m, 5), "big") >> 8         # the fifth byte reads 0
    assert (((w >> 18) ^ 0x2000) - 0x2000) * 0.25 == -20.5
    assert (((w >> 4 & 0xFFF) ^ 0x800) - 0x800) * 0.0625 == -1.0
    assert w & 0x10007 == 0x10004                        # fault flag and short to VCC


def test_max6675_frame_clip_and_open():
    k = model.load("max6675")
    k.set_input("thermocouple_c", 300.25)
    w = int.from_bytes(_shift(k, 2), "big")
    assert w == 0x2588 and w >> 3 == 1201
    k.inputs["thermocouple_c"] = -5.0                    # past the scenario range: the code still clips
    assert int.from_bytes(_shift(k, 2), "big") == 0      # clips at 0
    k.set_input("thermocouple_c", 1024.0)
    assert int.from_bytes(_shift(k, 2), "big") >> 3 == 4095
    k.set_input("open", 1)
    assert int.from_bytes(_shift(k, 2), "big") & 4
