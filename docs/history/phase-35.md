# Phase 35: what the newcomers missed

### phase-35/01 — done (40c9595)
- What exists: models mpu6500 (70h) and mpu9250 (71h), class `Mpu6500` in models/mpu6050.py; `simora models NAME` prints "Its identity: 0x71 at register 0x75".
- spikes/imu: ESP-IDF's i2c_basic compiled from PlatformIO's copy, nothing of it here. verino-drivers `mpu6050` 0.2.0 takes all three chips and sees a short loss of power on the newer two:
  spikes/i2c-mpu6050 `scenario-blackpill-mpu6500`, `scenario-esp32c3-mpu9250`. Run: `bash scripts/scenarios.sh imu i2c-mpu6050`
- Next step will use: `describe()` in simora/model.py, simora/init.py (first run), the engines' I2C bridges for addresses that nobody answered.
- Open: the MPU-9250's magnetometer; the MPU-6500's own register map was not at hand (InvenSense's site is down), its value of PWR_MGMT_1 after reset is the MPU-9250's.

### phase-35/02 — done (2e7b9fe)
- What exists: `engine.i2c_nobody()` on all three engines ({"i2c1": [0x76]}; QEMU: patch 0034, esp-emulator: every address of a named bus is claimed), `Renode.standstill()`,
  init.py `stopped()` and `missing()`, runexpect.py `unanswered()` (the hint); an address probe alone no longer counts as "nothing was sent".
- Fixed on the way: the MPU models gave 0 to a firmware that reads one axis without a burst from ACCEL_XOUT_H.
- Run: `python3 checks/init_missing.py` (8 firmwares: QEMU, esp-emulator, STM32 I2C v1 and v2, NuMicro, nRF52840, RT1064, a CubeMX-style Error_Handler); on Actions `first=["missing"]`.
- Next step will use: QEMU's and Renode's pin edges as in 31/05b (patch 0033, PinParts.cs), ModelServer in simora/bridge.py.
- Open: an endless loop is told on Cortex-M only; an SPI part that is missing cannot be told.

### phase-35/03 — done (cf3e90d)
- What exists: `bus: i2c` with `pins: {sda, scl}`: `I2cWires` and `ModelServer.command()` in simora/bridge.py, `hand_bus()` in simora/numicro.py, QEMU patch 0035 (`i2cw_update`), PinParts.cs
  `ArmI2c`, `I2cEdge`; tests/test_i2c_wires.py. spikes/i2c-hand: U8g2 and XantoI2C as they are, on seven boards.
- Fixed on the way: Renode's F1 port dropped a BSRR or BRR write for a pin that is an input ("write 0, then output" left a 1).
- Run: `bash scripts/scenarios.sh i2c-hand`
- Next step will use: verino-drivers' evidence tool and the RT1064 scenarios.
- Open: the workbench's page does not offer such a bus; clock stretching, a held bus and the clock's rate are not modelled (docs/limits.md).

### phase-35/04 — done (f578e05)
- What exists: `scenario-mimxrt1064.yaml` with its twin in 15 spikes (i2c-bmp280 ... cellular), `mimxrt1064_evk` in the run.json of i2c-mux, shift165, keypad and tm1637; 46 of the 47 drivers
  have evidence on the RT1064, `gaps()` in checks/driver_evidence.py now asks for it (ws2812: a reason).
- Found: Verino's `micros()` on the i.MX RT fell back when interrupts were off for more than 1 ms, so a DHT never answered. Corrected in verino 310b38b, as on STM32.
- Run: `bash scripts/scenarios.sh gpio-dht expanders cellular`; `python3 checks/driver_evidence.py matrix`
- Next step will use: a full run on Actions (`names` empty), docs/reports/TEMPLATE.md, CHANGELOG.md; the version becomes 0.3.0.
- Open: `vr::sleep` on the i.MX RT (T-029).

### phase-35/05 — done (af86c7b)
- What exists: version 0.3.0, the phase report; `stale()` in checks/driver_evidence.py: evidence is refused when Verino's, the driver's or the app's source is newer than the firmware.
- Found by the full run: verino 310b38b let the first `micros()` on the i.MX RT count 1 ms too many, an HC-SR04 read in `begin()` was "missing". Corrected in verino dd6766f, all 19 RT1064
  evidence runs of 35/04 taken again (verino-drivers 4b10fb0).
- Run: `bash scripts/scenarios.sh gpio-sonar`; `python3 checks/driver_evidence.py matrix`
- Next step will use: simora/pio/numicro, simora/numicro.py, spikes of the M031/M032; in Verino change notes 0010 and 0022, src/backends/, families.json, tools/verino_pre.py.
- Open: a new time base in Verino needs its first call at 0 ms tested (`micros()` in `begin()`).

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [35/01-imu-family](../steps/phase-35/01-imu-family.md) | done | 40c9595 |
| [35/02-init-says-more](../steps/phase-35/02-init-says-more.md) | done | 2e7b9fe |
| [35/03-software-i2c](../steps/phase-35/03-software-i2c.md) | done | cf3e90d |
| [35/04-verino-imxrt](../steps/phase-35/04-verino-imxrt.md) | done | f578e05 |
| [35/05-gate](../steps/phase-35/05-gate.md) | done | af86c7b |
