# Phase 43 / 03a — A part that holds SCL inside a transfer

42/04 holds a line between two transfers. A part that needs time for its answer, or hangs, does it after its address or a byte: the unit is then the owner of the bus.

**To do** (simora, verino)
- `fault: {rh: {mode: stretching, after_bytes: 2, for: 3ms}}` on the I2C units of Renode's boards: the unit waits and goes on, or waits without an end.
- Verino on each board against both; a driver that hangs is mended.

**Done when:** pairs on one board per backend.
