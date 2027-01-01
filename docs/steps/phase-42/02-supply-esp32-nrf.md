# Phase 42 / 02 — The supply falls on the ESP32 family and the nRF52840

The ESP32's brown-out reset is among the most frequent faults in the field; a firmware sees it as a reset reason.

**To do** (simora)
- The brown-out detector of the ESP32, S3 and C3 on QEMU (interrupt that ESP-IDF turns into a restart, reset reason); look first whether esp-emulator can do it for the C5 and C6, and say so if not.
- The nRF52840's POF warning and its brown-out reset.

**Done when:** `supply` restarts an unchanged ESP-IDF and an Arduino firmware with the reason "brownout", and a twin that ignores it fails.
