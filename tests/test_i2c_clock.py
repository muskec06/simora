# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The I2C clock rate: a part does not acknowledge above the clock of its data sheet (bridge.py, "S <Hz>" and "A <Hz>")."""
import socket

import pytest

from simora import model
from simora.bridge import ModelServer
from simora.stm32gen import i2c_rate, load


@pytest.fixture
def ask():
    made = []

    def make(name, address, strict=True):
        m = model.load(name)
        m.strict = strict
        srv = ModelServer(m, address, lambda: 0.0)
        f = socket.create_connection(("127.0.0.1", srv.port)).makefile("rw", newline="\n")
        made.append((srv, f))

        def line(text):
            f.write(text + "\n")
            f.flush()
            return f.readline().split(" L ")[0].strip()
        return srv, line
    yield make
    for srv, f in made:
        f.close()
        srv.close()


@pytest.mark.parametrize("hz, ok", [("", True), (" 0", True), (" 100000", True), (" 109000", True), (" 111000", False), (" 400000", False)])
def test_the_pcf8574_takes_100_khz(ask, hz, ok):
    srv, line = ask("pcf8574", 0x20)
    assert (line("S" + hz) != "NACK") == ok and (line("A" + hz) != "NACK") == ok
    assert srv.too_fast == (None if ok else int(hz))


def test_a_lenient_board_only_reports(ask):
    srv, line = ask("pcf8574", 0x20, strict=False)
    assert line("S 400000") != "NACK" and srv.top_hz == 400_000 and srv.too_fast is None


def test_every_i2c_model_says_its_clock():
    for e in model.MODELS.glob("*.yaml"):
        m = model.load(e.stem)
        if "i2c" in (m.spec.get("bus") or {}):
            assert 100_000 <= m.i2c_max_hz <= 3_400_000, e.stem


def test_where_the_clock_rate_comes_from():   # the reference manuals: CR2 and CCR, or TIMINGR with RCC_CFGR's PPRE1
    def at(chip):
        return {p["name"]: p["address"] for p in load(chip)["peripherals"]}
    for chip in ("STM32F411CE", "STM32F103C8"):
        assert i2c_rate(chip, "i2c1", 72_000_000) == ("v1", 0, at(chip)["I2C1"] + 4, 0, 0)
    for chip, shift in (("STM32G071RB", 12), ("STM32L476RG", 8), ("STM32G474RE", 8), ("STM32F767ZI", 10)):
        assert i2c_rate(chip, "i2c1", 64_000_000) == ("v2", 64_000_000, at(chip)["I2C1"] + 0x10, at(chip)["RCC"] + 8, shift)
    assert i2c_rate("STM32H743ZI", "i2c1", 400_000_000, 200_000_000)[:2] == ("v2", 100_000_000)
