# Phase 49 / 01 — An open input of the i.MX RT reads what its pad says

**Goal:** a button without a part on it, or with a forgotten pull-up, behaves on the i.MX RT1064 as on the other Renode boards.

**To do**
- The pad control registers (PUE, PUS, PKE, keeper) give the level of an input that nothing drives; they are kept by ImxrtRegs.cs already.
- A floating input is told as on the STM32 (spikes/pulls, with the twin that forgets the pull).

**Done when:** spikes/pulls passes on `mimxrt1064` with its twin, and docs/limits.md names only the C5 and C6 as boards whose open inputs have a fixed level.

**Out of scope:** the C5 and C6 (closed emulator).
