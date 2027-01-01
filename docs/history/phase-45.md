# Phase 45 — The console over USB

| Step | State | Commit |
| --- | --- | --- |
| [45/01-usb-console](../steps/phase-45/01-usb-console.md) | done | 71f8629 |
| [45/02-usb-cable-on-the-page](../steps/phase-45/02-usb-cable-on-the-page.md) | done | 59b8316 |
| [45/03-objects-made-late](../steps/phase-45/03-objects-made-late.md) | done | 66eab9b |
| [45/04-usb-console-of-the-stm32](../steps/phase-45/04-usb-console-of-the-stm32.md) | done | 66eab9b |
| [45/05-usb-with-a-packet-memory](../steps/phase-45/05-usb-with-a-packet-memory.md) | done | ee8207f |
| [45/06-a-second-usb-driver](../steps/phase-45/06-a-second-usb-driver.md) | done | ee8207f |
| [45/07-usb-console-c5-c6](../steps/phase-45/07-usb-console-c5-c6.md) | done | bb51e13 |
| [45/08-gate](../steps/phase-45/08-gate.md) | done | 722a7e9 |

## Handoff notes

### phase-45/07 — done (bb51e13)
- What exists: `uart: usb` on the C5 and C6 (simora/engines/espemu.py); spikes/usb-console-idf esp32c6.
- Found: the full run of e6bd736 had 3 red jobs of 33, all from narrow times (signal_c3, gpio-sonar, gpio-scale, lora).
- Found by the full run of 9ac4a7d (28 of 33 green): all 5 red jobs were one real fault, a restart of an STM32F4 read as a power-on; mended, a new full run judges.
- Left: verino's two commits (8e31095, f85690d) go to its main when Simora's main has `de` and `baud`.

### phase-45/04 to 06 — done (66eab9b, ee8207f)
- What exists: simora/engines/UsbComputer.cs (the computer on the cable), Stm32Otg.cs (F4, L476), Stm32UsbFs.cs (F1, L432, G4, G0B1, C071), `usb_unit()` in simora/stm32gen.py, `SimoraClockTree.Usb`; spikes/usb-console-stm32, usb-tinyusb.
- Next step will use: `uart: usb` and the step `usb` on these chips; `simora init` finds the console itself.
- Run: `python3 -m simora run spikes/usb-console-stm32/sim/scenario-bluepill.yaml`; `python3 checks/own_page.py usb_blackpill`
- Found: PlatformIO's Nucleo-F446RE variant gives USB 180 MHz, so no USB on that board.
- Open: CubeMX's CDC not tried; F7 and H7 without the unit.

### phase-45/03 — done (66eab9b)
- What exists: verino's `AutoBegin` begins an object made in the app at once (its change note 0043); `parts_after_actions` of `simora tool build_and_run`.
- Left: verino's two commits go to its main when Simora's main has `de` and `baud`.

### phase-45/01 and 02 — done (71f8629, 59b8316)
- What exists: QEMU patch 0044, `board.uart: usb`, step `usb`, `simora init` listens there, the cable in the head of Serial; spikes/usb-console, usb-console-idf; checks/own_page.py usb_esp32c3.
- Open: TinyUSB on the S3.
