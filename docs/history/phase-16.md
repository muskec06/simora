
### phase-16/01-faults and 02-workbench — done (7b168dc)
- What exists: simora/faults.py (`set_fault(model, mode)`, `can_fail(part)`), step `fault`, `RegisterDevice.power_cycle()` with `KEEPS` (memories, battery).
- Checked on 9 boards and 3 engines: spikes/faults (SHT4x on I2C, MAX31855 on SPI), each with its twin.
- Workbench: "Wires: OK, Unplugged, Noisy" on each bus part, message `fault`, tool `part_fault`, a hint in the thermostat, task sensor-loss.
- Next step will use: `set_fault` through the scenario step, the task matrix as a pattern for a generated check per driver.
- Run: `python3 checks/task_matrix.py --tasks sensor-loss --boards esp32c3`
