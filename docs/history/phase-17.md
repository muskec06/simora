# Phase 17 — One command against every failure

Actions run 51640309812 (cb77e4c), one job red, fixed in 76b6cda. Report: ../reports/2026-12-24-phase-17-phase-end.md

| Step | State | Commit |
| --- | --- | --- |
| [01-stress](../steps/phase-17/01-stress.md) | done | 5459217 |
| [02-workbench](../steps/phase-17/02-workbench.md) | done | 2f5dfc9 |
| [03a-examples](../steps/phase-17/03a-examples.md) | done | 0249e11 |
| [03b-network](../steps/phase-17/03b-network.md) | done | 357f8af |
| [03c-drivers](../steps/phase-17/03c-drivers.md) | done | d3047f3 |
| [04-gate](../steps/phase-17/04-gate.md) | done | 7783d1b |

### phase-17/01-stress — done (5459217)
- What exists: `simora stress <scenario>` (simora/stress.py `Stress.all()`, `text(res)`; docs/stress.md), spikes/stress (five kinds of app),
  checks/stress_kinds.py and its job "first-use (stress)".
- Checked: every kind of app named rightly on the C3, C6, BlackPill and nRF52840.
- Next step will use: `Stress(run, window, say)` needs a `Run` that has reached its normal work; `run.power_cycle()` for the button.
- Run: `python3 -m simora stress spikes/stress/sim/scenario-esp32c3.yaml`
