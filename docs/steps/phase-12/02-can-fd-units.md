# Phase 12 / 02 — CAN on the STM32G4

**Goal:** `vr::Can` on the STM32G474 (FDCAN, classic frames), as on the F4, L4, ESP32 and i.MX RT1064.

**To do**
- Verino: FDCAN message RAM and bit timing in the STM32 backend; pins in the board map; `vr::Can` example on the G474.
- Simora: an FDCAN model on the same CAN bus as the others, with clock and pin checks (T-025).
- The CAN scenarios on the G474 with their twins.

**Done when:** the CAN row of docs/features.md says "yes" for the G474.

**Out of scope:** CAN FD frames (64 bytes, bit rate switch).
