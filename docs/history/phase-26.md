# Phase 26 — Signals, updates and flash life for the workbench

## Handoff notes

### phase-26/01 — done (9e44e1a)
- simora/livefeed.py `LiveSession.feed(part, signal, input, pin)`; message `signal` (docs/live-protocol.md), assistant and MCP tool `follow_signal`; page: the "∿" button
  beside a slider (web/page/js/follow.js): tone, noise, a CSV recording. The check of a scenario refuses the same things. Meter and capture show the signal.
- A client's recording comes as text; a file name is refused, it would read the server's files.
- ESP32-C3 and F411: 400 to 2000 mV read for 1.2 V ± 0.8 V; goes on after a power cut and after the engine was on disk.
- Run: `python3 checks/web_page.py signal_c3 signal_f411`
- Open: a saved project keeps no inputs, so no signal either.
