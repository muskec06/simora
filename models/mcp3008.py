# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MCP3008 behaviour (Microchip DS21295D), modelled clock by clock so any framing works: the 8-bit segments
of figure 6-1, a 5-bit command in one byte with the start bit elsewhere, or 24 clocks in one go.

After chip select falls, the first 1 on DIN is the start bit; the next four bits are SGL/DIFF, D2, D1, D0
(table 5-2). The input is sampled during the clock after D0, DOUT gives a null bit on the next one, then
B9..B0 (MSB first), then B1..B9 again (LSB first, figure 5-1), then zeros. Before the null bit DOUT is
high impedance: the model answers 1, as with a pull-up.

Code = floor(1024 * VIN / VREF), clipped to 0..1023 (equation 4-1). Differential: VIN = IN+ - IN-, and a
negative VIN gives 0.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

PAIRS = {0: (0, 1), 1: (1, 0), 2: (2, 3), 3: (3, 2), 4: (4, 5), 5: (5, 4), 6: (6, 7), 7: (7, 6)}


class Mcp3008(RegisterDevice):
    DEFAULTS = {"ch0_v": 0.0, "ch1_v": 0.0, "ch2_v": 0.0, "ch3_v": 0.0, "ch4_v": 0.0,
                "ch5_v": 0.0, "ch6_v": 0.0, "ch7_v": 0.0, "vref_v": 3.3}

    SPI_ANSWERS_WITHIN = True

    def on_reset(self):
        self.conversions = 0
        self.spi_select()

    def volts(self, ch: int) -> float:
        return self.current_inputs()[f"ch{ch}_v"]

    def code(self, cfg: int) -> int:
        vref = self.current_inputs()["vref_v"]
        if cfg & 0x8:
            vin = self.volts(cfg & 0x7)
        else:
            plus, minus = PAIRS[cfg & 0x7]
            vin = self.volts(plus) - self.volts(minus)
        return max(0, min(1023, int(1024 * vin / vref)))

    # --- SPI, one clock at a time ---
    def spi_select(self):
        self.state, self.cfg, self.nbits, self.out = "wait", 0, 0, []

    def _clock(self, din: int) -> int:
        if self.state == "wait":
            if din:
                self.state, self.nbits = "cfg", 0
            return 1
        if self.state == "cfg":
            self.cfg = (self.cfg << 1) | din
            self.nbits += 1
            if self.nbits == 4:
                self.state = "sample"
            return 1
        if self.state == "sample":   # input sampled during this clock; DOUT still high impedance
            v = self.code(self.cfg)
            self.conversions += 1
            self.out = [0] + [(v >> i) & 1 for i in range(9, -1, -1)] + [(v >> i) & 1 for i in range(1, 10)]
            self.state = "out"
            return 1
        return self.out.pop(0) if self.out else 0

    def spi_exchange(self, byte: int) -> int:
        r = 0
        for i in range(7, -1, -1):
            r = (r << 1) | self._clock((byte >> i) & 1)
        return r
