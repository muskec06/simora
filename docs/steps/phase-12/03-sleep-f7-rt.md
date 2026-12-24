# Phase 12 / 03 — Sleep on the STM32F7 and i.MX RT1064

**Goal:** `vr::sleep` on the F767 and the RT1064, or a reason why not.

**To do**
- F767: STOP and STANDBY with the RTC wake-up timer (the F4's registers with PWR_CSR2 wake pins); Simora's F767 needs that PWR and RTC.
- RT1064: STOP mode with the SNVS or GPT timer and a pin; if it does not fit, split it to 03b.
- stm32-sleep scenarios on the F767 with their twins.

**Done when:** docs/features.md says "yes" for both, or limits.md says why not.

**Out of scope:** current measurement.
