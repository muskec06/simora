# Phase 39 / 03b — A missing SPI part is named (ESP32 family)

03a gave Renode `spi_nobody()`: {bus: (bytes that no part got, {pin: (bytes while it was low, times it fell for them)})}; `spi_notes()` in simora/runexpect.py makes the words.

**To do** (simora)
- QEMU: `spi_nobody()` from a patch in the way of 0034 (hw/ssi, with the GPIO model's levels); the chip select may be the controller's own, routed by the GPIO matrix. New hash in QEMU_PACK.
- esp-emulator: find out whether it hands over transfers of a host without a claimed part (`_spi()` in simora/engines/espemu.py; the message has the level of every pin); if not, say so in docs/limits.md.
- `spi-*` cases for an ESP32, S3, C3, C5 and C6 in checks/init_missing.py.

**Done when:** as 03a, on QEMU and, if it can be known there, on esp-emulator; a full run of the ESP scenarios with SPI stays green.
