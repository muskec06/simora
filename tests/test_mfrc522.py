# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MFRC522 model and its card against the data sheets (NXP MFRC522 rev. 3.9, NTAG21x rev. 3.2, MF1S50 rev. 3.2)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402
from simora.check import input_problems  # noqa: E402

FC = 13.56e6


def crc_a(d: bytes) -> bytes:   # bit by bit, not as in the model
    c = 0x6363
    for b in d:
        for i in range(8):
            c = c >> 1 ^ (0x8408 if (c ^ b >> i) & 1 else 0)
    return c.to_bytes(2, "little")


class Reader:
    """A host on the model's SPI: 1 us per transfer."""
    def __init__(self, strict=True, start=True):
        self.m = model.load("mfrc522")
        self.m.strict = strict
        if start:
            self.m.now += 0.001
            for reg, v in ((0x2A, 0x80), (0x2B, 169), (0x2D, 39), (0x15, 0x40), (0x14, 0x83)):
                self.wr(reg, v)
            self.m.now += 0.006

    def xfer(self, *b):
        self.m.now += 1e-6
        self.m.spi_select()
        out = [self.m.spi_exchange(x) for x in b]
        self.m.spi_deselect()
        return out

    def wr(self, reg, *v):
        self.xfer(reg << 1, *v)

    def rd(self, reg, n=1):
        return bytes(self.xfer(*[0x80 | reg << 1] * n, 0)[1:])

    def send(self, frame, bits=0):
        """(answer or None, seconds from StartSend)."""
        self.wr(0x01, 0)
        self.wr(0x04, 0x7F)
        self.wr(0x0A, 0x80)
        self.wr(0x09, *frame)
        self.wr(0x01, 0x0C)
        self.wr(0x0D, 0x80 | bits)
        t0 = self.m.now
        while not (irq := self.rd(0x04)[0]) & 0x21:
            assert self.m.now - t0 < 0.1
        n = self.rd(0x0A)[0]
        return (self.rd(0x09, n) if n else b"") if irq & 0x20 else None, self.m.now - t0


REQA, WUPA, HLTA = b"\x26", b"\x52", b"\x50\x00" + crc_a(b"\x50\x00")


def select(r, sel):
    part, _ = r.send(bytes([sel, 0x20]))
    body = bytes([sel, 0x70]) + part
    return part, r.send(body + crc_a(body))[0]


def test_reset_values_and_start_up():
    r = Reader(start=False)
    assert r.rd(0x01) == b"\x30"                        # RcvOff, and PowerDown while the oscillator starts (8.8.2)
    r.wr(0x2B, 7)
    r.m.now = 1024 / 27.12e6 + 1e-6
    assert (r.rd(0x01), r.rd(0x2B), r.rd(0x37), r.rd(0x19)) == (b"\x20", b"\0", b"\x92", b"\x4D")
    r.wr(0x2B, 7)
    assert r.rd(0x2B) == b"\x07"
    r.wr(0x01, 0x0F)
    r.m.now += 0.001
    assert r.rd(0x2B) == b"\0"                          # SoftReset (10.3.1.10)


def test_four_byte_card():
    r = Reader()
    r.m.set_input("card", "04 a1:b2 c3")
    r.m.now += 0.006
    atqa, took = r.send(REQA, 7)
    assert atqa == b"\x04\x00"                          # MF1S503yX, table 11, low byte first
    # start and 7 bits, FDT for a last bit 0 (REQA 26h ends in 0), answer: start, 2 * 9 bits, end
    want = 8 * 128 / FC + (9 * 128 + 20) / FC + 20 * 128 / FC
    assert want <= took < want + 4e-6
    part, sak = select(r, 0x93)
    assert part == bytes.fromhex("04A1B2C3") + bytes([0x04 ^ 0xA1 ^ 0xB2 ^ 0xC3])
    assert sak == b"\x08" + crc_a(b"\x08")              # table 12


