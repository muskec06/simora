# Phase 27 — Everything at once, projects that keep their inputs

| Step | State | Commit |
| --- | --- | --- |
| [01-features-together](../steps/phase-27/01-features-together.md) | done | f160bda |
| [02-saved-inputs](../steps/phase-27/02-saved-inputs.md) | done | 797b7d3 |
| [03-network-apps-speed](../steps/phase-27/03-network-apps-speed.md) | done | 039a3e3 |
| [04-gate](../steps/phase-27/04-gate.md) | done | d629b5b |

Gate: full run 51942127631 on 2ef816f: 848 of 848 pairs, 539 part tasks, 337 features (23 refused), 1804 pin checks, 20 stress runs. One job was red on the first try (the hint of
the Nucleo F411RE, see the note of 04) and green on the second.

## Handoff notes

### phase-27/04 — done (d629b5b)
- Full run 51942127631 on 2ef816f: everything green but one job on its first try, green on the second: the hint of the Nucleo F411RE (Renode, not touched by patch 0027).
- The page gave up on a hint after 15 s of wall time, and the runner had simulated less than one second of it. It counts the device's time now (`doTry` in bench.js,
  at most six times as much wall time), also between a hint's own actions. A release less than 50 ms after its press waits (`PRESS_S`, simora/liveinput.py):
  a session that was 62 s behind lost the press.
- Next step will use: the sleep models of the engines (docs/lessons.md, grep "sleep"); nothing measures the time asleep yet.
- Run: `HINTS="nucleo_f411re" python3 checks/web_page.py --chrome /opt/pw-browsers/chromium hints`
- Decision: T-045, phase 28.

### phase-27/03 — done (039a3e3)
- QEMU patch 0027: with a network an idle chip keeps the host's pace. ESP32 0.46, S3 0.58, C3 0.76 of real time before, 1.00 now (http_client in a session; docs/lessons.md,
  "The pace of an app with a network"). Two causes: late waits added up; a lost wake-up with two cores. Draft for QEMU: docs/upstream/qemu-icount-lost-idle-wait.md.
- checks/net_pace.py `pace(spec, out, realtime, slow_s)`: session, unpaced (the chip must not outrun the host) and a twin; runs in the full run's `page` job.
- Run: `python3 checks/net_pace.py --boards esp32c3`

### phase-27/02 — done (797b7d3)
- simora/keptinputs.py: `LiveSession.restore(inputs)`, `on_keep(key, message)`, `scenario_board(board, inputs, recordings)`. The page keeps the last value or signal of
  each input with the project (message `keep`, docs/live-protocol.md); `build_run` and simora.json take them as `inputs`. Not kept: docs/limits.md.
- simora/projectzip.py: `sim/scenario.yaml` in the zip starts with the same inputs; recordings are CSV files beside it. None for apps with a radio or updates, or on the i.MX RT.
- The event log shows the chip setup note ("chip setup: i2c0: no pin carries SCL"), once each.
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium inputs_c3 inputs_f411`

### phase-27/01 — done (f160bda)
- checks/feature_matrix.py: features `all together` (network, MQTT, I2C, SPI, ADC, PWM, settings, interrupt, timer, task) and `all with an ADC stream`: 24 of 24 boards,
  twins fail. They run in the full run's `features` jobs.
- QEMU patch 0025: the timer groups lost time when an alarm ran late; an ESP32 timer could stop for good (spikes/timer-late). 0026: with a network an idle chip slept past
  its next timer on a busy computer. Draft for Espressif: docs/upstream/espressif-qemu-timer-group-late.md.
- Verino a3bc643: with an ADC stream the application's task could stay at priority 20 (spikes/stream-lock).
- Run: `python3 checks/feature_matrix.py --features "all together" --boards esp32c3,blackpill`
- Full run 51929760153: every job green; on main.

### phase-27/03 — done (039a3e3)
- QEMU patch 0027: with a network an idle chip keeps the host's pace. ESP32 0.46, S3 0.58, C3 0.76 of real time before, 1.00 now (http_client in a session; docs/lessons.md,
  "The pace of an app with a network"). Two causes: late waits added up; a lost wake-up with two cores. Draft for QEMU: docs/upstream/qemu-icount-lost-idle-wait.md.
- checks/net_pace.py `pace(spec, out, realtime, slow_s)`: session, unpaced (the chip must not outrun the host) and a twin; runs in the full run's `page` job.
- Run: `python3 checks/net_pace.py --boards esp32c3`
