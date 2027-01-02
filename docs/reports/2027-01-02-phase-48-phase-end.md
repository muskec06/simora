# Simora progress report — 2027-01-02 — phase 48 phase end

## Summary
Every driver of verino-drivers that can run on the ESP32-S3 and C5 now has a run of its own there, and the i.MX RT's UARTs take the time a real line takes.
Main finding: with the line's time in place, Verino's console on the i.MX RT turned out never to have set its rate (1.25 Mbaud instead of 115200); mended in Verino.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 48/01 | cd4a5aa | 47 drivers with evidence on the ESP32-S3 and 45 on the C5; the parts tasks on three more ESP32 modules |
| 48/02 | a716c25 | The i.MX RT's UART: a byte's time both ways, FIFO, overrun, idle line, RS-485 direction pin and baud check |
| 48/03 | this commit | Gate: full run, tables, version 0.15.0 |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 1404 passed, 6 skipped | 1402 |
| Scenario pairs on Actions (run 53277434034) | 1444 right, 0 wrong | 1399 |
| Parts tasks | 26 on the 3 new modules; the 23 boards still run | 26 on 23 |
| Pin checks | 1945 right, 0 wrong | same table |
| Verino feature checks | 363 right, 27 not on the chip | same table |
| 96 bytes at 9600 baud on the i.MX RT | 100.03 ms (formula 100) | no time at all |
| Models twin-checked / hardware-compared | 52 / 0 | 52 / 0 |

## New decisions
- None.

## Risks and open points
- 49/01 to 49/03 are in 0.15.0 but not in the full run; the names they touch ran on their own (run 53283546941) → the full run of 49/04.
- hc165 and hx711 are too fast for esp-emulator: no evidence on the C5 → driver_gaps.yaml says so.
- The i.MX RT's LPUART has no DMA requests, RTS or CTS; the reset value of CCM_CSCDR1 is from memory → on demand (T-060).
- `shift-digit` on the ESP32-C5 failed once in the run before this one; this run's result is not in yet.

## Next
- 49/04: full run and the gate of phase 49, then the plan of the next phase.
- Needed from the user: nothing; a CubeMX project of your own would open 46/04.
