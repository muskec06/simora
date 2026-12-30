# Phase 37: Drivers say what they need

### phase-37/01 — done (verino c9fafba, verino-drivers 2ebe3cd)
- What exists: verino tools/drivers.py (`needs`, `uses_of`, `constructor_pins`, `check_needs`, `PIN_ROLES`), change note 0038; `uses` in 48 manifests, `pins` in 19, both in index.json.
- Measured: `check` is green on 48 drivers; every rule has a test that breaks it (Verino 256 tests, 17 new).
- Next step will use: `pin_of(value)` gives `{"role", "optional"}` of a manifest's pin; index.json carries `pins`, `platforms`, `requires`; `solve` in tools/pins.py.
- Run: `python3 ../verino/tools/drivers.py check ../verino-drivers`
- Decision: the names are compared with the constructor's, not only their number; xpt2046's `penirq` (a `vr::Pin*` of the caller) counts as an optional pin.
- Open: vl53l0x shows `arduino` without `i2c`: its bus goes through `Wire`, `bus` names it.
