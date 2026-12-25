# Phase 22 — handoff notes

### phase-22/01, 02, 03 and phase-21/04 — done (acac50c)
- 21/04: full run 51728187359, 724 of 725 pairs; the one failure (gpio-sonar, ESP32-S3) passed 196 of 196 here. checks/verino_examples.py prints what a failed step saw.
- 01, 02: the ESP32 family's own Wi-Fi and BLE on esp-emulator (`engine: esp-emu`, `wifi: {ssid, password}`, simora/engines/netns.py), docs/network.md; workbench
  on the C5 and C6. checks/two_engines.py: the same spikes on QEMU and esp-emulator, docs/two-engines.md.
- 03: engines tell the SPI mode (`M <0..3>`), models have `SPI_MODES`, a wrong mode makes every bit late (simora/bridge.py); QEMU patch 0017; spikes/spi-mode.
- Next step will use: the SX1262 data sheet (Semtech DS.SX1261-2), models/w5500.py as the pattern of a part with a service. Run: `bash scripts/scenarios.sh spi-mode`
