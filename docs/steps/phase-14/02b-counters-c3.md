# Phase 14 / 02b — Counters on the ESP32-C3

**Goal:** `vr::Counter` and `vr::Encoder` work on the ESP32-C3, the last feature gap that software can close.

**To do**
- Verino: the i.MX RT's interrupt counting shared with the ESP32-C3 (change 0029); the pin solver accepts the roles.

**Done when:** the features counter and encoder and the task fan-tach pass on the C3 boards, each with its twin.

**Out of scope:** the hardware counters of the i.MX RT (QTimer).
