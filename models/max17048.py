# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MAX17048 behaviour (Maxim 19-6171).

16-bit registers at even addresses, MSB first; the address counts on byte by byte. Writes of a single byte have no effect.
02h VCELL (78.125 uV per cell), 04h SOC (1/256 %), 06h MODE (D14 quick-start, D13 EnSleep, D12 HibStat), 08h VERSION, 0Ah HIBRT
(hibernate threshold 0.208 %/h, active threshold 1.25 mV), 0Ch CONFIG (RCOMP, SLEEP, ALSC, ALRT, ATHD = 32 - %), 14h VALRT (minimum and
maximum, 20 mV), 16h CRATE (0.208 %/h, signed), 18h VRESET (D15:9, 40 mV) and ID, 1Ah STATUS (EnVR, SC, HD, VR, VL, VH, RI), FEh CMD
(5400h resets). The state of charge comes from the scenario: the ModelGauge algorithm and its battery model are not public.

Strict timing: VCELL, CRATE and the alerts change every 250 ms, in hibernate mode every 45 s; the first SOC is there 1 s after a reset, VCELL and SOC
read 0 before. The part hibernates when |CRATE| stays below its threshold for more than 6 minutes (default 128 * 0.208 = 26.6 %/h: a
battery at rest does) and wakes when a sample is further from the open-circuit voltage than the active threshold; the model takes
the voltage at which it went to sleep for that. Lenient: every read sees the inputs.
A cell voltage that was below VRESET (default 3.0 V) and comes back resets the part.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

VCELL, SOC, MODE, VERSION, HIBRT, CONFIG, VALRT, CRATE, VRESET, STATUS, CMD = 2, 4, 6, 8, 0x0A, 0x0C, 0x14, 0x16, 0x18, 0x1A, 0xFE
RESET = {MODE: 0, VERSION: 0x0011, HIBRT: 0x8030, CONFIG: 0x971C, VALRT: 0x00FF, VRESET: 0x9600, STATUS: 0x0100, CMD: 0xFFFF,
         VCELL: 0, SOC: 0, CRATE: 0}
RI, VH, VL, VR, HD, SC, ENVR = (1 << n for n in range(8, 15))
ACTIVE_S, HIBERNATE_S, FIRST_SOC_S, REST_S = 0.250, 45.0, 1.0, 360.0


class Max17048(RegisterDevice):
    i2c_refused = bytes([0xFE, 0x54, 0x00])   # the reset takes effect before the acknowledge of its last byte

    DEFAULTS = {"cell_v": 3.8, "soc_pct": 50.0, "rate_pct_h": 0.0}

    def on_reset(self):
        self.r = dict(RESET)
        self.since = self.now            # of the reset
        self.next = self.now + ACTIVE_S
        self.rest_since, self.rest_v = self.now, None
        self.soc_seen = None             # state of charge at the last sample: the falling edge, and the last 1 % alert
        self.soc_alert = None
        self.low = False                 # the voltage went below VRESET
        self.p, self.high, self.word = 0, None, 0
        self.set_line("alrt", 1)

    # --- measurement ---
    def alert(self, bit: int):
        self.r[STATUS] |= bit
        self.r[CONFIG] |= 0x20
        self.set_line("alrt", 0)

    def sample(self, at: float):
        i, r = self.current_inputs(), self.r
        v, soc, rate = i["cell_v"], i["soc_pct"], i["rate_pct_h"]
        r[VCELL] = min(0xFFFF, round(v / 78.125e-6))
        r[CRATE] = max(-32768, min(32767, round(rate / 0.208))) & 0xFFFF
        if v > (r[VALRT] & 0xFF) * 0.020:
            self.alert(VH)
        if v < (r[VALRT] >> 8) * 0.020:
            self.alert(VL)
        if at - self.since >= FIRST_SOC_S - 1e-6 or not self.strict:   # four steps of 250 ms add up to a hair less
            r[SOC] = round(soc * 256)
            empty = 32 - (r[CONFIG] & 0x1F)
            if self.soc_seen is not None and self.soc_seen >= empty > soc:
                self.alert(HD)
            self.soc_seen = soc
            if self.soc_alert is None:
                self.soc_alert = soc
            if r[CONFIG] & 0x40 and abs(soc - self.soc_alert) >= 1:
                self.alert(SC)
                self.soc_alert = soc
        if abs(rate) >= (r[HIBRT] >> 8) * 0.208:
            self.rest_since = at
        if r[MODE] & 0x1000:
            if abs(v - self.rest_v) > (r[HIBRT] & 0xFF) * 0.00125 or not r[HIBRT]:
                r[MODE] &= ~0x1000
                self.rest_since = at
        elif r[HIBRT] == 0xFFFF or r[HIBRT] and at - self.rest_since > REST_S:
            r[MODE] |= 0x1000
            self.rest_v = v

    def asleep(self) -> bool:
        return bool(self.r[MODE] & 0x2000 and self.r[CONFIG] & 0x80)

    def update(self):
        if self.asleep():
            self.next = self.now + ACTIVE_S
            return
        if not self.strict:
            self.sample(self.now)
            return
        while self.now >= self.next:
            self.sample(self.next)
            self.next += HIBERNATE_S if self.r[MODE] & 0x1000 else ACTIVE_S

    def tick(self):
        self.update()

    def set_input(self, name, value):
        self.update()              # with the inputs until now
        super().set_input(name, value)

    def on_input(self, name, value):
        if name != "cell_v":
            return
        limit = (self.r[VRESET] >> 9) * 0.040
        if value < limit:
            self.low = True
        elif self.low:
            warn = self.r[STATUS] & ENVR
            self.on_reset()
            self.r[STATUS] |= VR
            if warn:
                self.alert(VR)

    # --- I2C ---
    def put(self, a: int, v: int):
        r = self.r
        if a == MODE:
            r[MODE] = r[MODE] & 0x1000 | v & 0x2000
        elif a == CONFIG:
            r[CONFIG] = v & 0xFFDF | r[CONFIG] & v & 0x20     # the firmware can only clear ALRT
            self.set_line("alrt", 0 if r[CONFIG] & 0x20 else 1)
        elif a == STATUS:
            r[STATUS] = v & ENVR | r[STATUS] & v & 0x3F00
        elif a == VRESET:
            r[VRESET] = v & 0xFF00
        elif a in (HIBRT, VALRT):
            r[a] = v
        elif a == CMD and v == 0x5400:
            self.on_reset()

    def i2c_write(self, data: bytes):
        if not data:
            return
        self.update()
        self.p = data[0]
        for b in data[1:]:
            if self.p & 1 == 0:
                self.high = b
            elif self.high is not None:
                self.put(self.p - 1, self.high << 8 | b)
                self.high = None
            self.p = (self.p + 1) & 0xFF
        self.high = None

    def i2c_read(self, count: int) -> bytes:
        out = bytearray()
        for _ in range(count):
            if self.p & 1 == 0:
                self.update()
                self.word = self.r.get(self.p, 0)
            out.append(self.word >> (0 if self.p & 1 else 8) & 0xFF)
            self.p = (self.p + 1) & 0xFF
        return bytes(out)
