"""BME280 device model (Bosch datasheet BST-BME280-DS002, double-precision compensation, section 8.1).

A register file the firmware reads and writes over I2C. Inputs (temperature_c, pressure_pa,
humidity_pct) are turned into raw ADC values by inverting the datasheet compensation with the
model's calibration, so a driver that compensates correctly reads the inputs back (to its own
float precision). With no input set, the raw values are the reference ones of Verino's native
driver test, which give T 25.0825 C, P 100 653.267 Pa, H 55.0007 %.

Calibration: temperature and pressure from the datasheet example (section 8.2), humidity from a
typical part; the same numbers as verino-drivers/tests/models/bme280.py.
"""
import struct

T = (27504, 26435, -1000)
P = (36477, -10685, 3024, 2855, 140, -7, 15500, -14600, 6000)
H1, H2, H3, H4, H5, H6 = 75, 362, 0, 313, 50, 30
REF_ADC = {"t": 519888, "p": 415148, "h": 30000}
CHIP_ID = 0x60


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


class Bme280:
    def __init__(self):
        self.chip_id = CHIP_ID
        self.reset()

    def reset(self):
        self.regs = bytearray(256)
        self.regs[0xD0] = self.chip_id
        cal = struct.pack("<HhhHhhhhhhhh", T[0], T[1], T[2], *P) + bytes([0x00, H1])
        self.regs[0x88:0x88 + len(cal)] = cal
        e1 = struct.pack("<hB", H2, H3) + bytes([
            (H4 >> 4) & 0xFF, (H4 & 0x0F) | ((H5 & 0x0F) << 4), (H5 >> 4) & 0xFF, H6 & 0xFF])
        self.regs[0xE1:0xE1 + len(e1)] = e1
        self.ptr = 0
        self.adc = dict(REF_ADC)
        self.inputs = {}
        self._latch()

    # Inputs -> raw ADC values (temperature first: pressure and humidity depend on t_fine).
    def set_input(self, name, value):
        if name not in ("temperature_c", "pressure_pa", "humidity_pct"):
            raise KeyError(name)
        if not self.inputs:   # the first input holds the other two at their present values
            self.inputs = dict(zip(("temperature_c", "pressure_pa", "humidity_pct"), self.expected()))
        self.inputs[name] = float(value)
        if "temperature_c" in self.inputs:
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
        self.regs[0xF7:0xFF] = bytes([p >> 12, (p >> 4) & 0xFF, (p & 0x0F) << 4,
                                      t >> 12, (t >> 4) & 0xFF, (t & 0x0F) << 4, h >> 8, h & 0xFF])

    # I2C side: the first written byte sets the register pointer, the rest are written from there.
    def i2c_write(self, data):
        if not data:
            return
        self.ptr = data[0]
        for b in data[1:]:
            if self.ptr == 0xE0 and b == 0xB6:
                self.reset()
                continue
            if self.ptr in (0xF2, 0xF4, 0xF5):
                self.regs[self.ptr] = b
                if self.ptr == 0xF4 and (b & 0x03) == 0x01:   # forced mode: one conversion, then sleep
                    self._latch()
                    self.regs[0xF4] = b & 0xFC
            self.ptr = (self.ptr + 1) & 0xFF

    def i2c_read(self, count):
        out = bytes(self.regs[(self.ptr + i) & 0xFF] for i in range(count))
        self.ptr = (self.ptr + count) & 0xFF
        return out


if __name__ == "__main__":
    m = Bme280()
    print("reference: T=%.4f C  P=%.3f Pa  H=%.4f %%" % m.expected())
    m.set_input("temperature_c", 31.5)
    print("set 31.5 C: T=%.4f C  P=%.3f Pa  H=%.4f %%" % m.expected(), m.adc)
