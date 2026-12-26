# Phase 27 / 01 — Features together

**Goal:** what works alone also works beside the rest. checks/feature_matrix.py runs one feature at a time; I2C with the network up on the ESP32-C3
had never run, and was broken until 26/04.

**To do**
- One app a board that uses its features at once: network, I2C sensor, SPI part, ADC, PWM, settings, an interrupt pin, a task; its lines are checked
  as in feature_matrix (a formula, never a recorded value). Twin: one feature gives its pin to another.
- On every board of the workbench; what a board refuses alone is left out there. ADC stream and single reads exclude each other: two apps.
- What fails is fixed where it is wrong (Simora, Verino) and gets a scenario.

**Done when:** every board is ok or refuses with a sentence; the check is a job of the full run and a table in docs/features.md.

**Out of scope:** speed; more than one network at a time.
