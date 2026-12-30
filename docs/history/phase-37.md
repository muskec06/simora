# Phase 37: Drivers say what they need

### phase-37/01 — done (verino c9fafba, verino-drivers 2ebe3cd)
- What exists: verino tools/drivers.py (`needs`, `uses_of`, `constructor_pins`, `check_needs`, `PIN_ROLES`), change note 0038; `uses` in 48 manifests, `pins` in 19, both in index.json.
- Measured: `check` is green on 48 drivers; every rule has a test that breaks it (Verino 256 tests, 17 new).
- Next step will use: `pin_of(value)` gives `{"role", "optional"}` of a manifest's pin; index.json carries `pins`, `platforms`, `requires`; `solve` in tools/pins.py.
- Run: `python3 ../verino/tools/drivers.py check ../verino-drivers`
- Decision: the names are compared with the constructor's, not only their number; xpt2046's `penirq` (a `vr::Pin*` of the caller) counts as an optional pin.
- Open: vl53l0x shows `arduino` without `i2c`: its bus goes through `Wire`, `bus` names it.

### phase-37/02 — done (verino d1f4ee1)
- What exists: verino tools/pins_devices.py (`expand`, `set_up`), `with_devices` in tools/pins.py, change note 0039; simora tests/test_driver_pins.py (what the page wires = what the driver takes).
- Measured: five devices without a pin list solve on ESP32, F411, nRF52840, RT1064 and M032 (Verino 271 tests); the copied set-up lines compile for ESP32, F411, nRF52840 and M032.
- Next step will use: `devices:` + `drivers:` in verino.yaml; the constants are `<DEVICE>_<PIN>`, `I2C_MAIN`, `SPI_MAIN`, `UART_<DEVICE>`.
- Run: `VERINO_DRIVERS=../verino-drivers python3 ../verino/tools/pins.py solve <verino.yaml> --out pins.h`
- Decision: optional pins come only when the device asks (`optional: [reset]`); a UART has its device's name; the driver's object itself is not written, only which constants it takes.
- Open: a driver is still named twice, in `drivers:` (fetch) and `devices:` (question in 0039); `pio run -t pins` runs on the ESP32 family only, elsewhere pins.py by hand.

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [37/01-driver-needs](../steps/phase-37/01-driver-needs.md) | done | c9fafba |
| [37/02-pins-from-drivers](../steps/phase-37/02-pins-from-drivers.md) | done | d1f4ee1 |
| [37/03-one-app-every-chip](../steps/phase-37/03-one-app-every-chip.md) | done | f545a75 |
| [37/04-run-what-changed](../steps/phase-37/04-run-what-changed.md) | done | 86081ac |
| [37/05-gate](../steps/phase-37/05-gate.md) | done | dcf9837 |
