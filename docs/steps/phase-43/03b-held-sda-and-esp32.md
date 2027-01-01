# Phase 43 / 03b — The same on the ESP32 family, and SDA held inside a transfer

**To do** (simora, verino)
- `stretching` with `after_bytes` and `for` on the units of the ESP32, S3 and C3 (QEMU patch).
- `stuck` (SDA low) on those units: the bus reads busy or arbitration is lost, and ESP-IDF sends nine clocks to free it.
- Verino against both; a driver that hangs is mended.

**Done when:** pairs on the ESP32 and the C3.
