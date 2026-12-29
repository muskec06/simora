# Phase 34 — Nuvoton M031 in depth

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
