# Phase 10 / 02 — Every bus unit on every board

**Goal:** the same for I2C, SPI and UART: each unit on each pin pair that Verino's solver gives.

**To do**
- `checks/pin_matrix.py --roles i2c,spi,uart`: one register part (BME280, MCP3008) or an echo on every unit and pin set.
- Fix what fails or write it down in docs/limits.md, and let the workbench refuse it with the reason.

**Done when:** as in 01, for the bus rows of the table.

**Out of scope:** clock speeds above what the parts take; DMA (Verino's own examples check it).
