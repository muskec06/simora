# Phase 38 / 04 — Two slow spots

**To do** (simora; measure both first, stop at one that has no cheap cause)
- An Arduino `delay()` on the nRF52840 reads a timer all the time: 1.4 s of it took 19 s. Find what each read costs in Renode.
- The workbench's power-cut test on a sketch that polls takes minutes: fewer cut points or shorter runs, with the same findings on the twins of phase 16 and 24.

**Done when:** both have a number before and after, and no scenario pair changed its result.
