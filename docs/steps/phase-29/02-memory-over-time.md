# Phase 29 / 02 — Memory that never comes back

**Goal:** a run fails when free heap keeps falling.

**To do**
- Free heap over the run on the ESP32 family (ESP-IDF's heap) and on STM32 (newlib's `sbrk`, FreeRTOS heap), read from outside; the trend after the start, not one value.
- Scenario key for a heap that must not shrink; the report says how much is lost an hour. The stacks have theirs since 01 (`stacks: {min_left, of}`).
- malloc() on STM32 sits between the static data and main's stack: the depth of main's stack (simora/stacks.py) must begin above it.
- Twins: an app that forgets to free one buffer a request; a stack overflow that destroys the data next to it and shows nowhere else today.

**Done when:** the loss an hour equals bytes times requests; the healthy apps of the network spikes pass; each twin fails for its own reason.

**Out of scope:** which line allocated it.
