# Phase 16 — Parts that fail

Closed by Actions run 51613228584 (e44424f). Report: ../reports/2026-12-24-phase-15-16-phase-end.md

| Step | State | Commit |
| --- | --- | --- |
| [01-faults](../steps/phase-16/01-faults.md) | done | 7b168dc |
| [02-workbench](../steps/phase-16/02-workbench.md) | done | 7b168dc |
| [03-drivers](../steps/phase-16/03-drivers.md) | done | 4721c0f |
| [04-power-cut](../steps/phase-16/04-power-cut.md) | done | 4721c0f |
| [05-gate](../steps/phase-16/05-gate.md) | done | 0249e11 |

### phase-16/01-faults and 02-workbench — done (7b168dc)
- What exists: simora/faults.py (`set_fault(model, mode)`, `can_fail(part)`), step `fault`, `RegisterDevice.power_cycle()` with `KEEPS` (memories, battery).
- Checked on 9 boards and 3 engines: spikes/faults (SHT4x on I2C, MAX31855 on SPI), each with its twin.
- Workbench: "Wires: OK, Unplugged, Noisy" on each bus part, message `fault`, tool `part_fault`, a hint in the thermostat, task sensor-loss.
- Next step will use: `set_fault` through the scenario step, the task matrix as a pattern for a generated check per driver.
- Run: `python3 checks/task_matrix.py --tasks sensor-loss --boards esp32c3`

### phase-16/03-drivers and 04-power-cut — done (4721c0f)
- What exists: checks/driver_faults.py → docs/driver-faults.md (31 drivers in one firmware, spikes/driver-faults); step `power: cycle`
  (`Run.power_cycle()`, `engine.cut_power(path)`, `kept=`); spikes/power-cut on 8 boards and all three engines, each with its twin.
- verino-drivers ecfd947: no value before the first sample, set up again after an error; before, six of 31 gave made-up values in the run.
- Models corrected: LIS3DH, LIS2DW12 (power-down), SCD4x (NACK without data), 24LC256 (interrupted write), parts keep state when only the chip restarts.
- Next step will use: a full Actions run with verino-drivers main. Run: `python3 checks/driver_faults.py`
