# Phase 9 / 05 — Offline page and phase gate

**Goal:** the page needs no other server, and the first use is measured from start to end.

**Seen:** the page loads its editor from cdnjs and its fonts from Google: without them there is no coloured editor, and each visitor's address
goes to two companies.

**To do**
- CodeMirror 5 (MIT) served by Simora, with its line in NOTICE.md. Fonts: the system's own, or ask the owner about IBM Plex (OFL is not on the
  list of accepted licences).
- One check that goes through the first use: open, run, change a value, change a line, run, download.
- Phase gate: full set, phase-end report.

**Done when:** the page check passes with every other host blocked.

**Out of scope:** publishing decisions.
