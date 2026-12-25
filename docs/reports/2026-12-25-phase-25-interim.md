# Simora progress report — 2026-12-25 — phase 25 interim

## Summary
A whole private firmware for the ESP32-S3 (two cores, PSRAM, vibration sensor at 26.667 kHz, analog channel at 51.2 kHz, not made with Verino) now runs unchanged in
its drivers: it learns a healthy signal, stays quiet on it and tells both faults. On the way the S3's core ticks, the flash size, a vibration sensor and signals that
follow a formula or a recording were added. Main finding: two of the four gaps were timing faults that only a sampling firmware shows.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 25/02 two cores in time | 9589dcb | the S3's second core ticks half a period later, as ESP-IDF sets it; 2515 lost pieces of vibration became 0 |
| 25/03 IIS3DWB and signals | ce84156 | the sensor at its full rate; any input of a model follows tones, noise or a file |
| 25/04 analog signals | 5a61864 | ADC pins too, each sample at its own time, on eight boards |
| 25/05 whole firmware | caf0959 | learning, faults, unplugging, power cuts, watchdog and console seen in one firmware |

## Measurements
| Metric | Value | Previous (phase 24 end) |
| --- | --- | --- |
| Unit tests | 891 passed, 6 skipped | not in that report |
| Scenarios and twins that behave as they must | 829 of 829 pairs (7d34f92, before 25/03); after that only the affected ones: 89 of 89 (51835452722) | 815 of 824 |
| ADC at 51.2 kHz: 50 Hz and 150 Hz read / set | 1000 and 299 to 300 mV / 1000 and 300 mV | a DMA frame of equal samples |
| Models twin-checked / hardware-compared | 49 / 0 | 48 / 0 |

## New decisions
- None.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- ESP-IDF gives 52083 Hz on the S3 and C3 when 51200 is asked; firmware that trusts the asked rate is 1.7 % off → told to the owner.
- The short learning of 25/05 is not the days the product takes; behaviour over days was not run.

## Next
- 25/06: full run, phase report, the next phase's steps.
- Needed from the user: a first board with the vibration sensor; whether the Verino repositories stay public; merged branches deleted.
