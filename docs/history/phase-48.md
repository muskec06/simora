# Phase 48 — Evidence everywhere: steps and handoff notes

| Step | State | Commit |
| --- | --- | --- |
| [48/01-evidence-everywhere](../steps/phase-48/01-evidence-everywhere.md) | done | cd4a5aa |
| [48/02-imxrt-line-time](../steps/phase-48/02-imxrt-line-time.md) | done | a716c25 |
| [48/03-gate](../steps/phase-48/03-gate.md) | done | this commit |

### phase-48/01 — done (117f041, cd4a5aa)
- What exists: 47 drivers with evidence on the S3 and 45 on the C5 (hc165 and hx711 are too fast for esp-emulator, driver_gaps.yaml); families `s3` and `c5` in checks/driver_evidence.py; verino-drivers main.
- driver_evidence.py: a backend of another chip no longer makes an Espressif firmware old.
- docs/parts.md: the tasks on the three modules run in Actions; the table comes from the gate's full run.
- Run: `python3 checks/driver_evidence.py matrix`
