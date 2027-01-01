# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""BME280 behaviour (registers in bme280.yaml; Bosch BST-BME280-DS002, double-precision compensation,
section 8.1).

Inputs (temperature_c, pressure_pa, humidity_pct) are turned into raw ADC values by inverting the
datasheet compensation with the model's calibration, so a driver that compensates correctly reads the
inputs back (to its own float precision). With no input set, the raw values are the reference ones of
Verino's native driver test, which give T 25.0825 C, P 100 653.267 Pa, H 55.0007 %.

Calibration: temperature and pressure from the datasheet example (section 8.2), humidity from a
typical part; the same numbers as verino-drivers/tests/models/bme280.py.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

T = (27504, 26435, -1000)
P = (36477, -10685, 3024, 2855, 140, -7, 15500, -14600, 6000)
H1, H2, H3, H4, H5, H6 = 75, 362, 0, 313, 50, 30
REF_ADC = {"t": 519888, "p": 415148, "h": 30000}
NAMES = ("temperature_c", "pressure_pa", "humidity_pct")


def compensate(adc_t, adc_p, adc_h):
    """Datasheet 8.1 (double precision): raw ADC -> (temperature C, pressure Pa, humidity %)."""
    v1 = (adc_t / 16384.0 - T[0] / 1024.0) * T[1]
    v2 = (adc_t / 131072.0 - T[0] / 8192.0) ** 2 * T[2]
    fine = v1 + v2
    t = fine / 5120.0
    v1 = fine / 2.0 - 64000.0
    v2 = v1 * v1 * P[5] / 32768.0 + v1 * P[4] * 2.0
    v2 = v2 / 4.0 + P[3] * 65536.0
    v1 = (P[2] * v1 * v1 / 524288.0 + P[1] * v1) / 524288.0
    v1 = (1.0 + v1 / 32768.0) * P[0]
    p = 1048576.0 - adc_p
    p = (p - v2 / 4096.0) * 6250.0 / v1
    p += (P[8] * p * p / 2147483648.0 + p * P[7] / 32768.0 + P[6]) / 16.0
    h = fine - 76800.0
    h = (adc_h - (H4 * 64.0 + H5 / 16384.0 * h)) * (
        H2 / 65536.0 * (1.0 + H6 / 67108864.0 * h * (1.0 + H3 / 67108864.0 * h)))
    h = min(100.0, max(0.0, h * (1.0 - H1 * h / 524288.0)))
    return t, p, h


def _solve(f, target, lo, hi, increasing):
    """Smallest integer x in [lo, hi] with f(x) >= target (or <= for a decreasing f)."""
    while lo < hi:
        mid = (lo + hi) // 2
        ok = f(mid) >= target if increasing else f(mid) <= target
        if ok:
            hi = mid
        else:
            lo = mid + 1
    return lo


OSRS = (0, 1, 2, 4, 8, 16, 16, 16)   # osrs_x codes -> oversampling (0: skipped)


