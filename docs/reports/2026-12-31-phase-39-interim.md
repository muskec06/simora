# Simora progress report — 2026-12-31 — phase 39 interim

## Summary
The CPU of an STM32 or Nuvoton board runs at the clock that the firmware sets, and a project without Verino gets more help: a software I2C bus in the page, the bus
and chip select of a missing SPI part on every engine, and the pins of an app that starts the chip again and again. The pin scan's check runs on Actions now.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 39/01 speed follows clock | f51009e | Work of 200 ms is 200 ms at the full clock and at half of it; `board.mips` works on every Renode board |
| 39/02 software I2C in the page | 1019f0f | "By hand" as a bus of an own project, with the two likely pins proposed |
| 39/03 missing SPI part | 4b82b5f, d3c457b | Bytes that no part gets are counted per pin that is low, on Renode, QEMU and esp-emulator |
| 39/04 pin scan | dd5a435 | A chip that restarts at once is looked at 300 times within a round of its firmware |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests (Simora) | 1315 | 1304 (phase 37 interim) |
| Scenarios and twins that behave as they must (Actions, 39/01) | 1148 of 1155 pairs; the 7 mended and run again here, 19 pairs ok | 1150, none failed |
| Firmwares whose pins are told right | 26 of 26 (here) | 14 boards by hand, one of them (F767) failing |
| Time to find the bus of an app that restarts at once, C6 | 1.2 s, found | 8.6 s, not found |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## New decisions
- None.

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- 39/02 to 39/04 have had runs of the affected scenarios only → the full run at the gate (39/06).
- The deadline of a `within` is up to 200 ms longer than it reads → 39/05.
- An app that restarts at once is slow on Renode, 50 ms of computer time for each start → open, no step yet.

## Next
- 39/05 exact windows, 39/06 gate with a full run and version 0.7.0.
- Needed from the user: nothing now.
