# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""ADS1220 behaviour (Texas Instruments SBAS501D).

Commands (table 8-7): RESET 06h, START/SYNC 08h, POWERDOWN 02h, RDATA 1xh, RREG 2rrnnh, WREG 4rrnnh. After RDATA, or directly
after chip select when a new result waits, three bytes of data are shifted out, MSB first. Code = (AINP - AINN) * gain / VREF
* 2^23, clipped (equation 15, table 8-6). In single-shot mode START/SYNC and every register write start one conversion; in
continuous mode START/SYNC starts them and a register write restarts the running one. At power-up and after RESET all registers are 0 and
one conversion runs. With AINN = AVSS the PGA has to be off (PGA_BYPASS = 1) and the gain at most 4; otherwise the input is out
of the PGA's range: the data sheet names no result, the model then gives 0. The temperature sensor gives 14 bits of 0.03125 C, left-justified.

Strict timing: the conversion times of table 8-4 at 4.096 MHz, 2 % longer (the internal oscillator's tolerance), and its wake-up time of
50 us (25 us in turbo mode). Until then RDATA repeats the previous result. Lenient: conversions are done at once.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

# table 8-4, clock cycles by DR[2:0]; the reserved code 7 is taken as 6
SINGLE = {0: (204850, 91218, 46226, 23762, 12562, 6994, 4242, 4242), 2: (102434, 45618, 23122, 11890, 6290, 3506, 2130, 2130)}
CONTINUOUS = {0: (204768, 91120, 46128, 23664, 12464, 6896, 4144, 4144), 1: (823120, 364560, 184592, 94736, 49936, 27664, 16656, 16656),
              2: (102384, 45560, 23064, 11832, 6232, 3448, 2072, 2072)}
CLOCK_HZ = 4.096e6 * 0.98
PAIRS = ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3), (1, 0), (3, 2))
FS = 1 << 23


class Ads1220(RegisterDevice):
    SPI_MODES = (1,)   # data sheet 8.5.1: only SPI mode 1
    DEFAULTS = {"ain0_mv": 0.0, "ain1_mv": 0.0, "ain2_mv": 0.0, "ain3_mv": 0.0, "ref0_mv": 2048.0, "avdd_mv": 3300.0, "internal_c": 25.0}

    def on_reset(self):
        self.r = [0, 0, 0, 0]
        self.data, self.new = 0, False
        self.running = False       # continuous conversions were started
        self.set_line("drdy", 1)
        self.start()
        self.spi_select()

    # --- conversion ---
    def code(self) -> int:
        i, r = self.current_inputs(), self.r
        if r[1] & 0x02:
            return (max(-8192, min(8191, round(i["internal_c"] / 0.03125))) & 0x3FFF) << 10
        mux, gain, bypass = r[0] >> 4, 1 << (r[0] >> 1 & 7), bool(r[0] & 1)
        a = [i[f"ain{n}_mv"] for n in range(4)]
        ref = (2048.0, i["ref0_mv"], a[0] - a[3], i["avdd_mv"])[r[2] >> 6]
        if mux < 8:
            mv = a[PAIRS[mux][0]] - a[PAIRS[mux][1]]
        elif mux < 12:
            if gain > 4 or not bypass:
                return 0
            mv = a[mux - 8]
        else:                      # monitors: gain 1 (PGA bypassed); 12 the external reference, 13 the supply, 14 inputs shorted
            ext = a[0] - a[3] if r[2] >> 6 == 2 else i["ref0_mv"]
            mv, gain, ref = (ext / 4, i["avdd_mv"] / 4, 0.0, 0.0)[mux - 12], 1, 2048.0
        if ref <= 0:
            return 0x7FFFFF
        return max(-FS, min(FS - 1, round(mv * gain / ref * FS))) & 0xFFFFFF

    def duration(self, first: bool) -> float:
        if not self.strict:
            return 0.0
        mode, dr = min(2, self.r[1] >> 3 & 3), self.r[1] >> 5
        if not self.r[1] & 0x04:
            return SINGLE[mode & 2][dr] / CLOCK_HZ + (25e-6 if mode == 2 else 50e-6)
        return (CONTINUOUS[mode][dr] + ((114 if mode == 2 else 210) if first else 0)) / CLOCK_HZ

    def start(self):
        self.sample, self.done_at = self.code(), self.now + self.duration(True)
        if self.strict:
            self.plan_line("drdy", 0, self.done_at)
        if not self.strict:
            self.update()

    def update(self):
        """Everything that ended up to now."""
        if self.done_at is None or self.now < self.done_at:
            return
        self.data, self.new = self.sample, True
        self.set_line("drdy", 0)
        if self.r[1] & 0x04 and self.running and self.strict:
            gap = self.duration(False)
            skipped = int((self.now - self.done_at) / gap)
            self.sample = self.code()
            if skipped:                      # no input changed since (set_input): the later ones all read the same
                self.data = self.sample
            self.done_at += gap * (1 + skipped)
        else:
            if self.r[1] & 0x04 and self.running:
                self.data = self.code()     # lenient: continuous results follow the inputs
                return
            self.done_at = None

    def tick(self):
        self.update()

    def set_input(self, name, value):
        self.update()              # with the inputs until now
        super().set_input(name, value)

    # --- SPI ---
    def spi_select(self):
        self.todo, self.out, self.first = None, [], True

    def read_early(self):
        """timing: warn. A single conversion is read before its end."""
        if self.warn and not self.new and self.done_at is not None and not self.r[1] & 0x04 and not self.too_early(
                self.done_at, "had its result read", "still gives the result before this one (its DRDY pin is high)"):
            self.done_at = min(self.done_at, self.now)
            self.update()

    def load(self):
        self.out, self.new = list(self.data.to_bytes(3, "big")), False
        self.set_line("drdy", 1)

    def spi_exchange(self, byte: int) -> int:
        if self.first:             # a result that waits is in the output register already
            self.update()
            self.first = False
            if byte == 0:          # a plain read, without RDATA
                self.read_early()
            if self.new:
                self.load()
        if self.todo:              # register bytes of RREG and WREG
            kind, a, n = self.todo
            self.todo = (kind, (a + 1) & 3, n - 1) if n > 1 else None
            if kind == "r":
                return self.r[a]
            self.r[a] = byte & (0xFE if a == 3 else 0xFF)
            if n == 1:
                if not self.r[1] & 0x04:
                    self.running = False
                    self.start()
                elif self.running:
                    self.start()
            return 0x00
        answer = self.out.pop(0) if self.out else 0x00
        c = byte
        if c & 0xFE == 0x06:
            self.on_reset()
            self.first = False
        elif c & 0xFE == 0x08:
            self.running = bool(self.r[1] & 0x04)
            self.start()
        elif c & 0xFE == 0x02:
            self.running, self.done_at = False, self.done_at if not self.r[1] & 0x04 else None
        elif c & 0xF0 == 0x10:
            self.update()
            self.read_early()
            self.load()
        elif c & 0xF0 in (0x20, 0x40):
            self.out = []
            self.todo = ("r" if c & 0xF0 == 0x20 else "w", c >> 2 & 3, (c & 3) + 1)
        return answer
