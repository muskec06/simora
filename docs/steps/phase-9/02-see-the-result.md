# Phase 9 / 02 — The result in view

**Goal:** what the project does is on screen without scrolling, at 1440x900.

**Seen (2026-12-24, starter project):** the Board panel shows 385 px of 1142: the OLED starts 25 px below its edge, the LED strip 322 px and the
temperature slider 507 px. A user sees only a green board and must find out that the panel scrolls. Before the first run the panel shows an
unnamed chip with "no watched pins", not the chosen board and its parts. Log lines are cut at the right.

**To do**
- Displays, lights and sensor inputs next to the board or above the traces; the board drawing smaller when parts need the room.
- Before a run: the chosen board with its name, pins and parts (the wiring is known then).
- A display's own sensor card ("What is simulated" only) does not take a second place.
- Serial lines wrap or show their end.

**Done when:** `checks/web_page.py` proves for the starter project at 1440x900 and 1280x800 that the display, the strip and the first slider are
inside the panel, before and after a run; it fails on the page before the change.

**Out of scope:** a phone layout, other colours.
