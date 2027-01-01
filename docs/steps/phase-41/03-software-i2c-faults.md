# Phase 41 / 03 — A software I2C bus that is held

"Holds bus" is not offered for a bus that the firmware drives by hand (39/02), and no part stretches the clock there. Software I2C often waits for SCL without a limit, which is worth finding.

**To do** (simora)
- `fault: stuck` (SDA low until nine clocks) on hand-driven buses, and a new fault `stretching` (SCL low until `none`) there, on Renode and QEMU; the page's buttons and `simora stress` use them.

**Done when:** a driver with a time limit gets through and one without stands still (twins) on an ESP32-C3, an ESP32 and a BlackPill.
**Out of scope:** the C5 and C6 (esp-emulator has no software I2C), a stretched clock on the chips' own I2C units.
