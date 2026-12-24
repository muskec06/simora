# Phase 15 / 01 — Measure the wait

**Goal:** know what a newcomer waits for between "Run" and the first line of serial output.

**To do**
- A check that starts the workbench with an empty build cache and runs a board's starter project three times: first build, a changed line,
  nothing changed. It writes the seconds of each part (pre-script, compile, link, engine start) per engine family.

**Done when:** docs/speed.md has the measured table and names the largest part per family.

**Out of scope:** changing anything.
