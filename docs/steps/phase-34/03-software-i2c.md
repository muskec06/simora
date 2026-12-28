# Phase 34 / 03 — I2C by hand

**Goal:** a firmware that drives SDA and SCL as ordinary pins (SoftWire, U8g2 software I2C) reaches a part, as software SPI does since 31/05b.

**To do**
- `bus: i2c` with `pins: {sda, scl}`: start, stop, address, acknowledge and clock stretching from the pins' edges; QEMU and Renode. The ESP32-C5 and C6 stay out (a pin change reaches a part 2 to 7 us late).

**Done when:** a pair per engine with a library of others; the limits page says the fastest clock that worked.
