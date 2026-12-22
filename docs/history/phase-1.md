# S1 — core: fixed formats, more buses, first model set

Goal: Verino's driver examples reach the `sim` level in CI on STM32 and ESP32. Draft from
docs/s0-findings.md; tasks may be re-ordered when S1 starts.

## Tasks

- [x] **S1-01 Formats fixed.** Scenario, board and report formats as JSON Schema files in `schemas/`;
  `simora check scenario.yaml` validates before running (exit 2 with the exact field on error).
  - Done 2026-11-20: `schemas/{scenario,board,report}.schema.json` (format 1); `simora/check.py` adds what
    a schema cannot say (part and model exist, input names and ranges from the model file, regex compiles,
    steps in time order, timeout after the last step, firmware built). Every run checks first and writes
    an error report with the problems; `python -m simora check` (exit 0/2, `--json`). 20 tests, one per kind
    of mistake; the four real reports validate against the report schema.
- [x] **S1-02 Engine hardening.** QEMU with `-icount` measured (determinism: same report twice; speed).
  Engine versions pinned and printed in every report. A bridge probe test per engine (reads of 1..N
  bytes against known data, per-byte time) runs before the scenarios in `check.sh`.
  - Done 2026-11-20: QEMU runs `-icount` by default (shift 5, board `icount:` or `off`): three runs give
    byte-identical traces and times; without icount the times jitter by ~1 ms. QEMU stops ~2 ms after a
    slice by a varying amount, so outputs are tagged with the slice end and the largest delay is reported
    (`engine_overshoot_max_s`); the clock patch also leaves the CPU loop at once in the vCPU thread.
    Renode was already deterministic (3 identical runs). Reports name the engine version and icount.
    Bridge probes `probe-renode.yaml` / `probe-esp32.yaml` (+ twins) run first in `check.sh`; with the
    Renode read-ahead off, the probe fails at the 2-byte read, as it should. Per-byte time not measured
    in the probe (virtual time hides it); the wall time of the probe run shows a slow bridge.
- [x] **S1-03 SPI bridge.** Renode (C# SPI peripheral) and QEMU (SSI device on the patch's bridge
  pattern), same line protocol extended with chip select.
  - Done 2026-11-20: parts `{bus: spi1, cs: PA4}` / `{bus: spi3, cs: GPIO21}`; one model server per bus,
    devices told apart by chip select ("C <pin> <level>", "X <hex>"); expectation `spi: {device, write}`.
    Renode: `engines/SocketSPI.cs` stands for the bus, CS pins wired as GPIO inputs. QEMU: the patch adds
    ESP32 SPI DMA (ESP-IDF moved no data without it) and the bridge, with chip selects from the GPIO model.
    Models: MCP3008 (clock by clock) and W25Q32 flash; register devices get a default SPI protocol (read
    and increment bits). `spikes/spi`: flash ID, page program, 4 KiB read and ADC on one bus pass on both
    engines with twins (wrong CS wire), run by `checks/verino_examples.py`.
- [x] **S1-04 GPIO in scenarios.** `set: {pin: PA0, level: 0}` and `expect: {pin: PC13, edge: falling}`
  on both engines (buttons, LEDs, interrupt lines from models).
  - Done 2026-11-20: steps `drive: {PA0: 0}` / `{GPIO0: 0}` and `expect: {pin: {name, edge | level}}`.
    Renode: inputs through the monitor, outputs through a C# watcher (`engines/GpioWatch.cs`) wired in one
    platform description and writing a file. QEMU: Espressif's ESP32 GPIO model was empty (writes ignored),
    so the patch adds GPIO0..39 registers, edge/level interrupts to the interrupt matrix and a pin
    channel; timed inputs are sent at the start and applied at their exact virtual time. Verino's button
    example passes on BlackPill/Renode and ESP32/QEMU with twins; 5 ESP32 runs give identical traces.
    `checks/verino_examples.py` runs every Verino example scenario and its twin. Model interrupt lines
    (sensor data-ready) are left for S1-05.
- [x] **S1-05 Model set.** SSD1306 (I2C, framebuffer to PNG in the report), LIS3DH (I2C/SPI, data-ready
  pin), button, LED; each with host tests and a failing twin.
  - Done 2026-11-20: `ssd1306` (picture in the report as PNG, `expect: {display: {device, powered, lit,
    region, sha256}}`) and `lis3dh` (scaling per range and mode, data ready, `lines: {int1: PA3}` drives a
    board pin); button and LED are the GPIO steps of S1-04. `spikes/accel` (interrupt-driven read) and
    `spikes/oled` pass on both engines with twins. Found: the Verino SSD1306 driver's font loses glyph
    columns (docs/lessons.md).
