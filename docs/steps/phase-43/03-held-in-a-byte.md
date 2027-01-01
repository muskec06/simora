# Phase 43 / 03 — A part that stops in the middle of a transfer

42/04 holds a line between two transfers. A part that hangs does it after its address or a byte: the unit is then the owner of the bus, and drivers take another way out.

**To do** (simora, verino)
- `stretching` and `stuck` begin at the next byte of the part when the scenario asks for it, on the units of Renode's boards and of the ESP32, S3 and C3.
- `stuck` (SDA low) on the ESP32, S3 and C3's own units: arbitration lost, and the clocks that ESP-IDF sends.
- Verino on each board against both; a driver that hangs is mended.

**Done when:** pairs on one board per backend.