class Bme280(RegisterDevice):
    """Strict timing (the default): a conversion takes t_measure,max = 1.25 + 2.3 T + (2.3 P + 0.575) +
    (2.3 H + 0.575) ms (BST-BME280-DS002 section 9.1; a skipped measurement adds nothing). Until the first
    conversion ends the data registers hold their reset values (80h 00h 00h ..., section 5.3); while one runs,
    status bit 3 (measuring) is set and a forced-mode result appears only when it ends."""
    chip_id = None   # set to answer another id (negative tests); None keeps the YAML reset value
    DATA_LEN = 8
    STANDBY_MS = (0.5, 62.5, 125, 250, 500, 1000, 10, 20)   # t_sb, table 27
    conv_at = 0.0
    early = ""   # the first read before a result was there, for the report

    def on_reset(self):
        cal = struct.pack("<HhhHhhhhhhhh", T[0], T[1], T[2], *P) + bytes([0x00, H1])
        a = self.reg_addr["calib00"]
        self.regs[a:a + len(cal)] = cal
        e1 = struct.pack("<hB", H2, H3) + bytes([
            (H4 >> 4) & 0xFF, (H4 & 0x0F) | ((H5 & 0x0F) << 4), (H5 >> 4) & 0xFF, H6 & 0xFF])
        a = self.reg_addr["calib26"]
        self.regs[a:a + len(e1)] = e1
        if self.chip_id is not None:
            self.regs[self.reg_addr["id"]] = self.chip_id
        if not self.inputs:                      # a soft reset does not change the weather
            self.adc = dict(REF_ADC)
        self._latch()
        self.conv_end, self.forced, self.measured = None, False, False
        self.shown = bytes([0x80, 0, 0, 0x80, 0, 0, 0x80, 0][:self.DATA_LEN])

    def t_measure_s(self, ctrl_meas: int) -> float:
        t, p = OSRS[ctrl_meas >> 5 & 7], OSRS[ctrl_meas >> 2 & 7]
        h = OSRS[self.regs[self.reg_addr["ctrl_hum"]] & 7] if "ctrl_hum" in self.reg_addr else 0
        return (1.25 + 2.3 * t + (2.3 * p + 0.575 if p else 0) + (2.3 * h + 0.575 if h else 0)) / 1000

    def draws(self):
        """Data sheet 9.1 and 9.5: 1 ms to start, 2 ms a sample, half a millisecond more for pressure and humidity (typical times)."""
        ctrl = self.regs[self.reg_addr["ctrl_meas"]]
        t, p = OSRS[ctrl >> 5 & 7], OSRS[ctrl >> 2 & 7]
        h = OSRS[self.regs[self.reg_addr["ctrl_hum"]] & 7] if "ctrl_hum" in self.reg_addr else 0
        ms = [(1.0, "start"), (2.0 * t, "temperature"), (2.0 * p + 0.5 if p else 0.0, "pressure"), (2.0 * h + 0.5 if h else 0.0, "humidity")]
        ms = [x for x in ms if x[0]]
        lasts = sum(x[0] for x in ms) / 1000
        ua = sum(x[0] * self.ua(x[1]) for x in ms) / 1000 / lasts
        if ctrl & 3 == 3:
            wait = self.STANDBY_MS[self.regs[self.reg_addr["config"]] >> 5] / 1000
            return [("normal mode", (ua * lasts + self.ua("standby") * wait) / (lasts + wait), None)]
        left = self.conv_at + lasts - self.now if self.forced else 0.0
        return ([("measuring", ua, left)] if left > 0 else []) + [("sleep", self.ua("sleep"), None)]

    def _settle(self):
        a = self.reg_addr["data"]
        live = bytes(self.regs[a:a + self.DATA_LEN])
        if self.conv_end is not None and self.now >= self.conv_end:
            self.shown, self.measured = live, True
            if self.forced:
                self.conv_end = None
        elif self.measured and not self.forced:   # normal mode: every standby period brings a new result
            self.shown = live

    def on_read(self, addr):
        if not self.strict:
            return self.regs[addr]
        a = self.reg_addr["data"]
        if a <= addr < a + self.DATA_LEN:
            self._settle()
            if self.warn and self.conv_end is not None and (self.forced or not self.measured) and not self.too_early(
                    self.conv_end, "was read", "still gives the result before this one, or the registers' reset values (data sheet, 9.1)"):
                return self.regs[addr]
            if not self.measured and self.conv_end is not None and not self.early:
                self.early = (f"was read {(self.now - self.conv_at) * 1000:.1f} ms after its first measurement began, which can take {(self.conv_end - self.conv_at) * 1000:.1f} ms "
                              "with these settings (data sheet, 9.1): that reading was the register's reset value, not the sensor's")
            return self.shown[addr - a]
        if addr == self.reg_addr["status"]:
            self._settle()
            return 0x08 if self.conv_end is not None and self.now < self.conv_end else 0x00
        return self.regs[addr]

    def on_write(self, addr, value):
        if addr == self.reg_addr["ctrl_meas"] and value & 0x03:   # a conversion starts now
            self.conv_at, self.conv_end = self.now, self.now + self.t_measure_s(value)
            self.forced = (value & 0x03) in (0x01, 0x02)
        if addr == self.reg_addr["reset"] and value == 0xB6:
            self.reset()
        elif addr == self.reg_addr["ctrl_meas"] and (value & 0x03) in (0x01, 0x02):   # forced: one conversion
            self._latch()
            self.regs[addr] = value & 0xFC

    def current_inputs(self) -> dict:
        return dict(zip(NAMES, self.expected())) | self.inputs

    def set_input(self, name, value):
        if not self.inputs and name in NAMES:   # the first input holds the other two at their present values
            self.inputs = dict(zip(NAMES, self.expected()))
        super().set_input(name, value)

    def on_input(self, name, value):
        if "temperature_c" in self.inputs:   # temperature first: pressure and humidity depend on t_fine
            self.adc["t"] = _solve(lambda a: compensate(a, self.adc["p"], self.adc["h"])[0],
                                   self.inputs["temperature_c"], 0, (1 << 20) - 1, True)
        if "pressure_pa" in self.inputs:
            self.adc["p"] = _solve(lambda a: compensate(self.adc["t"], a, self.adc["h"])[1],
                                   self.inputs["pressure_pa"], 0, (1 << 20) - 1, False)
        if "humidity_pct" in self.inputs:
            self.adc["h"] = _solve(lambda a: compensate(self.adc["t"], self.adc["p"], a)[2],
                                   self.inputs["humidity_pct"], 0, (1 << 16) - 1, True)
        self._latch()

    def expected(self):
        return compensate(self.adc["t"], self.adc["p"], self.adc["h"])

    def _latch(self):
        p, t, h = self.adc["p"], self.adc["t"], self.adc["h"]
        a = self.reg_addr["data"]
        self.regs[a:a + 8] = bytes([p >> 12, (p >> 4) & 0xFF, (p & 0x0F) << 4,
                                    t >> 12, (t >> 4) & 0xFF, (t & 0x0F) << 4, h >> 8, h & 0xFF])


class Bmp280(Bme280):
    """BMP280: the BME280 without humidity (no calib26, ctrl_hum or humidity bytes; BST-BMP280-DS001)."""
    DATA_LEN = 6
    STANDBY_MS = (0.5, 62.5, 125, 250, 500, 1000, 2000, 4000)   # t_sb, table 11

    def on_reset(self):
        cal = struct.pack("<HhhHhhhhhhhh", T[0], T[1], T[2], *P) + bytes([0x00, 0x00])
        a = self.reg_addr["calib00"]
        self.regs[a:a + len(cal)] = cal
        if self.chip_id is not None:
            self.regs[self.reg_addr["id"]] = self.chip_id
        if not self.inputs:                      # a soft reset does not change the weather
            self.adc = dict(REF_ADC)
        self._latch()
        self.conv_end, self.forced, self.measured = None, False, False
        self.shown = bytes([0x80, 0, 0, 0x80, 0, 0])

    def current_inputs(self) -> dict:
        return {k: v for k, v in super().current_inputs().items() if k != "humidity_pct"}

    def _latch(self):
        p, t = self.adc["p"], self.adc["t"]
        a = self.reg_addr["data"]
        self.regs[a:a + 6] = bytes([p >> 12, (p >> 4) & 0xFF, (p & 0x0F) << 4, t >> 12, (t >> 4) & 0xFF, (t & 0x0F) << 4])
