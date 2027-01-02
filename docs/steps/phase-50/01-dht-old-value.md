# Phase 50 / 01 — A DHT that answers with its old value says so

**Goal:** the first read of a DHT22 or DHT11 after a long pause carries what was measured at the read before it (AM2302 data sheet); an app that acts on it is told why its number is old.

**To do**
- A note in the failed step and in `timing: warn` runs when a frame's value differs from the sensor's value now: how old the measurement is and that a second read brings the new one (models/dht.py `frame_sent`, simora/runexpect.py).
- No note when the value is the same, and none for an app that reads twice.
- spikes/gpio-dht with a twin that reads once after the change, on one board of each engine.

**Done when:** docs/limits.md no longer lists the DHT among the parts that keep silent.

**Out of scope:** the 2 s minimum read interval as a refusal.
