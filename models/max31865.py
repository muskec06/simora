# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MAX31865 behaviour (Maxim 19-6478).

Registers (table 1): 00h configuration, 01h-02h RTD ratio (15 bits, left-justified, D0 = any fault latched), 03h-04h high and
05h-06h low fault threshold, 07h fault status. The first byte after chip select is the address; its bit 7 set means write. The
address runs on for as long as chip select is low and wraps from 7Fh to 00h; addresses past 07h read FFh.
Configuration (table 2): D7 bias on, D6 automatic conversions, D5 one shot, D4 3-wire, D3:D2 fault detection cycle, D1 clear the
fault status, D0 50 Hz notch instead of 60 Hz. The RTD data are R_RTD / R_REF * 32768.

Strict timing: the maximum times of the electrical characteristics: a single conversion and the first automatic one take 55 ms
(66 ms with the 50 Hz notch), the following automatic ones 17.6 ms (21 ms), a fault detection cycle 0.6 ms. The bias voltage
starts within 10 ms: a conversion that begins earlier reads too low. Its curve is not in the data sheet; assumed is an RC with
10.5 time constants in these 10 ms (note 4 asks 10.5 time constants for 15 bits). A one shot starts when chip select rises.
Lenient: conversions are done at once.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

A, B, C = 3.90830e-3, -5.77500e-7, -4.18301e-12   # Callendar-Van Dusen, IEC 751 (data sheet page 10)
SINGLE_S, CONTINUOUS_S = (0.055, 0.066), (0.0176, 0.021)   # by configuration bit D0: 60 Hz, 50 Hz notch
FAULT_CYCLE_S, BIAS_S = 600e-6, 0.010
WRITABLE = (0, 3, 4, 5, 6)


def resistance(t: float, r0: float) -> float:
    return r0 * (1 + A * t + B * t * t + (C * (t - 100) * t ** 3 if t < 0 else 0))


class Max31865(RegisterDevice):
    SPI_MODES = (1, 3)   # data sheet, "Serial Interface": CPHA = 1, either polarity
    DEFAULTS = {"temperature_c": 25.0, "r0_ohm": 100.0, "rref_ohm": 430.0, "open": 0.0, "short": 0.0, "lead_short": 0.0,
                "overvoltage": 0.0}

    def on_reset(self):
        self.r = [0x00, 0x00, 0x00, 0xFF, 0xFF, 0x00, 0x00, 0x00]
        self.bias_at = None        # when the bias voltage was turned on
        self.done_at = None        # when the running conversion ends
        self.sample = 0            # its result
        self.cycle = None          # (when the fault detection cycle ends, is it the last part)
        self.manual = False        # the first step of a manual cycle was done
        self.set_line("drdy", 1)
        self.spi_select()

    # --- measurement ---
    def ratio(self, at: float) -> int:
        i = self.current_inputs()
        if i["open"]:
            code = 32767.0
        elif i["short"] or self.bias_at is None:
            code = 0.0
        else:
            code = resistance(i["temperature_c"], i["r0_ohm"]) / i["rref_ohm"] * 32768
            if self.bias_at is not None and self.too_early(self.bias_at + BIAS_S, "converted after its bias came on", "has not charged its input filter yet and reads too low", at):
                code *= 1 - math.exp(-10.5 * max(0.0, at - self.bias_at) / BIAS_S)
        return max(0, min(32767, round(code)))

    def period(self, first: bool) -> float:
        return (SINGLE_S if first else CONTINUOUS_S)[self.r[0] & 1] if self.strict else 0.0

    def start(self, at: float):
        self.sample, self.done_at = self.ratio(at), at + self.period(True)

    def finish(self):
        code = self.sample
        self.r[1], self.r[2] = code >> 7, code << 1 & 0xFE
        if code << 1 >= (self.r[3] << 8 | self.r[4]) & 0xFFFE:
            self.r[7] |= 0x80
        if code << 1 <= (self.r[5] << 8 | self.r[6]) & 0xFFFE:
            self.r[7] |= 0x40
        self.set_line("drdy", 0)

    def update(self):
        """Everything that ended up to now."""
        i = self.current_inputs()
        if i["overvoltage"]:
            self.r[7] |= 0x04
            if self.done_at is not None:       # conversions wait until it is gone
                self.done_at = max(self.done_at, self.now + self.period(False))
        elif not self.strict and self.done_at is not None:
            self.sample = self.ratio(self.now)
        while not i["overvoltage"] and self.done_at is not None and self.now >= self.done_at:
            at = self.done_at
            self.finish()
            self.done_at = None
            if self.r[0] & 0x40:
                gap = self.period(False)
                skipped = int((self.now - at) / gap) if gap else 0
                if skipped > 1:            # nobody looked for a while, and no input changed (set_input): the last but one ends now
                    at += gap * (skipped - 1)
                self.sample, self.done_at = self.ratio(at), at + gap
                if not gap:
                    break
        if self.cycle and self.now >= self.cycle[0]:
            if i["open"]:
                self.r[7] |= 0x20
            if i["lead_short"]:
                self.r[7] |= 0x18
            if self.cycle[1]:
                self.r[0] &= ~0x0C
            self.cycle = None
        self.r[2] = self.r[2] & 0xFE | bool(self.r[7] & 0xFC)

    def tick(self):
        self.update()

    def set_input(self, name, value):
        self.update()              # with the inputs until now
        super().set_input(name, value)

    # --- registers ---
    def configure(self, v: int):
        old, cycle, shot = self.r[0], v >> 2 & 3, bool(v & 0x20)
        if shot and cycle:         # "both commands are ignored"
            shot, cycle = False, 0
        elif v & 0x02 and not shot and not cycle:
            self.r[7] = 0
        self.r[0] = v & 0xD1 | cycle << 2
        if v & 0x80 and not old & 0x80:
            self.bias_at = self.now
        elif not v & 0x80:
            self.bias_at = None
        if v & 0x40:
            if not old & 0x40:
                self.start(self.now)
        elif old & 0x40:
            self.done_at = None
        if cycle:
            step2 = cycle == 3 and self.manual
            self.manual = cycle == 2
            self.cycle = (self.now + (FAULT_CYCLE_S if self.strict and not step2 else 0.0), cycle != 2)
        self.shot = shot and not v & 0x40

    # --- SPI ---
    def spi_select(self):
        self.addr, self.write, self.shot, self.read_data = None, False, False, False

    def spi_exchange(self, byte: int) -> int:
        if self.addr is None:
            self.update()
            self.addr, self.write = byte & 0x7F, bool(byte & 0x80)
            return 0xFF            # high impedance, pulled up
        a, self.addr = self.addr, (self.addr + 1) & 0x7F
        if not self.write:
            if a == 1 and self.warn and self.done_at is not None and not self.r[0] & 0x40 and not self.too_early(self.done_at, "had its result read", "still gives the result before this one"):
                self.done_at = min(self.done_at, self.now)
                self.update()
            if a == 2:
                self.read_data = True
            return self.r[a] if a < 8 else 0xFF
        if a == 0:
            self.configure(byte)
        elif a in WRITABLE:
            self.r[a] = byte
        return 0xFF

    def spi_deselect(self):
        if self.read_data:
            self.set_line("drdy", 1)
        if self.shot:
            self.start(self.now)
        shot = self.shot
        self.spi_select()
        if shot and not self.strict:
            self.update()
