# Phase 8 / 05 — ESP32 family: GPIO matrix and pull resistors

**Goal:** know what QEMU forgives on the ESP32, S3 and C3, and close what is cheap.

**To do**
- Measure: I2C and SPI without the GPIO matrix routing, output on the input-only pins GPIO34 to 39, I2C without pull-ups.
- Close the gaps that need no large QEMU patch; the others go to docs/limits.md.

**Done when:** each measured case is closed with a twin or written down.

**Out of scope:** the ESP32-C6 (closed emulator), radio.
