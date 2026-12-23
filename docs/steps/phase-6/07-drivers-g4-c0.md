# Phase 6 / 07 — Driver evidence on the G4 and the C0

**Goal:** the drivers that have evidence on the F4 and the nRF52840 have it on the STM32G474 and the STM32C071 too.

**To do**
- Environments and scenario pairs for the bus spikes on `nucleo_g474re`, then `nucleo_c071rb`, generated from the `l476` pairs
  (pattern: 05f). A driver that does not fit the C0 (24 KB RAM) gets a line in docs/limits.md, not a changed scenario.
- `checks/driver_evidence.py record-all` for both boards; the evidence goes to verino-drivers.
- Split into 07a (G4) and 07b (C0) if one session is not enough.

**Done when:** every new pair passes with a failing twin; the evidence is on verino-drivers' main; the full set is green on Actions.

**Out of scope:** new drivers, new models, the RT1064, ws2812 (ESP32 only).
