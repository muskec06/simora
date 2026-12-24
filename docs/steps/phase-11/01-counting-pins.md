# Phase 11 / 01 — Counting pins for the parts that count

**Goal:** an app that names `vr::Counter` or `vr::Encoder` finds its fan tachometer or knob on pins that can count, without the user choosing them.

**Seen:** the feature matrix asks Verino's solver for the roles itself. On the page a fan or an encoder gets the next free pins, and on the STM32,
C3 and nRF52840 the app then says "no timer" or "no PCNT".

**To do**
- When the app uses `vr::Counter` or `vr::Encoder`, parts of the kinds fan4 and encoder that have no fixed pins take the roles `counter`,
  `encoder_a` and `encoder_b` from the solver, together with the PWM of the same part.
- A pin chosen by hand that cannot count: the page says so before the build and names one that can.
- `checks/feature_matrix.py` then wires its parts as a user would, without its own solver call.

**Done when:** counter and encoder pass on every STM32 and ESP32 with PCNT through the page's own wiring.

**Out of scope:** counting in software; the nRF52840 (step 02).
