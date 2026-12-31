# Phase 39 / 03a — A missing SPI part is named (Renode)

Simora says when a firmware asks for an I2C address that nobody has. An SPI firmware whose part is not in the scenario reads 0xFF and Simora is silent.

**To do** (simora)
- SPI bytes that no part gets are noted per bus, with the pin that was low for them: "spi1: the firmware talks with PA4 low and no part is there".
- The same in the report's hints, in `simora init` (with a line for the scenario) and among the page's notes.

**Done when:** on one board of each Renode family `simora init` and the hint name the bus and the chip select of a firmware whose SPI part is missing, and do not once the part is there;
no scenario of the SPI spikes that passes gets the note.
**Out of scope:** QEMU and esp-emulator (03b); the clock mode of the missing part; SPI by hand without a part.
