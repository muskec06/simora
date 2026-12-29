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

GYRO_CONFIG, ACCEL_CONFIG, ACCEL_XOUT_H, PWR_MGMT_1 = 0x1B, 0x1C, 0x3B, 0x6B
ACCEL = (16384.0, 8192.0, 4096.0, 2048.0)
GYRO = (131.0, 65.5, 32.8, 16.4)
DEFAULTS = {"ax_mg": 0.0, "ay_mg": 0.0, "az_mg": 1000.0, "gx_dps": 0.0, "gy_dps": 0.0, "gz_dps": 0.0,
            "temperature_c": 25.0}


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
        return self.regs[addr]

    def tick(self):
        self._sample()


class Mpu6500(Mpu6050):
    TEMPERATURE = (333.87, 21.0)

    def _asleep(self) -> bool:
        return super()._asleep() or self.regs[PWR_MGMT_1] & 7 == 7   # no clock, no samples
