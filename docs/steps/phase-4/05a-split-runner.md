# Phase 4 / 05a — Split runner.py

**Goal:** a session can change one topic of the runner without loading a 1200-line file.

**To do**
- Move whole topics out of runner.py (expectations, stimuli, board set-up, report) into modules of under about 400 lines;
  no behaviour change, no renames of public names, imports kept working for tests.

**Done when:** check.sh is green, the scenarios of three examples per engine give the same report steps as before.

**Out of scope:** new features, style changes, cellmodem.py and renode.py (one topic each).
