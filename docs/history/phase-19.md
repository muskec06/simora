# Phase 19 — Long runs and cold starts

| Step | State | Commit |
| --- | --- | --- |
| [01-clock-wrap](../steps/phase-19/01-clock-wrap.md) | done | ff4852d |
| [02-verino-wrap](../steps/phase-19/02-verino-wrap.md) | done | a954092 |
| [03-random-ram](../steps/phase-19/03-random-ram.md) | done | a954092 |
| [04-gate](../steps/phase-19/04-gate.md) | done | e4f2c71 |

Actions run 51691221337. Report: ../reports/2026-12-25-phase-19-phase-end.md

### phase-19/01-clock-wrap — done (ff4852d)
- What exists: scenario key `clock: {millis_turns_in: 3s}` (runutil.py `clock_ms`, `Renode.set_clock(firmware, ms)`, simora/elfsym.py `symbols(path, names)`), spikes/long-run
  with twins on the BlackPill, nRF52840 and i.MX RT1064; `SIMORA_CLOCK=2s` gives every scenario of a run that key.
- 36 pairs of Verino's network, Modbus, timer and button examples on Renode boards pass across the turn.
- Next step will use: `SIMORA_CLOCK=1500ms bash scripts/scenarios.sh <spikes of drivers that wait>`; Verino branch `long-runs` (wall clock, long DHCP leases).
- Decision: T-036.

### phase-19/02-verino-wrap and 03-random-ram — done (a954092)
- Verino d4dca9d: the wall clock fell back by 49.7 days without a sync (now src/backends/wall_clock.h, native test); DHCP leases over 40 days are renewed.
  Every other comparison of times in Verino and verino-drivers is a difference already.
- Checked with SIMORA_CLOCK on Renode boards: 36 pairs of examples, 131 of driver spikes (the key does nothing on the ESP32 family yet).
- What exists: simora/engines/RamFill.cs, on by default on Renode boards (`board: {ram: zero}` turns it off), spikes/cold-start with twins.
- Rule: a variable in RAM without a start value is random after power-up; Verino clears its own `VR_KEEP`.
- Next step will use: a full Actions run, the first with random RAM. Run: `bash scripts/scenarios.sh cold-start`

### phase-19/04-gate — done (e4f2c71)
- Full run 51691221337 (1b8e52c): 25 of 25 jobs, 682 pairs. The run before (51680096717) had one red pair, a bug in the esp-emulator adapter:
  half a message was taken for a closed socket (espemu.py `_read_whole`, test in tests/test_espemu.py).
- The CI log now names the error of a run that ends in "error" (checks/verino_examples.py).
- Next step will use: checks/driver_faults.py, spikes/driver-faults (BlackPill only today).
