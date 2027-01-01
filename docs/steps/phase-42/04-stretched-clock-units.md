# Phase 42 / 04 — A stretched clock on the chips' own I2C units

41/03 holds SCL only on buses that are driven by hand. On the units a part that stretches too long shows whether the driver has a time limit.

**To do** (simora, verino)
- `fault: stretching` on the I2C units of the STM32, ESP32, nRF52840 and M031: a transfer that does not go on until `none`, with the unit's own time-out where it has one.
- Verino's I2C bus against it on each of its boards; a driver that hangs is mended.

**Done when:** pairs on one board per engine and family, and Verino's firmware goes on on every board.
**Out of scope:** the short stretching of a healthy part (bus times), SMBus alerts.
