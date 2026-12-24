# Phase 16 / 01 — A part that fails, in a scenario

**Goal:** a scenario unplugs a part, plugs it in again or disturbs its answers, and expects what the firmware does then.

**To do**
- Step `fault: {<part>: unplugged | noisy | none}` in the schema, the checker, the runner. I2C: an unplugged part does not acknowledge; SPI: MISO reads
  FFh. A part that is plugged in again has lost its power: its model starts from reset. Noisy: one inverted bit in every read.
- In simora/bridge.py, so that one place serves every engine (T-004).
- A spike with twins on QEMU, esp-emulator and Renode (one per I2C controller type).

**Done when:** the spike's pairs pass on the C3, C6, F411, G474, nRF52840 and RT1064; docs/limits.md says what is not covered.

**Out of scope:** a bus line held low, shorts, supply voltage; the workbench (02).
