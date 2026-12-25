# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The life of the flash from the bytes written (simora/flashfill.py)."""
import struct

import pytest

from simora.flashfill import FlashFill, partitions, used_up
from simora.flashwear import YEAR_S

STM32 = {"engine": "renode", "platform": "stm32:STM32G071RB"}


def log_store(saves, size=64, area=8192, every=60.0, fill=None, base=0x0801C000):
    """An app that appends `size` bytes every `every` seconds to a store of two areas and erases an area before it goes there."""
    fill = fill or FlashFill(STM32, 2 * area)
    flash, at = bytearray(b"\xff" * 2 * area), 0
    fill.sample(0, {base: bytes(flash)})
    for n in range(1, saves + 1):
        if at % area == 0:                 # `size` divides `area`
            at %= 2 * area
            flash[at:at + area] = b"\xff" * area
        flash[at:at + size] = bytes([n % 255]) * size
        at += size
        fill.sample(n * every, {base: bytes(flash)})
    return fill


@pytest.mark.parametrize("saves", [3, 40, 500])      # 500 saves: nearly twice round both areas
def test_life_is_cycles_times_store_by_rate(saves):
    got = log_store(saves).life(saves * 60.0)
    assert got["life_years"] == pytest.approx(10_000 * 16384 / (64 / 60) / YEAR_S, rel=0.01) and got["bytes_per_day"] == 64 * 1440


def test_two_saves_are_no_pace_and_quiet_counts():
    assert log_store(2).life(120) is None
    assert log_store(5).life(5000 * 60)["life_years"] > 100 * log_store(5).life(300)["life_years"]


def test_without_a_size_nothing_is_said():
    assert log_store(20, fill=FlashFill(STM32)).life(1200) is None


def test_state_bits_use_nothing_up():
    old = b"\xf0" + b"\xff" * 2047
    assert used_up(old, b"\xc0" + old[1:]) == []
    assert used_up(b"\0" * 1024, b"\xff" * 1024) == []          # Renode's flash before its first erase
    assert used_up(b"\1" * 1024, b"\2" * 32 + b"\xff" * 992) == [(0, 32)]   # erased and begun again


def esp_image(rows, size=0x20000):
    b = bytearray(b"\xff" * size)
    for i, (kind, sub, at, n, label) in enumerate(rows):
        b[0x8000 + 32 * i:0x8020 + 32 * i] = b"\xaa\x50" + struct.pack("<BBII16sI", kind, sub, at, n, label.encode(), 0)
    return b


def test_the_partition_table_tells_the_store():
    rows = [(1, 2, 0x9000, 0x6000, "nvs"), (0, 0, 0x10000, 0x10000, "factory")]
    image = esp_image(rows)
    assert partitions(bytes(image)) == [(at, n, kind, sub, label) for kind, sub, at, n, label in rows]
    for engine, whole in (("qemu", False), ("esp-emu", True)):
        f, b = FlashFill({"engine": engine}), bytearray(image)
        f.sample(0, {0: bytes(b)})
        for n in range(10):
            b[0x9000 + 96 * n:0x9060 + 96 * n] = b"\1" * 96
            b[0x10000 + 32 * n] = 1                             # a program written by an update is no store
            if not whole:
                f.sample(n + 1, {0: bytes(b)})
        if whole:
            f.sample(10, {0: bytes(b)})
        got = f.whole_run(10) if whole else f.life(10)
        assert got["store"] == "nvs" and got["size"] == 0x5000
        assert got["life_years"] == pytest.approx(100_000 * 0x5000 / 96 / YEAR_S, rel=0.01)


def test_a_store_that_may_have_gone_round_is_not_told_from_two_pictures():
    f, b = FlashFill({"engine": "esp-emu"}), esp_image([(1, 2, 0x9000, 0x6000, "nvs")])
    f.sample(0, {0: bytes(b)})
    b[0x9000:0xE000] = bytes(0x5000)
    f.sample(10, {0: bytes(b)})
    assert f.whole_run(10) is None
