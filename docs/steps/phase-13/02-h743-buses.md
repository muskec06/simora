# Phase 13 / 02 — STM32H743: I2C, SPI, DMA

**Goal:** the strict bus spikes pass on the H743.

**To do**
- I2C v2 with Simora's strict master; the SPI v2 unit (its own register map: CFG1, CFG2, TSIZE, TXDR) with strict modes and chip setup checks.
- DMA through DMAMUX; Verino keeps DMA buffers out of the DTCM and handles the data cache.
- i2c-env, spi-thermo, one-wire and net_mqtt over a W5500, each with its twin; chip-setup mistakes fail.

**Done when:** the pairs pass and fail as they must, chip-setup included.

**Out of scope:** QUADSPI, Ethernet MAC, SDMMC.
