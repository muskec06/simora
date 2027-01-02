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

### phase-48/02 — done (537e746, a716c25)
- What exists: simora/engines/ImxrtLpuart.cs (a byte's time both ways, FIFO of 4, overrun, idle), `cscdr1` in ImxrtRegs.cs; `de: GPIO1_IO10` and `baud` of services on the RT, in the workbench's Modbus meter too; spikes/uart-time-imxrt.
- Measured: 96 bytes at 9600 baud take 100.03 ms (formula 100), write() returns after 97.95 (97.92). All 130 scenarios of the board ran again.
- Found in Verino (mended, e64287d, note 0045): the console never set its rate and ran at 1.25 Mbaud.
- Run: `python -m simora run spikes/uart-time-imxrt/sim/scenario-mimxrt1064.yaml`
- Open: DMA requests of the LPUART, RTS and CTS; CCM_CSCDR1's reset value is from memory.

### phase-48/03 — done (5cda4e5 and the commit of this line)
- What exists: version 0.15.0, report docs/reports/2027-01-02-phase-48-phase-end.md; docs/parts.md with the three ESP32 modules; features.md and pins.md came out as they were.
- Full run 53277434034 (a716c25, now on main): every job green, 1444 scenario pairs; `shift-digit` passed on the C5.
- 49/01 to 50/01 came after it: main takes them when the full run of 49/04 (53291312159) and 50/01's own run are right.
- Run: `python3 checks/task_matrix.py --read LOG... --table docs/parts.md`
