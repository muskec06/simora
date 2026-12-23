# Phase 5 — history

### phase-5/01-workbench-rest — done (7095c01)
- What exists: build.py `run_logged(cmd, cwd, timeout, progress)`, page message `build`/`progress` (step, compiled, first);
  devices.js `hold(b, down, up)` (pointer, Space, Enter); evals.js `evalButton`; the wiring drawing fits or scrolls
- checks/web_page.py: `usability` holds every point, the page before fails them; 5 of 5 cases pass
- Next step will use: checks/hwcheck_sim.py, spikes/*/hwcheck.yaml, Verino's tools/hwcheck.py, `simora bom`
- Open: with six or more parts the fitted wiring drawing is small; "Actual size" is the way to read it

### phase-5/02-parity-kit — done (96ef452)
- What exists: parity/ (app, parts.yaml with tolerances and sources, one folder per board), checks/parity.py
  (`run`, `compare`, `dry`, `wiring`; `parse()`, `compare()`, `judge()`); no board has been involved
- Dry run on the three boards: 27 quantities equal; both twins report exactly their own fault
- Run: `python3 checks/parity.py dry [board]`; at a board: parity/README.md
- Fixed on the way: `simora run --out <relative>` with single-wire parts on Renode; a race in `run_logged`'s time limit
- Open: Verino keeps 8 I2C addresses per bus on the ESP32, later ones fail as Invalid; a Renode board without
  `timer_hz` runs its timers at 10 MHz without a word; the pin solver offers BlackPill PB2 (BOOT1) for pull-up parts
