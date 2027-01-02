# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""DHT22 (AM2302) and DHT11 behaviour: the frame a sensor sends after the host's start signal.

Single-bus timing (Aosong AM2302 datasheet): the host holds the line low for at least 1 ms (DHT11: 18 ms) and
releases it; after 20-40 us the sensor pulls low for 80 us and releases for 80 us, then sends 40 bits MSB first,
each 50 us low followed by 26-28 us high for a 0 or 70 us high for a 1, and ends with about 50 us low.
Frame: humidity high, humidity low, temperature high, temperature low, checksum = the low 8 bits of their sum.
DHT22: humidity and temperature in tenths, temperature bit 15 is the sign. DHT11: integral then decimal bytes.
The engine plays the frame in virtual time (hw/gpio/esp32_gpio.c, wave_check); the model only builds it.
Strict (default): "the data read is always the last measured value" (AM2302 datasheet): the sensor measures
after it answered, so a read returns what it measured at the previous read (the first read: at power-up). An answer
that is not the value of now is told in the hint of a failed step until the next answer (`early`), and with
`timing: warn` when it is more than OLD_S old: an app that reads every few seconds is right.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

TIMING = {"wait_ns": 30_000, "resp_low_ns": 80_000, "resp_high_ns": 80_000, "bit_low_ns": 50_000,
          "high0_ns": 27_000, "high1_ns": 70_000, "end_low_ns": 50_000}
OLD_S = 10.0
DEFAULTS = {"temperature_c": 25.0, "humidity_pct": 50.0}


def frame_of(data4: bytes, min_low_ns: int) -> dict:
    data = data4 + bytes([sum(data4) & 0xFF])
    return dict(TIMING, min_low_ns=min_low_ns, nbits=40, bits=int.from_bytes(data, "big"))


class Dht22(RegisterDevice):
    MIN_LOW_NS = 1_000_000

    def current_inputs(self) -> dict:
        return DEFAULTS | self.inputs

    def data(self) -> bytes:
        i = self.current_inputs()
        rh = max(0, min(1000, round(i["humidity_pct"] * 10)))
        t = max(-400, min(800, round(i["temperature_c"] * 10)))
        traw = (0x8000 | -t) if t < 0 else t
        return rh.to_bytes(2, "big") + traw.to_bytes(2, "big")

    latched = None      # strict: the measurement the next frame carries
    measured_at = 0.0   # when it was taken
    early = ""          # what a failed step's hint says of the last answer (simora/runexpect.py)

    def frame(self) -> dict:
        if not self.strict:
            return frame_of(self.data(), self.MIN_LOW_NS)
        if self.latched is None:   # measured at power-up
            self.latched = self.data()
        return frame_of(self.latched, self.MIN_LOW_NS)

    def frame_sent(self, at: float):
        now, age = self.data(), at - self.measured_at
        self.early = ""
        if self.strict and self.latched not in (None, now):
            self.early = (f"answered with what it measured {age:.1f} s before, not with the value of now: it measures after each answer, "
                          "so after a pause the second of two reads, 2 s apart, brings the value")
            if self.warn and age > OLD_S:
                self.told.setdefault("old", [self.early, 0])[1] += 1
        self.latched, self.measured_at = now, at   # measured right after answering: the next read carries it


class Dht11(Dht22):
    MIN_LOW_NS = 18_000_000

    def data(self) -> bytes:
        i = self.current_inputs()
        rh = max(0.0, min(99.9, i["humidity_pct"]))
        t = max(0.0, min(99.9, i["temperature_c"]))
        return bytes([int(rh), round(rh % 1 * 10) % 10, int(t), round(t % 1 * 10) % 10])
