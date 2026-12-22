# Phase 4 / 04 — Haiku 5.5 on the tasks it never ran

**Goal:** the 12 tasks of rounds 15 to 18, which only Sonnet ran for want of a key, also have a Haiku 5.5 result.

**To do**
- Models of the session only, as subagents: `python3 -m simora subeval brief|grade <task> <dir>`, one fresh agent per
  task, four at a time. No OpenRouter (T-020); GLM-5.3 on the newer tasks is dropped.
- Write docs/evals/<date>-r26.md; fix a tool fault the round finds, or give it a step.

**Done when:** the round file has pass, score, calls, builds and failed builds per task.

**Out of scope:** prompt changes, new tasks.
