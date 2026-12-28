# Phase 34 / 03 — Sleep and waking

**Goal:** a firmware that sleeps wakes by what it set up, and only by that.

**To do:** power-down (CLK_PWRCTL.PDEN, SLEEPDEEP): clocks stop, HIRC off, wake by GPIO, WDT, timer on LIRC or LXT, UART (CTS, data), I2C address; the wake flags; the time awake
in the report (simora's power time). The current is a data sheet floor, never a measurement.

**Done when:** Nuvoton's wake samples for those sources; a twin whose wake source has no clock in power-down sleeps for ever, and the failure says so.
