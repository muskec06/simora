# Phase 18 / 01 — A stuck I2C bus, in a scenario

**Goal:** a scenario leaves a part in the middle of a read, holding SDA low, as after a reset of the chip alone.

**To do**
- `fault: {<part>: stuck}` for I2C parts, in simora/faults.py and the bridge, so that one place serves every engine (T-004): the part holds SDA low
  until it has seen the clocks of the byte it was sending and a NACK or STOP (at most 9 pulses, UM10204 3.1.16).
- The engines: while SDA is held, a START does not get the bus (STM32: BUSY stays set; ESP32: arbitration lost or timeout) and the SDA pin
  reads 0 as a GPIO; SCL pulses made as a GPIO reach the part.
- A spike with a failing twin on Renode, QEMU and esp-emulator. An engine that cannot show it is written down in docs/limits.md.

**Done when:** a firmware without recovery stays without the bus, one that sends nine clocks gets it back, on at least Renode and one ESP32 engine.

**Out of scope:** Verino's own recovery (02), a short to ground that no clock ends.

**Split:** 01a STM32 (all eight families, Renode); 01b [the other boards](01b-other-boards.md).
