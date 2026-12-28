# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SPI on pins that the firmware drives by hand (phase 31/05b): what bridge.py answers ahead of a byte, and what check says."""
import copy
import random

import pytest
import yaml

from simora.bridge import SpiBusServer, wire_edges
from simora.check import check
from simora.model import MODELS, load

SPI = sorted(f.stem for f in MODELS.glob("*.yaml") if "spi" in (yaml.safe_load(f.read_text()).get("bus") or {}))


@pytest.mark.parametrize("name", SPI)
def test_an_answer_never_hangs_on_bits_that_are_still_to_come(name):
    """The engine asks before the byte is in: bit k of an answer may hang on the bits before it (SPI_ANSWERS_WITHIN), never on later ones."""
    m, rnd, within = load(name), random.Random(name), False
    m.now = 1.0
    for _ in range(60):
        m.now += 0.01
        m.spi_select()
        first = rnd.randrange(256)
        for i in range(6):
            byte = first if i == 0 else rnd.randrange(256)
            full = copy.deepcopy(m).spi_exchange(byte)
            for known in range(8):
                part = copy.deepcopy(m).spi_exchange(byte & (0xFF00 >> known) & 0xFF)
                assert (part ^ full) >> (7 - known) & 1 == 0, f"byte {i} after {first:02X}: bit {7 - known}"
                within |= known == 0 and part != full
            m.spi_exchange(byte)
        m.spi_deselect()
    assert within <= m.SPI_ANSWERS_WITHIN


def by_hand(srv, name, mode, data):
    """The engine's part (esp32_gpio.c wires_update, PinParts.cs WireEdge) against a firmware that moves the pins in this mode."""
    part = next(p for p in srv.by_cs.values() if p.name == name)
    idle, late = mode >> 1, mode & 1
    srv.chip_select(part.cs, True)
    srv.chip_select(part.cs, False)
    edge, ans = wire_edges(part.model)[idle], int(srv.ahead().split()[0], 16)
    st = {"bits": 0, "in": 0, "ans": ans, "miso": 1 if edge == "f" else ans >> 7, "clk": idle, "mosi": 0}

    def clock(level):
        if level == st["clk"]:
            return
        st["clk"] = level
        sample = level == 1 if edge == "r" else level == 0
        if sample:
            st["in"], st["bits"] = st["in"] << 1 | st["mosi"], st["bits"] + 1
            if st["bits"] == 8:
                srv.exchange(bytes([st["in"]]), bytes([st["ans"]]))
                st.update(bits=0, ans=int(srv.ahead().split()[0], 16))
                st["in"] = 0
            elif part.model.SPI_ANSWERS_WITHIN:
                st["ans"] = int(srv.ahead(st["bits"], st["in"]).split()[0], 16)
        if not sample or edge == "F":
            st["miso"] = st["ans"] >> 7 - st["bits"] & 1

    out = []
    for b in data:
        got = 0
        for k in range(7, -1, -1):
            if late:
                clock(1 - idle)
            st["mosi"] = b >> k & 1
            if late:
                clock(idle)
                got = got << 1 | st["miso"]
            else:
                got = got << 1 | st["miso"]   # the part shows its bit before the sampling edge
                clock(1 - idle)
                clock(idle)
        out.append(got)
    srv.chip_select(part.cs, True)
    return out


@pytest.fixture
def bus():
    parts = {n: load(n) for n in ("w25q32", "max31865", "mcp3008", "max31855")}
    for m in parts.values():
        m.now = 1.0
    srv = SpiBusServer([(n, f"GPIO{i}", m) for i, (n, m) in enumerate(parts.items())], lambda: 0.0)
    yield srv, parts
    srv.close()


def test_by_hand_gives_what_the_unit_gives(bus):
    srv, parts = bus
    parts["mcp3008"].set_input("ch0_v", 1.5)
    for name, mode, data in (("w25q32", 0, [0x9F, 0, 0, 0]), ("w25q32", 3, [0x9F, 0, 0, 0]), ("mcp3008", 0, [1, 0x80, 0]), ("max31855", 0, [0] * 4)):
        twin = copy.deepcopy(parts[name])
        twin.spi_select()
        assert by_hand(srv, name, mode, data) == [twin.spi_exchange(b) for b in data], name
    for mode, value in ((1, 0x10), (3, 0x01)):   # 3-wire, 50 Hz
        by_hand(srv, "max31865", mode, [0x80, value])
        assert by_hand(srv, "max31865", mode, [0, 0])[1] == value
    log = next(p for p in srv.by_cs.values() if p.name == "w25q32").trace[0][1]
    assert log == "T 9F 00 00 00 > " + " ".join(f"{b:02X}" for b in by_hand(srv, "w25q32", 0, [0x9F, 0, 0, 0]))


def test_a_mode_that_the_part_does_not_take_is_heard_wrong(bus):
    srv, parts = bus
    right = by_hand(srv, "max31855", 0, [0] * 4)
    late = by_hand(srv, "max31855", 3, [0] * 4)   # a clock that idles high: the first fall takes the first bit away
    assert int.from_bytes(bytes(late), "big") == int.from_bytes(bytes(right), "big") << 1 & 0xFFFFFFFF | late[3] & 1
    assert by_hand(srv, "w25q32", 1, [0x9F, 0, 0, 0])[1:] != [0xEF, 0x40, 0x16]


def test_the_engine_is_told_the_edges():
    assert [wire_edges(load(n)) for n in ("w25q32", "max31865", "ads1220", "max31855")] == ["rr", "fr", "ff", "rF"]


def problems(tmp_path, part, board="engine: qemu, machine: esp32s3"):
    (tmp_path / "a.elf").write_bytes(b"")
    f = tmp_path / "s.yaml"
    f.write_text(f"board: {{name: b, {board}, parts: [{{name: tc, model: max31855, {part}}}]}}\nfirmware: a.elf\nsteps: [{{expect: {{uart: x}}}}]\n")
    return " ".join(check(f)[2])


def test_check(tmp_path):
    assert "tc" not in problems(tmp_path, "bus: spi, cs: GPIO4, pins: {sck: GPIO5, miso: GPIO3}")
    assert "sck: .." in problems(tmp_path, "bus: spi, cs: GPIO4")
    assert "GPIO5 is given twice" in problems(tmp_path, "bus: spi, cs: GPIO5, pins: {sck: GPIO5, miso: GPIO3}")
    assert "PA3" in problems(tmp_path, "bus: spi, cs: GPIO4, pins: {sck: GPIO5, miso: PA3}")
    assert "bus: spi" in problems(tmp_path, "bus: spi2, cs: GPIO4, pins: {sck: GPIO5, miso: GPIO3}")
    assert "2 to 7 us" in problems(tmp_path, "bus: spi, cs: GPIO4, pins: {sck: GPIO5, miso: GPIO3}", "engine: esp-emu, machine: esp32c6")


