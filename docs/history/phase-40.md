# Phase 40: Exact times, cheaper restarts

| Step | State | Commit |
| --- | --- | --- |
| [40/01-cheap-restarts](../steps/phase-40/01-cheap-restarts.md) | done | cd6d8b8 |
| [40/02-uart-times](../steps/phase-40/02-uart-times.md) | done | 81bb4ac, c7fe313 |
| [40/03-firmware-sets-the-clock](../steps/phase-40/03-firmware-sets-the-clock.md) | done | ac54a1e, verino 9f66e82 |
| [40/04-c5-c6-buses](../steps/phase-40/04-c5-c6-buses.md) | done | fc0eacb, 1ba8141 |
| [40/05-gate](../steps/phase-40/05-gate.md) | done | aa3d087 |

## Handoff notes (40/04 and 40/05: docs/STATUS.md until they move here)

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
