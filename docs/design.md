# Simora — design

Status: draft 0.1, 2026-11-20. Name: "Simora" (chosen 2026-11-27, formerly the codename "Tezgah"). It is both the
project and the planned commercial name; the trademark and domain check (T-007) is still open and must be done
before the first publication.

## 1. What it is

Simora runs unchanged firmware (an ELF or a flash image) on a simulated board: a microcontroller plus
the parts wired to it (sensors, displays, buttons, buses). A **scenario** file drives the parts over time
and states what must be seen; the run ends with a **machine-readable report**. People use it from the
terminal and CI; AI coding agents use it through the same CLI or an MCP server.

It grew out of phase C of Verino (the `sim` verification level). Verino is its first and best-supported
user, but Simora does not depend on Verino: it runs Arduino, ESP-IDF, STM32Cube, Zephyr or Rust firmware
alike.

### Goals

1. A driver or an app can be checked with no board on the desk, in seconds, the same way every time.
2. One scenario format and one report format for every chip and every engine.
3. Device models are register-level, small and written once; a model can be generated from a register
   description and checked against real hardware.
4. The open core is useful alone; money comes from a hosted service around it (section 8).

### Non-goals (for now)

- Writing a CPU emulator. Engines are reused (section 3).
- Cycle accuracy. Timing is good enough for firmware logic, protocols and timeouts, not for analogue
  behaviour or exact interrupt latency.
- Wi-Fi / BLE radio simulation. The network itself is simulated over QEMU's Ethernet (T-012,
  docs/network.md); radios stay out of scope.
- A browser circuit editor before there is demand for the CLI (S3 at the earliest).

## 2. Decisions

| Id | Decision | Why |
|---|---|---|
| T-001 | Separate repository and product; Verino uses it only through the CLI and the report format | the sim can serve every framework; Verino's repo stays small and permissive |
| T-002 | Engines are reused behind an adapter: Renode, Espressif QEMU, LabWired are candidates; S0 picks | a CPU core plus peripherals is years of work that already exists |
| T-003 | Engines run as separate processes, spoken to over their own protocol (monitor, socket, gdb) | keeps a GPL engine (QEMU) out of Simora's own code |
| T-004 | Device models are register files with behaviour hooks, described in YAML and written in C++ or Python; one model serves every engine through the adapter | models are the product's lasting value; they must not be tied to one engine |
| T-005 | Open core (permissive licence, Apache-2.0 planned) + paid hosted service | builds a model community and lets Verino use it; matches how the market pays (section 8) |
| T-006 | AI agents first: every command has a JSON output, failures say what to change, an MCP server wraps the CLI | the product is used by agents as much as by people |
| T-007 | Name chosen: Simora (2026-11-27, was Tezgah); trademarks and domains are checked before publishing | "simulator for AI agents" names are crowded (section 7) |
| T-008 | Hardware test rig (HIL) stays in Verino for now; Simora only reads its results for model parity | the rig needs boards and wiring; the sim does not |
| T-009 | ESP32 runs on Espressif QEMU with Simora's patch (I2C bridge, run control) | S0: the only engine tried that boots unmodified ESP-IDF 6.1 (docs/s0-findings.md) |
| T-010 | STM32 runs on Renode for now; LabWired is the second choice | S0: both run Verino's STM32 build; Renode ran it ~11x faster (6x counting start-up) |
| T-011 | LabWired is treated as rival and as a source: S1 tries to read its MIT device files | it has 131 device models; writing them again is waste |
| T-012 | ESP32 networking is simulated through QEMU's Ethernet (open_eth), not Wi-Fi; Verino hides the bring-up behind one call | QEMU has no Wi-Fi radio; everything above esp_netif is the same code (docs/network.md) |

## 3. Architecture

```
scenario.yaml ─┐
firmware.elf ──┼─> simora run ──> engine adapter ──> engine process (Renode | QEMU | LabWired)
board.yaml ────┘        │                 ▲               │ CPU + on-chip peripherals
                        │                 └─ bus bridge ◄─┘ I2C / SPI / UART / GPIO / ADC traffic
                        │                       │
                        │                 device models (BME280, SSD1306, button, ...)
                        ▼
                  report.json (+ trace.vcd, uart.log)
```

