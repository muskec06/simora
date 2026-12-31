# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Pin use read from registers (simora/pinscan.py) without an engine; checks/pin_scan.py has fourteen boards with real firmware."""
from simora import pinscan
from simora.init import set_up
from simora.stm32gen import load


class Chip:
    """Registers by address; what is not there reads 0."""

    def __init__(self, regs=None):
        self.regs = regs or {}

    def registers(self, at, words):
        return [self.regs.get(at + 4 * n, 0) for n in range(words)]


def scanned(board, before, after):
    s = pinscan.Scan(board)
    s.before(Chip(before))
    return s.after(Chip(after))


def test_esp32c3_matrix_direct_pads_and_plain_pins():
    base, mux = 0x60004000, 0x60009004
    sel = {base + 0x554 + 4 * n: 128 for n in range(22)}
    pad = {mux + 4 * n: 0x1000 for n in range(22)}
    after = {**sel, **pad, base + 0x554 + 4 * 4: 54, base + 0x554 + 4 * 5: 53, base + 0x20: 1 << 4 | 1 << 5 | 1 << 10,
             mux + 4 * 6: 0x2000, mux + 4 * 8: 0x1300, mux + 4 * 9: 0x1200, mux + 4 * 21: 0x0000}
    got = scanned({"engine": "qemu", "machine": "esp32c3"}, {**sel, **pad}, after)
    assert got["pins"] == {"GPIO4": "I2C0 SDA", "GPIO5": "I2C0 SCL", "GPIO6": "SPI2 SCK", "GPIO8": "input, pull-up", "GPIO9": "input", "GPIO10": "output",
                           "GPIO21": "UART0 TX"}
    assert got["buses"] == {"i2c0": {"sda": "GPIO4", "scl": "GPIO5"}, "spi2": {"sck": "GPIO6"}}
    assert scanned({"engine": "qemu", "machine": "esp32c3"}, {**sel, **pad}, {**sel, **pad})["pins"] == {}   # twin: a firmware that touched nothing


def ports(chip):
    d = load(chip)
    u = {p["name"]: p for p in d["peripherals"]}
    rcc = u["RCC"]["address"]

    def clock(*names):
        out = {}
        for n in names:
            offset, bit = u[n]["enable"]
            out[rcc + offset] = out.get(rcc + offset, 0) | 1 << bit
        return out
    return u, clock


def test_stm32f4_alternate_functions_of_clocked_units():
    u, clock = ports("STM32F411CE")
    b = u["GPIOB"]["address"]
    regs = {b: 2 << 12 | 2 << 14 | 1 << 26, b + 0x0C: 1 << 24, b + 0x20: 4 << 24 | 4 << 28}   # PB6, PB7 AF4; PB13 output; PB12 pull-up
    board = {"engine": "renode", "platform": "stm32:STM32F411CE"}
    got = scanned(board, {}, {**regs, **clock("GPIOB", "I2C1")})
    assert got == {"pins": {"PB6": "I2C1 SCL", "PB7": "I2C1 SDA", "PB12": "input, pull-up", "PB13": "output"}, "buses": {"i2c1": {"scl": "PB6", "sda": "PB7"}}}
    assert "PB6" not in scanned(board, {}, {**regs, **clock("GPIOB")})["pins"]   # I2C1 without its clock
    assert scanned(board, {}, regs)["pins"] == {}   # the port without its clock


def test_stm32f1_open_drain_and_remap():
    u, clock = ports("STM32F103C8")
    b, afio = u["GPIOB"]["address"], u["AFIO"]["address"]
    on = clock("GPIOB", "I2C1", "TIM4")
    board = {"engine": "renode", "platform": "stm32:STM32F103C8"}
    low = {b: 0x44444444 & ~(0xFF << 24) | 0xFF << 24, b + 4: 0x44444444}
    assert scanned(board, {}, {**low, **on})["buses"] == {"i2c1": {"scl": "PB6", "sda": "PB7"}}
    high = {b: 0x44444444, b + 4: 0x444444FF, afio + 4: 1 << 1}
    assert scanned(board, {}, {**high, **on})["buses"] == {"i2c1": {"scl": "PB8", "sda": "PB9"}}
    push = {b: 0x44444444 & ~(0xF << 24) | 0xB << 24, b + 4: 0x44444444}   # push-pull: the timer, not the bus
    assert scanned(board, {}, {**push, **on})["pins"] == {"PB6": "TIM4 CH1"}


