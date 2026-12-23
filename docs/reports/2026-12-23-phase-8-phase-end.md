# Simora progress report — 2026-12-23 — phase 8 phase end

## Summary
A bus now works only if the firmware set the chip up for it: pins, and on most chips the unit's clock, on the STM32, i.MX RT1064, nRF52840,
ESP32, S3 and C3. Both unexplained failures have a cause: one was a scenario, the other a timing fault in Verino's DHT driver.
Main finding: before this phase nearly every setup mistake we tried passed in simulation.

## Finished steps (since the interim report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 05 ESP32 pins | 2291507 | I2C and SPI signals must reach pins; GPIO34 to 39 drive nothing; two faults of HSPI's own chip select fixed |
| 06 loose ends | d199fc5 | two rare failures explained, every driver but ws2812 on the F767 and L476, models compiled once for servers |

## Measurements
| Metric | Value | Previous (interim / phase 6 end) |
| --- | --- | --- |
| Unit tests | 612 passed, 6 skipped | 609 / 599 passed |
| Scenarios and twins that behave as they must | 568 of 568 pairs (Actions run 51435474011, d199fc5) | 535 of 541 / 532 of 532 |
| Driver matrix | 42 drivers on 11 families, 7 gaps, each with a reason | F7 had 4 drivers |
| DHT22 reads that failed on the ESP32-S3 (stress firmware) | 0 of 1000 | 9 of 1000 before the driver fix |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- None since T-025.

## Risks and open points
- Nothing has been compared with hardware → 5/03. The setup checks follow reference manuals and vendor data only.
- Not checked: the ESP32-C6 (closed emulator), clock gates and UART pins on the ESP32 family, pull-ups anywhere (docs/limits.md).
- The F767 had two engine faults that only the new pairs showed; its ADC is still not modelled, and its platform is hand-written.
- Verino's `set_mode()` is slow on the ESP32 (81 us measured in simulation); drivers with tight timing must not release a line with it.

## Next
- No step is open. 5/03 waits for a board; phase 7 (accounts, plans, launch) stays deferred (T-014).
- Options for a next phase: more chips (for example STM32H7 or RP2040, not examined yet), ADC on the F767 and STOP/standby gaps, or the
  workbench's first-use experience.
- Needed from the user: which direction, or a first board (ESP32, ESP32-C3 or BlackPill F411) with one sensor.
