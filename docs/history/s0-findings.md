# S0 findings (2026-11-20)

Question of S0: can one device model and one scenario serve two engines, and which engines should S1 use?
Answer: yes. The BME280 model in `models/` and the same scenario steps pass on STM32 (Renode) and ESP32
(QEMU), each with a failing twin (`spikes/bme280/check.sh`). LabWired, tried as a third engine, runs the
STM32 firmware but not the ESP-IDF firmware.

Test firmware everywhere: Verino's BME280 driver, unchanged, printing one reading every 500 ms.

## Engines side by side

| | Renode 1.15.3 | Espressif QEMU 9.2.2 + Simora patch | LabWired 0.26.0 |
|---|---|---|---|
| Licence | MIT | GPL-2.0 (patch GPL, separate process) | MIT core; hosted parts paid |
| STM32F411 (Verino, HAL) | runs | — | runs |
| ESP32 (ESP-IDF 6.1) | — | runs, unmodified flash image | crashes at step 19 725 (ROM/IDF functions are emulated per symbol; its docs say arbitrary ESP-IDF builds do not boot yet) |
| I2C | reads need read-ahead; no stop condition | correct, real start/stop | correct (own model) |
| External device model (Simora's) | yes: C# peripheral compiled at load, socket | yes: patch adds bridge per chardev | no bus-level hook (its co-simulation exchanges scalar signals per time step) |
| Own device library | few sensors | TMP105 only | 131 declarative device models (BME280, SSD1306, ...) |
| Exact time slices | `RunFor` | patch adds `simora-clock` (stops ~0.5 ms late, reports real stop time) | cycle-based triggers in scripts |
| Timed inputs | via runner | via runner | `stimuli:` with `after_cycles` (cycles, not seconds) |
| Speed, BME280 scenario | 2.1 s virtual / 8.1 s wall (3.5 s start-up) | 3.4 s virtual / 3.6 s wall | ~1 s virtual / 24.8 s wall (busy-polling firmware; idle fast-forward does not help it) |
| Known gaps hit | SPI TX DMA, UART DMA, F4 ADC, I2C read path | none in this test; `-device` cannot reach the I2C buses | ESP32 classic boot |

Effort to add a bus device to Simora once the bridge exists: one YAML register file and a behaviour
class (`models/bme280.*`: 26-line YAML, ~100 lines of Python); the same file serves all engines.

Effort for the bridges: Renode 80 lines of C# (no rebuild); QEMU 278 lines of C plus a 3.5-minute build
(`simora/engines/qemu-build.sh`).

## Decisions (recorded in docs/design.md)

- **T-009 ESP32 runs on QEMU** (Espressif fork + Simora patch). It is the only one of the three that boots
  an unmodified ESP-IDF 6.1 image.
- **T-010 STM32 runs on Renode for now.** LabWired is the alternative for STM32 when its breadth matters;
  its speed on busy-polling firmware (~25x slower than real time here, against ~2x for Renode after a 3.5 s start-up) makes it the second choice for CI.
- **T-011 LabWired is both a rival and a source.** It sells the same promise (deterministic runs for CI
  and AI agents, hosted service, MCP) with far more chips and devices. Its device descriptions are MIT
  YAML with expression programs; S1 checks whether Simora can read them (S1-06) instead of writing those
  models again.

## What this means for the product (recommendation, not decided)

The plan's edge (docs/design.md section 7) needs narrowing:

- Breadth of chips and devices: LabWired is far ahead and growing; competing there is not realistic.
- ESP32 in a browser and paid CI minutes: Wokwi is established, with Espressif's support.
- What is left and real: **unmodified ESP-IDF on QEMU with bus-level models in any language, the same
  scenario on STM32, and models checked against hardware through Verino's rig.** That serves Verino well;
  whether people pay for it is not known.

Recommendation: build S1 as open infrastructure for Verino (its `sim` level), publish it when S2 is ready,
and measure interest (stars, issues, users of the GitHub Action) before building anything paid. Revisit the
business model at the end of S2 with that data.

## Not done in S0

- SPI and GPIO bridges (S1).
- `-icount` on QEMU for exact determinism and speed (S1-02).
- A newer Renode (1.16) to see whether the I2C and DMA gaps are fixed.
