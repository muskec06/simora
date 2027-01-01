# Phase 43 / 01 — A warning before the power goes

42 can let the supply of every board fall. Verino has no word for it: an app that wants to save its count writes registers of its own for each chip (spikes/supply).

**To do** (verino, simora)
- `vr::power`: a callback when the supply falls below a level in millivolts, and whether it is low now. STM32 (PVD; the C071 has none), nRF52840 (power-fail comparator: off while flash is written), M031/M032 (brown-out
  detector), ESP32 family (the interrupt of ESP-IDF's detector, as far as its API lets an app in). A level that the chip does not have is an error, not a guess.
- spikes/supply uses it in place of the registers; a pair on every board that models the supply.

**Done when:** one source keeps its count over a falling supply on each of these boards, and the twin without the callback loses it.
**Out of scope:** how long the capacitors last; the C5 and C6 beyond a build (esp-emulator has no supply).
