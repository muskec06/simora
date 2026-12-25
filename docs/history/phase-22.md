# Phase 22 — Radio and the SPI clock mode

Full run 51751350777 on 5e68e87: green, 775 pairs. Report: docs/reports/2026-12-25-phase-22-phase-end.md

| Step | State | Commit |
| --- | --- | --- |
| [01-wifi-and-ble](../steps/phase-22/01-wifi-and-ble.md) | done | acac50c |
| [02-real-radio-on-esp32-c3-s3](../steps/phase-22/02-real-radio-on-esp32-c3-s3.md) | done | acac50c |
| [03-spi-mode](../steps/phase-22/03-spi-mode.md) | done | acac50c |
| [04-lora](../steps/phase-22/04-lora.md) | done | f6cb033 |
| [05-gate](../steps/phase-22/05-gate.md) | done | 5e68e87 |

## Handoff notes

### phase-22/01, 02, 03 and phase-21/04 — done (acac50c)
- 21/04: full run 51728187359, 724 of 725 pairs; the one failure (gpio-sonar, ESP32-S3) passed 196 of 196 here. checks/verino_examples.py prints what a failed step saw.
- 01, 02: the ESP32 family's own Wi-Fi and BLE on esp-emulator (`engine: esp-emu`, `wifi: {ssid, password}`, simora/engines/netns.py), docs/network.md; workbench
  on the C5 and C6. checks/two_engines.py: the same spikes on QEMU and esp-emulator, docs/two-engines.md.
- 03: engines tell the SPI mode (`M <0..3>`), models have `SPI_MODES`, a wrong mode makes every bit late (simora/bridge.py); QEMU patch 0017; spikes/spi-mode.
- Next step will use: the SX1262 data sheet (Semtech DS.SX1261-2), models/w5500.py as the pattern of a part with a service. Run: `bash scripts/scenarios.sh spi-mode`

### phase-22/04 — done (f6cb033)
- What exists: `plan_line` (simora/model.py): a line changes at its time on every engine (" L <pin> <level>+<ns>", QEMU patch 0018, SocketSPI.cs, SocketI2C.cs, espemu.py).
- models/sx1262, simora/services/lora.py (`services.lora`, steps `send: {lora}`, `expect: {lora}`), docs/network.md "LoRa"; driver `sx1262` in verino-drivers a1df8d5.
- spikes/lora (15 boards with twins, plus an unplugged radio), workbench part with a packet field, task lora-sensor.
- Fixed: a part with two wired lines lost the second one's change (`_drive_lines`, tests/test_lines.py).
- checks/two_engines.py `--read LOG` goes on where an earlier run stopped. Run: `bash scripts/scenarios.sh lora`
