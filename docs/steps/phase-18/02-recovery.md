# Phase 18 / 02 — Verino frees the bus

**Goal:** an app with vr::I2c works again after a stuck bus, without a power cycle and without code of its own.

**To do**
- vr::I2c, every backend: before begin() and after a timeout look at SDA; when it is low, up to nine clocks on SCL and a STOP, then the transfer
  once more. A line that stays low is an error with its own log line.
- Change note, native test, the spike of 01 with the pair turned around.

**Done when:** the spike passes on every engine of 01 with the plain Verino app.

**Out of scope:** SMBus timeouts, a bus with several masters.

**Split:** 02a stand-alone STM32 (docs/changes/0031 in Verino); 02b the other backends, after 01b.
