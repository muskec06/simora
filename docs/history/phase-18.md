# Phase 18 — A stuck I2C bus

Actions run 51664685910 (66e484c): 24 of 25 jobs green at first, all green when the red one ran again; a twin had not started (probably a port taken between choice and use, fixed in ff4852d). Report: ../reports/2026-12-24-phase-18-phase-end.md

| Step | State | Commit |
| --- | --- | --- |
| [01-stuck-bus](../steps/phase-18/01-stuck-bus.md), [01b-other-boards](../steps/phase-18/01b-other-boards.md) | done | eeb9ed5 |
| [02-recovery](../steps/phase-18/02-recovery.md) | done | eeb9ed5 |
| [03-stress](../steps/phase-18/03-stress.md) | done | eeb9ed5 |
| [04-gate](../steps/phase-18/04-gate.md) | done | ff4852d |

### phase-18/03-stress — done (eeb9ed5)
- What exists: `Stress.hold(part, bus)`, one trial for each I2C bus on Renode boards; the part never lets go by itself, so only an app (or vr::I2c) that sends the
  clocks passes. "Wires: Holds bus" in the workbench (state.js `faultRow`), a second click holds it again; `checks/web_page.py … wires`.
- Measured: the BlackPill app of spikes/stress built with Verino before 0031 is "lost" in this trial, with 0031 "ok".
- Next step will use: a full Actions run (04-gate). Run: `python3 -m simora stress spikes/stress/sim/scenario-blackpill.yaml`

### phase-18/01-stuck-bus and 02-recovery (a and b) — done (eeb9ed5)
- What exists: `fault: {<part>: stuck}` on all ten boards of Renode: simora/engines/I2cHold.cs (`Hold`, `HoldPins`, `Release`), `BusHeld`/`StopSeen` in the I2C models,
  `Renode.hold_bus(bus, on)`, simora/faults.py `fail(run, part, mode)` (scenarios, live sessions and stress all go through it).
- Verino docs/changes/0031: vr::I2c sends up to nine clocks and a STOP and repeats the transfer; the application sees no error.
- Lesson: Renode's GPIO port reads an open-drain output back as written, whatever holds the line (docs/lessons.md).
- ESP32 family: refused with a message; ESP-IDF frees the bus itself (docs/limits.md).
- Next step will use: `fail(run, part, "stuck")` in simora/stress.py.
- Run: `bash scripts/scenarios.sh faults`

### phase-18/03-stress — done (eeb9ed5)
- What exists: `Stress.hold(part, bus)`, one trial for each I2C bus on Renode boards; the part never lets go by itself, so only an app (or vr::I2c) that sends the
  clocks passes. "Wires: Holds bus" in the workbench (state.js `faultRow`), a second click holds it again; `checks/web_page.py … wires`.
- Measured: the BlackPill app of spikes/stress built with Verino before 0031 is "lost" in this trial, with 0031 "ok".
- Next step will use: a full Actions run (04-gate). Run: `python3 -m simora stress spikes/stress/sim/scenario-blackpill.yaml`
