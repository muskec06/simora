# Workbench assistant: Claude Opus, Sonnet and Haiku on the evaluation tasks (2026-12-01)

Measured, not estimated. Each model worked as a Claude Code subagent (model `opus`, `sonnet`, `haiku`) with
only the workbench assistant's tools, given as a command (`simora tool`, simora/toolcli.py), and the same
brief: the user's request, the tool list and the assistant's system prompt (agent.SYSTEM). It handed in
`final.json` (app, parts, web files); the answers were then graded with the evaluation checks in
simora/evals (the same checks `simora eval` runs). One run per model and task; six tasks.

## Results (prompt v1)

| Model | Passed | Time (sum) | Tool calls | Builds (failed) | Tokens per task (subagent total) |
|---|---|---|---|---|---|
| Opus | 6 / 6 | 19.4 min | 69 | 37 (22) | ~79 k |
| Sonnet | 6 / 6 | 18.6 min | 72 | 51 (36) | ~78 k |
| Haiku | 4 / 6 | 14.5 min | 55 | 27 (11) | ~87 k |

Haiku gave up on night-light and pot-meter: the system prompt did not document analog input, and it did not
find `vr::AnalogIn`. Opus and Sonnet found it from compiler errors, which is most of their failed builds
(they also probed the web server API that way).

## Prompt v2 (changed after this round)

The prompt now documents `vr::AnalogIn` (mV, raw; pot and LDR behaviour), that Verino objects belong at file
scope (Verino begins them before `VR_APP`; one made inside `VR_APP` needs its `begin()`; Sonnet and Haiku both
ran into this), and the web handler signature; a new `http` tool (and `http` action) lets the model request
the device's pages. Haiku with prompt v2 on its two failed tasks: 2 / 2 passed, 0 failed builds, 7 and 9 tool
uses (v1: 8 and 15).

## Also found

- `press` dropped the serial lines printed while the button was held (a falling-edge handler prints then):
  fixed in Bench.tool_press during the round (button-toggle ran before the fix; all three passed with
  `part_input` instead).
- Haiku made two stray calls outside the rules (a browser tab list, a device info call); neither read files.

## Not comparable as is

Subagents run in Claude Code's own loop (Bash, file tools), not in the workbench's tool loop, and their token
counts are the subagent's context total, not billed tokens. To compare with other providers, run the Claude
models through the same `simora eval` loop (`or:claude-sonnet-5.5`, `or:claude-haiku-5.5` on OpenRouter or the
Anthropic ids) next to the others.
