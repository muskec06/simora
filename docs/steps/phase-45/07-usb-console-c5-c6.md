# Phase 45 / 07 — The USB console of the ESP32-C5 and C6

- `uart: usb` with engine esp-emu (`--console usb-jtag`); `simora init` listens there. The emulator's computer is always there: the step `usb` is refused and the page shows no cable.
- Checks of the full run of e6bd736 that took a time for granted: the page's signal case counted boot lines, the sonar was read to 1 mm, a LoRa packet came 30 ms after the node's own.

**Done when:** spikes/usb-console-idf passes on the C6 and its twin fails; the scenarios above pass with a margin that a real part needs too.
