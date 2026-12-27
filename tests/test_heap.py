# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""simora/heap.py against RAM made by hand: newlib-nano's free list, ESP-IDF's regions, and what counts as a loss."""
import struct

import pytest

from simora.heap import PARTS, Heap, _idf, _nano, judge
from simora.stacks import Ram

BASE = 0x20000000


class Made:
    """RAM with words where they are put."""
    def __init__(self):
        self.data = bytearray(0x2000)

    def put(self, at, *words):
        struct.pack_into(f"<{len(words)}I", self.data, at - BASE, *words)

    def ram(self):
        return Ram(lambda at, n: bytes(self.data[at - BASE:at - BASE + n]))


NANO = {"__malloc_free_list": (BASE, 4), "__malloc_sbrk_start": (BASE + 4, 4), "heap_end": (BASE + 8, 4)}


def test_newlib_nano():
    m = Made()
    assert _nano(m.ram(), NANO) == 0                                  # no malloc() so far
    m.put(BASE, BASE + 0x140, BASE + 0x100, BASE + 0x500)
    m.put(BASE + 0x140, 0x40, BASE + 0x200)
    m.put(BASE + 0x200, 0x80, 0)
    assert _nano(m.ram(), NANO) == 0x400 - 0x40 - 0x80
    m.put(BASE + 0x200, 0x80, BASE + 0x140)                           # malloc() is at work: the list is a ring
    assert _nano(m.ram(), NANO) is None


@pytest.mark.parametrize("lock", [1, 2, 3])
def test_esp_idf(lock):
    """Two regions; the lock before the record's address has another size on each chip."""
    m, syms = Made(), {"registered_heaps": (BASE, 4)}
    first, second = BASE + 0x100, BASE + 0x200
    m.put(BASE, first)
    m.put(first, 1, 2, 3, BASE + 0x800, BASE + 0xC00, *[0] * lock, BASE + 0x800, second)
    m.put(second, 1, 2, 3, BASE + 0x1000, BASE + 0x1800, *[0] * lock, BASE + 0x1000, 0)
    m.put(BASE + 0x800, 0, 0x100, 0x80, 0x3E0)
    m.put(BASE + 0x1000, 0, 0x700, 0x600, 0x7E0)
    assert _idf(m.ram(), syms) == (0x3E0 - 0x100) + (0x7E0 - 0x700)
    m.put(BASE + 0x800, 0, 0x5000, 0x80, 0x3E0)                       # more free than there is
    assert _idf(m.ram(), syms) is None


def seen(tmp_path, use, end=30.0, step=0.25):
    h = Heap(tmp_path / "none.elf", None)
    h.seen = [(2 + i * step, use(2 + i * step)) for i in range(int((end - 2) / step) + 1)]
    return h.report()


def test_what_is_a_loss(tmp_path):
    def busy(t):
        return 5000 + int(t * 7) % 5 * 300
    assert seen(tmp_path, busy)["lost_per_hour"] == 0
    assert seen(tmp_path, lambda t: busy(t) + 4000 * (t > 15))["lost_per_hour"] == 0      # taken once, for good
    assert seen(tmp_path, lambda t: 9000 - 10 * int(t))["lost_per_hour"] == 0             # it comes back
    want, slack = 100 * 2 * 3600, 100 / (28 / PARTS) * 3600
    assert abs(seen(tmp_path, lambda t: busy(t) + 100 * int(t * 2))["lost_per_hour"] - want) <= slack
    assert abs(seen(tmp_path, lambda t: busy(t) + 100 * int(t * 2) + 4000 * (t > 15))["lost_per_hour"] - want) <= slack


def test_too_short_is_said(tmp_path):
    assert seen(tmp_path, lambda t: 1, end=3) is None
    assert "too soon" in judge({"max_lost_per_hour": 0}, None)


def test_a_power_cut_begins_again(tmp_path):
    h = Heap(tmp_path / "none.elf", None)
    h.seen = [(3.0, 500)]
    h.sample(object(), 7.0, t0=6.0)
    assert h.seen == [] and h.next == 8.0


# spikes/heap, esp32c3_leak on 2026-12-27: ten requests a second with two buffers each, every fifth keeps 100 bytes, 1000 bytes stay from request 60. The samples at
# 3.8 and 10.4 s fell between two requests, so the low points alone do not rise from part to part.
LEAK = [12352, 12284, 12404, 12584, 12424, 12652, 12180, 12672, 12784, 12724, 12804, 13032, 12972, 13084, 12984, 13104, 14360, 13808, 14380, 14212, 14432,
        14512, 14452, 14680, 14512, 14700, 14812, 14752, 14408, 15060, 14900]


def _reported(used):
    h = Heap.__new__(Heap)
    h.seen = [(2.0 + 0.3 * i, u) for i, u in enumerate(used)]
    return h.report()["lost_per_hour"]


def test_a_sample_between_two_buffers_does_not_hide_a_loss():
    true = 100 / 0.5 * 3600   # 100 bytes each half second
    assert 0.7 * true < _reported(LEAK) < 1.3 * true
    kept = [u - 100 * int((0.3 * i + 2.0) / 0.5) for i, u in enumerate(LEAK)]   # the same requests, all given back but the 1000 bytes
    assert _reported(kept) == 0
