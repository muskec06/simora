# Simora progress report — 2026-12-25 — phase 19 phase end

## Summary
Two kinds of fault that a bench does not show can now be run: the millisecond clock turning over after 49.7 days, and RAM that holds anything after
power-up. The first found a bug in Verino (its wall clock fell back by 49.7 days without a synchronisation), fixed. The second is on by default on Renode boards.
The full run found a bug in Simora's own ESP32-C6 adapter, fixed as well.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 19/01 the clock in a scenario | ff4852d | `clock: {millis_turns_in: 3s}`; `SIMORA_CLOCK` for a whole run; three chips with twins |
| 19/02 Verino across the turn | a954092 | Verino d4dca9d: wall clock, DHCP leases over 40 days |
| 19/03 random RAM | a954092 | simora/engines/RamFill.cs, spikes/cold-start with twins on three chips |
| 19/04 gate | see STATUS | full run 51691221337; esp-emulator messages read whole (1b8e52c) |

## Measurements
| Metric | Value | Previous (phase 18 end) |
| --- | --- | --- |
| Scenarios and twins that behave as they must | 682 of 682 pairs, first attempt (1b8e52c) | 676 of 676, one in the second attempt |
| Pairs run across the turn of the clock | 167 on Renode boards (36 examples, 131 driver spikes) | 0 |
| Part tasks | 495 of 495, 5 not offered | the same |
| Verino features on 23 boards / pin checks | 267 yes, 9 refused / 1759 of 1759 | the same |
| `simora stress`, five kinds of app / workbench examples | 20 of 20 / 16 of 16 | the same |
| ESP32-C6 runs that ended in a false "closed its socket" under heavy load | 0 of 160 after the fix | 1 of 80 |
| Models hardware-compared | 0 | 0 |

## New decisions
- T-037: phase 20 brings the failures of phases 16 to 19 to the ESP32 family, where Verino runs on ESP-IDF's drivers.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- `SIMORA_CLOCK` has no effect on the ESP32 family: 62 more pairs of those runs passed with the usual clock and prove nothing about the turn → 20/02.
- The single ESP32-S3 start error of phase 18 was never explained for certain; it did not come back in 160 runs under load.

## Next
- 20/01 every driver with its part failing on ESP-IDF's I2C and SPI, 20/02 the clock turn, 20/03 random RAM.
- Needed from the user: a first board with one sensor; the publishing decision.
