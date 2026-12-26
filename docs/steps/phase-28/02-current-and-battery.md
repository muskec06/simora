# Phase 28 / 02 — Average current and battery life

**Goal:** a run estimates the average current and how long a battery lasts, and fails when that is shorter than the scenario asks.

**To do**
- Typical currents of each chip's states from its data sheet, with table and page beside the number; never typed from memory. A state whose current the
  data sheet does not give is "not known".
- The parts: current in sleep and at work from their data sheets, by the state of the model (a BME280 in forced or normal mode, a display on or off).
- Scenario key for the battery (capacity, days it must last), report with the share of each chip state and part, largest first.
- Twins: a sensor left in normal mode; an app that waits with a delay where it could sleep.

**Done when:** the estimate of three rhythms equals the formula from the same table; each twin fails and names the part or state that costs most.

**Out of scope:** regulators, leakage of the board, peaks and voltage drop, ageing and temperature of the battery (docs/limits.md). It is an estimate from data sheets,
not a measurement.
