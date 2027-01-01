# Evaluations of the workbench assistant

One note per round, named `<date>-<round>.md`; raw results in `~/.cache/simora/evals/<date>-<round>/results.json`.

The combined report (Turkish, kept up to date after every round) is a Claude Doc:
https://claude.ai/artifact/YP4AbhWr8rKKBm39ZffMpF

After a new round: add its note here, then in the report add the round at the top of "Turlar", a row to
"Tur kaydı", and update "Özet" and the "Genel karşılaştırma" chart.

## Notes

| Date | Note | What |
|---|---|---|
| 2027-01-01 | 2027-01-01-r28.md | power warning, phone set-up, battery scale, loose cable: Haiku 4/4 |
| 2026-12-26 | 2026-12-26-r27.md | signals, flash life, updates, a second core: Haiku 5/6; after the fixes 3/3 on fresh tasks |
| 2026-12-22 | 2026-12-22-r26.md | Haiku 5.5 as subagents on the 12 tasks of rounds 15 to 18: 12/12 |
| 2026-12-05 | 2026-12-05-r20.md | two hard tasks with traps (greenhouse-mux, press-counter-int), Sonnet 2/2 and Haiku 2/2 |
| 2026-12-05 | 2026-12-05-r21.md | contact bounce not named in the prompt (bounce-counter), Sonnet 1/1 and Haiku 1/1 |
| 2026-12-05 | 2026-12-05-r22.md | bounce-counter with the bounce parameter and folder hint removed, Sonnet 1/1 and Haiku 1/1, both debounced in the first build |
| 2026-12-05 | 2026-12-05-r23.md | LTE telemetry through coverage loss on the Quectel modem model (lte-telemetry), Sonnet 1/1 and Haiku 1/1 after a check-order fix |
| 2026-12-05 | 2026-12-05-r24-r25.md | a connection that goes silent (lte-silent): round 24 not counted (hint in the driver docs), round 25 Sonnet 1/1 and Haiku 1/1 |
| 2026-12-05 | 2026-12-05-r19.md | S3-10 parts and mux-counter, Sonnet 5/5 and Haiku 5/5 as subagents |
| 2026-12-04 | 2026-12-04-r18.md | 74HC165 shift-in and keypad-keys, Sonnet subagent 2/2 |
| 2026-12-03 | 2026-12-03-r17.md | TM1637 tm-counter and HX711 kitchen-scale, Sonnet subagent 2/2 |
| 2026-12-03 | 2026-12-03-r16.md | 74HC595 shift-digit, Sonnet subagent 1/1 |
| 2026-12-03 | 2026-12-03-r15.md | Motor and panel parts (Sonnet only) |
| 2026-12-02 | 2026-12-02-r14.md | RAM budget (ram-logger) |
| 2026-12-02 | 2026-12-02-r13.md | Timing tasks (responsive-probe, smart-button) |
| 2026-12-02 | 2026-12-02-r12.md | Longer feature tasks (extend-dashboard, extend-alarm-mqtt) |
| 2026-12-02 | 2026-12-02-v41-mixed.md | After Verino change note 0020 and prompt v4.1 |
| 2026-12-02 | 2026-12-02-prompt-v4.md | Failed builds by cause; prompt v4 |
| 2026-12-02 | 2026-12-02-extend-2.md, 2026-12-02-extend-task.md | Features added to working apps |
| 2026-12-02 | 2026-12-02-debug-tasks.md | Bug hunt, register map, vague request; Sonnet as a local subagent |
| 2026-12-02 | 2026-12-02-hard-tasks.md | Four hard tasks |
| 2026-12-01 | 2026-12-01-harder-tasks.md | MQTT and Modbus tasks |
| 2026-12-01 | 2026-12-01-openrouter.md | OpenRouter, six basic tasks |
| 2026-12-01 | 2026-12-01-claude-subagents.md | Claude subagents, prompt v1 and v2 |

Pricing inputs from these rounds: `docs/pricing-inputs.md`.
