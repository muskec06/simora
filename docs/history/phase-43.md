# Phase 43: The app that is warned, the bus that is held

## Handoff notes

### phase-43/02 — done (dea0600)
- What exists: `SimoraNumicroAcmp` in simora/engines/Numicro.cs (both comparators, wake, window, latch, timer capture), spikes/nuvoton acmp-* and tm-acmp.
- Run: `python3 -m simora run spikes/nuvoton/sim/scenario-acmp-wake.yaml`

### phase-43/01 — done (verino af6e028)
- What exists: `vr::power::warn(mv, on_fall)`, `fell()`, `low()`, `level_mv()` in verino's src/verino_power.h and src/power.cpp; examples/power on 13 boards with twins.
- Run: `python3 -m simora run ../verino/examples/power/sim/scenario-esp32c3.yaml`
