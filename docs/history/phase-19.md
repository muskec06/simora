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
