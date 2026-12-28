# Phase 34 / 02 — The MPU-6500 and MPU-9250

**Goal:** Espressif's i2c_basic example, as it comes, reads the identity that its source expects.

**To do**
- models/: MPU-6500 and MPU-9250 beside mpu6050 (own WHO_AM_I, temperature formula, accelerometer's second configuration register), from InvenSense's register maps; what is not there (the 9250's magnetometer) is said.
- `simora models NAME` prints the identity that a part answers with.

**Done when:** pairs on a C3 and a BlackPill; the example of phase 32/04's second newcomer is green with its own ID.
