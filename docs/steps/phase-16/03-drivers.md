# Phase 16 / 03 — Every Verino driver survives it

**Goal:** know which drivers report an error when their part is unplugged and work again when it is back.

**To do**
- A generated check for each I2C and SPI driver: read, unplug (an error, not an old or a made-up value), plug in (the driver's begin() again or by itself).
- Gaps are closed in verino-drivers; the ones with CRC also refuse a noisy answer.

**Done when:** docs/driver-faults.md has a line per driver without an open gap.

**Out of scope:** drivers of GPIO parts.
