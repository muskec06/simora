# Phase 17 / 03c — A driver whose part comes late

**Goal:** every driver works by itself when its part was missing at power-up, and the drivers' examples no longer stop.

**To do**
- spikes/driver-faults: a second pair with every part missing at power-up; a column in docs/driver-faults.md.
- verino-drivers: port expanders and the PCA9685 keep what the application asked for and write it when the chip is back.
- The examples of verino-drivers log a missing part and go on.

**Done when:** no driver needs begin() again, and the page is written from that run.

**Out of scope:** a display on SPI (no line back), the modem.
