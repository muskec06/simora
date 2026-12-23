# Phase 8 / 06 — Unexplained failures and thin evidence

**Goal:** no known failure without a cause; no thin column in the driver matrix.

**To do**
- net_time on the ESP32-C3 (run 51334068469) and gpio-dht on the ESP32-S3 each failed once: reproduce under load, find the cause.
- Driver evidence on the F7, and the drivers missing on the L4.
- Live sessions: call `compile_models` once after an install or update, before two sessions can start at the same time (a snapshot
  of the loser of a compile race does not load: docs/lessons.md, chip setup checks).
- Phase gate: full set, phase-end report.

**Done when:** both causes are known and fixed or written down; the matrix has no unexplained gap.

**Out of scope:** new drivers.
