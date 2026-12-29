# Phase 35: what the newcomers missed (older notes)

### phase-35/01 — done (40c9595)
- What exists: models mpu6500 (70h) and mpu9250 (71h), class `Mpu6500` in models/mpu6050.py; `simora models NAME` prints "Its identity: 0x71 at register 0x75".
- spikes/imu: ESP-IDF's i2c_basic compiled from PlatformIO's copy, nothing of it here. verino-drivers `mpu6050` 0.2.0 takes all three chips and sees a short loss of power on the newer two:
  spikes/i2c-mpu6050 `scenario-blackpill-mpu6500`, `scenario-esp32c3-mpu9250`. Run: `bash scripts/scenarios.sh imu i2c-mpu6050`
- Next step will use: `describe()` in simora/model.py, simora/init.py (first run), the engines' I2C bridges for addresses that nobody answered.
- Open: the MPU-9250's magnetometer; the MPU-6500's own register map was not at hand (InvenSense's site is down), its value of PWR_MGMT_1 after reset is the MPU-9250's.
