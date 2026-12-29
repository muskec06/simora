# Phase 35 / 04 — Verino's drivers on the i.MX RT1064

**Goal:** the i.MX RT1064 has the same evidence as the other chips. 25 of the 47 drivers ran on it; `checks/driver_evidence.py matrix` shows the rest.

**To do**
- A scenario with its twin on `mimxrt1064_evk` for the drivers without one: bme280, dht, drv8830, ds18b20, eeprom24, hc165, hcsr04, hx711, keypad, lcd1602, mcp23008,
  mcp23s17, mfrc522, mpu6050, pca9555, quectel, tca9548a, tft, tm1637, vl53l0x, xpt2046. Pins from Verino's pin solver. Split (04a I2C and SPI, 04b pins and UART) if one session is not enough.
- What does not work is corrected in Verino, in the driver or in the model; what the chip cannot do gets a reason in checks/driver_gaps.yaml. ws2812 stays with the ESP32.
- driver_evidence.py: `rt` joins the families that `gaps()` asks for; verino-drivers: `nxpimxrt` in `platforms` of each driver that ran.

**Out of scope:** `vr::sleep` on the i.MX RT, a Verino backend for the NuMicro (the owner decides).

**Done when:** the matrix has no open gap with `rt` in it, and the CI of verino and verino-drivers is green.
