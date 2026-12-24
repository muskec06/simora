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

### phase-17/02-workbench — done (2f5dfc9)
- What exists: simora/livepower.py (`LivePower.cut_power()`, `world(key, how, *args)`, `stress(window)`), buttons "power" and "Try failures" (session.js
  `showStress`), tools `power_cycle` and `try_failures`, evaluation check `stress: pass` and task robust-station; stress also leaves each part out at power-up.
- Rule: an input from outside the board goes to the engine through `world()`, else a power cut loses it.
- Next step will use: `python3 -m simora stress`; the thermostat example and others stopped for good (`fatal`) when a part was missing at power-up: fixed in 03a.
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium usability`; 03a: `python3 checks/example_stress.py` → docs/example-faults.md

### phase-17/03a-examples and 03b-network — done (357f8af)
- What exists: checks/example_stress.py → docs/example-faults.md, also in the job "first-use (stress)"; stress counts the device's MQTT messages and its
  web server's answers (`_ask`) and sees a restart by `engine.resets()` (Renode) or the ROM's first line (ESP32).
- Verino b703553 (docs/changes/0030): a W5500 that lost its cable, wires or power comes back; its examples and ours no longer stop at power-up.
- Bug found in the C6 adapter: a chip select whose driver was removed and installed again was taken for a GPIO (`CS_LET_GO`, `NO_CS_LINE`).
- Next step will use: a full Actions run. Run: `python3 checks/example_stress.py --examples w5500_mqtt`
- Decision: T-034.

### phase-17/03c-drivers — done (d3047f3)
- What exists: spikes/driver-faults scenario pair `-late` (every part missing at power-up), column "Late" in docs/driver-faults.md: 31 of 31 by themselves.
- verino-drivers fddce54: `restore()` in the five port expanders, every channel of the PCA9685 again; a call that returns false is kept, not lost.
- Bug found: checks/driver_faults.py read the log of an older run by hand; it now reads the one scripts/scenarios.sh leaves (`OUT`).
- Full run 51640309812 found: a power cut never worked on the F103 (two of Simora's units at one address), fixed with a pair in
  spikes/power-cut and a test; a check that breaks now says so in place of waiting.
- Next step will use: a full Actions run. Run: `python3 checks/driver_faults.py`
