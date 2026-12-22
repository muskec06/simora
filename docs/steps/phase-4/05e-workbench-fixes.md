# Phase 4 / 05e — Workbench fixes from the review of 2026-12-22

**Goal:** the page tells the truth, keeps the user's code and can be read at desktop widths.

**To do**
- Sliders stand at the value the firmware reads (17 models did not report their defaults).
- The project survives a reload; a board, an example or the assistant can be undone once.
- Nothing cut off at 1920, 1500, 1280 and 1024 px.
- A compiler error is a link to its line, and the line is marked.
- Pause and Stop only during a run, Send only with a model.
- Small text at 4.5:1 contrast or better; every control has a name.

**Done when:** `checks/web_page.py usability` passes on the new page and fails on the old one; the other cases still pass.

**Out of scope (found in the same review):** build progress, wiring notes that look like errors, all evaluation tasks
selected by default, small pin labels, the wiring view's size, holding a part's button from the keyboard, phone widths.
