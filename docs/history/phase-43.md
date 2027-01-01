# Phase 43: The app that is warned, the bus that is held

## Handoff notes

### phase-43/04 — done (3f72aa7)
- What exists: example `keeps_count` on 21 boards (simora/appexamples.py; its twin in checks/example_try.py), the tool `supply` (simora/bench.py, agent.py), the check `{supply: 2.3, then: s}` in simora/evals.py, task pulse-meter with its broken app.
- Run: `python3 checks/example_try.py --examples keeps_count --boards esp32c3`; `python3 -m simora eval --selftest --tasks pulse-meter`
- Round 28 (docs/evals/2027-01-01-r28.md): Haiku 4 of 4, pulse-meter among them; the prompt names `vr::power` and the simulator's Wi-Fi.

### phase-43/03b — done (07de04a)
- What exists: QEMU patch 0042 (`Z <unit> <line> <pulses> [<addr> <bytes> <ns>]`), `holds()` with both modes for every I2C unit but the C5's and C6's; spikes/faults `-stuck` and `-halted` on the ESP32 and C3.
- Verino's I2C on the ESP32 family waits 13 or 25 ms for a stretched clock (verino fcb5d57); ESP-IDF's 2 ms ended such reads.
- Run: `python3 -m simora run spikes/faults/sim/scenario-esp32c3-halted.yaml`
- Open: the S3's units share the code but have no scenario of their own; the STM32's TIMEOUTR.

### phase-43/03a — done (e17ae8f)
- What exists: `fault: {rh: {mode: stretching, after_bytes: n, for: 3ms}}`, `Within`/`Room` in I2cHold.cs, `mode_of()` and `text()` in simora/faults.py, `hold_bus(..., within)`; `-halted` pairs on seven boards.
- Run: `python3 -m simora run spikes/faults/sim/scenario-blackpill-halted.yaml`
- Open: stretching with the DMA of an STM32.

### phase-43/02 — done (dea0600)
- What exists: `SimoraNumicroAcmp` in simora/engines/Numicro.cs (both comparators, wake, window, latch, timer capture), spikes/nuvoton acmp-* and tm-acmp.
- Run: `python3 -m simora run spikes/nuvoton/sim/scenario-acmp-wake.yaml`

### phase-43/01 — done (verino af6e028)
- What exists: `vr::power::warn(mv, on_fall)`, `fell()`, `low()`, `level_mv()` in verino's src/verino_power.h and src/power.cpp; examples/power on 13 boards with twins.
- Run: `python3 -m simora run ../verino/examples/power/sim/scenario-esp32c3.yaml`
