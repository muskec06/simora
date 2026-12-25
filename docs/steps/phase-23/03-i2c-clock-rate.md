# Phase 23 / 03 — I2C clock rate

**Goal:** the same for I2C: a 100 kHz part on a 400 kHz bus fails here.

**To do**
- `bus.i2c.max_hz` in the models from the data sheets (PCF8574, LCD backpack, SCD4x: 100 kHz; most others 400 kHz or 1 MHz).
- The engines tell the rate: QEMU from SCL_LOW/HIGH_PERIOD, STM32 from CCR or TIMINGR with the APB clock, nRF52840 from FREQUENCY.
- A part clocked too fast does not acknowledge; one slow part sets the limit for its whole bus: the hint names it.

**Done when:** a pair on every family; the workbench sets the bus to what its slowest part takes, or says so.

**Out of scope:** clock stretching (I2cHold.cs), rise times and pull-up values.
