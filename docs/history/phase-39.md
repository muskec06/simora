# Phase 39: Closer to the chip and to own projects

| Step | State | Commit |
| --- | --- | --- |
| [39/01-speed-follows-clock](../steps/phase-39/01-speed-follows-clock.md) | done | f51009e |
| [39/02-software-i2c-page](../steps/phase-39/02-software-i2c-page.md) | done | 1019f0f |
| 39/03 missing SPI part: [03a Renode](../steps/phase-39/03a-missing-spi-part-renode.md), [03b ESP32](../steps/phase-39/03b-missing-spi-part-esp.md) | done | 4b82b5f, d3c457b |
| [39/04-pin-scan](../steps/phase-39/04-pin-scan.md) | done | dd5a435 |
| [39/05-exact-windows](../steps/phase-39/05-exact-windows.md) | done | 3a5831a |
| [39/06-gate](../steps/phase-39/06-gate.md) | done | 3a5831a |

## Handoff notes (39/05 and 39/06: docs/STATUS.md until they move here)

### phase-39/04 — done (dd5a435)
- What exists: `Scan._between_starts()`, `Scan.add()` and `restarts(run)` in simora/pinscan.py, `registers_of()` in simora/engines/espemu.py, spikes/restart (six boards, restart at once or after 300 ms),
  `again()` in checks/pin_scan.py, the job "scan" on Actions.
- Checked: 26 firmwares here, `simora init` on spikes/restart (C6, BlackPill): bus, pins and the line for the missing part are right.
- Run: `python3 checks/pin_scan.py esp32c6_now blackpill_f411ce_now`
- Open: each restart costs Renode 50 ms of computer time (the ELF is loaded again), so a scenario of 15 s with an app that restarts at once is slow.

### phase-39/03 (03a, 03b) — done (4b82b5f, d3c457b)
- What exists: `spi_nobody()` of the three engines (simora/engines/SpiNobody.cs, QEMU patch 0037, `_spi_unowned()` in espemu.py) -> {bus: (bytes, {pin: (bytes, falls)})}; `spi_notes()` and `missing_select()` in
  simora/runexpect.py; `missing(asked, elf, sent)` in simora/init.py; the same note in the page.
- Checked: `spi-*` cases on 5 Renode and 5 ESP32 boards: bus and chip select named without the part, not with it; own-idf, whose SPI unit drives the select, too. A slept live session still tells it.
- Open: on the C5 and C6 a bus with parts is not heard, and a select driven by the unit is not named.

### phase-39/02 — done (1019f0f)
- What exists: `hand_i2c(pins, buses)` in simora/pinscan.py (also used by `simora init`), `HAND_I2C` in simora/appparts.py, `ownBus()` in simora/web/page/js/bench.js, `by_hand()` in checks/own_page.py.
- An I2C part of an own project has a bus list: the chip's units, "By hand" on the two proposed pins in both orders, "By hand" on pins of choice. Not on the C5 and C6.
- Checked: spikes/i2c-hand in the page on BlackPill (Renode) and ESP32-C3 (QEMU): the sensor's 500 mg are read; with SDA and SCL exchanged nobody answers.
- Run: `python3 checks/own_page.py --chrome /opt/pw-browsers/chromium blackpill_f411ce`
- Open: the "Holds bus" fault is not offered on such a bus.

### phase-39/01 — done (f51009e)
- What exists: `Follow` and `Clock` in simora/engines/PowerTime.cs, `Speed()` in ClockTree.cs and Numicro.cs, `DMIPS_PER_MHZ` in simora/stm32gen.py and numicro.py, spikes/cpu-clock (five boards).
- Measured: 200 ms of work at the full clock and 200 ms at half of it, to the millisecond. `board.mips` had no effect on STM32 and nRF52840 since phase 33, it has now.
- Checked: full Actions run 52939711806: 1148 of 1155 pairs ok, 30 of 32 jobs. The 7 were too tight: timer wanted the first second to the millisecond, vibration a mean without its noise. Mended (verino e4b7797), 19 pairs ok here.
- Open: Verino's STM32 scenarios still fix `systick_hz`, so SysTick is too fast until the PLL runs; without the key the units follow the firmware.
