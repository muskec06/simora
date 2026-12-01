# Workbench assistant on OpenRouter: eight models, six tasks (2026-12-01)

Measured with `simora eval` (the workbench's own tool loop, prompt v2) through OpenRouter, one run per model
and task, graded in the simulator by simora/evals on a fresh start of each model's last good build. Cost is
what OpenRouter reported per call. Total spent: $1.02.

| Model | Passed | Time (6 tasks) | Cost | Cost per pass | Model calls | Failed builds |
|---|---|---|---|---|---|---|
| GPT-6 Luna | 6 / 6 | 3.3 min | $0.008 | $0.0013 | 38 | 0 |
| Claude Haiku 5.5 | 6 / 6 | 4.6 min | $0.037 | $0.0061 | 36 | 0 |
| MiniMax M3 | 6 / 6 | 4.4 min | $0.048 | $0.0079 | 46 | 2 |
| GLM-5.3 | 6 / 6 | 4.8 min | $0.107 | $0.0178 | 44 | 1 |
| Claude Sonnet 5.5 | 6 / 6 | 4.9 min | $0.737 | $0.1228 | 41 | 1 |
| DeepSeek V4.1 Flash | 5 / 6 | 3.6 min | $0.023 | $0.0045 | 50 | 2 |
| DeepSeek V4 Flash | 4 / 6 | 3.8 min | $0.031 | $0.0078 | 58 | 6 |
| Qwen3 Coder Next | 3 / 6 | 4.0 min | $0.032 | $0.0107 | 50 | 1 |

Failures: night-light (DeepSeek V4 Flash, V4.1 Flash, Qwen3 Coder Next: the LED stays off at 3 lux; Qwen maps
millivolts to lux linearly, the DeepSeek thresholds are too low; none of them checked a dark reading),
web-thermometer (DeepSeek V4 Flash answers `{"temp_c":}`; Qwen3 Coder Next added no W5500, so no server),
button-toggle (Qwen3 Coder Next treats the LED as active low).

## Grading change found on the way

The first grading ran the checks on the session the model left running, with the inputs it had set: GLM-5.3
and MiniMax M3 had left the button in a state that swallowed the grader's first press and were marked as
failing button-toggle. The checks now run on a fresh start of the last good build (simora/evals: run_task),
as the Claude subagent round was graded; the saved answers were regraded without new model calls (2 fail ->
pass, nothing else changed). Web files were not kept by the first run, so the web-thermometer results are
the first grading's.

## Reading it

Six small tasks with one run each: a pass rate tells which models can do this work at all, not a ranking
among the ones that pass. On these tasks GPT-6 Luna and Claude Haiku 5.5 did everything for under a cent a
task, at the same pass rate as Sonnet 5.5 for 1/20 to 1/90 of its cost. Harder tasks (several parts, a
display, an RTOS, a protocol) and repeated runs are the next step before choosing a default.
