# Simora progress report — 2026-12-25 — phase 24 phase end

## Summary
Simora counts flash erases and says how long the flash lasts, tries updates over the air that are interrupted, and `simora stress` finds an app that loses what it keeps
when the power goes at an erase. The full run had one failing job: the new update scenarios could not be built from a fresh checkout, because two settings files were
ignored by git. That is fixed. Phase 25 has begun: a whole firmware that is not made with Verino, with real signals.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 24/04 gate | 223bc88 | full run 51786814067, update scenarios again in 51797621968 and here |
| 25/01 flash size and console | dd7d30e | the flash as large as the firmware asks for; a scenario types on the console |

## Measurements
| Metric | Value | Previous (phase 23 end) |
| --- | --- | --- |
| Scenarios and twins that behave as they must | 815 of 824 pairs (3f3d748); the other 9 after the fix, see below | 801 of 801 |
| Part tasks | 539 of 539, 7 not offered | the same |
| Verino features on 24 boards / pin checks | 289 yes, 23 refused / 1804 of 1804 | the same |
| `simora stress`, kinds of app / that keep a number / workbench examples | 20 of 20 / 6 of 6 / 16 of 16 | 20 of 20 / 6 of 6 (local) / 16 of 16 |
| Models hardware-compared | 0 | 0 |

The 9 pairs: 7 passed on Actions (51797621968); the 2 of a hanging new version stopped there because the check did not build the image that only the twin serves.
With that fixed all 9 passed in this session.

## New decisions
- T-042: phase 25 runs a private firmware unchanged; nothing of it enters this repository.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- A private dual-core firmware lost samples in the ESP32-S3's simulation; the cause is open → 25/02.
- Flash wear is not seen on esp-emulator (ESP32-C5, C6).

## Next
- 25/02: two cores that keep their time. Then the IIS3DWB sensor and signals from a file.
- Needed from the user: a first board with one sensor; whether the Verino repositories stay public; the merged branches on GitHub deleted.
