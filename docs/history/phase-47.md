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

## Handoff notes

### phase-47/06 — done (72ee319)
- What exists: board `zero` on the page (appboards.py, template zero.cpp, all examples but CAN), `pin_id(pin, board_id)`, `unit()` for `sercom<n>` services; env `zero` with twins in 38 spikes; own page and `pio run -t simulate` on an
  Arduino sketch of the Zero. verino-drivers d579e00: 46 of 47 drivers on the Zero with their twins (`sam` in driver_evidence.py), none open; Verino 62d6d66.
- Found by the matrices: PWM channels were given by the order of begin() (Verino moves pins now); `fault: stuck` never let go; a TM1637 was not seen; the stack of `main` was measured from the RAM's end; the core ran too
  fast for loops that count (samd21.MIPS_PER_MHZ = 2/3, checked by spikes/cpu-clock).
- The tables docs/features.md, pins.md and parts.md come from the gate's full run.
- Run: `python3 checks/task_matrix.py --boards zero`

### phase-47/05 — done (d089e58)
- What exists: Verino ce849c0: src/backends/samd21.cpp, chipdata/microchip, tools/pins_samd21.py, chipdata/boards/zero.yaml, change note 0044; fifteen examples and tests/dac_zero with env `zero` and twins.
- In the model: DMAC ACTIVE and the write-back only when a channel loses the unit, a ninth write to a flash row and a wrong event path are told, `expect: {dac: {pin: PA2}}` (`read_dac` in renode.py).
- Sizes: `timer` 9.6 KB, `weather` 15.0, `rtos` 17.6 KB flash and 9.9 KB RAM. NuMicro shares the time base now (systick48.h); its 30 scenarios ran again.
- Next step will use: board `zero`, buses `sercom3` (I2C, PA22 PA23), `sercom4` (SPI, PB11 PB10 PA12), UART `sercom0` (PA10 PA11), LED PA17; PinId = port * 32 + pin.
- Run: `bash scripts/scenarios.sh` with an example's name

### phase-47/07 — done (f2c5840)
- What exists: version 0.14.0 for phases 46 and 47; docs/features.md, pins.md and parts.md with the Zero; docs/reports/2027-01-02-phase-47-phase-end.md.
- Judged: full run 53261830918 (28e67b7); its red jobs were mended and ran again: a twin's step number, SPI bytes without a part on the SAM D21 (SpiNobody.cs).
- Open: the task `shift-digit` on the ESP32-C5 failed once on Actions, never in 64 local runs; the job's log now prints the reason.
- Next step will use: checks/driver_evidence.py (families), spikes of the drivers.
