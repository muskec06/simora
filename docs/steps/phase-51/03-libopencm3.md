# Phase 51 / 03 — libopencm3 and plain CMSIS on the STM32

**Goal:** the two ways to write STM32 firmware that were never tried run as they are, or the report says what is missing.

**To do**
- spikes/own-stm32: PlatformIO's `framework = libopencm3` and `framework = cmsis` on the BlackPill and one more family: clock, button interrupt, UART, I2C with a part, a timer.
- `simora init` on both; faults that show are mended in the models.
- libopencm3 is LGPL: PlatformIO builds it, nothing of it is copied (T-015).

**Done when:** each has a pair on two families, and docs/limits.md names them as tried.

**Out of scope:** mbed, esp-hal.
