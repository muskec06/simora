# Phase 10 / 01 — Every pin of every board

**Goal:** what the workbench offers on a pin works on that pin, on every board; what it cannot simulate it says.

**Seen (phase 9):** six small examples on 22 boards found four model gaps that 568 scenario pairs had not. A first version of
`checks/pin_matrix.py` then found that the hardware timers of every STM32 board in the workbench ran at 10 MHz: PWM 5 to 17 times too slow.

**To do**
- `checks/pin_matrix.py` over all boards: input with interrupt, output, ADC, PWM on every pin the solver accepts; the module boards without a header
  (XIAO) take their pins from the chip's list.
- A table of the result in docs/pins.md, made by the check; a pin that fails has a reason there.
- A job of the full Actions run.

**Done when:** every pin passes or is listed with its reason, and the check fails when a pin's result differs from the table.

**Out of scope:** new chips; alternate functions other than ADC and PWM (02).
