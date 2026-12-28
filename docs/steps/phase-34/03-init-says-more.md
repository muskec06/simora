# Phase 34 / 03 — `simora init` says what stopped the firmware

**Goal:** the first run already points at the missing part.

**To do**
- A firmware that aborts, restarts or hangs after its first line: `init` says so with the line (32/04: ESP_ERR_INVALID_RESPONSE was not mentioned).
- The I2C addresses that the firmware asked and nobody answered, in the comment that `init` writes and in a run's hint: QEMU, Renode, esp-emulator as far as each can tell.

**Done when:** three projects without their sensor name the bus and the address to add; a twin for each.