- **Board file** (`board.yaml`): which chip, which engine platform, which parts on which pins and bus
  addresses. Verino can generate it from `verino.yaml` and the solved pins.
- **Engine adapter**: starts the engine, loads the firmware, routes bus traffic between the engine's
  peripheral and Simora's device models, advances virtual time, collects UART output and GPIO edges.
  - Renode: peripherals attached through its Python/C# peripheral API or an external socket peripheral.
  - QEMU (Espressif fork for ESP32): an I2C/SPI bridge device on a chardev socket.
  - LabWired: to be evaluated in S0 (MIT, Rust, has its own descriptors).
- **Device model**: a register file (address, width, reset value, read-only bits) generated from YAML,
  plus hooks in code for behaviour (measurement start, FIFO, interrupt line). The same model runs in
  Verino's native tests, which already use register-file I2C devices.
- **Scenario runner**: a timeline of stimuli (set temperature at t = 2 s, press a button, send a UART line)
  and expectations (a UART line matching a pattern before t = 5 s, a pin edge, a bus transaction).
- **Report**: pass/fail per expectation, the first failing step, bus traces near the failure, run time
  and engine/model versions, so an agent can act on it without reading logs.

## 4. Formats (first drafts, fixed in S1)

Fixed in S1-01 as JSON Schema (format 1): `schemas/scenario.schema.json`, `schemas/board.schema.json`,
`schemas/report.schema.json`. `python -m simora check` validates a scenario and its board against them and
against the model files. The examples below were the S0 drafts; the schemas are authoritative.

Scenario:

```yaml
board: boards/blackpill-bme280.yaml
firmware: .pio/build/blackpill/firmware.elf
timeout: 10s
steps:
  - at: 0s
    set: {bme280: {temperature_c: 25.0, pressure_pa: 100650, humidity_pct: 55.0}}
  - expect: {uart: "T=25.0", within: 3s}
  - at: 4s
    set: {bme280: {temperature_c: 31.5}}
  - expect: {uart: "T=31.5", within: 2s}
  - expect: {i2c: {device: bme280, write: [0xF4, 0x27]}}   # mode register set at least once
```

Report (`report.json`):

```json
{"simora": "0.1.0", "engine": "renode-1.15.3", "board": "blackpill-bme280",
 "result": "fail", "time_virtual_s": 5.0, "time_wall_s": 1.9,
 "steps": [{"n": 2, "expect": "uart T=25.0", "result": "pass", "at_s": 1.21},
           {"n": 4, "expect": "uart T=31.5", "result": "fail",
            "seen": ["T=25.0", "T=25.0"], "hint": "no new measurement after 4 s: forced mode needs a new F4 write"}],
 "models": {"bme280": "0.1.0"}}
```

Device model (YAML part):

```yaml
name: bme280
bus: {i2c: [0x76, 0x77]}
registers:
  - {addr: 0xD0, name: id, reset: 0x60, access: ro}
  - {addr: 0xF4, name: ctrl_meas, reset: 0x00}
  - {addr: 0xF7, name: data, size: 8, access: ro}
inputs: {temperature_c: 25.0, pressure_pa: 101325, humidity_pct: 50.0}
behaviour: bme280.py        # computes raw readings from inputs, using the datasheet compensation in reverse
```

## 5. Relation to Verino

- Verino keeps the `sim` verification level. A driver reaches `sim` when its example passes a Simora
  scenario; the level reads `report.json` only.
- Verino's register-file native devices and `regs.yaml` are the seed of Simora's model format; the
  BME280 model values already checked there (25.0825 °C, 100 653.27 Pa, 55.0007 %) become Simora's first
  golden test.
- Verino's `tests/renode` stays in Verino as a regression test of its STM32 backend; a copy is the S0
  starting point here (`spikes/renode-stm32`).

## 6. Engines: what is known

