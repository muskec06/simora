# Phase 41: The clocks of every board, and what wakes or holds it

| Step | State | Commit |
| --- | --- | --- |
| [41/01-h743-f767-clocks](../steps/phase-41/01-h743-f767-clocks.md) | done | 7ac4717, verino 9057a8e |
| [41/02-spikes-without-fixed-clocks](../steps/phase-41/02-spikes-without-fixed-clocks.md) | done | 9747a9b |
| [41/03-software-i2c-faults](../steps/phase-41/03-software-i2c-faults.md) | done | 722b587 |
| [41/04-m031-waking](../steps/phase-41/04-m031-waking.md) | done | 737dfe5, 54a6385 |
| [41/05-gate](../steps/phase-41/05-gate.md) | done | 79910b8 |

## Handoff notes

### phase-41/05 — done (79910b8)
- What exists: version 0.9.0, phase report, the steps of phase 42; full Actions run 53066207417 (1184 pairs; the job with two misnamed twins green in 53080049444), tests/test_twins.py.
- Next step will use: `supply()` in simora/engines/renode.py, the step `supply` in simora/runner.py and check.py, `Supply()` in Numicro.cs as the pattern (42/01).
- Run: `python3 -m simora run spikes/nuvoton/sim/scenario-bod-wake.yaml`

### phase-41/04 — done (737dfe5)
- What exists: `SimoraNumicroRtc`, `Supply()` with brown-out detector and low voltage reset in simora/engines/Numicro.cs, the ADC's band gap, the step `supply: 2.4`; in spikes/nuvoton cell.c, clock.c and fourteen scenarios.
- Nuvoton's RTC_Alarm_Wakeup, RTC_Time_Display and SYS_BODWakeup run unchanged; the alarms come at 5.0 and 15.0 s.
- Found on the way: an ADC opened before ADC_POWER_ON waits a second for its calibration; the failure says so now ("ADEN").
- Run: `python3 -m simora run spikes/nuvoton/sim/scenario-cell.yaml`
- Open: the workbench has no control for the supply; waking by the comparators.

### phase-41/03 — done (722b587)
- What exists: QEMU patch 0039, `HoldI2c()` in PinParts.cs, `hold_wires()` in both engines, the fault `stretching`, `holds()` in simora/faults.py, `simora stress` and the page's buttons on buses driven by hand; spikes/i2c-hand-held.
- Decision: BlackPill, ESP32-C3 and ESP32 instead of a C6: esp-emulator has no software I2C.
- Run: `python3 -m simora stress spikes/i2c-hand-held/sim/scenario-esp32c3-sda.yaml`
- Open: a stretched clock on the chips' own I2C units.

### phase-41/02 — done (9747a9b)
- What exists: 704 spike scenarios without `systick_hz` and `timer_hz*`; `clock_report()` in renode.py tells of a key that is not needed; a test keeps them out.
- Kept with a reason: the failing twins of own-stm32, families on the L1, own-zephyr on the i.MX RT.
- Run: `python3 -m pytest -q tests/test_clock_tree.py`
