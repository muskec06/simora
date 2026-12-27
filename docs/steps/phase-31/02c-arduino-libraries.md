# Phase 31 / 02c — Buses through Arduino, and well-known libraries

**Goal:** as 02a and 02b, for Arduino's Wire, SPI, Serial1, analogRead and analogWrite, and for libraries that a user takes from PlatformIO's registry.

**To do**
- The rows of 02a as an Arduino sketch, one source for the ESP32 family, the STM32 boards and the nRF52840.
- Well-known Arduino libraries unchanged (from PlatformIO's registry, downloaded at build time, licences looked at): one sensor, one display.
- Each gap: mended in the engine or the model, or written in docs/limits.md with the message the user sees. A section in checks/vendor_drivers.py.

**Done when:** every row of the table passes with its twin or is refused by name; both libraries read or draw the right values.

**Out of scope:** Wi-Fi and BLE libraries, USB.
