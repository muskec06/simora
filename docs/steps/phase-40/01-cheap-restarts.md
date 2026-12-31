# Phase 40 / 01 — A restart that costs less on Renode

An app that starts the chip again at once (spikes/restart, `_now`) costs about 50 ms of computer time for each start on the BlackPill: 0.45 virtual seconds took 40 s (39/04).
A scenario of 15 s with such an app is out of reach, and that is the very app that a newcomer without the sensor has.

**To do** (simora)
- Measure first where the 50 ms go: `sysbus LoadELF` in the machine's reset macro, the reset of the peripherals, the log.
- If it is the ELF: load it again only where the flash is not what it was, or keep the image in memory. What the firmware wrote to the flash stays, vectors and pins as now.

**Done when:** a start costs at most a third of today, spikes/restart, cold-start, power-cut and the watchdog scenarios are ok with their twins, on STM32, nRF52840, i.MX RT and M032.
**Out of scope:** the time that Renode's UARTs take (none).
