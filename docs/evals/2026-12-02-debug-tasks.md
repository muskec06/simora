# Workbench assistant on the debug-level tasks (2026-12-02)

Three tasks of a new kind (`level: debug`, `--tasks debug`):

- fix-greenhouse: an app with three bugs, given with their symptoms (a level-polled button that flickers,
  integer tenths that always print .0, a heater that is never written off). Each bug has its own check.
- power-raw: an INA219 from its register map, no driver allowed (`app_lacks`); signed shunt reading and a
  latched overcurrent cutoff.
- hot-room: "I'd like a light that warns me when my room gets too hot." Any temperature sensor and any
  sensible threshold pass: dark at 21 C, lit (steady or blinking) at 34 C, dark again at 21 C.

`simora eval`, prompt v3, OpenRouter, two runs per model and task, $1.43.

| Model | Passed | Cost | Calls | Failed builds |
|---|---|---|---|---|
| GPT-6 Luna | 6 / 6 | $0.013 | 44 | 0 |
| Claude Haiku 5.5 | 6 / 6 | $0.059 | 40 | 1 |
| GLM-5.3 | 6 / 6 | $0.174 | 53 | 2 |
| Claude Sonnet 5.5 | 6 / 6 | $1.074 | 38 | 5 |
| DeepSeek V4.1 Flash | 5 / 6 | $0.029 | 56 | 7 |
| MiniMax M3 | 4 / 6 | $0.078 | 55 | 7 |

- Every model found all three bugs in fix-greenhouse in both runs.
- power-raw: MiniMax M3 and DeepSeek V4.1 Flash each had one run with no build that compiled.
- hot-room: MiniMax M3 once wired the warning LED inverted, so it blinked while the room was cool.

Grading changed during the round: `is_on`/`is_off` look at one instant, which failed a DeepSeek answer whose
light blinks above 30 C (a sensible design) and passed a MiniMax answer whose light blinked while cool. The
new checks `lit` (on or blinking during the window) and `dark` (never on during the window) replaced them in
hot-room, and all twelve hot-room answers were graded again on a fresh start (marked `regraded`).

Results: `~/.cache/simora/evals/20261202-openrouter-debug/results.json`.

## Sonnet 5.5 as a local Claude subagent (same tasks)

From this round on Sonnet runs as a Claude Code subagent (the `simora tool` harness, prompt v3) instead of on
OpenRouter; the other models stay on OpenRouter. Two runs per task, graded with the same checks on a fresh start:
6 / 6 passed, 8 builds (1 failed), 30 tool calls, 6.0 min in total, about 79 k tokens per run. On OpenRouter the
same model passed 6 / 6 with 5 failed builds for $1.07.
Results: `~/.cache/simora/evals/20261202-sonnet-local-debug/results.json`.
