# Phase 17 — One command against every failure

### phase-17/01-stress — done (5459217)
- What exists: `simora stress <scenario>` (simora/stress.py `Stress.all()`, `text(res)`; docs/stress.md), spikes/stress (five kinds of app),
  checks/stress_kinds.py and its job "first-use (stress)".
- Checked: every kind of app named rightly on the C3, C6, BlackPill and nRF52840.
- Next step will use: `Stress(run, window, say)` needs a `Run` that has reached its normal work; `run.power_cycle()` for the button.
- Run: `python3 -m simora stress spikes/stress/sim/scenario-esp32c3.yaml`
