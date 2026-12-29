# Phase 34 — Nuvoton M031 in depth

### phase-34/07b — done (30441f0)
- What exists: `SimoraNumicroUsci` as an I2C master (FUNMODE 4: PTRG, STA, STO, AA; flags, interrupts, time-out TOCNT, held bus); numicro.py `on_i2c(part)`: on a USCI a part with `address` is on I2C, one with `cs` on SPI.
- spikes/nuvoton/bus.c with -DUSCI: both units as I2C, four twins, a held bus freed by hand; Nuvoton's USCI_I2C_EEPROM, _Master, _SingleByte_Master, _MultiBytes_Master: four pairs. Run: `bash scripts/scenarios.sh nuvoton`
- Corrected: USCI_PROTCTL's reset value is SPI's only in SPI (0 as UART and I2C); before, a UART had waking by data on.
- Next step will use: 34/08 closes the phase (0.2.0, CHANGELOG, report, phase 35's step files).
- Open: I2C slave, monitor, waking by address; SPI slave and half duplex on the USCI.

### phase-34/07a — done (041b052)
- What exists: Numicro.cs `SimoraNumicroUsci`: FUNMODE chooses UART (4 to 16 bits, parity, flow, RS-485 direction, auto-baud, waking, breaks) or SPI master (4 to 16 bits, own select); PDMA requests 10 to 13; `SimoraNumicroFrame` and `ISimoraNumicroLine` join it with the UARTs.
- Scenario: `usci0`, `usci1` as `board.uart`, as an SPI part's bus, in `uart_wires`, `send: {line}` and as a service's `uart` (GPS tried; no `de`).
- spikes/nuvoton/usci.c with seven twins; nine pairs with Nuvoton's samples. Run: `bash scripts/scenarios.sh nuvoton`
- Open: SPI slave and half duplex on the USCI; what nRTS does without its automatic bits is not in the manual (docs/limits.md).

### phase-34/06 — done (af6b45d)
- What exists: `SimoraNumicroPdma` (basic, lists, single, burst, priority, time-out, abort, alignment); requests of UART, SPI, QSPI, ADC (ADPDMA), PWM capture (PDMACAP), timers; notes that name the unit without a channel, a channel without its unit's enable bit, a burst channel on a unit.
- spikes/nuvoton/dma.c: telegrams by time-out and four ADC channels in a ring, five twins; nine samples of the package. Run: `bash scripts/scenarios.sh nuvoton`
- Corrected: FMC checksum is zlib's CRC-32 (inverted at the end); the auto-baud question is settled by figure 6.13-3 (docs/limits.md).
- Next step will use: `sys.Requests[10..13]` for USCI0/1; `sys.Add(bit, reset)`, `sys.Clocked`, `SimoraNumicroUart` and `SimoraNumicroSpi` as patterns.
- Open: PDMA with I2C (I2C_CTL1).

### phase-34/05 — done (0e072b8)
- What exists: `SimoraNumicroTimer` counts events (TMx), captures and resets at edges (TMx_EXT, LIRC), inter-timer trigger; `SimoraNumicroPwm` captures (CAPINEN, CAPCTL with reload, CAPIF, overrun).
- Waves.cs and `drive: {PB5: {hz, duty, pulses}}` on every Renode board (tried on M031, STM32F411, nRF52840: spikes/wave); board `pin_wires: [[PB5, PB4]]` (M031/M032).
- spikes/nuvoton/measure.c on the M031FB0AE: flow, pulse, fan, lirc; Nuvoton's TIMER_CaptureCounter, _EventCounter, _InterTimerTriggerMode, PWM_Capture, BPWM_Capture: nine pairs. Run: `bash scripts/scenarios.sh nuvoton wave`
- Auto-baud (34/04): the manual's figure 6.13-3 says BRD = m / 2^n, so 57485 for 57600 is right by the manual; from 490 kbaud on a failure says how to correct it (docs/limits.md).
- Next step will use: PDMA requests of the timers (CTL bit 8), of PWM capture (0x23C), UART (INTEN 14, 15), SPI, ADC in Numicro.cs; these places say "not modelled" today.
- Open: de-bounce of the timer pins, ACMP capture, brake.

### phase-34/04 — done (5669e89)
- What exists: `SimoraNumicroUart`: RS-485 (AUD with DLY, NMM, AAD, address wake), flow control, auto-baud, one wire with bit error, parity and framing by sampling (`Put`, `Join`, `Transceiver`).
- Scenario: `send: {line: {uart, bytes, baud, ninth}}`, board `uart_wires: [[1, 2]]`, `services.modbus.de: PA0` (check.py: M031/M032 only). A failure says "DE went low before the last byte was out".
- spikes/nuvoton/modbus.c, multidrop.c: three pairs; Nuvoton's UART_RS485, UART_AutoBaudRate, UART_AutoFlow, UART_SingleWire: four pairs. Run: `bash scripts/scenarios.sh nuvoton`
- Next step will use: `sys.PinChanged` (now also for a pin's first level), `sys.Level(port, pin)`, `sys.Sync()` (the machine's time inside a block), TIMER and PWM units in Numicro.cs.
- Open: LIN, IrDA, UART with PDMA (34/06); `de` on the STM32 and ESP32 boards.

### phase-34/03 — done (e9be021)
- What exists: `SimoraNumicroSys` power-down (`Down`, `Waiting`, `Wake()`, `Holds(unit, flag)`, `PinChanged`, PWRWU_INT); wake flags of timers, watchdog, UART (nCTS, data with DWKCOMP, threshold, pause), GPIO
  with LIRC de-bounce; `power_time` and `battery` for m031/m032 (currents.yaml); runexpect.py `SETUP_NOTES`, `setup_note()`.
- A failure says why a chip does not sleep or wake: clock that stops, WKEN, a flag not cleared, PDEN or SLEEPDEEP missing, a byte lost.
- spikes/nuvoton/sleep.c: five pairs; Nuvoton's GPIO_PowerDown and UART_Wakeup (nCTS): two pairs. Run: `bash scripts/scenarios.sh nuvoton`
- Next step will use: `SimoraNumicroUart` (`Waker`, `Hear()`), RS-485 address wake is still to come there; UART on LIRC (CLKSEL 5) works.
- Open: waking by I2C address, brown-out, RTC, ACMP (docs/limits.md).

### phase-34/02 — done (6911024)
- What exists: Numicro.cs `SimoraNumicroFmc` (read, erase, program, multi-word, checksum, all-one, DFBA; 20 ms a page and 60 us a word with the CPU still), `SimoraNumicroCrc`, `SimoraNumicroHdiv`,
  `sys.AhbClocked(unit, bit)`, `AhbReset`; numicro.py `part()` has page, ldrom, sprom, pdid; flash wear by 20,000 cycles.
- A failure says "APUEN is not set, so the flash refused (ISPFF)" or "programmed over a word that was not erased (0x3C08)", also when it was before a power cut (runner.py `cut_notes`).
- spikes/nuvoton/store.c on the 2 KB part: four pairs; Nuvoton's FMC_RW, FMC_CRC32, FMC_MultiWordProgram, CRC_CCITT, HDIV: five pairs. `simora stress` found the stack running into newlib's stdout buffer.
- Next step will use: `SimoraNumicroSys` (CLK_PWRCTL is still "not modelled"), the CPU stall of `SimoraNumicroFmc.Busy`. Run: `bash scripts/scenarios.sh nuvoton`
- Open: start from LDROM, vector remap, bank model, SPROM security (docs/limits.md).

### phase-34/01 — done (d2c8ffd)
- What exists: chipdata/numicro/parts.json (38 parts, units and pins), simora/numicro.py (`part`, `parts`, `lacks`, `--import-parts`), Numicro.cs `SimoraNumicroMissing(part)`:
  what is written is lost, the failure says "bpwm0: the M032SE3AE has no such unit"; check.py `_numicro` asks for pins and buses.
- PlatformIO boards generic_m031sd2ae, -fc1ae, -eb0ae, -fb0ae: the four that a Turkish distributor has most of (by a search engine's copies of its pages, undated).
- Run: `bash scripts/scenarios.sh nuvoton`. Our own QSPI and BPWM scenarios had been green on a chip without these units.

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [34/01-m031-parts](../steps/phase-34/01-m031-parts.md) | done | d2c8ffd |
| [34/02-m031-flash](../steps/phase-34/02-m031-flash.md) | done | 6911024 |
| [34/03-m031-sleep](../steps/phase-34/03-m031-sleep.md) | done | e9be021 |
| [34/04-m031-uart-modes](../steps/phase-34/04-m031-uart-modes.md) | done | 5669e89 |
| [34/05-m031-capture](../steps/phase-34/05-m031-capture.md) | done | 0e072b8 |
| [34/06-m031-pdma](../steps/phase-34/06-m031-pdma.md) | done | af6b45d |
| [34/07a-m031-usci](../steps/phase-34/07-m031-usci.md) UART and SPI master | done | 041b052 |
| [34/07b-m031-usci-i2c](../steps/phase-34/07-m031-usci.md) I2C master | done | 30441f0 |
| [34/08-gate](../steps/phase-34/08-gate.md) | done | 1c525e0, ac307f4 |

### phase-34/08 — done (1c525e0, ac307f4)
- What exists: version 0.2.0 with its CHANGELOG entry; docs/reports/2026-12-29-phase-34-phase-end.md; phase 35's step files (written with the plan).
- Full run 52481088647: 1068 pairs, none failed. Its one red job was a stale check: checks/own_page.py `CHIPS` now knows the M032's battery estimate (run 52483905011 green).
- Lesson: a chip that gets currents in battery.py needs its line in `CHIPS` in the same step.
- verino-drivers' CI had been red since 2026-12-25 (pins of the sx1262 example), unseen: after a push there, look at its CI too. Corrected in 0072a82.
- Next step will use: the MPU-6050 model and its scenarios (`python3 scripts/map.py`), docs/steps/phase-35/01-imu-family.md.
- Run: `bash scripts/check.sh`
