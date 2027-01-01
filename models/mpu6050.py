# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MPU-6050 behaviour (InvenSense RM-MPU-6000A-00).

Power-on: PWR_MGMT_1 = 40h (SLEEP), WHO_AM_I = 68h whatever AD0 is (section 3, 4.32). While SLEEP is set the outputs
hold (0 after reset). DEVICE_RESET (PWR_MGMT_1 bit 7) resets every register. Outputs (4.17-4.20): big-endian two's
complement, accelerometer 16384 / 8192 / 4096 / 2048 LSB per g for AFS_SEL 0..3, gyroscope 131 / 65.5 / 32.8 / 16.4
LSB per deg/s for FS_SEL 0..3, saturating at the int16 limits; temperature = TEMP_OUT / 340 + 36.53 deg C.
Defaults while no input is set: lying flat (az = 1 g), at rest, 25 deg C.

Not modelled: the sample rate divider and DLPF (a new sample is taken at the start of each read of these registers,
or each time slice), interrupts and INT_STATUS, FIFO, the auxiliary I2C master, motion detection, self-test, offsets
and noise.

Mpu6500 (also the MPU-9250, whose accelerometer and gyroscope are the same part): RM-MPU-9250A-00 rev. 1.6 and PS-MPU-9250A-01. Awake after power-on
(PWR_MGMT_1 = 01h), CLKSEL 7 stops the clock, a second accelerometer register at 1Dh (filter, stored only), another temperature scale:
(TEMP_OUT - 0) / 333.87 + 21 deg C.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

GYRO_CONFIG, ACCEL_CONFIG, INT_STATUS, ACCEL_XOUT_H, PWR_MGMT_1 = 0x1B, 0x1C, 0x3A, 0x3B, 0x6B
ACCEL = (16384.0, 8192.0, 4096.0, 2048.0)
GYRO = (131.0, 65.5, 32.8, 16.4)
DEFAULTS = {"ax_mg": 0.0, "ay_mg": 0.0, "az_mg": 1000.0, "gx_dps": 0.0, "gy_dps": 0.0, "gz_dps": 0.0,
            "temperature_c": 25.0, "mx_ut": 20.0, "my_ut": 0.0, "mz_ut": 40.0}   # the last three: the MPU-9250 alone


def s16(v: float) -> bytes:
    return max(-32768, min(32767, round(v))).to_bytes(2, "big", signed=True)


class Mpu6050(RegisterDevice):
    TEMPERATURE = (340.0, 36.53)   # LSB per deg C, deg C at TEMP_OUT = 0

    def current_inputs(self) -> dict:
        return DEFAULTS | self.inputs

    def _asleep(self) -> bool:
        return bool(self.regs[PWR_MGMT_1] & 0x40)

    def _sample(self):
        if self._asleep():
            return
        i = self.current_inputs()
        a = ACCEL[self.regs[ACCEL_CONFIG] >> 3 & 3] / 1000.0
        g = GYRO[self.regs[GYRO_CONFIG] >> 3 & 3]
        self.regs[0x3B:0x49] = (b"".join(s16(i[k] * a) for k in ("ax_mg", "ay_mg", "az_mg"))
                                + s16((i["temperature_c"] - self.TEMPERATURE[1]) * self.TEMPERATURE[0])
                                + b"".join(s16(i[k] * g) for k in ("gx_dps", "gy_dps", "gz_dps")))

    def _samples(self) -> int:
        """How many samples the part has taken by now, by its rate (SMPLRT_DIV; 8 kHz with the filter off, CONFIG 0 or 7)."""
        return int(self.now * (8000 if self.regs[0x1A] & 7 in (0, 7) else 1000) / (1 + self.regs[0x19]) + 1e-6)

    def on_reset(self):
        self.told_samples = 0

    def on_write(self, addr, value):
        if addr == PWR_MGMT_1 and value & 0x80:   # DEVICE_RESET
            self.reset()
        elif addr in (PWR_MGMT_1, ACCEL_CONFIG, GYRO_CONFIG):
            self._sample()

    def on_input(self, name, value):
        self._sample()

    def on_read(self, addr):
        if addr == self.read_start and ACCEL_XOUT_H <= addr <= 0x48:   # a burst sees one sample, wherever it starts
            self._sample()
        if addr == INT_STATUS:   # DATA_RDY: a sample since the register was read last
            n, before = self._samples(), self.told_samples
            self.told_samples = n
            return int(n != before and not self._asleep())
        return self.regs[addr]

    def tick(self):
        self._sample()


class Mpu6500(Mpu6050):
    TEMPERATURE = (333.87, 21.0)

    def _asleep(self) -> bool:
        return super()._asleep() or self.regs[PWR_MGMT_1] & 7 == 7   # no clock, no samples


