# Workbench assistant on the hard tasks (2026-12-02)

Four new tasks (`level: hard`): smart-button (short and long press, 2 Hz blink), web-setpoint (JSON API,
POST with 400 on bad input, hysteresis), meter-gateway (Modbus meter to MQTT, alarm coil from MQTT, unknown
payloads ignored) and alarm-panel (esp32c3; exit and entry delays, disarm during entry). Each has a broken
twin that fails on the intended check (`simora eval --selftest`, 8/8).

`simora eval`, prompt v3, two runs per model and task, OpenRouter, $2.07 in total.

| Model | Passed | Cost | Calls | Failed builds |
|---|---|---|---|---|
| GPT-6 Luna | 8 / 8 | $0.024 | 65 | 2 |
| Claude Haiku 5.5 | 8 / 8 | $0.106 | 69 | 1 |
| Claude Sonnet 5.5 | 8 / 8 | $1.436 | 61 | 3 |
| DeepSeek V4.1 Flash | 7 / 8 | $0.065 | 79 | 10 |
| GLM-5.3 | 7 / 8 | $0.311 | 73 | 2 |
| MiniMax M3 | 6 / 7 | $0.126 | 70 | 9 |

MiniMax M3 has seven runs: the eighth (web-setpoint, run 2) was lost when its firmware read unmapped memory
in a loop and the run stalled (see below).

Misses: GLM-5.3 and DeepSeek V4.1 Flash each had one meter-gateway run with no build that compiled (Modbus,
RS-485 and MQTT in one app); MiniMax M3 had one alarm-panel run whose LED and buzzer were never driven.

## What this says

- These tasks are harder to write than the first set, but not harder for the models: 45 of 47 runs passed,
  and the cheapest model (GPT-6 Luna, 2.4 cents for eight runs) passed all of them. Precise, complete
  specifications with standard patterns (state machines, hysteresis, input checks) no longer separate the
  models. The cost to get there does: failed builds range from 1 (Haiku) to 10 (DeepSeek V4.1 Flash).
- Harder for models would be: a vague request that needs a question or a sensible default, an existing
  project with a bug to find from its symptoms, a resource limit (RAM, timing) to meet, or a datasheet-only
  device with no driver.

## Found while running

- A MiniMax M3 firmware read unmapped memory in a loop. Renode logged one warning per access: renode.log
  reached 1.6 GB in minutes, filled the disk and killed the run. Fixed: past SIMORA_ENGINE_LOG_MB (20) only
  errors are logged. Such firmware still runs about 100 times slower than real time; the assistant is not
  told why.

Results: `~/.cache/simora/evals/20261202-openrouter-hard/results.json`.
