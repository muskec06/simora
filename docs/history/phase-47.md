# Phase 47 — Microchip SAMD21 (T-062): handoff notes

### phase-47/01 — done (e5e030a)
- What exists: platform `samd21:ATSAMD21G18A` (E, G and J packages): simora/samd21.py (`generate`, `part`, `signals`, `setup`), simora/engines/Samd21.cs (clocks, ports, EIC, NVMCTRL, sleep) with Samd21Sercom.cs (UART, SPI, I2C) and Samd21Timers.cs (WDT, RTC), one text through `model_file()`; spikes/samd21.
- Units are `sercom0` to `sercom5` in `board.uart`, `parts[].bus` and `services.*.uart`; pins PA0 to PB31. `self.own` in renode.py: a model that checks its pins and clocks itself (also Nuvoton's).
- Decision: Microchip's device headers stay out of the repository (their licence binds them to its chips); the model and the pin table come from the data sheet (Atmel-42181G).
- Not in it: TC and TCC (47/03). Renode's own atsamd21 platform is not used: no clocks, no pin multiplexer, no SPI or I2C.
- Next step will use: `SimoraSamSercom` (I2C and SPI are written, not run yet), `sys.Requests` (DMA triggers by number) for a DMAC.
- Run: `bash scripts/scenarios.sh samd21`

### phase-47/02 and 03 — done (ab8a09d)
- What exists: Samd21Signals.cs (`SimoraSamEvsys`, `SimoraSamDmac`, `SimoraSamAdc`, `SimoraSamDac`), `SimoraSamCounter` with `SimoraSamTc` and `SimoraSamTcc` in Samd21Timers.cs; spikes/samd21 `dma` and
  `signals`; the Zero in spikes/own-arduino, docs/drivers.md, checks/init_missing.py and pin_scan.py.
- Events: `sys.Happens(generator)`, `sys.Line(generator, up)`, `sys.Users[user]`; DMA: `sys.Requests[trigger]` (a line), `sys.Strike(trigger)` (a pulse); `sys.Lacks(unit, "text ...")` is told as it stands.
- Not in it: the analog comparator; W5500 as a network runs with Verino's driver in 47/06.
- Run: `bash scripts/scenarios.sh samd21`

### phase-47/04 — done (1090bfe)
- What exists: spikes/samd21 `last` with the scenarios `save`, `watchdog`, `sleep`, `supply` and their twins; currents of the SAM D21 (chipdata/currents.yaml); asking NVMCTRL for READY lets its time pass (`sys.Pass`).
- Mended for every Renode board: an ELF segment that begins with the file's own header loses it (`without_ram_zeros`), or a software reset took the header for the vector table; a CPU that jumps out of
  the memory ends the run at once with the address (`_lost`) instead of 120 s later.
- The SYSCTRL reset takes BOD33 back to the user row (level 7, 1.675 V), so a detector set higher by the firmware resets the chip once and does not hold it.
- Run: `bash scripts/scenarios.sh samd21`

## Steps of phase 47 — Microchip SAMD21 (T-062)

| Step | State | Commit |
| --- | --- | --- |
| [47/01-samd21-without-verino](../steps/phase-47/01-samd21-without-verino.md) | done | e5e030a |
| [47/02-samd21-buses](../steps/phase-47/02-samd21-buses.md) | done | ab8a09d |
| [47/03-samd21-signals](../steps/phase-47/03-samd21-signals.md) | done | ab8a09d |
| [47/04-samd21-flash-sleep](../steps/phase-47/04-samd21-flash-sleep.md) | done | 1090bfe |
| [47/05-verino-samd21](../steps/phase-47/05-verino-samd21.md) | done | d089e58 |
| [47/06-samd21-workbench-drivers](../steps/phase-47/06-samd21-workbench-drivers.md) | done | 72ee319 |
| [47/07-gate](../steps/phase-47/07-gate.md) | done | f2c5840 |
