# Phase 23 / 02 — SPI clock rate

**Goal:** firmware that clocks a part faster than its data sheet allows fails here.

**To do**
- The engines tell the rate with the mode ("M <mode> <Hz>"): QEMU from SPI_CLOCK_REG, STM32 from the divider and the APB prescaler, nRF52840 from FREQUENCY.
- Above `bus.spi.max_hz` of the model (2 % tolerance) every bit is late, as with a wrong mode; hint, report (`spi_clock`), workbench note.

**Done when:** spikes/spi-mode has a rate pair on every board that tells its rate, and no driver of Verino breaks a limit.

**Out of scope:** i.MX RT1064 and esp-emulator (they do not tell the rate), displays (usually run faster than their data sheet).
