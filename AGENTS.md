# AGENTS.md — Simora

Instructions for every agent and contributor in this repository.

Simora runs unchanged firmware on simulated boards, driven by scenario files, with
machine-readable reports for CI and AI agents. Design: `docs/design.md`. Lessons from Verino:
`docs/lessons.md`. Plan: `docs/plan/S0.md`. Status: `STATUS.md`.

## Start of every session

1. Read `STATUS.md` and the current plan file; take the current or next unticked task.
2. Re-read the decisions table in `docs/design.md` before changing anything it covers.

## Autonomy

Decide and continue; write non-obvious choices into the commit message or `STATUS.md`. Ask the maintainer
only when a step is irreversible, public or paid (push, publishing, a domain, buying anything), when a
licence is not permissive, or when downloading and running a new binary (engines) is needed.

## Rules

- Work stays local until the maintainer approves publishing. No push.
- Engines are separate processes; no engine source is copied into this repository (T-003).
- Expected values come from a model or a datasheet formula, never typed in by hand.
- Every scenario that should pass has a twin that must fail.
- Measure before claiming: run times, coverage and fidelity are backed by a run.
- English in the repository; reply to the maintainer in Turkish.
- End each stage with one `python tools/report.py add "<title>" --plan .. --note .. --checks ..` (commits are
  collected by the tool). `docs/reports/` is write-only for agents: never read it at session start; open it
  (`tools/report.py last`) only when the maintainer asks about a past stage.
