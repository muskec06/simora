# Phase 47 / 04 — Flash, watchdog, sleep

**Goal:** settings last over a power cut, the watchdog bites, sleep ends in time.

**To do**
- NVMCTRL rows and pages with their times and wear; WDT; STANDBY and IDLE woken by RTC and EIC; reset causes (PM RCAUSE); brown-out.
- Currents from the data sheet in simora/chipdata/currents.yaml.

**Done when:** power-cut, flash-wear, watchdog and sleep spikes pass on the Zero.

**Out of scope:** the chip's USB, I2S, touch (PTC), other SAMD21 packages, SAMD51; any comparison with a board.
