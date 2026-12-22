# Phase 6 / 01 — Existing drivers on every board family

**Goal:** the drivers' `sim` evidence covers S3, G071, L476 and F103, not only ESP32, C3 and BlackPill.

Counted 2026-12-22 in verino-drivers: 38 of 39 folders at `sim`; ESP32 31, BlackPill 33, C3 16, the other families 0.

**To do**
- Per family one scenario per bus with its twin (I2C, SPI, single-wire, timed pins), reusing the spikes' sources.
- Record the evidence with checks/driver_evidence.py; a driver that does not fit a chip (flash size) is named.
- A failure is fixed in the driver, the model or the engine, whichever is wrong.

**Done when:** every driver has evidence on one Xtensa, one RISC-V, one F4 and at least two other STM32 families, or a
written reason; all twins fail.

**Out of scope:** new drivers, new chips.
