# Simora — Project Document

> Design, architecture, formats, market. Written 2026-11-20 as the S0 design draft; not read end to end, grep the
> section. Current truth where they differ: DECISIONS.md, then STATUS.md. "Simora" was the codename "Tezgah" before
> 2026-11-27; the trademark and domain check (T-007) is open.

## 1. What it is

Simora runs unchanged firmware (an ELF or a flash image) on a simulated board: a microcontroller plus
the parts wired to it (sensors, displays, buttons, buses). A **scenario** file drives the parts over time
and states what must be seen; the run ends with a **machine-readable report**. People use it from the
terminal and CI; AI coding agents use it through the same CLI or an MCP server.

It grew out of phase C of Verino (the `sim` verification level). Verino is its first and best-supported
user, but Simora does not depend on Verino: firmware of ESP-IDF, STM32Cube
and Arduino runs without it (spikes/own, spikes/own-stm32: small apps
on the ESP32, S3 and C3 and on eight STM32 families; an STM32 runs at the clock its firmware sets). Zephyr runs on the nRF52840, STM32F411, G071 and i.MX RT1064 (spikes/own-zephyr); Rust was tried once: an Embassy app on the STM32F411, with its clock from the crystal.

### Goals

1. A driver or an app can be checked with no board on the desk, in seconds, the same way every time.
2. One scenario format and one report format for every chip and every engine.
3. Device models are register-level, small and written once; a model can be generated from a register
   description and checked against real hardware.
4. Money comes from a hosted service around the simulator (section 8; proprietary since T-015).

### Non-goals (for now)

- Writing a CPU emulator. Engines are reused (section 3).
- Cycle accuracy. Timing is good enough for firmware logic, protocols and timeouts, not for analogue
  behaviour or exact interrupt latency.
- A radio model of its own. On the ESP32, S3 and C3 the network is QEMU's Ethernet (T-012); their own Wi-Fi and BLE, and
  those of the C5 and C6, are esp-emulator's (T-039, docs/network.md).
- A browser circuit editor before there is demand for the CLI (S3 at the earliest).

## 2. Decisions

Moved to [DECISIONS.md](DECISIONS.md) (T-001 …).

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
| esp-emulator (Espressif) | closed program, licence of the binary not stated | ESP32-C6 (T-023) | 6/02: Verino boots; I2C, SPI, GPIO, ADC, LEDC, RMT with Simora's models; stops exactly on granted time (docs/lessons.md); DHT, DS18B20, HC-SR04, services on UART1; 03c: the workbench, keypad, multiplexer, TM1637, W5500 | HX711, 74HC165, CAN |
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

S0 result (docs/history/s0-findings.md): LabWired runs Verino's STM32 firmware with its own BME280 model but not
the ESP-IDF build; it is far ahead in chips and devices. The realistic edge is narrower: unmodified ESP-IDF
on QEMU with bus-level models, the same scenario on STM32, models checked on hardware. Recommendation:
S1–S2 as open infrastructure for Verino, decide on paid parts at the end of S2 with usage data.

## 8. Business model (to validate, not to build yet)

The open-core split below is the 2026-11 draft; the licence is proprietary since 2026-12-22 (T-015) and publishing is
deferred (T-014).

- Free and open: CLI, model format, basic models, scenario runner, local MCP server.
- Paid: hosted parallel runs for CI (minutes per seat), private model packs, team dashboard with run
  history and flaky-test detection, certified model packs for a chip family, support for companies.
- Later, if demand shows: education licence and a browser view (Turkish-language content is a niche
  where the maintainer can reach people first).
- Measure before building the paid side: GitHub stars and issues on the open core, CI usage by the Verino
  driver repo, a waitlist page.

## 9. Phases

| Phase | Name | Content | State |
| --- | --- | --- | --- |
| 0 | Spike | engines tried and chosen, first model on two engines (history/phase-0.md) | done |
| 1 | Core | formats, runner, report, first models, Verino's `sim` level (history/phase-1.md) | done |
| 2 | Engines and CI | STM32 and ESP32 families, buses, services, sleep, DMA (history/phase-2.md) | done |
| 3 | Workbench | live sessions, web page, assistant, parts, modem (history/phase-3.md) | done but for what waits |
| 4 | Consolidation | everything green in one command, known bugs, smaller modules (history/phase-4.md) | done |
| 5 | Hardware parity | the same firmware on boards and in Simora, models raised to hardware-compared (steps/phase-5/) | active; the runs need boards |
| 6 | MCU and driver range | every driver on every family; ESP32-C6, nRF52840, STM32G4/C0; new drivers (history/phase-6.md) | done |
| 8 | Strict chip setup | firmware that forgets a pin function or a clock fails as on the chip; loose ends (steps/phase-8/) | active |
| 7 | Product | accounts, plans, hosting, launch (old S3-06, S3-07) | deferred (T-014) |

## 10. Risks

- Incumbents (Wokwi on ESP32) and well-funded newcomers (Simantic) move faster; mitigation: the edge in
  section 7, small scope, reuse engines.
- Engine gaps (Renode DMA/ADC, QEMU peripheral coverage); mitigation: adapter, upstream fixes, own
  peripheral models where needed.
- Model drift from real parts; mitigation: rig parity checks, model versions in reports.
- GPL contamination; mitigation: T-003, licence check of every dependency.
- Time: this is one maintainer plus Claude sessions; S3 only after S1–S2 show use.
