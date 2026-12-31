# Phase 38 — Shorter builds, fewer gaps

## Handoff notes

### phase-38/01 — done (60c19de)
- What exists: no code; the measurement in docs/steps/phase-38/01-shorter-builds.md, lessons "Where a full scenario run spends its time".
- Measured: 17 % off the ESP-IDF builds, about 12 % off a full run; 1149 pairs ok with it. PlatformIO's cache handed a wrong linker script to console/esp32c6.
- Next step will use: verino tools/drivers.py, tools/pins.py and tools/pins_devices.py (37/01, 37/02).
- Run: `python3 ../verino/tools/drivers.py check ../verino-drivers`
- Decision: T-059, no object cache; the code is dropped again.
