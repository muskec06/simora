# Phase 51 / 01c — SPI, GPT2 and the clock of the i.MX RT with NXP's drivers

**Goal:** the three units that NXP's drivers could not use (found in 01b) work.

**To do**
- SPI: fsl_lpspi drives the chip select itself (PCS0 to PCS3); Renode's LPSPI passes no level to the part, which listens to the pad as a GPIO only ("nothing was sent to flash"), and the transfer by interrupt ends
  without data. A unit of Simora's own (FIFO of 16, TCR with PCS and CONT, FSR, interrupts, the requests that 02 needs, the byte's time).
- GPT2 is not there (only GPT1 in Renode's platform); both count PERCLK or the crystal: NXP's driver, 50 ms against SysTick.
- SNVS: the clock of the low-power domain (fsl_snvs_lp: set, run three seconds over 28 February of a leap year); the firmware hangs there now.
- The three calls are in spikes/nxp-sdk/units.c (`spi`, `gpt`, `srtc`); scenarios: `spi 0: ef 40 16`, `spi irq 0 1: ef 40 16`, `gpt 50 ms, count 50`, `srtc 0: 2028-02-29 00:00:00 or 01`.

**Done when:** the three have a pair each, and the board's other SPI scenarios still pass.

**Out of scope:** SPI as a slave, tamper pins, the key store.
