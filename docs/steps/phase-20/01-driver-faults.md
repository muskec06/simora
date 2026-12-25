# Phase 20 / 01 — Every driver with a failing part on ESP-IDF

**Goal:** what each I2C and SPI driver does when its part fails is known on the ESP32 family too, not only on the BlackPill.

**To do**
- spikes/driver-faults also for the ESP32-C3 (QEMU) and ESP32-C6 (esp-emulator), with twins; ESP32 and S3 if the firmware fits.
- checks/driver_faults.py takes a board; docs/driver-faults.md gets a column only where a board differs from the BlackPill.
- A difference is a bug in Verino's ESP-IDF backend, in a model, or a line in docs/limits.md.

**Done when:** the pairs behave on the C3 and C6 and the page says where they differ.

**Out of scope:** a held bus on the ESP32 family (docs/limits.md).
