# Phase 42: The supply falls, the clock is stretched

| Step | State | Commit |
| --- | --- | --- |
| 42/01-supply-stm32 | done | c26613f |
| 42/02-supply-esp32-nrf | done | fc3a409 |
| 42/03-supply-workbench | done | fb0dcbc |
| 42/04-stretched-clock-units | done | fb0dcbc |
| 42/05-gate | done | 722a7e9 |

## Handoff notes

### phase-42/04 — done (fb0dcbc)
- What exists: `SimoraI2cHold` holds SDA or SCL (`hold_bus(bus, line)` in all engines), QEMU patch 0041 (`esp32_i2c_hold`, the units' own time-out), `holds()` with `stretching` for every I2C unit but the C5's and C6's; spikes/faults `*-stretched` on nine boards.
- Verino needed no change: every backend's transfer ends with an error in its time and reads on when the clock is free.
- Run: `python3 -m simora run spikes/faults/sim/scenario-esp32-stretched.yaml`
- Open: a part that stops in the middle of a byte; `stuck` on the ESP32 family's own units; the STM32's TIMEOUTR.

### phase-42/03 — done (fb0dcbc)
- What exists: `supply` as a message of the live session (`set_supply()` in simora/livepower.py), the slider over the board, kept with the project and its scenario (keptinputs.py), `sags()` and `Stress.sag()` in simora/stress.py, app 5 of spikes/stress, the page cases supply_c3 and supply_f411.
- Next step will use: `holds()` in simora/faults.py, `hold_wires()` and `hold_bus()` in the engines.
- Run: `python3 checks/web_page.py --chrome <chrome> supply_f411`; `python3 checks/stress_kinds.py --boards blackpill`
- Open: waking the M031 by its comparators: they have no model at all yet, so it is a step of its own.

### phase-42/02 — done (fc3a409)
- What exists: QEMU patch 0040 (`SimoraBod` in hw/misc/simora_clock.c), `supply()` in simora/engines/qemu.py, `Supply()` in NrfPower.cs with the locked flash controller, `has_supply()` in check.py; spikes/brownout, spikes/supply (was stm32-supply).
- A sag that outlasts ESP-IDF's restart reads as a power-on on the S3 and C3: the bootloader leaves the whole-chip reset on. esp-emulator has no supply, so none for the C5 and C6.
- Run: `python3 -m simora run spikes/brownout/sim/scenario-esp32c3.yaml`

### phase-42/01 — done (c26613f)
- What exists: simora/engines/Stm32Supply.cs (`Supply()`, `Attach()`; PVD, EXTI line 16, power-down reset) on nine families, the ADCs' `Vdda`; analog pins outlive a chip reset.
- Run: `python3 -m simora run spikes/supply/sim/scenario-l476.yaml`
