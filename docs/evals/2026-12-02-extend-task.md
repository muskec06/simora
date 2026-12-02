# Workbench assistant on extend-thermostat (2026-12-02)

A working thermostat is given; the request adds away mode (button, LED, 16 C frost setpoint) and a web API,
and the old behaviour (hysteresis, the serial line) must keep working. Three runs per model, prompt v3.
OpenRouter for five models ($0.28), Sonnet 5.5 as a local Claude subagent.

| Model | Passed | Cost | Failed builds |
|---|---|---|---|
| Claude Sonnet 5.5 (local subagent) | 3 / 3 | no key (~79 k tokens a run) | 0 (13 builds) |
| Claude Haiku 5.5 | 3 / 3 | $0.054 | 0 |
| GPT-6 Luna | 3 / 3 | $0.018 | 7 |
| DeepSeek V4.1 Flash | 2 / 3 | $0.024 | 6 |
| GLM-5.3 | 1 / 3 | $0.124 | 9 |
| MiniMax M3 | 0 / 3 | $0.057 | 5 |

- GLM-5.3 (2 runs) and MiniMax M3 (2 runs) never got the combined app (I2C, SPI Ethernet, web server, button
  interrupt) to build. MiniMax M3's third run built but its API printed empty numbers (`"temp":,`).
- DeepSeek V4.1 Flash once handed in a last good build that lacked the Ethernet module and the relay.

Grading changed once: the first version required the old serial line word for word; Luna and Haiku kept the
behaviour but added the setpoint to the line, which the request does not forbid. The check now allows extra
fields, and every answer was graded again (marked `regraded`).

Found while running, both fixed:
- `press` on the pin of a button part did not reach the firmware (a Sonnet agent reported it); it now takes the
  part's name, and a part's pin goes through the part.
- A MiniMax M3 firmware read unmapped memory in a loop again and stalled the round. Sessions now stop after
  1000 such accesses with a bus-fault error (the chip would HardFault on the first), and build_and_run reports
  the faults with address, pc and function.
