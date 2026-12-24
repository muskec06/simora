# Phase 9 / 01 — First run: seconds, not a minute and a half

**Goal:** a new user's first Build & run shows a running board within 10 s on a prepared server.

**Measured (2026-12-24, ESP32-C3 starter, this container):** 97 s for the first run, 65 s again after a page reload with nothing changed:
the pool took the least recently used slot, whose libraries were out of date.

**To do**
- Keep each firmware under its sources, libraries and tools; the same project comes back without a compiler, for every session.
- A slot with today's libraries comes before a stale one. The same project from two sessions at once is built once.
- `simora warm [board ...] [--examples]` prepares starter and example projects; `simora app` prepares its first board in the background.

**Done when:** `checks/web_page.py first` passes; unit tests cover a changed library, a failed build and the size limit.

**Out of scope:** faster compiling of changed code (6 to 9 s on the ESP32-C3).
