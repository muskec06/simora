# Phase 31 / 02b — Buses through ESP-IDF's drivers

**Goal:** as 02a, for ESP-IDF's `i2c_master`, `spi_master`, `uart`, `adc_oneshot` and `ledc`, blocking and with callbacks where the driver has them.

**To do**
- The rows of 02a (spikes/own-stm32/src/hal.c) as an ESP-IDF app in spikes/own on the ESP32, S3, C3 (QEMU) and C5, C6 (esp-emulator): the same parts and the same lines.
- Each gap: mended in the engine or the model, or written in docs/limits.md with the message the user sees.
- A section in checks/vendor_drivers.py, so in docs/drivers.md.

**Done when:** every row of the table passes with its twin or is refused by name.

**Out of scope:** 02c; Wi-Fi and BLE drivers, USB, I2S, RMT.
