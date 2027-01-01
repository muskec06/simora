# Phase 42: The supply falls, the clock is stretched

## Handoff notes

### phase-42/01 — done (c26613f)
- What exists: simora/engines/Stm32Supply.cs (`Supply()`, `Attach()`; PVD, EXTI line 16, power-down reset) on nine families, the ADCs' `Vdda`; analog pins outlive a chip reset.
- Run: `python3 -m simora run spikes/supply/sim/scenario-l476.yaml`
