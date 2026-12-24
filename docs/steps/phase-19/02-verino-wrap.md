# Phase 19 / 02 — Verino and the drivers across the turn

**Goal:** no Verino feature and no driver stops or fires early when millis() or micros() turns over.

**To do**
- Read every comparison of times in Verino and verino-drivers; the ones that are not a difference are wrong. Fix them with a change note.
- The spikes for timers, network (W5500), Modbus, web server and the drivers that wait run once with SIMORA_CLOCK=2s, which gives every scenario that key.

**Done when:** those runs pass on Renode boards and native tests cover each fix.

**Out of scope:** ESP-IDF's own code.
