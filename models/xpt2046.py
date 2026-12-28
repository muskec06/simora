# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""XPT2046 behaviour (Xptek data sheet, 2007.5) with a 4-wire resistive panel.

The serial interface runs bit by bit. DIN is ignored until a start bit; the control byte is S, A2..A0, MODE, SER/DFR,
PD1, PD0. The plates are driven from the bit after the address on, the input is held at the 8th clock, DOUT reads 0 for
the clock after it (BUSY) and then carries 12 (MODE 1: 8) bits, MSB first, then zeros. A new control byte may start
every 15th (11th) clock, so it can overlap the answer.

Panel: the pen joins the X plate at px of its length (from X-) and the Y plate at py (from Y-) through contact_ohm.
  X (A = 5): XP and XN driven, read at Y+: px.            Y (A = 1): YP and YN driven, read at X+: py.
  Z1 (A = 3) and Z2 (A = 4): YP and XN driven, a current through Ry (1 - py) + Rt + Rx px; Z1 is the voltage at the
  X plate's contact, Z2 at the Y plate's. Equation (3), Rt = Rx px (Z2 / Z1 - 1), follows from it.
Differential conversions refer to the driven plate ends, single-ended ones to VCC, less the switches' drop (XP, YP 5
ohms, XN, YN 6 ohms).

PENIRQ (figure 13): with PD0 = 0 and no measurement running, X+ has a pull-up and Y- is at GND: low when the path
between them is below 21 kilohms. Low during X, Y and Z measurements, high during the others and with PD0 = 1.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

Y, Z1, Z2, X = 1, 3, 4, 5
PENIRQ_OHM = 21_000
R_P, R_N = 5, 6                 # switch resistances


class Xpt2046(RegisterDevice):
    DEFAULTS = {"pen": "", "contact_ohm": 500.0, "noise": 3.0}
    pd = 0                      # PD1 PD0 of the last control byte; power-up: PENIRQ enabled

    SPI_ANSWERS_WITHIN = True

    def on_reset(self):
        self.random = random.Random(1)      # the same run gives the same noise
        self.pd = 0
        self.conversions = 0
        self.spi_select()

    def on_input(self, name: str, value):
        self.update_penirq()

    def contact(self):
        """(px, py) where the pen joins the plates, or None."""
        pen = self.inputs.get("pen", "")
        if not pen:
            return None
        sx, sy = (float(v) / 100 for v in pen.split(","))
        (x0, x1), (y0, y1) = self.spec["panel"]["x"], self.spec["panel"]["y"]
        return x0 + (x1 - x0) * sx, y0 + (y1 - y0) * sy

    def measure(self, channel: int, single_ended: bool) -> float:
        """The input as a share of the reference."""
        at, p = self.contact(), self.spec["panel"]
        rx, ry, rt = p["x_ohm"], p["y_ohm"], self.current_inputs()["contact_ohm"]
        if channel in (X, Y):
            if at is None:
                return 0.0
            share, r = (at[0], rx) if channel == X else (at[1], ry)
        elif channel in (Z1, Z2):
            if at is None:                  # no current: the X plate is at X-, the Y plate at Y+
                return float(channel == Z2)
            r = ry * (1 - at[1]) + rt + rx * at[0]
            share = (rx * at[0] + (rt if channel == Z2 else 0)) / r
        else:
            return 0.0
        return (R_N + share * r) / (R_P + r + R_N) if single_ended else share

    def update_penirq(self):
        if self.measuring:
            level = self.channel not in (X, Y, Z1, Z2)
        else:
            at, p = self.contact(), self.spec["panel"]
            touched = at and p["x_ohm"] * (1 - at[0]) + self.current_inputs()["contact_ohm"] + p["y_ohm"] * at[1] < PENIRQ_OHM
            level = bool(self.pd & 1 or not touched)
        self.set_line("penirq", level)

    # --- serial interface ---
    def spi_select(self):
        self.control, self.bits = 0, 0      # the control byte so far
        self.deaf = 0                       # clocks until a new start bit counts
        self.out, self.left = [], 0         # DOUT bits to come; clocks until the conversion ends
        self.measuring, self.channel = False, 0
        self.update_penirq()

    def spi_deselect(self):
        self.spi_select()                   # a conversion that was not clocked out is lost

    def spi_exchange(self, byte: int) -> int:
        got = 0
        for i in range(7, -1, -1):
            got = got << 1 | self.clock(byte >> i & 1)
        return got

    def clock(self, din: int) -> int:
        out = self.out.pop(0) if self.out else 0
        if self.left:
            self.left -= 1
            if not self.left and self.bits < 5:         # else the next one drives the plates already
                self.measuring = False
                self.update_penirq()
        if self.deaf:
            self.deaf -= 1
        elif self.bits or din:
            self.control, self.bits = self.control << 1 | din, self.bits + 1
            if self.bits == 5:
                self.measuring, self.channel = True, self.control >> 1 & 7
                self.update_penirq()
            elif self.bits == 8:
                self.convert()
        return out

    def convert(self):
        size = 8 if self.control & 0x08 else 12
        self.pd = self.control & 3
        noise = self.current_inputs()["noise"] * self.random.uniform(-1, 1)
        code = round(self.measure(self.channel, bool(self.control & 0x04)) * 4096 + noise)
        code = min(max(code, 0), 4095) >> (12 - size)
        self.out = [0] + [code >> i & 1 for i in range(size - 1, -1, -1)]
        self.left, self.deaf = size, size - 5           # it ends after bit 1; a start every 15th (11th) clock
        self.control, self.bits = 0, 0
        self.conversions += 1
