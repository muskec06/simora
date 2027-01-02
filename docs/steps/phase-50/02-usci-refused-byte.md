# Phase 50 / 02 — The USCI's I2C refuses a byte too

**Goal:** the path written in 49/02 for the USCI unit of the M031/M032 (Numicro.cs) has run once.

**To do**
- spikes/nuvoton `bus.c` with the USCI: a write that a part refuses in the middle, and a twin that does not look at the flag.

**Done when:** the pair passes and the note "no scenario of its own" goes from STATUS and the limits.

**Out of scope:** PDMA with I2C.
