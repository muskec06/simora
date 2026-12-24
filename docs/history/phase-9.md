# Phase 9 — history

| Step | State | Commit |
| --- | --- | --- |
| [01-first-run-in-seconds](../steps/phase-9/01-first-run-in-seconds.md) | done | 72fd9b4 |
| [02-see-the-result](../steps/phase-9/02-see-the-result.md) | done | f6e3f7a |
| [03-what-to-do-next](../steps/phase-9/03-what-to-do-next.md) | done | 0aebece |
| [04-starting-points](../steps/phase-9/04-starting-points.md) | done | d2e69b7 |
| [05-gate](../steps/phase-9/05-gate.md) | done | f4d2d12 |

### phase-9/01-first-run-in-seconds — done (72fd9b4)
- What exists: build.py keeps firmware under its sources and `library_key()` (`~/.cache/simora/builds/firmware`, 1 GB at most), `warm()`,
  `simora warm`, `simora app --no-warm`; `prepare()` in bench.py: files and build environment of a page's project.
- Measured on the ESP32-C3 starter: 97 s first, 65 s after a reload; now 1 to 2 s when prepared.
- Next step will use: `checks/web_page.py` (case `first` as the pattern).
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium first`
- Decision: phase 9 is the first use of the workbench (T-026).
- Open: a board nobody prepared still takes about 100 s once; the page says so only in small print (step 03).

### phase-9/02-see-the-result — done (f6e3f7a)
- What exists: bench.css (`.instruments` in columns, the stage over dock and serial), `partsPlan()` in devices.js, board preview in board.js.
- Found on the way: two `simora app` on one computer used the same `bench-<n>` folder; now `bench-<pid>-<n>`, and build.py keeps a
  firmware only if its sources did not change meanwhile.
- Next step will use: the example list in appboards.py and `partsPlan()` for the hints.
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium first usability`
- Open: an expander's card shows its input bytes as sliders ("Gpa 255 mask"): no use to a person.

### phase-9/03-what-to-do-next — done (0aebece)
- What exists: simora/appexamples.py (`EXAMPLE_LIST` with `try`, `starter_try()`), page bench.js (`showTry()`, `doTry()`, `hintsOf()` by the app's first line)
- Next step will use: `EXAMPLE_LIST` fields `group` and `about` (not on the page yet)
- Run: `python3 checks/web_page.py hints` (HINTS="esp32c3 blackpill" picks projects)
- Decision: a hint is the page's own messages plus the proof it worked; a text no run has shown does not go in
- Open: expander cards still show their input bytes as sliders

### phase-9/04-starting-points — done (d2e69b7)
- What exists: simora/projectzip.py (`pack(board, files, parts)`, `unpack(bytes)`), checks/example_try.py (examples x boards with twins), page `showExamples()`, `loadExample(id)`
- Next step will use: `python3 checks/example_try.py --boards a,b --examples x,y` for a job in the full Actions run; web_page.py cases `save`, `hints`
- Run: `python3 checks/web_page.py save`
- Decision: a project zip builds with the user's own clones of Verino (VERINO_DIR); no Verino source goes into it
- Open: the saved projects were built for BlackPill, nRF52840 DK and ESP32-C3 only

### phase-9/05-gate — done (f4d2d12)
- What exists: the page asks no other server (test in tests/test_web.py); the first use is checked in one go (`checks/web_page.py first`),
  example_try and saved_projects run in the full Actions run.
- Full set: Actions run 51543586402 (cec7bdf), 571 pairs, 0 failed.
