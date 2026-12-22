# S0 — spike: one model, two engines

Goal: find out whether one device model file can serve the same scenario on two engines, and choose the
engine(s) for S1 (decision T-002). Code written here may be thrown away; the findings may not.

## Tasks

- [x] **S0-01 Renode baseline from this repo.** `spikes/renode-stm32` runs against a Verino checkout
  (`VERINO_DIR`, `RENODE`) and passes 8/8, as in Verino.
  - Done 2026-11-20: 8/8 (SPI 8..70 000 B, UART line, timer IRQ), Verino 7b94290, Renode 1.15.3.
- [x] **S0-02 External I2C model on Renode.** Verino `examples/basic/bme280` (BlackPill) talks to a BME280
  model that lives outside Renode (Python peripheral or socket bridge). Pass: the UART shows the model's
  values (25.08 °C, 1006.53 hPa, 55.0 %), and changing the model input changes the output.
  - Done 2026-11-20 (`spikes/bme280`): a C# peripheral compiled by Renode at load time
    (`SocketI2C.cs`) forwards every I2C transaction over TCP to `models/bme280.py`. Reference reading
    25.08 C / 100 653 Pa / 55.0 %, then 31.50 C after `SetInput` at t = 2 s; negative twin (chip id 0x58)
    refused by name. The model's trace equals the transaction list of Verino's native BME280 test.
    10 s wall time for 4 s virtual (mostly Renode start-up). Renode I2C gaps found and worked around:
    docs/lessons.md.
- [x] **S0-03 Model format draft.** The S0-02 model split into YAML registers + a behaviour file
  (docs/design.md section 4); the same file loads in a host test that reproduces Verino's native values.
  - Done 2026-11-20: `simora/model.py` (RegisterDevice: registers, access, reset values, inputs with
    ranges, hooks on_reset / on_write / on_input; `load(name)`), `models/bme280.yaml` + behaviour class in
    `models/bme280.py`; 10 host tests (reference values and registers equal Verino's native test, input
    round trip, ranges, forced mode, soft reset, wrong chip id).
- [x] **S0-04 ESP32 on QEMU.** Espressif QEMU runs Verino's weather or bme280 example for esp32dev; an
  I2C bridge connects the S0-03 model. Record what works (boot, UART, I2C, timers) and what does not.
  Licence check: QEMU stays a separate process (T-003). Downloading QEMU needs the maintainer's approval.
  - Done 2026-11-20 (approved): Espressif QEMU 9.2.2 boots ESP-IDF 6.1 and Verino. Its ESP32 I2C buses
    cannot take a `-device`, so Simora keeps a 278-line GPL patch (`simora/engines/qemu-patches/`, built by
    `simora/engines/qemu-build.sh` from a fresh clone in 3.5 min): an I2C bridge per chardev
    `simora-i2c<bus>-<addr>` (same protocol as Renode's) and `simora-clock`, which runs the paused VM for an
    exact slice of virtual time. `simora/engines/qemu.py` merges the flash image and drives it. The same
    model file and the same scenario steps pass on both engines (`spikes/bme280/check.sh`): STM32/Renode
    8.1 s wall, ESP32/QEMU 3.6 s wall for 3.4 s virtual. Findings in docs/lessons.md.
- [x] **S0-05 LabWired trial.** Run the same STM32 (or nearest supported chip) app on LabWired; read its
  descriptor and model API; note fidelity notes for the parts used. Decide: engine, rival, or both.
  - Done 2026-11-20: LabWired 0.26.0 built from source (MIT, Rust, 11.5 min). Verino's BlackPill build
    passes with LabWired's own BME280 model and a timed input change (`spikes/bme280/labwired/`), 24.8 s
    wall for ~1 s virtual. The ESP-IDF 6.1 build crashes at step 19 725 on its ESP32. Decision: both
    rival and source (T-011).
- [x] **S0-06 Scenario runner prototype.** A ~200-line Python runner that executes the section-4 scenario
  against S0-02 and writes `report.json`, including a failing case with a useful hint.
  - Done 2026-11-20: `python -m simora run scenario.yaml` (exit 0 pass, 1 fail, 2 error). Drives Renode
    over its monitor port in 0.1 s slices, models in-process, expectations on UART lines and I2C writes
    tagged with virtual time, hints from the output. `spikes/bme280/check.sh`: scenario passes
    (2.1 s virtual, 8.6 s wall), twin fails at step 3 with "last line: ... H=80.0". 6 runner host tests.
- [x] **S0-07 Findings and choice.** Write `docs/s0-findings.md`: coverage table per engine, run times,
  effort to add a peripheral, licence notes; record the engine decision in `docs/design.md`.
  - Done 2026-11-20: `docs/s0-findings.md`; decisions T-009..T-011; `docs/plan/S1.md` drafted.

## Exit

S0-07 written; the S1 plan (`docs/plan/S1.md`) drafted from it.
