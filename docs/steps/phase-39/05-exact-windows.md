# Phase 39 / 05 — `within` to the millisecond

A run goes in slices of 100 ms. The window of a step begins at the end of the slice that met the step before, and is judged after a whole slice: up to 200 ms late.
In 39/01 an edge 323 ms after the one before passed a `within: 206ms`. A deadline in a scenario is weaker than it reads.

**To do** (simora)
- Measure first: which steps of the existing scenarios are met later than their window says, by the times the report already has (pin edges and UART lines have exact times).
- A match later than the window fails; the window begins at the time of the match before it where that time is known. `at:` stays as it is.
- Scenarios that only passed by the old slack get a window from the model or the data sheet, each with its reason.

**Done when:** a pair whose deadline is missed by 20 ms fails on QEMU, esp-emulator and Renode, and a full run is green.
