# Phase 44: A byte takes its time

| Step | State | Commit |
| --- | --- | --- |
| 44/01-stm32-uart | done | bea3994 |
| 44/02-esp32-uart-time | done | bea3994 |
| 44/03-rs485-direction | done | bea3994 |
| 44/04-wrong-baud | done | 4b8af82 |
| 44/05-gate | done | 722a7e9 |

## Handoff notes

### phase-44/04 — done (4b8af82)
- What exists: `baud` of the services modbus, gps, modem; `SimoraOtherSide` in simora/engines/Transceiver.cs, `simora_hear` in QEMU patch 0043; spikes/rs485 `-rate-fail`; the workbench's meter has 9600 baud and the app's DE pin (`direction_pin` in simora/appsession.py).
- Run: `python3 -m simora run spikes/rs485/sim/scenario-esp32c3-rate-fail.yaml`

### phase-44/01 to 03 — done (bea3994)
- What exists: `SimoraStm32Uart`, `timed_uarts()` in simora/engines/renode.py, QEMU patch 0043 (`X <uart> <pin> <baud>`), `SimoraTransceiver`; spikes uart-time, uart-time-idf, rs485 (`g071-unit`: CR3.DEM); verino's modbus on the nRF52840 (49e8c87).
- Mended on the way: QEMU's PERIP_CLK_EN read 0 (a restart cut the last line off); the runner could miss a pin's change on a busy machine.
- Left: `de` in verino's modbus scenarios, when Simora's main has it. Open: i.MX RT, C5 and C6 UARTs have no time.
