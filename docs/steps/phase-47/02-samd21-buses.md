# Phase 47 / 02 — I2C and SPI

**Goal:** Arduino libraries read Simora's parts.

**To do**
- SERCOM as I2C host (bus states, smart mode, NACK, stretching, time of a transfer) and as SPI host (modes, rate, chip select by pin).
- DMAC with SERCOM. Unpowered or unclocked units (PM masks, GCLK channel off) do not answer, as on the STM32 (ClockGate.cs).
- spikes/own-arduino and part of spikes/libraries on the Zero.

**Done when:** BME280, SSD1306, W25Q32, 24LC256 and W5500 work through unchanged libraries, unplugged parts are noticed.

**Out of scope:** the chip's USB, I2S, touch (PTC), other SAMD21 packages, SAMD51; any comparison with a board.
