# Phase 9 — history

### phase-9/01-first-run-in-seconds — done (72fd9b4)
- What exists: build.py keeps firmware under its sources and `library_key()` (`~/.cache/simora/builds/firmware`, 1 GB at most), `warm()`,
  `simora warm`, `simora app --no-warm`; `prepare()` in bench.py: files and build environment of a page's project.
- Measured on the ESP32-C3 starter: 97 s first, 65 s after a reload; now 1 to 2 s when prepared.
- Next step will use: `checks/web_page.py` (case `first` as the pattern).
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium first`
- Decision: phase 9 is the first use of the workbench (T-026).
- Open: a board nobody prepared still takes about 100 s once; the page says so only in small print (step 03).
