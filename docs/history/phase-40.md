# Phase 40: Exact times, cheaper restarts

| Step | State | Commit |
| --- | --- | --- |
| [40/01-cheap-restarts](../steps/phase-40/01-cheap-restarts.md) | done | cd6d8b8 |
| [40/02-uart-times](../steps/phase-40/02-uart-times.md) | done | 81bb4ac, c7fe313 |
| [40/03-firmware-sets-the-clock](../steps/phase-40/03-firmware-sets-the-clock.md) | done | ac54a1e, verino 9f66e82 |
| [40/04-c5-c6-buses](../steps/phase-40/04-c5-c6-buses.md) | done | fc0eacb, 1ba8141 |
| [40/05-gate](../steps/phase-40/05-gate.md) | done | aa3d087 |

## Handoff notes

### phase-40/03 — done (ac54a1e, verino 9f66e82 and 361da70)
- What exists: 209 STM32 scenarios of Verino and 10 boards of simora/appboards.py without `systick_hz` and `timer_hz`; the battery estimate takes the core's MHz from `stm32_clock()`.
- Found: four failing twins for Modbus had run with the 100 MHz of another board. Kept with a reason: F767, H743 (41/01), nRF52840.
- Checked: 222 Verino pairs here, Verino's CI, the jobs pins, page and saved.
- Open: about 700 scenario files under spikes/ still set them (41/02).

### phase-40/02 — done (81bb4ac, c7fe313)
- What exists: LineTimes.cs (Renode), simora/engines/lines.py and QEMU patch 0038, `line_times()` in simora/engines/espemu.py; `_read_uart()`, `_fine()`, `_pin_since` in simora/runner.py;
  the `-line` pairs of spikes/deadline. A found line carries `t`, and the next step's window begins there.
- Measured: at 1000 lines a second 5 % on Renode, nothing on QEMU, 0.08 s for each virtual second on the C6.
- Found: 11 pairs failed in the first full run: 8 by a fault of the runner (a signal was measured from the wrong moment), 3 had windows that only the slice made long enough.
- Open: to 1 ms on the C5 and C6, exact on the other engines.

### phase-40/01 — done (cd6d8b8)
- What exists: `HOPELESS` in simora/runner.py (a step ends after 200 restarts within it), `vectors_in_flash()` in simora/engines/renode.py (the reset macro without the ELF), `Count()` in
  simora/engines/Dwt.cs, spikes/cycle-counter, scenarios in spikes/restart.
- Measured: a start 50 to 40 ms (BlackPill), 113 to 97 (nRF52840); the aim of a third was not reached, the rest is the firmware's waiting. A read of CYCCNT 13 to 1.8 us.
- Checked: 415 pairs on Actions, and the jobs scan, missing, init own, stress.
- Next step will use: `_read_uart()` in simora/runner.py, `_copy_uart()` in simora/engines/espemu.py, `CreateFileBackend` in simora/engines/renode.py (40/02).
- Run: `python3 -m simora run spikes/restart/sim/scenario-blackpill_f411ce-fail.yaml`

### phase-40/04 — done (fc0eacb, 1ba8141)
- What exists: `_ask_free()` and `_by_gpio` in simora/engines/espemu.py (free pins are claimed once every part's select was driven as a GPIO), the unit's own select from the pin matrix in `spi_nobody()`,
  `board_pins()` in simora/runutil.py, cases `spi-idf-*` and `two-*` in checks/init_missing.py.
- Checked: own-idf without its flash and a bus with one of two parts, on both chips; 23 passing SPI scenarios of both chips get no note.
- Open: a part whose select the unit drives itself keeps the other pins of its bus unheard.
- Run: `python3 checks/init_missing.py two-c6 spi-idf-c5`

### phase-40/05 — done (aa3d087)
- What exists: version 0.8.0, phase report, the steps of phase 41; full Actions run 53046504749 (1168 pairs; 32 of 33 jobs, the last one, missing, green in 53060458730).
- Next step will use: ClockTree.cs (`Speed()`), simora/stm32gen.py, the platform files of the H743 and F767 (41/01).
- Run: `python3 -m simora run spikes/power-time/sim/scenario-nucleo_h743zi.yaml`
