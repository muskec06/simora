# Phase 38: Shorter builds, fewer gaps

| Step | State | Commit |
| --- | --- | --- |
| [38/01-shorter-builds](../steps/phase-38/01-shorter-builds.md) | done | 60c19de |
| [38/02-one-name-per-driver](../steps/phase-38/02-one-name-per-driver.md) | done | ee4d935 |
| [38/03-s3-adc-calibration](../steps/phase-38/03-s3-adc-calibration.md) | done | 132edca |
| [38/04-slow-spots](../steps/phase-38/04-slow-spots.md) | done | 185c935 |
| [38/05-gate](../steps/phase-38/05-gate.md) | done | 5366d40 |

### phase-38/01 — done (60c19de)
- What exists: no code; the measurement in docs/steps/phase-38/01-shorter-builds.md, lessons "Where a full scenario run spends its time".
- Measured: 17 % off the ESP-IDF builds, about 12 % off a full run; 1149 pairs ok with it. PlatformIO's cache handed a wrong linker script to console/esp32c6.
- Next step will use: verino tools/drivers.py, tools/pins.py and tools/pins_devices.py (37/01, 37/02).
- Run: `python3 ../verino/tools/drivers.py check ../verino-drivers`
- Decision: T-059, no object cache; the code is dropped again.

### phase-38/02 — done (verino ee4d935)
- What exists: `gpio: onboard` (`on_board()` in verino tools/pins.py), `brief_drivers()` → (listed, of the devices), `-t pins` and `-t sim-board` on every platform, chipdata/boards/nucleo_f401re.yaml.
- Checked: one brief without `drivers:` builds on esp32dev, G071RB, nRF52840 and M032SE; the Nucleo pins.h of button come from the solver (a test holds them); 11 button pairs ok, on every board that the example has.
- Next step will use: nothing of this; 38/03 is Simora's S3 ADC model and eFuse.
- Run: `cd ../verino && python3 -m pytest -q tests/test_pins_onboard.py`
- Decision: a device's driver missing from lib/ is told and does not stop the build (it may come from `lib_deps`); no version pin under `drivers:` (verino change note 0041).

### phase-38/03 — done (132edca)
- What exists: QEMU patch 0036 (`simora_esp32s3_adc_code()`, the inverse of ESP-IDF's curve fitting, one-shot and DMA), `esp32s3_efuse_image()` in simora/engines/qemu.py
  (calibration and MAC from the board's name), `board.adc_calibrated: false` (ESP32, S3), spikes/adc-cal.
- Checked: spikes/adc-cal (both units, four attenuations; the twin has no calibration), 134 pairs on Actions and the last one here after a mend of Verino's scenario,
  the features of 5 ESP32 boards and the page.
- Raw codes of the S3 changed (12 dB: 1.65 V was 2179, is 2220; the top is 2912 mV); Verino's analog scenario follows (verino c07f0db).
- Next step will use: nothing of this; 38/04 measures first (Renode's nRF52840 timer, simora's power-cut test).
- Run: `bash scripts/scenarios.sh adc-cal`

### phase-38/04 — done (185c935)
- What exists: `SimoraNrfRtc` (simora/engines/NrfCount.cs, in place of Renode's RTC), `Stress.after_cut(what, brief)` and `Stress.works()` in simora/stress.py.
- Measured here: 1.2 s of a polling Arduino sketch on the nRF52840 took 19.0 s, now 10.7 s, with the same numbers printed. The workbench's power-cut test of a polling Blue Pill sketch
  took 118 s, now 83 s (58 virtual seconds, now 42). What is left is the instructions themselves and about 2 us for each register read.
- Checked: 14 pairs and 26 stress runs against broken apps here; on Actions 152 scenario and 75 example pairs, 7 own projects in the page, the nRF52840's features: all ok. In the page's
  own session, side by side: 112.6 s, now 85.7 s (on Actions 139 s after 121 s, on a machine slower for the other boards too). 38/05 writes the phase report; it covers the interim one now due.
- Run: `python3 checks/stress_kinds.py --flash`

### phase-38/05 — done (5366d40)
- What exists: full Actions run 52923968949 (1150 pairs, 32 of 32 jobs), version 0.6.0, phase report, the steps of phase 39.
- Next step will use: `cpu_mips()` and `clock_tree()` in simora/stm32gen.py, `MIPS` in simora/numicro.py, `PerformanceInMips` in simora/engines/renode.py.
- Run: `bash scripts/scenarios.sh adc-cal`