def test_nrf52840_units_that_are_on():
    off = {a + r: 0xFFFFFFFF for a in (0x40003000, 0x40004000, 0x40023000, 0x4002F000, 0x40002000, 0x40028000) for r in (0x508, 0x50C, 0x510, 0x514)}
    pins = {p + 0x700 + 4 * n: 2 for p, c in ((0x50000000, 32), (0x50000300, 16)) for n in range(c)}
    regs = {**off, **pins, 0x40004500: 6, 0x40004508: 27, 0x4000450C: 32 + 2, 0x40003508: 5, 0x50000000 + 0x700 + 4 * 11: 12}
    got = scanned({"engine": "renode", "platform": "platforms/cpus/nrf52840.repl"}, {}, regs)
    assert got == {"pins": {"P0.11": "input, pull-up", "P0.27": "I2C1 SCL", "P1.02": "I2C1 SDA"}, "buses": {"i2c1": {"scl": "P0.27", "sda": "P1.02"}}}


def test_the_comment_that_init_writes():
    text = set_up({"PB6": "I2C1 SCL", "PB7": "I2C1 SDA"}, {"i2c1": {"scl": "PB6", "sda": "PB7"}}, {"i2c1": {}})
    assert all(line.startswith("#") for line in text.splitlines()) and "bus: i2c1" in text
    assert set_up({}, {}, {}) == ""
    oven = {"GPIO3": "input", "GPIO4": "output", "GPIO5": "output"}   # software SPI: no unit
    wires = {"PB4": "output, open drain", "PB5": "output, open drain", "PC13": "output"}   # software I2C
    assert "bus: i2c, address: 0x76, pins: {sda: PB4, scl: PB5}" in set_up(wires, {}, {}) and "bus: i2c," not in set_up(wires, {}, {"i2c1": {}})
    assert "bus: spi, cs: GPIO4, pins: {sck: GPIO5, miso: GPIO3}" in set_up(oven, {}, {}) and "bus: spi" not in set_up(oven, {}, {"spi2": {}})


class Again:
    """A run whose chip starts again every 10 ms: its I2C pins stand from the 9th to the 10th."""
    ROUND, uart = 0.01, ()

    def __init__(self, sets_up=True):
        base, mux = 0x60004000, 0x60009004
        self.idle = {**{base + 0x554 + 4 * n: 128 for n in range(22)}, **{mux + 4 * n: 0x1000 for n in range(22)}}
        self.busy = {**self.idle, base + 0x554 + 4 * 4: 54, base + 0x554 + 4 * 5: 53, base + 0x20: 1 << 4 | 1 << 5} if sets_up else self.idle
        self.vt, self.engine = 0.0, self

    def advance(self, dt):
        self.vt += dt

    def resets(self):
        return int(self.vt / self.ROUND + 1e-6)

    def registers(self, at, words):
        return Chip(self.busy if self.vt % self.ROUND >= 0.009 else self.idle).registers(at, words)


def test_a_chip_that_starts_again_and_again_is_looked_at_between_two_starts():
    for sets_up in (True, False):   # the twin sets nothing up
        run = Again(sets_up)
        s = pinscan.Scan({"engine": "qemu", "machine": "esp32c3"})
        s.before(run)
        s.finish(run)
        assert s.found["buses"] == ({"i2c0": {"sda": "GPIO4", "scl": "GPIO5"}} if sets_up else {})
        assert run.vt < 0.2   # not the seconds that a chip which stays up is given