def test_seven_byte_card_has_two_cascade_levels():
    r = Reader()
    r.m.set_input("card", "04112233445566")
    r.m.now += 0.006
    assert r.send(REQA, 7)[0] == b"\x44\x00"            # NTAG21x table 24
    part, sak = select(r, 0x93)
    assert part[:4] == bytes.fromhex("88041122") and sak == b"\x04" + crc_a(b"\x04")
    part, sak = select(r, 0x95)
    assert part[:4] == bytes.fromhex("33445566") and sak == b"\0" + crc_a(b"\0")   # table 25


def test_no_card_is_told_by_the_timer():
    r = Reader()
    got, took = r.send(REQA, 7)
    want = (1 + 7 + 2) * 128 / FC + (2 * 169 + 1) * 40 / FC      # the frame, then equation 5
    assert got is None and want <= took < want + 4e-6
    r.wr(0x2A, 0x00)                                    # TAuto off: nothing ends the wait
    r.wr(0x04, 0x7F)
    r.wr(0x09, 0x26)
    r.wr(0x01, 0x0C)
    r.wr(0x0D, 0x87)
    r.m.now += 1
    assert not r.rd(0x04)[0] & 0x21


def test_halt_and_wake():
    r = Reader()
    r.m.set_input("card", "04A1B2C3")
    r.m.now += 0.006
    assert r.send(HLTA)[0] is None and r.send(REQA, 7)[0]         # HLTA counts in ACTIVE only
    assert r.send(REQA, 7)[0] is None                             # unexpected in READY: back to IDLE, silently
    r.send(REQA, 7)
    select(r, 0x93)
    assert r.send(HLTA)[0] is None
    assert r.send(REQA, 7)[0] is None and r.send(WUPA, 7)[0]
    r.wr(0x14, 0x80)                                              # field off and on: the card forgets HALT
    r.wr(0x14, 0x83)
    assert r.send(REQA, 7)[0] is None                             # not ready within 5 ms
    r.m.now += 0.006
    assert r.send(REQA, 7)[0]


@pytest.mark.parametrize("reg,value", [(0x14, 0x80), (0x15, 0x00), (0x12, 0x10)])   # field, 100 % ASK, 106 kBd
def test_no_answer_without_the_right_set_up(reg, value):
    r = Reader(strict=False)
    r.m.set_input("card", "04A1B2C3")
    assert r.send(REQA, 7)[0]
    r = Reader(strict=False)
    r.m.set_input("card", "04A1B2C3")
    r.wr(reg, value)
    assert r.send(REQA, 7)[0] is None


def test_card_taken_away_during_its_answer():
    r = Reader()
    r.m.set_input("card", "04A1B2C3")
    r.m.now += 0.006
    r.wr(0x09, 0x26)
    r.wr(0x01, 0x0C)
    r.wr(0x0D, 0x87)
    r.m.now += 200e-6
    r.m.set_input("card", "")
    r.m.now += 0.01
    assert r.rd(0x04)[0] & 0x20 == 0


def test_crc_coprocessor_and_fifo():
    r = Reader()
    r.wr(0x11, 0x3D)                                    # preset 6363h
    r.wr(0x09, 0x50, 0x00)
    r.wr(0x01, 0x03)
    assert r.rd(0x05)[0] & 0x04 and r.rd(0x22) + r.rd(0x21) == crc_a(b"\x50\x00")
    r.wr(0x01, 0x00)
    r.wr(0x09, *range(65))
    assert r.rd(0x0A) == b"\x40" and r.rd(0x06)[0] & 0x10       # BufferOvfl
    r.wr(0x0A, 0x80)
    assert r.rd(0x0A) == b"\0" and not r.rd(0x06)[0] & 0x10


def test_card_input_is_checked():
    spec = model.load("mfrc522").spec
    for bad in ("04A1B2", "04A1B2C3D4", "04A1B2CG", "88A1B2C3", 4112233, "zz"):
        with pytest.raises(ValueError):
            model.load("mfrc522").set_input("card", bad)
        assert len(input_problems(spec, {"card": bad}, "x")) == 1
    assert input_problems(spec, {"card": "04E12345"}, "x") == [] == input_problems(spec, {"card": ""}, "x")
    assert len(input_problems(model.load("bme280").spec, {"temperature_c": "warm"}, "x")) == 1
