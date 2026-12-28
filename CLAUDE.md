# Simora — Claude Code rules

Simora runs unchanged firmware on simulated boards (ESP32 family on Espressif QEMU, STM32 and i.MX RT on
Renode), driven by scenario files, with machine-readable reports for CI and AI agents, plus a web workbench.
Its main user is Verino (`../verino`, `../verino-drivers`, both private). Detail: docs/PROJECT.md (never read
end to end, see below).

## Core rules
- Expected values come from a model or a datasheet formula, never typed in by hand.
- Every scenario that should pass has a twin that must fail.
- Measure before claiming: run times, coverage and fidelity are backed by a run. Nothing has been compared
  with real hardware yet; never write that it has.
- Engines are separate processes; no engine source is copied into this repository (T-003).
- One device model serves every engine (T-004). Models are strict about datasheet timing by default (T-016).
- Never call OpenRouter from a session, even if its key works (T-020): evaluate models with `simora subeval`.
- No secrets, no large binaries. The repository may be public at times: never commit vendor documents that are
  not public (Quectel notes), customer firmware, or source of the private Verino repositories.

## Licence (T-015)
- Proprietary, all rights reserved: LICENSE. Never add an open-source licence, badge or header.
- New `.py`, `.cs` and `.sh` files start with the one-line header (`scripts/check.sh` verifies it):
  `Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.`
  The QEMU patches stay GPL-2.0-or-later.
- New dependencies: MIT/BSD/Apache-2.0/ISC/PSF only. Third-party material gets a line in NOTICE.md. Copy no code
  from GPL/AGPL projects (Velxio: ideas only). Anything else: stop and ask.

## Commands
- `bash scripts/setup.sh` — start of every session (the container is temporary): Python packages
- `bash scripts/setup.sh engines` — also Renode and the patched QEMU; only for steps that run firmware (slow)
- `. scripts/env.sh` — engine and Verino paths for commands run by hand
- `bash scripts/check.sh` — ruff, unit tests, licence headers, document limits; prints summaries only
- `bash scripts/scenarios.sh [name ...]` — builds and runs scenarios with their twins (needs engines and Verino);
  prints a summary; without names: all (slow, phase gates only)
- `python3 scripts/map.py` — one line per module; `python3 scripts/map.py <file.py>` — its functions with line numbers
- `python3 scripts/progress.py` — progress summary (raw data for reports)

## Session routine

### Reading order (only these)
1. docs/STATUS.md — next step and the last handoff notes
2. docs/DECISIONS.md — lasting decisions
3. docs/steps/<phase>/<NN>-*.md — the step
4. The files named in the handoff note and the files you will touch
Do not read docs/PROJECT.md, docs/lessons.md or docs/history/ end to end; grep the section you need
(`grep -n '^## ' docs/lessons.md` lists engine lessons by topic: look there before debugging an engine).
Do not scan the whole repo.

### One step
- One step at a time. Do not touch the step's "Out of scope".
- Too big for one session: split the step file into NNa/NNb, add both to STATUS, do only NNa.
- When unsure, take the most reasonable option, write it in the handoff note and continue. A choice with lasting
  effect also goes to DECISIONS.md.
- Stop and ask only for product, cost, licence or publishing decisions, and for anything that needs a board.

### Token discipline
- Read files in a targeted way (`scripts/map.py <file>`, grep, line ranges); do not read a file twice.
- Never read whole: `schemas/scenario.schema.json`, `simora/engines/qemu-patches/`,
  `simora/chipdata/`, build output, report.json files (use grep or a short python one-liner).
- Run commands quietly; long output goes to a file in /tmp, read only its last lines or the errors.
- Final message to the user: at most 10 lines, Turkish: what was done, test status, commit hash, next step.

### main is always green
- Step done: `bash scripts/check.sh` → commit → push to main → look at the CI result. No pull requests.
  In a session that is tied to another branch, push that branch instead.
- Changes to engines, models or the runner also need `scripts/scenarios.sh` on the scenarios they affect.

### Unfinished step
- Green: commit and push; mark the step "partial" in STATUS. Red: push to `wip/<step>`; on main update only STATUS.
- In both cases write a "Left" list in the handoff note.

### Handoff note (after every step, in STATUS.md, at most 8 lines)
```
### <step> — done|partial (<commit-hash>)
- What exists: <file/module> (<key function/type>), ...
- Next step will use: <interface/signature>
- Run: <one command>
- Decision: <if any; lasting ones also in DECISIONS.md>
- Open: <if any>
- Left: <only for a partial step>
```

### Document upkeep
- STATUS.md: phase table, current step table, waiting list, the LAST 3 handoff notes, "Tried and rejected" (at
  most 5 lines). Older notes and finished step tables move to docs/history/phase-<N>.md. Limit: 120 lines.
- DECISIONS.md: one line each; a changed decision is not deleted, "→ changed by T-NNN" is appended. Over 60 lines:
  move changed ones to docs/history/decisions-archive.md.
- A phase end raises the minor number in simora/__init__.py and adds an entry to CHANGELOG.md; a wheel handed out in between gets a patch number (T-053).
- The last step of every phase writes the next phase's step files and STATUS table.
- docs/models.md is generated (`python -m simora models --markdown`); new engine lessons go to docs/lessons.md.

### Reports
- At every phase end (required), after every 4 finished steps, or when the user asks for a "rapor":
  docs/reports/YYYY-MM-DD-<phase>-<interim|phase-end>.md, at most 40 lines, in the docs/reports/TEMPLATE.md format.

### Language
- Everything in the repository is English. Reply to the user in Turkish.