| Engine | Licence | Chips of interest | Known from Verino | Open question for S0 |
|---|---|---|---|---|
| Renode 1.15.3 | MIT | STM32F4, many Cortex-M | runs Verino's STM32 code: SPI loop, UART RXNE, timer IRQ (8/8); no SPI TX DMA, no UART DMA, no F4 ADC; I2C reads need a read-ahead bridge, no stop condition (docs/lessons.md) | external models work over a socket (S0-02, C# peripheral compiled at load time); newer version's coverage |
| QEMU (Espressif fork) | GPL-2.0 | ESP32, S3, C3 | S0-04: ESP-IDF 6.1 + Verino boot; I2C/SPI/UART/GPIO/LEDC/RMT/PCNT/TWAI modelled; Simora patch adds an I2C bridge and exact run control (docs/lessons.md) | SPI bridge, S3/C3 machines, `-icount` determinism |
| LabWired | MIT core, hosted parts closed | STM32L476, RP2040, nRF52840, ESP32 | not yet run | descriptor format, model API, fidelity, could it be the engine instead of a rival |

## 7. Market

- **Wokwi**: browser simulator, ESP32 strongest, Espressif ships an `idf-wokwi` integration. Free for open
  source; paid plans sell private projects, fast-build and CI minutes and the VS Code licence.
- **LabWired** (2026): MIT-licensed core in Rust, Cortex-M / RISC-V / Xtensa, MCP server, CI focus; paid
  hosted infrastructure. Closest to this plan.
- **Simantic** (YC F26): firmware simulator for AI agents, own engine, virtual boards over an API plus CI.
- **Cirkit Designer**: ESP32-S3 simulator in the browser (WebAssembly) with a circuit canvas.
- Classic: SEGGER Ozone-Sim, IAR C-SPY simulator (CPU only, little peripheral simulation), Proteus.

Conclusion: "a simulator that AI agents can call" is no longer a gap on its own. Simora's edge has to come
from what the others lack:

1. **Models with proof.** Each model is generated from a register description and checked against the
   real part on the rig (Verino's `hardware` level); the report says which model version was checked on
   which hardware. A driver catalogue with sim-and-hardware evidence per driver.
2. **The whole flow, not only the run.** Pins → code → scenario → report → fix, driven by Verino's tools;
   later the code-based PCB work, so one description yields board, firmware and test.
3. **STM32 and ESP32 with one scenario**, including CubeMX projects (Verino already imports them).
4. **Local first.** The open CLI runs fully offline; the paid service adds speed and scale, not lock-in.

S0 result (docs/s0-findings.md): LabWired runs Verino's STM32 firmware with its own BME280 model but not
the ESP-IDF build; it is far ahead in chips and devices. The realistic edge is narrower: unmodified ESP-IDF
on QEMU with bus-level models, the same scenario on STM32, models checked on hardware. Recommendation:
S1–S2 as open infrastructure for Verino, decide on paid parts at the end of S2 with usage data.

## 8. Business model (to validate, not to build yet)

- Free and open: CLI, model format, basic models, scenario runner, local MCP server.
- Paid: hosted parallel runs for CI (minutes per seat), private model packs, team dashboard with run
  history and flaky-test detection, certified model packs for a chip family, support for companies.
- Later, if demand shows: education licence and a browser view (Turkish-language content is a niche
  where the maintainer can reach people first).
- Measure before building the paid side: GitHub stars and issues on the open core, CI usage by the Verino
  driver repo, a waitlist page.

## 9. Roadmap

| Stage | Content | Exit |
|---|---|---|
| S0 spike | Renode STM32 + external BME280 model; ESP32 on QEMU + the same model; LabWired tried on the same app; engine choice recorded | one model file passes the same scenario on two engines, or the reason it cannot |
| S1 core | formats fixed, `simora run`, JSON report, models: BME280, SSD1306, LIS3DH, button, LED; Verino `sim` level wired | Verino driver examples reach `sim` in CI |
| S2 CI | GitHub Action, MCP server, run history; public name chosen; first publication (needs the maintainer's approval) | the Verino driver repo re-checks every driver nightly |
| S3 product | hosted runner, paid plans, maybe browser view | first paying users |

## 10. Risks

- Incumbents (Wokwi on ESP32) and well-funded newcomers (Simantic) move faster; mitigation: the edge in
  section 7, small scope, reuse engines.
- Engine gaps (Renode DMA/ADC, QEMU peripheral coverage); mitigation: adapter, upstream fixes, own
  peripheral models where needed.
- Model drift from real parts; mitigation: rig parity checks, model versions in reports.
- GPL contamination; mitigation: T-003, licence check of every dependency.
- Time: this is one maintainer plus Claude sessions; S3 only after S1–S2 show use.
