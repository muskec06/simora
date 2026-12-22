# Phase 4 / 05 — Split the largest files

**Goal:** a session can change one topic without loading a 1000-line file.

**Now** (`python3 scripts/map.py`): runner.py 1203 lines, app.py 1170, cellmodem.py 1151, live.py 1032, renode.py 919,
web/index.html 1802 (150 KB). Split this step into one per file (05a runner, 05b app, 05c live, 05d page); do 05a only.

**To do (05a)**
- Move whole topics out of runner.py (expectations, stimuli, board set-up, report) into modules of under about 400 lines;
  no behaviour change, no renames of public names, imports kept working for tests.
- The page (05d) stays one served file for the user: the server joins the parts, no build tool.

**Done when:** check.sh is green, the scenarios of three examples per engine give the same report steps as before.

**Out of scope:** new features, style changes, cellmodem.py and renode.py (one topic each).
