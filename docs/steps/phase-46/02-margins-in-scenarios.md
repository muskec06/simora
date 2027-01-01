# Phase 46 / 02 — Margins in scenarios

**Why:** 1309 of 9739 waits in spikes/ are 300 ms or less, and few of them test a time. Four of the five scenario failures of the full run of e6bd736 were right firmware that missed a narrow expectation.

**To do** (simora)
- List the short waits and the exact measured values; where time is not what is tested, widen them (1 s; the part's accuracy from its data sheet).
- `simora check` notes a wait that the last run met with less than a fifth to spare.

**Done when:** every scenario passes with its boot 200 ms later, and every twin still fails.
