# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The scenario key `clock`: the firmware's counters, found by symbol, and their value."""
import struct

import pytest

from simora.elfsym import symbols
from simora.runutil import clock_ms, free_port


@pytest.mark.parametrize("clock, turn_us", [({"millis_turns_in": "3s"}, 2**32 * 1000), ({"micros_turns_in": "500ms"}, 2**32)])
def test_the_counter_is_that_far_from_its_turn(clock, turn_us):
    left_ms = (turn_us - clock_ms(clock) * 1000) / 1000
    assert left_ms == pytest.approx({"3s": 3000, "500ms": 500}[next(iter(clock.values()))], abs=1)


def test_a_turn_too_far_away_is_refused():
    with pytest.raises(ValueError, match="at most 4295 s"):
        clock_ms({"micros_turns_in": "5000s"})


def elf(names: dict) -> bytes:
    """The parts of an ELF file that hold symbols."""
    strings, entries = b"\0", struct.pack("<IIIBBH", 0, 0, 0, 0, 0, 0)
    for n, (value, section) in names.items():
        entries += struct.pack("<IIIBBH", len(strings), value, 4, 1, 0, section)
        strings += n.encode() + b"\0"
    head, body = 52, strings + entries
    table = struct.pack("<10I", *[0] * 10) + struct.pack("<10I", 0, 2, 0, 0, head + len(strings), len(entries), 2, 0, 4, 16) + \
        struct.pack("<10I", 0, 3, 0, 0, head, len(strings), 0, 0, 1, 0)
    ident = b"\x7fELF\x01\x01\x01".ljust(16, b"\0")
    return ident + struct.pack("<HHIIIIIHHHHHH", 2, 40, 1, 0, 0, head + len(body), 0, 52, 0, 0, 40, 3, 0) + body + table


def test_symbols_of_an_elf_file(tmp_path):
    f = tmp_path / "x.elf"
    f.write_bytes(elf({"main": (0x08000101, 1), "uwTick": (0x20000168, 3), "elsewhere": (0, 0)}))
    assert symbols(f, ["uwTick", "main", "elsewhere", "g_ms"]) == {"main": 0x08000101, "uwTick": 0x20000168}
    f.write_bytes(b"\x7fELF\x02\x01" + bytes(60))
    with pytest.raises(ValueError, match="32-bit"):
        symbols(f, ["main"])


def test_a_free_port_is_below_the_ports_of_outgoing_connections():
    ports = {free_port() for _ in range(20)}
    assert len(ports) > 1 and all(20000 <= p < 32000 for p in ports)
