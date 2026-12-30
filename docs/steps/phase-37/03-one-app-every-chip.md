# Phase 37 / 03 — One app for every chip, held by a check

**To do** (verino)
- `button` and `sleep` take their pins from boards/<board>/pins.h; `settings` calls `vr::restart()`, which exists, instead of four SDK headers.
- A rule in design_check.py: no chip `#if` and no `n * 16 + m` in examples/*/src; the network examples (Wi-Fi or W5500) are the written exception.
- `using namespace vr;` in an application: allowed and compiled by a test on the host, one ESP-IDF, one STM32 and the M032 build; documented as clashing with the
  Arduino layer. Core, drivers and what the assistant writes keep `vr::`.

**Done when:** the rule fails on the old `button`; the three examples pass on every board they have, with twins.
