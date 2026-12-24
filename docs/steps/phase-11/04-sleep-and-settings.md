# Phase 11 / 04 — Sleep and settings on the remaining chips

**Goal:** `vr::sleep` on the STM32 C0 and G4, `vr::Settings` on the F7 and the i.MX RT1064, or a reason why not.

**To do**
- Verino: STOP and STANDBY of the G4 (RTC wake-up timer as on the L4) and C0 (no RTC wake-up timer: check the reference manual first); Settings in
  the F7's flash sectors and in the RT1064's FlexSPI flash.
- Simora: what the power, RTC and flash models lack for it.

**Done when:** each cell of docs/features.md is "yes" or names a reason of the chip, not of Verino or Simora.

**Out of scope:** sleep on the F7 and RT1064.
