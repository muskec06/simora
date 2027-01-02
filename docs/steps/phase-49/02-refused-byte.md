# Phase 49 / 02 — A part that refuses a byte in the middle of a write, on every unit

**Goal:** a driver's error path for a NACK inside a transfer runs on the nRF52840, the M031/M032 and the i.MX RT too.

**To do**
- Today only an address is refused there: the units' models (NrfTwim.cs, the M031's I2C and USCI, the LPI2C) stop at a refused data byte with their own flag.
- One scenario and its twin for each unit.

**Done when:** docs/limits.md has no board of Renode left in its line on refused data bytes.

**Out of scope:** the QEMU boards' behaviour, which is there.
