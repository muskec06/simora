# Phase 23 — How fast: CPU speed and bus clocks

## Handoff notes

### phase-23/01, 02 and 03 — done (eea9458)
- 01: `cpu_mips` (simora/stm32gen.py), `board: {mips: n}`: STM32C0 45, G0 60, F103 90, nRF52840 80, the rest 100; measured with a counted loop.
- 02: engines tell the SPI rate ("M <mode> <Hz>", QEMU patch 0019, `spi_rate`), models have `max_hz`; too fast: every bit late. spikes/spi-mode `*-rate`.
- 03: the I2C rate goes with the address ("S <Hz>", patch 0020, `i2c_rate`); too fast: no acknowledge. spikes/i2c-clock on 11 boards.
- `Run.clock_notes()`: hint, workbench events (`note`), the assistant's `clock_notes`; report `spi_clock`, `i2c_clock`.
- Verino b2f6369 `vr::I2c::limit` (0033); verino-drivers f212af4: PCF8574, LCD and SCD4x at 100 kHz. Run: `bash scripts/scenarios.sh i2c-clock spi-mode`
