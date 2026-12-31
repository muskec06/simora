# Phase 39 / 03 — A missing SPI part is named

Simora says when a firmware asks for an I2C address that nobody has. An SPI firmware whose part is not in the scenario reads 0xFF and Simora is silent.

**To do** (simora)
- Transfers with a chip select low that no part owns, and transfers with none low, are noted per bus and pin: "PA4 went low for 37 transfers on spi1, no part is there".
- The same words in the report's hints, in `simora init` and in the page.

**Done when:** a pair on one board of each engine that has SPI by registers (QEMU, esp-emulator, Renode) has the note without the part and not with it; no other scenario of a full run gets the note wrongly.
