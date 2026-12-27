# Phase 31 / 01a — ESP32 firmware that does not use Verino

**Goal:** an app written with ESP-IDF or Arduino alone, with PlatformIO's default settings, starts in Simora, keeps time, answers a button and finds its saved
counter after a restart.

**Known from a trial on 2026-12-27:** ESP-IDF on the ESP32-C3 and Arduino on the ESP32 run; Arduino on the ESP32-C3 and S3 restarts for ever. The board files ask for QIO
flash, and the flash model does not take the quad-enable bit.

**To do**
- The flash model takes the bit; what else stops these builds.
- spikes/own: ESP-IDF and Arduino on the ESP32, S3 and C3, nothing of Verino, with twins.

**Done when:** spikes/own passes with its twins.

**Out of scope:** STM32 (01b), other tools and chips (01c), buses and drivers (02).
