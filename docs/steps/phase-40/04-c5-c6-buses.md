# Phase 40 / 04 — The C5 and C6 catch up on missing SPI parts

On esp-emulator a missing SPI part is told only on a bus without any part, and a chip select that the SPI unit drives itself (ESP-IDF) is not named (39/03b).

**To do** (simora)
- Claims for the free pins on a bus with parts as well, without confusing `_spi()`, which takes "no known select is low" for the unit's own chip select.
- Look whether the emulator tells the unit's own select; if not, read its pad from the GPIO matrix (simora/pinscan.py does).

**Done when:** own-idf without its flash names the select on both chips, own-arduino with one of two parts names the other, and no passing SPI scenario gets a false note.
