# Phase 20 — The same failures on the ESP32 family

| Step | State | Commit |
| --- | --- | --- |
| [01-driver-faults](../steps/phase-20/01-driver-faults.md) | done | 753276a |
| [02-clock-wrap](../steps/phase-20/02-clock-wrap.md) | done | 753276a |
| [03-random-ram](../steps/phase-20/03-random-ram.md) | done | 753276a |
| [04-gate](../steps/phase-20/04-gate.md) | done | 8be9758 |

Actions run 51716412569 (264a4f8). Report: ../reports/2026-12-25-phase-20-phase-end.md

### phase-20/01, 02, 03 — done (753276a)
- 01: spikes/driver-faults on the ESP32, S3, C3 and C6 with twins; 31 drivers behave as on the BlackPill (docs/driver-faults.md). It found that Verino took
  only 8 I2C addresses on a bus of the ESP32 family (fixed, Verino's CHANGELOG).
- 02: `clock:` and `SIMORA_CLOCK` on the ESP32, S3 and C3 (QEMU patch 0015, `timer_start_ms` of simora/engines/qemu.py); also a restart sets millis() to 0.
- 03: random RAM there too (patch 0016). The C6 has neither (docs/limits.md): it would take a breakpoint through esp-emulator's GDB port.
- Checked across the turn: 98 of 106 pairs; the 8 are scenarios that count on the first `vr::Every` (5), one slow network run (passes alone), two builds.
- Next step will use: a full Actions run (the engines are built anew). Run: `bash scripts/scenarios.sh cold-start long-run driver-faults`
