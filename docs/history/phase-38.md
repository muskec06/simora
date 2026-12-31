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
