# S3 — Web product plan

Decisions by the maintainer (2026-11-29, S2-04 part 1):

- **Audience:** professional teams first; education and hobby plans can follow.
- **First MCUs:** ESP32, ESP32-C3, BlackPill F411 (STM32F411CE).
- **Where the simulation runs:** on the server (revised 2026-11-29; the first answer was the browser). QEMU and
  Renode stay native on Simora hosts; the browser only draws. Performance and the visual view are the priorities:
  the page renders boards, parts and signals itself from a live state stream, so the picture does not depend on
  the engine, and the server sends events (pin changes, PWM duty and frequency, OLED frames, LED colours, UART,
  sensor values), never video.
- **Product shape:** paid subscription; a chat in the browser where an AI agent picks the MCU, wires the sensors
  (Verino pin solver decides, the model proposes), writes the code with Verino and its drivers, builds it and runs
  the firmware in the emulator with simulated sensors and a professional visual view.

Open: prices and plan limits, the AI provider and its cost per chat, the name (T-007), hosting.

Market notes (2026-11): Wokwi (browser simulation, Hobby $7 and Hobby+ $12 a month), Velxio (open source, QEMU fork
for the ESP32 family, 30+ boards, AI agents), Cirkit Designer (Rust/WASM ESP32 and S3 emulator with an AI agent),
Simantic (YC F26, simulator for AI coding agents), Chiplab (MCP server, STM32 and nRF52). The edge to aim for:
same app on several chip families, scenario tests that run in CI, the pin solver as the source of truth.

## Measurements (2026-11-29, this 2-vCPU host, spike `i2c-env`, CI mode)

| Board | Engine | Peak RSS | Wall / virtual time | Cold build |
|---|---|---|---|---|
| BlackPill F411 | Renode 1.17 | 929 MB | 23.9 s / 4.4 s | 36 s |
| ESP32 | QEMU xtensa, icount 5, sleep off | 112 MB | 10.5 s / 4.5 s | 135 s |
| ESP32-C3 | QEMU riscv32, icount 5, sleep off | 38 MB | 3.8 s / 4.7 s | 111 s |

Renode alone starts in 1.8 s; the rest of its wall time is platform setup and Simora's stepping. Consequences:
Renode sessions cost 8 to 25 times the memory of QEMU ones; ESP-IDF cold builds are far too slow for a chat;
icount shift 5 runs compute-heavy code about 8x slower than a 240 MHz ESP32, so the interactive mode needs
real-time pacing instead of CI's deterministic stepping.

Sharing measurements (same host):

- Renode, one process, idle STM32F4 machines (`stm32f4.repl`): 0 machines 321 MB, 1: 375 MB, 4: 465 MB,
  8: 523 MB. One process per machine would be 8 x 375 MB = 3 GB; eight in one process share the .NET runtime.
  Running machines grow (translation cache, Simora's full platform): the scenario above peaked at 929 MB.
- QEMU ESP32-C3: four sessions at once on 2 vCPUs all pass, wall 4.9 to 5.3 s each (3.8 s alone); about 14 MB
  of each 38 MB RSS is shared clean (executable and libraries). Simora's Python runner: 29 MB per session.
- CPU, not RAM, is likely the limit for QEMU sessions; the CPU cost of a real-time session is still unmeasured.

CPU per session (2026-11-29, `realtime: true`, spike `i2c-env`, this 2-vCPU host; the report now carries
`engine_cpu_s`, `engine_cpu_setup_s`, `runner_cpu_s` and `realtime_lag_max_s`):

| Board | Start-up CPU | CPU per virtual second (steady) | Fell behind the wall clock by |
|---|---|---|---|
| BlackPill F411 (Renode) | 5.6 to 6.0 s | 2.0 cores | 0.5 s |
| ESP32 (QEMU, icount 5) | in the run | 1.0 core | 0.7 to 0.8 s |
| ESP32-C3 (QEMU, icount 5) | in the run | 0.36 core | 0 |

On CPU alone a 16-vCPU host holds about 40 C3, 15 ESP32 or 7 BlackPill live sessions: CPU, not RAM, sets the
price. Tried without effect on Renode: global quantum 1 ms and 10 ms, and `delay_ms` sleeping in WFI instead of
polling the tick (reverted, no measured gain). `icount: off` stops Simora's QEMU run control ("QEMU did not
stop after RUN"): a live session needs a free-running mode (host-paced, no stepping), which CI does not.

Renode follow-up (same day): the emulation runs on Renode's monitor thread (`SocketServerProvider`, 4.9 CPU s
for 4.4 s of virtual time); start-up and .NET tiered compilation add the rest. `emulation SetAdvanceImmediately
true` saved about 11 % (2.10 to 1.86 cores), `WfiAsNop false` nothing; the stock `stm32f4.repl` platform without
Simora costs the same order, so the cost is Renode's, not Simora's bridges. Profiling inside .NET needs a new
tool (dotnet-trace): asked before downloading. For the BlackPill tier: price it higher, profile Renode, or move
STM32 to another engine later.

Profiled with dotnet-trace (2026-11-29, approved; .NET 8 runtime and the tool under `ext/`, outside the repo):
- Renode's monitor socket writer busy-polls 60 ms after every write (`SocketServerProvider.WriterThreadBody`,
  `MaxReadThreadPoolingTimeMs = 60`): 2.1 CPU s in 4 s with 100 ms slices. Simora now drives the monitor over
  stdin/stdout pipes (`--console --plain --hide-log`, log via `logFile`): BlackPill real-time 2.41 to 1.82
  cores per virtual second, lag 1.28 to 0.31 s, same scenarios pass (i2c-env, modbus with a serial terminal,
  buses, stream, RT1064 gps/knob/pot, and their twins).
- `DOTNET_TieredCompilation=0` saves another 0.2 to 0.5 core but adds about 2.5 CPU s at start: for the warm
  pool, not for CI runs. 1 s slices instead of 100 ms save more (fewer monitor round trips): the live mode.
- Native emulation (tlib) took about 0.45 core of wall time; `delay_ms` in WFI changed nothing measurable.

Free-running QEMU tried and dropped (same day): a `GO` run-control command let the VM run on host time with no
stepping. Steady CPU then was 0.90 core for the ESP32 and 0.88 for the C3 (icount off), 0.89 and 0.84 with
icount 5 and sleep on, and the C3 in that last setting stopped advancing. Stepped real time (RUN slices, the
runner waiting between them) costs 1.0 and 0.36 core: the VM is paused, not spinning, between slices. Live
sessions therefore keep Simora's stepping with `realtime: true`; an input waits at most one slice (100 ms).

