# Phase 4 / 05c — Split live.py

**Goal:** a session can change one topic of simora/live.py (1032 lines) without loading the whole file.

**To do**
- `python3 scripts/map.py simora/live.py`; move whole topics into modules of under about 400 lines.
- Pure move, as in 05a: compare the definitions before and after with `ast.dump`, keep old import paths working.

**Done when:** check.sh is green and `checks/web_page.py` (needs a browser) passes as before.

**Out of scope:** new features, style changes, other files.
