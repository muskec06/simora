# Phase 22 / 03 — SPI clock mode

**Goal:** a driver that sets the wrong clock polarity or phase fails here, as on a board.

**To do**
- `spi: {modes: [0, 3]}` in the models from the datasheets; the engines tell the mode of each transfer (QEMU, Renode, esp-emulator).
- A transfer in a mode the part does not take gets shifted data, and the report says why (as the chip-setup checks do, T-029).

**Done when:** one driver with its mode changed fails on every family; all spikes pass unchanged.

**Out of scope:** clock speed limits (they exist), 3-wire SPI.
