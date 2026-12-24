# Phase 10 — every pin and part of every board (history)

| Step | State | Commit |
| --- | --- | --- |
| [01-pin-matrix](../steps/phase-10/01-pin-matrix.md) | done | 0c9f844 |
| [02-part-matrix](../steps/phase-10/02-part-matrix.md) | done | dce0381 |
| [03-esp32-adc-calibration](../steps/phase-10/03-esp32-adc-calibration.md) | done | f16f7e4 |
| [04-gate](../steps/phase-10/04-gate.md) | done | 4e289ad |

### phase-10/01-pin-matrix — done (0c9f844)
- What exists: checks/pin_matrix.py (every pin as interrupt input, output, ADC and PWM), docs/pins.md, ImxrtGpio.cs.
- Found: the workbench's STM32 timers ran at 10 MHz (PWM 5 to 17 times too slow); on the RT1064 a pin of one half of a GPIO raised the
  other half's interrupt too.
- Run: `python3 checks/pin_matrix.py --boards blackpill`

### phase-10/02-part-matrix — done (dce0381)
- What exists: checks/task_matrix.py (23 tasks x 19 boards), docs/parts.md. A part a board cannot run is named when it is added.
- Found: single-wire parts and the TM1637 on the RT1064 and nRF52840, the solver put parts on the log's USART, fast PWM on the C6.

### phase-10/03-esp32-adc-calibration — done (f16f7e4)
- What exists: QEMU patch 0013 (ESP-IDF's line fitting for a Vref of 1100 mV, which the eFuse holds): `read_mv()` is the pin's voltage.

### phase-10/04-gate — done (4e289ad)
- What exists: checks/feature_matrix.py, docs/features.md. Found: a second STANDBY hung, a 100 % duty dropped now and then, a pull-up on
  one pin of a timer channel hid the others, the F767 had no watchdog.
