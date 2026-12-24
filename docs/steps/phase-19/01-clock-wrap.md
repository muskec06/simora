# Phase 19 / 01 — The clock after 49 days, in a scenario

**Goal:** a scenario starts shortly before millis() turns over (2^32 ms, 49.7 days) or micros() does (2^32 us, 71.6 minutes).

**To do**
- Key `clock: {millis_turns_in: 3s}` (or `micros_turns_in`): the firmware's own counters start there when main() begins (a jump in the middle would end
  the waits that are running), found by their symbols in the ELF: `uwTick` (STM32 HAL), Verino's `g_ms` (nRF52840,
  i.MX RT). Renode first; ESP32 family: esp_timer's 64-bit counter, or a line in docs/limits.md.
- An unknown symbol is an error that names it, never a silent no-op.
- A spike: `vr::Every`, `delay_ms()`, a timeout and a debounced button across the turn; the twin compares `millis() > end` and stops for 49 days.

**Done when:** the pair behaves on one STM32, the nRF52840 and the i.MX RT1064.

**Out of scope:** running 49 days of virtual time.
