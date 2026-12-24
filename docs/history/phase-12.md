# Phase 12 — the rest of Verino on every board (history)

| Step | State | Commit |
| --- | --- | --- |
| [01-wider-feature-matrix](../steps/phase-12/01-wider-feature-matrix.md) | done | 348cc0c |
| [02-can-fd-units](../steps/phase-12/02-can-fd-units.md) | done | a029f54 |
| [03-sleep-f7-rt](../steps/phase-12/03-sleep-f7-rt.md) | done | 6472b06 |
| [04-gate](../steps/phase-12/04-gate.md) | done | ce46310 |

### phase-12/03-sleep-f7-rt — done (6472b06)
- What exists: Stm32F4Pwr.cs with `f7: true` (CR2 and CSR2, wake-up polarity, over-drive), F767 and F446 in spikes/stm32-sleep.
- Found: STOP switches the F7's over-drive off; Verino now turns it back on before it chooses the PLL again.
- Decision: no `vr::sleep` on the i.MX RT1064: it runs from its own flash and clocks that STOP switches off, and no board can prove the way back.
- Run: `python3 checks/verino_examples.py --slim stm32-sleep`

### phase-12/02-can-fd-units — done (a029f54)
- What exists: Stm32Fdcan.cs (FDCAN of the G4, classic frames), `can1` to `can3` in stm32gen.py, spikes/can-filter, `--read` in feature_matrix.py.
- Next step will use: `python3 checks/feature_matrix.py --read LOG... --table docs/features.md`
- Run: `python3 checks/verino_examples.py --slim can-filter`

### phase-12/01-wider-feature-matrix — done (348cc0c)
- What exists: rows for CAN, Modbus and RTOS; `no_can(board)` and `_can_pins()` in appsession.py: CAN on every board whose chip has it, but the C6.
- Found: a PWM that stops in the last two periods of a slice ran on for the page's parts (3 of 100 stops); `_silent_pwms()` in livestate.py.
- What exists: example_try.py runs the MQTT, HTTP, web server, BLE, CAN and Modbus examples on all their boards, each with a twin.
- Decision: these stay out of the feature matrix; SD cards are not a workbench part, so no `verino_fs` row.

### phase-12/04-gate — done (ce46310)
- What exists: docs/features.md for 12 features and 22 boards; example_try.py with the network and bus examples; docs/reports/2026-12-24-phase-12-phase-end.md.
- Found: a full run needs more than 30 s of wall time for a hint on a busy runner; concurrent builds removed each other's kept firmware.
