# phase-6/04d — Motor driver chip

**Goal:** driver, model, scenario with twin and workbench part for one motor driver with a register interface
(choose by public datasheet: a TMC2209 stepper driver on its single-wire UART, or a TI DRV8830 DC driver on I2C).

**Scope:** speed or step control, current setting, fault or stall flags as inputs of the model. The motor itself is
Simora's existing motor scene (simora/motors.py).

**Done when:** `sim` on Xtensa, RISC-V, F4 and two more STM32 families, with failing twins.

**Out of scope:** closed-loop control, field-oriented control, coil currents as waveforms.
