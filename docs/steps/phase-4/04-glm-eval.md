# Phase 4 / 04 — GLM-5.3 on the current tasks

**Goal:** the round that waited for an OpenRouter key: GLM-5.3 next to Haiku 5.5 on the newer tasks.

**To do**
- In cloud sessions the proxy adds the key for openrouter.ai: set `OPENROUTER_API_KEY` to a dummy value.
- Tasks added since round 14: see docs/evals/README.md and the r15..r25 files (only the "not run" lines).
  `simora eval --selftest` on them first.
- Spending limit for this step: 3 USD; print the cost after the first task and stop when it would go over.
- Write docs/evals/<date>-r26.md and update docs/pricing-inputs.md if the numbers move.

**Done when:** the round file has pass, calls, builds, time and cost per model and task.

**Out of scope:** prompt changes, new tasks.
