# Simora progress report — 2027-01-02 — phase 49 phase end

## Summary
Three things that go wrong quietly on a real board are now seen in the simulator: an input that nothing drives (i.MX RT), a part that refuses a byte in the middle of a write, and a DS18B20 that is read before its conversion is over.
Main finding: on Renode a DS18B20's reset during its conversion was never seen, so an early read gave -0.06 C where the part and the other engines give 85 C; mended.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 49/01 | fd827db | An open input of the i.MX RT follows the pull of its pad |
| 49/02 | 4c90d07 | A refused byte ends a write on the nRF52840, the M031/M032 and the i.MX RT too |
| 49/03 | aacc81d | A DS18B20 that is read too early is told with both times, on all three engines, strict and `timing: warn` |
| 49/04 | this commit | Gate: full run, version 0.16.0 |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 1407 passed, 6 skipped | 1404 |
| Scenario pairs on Actions (run 53291312159) | 1457 right, 0 wrong | 1444 |
| Jobs of that run | 33 of 34 green; the page job found a fault of the workbench, see below | 34 of 34 |
| Parts tasks, pin checks, feature checks | 669, 1945 and 363 right, 0 wrong | the same |
| Models twin-checked / hardware-compared | 52 / 0 | 52 / 0 |

## New decisions
- None.

## Risks and open points
- The page job failed twice (hints, two examples): a page opened while closed ones still stopped their engines was refused and stayed empty. Mended (`Limits.place()`), measured with 8 pages, 4 at a time: 4 refused before, 0 now → the page job is green with it (53312604123).
- On the C5 and C6 an undriven input always reads 1 → closed emulator, docs/limits.md says so.

## Next
- Phase 50: 01 to 03 are done (a DHT's old value, the USCI's refused byte, the i.MX RT's UART with DMA); its full run is under way.
- Needed from the user: nothing; a CubeMX project of your own would open 46/04.
