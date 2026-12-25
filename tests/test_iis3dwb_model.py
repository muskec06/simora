# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""IIS3DWB model against ST DS12569 rev 8 and AN5444 rev 3."""
import math

import pytest

from simora.model import load
from simora.signals import Signal

RATE = 26667


def xfer(m, *out, n=0):
    m.spi_select()
    got = [m.spi_exchange(b) for b in (*out, *[0] * n)]
    m.spi_deselect()
    return bytes(got[len(out):])


def on(m, fs=2, mode=6, **inputs):
    for k, v in inputs.items():
        m.set_input(k, v)
    xfer(m, 0x09, 0x0A)
    xfer(m, 0x10, 0xA0 | fs << 2)
    xfer(m, 0x0A, mode)


def after(m, samples):
    m.now = m.on_at + (samples + 0.5) / RATE


def status(m):
    b = xfer(m, 0xBA, n=2)
    return b[0] | (b[1] & 3) << 8, b[1] & 0xF8


def word(b):
    return tuple(int.from_bytes(b[i:i + 2], "little", signed=True) for i in (1, 3, 5))


def test_identity_and_defaults():
    m = load("iis3dwb")
    assert xfer(m, 0x8F, n=1) == b"\x7b"
    assert xfer(m, 0x92, n=1) == b"\x04"


@pytest.mark.parametrize("fs, sens", [(0, 0.061), (1, 0.488), (2, 0.122), (3, 0.244)])
def test_scale_and_clipping(fs, sens):
    m = load("iis3dwb")
    on(m, fs, x_mg=1000, y_mg=-1500, z_mg=40000)
    after(m, 400)
    xyz = word(b"\0" + xfer(m, 0xA8, n=6))
    assert xyz == (round(1000 / sens), round(-1500 / sens), 32767)


def test_fifo_words_in_order_with_tags():
    m = load("iis3dwb")
    on(m, x_mg=Signal({"sine": {"amp": 1000, "hz": 500}}))
    after(m, 300)
    assert status(m) == (300, 0)
    data = xfer(m, 0xF8, n=300 * 7)                # one burst: the address goes back to the tag by itself
    assert status(m)[0] == 0
    for k in range(300):
        w = data[7 * k:7 * k + 7]
        assert w[0] >> 3 == 2 and w[0] >> 1 & 3 == k % 4 and w[0].bit_count() % 2 == 0
        t = (k + 1) / RATE
        assert word(w)[0] == pytest.approx(min(1, t / 10e-3) * 1000 * math.sin(2 * math.pi * 500 * t) / 0.122, abs=0.51)


def test_flags_of_a_full_and_an_overrun_fifo():
    m = load("iis3dwb")
    on(m)
    xfer(m, 0x07, 100)
    for n, want in ((99, (99, 0)), (100, (100, 0x80)), (510, (510, 0x80)), (511, (511, 0xA0)), (512, (512, 0xA0)), (600, (512, 0xE8))):
        after(m, n)
        assert status(m) == want, n
    assert status(m) == (512, 0xE0)                 # the latched flag goes with the read, the other with a word
    first = xfer(m, 0xF8, n=7)
    assert first[0] >> 1 & 3 == 88 % 4              # 600 made, 512 kept: the oldest is sample 88
    assert status(m) == (511, 0xA0)


def test_fifo_mode_stops_and_bypass_empties():
    m = load("iis3dwb")
    on(m, mode=1)
    after(m, 900)
    assert status(m)[0] == 512 and xfer(m, 0xF8, n=7)[0] >> 1 & 3 == 0
    xfer(m, 0x0A, 0)
    assert status(m) == (0, 0)


def test_depth_ends_at_the_watermark():
    m = load("iis3dwb")
    on(m)
    xfer(m, 0x07, 50, 0x80)
    after(m, 80)
    assert status(m) == (50, 0xE8)


def test_batch_counter():
    m = load("iis3dwb")
    on(m)
    xfer(m, 0x0B, 0x01, 0x04)                       # 260
    after(m, 259)
    assert status(m)[1] & 0x10 == 0
    after(m, 260)
    assert status(m)[1] & 0x10 and not status(m)[1] & 0x10


def test_int1_rises_when_the_watermark_is_reached():
    m = load("iis3dwb")
    on(m)
    xfer(m, 0x07, 200)
    xfer(m, 0x0D, 0x08)
    (name, level, ns), = m.line_plans()
    assert (name, level) == ("int1", 1) and ns == pytest.approx(200 / RATE * 1e9, abs=2)
    after(m, 200)
    m.tick()
    assert m.lines["int1"] == 1
    xfer(m, 0xF8, n=7 * 10)
    assert m.lines["int1"] == 0
    (_, _, ns), = m.line_plans()
    assert ns == pytest.approx(9.5 / RATE * 1e9, abs=2)      # ten more; half a sample has passed
    xfer(m, 0x12, 0x24)                             # active low
    assert m.lines["int1"] == 1


def test_one_axis_is_chosen_in_power_down():
    m = load("iis3dwb")
    xfer(m, 0x15, 2)
    on(m, x_mg=1000, y_mg=1000, z_mg=1000)
    xfer(m, 0x15, 3)                                # on: no effect until the next start
    after(m, 300)
    assert word(b"\0" + xfer(m, 0xA8, n=6)) == (0, round(1000 / 0.122), 0)


def test_drdy_mask_marks_the_first_samples():
    m = load("iis3dwb")
    xfer(m, 0x13, 0x08)
    on(m)
    after(m, 12)
    assert xfer(m, 0x9E, n=1) == b"\0"
    after(m, 13)
    assert xfer(m, 0x9E, n=1) == b"\1"
    data = xfer(m, 0xF8, n=13 * 7)
    assert [word(data[7 * k:])[0] for k in (0, 11, 12)] == [0x7FFF, 0x7FFF, 0]


def test_its_own_clock_and_software_reset():
    m = load("iis3dwb")
    on(m, rate_error_pct=2)
    m.now += 0.01
    assert status(m)[0] == int(0.01 * RATE * 1.02)
    xfer(m, 0x12, 0x01)
    m.now += 1
    assert status(m) == (0, 0) and xfer(m, 0x90, n=1) == b"\0"
    xfer(m, 0x12, 0x00)                             # no IF_INC: the same register again
    assert xfer(m, 0x8F, n=2) == b"\x7b\x7b"
