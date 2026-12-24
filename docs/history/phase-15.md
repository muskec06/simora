# Phase 15 — Time to the first run

Closed by Actions run 51613228584 (e44424f). Report: ../reports/2026-12-24-phase-15-16-phase-end.md

| Step | State | Commit |
| --- | --- | --- |
| [01-measure](../steps/phase-15/01-measure.md) | done | 1618ff7 |
| [02-cut](../steps/phase-15/02-cut.md) | done | 1618ff7 |
| [03-gate](../steps/phase-15/03-gate.md) | done | 0249e11 |

### phase-15/01-measure and 02-cut — done (1618ff7)
- What exists: checks/first_run.py → docs/speed.md; `Warmer` (app.py) builds the shown board ahead; `BuildPool._slot` waits for a board's first build.
- Measured: first build 4 to 10 s (STM32, nRF, RT), 69 to 73 s (ESP-IDF, 1100 files); after 18 s on the page the first click takes 0 s (H743).
- First Wi-Fi project 7 to 9 s: the `<env>_net` builds are gone, before that each was another full build. A lost object folder is built once more.
- Next step will use: nothing new. Run: `python3 checks/first_run.py --boards esp32c3`
