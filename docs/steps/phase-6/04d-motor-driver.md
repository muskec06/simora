# phase-6/04d — Motor driver chip

**Goal:** driver, model, scenario with twin and workbench part for one motor driver with a register interface
(choose by public datasheet: a TMC2209 stepper driver on its single-wire UART, or a TI DRV8830 DC driver on I2C).

**Scope:** speed or step control, current setting, fault or stall flags as inputs of the model. The motor itself is
Simora's existing motor scene (simora/motors.py).

**Done when:** `sim` on Xtensa, RISC-V, F4 and two more STM32 families, with failing twins.

**Result:** DRV8830. Driver `drv8830` (millivolts with a sign, brake, coast, faults), model drv8830 with Simora's motor
behind it (regulated voltage, back-EMF, current limit from the sense resistor, stall fault after 275 ms, short, heat, low
supply, FAULTn), scenario check `expect: {motor: {device, rpm, mode}}`, spikes/i2c-motor on seven boards with twins, a wheel
with current and fault in the workbench, "int" wires FAULTn, task belt-jam. The motor and the sense resistor are assumed
(200 rpm at 5 V, 5 ohm; 0.22 ohm, limit 0.91 A). The data sheet's voltage formula and its table differ by one step: the
table is used. A TMC2209 (single-wire UART) stays open.

**Out of scope:** closed-loop control, field-oriented control, coil currents as waveforms.
