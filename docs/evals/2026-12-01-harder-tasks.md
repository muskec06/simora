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