class Mpu9250(Mpu6500):
    """With the AK8963 magnetometer: at 0Ch on the bus while BYPASS_EN is set and the part's own I2C master is off, else behind that master."""
    SECOND = (0x0C,)
    INT_PIN_CFG, USER_CTRL, MST_EN = 0x37, 0x6A, 0x20
    WIA, INFO, ST1, HXL, ST2, CNTL1, CNTL2, ASAX = 0, 1, 2, 3, 9, 0x0A, 0x0B, 0x10
    PERIOD = {2: 1 / 8, 6: 1 / 100}   # continuous modes 1 and 2
    SINGLE_S = 0.0072                 # one measurement, typical

    def on_reset(self):
        super().on_reset()
        self.mag_reset()

    def mag_reset(self):
        self.mag, self.mag_at, self.mag_due = bytearray(0x13), 0, None
        self.mag[self.WIA], self.mag[self.INFO] = 0x48, 0x9A

    def second_nack(self, address: int) -> bool:
        return not self.regs[self.INT_PIN_CFG] & 2 or bool(self.regs[self.USER_CTRL] & self.MST_EN)

    def second_write(self, address: int, data: bytes):
        if data:
            self.mag_at = data[0]
            for b in data[1:]:
                self.mag_put(self.mag_at, b)
                self.mag_at += 1

    def second_read(self, address: int, count: int) -> bytes:
        out = bytearray()
        for _ in range(count):
            out.append(self.mag_get(self.mag_at))
            self.mag_at = {0x0C: 0, 0x12: 0x10}.get(self.mag_at, self.mag_at + 1)   # the address counter rolls over in its block
        return bytes(out)

    def mag_put(self, reg: int, value: int):
        if reg == self.CNTL2 and value & 1:
            self.mag_reset()
        elif reg == self.CNTL1:
            self.mag[reg], mode = value & 0x1F, value & 0x0F
            self.mag_due = self.now + (self.SINGLE_S if mode == 1 else self.PERIOD[mode]) if mode == 1 or mode in self.PERIOD else None

    def mag_get(self, reg: int) -> int:
        self.mag_measure()
        if reg >= len(self.mag) or self.ASAX <= reg and self.mag[self.CNTL1] & 0x0F != 0x0F:
            return 0                          # the fuse ROM is there in its mode only
        if reg >= self.ASAX:
            return 0x80                       # sensitivity adjustment 1.0 on all axes
        value = self.mag[reg]
        if self.HXL <= reg <= self.ST2:       # reading a result, or ST2 after it, ends DRDY
            self.mag[self.ST1] &= ~3
        return value

    def mag_measure(self):
        if self.mag_due is None or self.now < self.mag_due and self.strict:
            return
        i, fine = self.current_inputs(), self.mag[self.CNTL1] & 0x10
        ut = [i[k] for k in ("mx_ut", "my_ut", "mz_ut")]
        over = sum(map(abs, ut)) >= 4912
        self.mag[self.HXL:self.ST2] = b"".join(max(-32760, min(32760, round(v / 4912 * 32760))).to_bytes(2, "little", signed=True) if fine else
                                               max(-8190, min(8190, round(v / 4912 * 8190))).to_bytes(2, "little", signed=True) for v in ut)
        self.mag[self.ST1] |= 1
        self.mag[self.ST2] = fine | (8 if over else 0)
        if self.mag[self.CNTL1] & 0x0F == 1:  # a single measurement: power-down after it
            self.mag[self.CNTL1] &= 0x10
            self.mag_due = None
        else:
            period = self.PERIOD[self.mag[self.CNTL1] & 0x0F]
            self.mag_due += period * (int((self.now - self.mag_due) / period) + 1) if self.now >= self.mag_due else 0

    def _sample(self):
        super()._sample()
        if self._asleep() or not self.regs[self.USER_CTRL] & self.MST_EN:
            return
        at = 0x49                             # EXT_SENS_DATA_00: what slaves 0 to 3 read, one after the other
        for n in range(4):
            address, reg, ctrl = self.regs[0x25 + 3 * n:0x28 + 3 * n]
            if not ctrl & 0x80:
                continue
            if address & 0x80:
                count = min(ctrl & 0x0F, 0x61 - at)
                self.mag_at = reg
                self.regs[at:at + count] = self.second_read(0x0C, count) if address & 0x7F == 0x0C else bytes(count)
                at += count

    def on_write(self, addr, value):
        super().on_write(addr, value)
        if addr in (0x27, 0x2A, 0x2D, 0x30, self.USER_CTRL) and not self._asleep() and self.regs[self.USER_CTRL] & self.MST_EN:
            for n in range(4):                # what a slave writes, once (the chip: at every sample)
                address, reg, ctrl = self.regs[0x25 + 3 * n:0x28 + 3 * n]
                if address == 0x0C and ctrl & 0x80:
                    self.mag_put(reg, self.regs[0x63 + n])
            self._sample()

    def on_read(self, addr):
        if addr == self.read_start and 0x49 <= addr <= 0x60:
            self._sample()
        return super().on_read(addr)
