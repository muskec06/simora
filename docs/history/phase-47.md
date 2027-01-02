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
