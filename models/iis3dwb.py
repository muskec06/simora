# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""IIS3DWB behaviour (ST DS12569 rev 8, AN5444 rev 3).

The part samples by its own clock from the moment CTRL1_XL switches it on: sample k is taken at on + (k + 1) / rate, with the inputs of
that moment (a signal keeps its value for each time, simora/signals.py). Samples are made when something looks at the part; of a FIFO that nobody
reads only the words that are still in it.

After power-down valid data takes 10 ms (table 4, "turn-on time"). What the part says meanwhile is not specified; here the output rises evenly to the
value, so that a driver that does not wait is seen. With DRDY_MASK the first 12 samples (AN5444 table 4) read 7FFFh and raise no data-ready.

FIFO word: tag 02h, a 2-bit slot counter, parity even over the byte. Reading 7Eh takes the word out and the address goes back to 78h. An empty
FIFO reads zeros (ST: "avoid reading from FIFO when it is empty"). The axis is taken over at power-on, as ST asks to change it in power-down only.
"""
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

RATE_HZ = 26667.0
DEPTH = 512
SENS_MG = (0.061, 0.488, 0.122, 0.244)   # table 3, by FS bits: 2, 16, 4, 8 g
TURN_ON_S, SETTLE = 10e-3, 12
AXES = ("x_mg", "y_mg", "z_mg")
WTM, OVR, FULL, BDR, LATCHED = 0x80, 0x40, 0x20, 0x10, 0x08


class Iis3dwb(RegisterDevice):
    DEFAULTS = {"x_mg": 0.0, "y_mg": 0.0, "z_mg": 0.0, "rate_error_pct": 0.0}

    def on_reset(self):
        self.on_at, self.made, self.rate, self.axis = None, 0, RATE_HZ, 0   # samples made since on_at
        self.fifo, self.slot = deque(), 0
        self.overrun = self.latched = self.counted = self.ready = False
        self.batches, self.high = 0, 0
        self._lines()

    # --- the sampling clock ---
    def due(self) -> int:
        return 0 if self.on_at is None else int((self.now - self.on_at) * self.rate + 1e-6)

    def sample(self, k: int) -> bytes:
        t = self.on_at + (k + 1) / self.rate
        if self.strict and k < SETTLE and self.regs[0x13] & 0x08:
            return b"\xff\x7f" * 3
        rise = min(1.0, (t - self.on_at) / TURN_ON_S) if self.strict else 1.0
        sens, out = SENS_MG[self.regs[0x10] >> 2 & 3], bytearray()
        for i, name in enumerate(AXES):
            on = self.axis in (0, i + 1)
            digits = round(rise * self.input_at(name, t) / sens) if on else 0
            out += (max(-32768, min(32767, digits)) & 0xFFFF).to_bytes(2, "little")
        return bytes(out)

    def depth(self) -> int:
        return min(DEPTH, self.watermark()) if self.regs[0x08] & 0x80 and self.watermark() else DEPTH

    def watermark(self) -> int:
        return self.regs[0x07] | (self.regs[0x08] & 1) << 8

    def batching(self) -> bool:
        return self.regs[0x09] & 0x0F == 0x0A and self.regs[0x0A] & 7 in (1, 3, 6)

    def catch_up(self):
        """The samples up to now."""
        due, k = self.due(), self.made
        if due <= k:
            return
        if self.batching():
            depth, stops = self.depth(), self.regs[0x0A] & 7 == 1
            new = min(due - k, max(0, depth - len(self.fifo))) if stops else due - k
            if not stops and len(self.fifo) + new > depth:
                self.overrun = self.latched = True
            skip = max(0, new - depth)           # overwritten before anyone could read them
            for i in range(k + skip, k + new):
                slot = self.slot + i - k & 3
                tag = 0x02 << 3 | slot << 1
                self.fifo.append(bytes([tag | tag.bit_count() & 1]) + self.sample(i))
            while len(self.fifo) > depth:
                self.fifo.popleft()
            self.slot = self.slot + new & 3
            if self.threshold():
                self.batches += new
                if self.batches >= self.threshold():
                    self.batches, self.counted = self.batches % self.threshold(), True
        self.made = due
        if not (self.regs[0x13] & 0x08 and due <= SETTLE):
            self.regs[0x28:0x2E] = self.sample(due - 1)
            self.ready = True

    def threshold(self) -> int:
        return (self.regs[0x0B] & 7) << 8 | self.regs[0x0C]

    def flags(self, n: int | None = None) -> int:
        n = len(self.fifo) if n is None else n
        return (WTM if 0 < self.watermark() <= n else 0) | (OVR if self.overrun else 0) | (FULL if n >= self.depth() - 1 else 0) | \
               (BDR if self.counted else 0) | (LATCHED if self.latched else 0)

    # --- interrupt pins ---
    def _wanted(self) -> tuple:
        one, two = self.regs[0x0D] & 0x79, self.regs[0x0E] & 0x79
        return (one | two, 0) if self.regs[0x13] & 0x20 else (one, two)

    def _next(self, select: int) -> float | None:
        """When a selected flag that is low now rises, if the firmware does nothing."""
        ks = []
        if select & 0x01 and not self.ready:
            ks.append(max(1, SETTLE + 1 - self.made if self.regs[0x13] & 0x08 else 1))
        if self.batching():
            n, room = len(self.fifo), self.depth()
            if select & 0x08 and 0 < self.watermark() <= room:
                ks.append(self.watermark() - n)
            if select & 0x20:
                ks.append(room - 1 - n)
            if select & 0x10 and self.regs[0x0A] & 7 != 1:
                ks.append(room + 1 - n)
            if select & 0x40 and self.threshold():
                ks.append(self.threshold() - self.batches)
        ks = [k for k in ks if k > 0]
        return self.on_at + (self.made + min(ks)) / self.rate if ks and self.on_at is not None else None

    def _lines(self):
        f = self.flags()
        up = (0x40 if f & BDR else 0) | (0x20 if f & FULL else 0) | (0x10 if f & OVR else 0) | (0x08 if f & WTM else 0) | (1 if self.ready else 0)
        idle = self.regs[0x12] >> 5 & 1
        for name, select in zip(("int1", "int2"), self._wanted()):
            high = bool(up & select)
            level, at = int(high) ^ idle, None if high else self._next(select)
            if self._planned.get(name) == (level, at):
                continue
            self._planned[name] = (level, at)
            self.set_line(name, level)            # takes back a plan the engine knows
            if at is not None:
                self.plan_line(name, 1 ^ idle, max(at, self.now))

    def reset(self):
        self._planned, self.on_at = {}, None
        super().reset()

    # --- registers ---
    def update(self):
        self.catch_up()
        self._lines()

    def tick(self):
        self.update()

    def set_input(self, name, value):
        self.catch_up()                       # with the inputs until now
        super().set_input(name, value)

    def on_input(self, name, value):
        if name == "rate_error_pct" and self.on_at is None:
            self.rate = RATE_HZ * (1 + value / 100)

    def spi_select(self):
        if hasattr(self, "fifo"):
            self.update()
        super().spi_select()

    def spi_deselect(self):
        self._lines()

    def spi_exchange(self, byte):
        first = self._spi_first
        out = super().spi_exchange(byte)
        if first:
            self._spi_inc = bool(self.regs[0x12] & 0x04)   # IF_INC
        return out

    def on_write(self, addr, value):
        if addr == 0x12 and value & 0x01:      # SW_RESET: the registers' defaults, power-down
            self.reset()
            return
        if addr == 0x10:
            on = value >> 5 == 5
            if on and self.on_at is None:
                self.on_at, self.made, self.axis = self.now, 0, self.regs[0x15] & 3
                self.rate = RATE_HZ * (1 + self.current_inputs()["rate_error_pct"] / 100)
            elif not on:
                self.on_at, self.ready = None, False
        elif addr == 0x0A and value & 7 in (0, 4, 5, 7):     # bypass empties it (4 and 7 wait for a wake-up, which never comes here)
            self.fifo.clear()
            self.overrun = self.latched = False
            self.slot = 0
        elif addr == 0x0B and value & 0x40:
            self.batches, self.regs[0x0B] = 0, value & ~0x40

    def on_read(self, addr):
        if addr == 0x1E:
            return int(self.ready)
        if addr == 0x2D:
            self.ready = False
        elif addr == 0x3A:
            self.high = len(self.fifo) >> 8
            return len(self.fifo) & 0xFF
        elif addr == 0x3B:                      # with BDU the upper bits belong to the FIFO_STATUS1 read before
            n = self.high if self.regs[0x12] & 0x40 else len(self.fifo) >> 8
            v = self.flags() | n
            self.latched = self.counted = False
            return v
        elif 0x78 <= addr <= 0x7E:
            v = self.fifo[0][addr - 0x78] if self.fifo else 0
            if addr == 0x7E:
                if self.fifo:
                    self.fifo.popleft()
                self.overrun = False
                if self._spi_inc:
                    self.ptr = 0x78
            return v
        return self.regs[addr]
