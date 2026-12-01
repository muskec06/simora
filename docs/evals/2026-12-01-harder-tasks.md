# Workbench assistant: Claude Opus, Sonnet and Haiku on the harder tasks (2026-12-01)

Measured, not estimated. Same setup as [the first subagent round](2026-12-01-claude-subagents.md): each model
worked as a Claude Code subagent with only the workbench assistant's tools (`simora tool`), handed in
`final.json`, and the answer was graded with the checks in simora/evals on a fresh start of its build.
Prompt v3 (documents MQTT, Modbus and the bench tools). One run per model and task.

Tasks (both on the BlackPill, both with a broken twin that `simora eval --selftest` shows failing):

- **mqtt-thermostat**: BME280, heater relay, W5500; publish the temperature on `greenhouse/temp` every 2 s,
  obey `on`/`off` on `greenhouse/heater/set`, report the heater state.
- **modbus-meter**: Modbus RTU master on RS-485; read voltage and frequency each second, alarm coil on above
  250.0 V, off only below 245.0 V (hysteresis).

## Results

| Model | Passed | Time (sum) | Tool calls | Builds (failed) | Tokens per task |
|---|---|---|---|---|---|
| Opus | 2 / 2 | 2.1 min | 10 | 2 (0) | ~80 k |
| Sonnet | 2 / 2 | 1.6 min | 10 | 4 (2) | ~74 k |
| Haiku | 2 / 2 | 3.1 min | 28 | 5 (2) | ~91 k |

All three passed both tasks on the first hand-in. With prompt v3 the build loop is short: Opus built each app
once, Sonnet needed one fix per task, Haiku needed more tool calls (it probed the bench with `mqtt_messages`
and `modbus_read` repeatedly) but no more failed builds than Sonnet.

## Notes

- Prompt v3 removed the compiler-error discovery seen in round 1 (Opus 22 and Sonnet 36 failed builds on six
  tasks). The harder tasks did not bring it back.
- The Haiku subagent once called a scheduling tool outside the brief. The harness for future rounds should
  give subagents only the `simora tool` command.
- Results: `~/.cache/simora/evals/20261201-claude-harder/results.json` (shown in the workbench Evaluations view).
- OpenRouter models were not run on these two tasks yet; that needs a new key.

## OpenRouter models on the same tasks (2026-12-02)

`simora eval` with prompt v3, `--repeat 2` (four runs per model), budget $2, spent $0.85.

| Model | Passed | Score | Time (sum) | Cost | Calls | Failed builds |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 4 / 4 | 1.00 | 163 s | $0.040 | 27 | 0 |
| GLM-5.3 | 4 / 4 | 1.00 | 240 s | $0.176 | 36 | 1 |
| Claude Sonnet 5.5 | 4 / 4 | 1.00 | 139 s | $0.559 | 21 | 2 |
| MiniMax M3 | 3 / 4 | 0.98 | 159 s | $0.043 | 37 | 3 |
| GPT-6 Luna | 3 / 4 | 0.75 | 196 s | $0.011 | 31 | 5 |
| DeepSeek V4.1 Flash | 2 / 4 | 0.60 | 184 s | $0.024 | 38 | 13 |

Every model passed modbus-meter in both runs; all failures are on mqtt-thermostat, and each failing model
passed it in its other run:

- GPT-6 Luna (one run) and DeepSeek V4.1 Flash (one run): never got a build through (5 and 8 failed builds).
- DeepSeek V4.1 Flash (other run): built an app without the W5500 part, so it had no network.
- MiniMax M3: published on other topics but never on `greenhouse/temp` with the temperature.

Haiku 5.5 is the best value here: same pass rate as Sonnet at about one fourteenth of the cost, no failed builds.
Results: `~/.cache/simora/evals/20261201-openrouter-harder/results.json`.