- [x] **S1-06 Read LabWired device files.** Try an interpreter for LabWired's MIT `i2c_device` YAML
  (expression programs) behind Simora's bridge; keep it if BME280 from their file reproduces the same
  readings as Simora's model. Attribution per their licence.
  Result: kept. `simora/labwired.py` (`model: labwired.<file>`); BME280 and TMP117 load, 2 of 49 `i2c_device`
  files (`python -m simora.labwired --survey DIR`); the rest are refused by feature name. BME280 decodes
  identically (Bosch formulas) to Simora's model; Verino firmware passes on both engines.
- [x] **S1-07 Verino contract.** Verino C-01: `hwcheck.py --sim` promotes a driver from `report.json`;
  `pio run -t sim-board` writes `board.yaml` (C-02).
  Done in Verino (commit on its main, local): `hwcheck.py sim ... --driver`, `pins.py sim-board`; spike
  `spikes/bme280/scenario-esp32-verino-board.yaml` runs on a board file Verino wrote.
- [x] **S1-08 CI.** A GitHub Action that builds the patched QEMU once (cached), installs Renode and runs
  the scenarios; local only until publishing is approved.
  Done: `.github/workflows/ci.yml` (unit + scenarios, QEMU build cached by patch hash, reports uploaded) and
  `checks/ci.sh`, the same steps on one machine (5 min 24 s here, PASS). The workflow itself has never run on GitHub.

- [x] **S1-09 Network services in scenarios.** `network: user` on QEMU boards (done in the network spike);
  the runner hosts an HTTP stub and a small MQTT broker per scenario, with expectations on what the
  device sent (`expect: {http: {method: POST, path: /data}}`, `expect: {mqtt: {topic: ..., payload: ...}}`)
  and port forwarding for servers on the device (`request: {http: GET /status}`).
  - Done 2026-11-20: `services: {http: {routes: [...]}, mqtt: {}}` in the scenario; the runner hosts an
    HTTP stub and a small MQTT 3.1.1 broker (QoS 0/1, + and # filters, retained) on free host ports, and
    QEMU forwards them to fixed guest addresses (HTTP 10.0.2.100:80, MQTT 10.0.2.100:1883) with
    `guestfwd=...-cmd:` (one helper per connection, `simora/fwd.py`), so runs can go in parallel.
    `expect: {http: {...}}`, `expect: {mqtt: {...}}`, `send: {mqtt: {...}}`; the report lists what
    reached the services. Verino's net_http and net_mqtt examples pass with twins
    (`spikes/net-esp32/check.sh`). Requests to servers on the device: see S1-11.
- [x] **S1-11 Servers on the device.** Board `serve: [80]` (TCP ports of servers on the device), step
  `request: {http: {port, method, path, body, status, reply, within}}`: QEMU `hostfwd=tcp:127.0.0.1:<free>-:<port>`,
  the request runs in a thread while virtual time advances, connection attempts are retried until the server
  listens. Spike `spikes/net-esp32/sim/scenario-server.yaml` (firmware `-DNET_SERVER`, env `qemu_net_server`) with twin.
- [x] **S1-12 Files from the HTTP service.** A route with `file:` answers with the file's bytes (relative to
  the scenario), so an OTA update can be served; `checks/verino_examples.py` also builds the environments of
  served images. Used by Verino's `examples/ota` (C-18).
- [x] **S1-10 Link down/up.** `set: {net: {link: down}}` through QEMU's monitor (`set_link`), so reconnect
  logic is tested; the device sees "IP lost" and later "IP got" as with a lost access point.
  - Done 2026-11-20: step `link: down | up` (QEMU monitor on a unix socket, `set_link open_eth.0`).
    net_http's link scenario: down at 4 s, "NET lost" at 5.4 s (ESP-IDF polls the PHY about every
    second), up at 6 s, "NET back" at 8.4 s, requests resume; twin fails at step 3.

## Exit

BME280, SSD1306 and LIS3DH examples of verino-drivers pass their scenarios on BlackPill/Renode and
ESP32/QEMU in one CI job, with failing twins.
