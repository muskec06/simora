# Phase 27 / 03 — ESP32 apps with a network in real time

**Goal:** an ESP32 app with a network does not run at a third of real time in the workbench (0.33 measured, http_client).

**To do**
- Measure where the time goes, one thing at a time: icount with `sleep=on`, slice length, the user network, the UDP filter, the app's own load.
  ESP32, S3 and C3; with the numbers of an app without a network beside them.
- Fix what is ours. What belongs to the engine is written down with its number.

**Done when:** the pace is 0.9 or more on the three chips, or the reason why not is measured and in docs/limits.md; the network scenarios still pass.

**Out of scope:** Renode boards; `icount: off` (tried and rejected).