Session start (2026-11-29, warm disk cache, wall time from `simora run` to the firmware's first output):

| Board | First UART output | Where the time goes |
|---|---|---|
| ESP32-C3 | 1.4 s | Python start, flash image 0.08 s, QEMU, ROM and bootloader |
| ESP32 | 3.3 s | as above; flash image 0.7 s the first time, 0.08 s cached |
| BlackPill | 3.5 s | Renode 1.6 s, C# models 0.3 s (4.1 s before the compiler cache), platform 0.85 s, ELF 0.4 s |

Simora now runs Renode with its own config (`~/.cache/simora/renode.config`, compiler cache on, `--config`).
A warm pool would cut the rest: QEMU started paused (`-S`) with the flash swapped in before the first run,
Renode with the C# models and the platform already loaded (per session only the ELF and the parts, under 1 s).
It belongs to the session service (S3-02), not to the CLI.

Upstream: Renode's busy-polling monitor socket writer is worth an issue at renode/renode-infrastructure;
public, so only with the maintainer's approval.

## Phases

- [x] **S3-00 Technical debt before the product.**
  - [x] Driver spikes on the ESP32-C3 (2026-11-29): `i2c-air`, `i2c-env`, `i2c-imu`, `i2c-io-rtc`, `i2c-meter`,
    `i2c-misc`, `oled`, `spi-thermo`, `spi`, `accel` have an `esp32c3` env and a scenario with twin; all pass
    (I2C0 on GPIO4/5, SPI2 SCK 6 / MOSI 7 / MISO 2, chip selects GPIO10 and GPIO3).
  - [x] Sensor model fidelity (2026-11-29): every `models/<name>.yaml` has a `fidelity` block (modelled, timing,
    not modelled); `python -m simora models [--json|--markdown]` lists them; `docs/models.md` is the generated
    table, kept current by `tests/test_model_catalog.py`.
  - [x] Driver spikes on the other STM32 boards (2026-11-29): the eight spikes above that ran only on the
    BlackPill, ESP32 and RT1064 gain `bluepill_f103c8`, `nucleo_g071rb` and `nucleo_l476rg` envs with scenarios and
    twins (same pins as the BlackPill: I2C1 PB7/PB6, SPI1 PA5/PA7/PA6); all pass, every twin fails at its step.
    With `accel` and `spi` (already there), all 21 I2C/SPI drivers now run on BlackPill, F103, G071, L476, ESP32,
    ESP32-C3 and RT1064 (bme280 through Verino's `weather` example); on the ESP32-S3 only `accel` and `spi` (no driver-spike envs there yet).
- [x] **S3-01 Interactive engine spike (server).** (2026-11-29) Done so far: `realtime` board option, CPU counters in the
  report, the CPU table above. Renode monitor over pipes (-25 % CPU). Live sessions use stepped real time
  (free-running QEMU measured worse). Renode compiler cache. Start times measured; the warm pool moves to
  S3-02. For ESP32, ESP32-C3 and BlackPill: a real-time mode (wall
  time = virtual time), a warm pool of booted machines and a fast firmware swap (QEMU snapshot or reload, Renode
  `LoadELF` into a prepared machine, its Save/Load state), several Renode machines in one process to share the
  .NET runtime (check that each machine keeps its own time: separate synchronisation, no machine slowing the
  others; one crash must not take many users down, so cap machines per process). Measure CPU per real-time
  session for each board; idle sessions pause, then hibernate to disk (QEMU snapshot, Renode Save) and free their
  RAM; one model-runner service per host instead of one Python process per session; KSM for identical QEMU guest
  pages, measured against its scan cost; per-session cgroup limits. Targets: session start under 3 s, input to visible change under 100 ms on the server, memory per
  session measured.
- [ ] **S3-02 Live state protocol, run API and session service.** First slice done (2026-11-29):
  `simora/live.py`, `simora live` (headless, records `session.jsonl`), `simora serve` (WebSocket, 127.0.0.1,
  one session per connection), protocol in `docs/live-protocol.md`, session files with `live: true`
  (`spikes/i2c-env`, `spikes/oled`). Checked end to end on the BlackPill: sensor inputs change the firmware's
  output within one print cycle, OLED frames arrive as packed bits, bad inputs answer `error`. Measured lag on
  this host: 0.65 to 0.78 s (i2c-env), 3.6 s (oled: a full frame is 1 KB of byte-wise I2C through Renode).
  ESP32-C3 session (`spikes/i2c-env/sim/session-esp32c3.yaml`): lag 0.012 s, 2.9 CPU s for 5 s including
  boot. Renode OLED cost (oled spike, 4.9 to 5.0 cores per virtual second): the I2C bridge is not it (131
  transactions in 1.3 s, about 30 bytes each); global quantum 1 ms / 10 ms made it worse (5.7, 5.5), serial
  execution and AdvanceImmediately no better; the profile shows the CPU thread's time-sync spinning and MMIO
  register reads (status polling). Left open; the ESP32/C3 tier is the cheap one for displays. Re-measured 2026-12-02 (Renode 1.17, F411 at 100 MHz, live 13 s minus 3 s): 1.8 CPU s per virtual second (1.4 cores; the session runs at 0.76x real time) with Simora's I2C controller, 2.0 with Renode's STM32F1_I2C; the app draws two frames and then waits in `vr::delay_ms` (WFI between SysTick ticks), so this is the idle cost of a BlackPill session, not the OLED. The 4.9-core figure no longer holds. Solved 2026-12-03: that firmware was built before Verino's WFI delay_ms (682f9f5, 2026-12-01) and executed 100 M
  instructions per virtual second while "idle"; rebuilt, the CPU runs 17 k instructions per virtual second, but Renode
  still let the sleeping CPU's time pass at host speed and spun (1.59 CPU s per virtual second, CI mode). `emulation
  SetAdvanceImmediately true` (on by default in the Renode engine, not under GDB; SIMORA_ADVANCE_IMMEDIATELY=0 turns it
  off) jumps to the next timer event: idle 0.32 CPU s per virtual second and 5x faster than real time in CI mode; the
  live OLED session 13 s: engine CPU 24.45 -> 9.72 s, worst lag 1.80 -> 0.20 s. Every Renode scenario and twin passes
  (Verino examples and spikes). Found on the way: Verino's i.MX RT delay_ms returned up to a tick early and spun
  (the strict AHT20 model saw its read 79.985 ms after the trigger); fixed in Verino like STM32 (one tick more, WFI).
  Server limits and pause (2026-11-29): `--max-sessions` (busy answer), wall and paused time limits,
  `pause`/`resume` (paused Renode BlackPill: 0.13 core). Warm Renode pool in `serve` (`RenodePool`: a process at its first prompt with the C# models the
  sessions used preloaded): BlackPill first output 3.9 s to 1.7 s after connecting (`SIMORA_POOL=0` turns it
  off). WS2812 frames (`spikes/ws2812/sim/session-esp32c3.yaml`) and DAC levels (Verino
  `examples/dac/sim/session-esp32.yaml`) stream too. Platform preloaded too (2026-11-30): the warm process
  also creates the last session's machine (`learn_platform`, cached .repl keyed by its text); a session with the
  same platform skips `mach create` and the 1.0 s platform load, another board removes it first. BlackPill
  i2c-env first output: 3.8 s (no pool), 2.0 s (warm process), 0.9 to 1.1 s (platform preloaded). Hibernation (2026-11-30): a Renode
  session paused for `hibernate_s` (server default 30 s) is saved with Renode's Save (815 KB for the BlackPill
  i2c-env, 0.6 to 0.9 s) and its process ends; `resume` starts a Renode (warm from the pool: 1.25 s, cold 3.3 s),
  loads the snapshot and goes on at the same virtual time; the bridges (SocketI2C/SPI, GpioWatch, PinParts)
  keep their sockets and files out of the snapshot and connect again, the UART goes to a new file. A
  hibernated session does not count as active and may stay so for `hibernated_s` (1 day). Renode sessions
  with CAN, Modbus or GPS hibernate too (2026-11-30): the CAN service and the UART links take a new connection
  after the engine ends, CanBridge.cs keeps its socket out of the snapshot and attaches again, UART links get a
  new server socket terminal; scenario step `hibernate: true` saves, ends and wakes the engine mid-run
  (Verino `can` F446 and `modbus` F401 hibernate scenarios pass, about 4 s per hibernate and wake, twins fail).
  Industrial buses live (2026-11-30): `can`, `modbus` and `gps` events stream, the page sends CAN frames, changes
  Modbus registers and moves the GPS (Verino `can` and `modbus` session files on the F446 and F401: a frame
  from the page sets the setpoint, a voltage from the page switches the alarm relay).
  Logic analyzer (2026-11-30): `capture` collects every edge of the watched pins for up to 2 s of virtual time
  and the page draws it with zoom, pan, frequency, duty and the shortest pulse (Verino `analog` session on the
  BlackPill: PB10 1000.02 Hz 49.9 %, PB6 50.00 Hz 7.4 % at a 1.5 ms servo pulse). Not needed for QEMU (measured 2026-11-30, i2c-env
  live): an ESP32-C3 session holds 40 MB (BlackPill on Renode: 510 MB) and shows its first app line 0.24 s after
  the start (0.76 s on a cold disk cache), so neither hibernation nor a warm QEMU pool pays for itself. Warm pool per board (see
  S3-01). One session = firmware + parts; binary WebSocket stream of state
  events coalesced to the display rate (30 to 60 Hz), derived values computed on the server (PWM duty and
  frequency, WS2812 colours, OLED frame diffs), logic-analyzer captures on request; inputs (sliders, buttons,
  network) go back the same way. The same protocol records a session for replay and for CI reports.
- [x] **S3-03 Fast build service.** (2026-11-29) First slice done (2026-11-29): `simora/build.py`, `simora build <project>
  -e <env>`: build slots at fixed paths (a copied tree rebuilds from scratch: 90 s for the C3), project files
  synced in with unchanged files untouched, the slot that built the project or any warm slot of the board
  preferred, a file lock per slot. Measured (spike i2c-env as two projects): BlackPill cold 7.8 s, then 1.6 s
  for another project; ESP32-C3 cold 93 s, then 4.5 s. A different project normally rebuilds everything
  (another driver set changes include paths; its own sdkconfig and CMakeLists reconfigure ESP-IDF: 19 s), so
  `--base` builds the project's `src/` and `include/` inside Simora's build base (`simora/buildbase`: every
  Verino driver as a library with `lib_ldf_mode = off`, fixed CMakeLists and sdkconfig.defaults with
  Verino's defaults). Any project of the board then compiles only its sources: BlackPill 1.8 to 2.0 s,
  ESP32-C3 6.2 to 6.6 s on a warm slot (cold 11 s and 111 s), unused drivers cost no flash; a spi-thermo
  firmware built this way passes its C3 scenario, its twin fails. `--prewarm` builds every empty slot (at
  server start). Next: wire build + session into the server (S3-05). Prebuilt framework and Verino libraries per board, ccache, only the app
  compiled and linked; target under 10 s from code to firmware. Verino pre-script and pin solver on the server.
- [ ] **S3-04 Visual renderer.** First version done (2026-11-29): `simora/web/index.html`, one file, no build
  step; served by `simora serve` at `/` (live) and replays `session.jsonl` recordings. Dark instrument theme
  (graphite, cyan accent, green for logic high). Panels: parts with sliders and "what is simulated", board
  drawing with lit pins and the bus parts, OLED with pixel glow, WS2812 strip, DAC/PWM meters, buttons for
  watched input pins (live), logic-analyzer signals with PWM bands, serial console with filter, events;
  replay with scrubbing and 0.5x to 4x. Showcase firmware `spikes/demo` (ESP32-C3 climate node: BME280,
  SSD1306, 8 WS2812, PWM fan, button), built with the build base; checked live in headless Chrome (slider
  sets the temperature, the button flips the page). Found and fixed: QEMU sent every PWM edge (25 kHz gave
  7.6 s lag); with `pwm_summary` (on in live sessions) the S3/C3 LEDC model reports duty and period when
  they change ("P" lines on the GPIO channel): the 25 kHz fan runs at 0.01 s lag and 0.14 core. Verino's weather example
  font (prototype `lib/ssd1306`) renders badly on the display (C-12, the maintainer's). Board and part drawings (own artwork), live pins and wires, sensor sliders, OLED
  canvas, LED strips, plots, logic analyzer, serial console; Canvas/WebGL where SVG gets slow. Built first against
  recorded sessions (S3-02 replay), so it does not wait for the live engine. Wiring view (2026-11-30): SPI
  parts get their wires (SCK, MOSI, MISO, CS, power; signal names, not a breakout's silkscreen); pins only on
  the ST morpho connectors are drawn under the header ("CN7-1 PC10"); boards known only by labels (XIAO)
  get two columns marked "pins by label, not by position". Checked in headless Chrome.
  Board view (2026-11-30): in the workbench the board is drawn from its own header rows (or labels), each GPIO
  lit live (PWM, DAC, WS2812 colours as before), the part's name beside its pin, on-board LEDs that are not on
  the header drawn under it and lit by their active level. The generic MCU drawing stays for `simora serve`.
  Motor parts (2026-12-02, maintainer's request after a competitor review: Wokwi has servo, stepper and A4988
  only, SimulIDE and PICSimLab have DC motors, Tinkercad a DC motor on the Uno, Cirkit Designer ESP32-S3
  only). Step 1 done: `motor`, a DC motor behind a TB6612FNG, L298N or DRV8833 (`simora/motors.py`: each
  driver's datasheet truth table, PWM averaged to a drive of -1..+1, a first-order speed model with brake and
  coast time constants and a load slider; rpm_max, tau_ms, coast_tau_ms are the user's motor's). The pin
  solver gives one pin per driver input (pins.h MOTOR_IN1/IN2/PWM or EN), the wiring view adds VCC, GND,
  STBY and a note that VM is not the board's; the page turns a wheel at the model's rpm. Checks `spins`
  and `stopped`; eval `motor-speed` (C3: pot speed, button direction) passes, its twin fails. Measured: the
  C3's ADC reads 3.3 V as about 2.7 V (the task keeps the knob under it). Step 2 done (2026-12-02):
  `stepper` on an A4988 (rising STEP edges, DIR) or a ULN2003 + 28BYJ-48 (coil patterns decoded in the
  half-step sequence, 4096 half steps a turn; opposite coils and four-apart jumps count as lost; patterns
  shorter than 50 us ignored) with steps faster than max_pps lost (`simora/steppers.py`). Live spike
  (`spikes/stepper`, C3): 100 forward + 50 back at 400 steps/s ends at 90.0 deg (120 rpm while moving),
  1024 half steps at 500/s at 90.0 deg (7.3 rpm), nothing lost. Check `turned`; eval `stepper-index`
  passes, its twin (2000 steps/s) loses half its steps and fails. Step 3, first scene (2026-12-02): `tank`
  (`simora/scenes.py`): a pump pin (level or PWM share of pump_lpm, active high or low), a level
  transmitter on an ADC pin (0 V empty, vref full, sent when it moves 5 mV), a drain the user opens, overflow
  and dry time counted. Check `holds` (the level stays in a band for a time); eval `tank-control`
  (hysteresis 45/55 % under three drain settings) passes, its twin (millivolts compared with percent)
  overfills and fails. Second scene (2026-12-02): `room`, a heater and a fan on pins setting the
  temperature_c input of a sensor part already on the board (first order toward ambient + heater x rise_c,
  the fan carries heat out fan_gain times faster; the user sets the outside temperature; the sensor's slider
  follows). `holds` takes `c: [lo, hi]` for a room; eval `room-thermostat` (SHT3x, 24.5/25.5 C hysteresis
  at outside 20, 12 and 22 C) passes within 23..27 C (a 1 s reading period overshoots about 0.8 C), its
  twin (comparison reversed) stays at outside temperature and fails. Step 4, small parts (2026-12-02):
  `ntc` (10 k / beta 3950 divider by the beta equation, a single ADC pin), and in `simora/panel.py`
  `joystick` (X, Y to ADC, SW), `encoder` (A, B with pull-ups, one full quadrature cycle per detent, one
  transition per slice: about 0.2 s a detent) and `sevenseg` (a pin per segment, common cathode or anode,
  read as a character). Part inputs can name which input (`part` message `input`, eval `what`). Evals
  `ntc-thermometer` (C3; the twin's divider is the wrong way round) and `encoder-digit` (BlackPill; the twin
  counts backwards) pass, twins fail; on the page four clicks on the knob show "4". `fan` (maintainer's
  question): one PWM pin (25 kHz for a 4-pin fan), speed from the duty with spin-up and coasting time
  constants (`motors.drive` "fan"), spinning blades on the page; eval `fan-curve` (NTC 30..40 C to 0..100 %)
  passes, its reversed twin fails. `fan4` (2026-12-03) adds the tachometer: on QEMU boards the session
  places two pulses a turn in virtual time ahead of QEMU's own clock (the `I pin level at` timed inputs),
  and encoder turns land 2 ms per transition the same way; Renode has no timed inputs (tach stays high,
  encoder one transition per slice). Eval `fan-tach` (count the pulses, pot 25 % and 60 %: 750 and 1800 rpm)
  passes, its twin (one pulse a turn) reads double and fails. Measured on the way: QEMU's clock runs ahead
  of the session's slice tags (each stop overshoots and the overshoots add up: 0.30 s after 20 s), so timed
  inputs are placed after `engine.clock`, QEMU's own stop time. Left out: matrix
  keypads and multiplexed displays (they need a pin answer within microseconds or per-millisecond
  sampling; the session works per slice), electrical and torque models, BLDC/FOC, fast encoders on Renode, 3D.
- [x] **S3-04b Board and module catalog** (maintainer's request, 2026-11-29). Users pick the dev board and the
  breakout modules they own, not a bare chip: a GY-BME280, an "0.96 inch OLED", an ESP32-C3 SuperMini. A
  board fixes the pins it brings out, their labels, its LEDs and buttons and the pins it reserves; a module
  fixes the chip, its address (and the jumper that changes it), its pin labels and supply. Data lives in
  Verino's `chipdata/` (boards exist there for four ESP32 boards; `chipdata/modules/` is new), every fact with
  its source, read by the pin solver, the workbench and the assistant ("the tool decides").
  1. Board data: header pins with labels and positions (for the drawing), on-board devices with active level,
     reserved and strapping pins, labelled default buses. First boards, all on simulated chips: ESP32-C3
     DevKitM-1, ESP32-C3 SuperMini, Seeed XIAO ESP32C3, ESP32 DevKitC V4, NodeMCU-32S, BlackPill F411CE;
     then XIAO ESP32S3, ESP32-S3 DevKitC-1, Blue Pill F103, the Nucleo boards, MIMXRT1064-EVK.
     *Progress 2026-11-29 (Verino ad653c3):* `tools/boards.py` checks and exports header rows, labels and
     on-board parts; done for ESP32-C3 DevKitM-1, ESP32 DevKitC V4 (Espressif guides), XIAO ESP32C3 (Seeed
     wiki: labels only, the text gives no header order) and BlackPill F411CE (stm32-base.org, WeAct README).
     NodeMCU-32S and the SuperMini have no vendor pinout I can read yet (no official SuperMini vendor); they
     wait for a source the maintainer accepts and stay out of the UI until then (maintainer, 2026-11-29);
     which other boards to add is decided later with the maintainer.
  2. Modules for models Simora has: GY-BME280, BH1750 (GY-302), SSD1306 0.96" I2C, DS3231 (ZS-042),
     INA219, INA226, ADS1115, MCP23017, PCA9685 16-channel, PCF8574 expander, MCP4725, MAX6675 and MAX31855
     with a K thermocouple, MCP3008, SHT31, AHT20, SCD40/41, LIS3DH, LSM6DSO, WS2812 strips and rings,
     W5500 Ethernet, micro-SD module. Parts of a module that are not modelled are listed (the ZS-042's
     AT24C32 EEPROM, a backpack's LCD).
     *Progress 2026-11-29:* Verino `chipdata/modules/` + `tools/modules.py` (source line, default address,
     quoted jumper options, pin labels, signals, supply); first eight from the Adafruit Learning System guides:
     BME280, 0.96" 128x64 OLED, DS3231, ADS1115, BH1750, INA219, SHT31-D, AHT20. Simora `simora/hwcatalog.py`
     reads boards and modules, keeps only modules whose chip is a model and whose addresses the model answers
     on, and offers every model as a generic "<chip> breakout" without invented labels; the workbench catalog
     carries both. No-name modules (GY-BME280, GY-302, ZS-042, ...) need a source per fact before they get
     labels of their own.
  3. Simple parts with no bus model, from GPIO, PWM and ADC only: LED, push button, potentiometer, LDR
     module, relay module, buzzer, PIR (HC-SR501), servo (SG90, pulse width shown as an angle).
     *Progress 2026-11-29:* `simora/gpioparts.py` (led, relay, buzzer, servo, button, pir, pot, ldr), board key
     `gpio_parts`, live messages `part` / `part_input`, a Parts card on the page; input parts start at their
     idle level. Run end to end on the ESP32-C3 in `spikes/gpio-parts`. Found on the way: a steady level after
     a QEMU PWM summary was dropped (fixed in live.py); the C3 ADC read 1.65 V as 1836 mV (the model's linear
     code against ESP-IDF's curve fitting on QEMU's eFuse). Fixed 2026-12-01: the model gives the code that
     calibration reads back as the pin level (within 2 mV; 12 dB saturates at 2727 mV); Verino's analog, stream
     and arduino_basics C3 scenarios now check exact millivolts.
  4. Workbench: board and module pickers, auto-wiring by the pin solver (module pins to labelled board pins),
     a breadboard view (board drawn from its header data, modules as drawn parts, wires coloured by signal),
     the assistant choosing modules by name.
     *Progress 2026-11-30:* the workbench parts list picks breakout modules (address from the module's jumper
     options), generic chips and simple parts; `resolve_parts` (simora/app.py) runs Verino's pin solver on ESP
     boards (pins left on "auto", given pins checked too), adds the board's own LED and button, and writes
     `include/pins.h` (pins::LAMP, pins::I2C_SDA, pins::ENV_ADDR) into every build; the page shows the
     chosen pins and pins.h live. The assistant has list_modules, wire and part_input and is told to use
     pins.h names. BlackPill: Verino's STM32 solver (tools/pins_stm32.py, 2026-11-30) picks and checks pins too. Run end to end in
     the page: Adafruit BME280 at 0x76 + LED + servo + pot on the C3. Wiring view (Board | Wiring in the board
     panel): `hwcatalog.wires` decides every wire (module signals to the I2C pins, power, the address jumper
     from the module's own words, simple parts by type and active level, SG90 and PIR on 5V when the header
     has it); the page draws the board's two header rows from Verino's data and routes far-side wires over the
     top. Drawn as a wiring diagram, not as breadboard holes.
  5. Popular modules that need a new model and driver, in this order: MPU6050 (GY-521), DHT22/DHT11,
     HC-SR04, 16x2 LCD with PCF8574 backpack (HD44780), DS18B20 (1-Wire), BMP280, ST7789/ILI9341 SPI TFT,
     VL53L0X; each with a datasheet-based model, a Verino driver (port-driver rules) and scenario twins.
  Real-hardware checks of the board data stay with the maintainer (A-12).
- [x] **S3-04d Catalog follow-ups.** Done: an STM32 pin solver for "auto" on BlackPill (Verino change note 0013:
  `tools/pins_stm32.py` from the header, the board's taken pins, the console USART, the AF table and the timer
  order `vr::Pwm::begin()` uses; EXTI lines, one pin per timer channel; `resolve_parts` calls it for every board;
  run end to end in the workbench path: LED, pot and DHT22 on auto pins PB2, PB1, PA4 on Renode). TFT and the single-wire
  sensors on Renode (BlackPill scenarios and twins in `spikes/spi-tft`, `gpio-dht`, `gpio-sonar`, `gpio-ds18b20`):
  SocketSPI lines carry virtual time, the D/C pin is wired to the SPI peripheral, and `PinParts.cs` plays the
  DHT frame, the HC-SR04 echo and the DS18B20 slots on instruction-exact time (it also gives IDR the line level:
  Renode's STM32 port knows neither a release by switching to input nor open drain, and keeps no OTYPER). The
  Renode runs found two firmware bugs a board would show: Verino's STM32 `micros()` jumped back at each
  millisecond inside `vr::NoIrq` (the DHT frame failed; now it counts SysTick wraps itself), and the DS18B20 driver's 480 us reset and 60 us write-0
  could end 1 us short of the datasheet minimum (now 500 and 65 us). Earlier: QEMU SPI time stamps (`C` and `X` lines end in
  ` @<ns>`, ESP32 and ESP32-C3; patch 0002 now also carries `hw/ssi/esp32_spi.c`), the TFT model checks the
  software-reset and sleep-out waits when strict (st7789/ili9341 0.2.0) with an early twin
  (`spikes/spi-tft/early`: fails strict, passes lenient); the task-watchdog report of
  polling loops (Verino change note 0012: the app core's idle task is no longer watched), and `task_wdt` is in
  every `hwcheck.yaml` forbid list.
- [x] **S3-04e More boards, modules and connectivity per chip** (maintainer's request, 2026-11-30; done 2026-11-30).
  1. ESP boards and bare modules in the workbench, each fact from Espressif's guide or module datasheet (Verino
     `chipdata/boards`, `module: true` = only the pads are wired). *Done 2026-11-30:* ESP32-S3 DevKitC-1 (J1/J3
     header), ESP32-C3-MINI-1, ESP32-C3-WROOM-02, ESP32-S3-WROOM-1 N8R8; the pin solver keeps to the pads; the S3
     template and a module template run end to end on QEMU. S3-WROOM-1 N8 (no PSRAM: IO35..37 usable) in the
     workbench too, and N8R2 board data (2026-11-30). Seeed XIAO ESP32S3 in the workbench
     (2026-11-30; labelled boards now hand out only their labelled pins). The -U variants (external antenna) have the same pads
     (one datasheet, Table 3-1): they use the same board files.
  2. ESP32-S31-WROOM-1: Espressif's datasheet is a v0.5 pre-release; there is no esp-gpio-tool chip data, no
     PlatformIO/ESP-IDF target in the pinned toolchain and no Espressif QEMU machine (QEMU covers ESP32, C3, S3).
     Waits for all three; then board data first, simulation only with a QEMU machine.
  3. Connectivity tests per chip. QEMU has no radio, so "Wi-Fi" is the network stack over QEMU's Ethernet
     (T-012), BLE is NimBLE over UART HCI to Simora's controller model, ESP-NOW is UDP to the runner (D-054).
     Each with a twin that must fail:
     | test (Verino example)          | ESP32 | ESP32-C3 | ESP32-S3 |
     | HTTP client (net_http)         | yes   | yes      | yes      |
     | MQTT (net_mqtt)                | yes   | yes (2026-11-30; also W5500) | yes (2026-11-30) |
     | ESP-NOW (espnow)               | yes   | yes (2026-11-30) | yes (2026-11-30) |
     | BLE UART service (ble_uart)    | yes   | yes (2026-11-30) | yes (2026-11-30) |
     | SNTP (net_time)                | yes   | yes (2026-11-30) | yes (2026-11-30) |
     | link down/up (net_http)        | yes   | yes (2026-11-30) | yes (2026-11-30) |
     | OTA over HTTP (ota)            | yes   | yes (2026-11-30, after a QEMU cache fix) | yes (2026-11-30) |
     | HTTP server on the device (net_server) | yes (2026-11-30) | yes (2026-11-30) | yes (2026-11-30) |
     W5500 (wired, every board): the workbench example "Ethernet MQTT (W5500)" with the session's broker, publish
     from the page (2026-11-30). The C3 OTA found an Espressif QEMU bug: a cache invalidation did not refill
     mapped flash pages, so the new app ran from copies taken while it was written (fixed in patch 0002; issue
     draft in docs/upstream/). The server runs on a BlackPill with a W5500 too (the W5500 model takes requests into a
     LISTEN socket; Verino vr::net::TcpServer, change note 0015). The workbench
     runs network apps on every ESP board and module (2026-11-30): `vr::net` in the app without a W5500 picks
     the board's `_net` build and QEMU's NAT with the broker; example "Wi-Fi MQTT (ESP)" passes on ESP32,
     ESP32-C3 and ESP32-S3-WROOM-1 (publish lamp/set from the page, the lamp follows). BLE too: `vr::ble` in the app
     picks the `_ble` build (NimBLE over UART1 HCI) and the session's controller model; the page's BLE box is the
     phone (connect, send a line, see notifications). Example "BLE UART (ESP)" passes on ESP32, C3 and S3.
     Servers on the device: an app with `vr::net::TcpServer` gets its port served, and the page's HTTP box
     sends requests (examples "Web server (ESP)" and "Web server (W5500)"; pass on ESP32-C3, BlackPill and
     ESP32 + W5500). The last needed inbound TCP in EthNet: with ESP-IDF's driver the W5500 runs MACRAW and
     lwIP listens, so EthNet now opens the connection to the device from the gateway, as QEMU's hostfwd does.
     The device as an HTTP client: network sessions carry the HTTP stub at 10.0.2.100 with no routes; the page
     sets answers (`http_route`) and sees each request the device made. Example "HTTP client (ESP)" passes on
     ESP32-C3 (404 until the answer is set, then the lamp follows it). Two phones (2026-11-30): each connection
     is a new phone with its own address; step `ble: try_connect` and expectation `{ble: {refused: true}}`;
     Verino's ble_uart scenario-two-phones on C3 and S3 (phone 2 is turned away while phone 1 is connected,
     then gets in and talks), twins fail at step 5. Not simulated (hardware rig): radio behaviour, provisioning (SoftAP, BLE,
     SmartConfig), coexistence, Wi-Fi power save.
  4. STM32 boards. *Done 2026-11-30 (maintainer: go ahead as proposed):* Nucleo-F411RE, Nucleo-L476RG, Blue Pill
     F103C8, BlackPill F401CC in the workbench (Verino board files with sources; the STM32 solver keeps F1 remap
     groups), each running its template on Renode, the W5500 example on the F411RE and the Blue Pill. STM32F767
     (maintainer: "F767/H743 if not hard"): Verino stand-alone (change note 0014) and Renode through
     `simora:stm32f767.repl` (Renode's F746 platform with the F767 memory and Simora's F4 DMA): I2C, SPI and the
     W5500 MQTT example pass on Nucleo-F767ZI; its board file followed (2026-11-30, Zephyr's Arduino map of the Zio
     connectors and UM1974's D11/JP6 note) and the board is in the workbench (template, W5500 MQTT, web server). STM32H743 stays out: Renode's H7 platform has no RCC model and Verino would need
     the H7 clock/power tree, DMAMUX, ADC and SPI blocks. Nucleo-F446RE and Nucleo-G071RB joined the workbench
     2026-11-30 (Arduino pins from Zephyr's board files; template and W5500 MQTT pass on both). Nucleo-L432KC
     followed from ST UM1956 Table 13 (Zephyr's Nano map lists PA6 for both D5 and A5); the solver keeps the
     SB16/SB18 pairs as one signal. ST morpho connectors (2026-11-30): Verino board files carry them for
     Nucleo-F411RE, F446RE (UM1724 Table 29) and L476RG (Table 32); the solver uses them after the Arduino
     header, and the workbench notes where such a pin is (CN7/CN10 pin n). G071RB morpho from Zephyr's
     st_morpho_connector.dtsi (UM2324 shows it only as a figure). Original proposal: first those Verino's stand-alone backend and
     Simora's Renode path already run (spikes on L476, G071, F103): Nucleo-F411RE and Nucleo-F446RE (ST UM1724
     Arduino/Morpho headers, ST-LINK console), Nucleo-G071RB (Cortex-M0+), Nucleo-L476RG (low power), Blue Pill
     F103C8 (popular; clones vary, so stm32-base data only), BlackPill F401CC, Nucleo-L432KC (Nucleo-32). Each
     needs a board file with its header from ST's user manual; the solver then works on it unchanged. Later,
     with a new AF table, clock tree and a Renode platform check: an STM32C0 Nucleo (cheapest), an STM32G4
     Nucleo (motor control, CAN FD), a Nucleo-144 with Ethernet (F767 / H743).
- [ ] **S3-04c Same driver on Simora and on the board.** A driver that passes in Simora must not depend on
  what the simulation forgives. (1) Strict models: models enforce the datasheet timing a real part enforces
  (a read before the conversion time gives stale data or NACK, a DHT read sooner than its sampling period
  answers with the last value, an I2C part answers only after its power-up time), switchable off for quick
  runs; every scenario runs strict. (2) Drivers: no fixed waits shorter than the datasheet, retries where the
  datasheet allows a first read to fail (DHT after power-up), wrong-chip ids reported by value, 5 V parts
  documented (HC-SR04 echo, LCD backpack pull-ups). (3) Each new spike gets a `hwcheck.yaml` with plausible
  ranges instead of scenario values, so `tools/hwcheck.py run` checks the same firmware on a board and
  `promote` raises the driver to `hardware` (maintainer, A-12 kit). (4) Twins for timing: a scenario with a
  deliberately too-early read must fail.
  *Progress 2026-11-30:* (1) models are strict by default (`lenient: true` on a board turns it off); I2C
  transactions carry the engine's virtual time (QEMU bridge, Renode SocketI2C); BME280/BMP280 keep
  t_measure,max, the measuring bit and the reset values before the first conversion; the DHT answers with what
  it measured at the previous read (QEMU reports each frame); the LCD drops strobes in its first 40 ms and
  during clear/home, counted in the report's `timing_violations`. (2) dht begin() retries after the sampling
  period, mpu6050 logs a wrong WHO_AM_I by value, the workbench notes 5 V parts (HC-SR04 echo, LCD backpack).
  (3) `hwcheck.yaml` in the five new spikes (ranges, prompts, manual checks); gpio-dht and gpio-sonar got a
  platformio.ini for board builds. (4) `spikes/i2c-bmp280`: a read right after trigger() fails strict
  (`-early-fail`) and passes lenient (`-early-lenient`). Older models (2026-11-30): SHT4x, SHT3x (single shot
  without stretching), AHT20, BH1750 and ADS1115 keep their datasheet measurement times; an early read gets the
  previous result or a busy flag (SHT3x/4x NACK: see the NACK note below; since S3-10b the bridges can refuse a write address too). i2c-env on
  BlackPill and C3, i2c-air/misc/meter on BlackPill still pass strict, twins fail. INA219/INA226: zeros until the first
  conversion after reset or configuration (ADC times and averages from the datasheets); i2c-meter/misc pass,
  twins fail. SCD4x already runs its 5 s period on the virtual clock. NACK (2026-11-30): QEMU's I2C bridge asks
  the model at each read address ("A" -> "OK" | "NACK"); SHT4x and SHT3x (no stretching) NACK while measuring,
  as the parts do; `spikes/i2c-sht4x-early` on the C3: strict "EARLY nack", lenient twin gets a value, fail
  twin fails. On Renode (2026-12-02) the STM32 I2C v1 units (F1, F4, generated v1 platforms) are Simora's own controller (`Stm32I2c.cs`, RM0383 ch. 18): it receives byte by byte with DR + shift register, ACK and POS as the chip does (no 32-byte read-ahead), and asks the bridge (`A`) at a read address, so `spikes/i2c-sht4x-early` passes strict on BlackPill too (lenient passes, twin fails); all BlackPill I2C spikes and i2c-env on F103 still pass, twins fail. Left: MAX31855
  power-up conversion (the datasheet does not say what an early read shows).

  *Progress 2026-12-03 (hardware checklists for the S3-04 parts):* `hwcheck.yaml` with wiring, datasheet
  safety notes, ranges, prompts and manual items for `spikes/motor` (TB6612), `spikes/stepper` (A4988, ULN2003 +
  28BYJ-48), and the new `spikes/fan4` (4-pin fan, tachometer), `spikes/ntc-stick` (NTC, joystick; ESP32-C3) and
  `spikes/panel` (encoder, 7-segment; BlackPill), pins from the pin solver. Each has a `platformio.ini` for the
  board (fan4 and panel built: C3 173 184 B flash, BlackPill 8 024 B) and `sim/run.json`, whose actions play the
  person at the board; `checks/hwcheck_sim.py` grades the simulated log with Verino's hwcheck code: all five
  pass, and the broken twins of fan4 (tachometer not counted), panel (mirrored direction) and ntc-stick (divider
  the wrong way) fail. The motor and stepper checklists prove only that the firmware runs; their manual items
  decide. Waits for the A-12 kit to run on boards.

- [ ] **S3-05 Web MVP.** First slice done (2026-11-29): `simora app` (`simora/app.py`), the workbench. The page
  gets a code drawer (CodeMirror, board choice with a template per board in `simora/web/templates`, parts
  editor); Build & run (Ctrl+Enter) sends src/app.cpp and the parts; the server builds in the build base and
  starts the live session in place of the last one. Checked in headless Chrome on the ESP32-C3 (edit, build
  4.5 to 5 s, the OLED shows the edited text) and by a client on the BlackPill (cold build 15 s, then the
  firmware's output; a broken source answers build failed with the compiler's tail). Found and fixed: on the BlackPill
  the template's loop took 1.45 s of virtual time instead of 1 s. Not I2C (the firmware timed an OLED frame at
  18 to 54 ms): the board lacked `systick_hz`, so Renode's SysTick ran at its 72 MHz default under a 100 MHz
  F411. The workbench board and six spike scenarios (i2c-air, -env, -imu, -io-rtc, -meter, -misc, with their
  twins) now set 100 MHz; all pass, twins fail; the template loop is 1.00 s and an OLED frame 100 ms. Assistant (2026-11-29, `simora/agent.py`): a
  chat tab in the drawer; the model gets the page's own tools (board_info, list_models, driver_api,
  build_and_run, set_input, press, read_serial) through the same Bench methods, sees build errors and serial
  output before it answers, and its code and parts appear in the editor. Anthropic Messages API when
  ANTHROPIC_API_KEY is set (SIMORA_MODEL; default since 2026-12-02 Haiku 5.5, `agent.RECOMMENDED`); without a key the page says so and the
  code tab still works. Checked end to end with a scripted model (SIMORA_SCRIPTED_MODEL): chat to a running
  greenhouse node with the fan at 52 % after the model raises the temperature. Run against real models since
  2026-12-01 (OpenRouter and local Sonnet; S3-06 evaluation rounds, docs/evals/). Industrial buses (2026-12-01): an app with vr::Can gets the CAN service (the
  page is the other node), one with vr::modbus::Master gets an energy meter on its UART; boards without a CAN
  controller answer why. Checked through `simora app` on the ESP32-C3 (setpoint frame answered; meter at
  245.5 V switches the alarm coil). Examples "CAN node" and "Modbus RTU energy meter (RS-485)": the same source on six boards
  each, bus pins copied from Verino's examples into pins.h (ESP32-C3 and F446 CAN, ESP32 and BlackPill Modbus
  checked through `simora app`). Models and evaluations (2026-12-01): the assistant talks to Anthropic
  (ANTHROPIC_API_KEY), Moonshot's Kimi API (MOONSHOT_API_KEY, `kimi-k3`) or OpenRouter (OPENROUTER_API_KEY:
  Claude, Kimi K3/K3.1 Pro, GPT-5.5, Gemini 3.5 Flash, DeepSeek V4 Pro, GLM-5.3, Qwen4 Max); a model is offered
  when its key is on the server, and the page picks among them. `simora eval` (and the page's Evaluations view)
  gives every chosen model the same requests from `simora/evals/*.yaml` and grades them in the simulator: the
  checks find the model's parts by type or sensor model, drive them and read pins and serial. Each task has a
  reference app that must pass and a broken one that must fail (`simora eval --selftest`: 10/10). Results:
  pass, score, time, calls, failed builds, tokens and cost per model and task. Workbench redesign the same day:
  IDE layout (rail, docked code and assistant, board with its parts, a dock for signals, network services and
  the device's own page live in a frame, serial beside), one channel colour per pin from the board to the part
  and the trace. Real-model runs (2026-12-01..02): 13 evaluation rounds, 21 tasks (`docs/evals/`), OpenRouter $8.02; findings went into the tools (every compiler error, pins.h names, memory faults, press by part), prompt v4.2 and Verino change note 0020. Next: accounts. Chat, code, wiring view, renderer, console; the AI flow is the Verino skill run on the
  server.
  S3-10 parts on the page (2026-12-05): the parts editor offers the pins of the I/O expanders in the parts
  (`on: "io.GPA0"`), an INT box on the expanders and a multiplexer channel on I2C chips when a TCA9548A is in the
  parts; the panel has a channel picker and a volts slider for `amux16` / `amux8`, and shows keypad and 74HC165
  states (they never showed: inputs with a state were skipped). The catalog carries the expander pin lists. The
  server no longer swallows a handler error (it logs it and tells the page); found when a missing import closed
  every connection silently. Checked in headless Chrome on the ESP32-C3: MCP23017 button press lights the LED and
  prints PRESS 1, the CD74HC4067 slider puts 1.5 V on C2 and the firmware prints C2 1500; keypad held 5 on the ESP32.
  The page has tests now (2026-12-05): `tests/test_web_page.py` (headless Chrome, no build: the editor's
  expander pins, INT box and mux channel, with a twin) and `checks/web_page.py` (builds and drives the page:
  expander press, analog mux slider, keypad hold; in `checks/ci.sh` when playwright and Chrome are there). With
  the old input filter put back, the keypad case fails as it must. LTE (2026-12-06): `checks/web_page.py lte` builds `lte-telemetry` on the
  BlackPill, waits for the app to be online, then uses the Network dock's LTE box: "No coverage" logs the change
  and the modem's pdpdeact, back to home the app is online again, "Drop connections" is logged; with the Apply
  button sending a wrong message type the case fails. All four cases pass.
- [ ] **S3-06 Accounts and subscription.** Plans priced from the measured cost per session. Plans, limits, closed beta.
  *Deferred (2026-12-03): the maintainer does not plan to publish Simora for now.*
- [ ] **S3-07 Launch.** With Verino C-22 and the name check T-007. *Deferred with S3-06.*
- [x] **S3-08 Local tooling after the LabWired review (2026-12-03).** LabWired (MIT Rust core, hosted MCP
  server, CI action, fidelity tiers, "unproven" verdict, probe-less debugger) was reviewed; the maintainer
  keeps Simora unpublished, so only small, local steps that need no publication or decision, in this order:
  - [x] **a. Fidelity tiers.** Each model says how far it is proven: modelled, run by a spike with a failing
    twin (on which engines), hardware-compared (none yet: Verino A-12 needs the rig). Generated from the
    spikes and models, in `simora models --json` and `docs/models.md`. Done (2026-12-03, `simora/proof.py`):
    32 of 34 models are twin-checked (30 on both engines, bme280 and w5500 on Renode only); ili9341 and
    sdcard are checked by unit tests only; none hardware-compared. Then (same day) all 34 on both engines: Verino's example
    scenarios count too (sdcard by `examples/sdlog`, bme280 and w5500 on QEMU by Verino examples), and
    `spikes/spi-tft/ili9341` runs the ILI9341 on the ESP32-C3 and the BlackPill with two twins (the panel
    modelled as a 240-row ST7789; a window half over the third square: 800 lit pixels, as computed).
  - [x] **b. Proof in the report.** `report.json` lists what the run could not prove: parts run lenient, parts
    whose model no twin has checked; the verdict stays pass/fail, a `proven` flag says whether it is complete. Done
    (2026-12-03): `report.json` `proof` {proven, lenient, unchecked}, `simora run` prints "not proven: ...";
    the SHT4x early-read spike on BlackPill: strict run proven, lenient run "not proven: lenient: rh".
  - [x] **c. Local MCP server.** `simora mcp` (stdio) wraps the CLI and the workbench tools (run a scenario,
    build and run, press, part input, serial, models, pin solve) for the maintainer's own Claude Code
    sessions; design T-006. Local only, no hosted endpoint. Done (2026-12-03, `simora/mcp.py`, `docs/mcp.md`): stdio
    JSON-RPC without a dependency, the six workbench tools plus simora_run, simora_check, simora_models.
  - [x] **d. JUnit output.** `simora run --junit` and `simora eval --junit` for the repository's own CI and the
    Verino driver checks. Done (2026-12-03, `simora/junit.py`): a scenario is a suite with a case per step
    (hint as the failure, an engine error as an errored case, "not proven" in system-out); eval: a suite per
    model, a case per task run; selftest: a case per reference and broken app.
  - [x] **e. Debugger port.** `simora run --gdb` opens the engine's own GDB server (QEMU `-gdb`, Renode's
    `machine StartGdbServer`) and pauses at reset; a VS Code launch example. No adapter of our own. Done
    (2026-12-03, `docs/debugging.md`): breakpoints, backtrace, expressions and continue on the ESP32-C3 (QEMU)
    and the BlackPill (Renode), the scenario then passes; QEMU's run control no longer ends a slice on a
    debugger's stop (patch 0001). Stepping across slice ends on QEMU done 2026-12-03: slice pauses are hidden from GDB, Ctrl-C between slices is answered, a CPU GDB holds is not resumed by Simora (`checks/gdb_slices.py`); on Renode the emulation runs free under GDB and Simora follows its clock, same check passes.
  Left out for now: a public GitHub Action, share links and a gallery (they publish), pricing (S3-06), KiCad
  import, analog co-simulation, BLDC inverters, PCB and 3D design (large, outside Simora's focus).
     *Progress 2026-11-30:* MPU-6050 done: Verino driver (verino-drivers 68916f9, native test with mutation check),
     Simora model `mpu6050` (sleep after reset, ranges, temperature, saturation), `spikes/i2c-mpu6050` passes on
     ESP32, ESP32-C3 and BlackPill with failing twins; in the build base, so the workbench offers it.
     DHT22/DHT11 done on the QEMU boards: a new part bus `pin` (single-wire sensors); the QEMU GPIO model plays
     the sensor's frame in virtual time when the firmware releases the line after a long enough start
     (`W` command, wave_check in esp32_gpio.c, patch 0002); models `dht22`, `dht11`; Verino driver `dht`
     (verino-drivers ae6dc01). `spikes/gpio-dht` passes on ESP32 and ESP32-C3, twins fail, and a too-short
     start leaves the sensor silent. The workbench wires it to a pin like a simple part. Open: the same on
     Renode (BlackPill). HC-SR04 done the same way (`E` command: an echo pulse on a second pin after the
     trigger pulse ends; model `hcsr04`, 340 m/s per the datasheet; driver `hcsr04`); `spikes/gpio-sonar`
     passes on ESP32 and ESP32-C3. Found and fixed on the way: the C3 systimer dropped the fraction of a tick
     at every read, so a tightly polled counter ran ~2 % slow (an 8.82 ms echo measured 8.62 ms); upstream
     report drafted in docs/upstream/ (the maintainer files it). LCD1602 on the PCF8574 backpack done: model
     `lcd1602` (HD44780 instruction set, 4-bit nibbles on the E falling edge, ROM A00), scenario expectation
     `display: {text, backlight}`, live `lcd` messages and a 16x2 panel on the page, Verino driver `lcd1602`
     (native test with mutations); `spikes/i2c-lcd` passes on ESP32, ESP32-C3 and BlackPill. BMP280 done ahead
     of DS18B20 (small): model `bmp280` (the BME280 without humidity), Verino's Bme280 driver accepts it;
     `spikes/i2c-bmp280` passes on all three boards. DS18B20 done: Verino core `vr::OpenDrain` (change note
     0011), a DS18B20 in the QEMU GPIO model (ow_edge: reset/presence, slots, ROM and function commands,
     scratchpad CRC, conversion time when strict, slots of 15..60 us counted as timing violations), the open-
     drain pad bit honoured, model `ds18b20`, Verino driver `ds18b20`; `spikes/gpio-ds18b20` passes on ESP32 and
     ESP32-C3. Found: on the dual-core ESP32 the 100 us round-robin vCPU slices stalled a core mid-slot (a read
     sampled 31 us after its fall); slices drop to 5 us for 2 ms after each 1-Wire edge and during DHT frames
     and HC-SR04 echoes (accel/tcg, patch 0002). ST7789 / ILI9341 done: SPI parts take a `dc` pin (its level reaches the
     model through the bus server), model `tft.py` (DCS commands, window, MADCTL, RGB565/18-bit, panel
     inversion and BGR wiring as module properties), live `tft` PNG frames (at most 5 a second) and a TFT card on
     the page, Verino driver `tft`; `spikes/spi-tft` passes on ESP32 and ESP32-C3. Open: SPI time stamps (reset
     and sleep-out waits), TFT on Renode. VL53L0X done (closes step 5): ST publishes no register map, so the
     Pololu driver (vl53l0x-arduino 9f3773c) is vendored unchanged in verino-drivers `vl53l0x` and runs through
     the Verino Arduino layer; model `vl53l0x` is behavioural (pages, SPAD-info handshake, start / result-ready /
     clear, 30 ms per result when strict) and says it tests the driver flow and the range path, not the chip.
     `spikes/i2c-vl53l0x` passes on ESP32, ESP32-C3 and BlackPill; twins fail. Found: a spike loop that spins on
     `vr::Every` never blocks, so on ESP-IDF the idle task starves and the task watchdog prints after 5 s
     (seen in the longer runs of i2c-mpu6050, i2c-imu, i2c-misc, i2c-io-rtc); i2c-vl53l0x blocks in
     `vr::delay_ms` and its hwcheck forbids `task_wdt`. Open items move to S3-04d.
- [x] **S3-09 Ideas from the Velxio review (2026-12-03).** Velxio (velxio.dev, AGPLv3: ideas only, no code
  taken) is a browser simulator with AVR, RP2040, ESP32 (QEMU), STM32, nRF52 and Linux boards, SPICE (ngspice),
  probes, custom chips, MCP and a CI action. Already in Simora: MCP, live sensor sliders, ESP32 and STM32 on QEMU
  and Renode with twins; Wi-Fi and BLE code is checked unchanged (Wi-Fi over the emulated Ethernet, everything
  above `esp_netif` is the same code; BLE as NimBLE over UART HCI, S2-13). Taken, small and in Simora's line:
  - [x] **a. Voltmeter and oscilloscope on a pin.** An analog view next to the logic analyzer: the level an
    `analog:` input or a part drives into an ADC pin, a DAC output, and a PWM pin's mean and RMS over its period
    (duty x VDD, VDD x sqrt(duty)), with the values from the engine, not estimated by the page. No current
    (that needs a circuit solver). Done (2026-12-03, `simora/probe.py`): `probe` request, `meter` message per
    slice when the reading changes (at most 4 pins), `vdd` in `hello`, `analog`/`dac` volt steps in `capture`;
    both engines record what they put on ADC pins. The page has a Voltmeter box and draws volt rows in the
    capture. Checked on Verino `examples/analog` (BlackPill): LED PWM 49.9 % 1 kHz, mean 1.647 V, RMS 2.331 V
    (formula 1.65 / 2.333); servo 7.4 % then 10.0 % at 50 Hz; pot 1.65 V then 3.3 V. Found on the way: duty
    from edges over a 50 ms slice skewed a 50 Hz servo to 5.9/8.9 %, so duty now counts whole periods only.
  - [x] **b. Parts and wiring list.** Export the board's parts (BOM, CSV) and its connections (CSV and Markdown)
    from what `hwcatalog` already knows, for the person building the A-12 test rigs; the checklists' wiring
    comments can then point to it. Done (2026-12-03, `simora/bom.py`): `python -m simora bom <board> <parts>`
    (Markdown, or `--out` for BOM.csv, wiring.csv, WIRING.md), the page's WIRING.md and BOM.csv buttons, MCP tool
    `simora_bom`. Besides the parts it lists what the bench circuit needs and the simulation does not draw, each
    with its reason or source: LED series resistor, NTC/LDR fixed resistor (r_fixed), 7-segment resistors, fan
    TACH pull-up and PWM series resistor, DHT/DS18B20 pull-ups, HC-SR04 echo divider, driver supplies and bulk
    capacitors; the wire table says what sits in each line. The five hardware spikes have a generated WIRING.md
    that matches their checklists' pins.
  - [x] **c. 74HC595 shift register.** A gpio part decoding SER, SRCLK, RCLK (and OE, SRCLR) from the pin edges
    QEMU and Renode already timestamp, the outputs driving LEDs or a 7-segment digit; truth table and timing
    from the datasheet, a spike with a twin whose bit order is reversed. The 74HC165 (input side) is left out:
    it needs pin answers within microseconds, like a key matrix. Done (2026-12-03, `simora/shiftreg.py`): part
    `shift595` (`drives: leds | sevenseg`), decoded in the engine's event order (SER read at each SRCLK edge);
    OE and SRCLR are wired fixed (OE to GND, SRCLR to 3V3), setup/hold times and QH' cascading not modelled.
    Page drawing (LED row or digit), parts list rules, wiring, assistant prompt, eval checks `outputs` and
    `shows` for it; eval task `shift-digit` (reference passes, the LSB-first twin fails: `11110010` instead of
    `01001111`); `spikes/shift595` with checklist and WIRING.md (`checks/hwcheck_sim.py`: 8/8). Found on the
    way: `simora eval` with its default relative `--out` failed every reference as "not built" (the session
    file's firmware path resolved against the wrong folder); the workbench now uses an absolute work folder.
  - [x] **d. TM1637 display (added 2026-12-03, the maintainer's choice).** A gpio part decoding CLK and DIO
    (start, stop, LSB-first bytes, the ninth ACK clock, data/address/display-control commands) from the Titan
    Micro datasheet, like the 74HC595. Done (2026-12-03, `simora/tm1637.py`): the session drives the module's
    pull-ups on both open-drain lines, so a firmware's ACK read gets high (the chip's low is a pin answer and is
    not modelled; key scan neither). Eval task `tm-counter` (selftest: reference passes, a firmware without the
    ACK clock reads garbage), `spikes/tm1637` with a board checklist graded in the simulator (7/7), the same
    reference app reads "0000" on a BlackPill (Renode). Later the same day the ACK became an engine answer like
    the HX711's (QEMU patch 0004 `tm_ack`, PinParts.cs `ArmTm1637`): verino-drivers `tm1637` counts 0 missing ACKs
    on both engines, and the board checklist checks that line automatically.
  - [x] **e. HX711 load-cell ADC (added 2026-12-03, the maintainer's choice).** A pin model whose DOUT answers
    each PD_SCK pulse, so it lives in the engines like the DS18B20: QEMU patch 0003 (`hx_edge`, ESP32, S3, C3)
    and `PinParts.cs` (`ArmHx711`), the codes from `models/hx711.py` (Avia datasheet: +-0.5 AVDD / gain, 24-bit
    two's complement; a cell of S mV/V reads S x 1e-3 x 2 x gain x 2^23 at full load). Done (2026-12-03): 25/26/27
    pulses pick A128/B32/A64 for the next conversion, PD_SCK high for 60 us resets, 10 or 80 samples/s, 4 periods
    to settle after power-up, reset or a gain change, DOUT 0.1 us after the clock (T2). `spikes/gpio-scale` (ESP32,
    C3, BlackPill; reset at start, a gain-64 read every tenth) passes with twins; eval task `kitchen-scale`
    (broken: 26 pulses read channel B); parts and wiring list and notes. Not modelled: noise, offset, drift.
  - [x] **f. 74HC165 parallel-in shift register (added 2026-12-04).** The input side c. left out, now that the
    engines answer pins per clock (e.). Done (2026-12-04): QEMU patch 0005 (`sr165`) and `PinParts.cs`
    (`ArmShift165`) play TI's SN74HC165 function table (SH/LD low loads A..H, SH/LD high and CLK rising shift
    towards H with SER = 0, QH 100 ns after the edge); part `shift165` (`simora/shiftreg.py` ShiftIn: eight switches
    to GND with pull-ups, inputs a..h or byte), page switches, parts and wiring list, eval task `shift-in` (broken:
    clocks before reading, so every key lands one place up), `spikes/shift165` with a board checklist graded in the
    simulator (10/10); the same app reads every pattern on the ESP32-C3 (QEMU) and the BlackPill (Renode).
  - [x] **g. Key matrix (added 2026-12-04).** A held key joins its row and column: a line the firmware drives low
    pulls the other end low, the rest stay at the pins' pull-ups, in either scan direction. Done (2026-12-04): QEMU
    patch 0006 (`kp_update`) and `PinParts.cs` (`ArmKeypad`), up to two keypads; part `keypad` (`simora/keypad.py`,
    layouts 4x4 and 4x3), page keys held while pressed, eval task `keypad-keys` (broken: the key table read column
    first), `spikes/keypad` (ESP32 and BlackPill; the reverse scan checked once), checklist 10/10. Found on the way:
    Verino's pin solver could put a pulled input on ESP32 GPIO34-39, which have no pull resistors: new role
    `input_pull` (Verino), used for buttons and keypad columns. Not modelled: bounce, ghosting, diodes.
  - [x] **h. Multiplexed 4-digit display (added 2026-12-04).** Output only, so decoded from the 12 pins like the
    74HC595, no engine answer. Done (2026-12-04, `simora/muxdisplay.py`): while a digit is on, the segment pattern
    that lasts longest is what it shows (a pattern between two writes is a ghost and loses); each digit's refresh
    rate is measured (Verino's delay_ms(4) per digit gives 50 Hz: it waits one tick more); part `sevenseg4`
    (`common`, `digit_on` for transistor drive), eval task `mux-counter` (broken: digits right to left),
    `spikes/mux4` on the ESP32 and the BlackPill, checklist 7/7. With it the parts that needed pin answers or
    timing are all in.
  Not taken: SPICE co-simulation and Wi-Fi radio emulation (large), WASM custom chips (models are Python
  classes already), CI action, share links and paid plans (they publish), a tutor mode (no measurable gain yet).

- [x] **S3-10 I/O expanders and multiplexers (added 2026-12-04, the maintainer asked to weigh them).** Chips
  that add pins (PCF8574, MCP23017, PCA9685 models exist since S1) were bus parts only: nothing could sit on
  their pins. Order, cheapest and most used first:
  - [x] **a. Simple parts on expander pins, INT pins.** Done (2026-12-04): a part takes `on: "io.GPA0"` instead
    of a board pin (`simora/expanders.py`: MCP23017 GPA0..7/GPB0..7, PCF8574 P0..P7, PCA9685 LED0..15; led,
    relay, buzzer, button, pir; led, servo, fan on the PCA9685); outputs are read from the chip model's latches
    and PWM registers, inputs drive its pin inputs; pins.h gets the pin index for the driver; a PCF8574 LED is
    active low (it only sinks, NXP 8.1). The models gained INT: PCF8574 8.3 (open drain, low while the pins differ
    from the last read or write) and MCP23017 3.6 (GPINTEN, DEFVAL, INTCON, INTF, INTCAP, INTA/INTB with MIRROR,
    ODR, INTPOL); model version 0.2.0, tests with twins. A bus part's `int: true` wires the line to a board pin
    (solver role `input_pull`). verino-drivers `mcp23017` gained `interrupt()`, `interrupt_output()`, `flags()`,
    `captured()`. Eval task `expander-int` with check `i2c_quiet` (broken: polls instead of waiting for INT),
    `spikes/expander-int` (ESP32-C3) with a board checklist graded in the simulator (9/9, twin fails). The same
    apps give the same states on the ESP32-C3 (QEMU) and the BlackPill (Renode). Limit: a line the model changes
    during an I2C transfer reaches the MCU pin at the next slice (50 ms live), not at the ACK edge.
  - [x] **b. TCA9548A I2C multiplexer.** Done (2026-12-04): model `tca9548a` (TI SCPS207: one control byte, bit n
    = channel n, the last byte of a write kept, read back, channels switch at STOP, power-up all off). Parts name
    their channel (`mux: {part, channel}`, workbench `"mux": "mux.2"`, pins.h `<NAME>_CH`); `simora/i2cmux.py`
    serves every address behind a switch through one bridge and routes each transfer to the parts on connected
    channels (none: NACK; two at one address: writes reach both, reads AND together). Engines: the bridge protocol
    gained "S" (a write is addressed -> OK | NACK): QEMU patch 0007, `Stm32I2c.cs` and `SocketI2C.cs`
    (`AcceptsWrite`), so a closed channel refuses writes as well as reads (Renode's own G0/L4/F7 and i.MX RT
    controllers do not ask: there a write goes on). Board checks: one address per channel, none shared with a
    part straight on the bus. verino-drivers `tca9548a` (`select`, `set_channels`, `read`). Eval task
    `two-sensors-mux` (broken: the outside channel stays selected), `spikes/i2c-mux` 10/10 with a twin; two SHT3x
    at 0x44 read apart on the ESP32-C3 (QEMU) and the BlackPill (Renode).
  - [x] **c. More expanders.** Done (2026-12-04): models `mcp23008` (DS21919) and `mcp23s17` (DS20001952C SPI
    framing: opcode 0100 A2 A1 A0 R/W, HAEN off means address 000; input `hw_address`) share one MCP23x class with
    `mcp23017`; `pca9555` / `tca9555` (command byte, register pairs that alternate, INT open drain released by a read
    of the port). Parts take their pins (GP0..7, P00..P17), `int: true` wires INT. verino-drivers `mcp23008`,
    `mcp23s17`, `pca9555` (native tests, examples on both boards). One app with all three gives the same states on
    the ESP32-C3 and the BlackPill. Eval task `spi-expander` (broken: GPA0 never made an output). No spike of its own.
  - [x] **e. Model lines on the same bus cycle.** Done (2026-12-04): a line a model changes while the bridge
    handles a transfer (INT released by a read) rides on the answer as " L <pin> <level> ..." and the engine
    drives the pin inside that transfer: QEMU patch 0008 (`esp32_gpio_apply_lines`, I2C bridge and both SPI
    bridges), Renode `SocketI2C.cs` / `SocketSPI.cs` (`ApplyLines`, pins as `<GPIO port>:<n>`); the runner gives
    each bridge its wired lines (`line_id`). Before, the change waited for the next slice (50 ms live) and a
    firmware counting INT edges on a PCA9555 counted one press nine times; now once on the ESP32-C3 and the
    BlackPill, PCF8574 too. Changes between transfers still go at the slice boundary, as before.
  - [x] **d. Analog multiplexers.** Done (2026-12-04): parts `amux16` (TI CD74HC4067, S0..S3) and `amux8`
    (74HC4051, S0..S2) with SIG on an ADC pin (`simora/amux.py`; inputs `c0`..`c15` in volts, or `all`). The
    engines switch SIG on the select write itself: QEMU patch 0009 (`amux_update`, "U" lines), Renode
    `PinParts.cs` (`ArmAmux`, through the ADC's SetChannelVoltage; STM32 ADC1 pins). A select pin the firmware
    does not drive counts as 0; EN is taken as tied low; on-resistance and settling are not modelled. Eval task
    `amux-scan` (broken: select bits high bit first), `spikes/amux` 10/10 with a twin on the ESP32-C3; the same app
    reads every channel apart on the BlackPill. With it S3-10 is complete.
- [x] **S3-11 Cellular modem: Quectel EG91xN / EC200U over AT (added 2026-12-05, the maintainer's next project
  moves from the EC200U to the EG915N).** Internet for boards without Wi-Fi (STM32) and for field devices on LTE,
  and the hardest firmware the evals have seen so far (timeouts, URCs after OK, registration waits, reconnects).
  The modem's own TCP/IP stack over AT (QIOPEN/QISEND/QIRD, QMTOPEN/QMTPUB): no heap or lwIP on the MCU, the
  same driver on ESP32 and STM32. PPP over lwIP stays out (ESP32 only, needs a PPP server in the model).
  Sources and gaps: `docs/modem.md`. The UART link to a model exists since S2-15 (`services/serial.py`).
  - [x] **a. Model core and TCP.** Done (2026-12-05), 11 unit tests. `services/cellmodem.py`: echo, CME errors, SIM and registration with timing,
    PDP context, TCP sockets in buffer and direct push modes, DNS, the URCs (recv, closed, pdpdeact); sockets
    reach the scenario's HTTP and MQTT services like the W5500's; inputs for signal, SIM and network loss.
    `family: eg91xn | ec200u`.
  - [x] **b. verino-drivers `quectel` and the engine run** Done (2026-12-05): the driver (native test against a
    session model from the manuals, mutation checked) and `spikes/cellular` (`check.sh`, in ci.sh): online at
    2.5 s, HTTP over the module's TCP, coverage lost and back, QIDEACT before the new QIACT; passes on the ESP32
    (QEMU, 3.7 s wall) and the BlackPill (Renode, 12 s wall), the twins that never reconnect fail at step 7. (moved before MQTT: the model is checked end to end
    with the real driver, not a throwaway app). No heap, a timeout on every command, URCs taken between
    commands, one driver for both families; native tests, a spike on the ESP32 (QEMU) and the BlackPill
    (Renode) with a twin.
  - [x] **c. MQTT AT commands** Done (2026-12-05): QMTCFG (version, keepalive, session, recv/mode), QMTOPEN,
    QMTCONN, QMTSUB/QMTUNS, QMTPUBEX, QMTRECV (URC and buffer), QMTDISC/QMTCLOSE, QMTSTAT, to the scenario's
    broker (which now accepts MQTT 3.1, the modules' default, and UNSUBSCRIBE); 3 model tests; verino-drivers
    `quectel` MQTT API (2 native tests, mutation checked); `spikes/cellular` MQTT pair on both engines: commands
    after a reconnect arrive, the twin that does not subscribe again fails at step 10.
  - [x] **d. Workbench and eval.** Done (2026-12-05): the modem comes with an app's `Quectel` object (no part
    to add, like the Modbus meter), `pins::UART_MODEM` from Verino's buses example, the LTE box on the page, the
    `modem_set` tool and action, live modem events in the network log; eval task `lte-telemetry` with checks
    `modem_set` and `modem_used` (selftest 2/2: the twin that does not subscribe again fails the last check).
  - [x] **e. Dropped connections** (added 2026-12-05, after round 23 showed URC-driven recovery does not
    separate the models). `drop_flows`: the open connections carry nothing and nothing says so; QoS 1 timeouts,
    the PINGREQ timeout and unacknowledged bytes per the notes; `quectel` 0.3.0 `mqtt_config`/`mqtt_close`;
    eval task `lte-silent` (selftest 2/2).
- [ ] **S3-12 Modem TLS (added 2026-12-05; the maintainer's EC200U firmware runs on the module's TLS).**
  - [x] **a. SSL sockets and MQTT over TLS** Done (2026-12-05): QSSLCFG/QSSLOPEN/QSSLSEND/QSSLRECV/QSSLCLOSE/
    QSSLSTATE and QMTCFG "ssl" from the EC200U&EG915U SSL note V1.1; certificates by path against the scenario's
    `files` and `tls`; `quectel` 0.4.0 `ssl_config`, `open_tls`, `mqtt_tls`; `spikes/cellular` TLS pair on the
    BlackPill (the twin with the old CA fails the handshake).
  - [ ] **b. The EG91xN SSL note** (needs the maintainer's Quectel account) and HTTP(S) commands (QHTTP*) if a
    project needs them.
