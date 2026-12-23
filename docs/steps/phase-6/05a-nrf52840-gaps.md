# Phase 6 / 05a — nRF52840: gaps measured

**Goal:** know the cost before a Verino backend is started.

**To do:** I2C and SPI with Simora's models on Renode (interrupt and DMA variants), GPIO interrupts, sleep; list the gaps.

**Done when:** a gap list with sizes.

**Result:** docs/nrf52840.md; spikes/nrf52840 (register-level probe, scenario and failing twin); pin names P0.13 and the
platform file (no download, bus names i2c0, i2c1, SPIM2 with DMA) in the runner.
