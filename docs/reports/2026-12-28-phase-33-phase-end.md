# Simora progress report — 2026-12-28 — phase 33 phase end

## Summary
Simora runs firmware for Nuvoton's M031 and M032: UART, GPIO, timers, watchdog, I2C, SPI, ADC and PWM, by Nuvoton's own samples and by apps of ours.
PlatformIO starts a simulation with `pio run -t simulate`, and a PlatformIO platform builds for these chips. The full Actions run has 24 of 29 jobs green, four still going (this line is updated when they end);
the own-page job stopped at a wait of 240 s, which three power cuts of the Blue Pill project outlasted (246 s there), and passed alone with a longer one.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 33/01a, 01b, 02, 03 | b19d736 6909784 98db6d8 28d7365 | in the report of phase 31 |
| 33/04 ADC, PWM, page, gate | 094b994 | eight new pairs; the NuMaker-M032SE on the page for an own project |
| 32/01 QEMU without a compiler | 2c2502d 9360302 | meanwhile: a 14 MB archive with the licences and the source |
| 32/02 one command | f234ae9 156aa48 | meanwhile: a wheel, `simora setup`, `simora doctor` |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 52302349827) | 990, none failed | 960, none failed |
| Unit tests | 1258 passed, 6 skipped | 1251 passed, 6 skipped |
| Own projects on the page, with twins | 7 of 7 (run 52314202536) | 6 of 6 |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## New decisions
- None since T-051.

## Risks and open points
- Nuvoton's package since c314cbf (2026-08-28) sets no PWM level at zero and period: two of its samples make no wave by the manual (docs/lessons.md). Not tried on a board, not reported to Nuvoton.
- Not modelled: PDMA, I2C slaves and SMBus, USCI, USB, dual and quad QSPI (docs/limits.md).
- A sketch that always polls takes minutes under "power cuts" on the page on a small computer (246 s on Actions, 77 s here).
- Nothing has been compared with hardware → 5/03.

## Next
- 32/03 Windows and macOS, 32/04 the newcomer's trials and the gate.
- Needed from the user: where the wheel and the QEMU archive are served (before anybody else can use them); a first board.
