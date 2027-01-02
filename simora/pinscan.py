# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Which pins an unchanged firmware has set up, and for what: read from the chip's own registers between two slices (phase 31/04b).

    ESP32 family   the GPIO matrix (which peripheral signal drives a pad), the output enables and the pads' IO_MUX registers
    STM32          MODER, AFR and PUPDR, on the F1 CRL, CRH and the remap bits, with the pin table of the chip (simora/chipdata)
    nRF52840       the PSEL registers of the enabled units and PIN_CNF
    i.MX RT        the pads of the I2C units only
    M031, M032     the function of each pin (GPx_MFP) and the GPIO modes

Numbers: the reference manuals; ESP32 family: ESP-IDF's gpio_sig_map.h, gpio_reg.h and io_mux_reg.h (soc component). A pin that is left as the reset leaves it is
not told: on an STM32F1, F4 or F7 that is also a plain input without a pull, and on the F1 an analog one (Renode's
ports come up as analog there).
"""
import time

from .numicro import signals
from .stm32gen import FAMILIES, HAND_CHIPS, load

# chip -> GPIO base, first FUNC_OUT_SEL, ENABLE, ENABLE1, first pad's IO_MUX register, signal of a plain GPIO, MCU_SEL of a GPIO, pads of the flash and PSRAM
ESP = {"esp32": (0x3FF44000, 0x530, 0x20, 0x2C, None, 256, 2, range(6, 12)), "esp32s3": (0x60004000, 0x554, 0x20, 0x2C, 0x60009004, 256, 1, range(26, 33)),
       "esp32c3": (0x60004000, 0x554, 0x20, None, 0x60009004, 128, 1, range(11, 18)), "esp32c5": (0x60091000, 0xAD4, 0x34, None, 0x60090000, 256, 1, range(16, 23)),
       "esp32c6": (0x60091000, 0x554, 0x20, None, 0x60090004, 128, 1, range(24, 31))}
ESP32_PADS = {0: 0x44, 1: 0x88, 2: 0x40, 3: 0x84, 4: 0x48, 5: 0x6C, 12: 0x34, 13: 0x38, 14: 0x30, 15: 0x3C, 16: 0x4C, 17: 0x50, 18: 0x70, 19: 0x74, 21: 0x7C, 22: 0x80,
              23: 0x8C, 25: 0x24, 26: 0x28, 27: 0x2C, 32: 0x1C, 33: 0x20, 34: 0x14, 35: 0x18, 36: 0x04, 37: 0x08, 38: 0x0C, 39: 0x10}   # the order of the pads on the die
SPI = ("SCK", "MISO", "MOSI", "CS")
_I2C, _SPI = lambda n, scl, sda: {scl: (f"i2c{n}", "SCL"), sda: (f"i2c{n}", "SDA")}, lambda n, *s: {v: (f"spi{n}", line) for v, line in zip(s, SPI, strict=True)}
_TX, _PWM = lambda *s: {v: (f"uart{n}", "TX") for n, v in enumerate(s)}, lambda first, n: {first + i: ("pwm", "") for i in range(n)}
SIGNALS = {"esp32": {**_I2C(0, 29, 30), **_I2C(1, 95, 96), **_SPI(2, 8, 9, 10, 11), **_SPI(3, 63, 64, 65, 68), **_TX(14, 17, 198), **_PWM(71, 16), 123: ("can0", "TX")},
           "esp32s3": {**_I2C(0, 89, 90), **_I2C(1, 91, 92), **_SPI(2, 101, 102, 103, 110), **_SPI(3, 66, 67, 68, 71), **_TX(12, 15, 18), **_PWM(73, 8), 116: ("can0", "TX")},
           "esp32c3": {**_I2C(0, 53, 54), **_SPI(2, 63, 64, 65, 68), **_TX(6, 9), **_PWM(45, 6), 74: ("can0", "TX")},
           "esp32c5": {**_I2C(0, 46, 47), **_SPI(2, 56, 57, 58, 61), **_TX(6, 9), **_PWM(0, 6)},
           "esp32c6": {**_I2C(0, 45, 46), **_SPI(2, 63, 64, 65, 68), **_TX(6, 9), **_PWM(0, 6)}}
_PADS = lambda n, sel, *pads: {(p, sel): (f"spi{n}", line) for p, line in zip(pads, SPI, strict=True)}   # noqa: E731  the SPI pads that need no matrix
DIRECT = {"esp32": {**_PADS(2, 1, 14, 12, 13, 15), **_PADS(3, 1, 18, 19, 23, 5), (1, 0): ("uart0", "TX"), (3, 0): ("uart0", "RX")},
          "esp32s3": {**_PADS(2, 4, 12, 13, 11, 10), (43, 0): ("uart0", "TX"), (44, 0): ("uart0", "RX")},
          "esp32c3": {**_PADS(2, 2, 6, 2, 7, 10), (21, 0): ("uart0", "TX"), (20, 0): ("uart0", "RX")},
          "esp32c5": {**_PADS(2, 2, 6, 2, 7, 10), (11, 0): ("uart0", "TX"), (12, 0): ("uart0", "RX")},
          "esp32c6": {**_PADS(2, 2, 6, 2, 7, 16), (16, 0): ("uart0", "TX"), (17, 0): ("uart0", "RX")}}
IN_SEL = {"esp32": (0x130, 0x3F, 1 << 7), "esp32s3": (0x154, 0x3F, 1 << 7), "esp32c3": (0x154, 0x1F, 1 << 6), "esp32c5": (0x2D4, 0x7F, 1 << 8),
          "esp32c6": (0x154, 0x3F, 1 << 7)}   # first FUNC_IN_SEL, its pad number, "through the matrix"; MISO has the same signal number in and out
PULL_DOWN, PULL_UP, INPUT = 1 << 7, 1 << 8, 1 << 9   # IO_MUX of every chip of the family
ANALOG_AT_RESET = ("l4", "g0", "g4", "c0")   # MODER; the others start as inputs


PLAIN = ("input", "output", "analog")
MANY = 5   # restarts after which the pins are looked for within one round of the firmware, not at a fixed time
EARLY, LATE = 1.0, 3.0   # s after power-up: when a firmware has mostly set itself up, and how long an I2C or SPI bus is waited for


class Scan:
    """before(engine) at power-up, after(engine) once the firmware has set itself up; finish(run) runs on until then. found: {"pins": {pin: use},
    "buses": {bus: {line: pin}}}"""
    found = None

    def __init__(self, board: dict):
        self.board, self.was = board, None

    def before(self, engine):
        if self.board.get("machine") in ESP:
            self.was = _esp_pads(engine, self.board["machine"])

    def finish(self, run):
        for until in (EARLY, LATE):
            while run.vt < until and restarts(run) < MANY:
                run.advance(0.05)
            self.found = self.after(run.engine)
            if self.found["buses"]:
                return
            if restarts(run) >= MANY:
                break
        if restarts(run) > 1:
            self._between_starts(run)

    def _between_starts(self, run):
        """The firmware starts the chip again and again, as with a missing sensor: its pins stand only from its set-up to the next start. So three rounds are looked at in
        small steps, and the look with the most in it counts."""
        a_round = run.vt / restarts(run)
        step, end, stop = min(max(a_round / 300, 2e-5), 0.003), run.vt + 3 * a_round, time.monotonic() + 30
        while run.vt < end and time.monotonic() < stop:
            run.advance(step)
            seen = self.after(run.engine)
            self.add(seen)
            if self.found["buses"] and not seen["buses"]:
                return   # the next start wiped them

    def add(self, seen: dict):
        """Takes in another look: a pin that a unit has keeps it, as a look can fall between the set-up of two pins."""
        pins = self.found["pins"]
        pins = {**pins, **{k: v for k, v in seen["pins"].items() if k not in pins or not v.startswith(PLAIN) or pins[k] == "input"}}
        self.found = {"pins": pins, "buses": buses_of(pins)}

    def after(self, engine) -> dict:
        b = self.board
        p = b.get("platform", "")
        if b.get("machine") in ESP:
            pins = esp(engine, b["machine"], self.was or {})
        elif p.endswith("nrf52840.repl"):
            pins = nrf(engine)
        elif p.startswith("numicro:"):
            pins = numicro(engine)
        elif p.startswith("samd21:"):
            pins = samd21(engine)
        elif "imxrt" in p:
            pins = imxrt(engine)
        else:
            pins = stm32(engine, load(p[6:] if p.startswith("stm32:") else HAND_CHIPS[p.rpartition("/")[2].removeprefix("simora:")]))
        return {"pins": pins, "buses": buses_of(pins)}


def restarts(run) -> int:
    """How often the chip started again by itself so far."""
    return run.engine.resets() if hasattr(run.engine, "resets") else max(0, sum(t.startswith("rst:0x") for _, t in run.uart) - 1)


def buses_of(pins: dict) -> dict:
    buses = {}
    for pin, use in pins.items():
        unit, _, line = use.partition(" ")
        if unit.lower().startswith(("i2c", "spi", "qspi", "lpi2c", "sercom")) and line:
            buses.setdefault(unit.lower(), {})[line.lower()] = pin
    return {k: v for k, v in sorted(buses.items()) if "sck" in v or {"sda", "scl"} <= set(v)}


def hand_i2c(pins: dict, buses: dict) -> list:
    """The two pins that look like an I2C bus which the firmware drives by hand: the only two with an open drain or a pull-up, or, where nothing else
    is set up, the first two outputs of a firmware without inputs. Which is SDA is not told by their set-up. [] when nothing looks like it."""
    out, back = [k for k, v in pins.items() if v.startswith("output")], any(v.startswith("input") for v in pins.values())
    wires = [k for k, v in pins.items() if "open drain" in v or "pull-up" in v]
    if len(wires) == 2:
        return wires
    return out[:2] if len(out) >= 2 and not back and not buses else []


def _name(unit: str, line: str) -> str:
    return "PWM output" if unit == "pwm" else f"{unit.upper()} {line}"


def _read(engine, spans: list) -> list:
    """The registers of [(address, words), ...], in one go where the engine can."""
    return engine.registers_of(spans) if hasattr(engine, "registers_of") else [engine.registers(*s) for s in spans]


def _esp_pads(engine, chip: str) -> dict:
    """{pad: its IO_MUX register}"""
    first, count, pads_of = _pad_words(chip)
    return pads_of(engine.registers(first, count))


def _pad_words(chip: str) -> tuple:
    """(address, words) of the pads' IO_MUX registers, and what makes {pad: register} of them"""
    from .engines.espemu import GPIOS
    first, flash = ESP[chip][4], ESP[chip][7]
    pads = [n for n in GPIOS[chip] if n not in flash]
    if first is None:
        return 0x3FF49000, 36, lambda words: {n: words[ESP32_PADS[n] // 4] for n in pads if n in ESP32_PADS}
    return first, max(pads) + 1, lambda words: {n: words[n] for n in pads}


def esp(engine, chip: str, was: dict) -> dict:
    base, sel, en, en1, _, plain, gpio, _ = ESP[chip]
    at, pad_mask, matrix = IN_SEL[chip]
    miso = [signal for signal, (_, line) in SIGNALS[chip].items() if line == "MISO"]
    first, count, pads_of = _pad_words(chip)
    pads, out, low, high, *back = _read(engine, [(first, count), (base + sel, max(pads_of([0] * count)) + 1), (base + en, 1), (base + (en1 or en), 1),
                                                 *((base + at + 4 * signal, 1) for signal in miso)])
    pads, back = pads_of(pads), dict(zip(miso, back, strict=True))
    driven = low[0] | (high[0] << 32 if en1 else 0)
    found = {}
    for n, mux in pads.items():
        func, signal = mux >> 12 & 7, out[n] & (2 * plain - 1)
        if func != gpio:
            if use := DIRECT[chip].get((n, func)):
                found[f"GPIO{n}"] = _name(*use)
        elif signal in SIGNALS[chip] and (driven >> n & 1 or out[n] >> plain.bit_length() & 3):   # driven by its enable bit, or the unit drives it (OEN_SEL)
            found[f"GPIO{n}"] = _name(*SIGNALS[chip][signal])
        elif driven >> n & 1:
            found[f"GPIO{n}"] = "output"
        elif mux != was.get(n, mux):
            if mux & INPUT:
                found[f"GPIO{n}"] = "input" + (", pull-up" if mux & PULL_UP else ", pull-down" if mux & PULL_DOWN else "")
            elif not mux & (PULL_UP | PULL_DOWN):
                found[f"GPIO{n}"] = "analog"
    for signal, (unit, line) in SIGNALS[chip].items():
        if line == "MISO" and _name(unit, "SCK") in found.values() and _name(unit, line) not in found.values():
            v = back[signal][0]
            if v & matrix and (v & pad_mask) in pads:
                found[f"GPIO{v & pad_mask}"] = _name(unit, line)
    return found


def nrf(engine) -> dict:
    found = {}

    def take(psel: int, use: str):
        v = engine.registers(psel, 1)[0]
        if not v >> 31:
            found[f"P{v >> 5 & 1}.{v & 31:02}"] = use
    for port, at, count in ((0, 0x50000000, 32), (1, 0x50000300, 16)):
        for n, v in enumerate(engine.registers(at + 0x700, count)):
            if v & 1:
                found[f"P{port}.{n:02}"] = "output"
            elif not v & 2:
                found[f"P{port}.{n:02}"] = "input" + {4: ", pull-down", 12: ", pull-up"}.get(v & 12, "")
    for n, at in enumerate((0x40003000, 0x40004000, 0x40023000, 0x4002F000)):
        on = engine.registers(at + 0x500, 1)[0]
        lines = {5: ("SCL", "SDA"), 6: ("SCL", "SDA"), 1: SPI_NRF, 7: SPI_NRF}.get(on, ())   # TWI, TWIM; SPI, SPIM
        for i, line in enumerate(lines):
            take(at + 0x508 + 4 * i, f"{'I2C' if len(lines) == 2 else 'SPI'}{n} {line}")
    for n, at in enumerate((0x40002000, 0x40028000)):
        if engine.registers(at + 0x500, 1)[0]:
            take(at + 0x50C, f"UART{n} TX")
            take(at + 0x514, f"UART{n} RX")
    for at in (0x4001C000, 0x40021000, 0x40022000, 0x4002D000):
        if engine.registers(at + 0x500, 1)[0]:
            for i in range(4):
                take(at + 0x560 + 4 * i, "PWM output")
    return found


def numicro(engine) -> dict:
    by_number = {(pin, n): s for s, where in signals().items() for pin, n in where.items()}
    mfp, found = engine.registers(0x40000030, 16), {}
    for i, port in enumerate("ABCDEFGH"):
        modes = engine.registers(0x40004000 + 0x40 * i, 1)[0]
        for n in range(16):
            pin, mode = f"P{port}{n}", modes >> 2 * n & 3
            function = mfp[2 * i + n // 8] >> 4 * (n % 8) & 15
            if function == 0 and mode:
                found[pin] = ("output", "output, open drain", "input and output, pull-up")[mode - 1]
            elif function and not (use := by_number.get((pin, function), "")).startswith("ICE_") and use:
                found[pin] = _numicro_name(use)
    return found


def _numicro_name(signal: str) -> str:
    unit, _, line = signal.partition("_")
    if unit == "ADC":
        return "analog"
    if unit.startswith("INT") and not line:
        return f"input, external interrupt {unit[3:]}"
    line = {"TXD": "TX", "RXD": "RX", "CLK": "SCK" if "SPI" in unit else "CLK", "SS": "CS", "MOSI0": "MOSI", "MISO0": "MISO"}.get(line, line)
    return f"{unit} {line}".strip()


def samd21(engine) -> dict:
    """PORT says which signal of table 6-1 a pin has, SERCOMn.CTRLA (MODE and the pads) what the signal is for."""
    from .samd21 import setup
    words, found = {}, {}

    def word(at: int) -> int:
        if at not in words:
            words[at] = engine.registers(at, 1)[0]
        return words[at]
    for pin, use in setup(word).items():
        if use == "output":
            found[pin] = use
        elif use.startswith("AIN"):
            found[pin] = "analog"
        elif use.startswith("EXTINT"):
            found[pin] = f"input, external interrupt {use[6:]}"
        elif use.startswith("TC"):
            found[pin] = "PWM output"
        elif use.startswith("SERCOM"):
            unit, pad = use.split(".")
            ctrla = word(0x42000800 + 0x400 * int(unit[6:]))
            mode, out, into = ctrla >> 2 & 7, ctrla >> 16 & 3, ctrla >> 20 & 3
            lines = {1: {(2 if out == 1 else 0): "TX", into: "RX"}, 5: {0: "SDA", 1: "SCL"},
                     3: {into: "MISO", (0, 2, 3, 0)[out]: "MOSI", (1, 3, 1, 3)[out]: "SCK"}}.get(mode, {})
            found[pin] = f"{unit} {lines.get(int(pad), 'pad ' + pad)}"
    return found


SPI_NRF = ("SCK", "MOSI", "MISO")


def stm32(engine, d: dict) -> dict:
    family = FAMILIES.get(d["family"])
    units = {p["name"]: p for p in d["peripherals"]}
    rcc = units["RCC"]["address"]

    def on(p: dict) -> bool:
        return "enable" not in p or bool(engine.registers(rcc + p["enable"][0], 1)[0] >> p["enable"][1] & 1)
    live = sorted((p for p in d["peripherals"] if p.get("pins") and on(p)), key=lambda p: p["kind"] == "timer")   # where the F1 does not tell: a bus first
    remap = engine.registers(units["AFIO"]["address"] + 4, 1)[0] if family == "f1" and "AFIO" in units else 0
    found = {}
    for port in [p for p in d["peripherals"] if p["kind"] == "gpio" and on(p)]:
        letter, at = port["name"][4:], port["address"]
        if family == "f1":
            low, high, _, odr = engine.registers(at, 4)
            for n in range(16):
                v = (low | high << 32) >> 4 * n & 15
                mode, cnf, pin = v & 3, v >> 2, f"P{letter}{n}"
                if mode and cnf & 2:
                    found[pin] = next((u for p in live if (u := _f1_use(p, pin, remap, cnf == 3))), "output")
                elif mode:
                    found[pin] = "output"
                elif cnf == 2:
                    found[pin] = "input, pull-up" if odr >> n & 1 else "input, pull-down"
            continue
        moder, pupdr, *afr = engine.registers(at, 1) + engine.registers(at + 0x0C, 1) + engine.registers(at + 0x20, 2)
        for n in range(16):
            mode, pull, pin = moder >> 2 * n & 3, pupdr >> 2 * n & 3, f"P{letter}{n}"
            if mode == 1:
                found[pin] = "output"
            elif mode == 2:
                af = afr[n // 8] >> 4 * (n % 8) & 15
                if use := next((_stm32_name(p, s) for p in live for q, s, a in p["pins"] if q == pin and a == af), None):
                    found[pin] = use
            elif mode == 3 and family not in ANALOG_AT_RESET:
                found[pin] = "analog"
            elif mode == 0 and (pull or family in ANALOG_AT_RESET):
                found[pin] = "input" + {1: ", pull-up", 2: ", pull-down"}.get(pull, "")
    return found


def _stm32_name(p: dict, signal: str) -> str:
    return f"{p['name']} {signal}"


def _f1_use(p: dict, pin: str, remap: int, open_drain: bool) -> str | None:
    """The F1 has no number for the function: the unit whose clock runs, whose remap value has the pin, with an open drain only for I2C."""
    if open_drain != (p["kind"] == "i2c"):
        return None
    signal = next((s for q, s, _ in p["pins"] if q == pin and s not in ("BKIN", "ETR")), None)
    values = [(v, pins) for bit, size, v, pins in p.get("remap", []) if (remap >> bit & (1 << size) - 1) == v]
    return _stm32_name(p, signal) if signal and (not values or pin in values[0][1]) else None


def imxrt(engine) -> dict:
    from . import imxrtgen
    found = {}
    for unit in ("lpi2c1", "lpi2c2", "lpi2c3", "lpi2c4"):
        for line in ("scl", "sda"):
            for mux, mode, port, n in imxrtgen.pads(f"{unit}_{line}"):
                if engine.registers(mux, 1)[0] & 0xF == mode:
                    found[f"GPIO{port}_IO{n:02}"] = f"{unit.upper()} {line.upper()}"
                    break
    return found
