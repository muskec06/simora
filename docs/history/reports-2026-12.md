# Stage reports 2026-12

Append-only, newest last (tools/report.py).

## 2026-12-01 00:06 · LEDC model fixes: period kept on duty writes, ESP32 REF_TICK

Plan: S3-04  
Note: Servo PWM was 100 Hz on the C3 and 4 kHz on the ESP32 in simulation; both fixed in the QEMU patches, ESP32 scenario now checks the servo.  
Checks: Verino analog ESP32/S3/C3, arduino_basics ESP32/C3, pwm-hz C3 with twins; patches reproduce the built tree; pytest 290  
Commits:
- simora c1c02d9 feat(live): logic-analyzer captures of the watched pins
- simora 5cb9a87 fix(qemu): LEDC keeps its period on duty writes; ESP32 timers on REF_TICK
- verino 604e2e7 test(examples): check the servo PWM in the ESP32 analog scenario

## 2026-12-01 00:11 · ESP32-C3 ADC reads back the pin level

Plan: S3-04  
Note: C3 SARADC model inverts ESP-IDF's calibration on QEMU's eFuse; 1.65 V now reads 1650 mV instead of 1836.  
Checks: Verino analog/stream/arduino_basics C3 scenarios with twins; patches reproduce the built tree; pytest 290  
Commits:
- simora 6d4cf60 fix(qemu): ESP32-C3 ADC codes read back as the pin level
- verino 7787df2 test(examples): exact millivolts in the ESP32-C3 ADC scenarios

## 2026-12-01 06:23 · CAN and Modbus in the workbench

Plan: S3-05  
Note: The workbench starts the CAN service or an energy-meter Modbus slave when the app's source uses them; boards without CAN say why.  
Checks: pytest 293; simora app on the ESP32-C3 with a CAN node and a Modbus master; BlackPill refusal  
Commits:
- simora 60bb394 feat(app): CAN and Modbus in the workbench, from the app's source
- verino 2e29e31 test(sim): every PWM output an example drives is expected in each scenario

## 2026-12-01 06:50 · CAN and Modbus examples in the workbench

Plan: S3-05  
Note: One-click CAN node and Modbus RS-485 meter examples on six boards each; bus pins come from Verino's examples.  
Checks: pytest 296; simora app: CAN on C3 and F446, Modbus on ESP32 and BlackPill; example picker in a browser  
Commits:
- simora 60bb394 feat(app): CAN and Modbus in the workbench, from the app's source
- simora 03a0dd9 feat(app): CAN node and Modbus meter examples; bus pins from Verino's examples

## 2026-12-01 07:48 · PSRAM on ESP32 and ESP32-S3

Plan: S3-04  
Note: QEMU PSRAM model behind psram_mb/psram_octal; Verino psram example on WROVER, S3 N8R2 and N8R8.  
Checks: Verino psram scenarios on three modules with twins; pytest 297  
Commits:
- simora 03a0dd9 feat(app): CAN node and Modbus meter examples; bus pins from Verino's examples
- simora df53339 feat(qemu): PSRAM on the ESP32 and ESP32-S3 boards
- verino ef5e864 feat(examples): psram, large buffers in PSRAM with ESP-IDF's API

## 2026-12-01 08:06 · Web server and web client examples (ESP-IDF)

Plan: S3-04  
Note: esp_http_server dashboard + JSON API and esp_http_client REST client run in Simora on three ESP chips; request step fixed for keep-alive servers.  
Checks: Verino web_server and web_client scenarios on ESP32/S3/C3 with twins; browser check of the dashboard; pytest 298  
Commits:
- simora 763bf6c fix(runner): an HTTP request step ends at Content-Length
- verino 590fa73 feat(examples): web_server, a dashboard and JSON API with esp_http_server
- verino c3b385a feat(examples): web_client, a REST client with esp_http_client and cJSON

## 2026-12-01 09:48 · Verino-way PSRAM and live web dashboard with WebSocket

Plan: S3-04  
Note: VR_EXT_RAM with board facts and tool checks; verino_web.h over vr::net; WebSocket scenario step; same dashboard app on ESP32-C3 and BlackPill + W5500.  
Checks: Verino native 139, pytest 194; Simora pytest 299; ext_ram on S3 N8R8/N8R2 and C3, web_dashboard on C3 and BlackPill with twins; browser check  
Commits:
- simora 8688561 feat(runner): a WebSocket request step
- verino c1d6a44 feat(core,tools): external RAM the Verino way (VR_EXT_RAM, brief ext_ram)
- verino 4d60e1a feat(net): verino_web.h, a web server with WebSocket over vr::net
- verino 84641f3 feat(examples): web_dashboard, a live page over WebSocket on ESP32 and STM32

## 2026-12-01 10:09 · Live WebSocket dashboards in the workbench

Plan: S3-05  
Note: Dashboard examples for ESP and W5500 boards, Open page link to the device's own page; resolve_parts no longer mutates the example parts.  
Checks: pytest 300; browser flow on the BlackPill; workbench protocol on the C3  
Commits:
- simora 0736111 feat(app): live WebSocket dashboards in the workbench, and an Open page link
- verino 1ae39b6 fix(examples): web_dashboard reads the pot before it serves

## 2026-12-01 12:02 · Live web pages stay live: non-blocking verino_web, no W5500 send wait, workbench backlog

Plan: web  
Note: Idle preconnect, 3 reloading tabs and a dead WebSocket peer keep the 1 s push period (worst gap 1000 ms BlackPill+W5500, 1001 ms C3); was 2258 ms. Workbench drops superseded snapshots for slow browsers.  
Checks: pytest 302, verino native 142, web scenarios + twins (web_server, web_client, web_dashboard C3/BlackPill)  
Commits:
- simora cd2fd75 fix(live): device pushes do not wait for an answer; slow browsers get the newest screen
- verino 9ee42b8 fix(web): verino_web poll() never waits; W5500 listener keeps an early connection

## 2026-12-01 13:53 · Workbench browser run: live page and speed display

Plan: web  
Note: Headless Chromium, 60-120 s: device page and workbench never stopped (C3 worst gap 1.35 s, BlackPill 2.6 s at 0.89x). STM32 delay_ms uses WFI (Renode 0.73x -> 0.89x). Lag display replaced by live speed.  
Checks: 192 Renode scenarios + twins, pytest 302/194, weather both boards, design_check known fail only  
Commits:
- simora cd2fd75 fix(live): device pushes do not wait for an answer; slow browsers get the newest screen
- simora ca26f8f feat(web): live view shows the speed now instead of the total lag
- verino 682f9f5 perf(stm32): delay_ms sleeps between SysTick interrupts

## 2026-12-01 14:59 · Workbench redesign, model picker and evaluations

Plan: S3-05  
Note: IDE layout with rail, docked code/assistant, dock tabs (signals, network, device page in a frame), channel colours per pin. Assistant on Anthropic, Moonshot (kimi-k3) or OpenRouter; simora eval grades models in the simulator (5 tasks, selftest 10/10). Real model runs need the maintainer's keys.  
Checks: pytest 310, eval selftest 10/10, headless Chromium: no console errors, device page live, pot moves within 0.2 s  
Commits:
- simora ca26f8f feat(web): live view shows the speed now instead of the total lag
- verino 72bbd5b docs: session handoff (STATUS for design v0.4, 2026-12-01)
- verino 0201a24 docs(changes): verino_web.h stays an opt-in Core header (0019)

## 2026-12-01 15:40 · Verino live page redesign

Plan: S3-05  
Note: Instrument card: value, bar, one-minute trend line, LED switch, light/dark; 2825 B HTML, BlackPill flash +1868 B, RAM unchanged  
Checks: web_dashboard scenarios + twins (BlackPill, C3), pytest 310, Chromium light/dark  
Commits:
- simora 2d8d58e feat(app): workbench redesign, model picker and simulator-graded evaluations
- simora a19cf87 feat(web): workbench dashboards get the new Verino live page
- verino 3f0f6f3 fix(web): a silent connection gives way when every request buffer is taken
- verino 7d93e5e feat(examples): web_dashboard page with a value bar, a one-minute trend and an LED switch

## 2026-12-01 15:51 · gzip pages for verino_web

Plan: S3-05  
Note: HTTP step asks for gzip and decompresses; gzip:false for plain clients. Verino web_dashboard page 2837 -> 1480 B in flash.  
Checks: pytest 311, web_dashboard scenarios + twins BlackPill/C3  
Commits:
- simora a19cf87 feat(web): workbench dashboards get the new Verino live page
- simora 736f9dc feat(runner): HTTP requests ask for gzip and read compressed answers, as a browser
- verino 39c448f feat(web): gzip-compressed pages from a project's web/ folder

## 2026-12-01 16:33 · web/ files in the workbench

Plan: S3-05  
Note: File tabs, Add a web page, gzip header generated server-side with Verino's tool; dashboards use asset(); assistant can send web files  
Checks: pytest 314, Chromium BlackPill and C3 dashboards, eval selftest 4/4  
Commits:
- simora 7857937 feat(app): web/ files in the workbench, served gzip-compressed

## 2026-12-01 16:41 · Web thermometer evaluation task

Plan: S3-05  
Note: http check in the grader; 6 tasks; selftest 12/12  
Checks: eval selftest 12/12, pytest 314  
Commits:
- simora 7857937 feat(app): web/ files in the workbench, served gzip-compressed
- simora c1bb671 feat(evals): web thermometer task and an HTTP check

## 2026-12-01 17:28 · Affordable model set for the assistant

Plan: S3-05  
Note: 11 OpenRouter models, spend limit, provider-reported cost; real runs need the maintainer's OpenRouter key  
Checks: pytest 316  
Commits:
- simora c1bb671 feat(evals): web thermometer task and an HTTP check
- simora e4f486b feat(evals): an affordable model set on OpenRouter, a spend limit, provider-reported cost

## 2026-12-01 19:18 · Claude model round for the workbench assistant

Plan: S3-05  
Note: Opus 6/6, Sonnet 6/6, Haiku 4/6 (v1); prompt v2 fixed Haiku's two (2/2)  
Checks: 18+2 graded runs, pytest 317  
Commits:
- simora e4f486b feat(evals): an affordable model set on OpenRouter, a spend limit, provider-reported cost
- simora bf79e9b feat(agent): tools as a command, an http tool, prompt v2 from a Claude model round

## 2026-12-01 22:10 · OpenRouter model round

Plan: S3-05  
Note: 8 models, 6 tasks, $1.02; five at 6/6 (Luna, Haiku, MiniMax M3, GLM-5.3, Sonnet); grading now on a fresh start  
Checks: 48 runs + regrade, selftest 12/12, pytest  
Commits:
- simora bf79e9b feat(agent): tools as a command, an http tool, prompt v2 from a Claude model round
- simora 57e8f5d fix(evals): grade a fresh start of the model's last build; OpenRouter round results

## 2026-12-01 23:13 · Claude subagents on the harder eval tasks

Plan: evals  
Note: Opus, Sonnet, Haiku 2/2 each on mqtt-thermostat and modbus-meter with prompt v3  
Checks: grading on fresh start 6/6  
Commits:
- simora 57e8f5d fix(evals): grade a fresh start of the model's last build; OpenRouter round results
- simora f446aa0 feat(evals): MQTT and Modbus tasks, checks and tools; --repeat; prompt v3
- simora 7d137ef docs(evals): Claude subagents on the MQTT and Modbus tasks

## 2026-12-02 00:25 · OpenRouter models on the harder eval tasks

Plan: evals  
Note: 6 models x 2 tasks x 2 runs, $0.85; Haiku/GLM-5.3/Sonnet 4/4, MiniMax 3/4, Luna 3/4, DeepSeek 4.1 Flash 2/4  
Checks: simora eval --repeat 2  
Commits:
- simora 7d137ef docs(evals): Claude subagents on the MQTT and Modbus tasks
- simora 35fb61d docs(reports): harder eval tasks round
- simora 53e5ba1 docs(evals): OpenRouter models on the MQTT and Modbus tasks

## 2026-12-02 06:28 · Hard evaluation tasks

Plan: evals  
Note: smart-button, web-setpoint, meter-gateway, alarm-panel; press and blinks checks; --tasks hard  
Checks: selftest 8/8, pytest 322  
Commits:
- simora 53e5ba1 docs(evals): OpenRouter models on the MQTT and Modbus tasks
- simora f88bb70 docs(reports): OpenRouter harder tasks round
- simora 33380e1 feat(evals): four hard tasks and press/blink checks

## 2026-12-02 08:50 · OpenRouter models on the hard tasks

Plan: evals  
Note: 45/47 passed; Luna, Haiku, Sonnet 8/8; renode.log cap after a 1.6 GB log filled the disk  
Checks: simora eval --repeat 2, pytest 323  
Commits:
- simora 33380e1 feat(evals): four hard tasks and press/blink checks
- simora 4900fb3 docs(reports): hard evaluation tasks
- simora 785b5e2 fix(renode): cap renode.log, then log only errors
- simora 61e18ea docs(evals): OpenRouter models on the four hard tasks

## 2026-12-02 09:56 · Debug-level eval tasks and their round

Plan: evals  
Note: fix-greenhouse, power-raw, hot-room; lit/dark checks; 33/36 passed after regrade  
Checks: selftest 6/6, pytest 325, simora eval --repeat 2  
Commits:
- simora 61e18ea docs(evals): OpenRouter models on the four hard tasks
- simora b106e45 docs(reports): hard tasks round
- simora 322e843 docs(evals): index and the link to the combined report
- simora aa64ed4 feat(evals): debug-level tasks: a bug hunt, a register map, a vague request
- simora eb07722 feat(evals): lit and dark checks; debug-level round results

## 2026-12-02 10:34 · Sonnet as a local subagent on the debug tasks

Plan: evals  
Note: 6/6, 1 failed build in 8; Sonnet runs locally from now on  
Checks: grading on fresh start 6/6  
Commits:
- simora eb07722 feat(evals): lit and dark checks; debug-level round results
- simora 4c389d3 docs(reports): debug-level tasks round
- simora 55ce588 docs(evals): Sonnet 5.5 as a local subagent on the debug tasks

## 2026-12-02 11:40 · extend-thermostat round, fault reports, press by part

Plan: evals  
Note: first task that separates models: GLM 1/3, MiniMax 0/3; memory faults reported and stopped at 1000; press takes a part  
Checks: selftest 2/2, pytest 328, simora eval --repeat 3  
Commits:
- simora 55ce588 docs(evals): Sonnet 5.5 as a local subagent on the debug tasks
- simora 0288879 docs(reports): local Sonnet round
- simora aaba610 feat(workbench): tell the assistant about accesses to unmapped memory
- simora ddeb9db feat(evals): extend-thermostat, new features on a working app
- simora a452f28 fix(workbench): press a button part by name; a part's pin goes through the part
- simora 9fbc8f0 feat(live): stop a session that keeps accessing unmapped memory
- simora 57ebd70 docs(evals): extend-thermostat round; the serial check allows extra fields

## 2026-12-02 12:44 · extend-gateway and extend-history round

Plan: evals  
Note: 26/30 OpenRouter runs passed, Sonnet local 6/6; misses: partial probe builds, unbuilt combined app  
Checks: selftest 4/4, simora eval --repeat 3  
Commits:
- simora 57ebd70 docs(evals): extend-thermostat round; the serial check allows extra fields
- simora 87c4d9e docs(reports): extend-thermostat round
- simora d452ad9 feat(evals): extend-gateway and extend-history
- simora 3756846 docs(evals): extend-gateway and extend-history round

## 2026-12-02 14:32 · Failed builds by cause; prompt v4 round

Plan: evals  
Note: Verino-specific errors dominate; errors list, pins_h_names, prompt v4; GLM 7/9 -> 9/9  
Checks: pytest 330, simora eval --repeat 3, 9 Sonnet answers graded  
Commits:
- simora 3756846 docs(evals): extend-gateway and extend-history round
- simora 17ced29 docs(reports): round 9
- simora e0f25d4 feat(workbench): every compiler error on a failed build; prompt v4
- simora b928ef8 fix(toolcli): press actions given as an object reach the button
- simora cf8997d fix(agent, evals): continue replies cut at the output limit; wait for the engine
- simora 5756ed6 docs(evals): failed builds by cause; prompt v4 round

## 2026-12-02 15:25 · Comparison set after Verino 0020 and prompt v4.1

Plan: evals  
Note: 36/36 passed; failed builds per run 0.17 for all three (GLM was 0.5)  
Checks: simora eval --repeat 3, 12 Sonnet answers graded; Verino native 146  
Commits:
- simora 5756ed6 docs(evals): failed builds by cause; prompt v4 round
- simora 3b04976 docs(reports): prompt v4 round
- simora 0a5451a feat(agent): prompt v4.1 follows Verino 0020 (vr::High/Low, I2cDevice::write_read)
- simora b5276df docs(evals): comparison set after Verino 0020 and prompt v4.1
- verino 9e901ca feat(core): vr::High/Low, I2cDevice::write_read, a clear error for !err

## 2026-12-02 16:11 · Round 12: extend-dashboard and extend-alarm-mqtt

Plan: evals  
Note: 18/18 passed; 1 failed build (Request::body as string); errors now in transcripts  
Checks: selftest 4/4, simora eval --repeat 3, 6 Sonnet answers graded, pytest 330  
Commits:
- simora b5276df docs(evals): comparison set after Verino 0020 and prompt v4.1
- simora 736254c docs(reports): round 11
- simora 97baae8 feat(evals): extend-dashboard and extend-alarm-mqtt; build errors in transcripts
- simora c010910 docs(evals): round 12, extend-dashboard and extend-alarm-mqtt

## 2026-12-02 16:53 · Round 13: timing tasks

Plan: evals  
Note: responsive-probe new; 18/18, no failed builds  
Checks: selftest 2/2 twice, simora eval --repeat 3, 6 Sonnet answers graded  
Commits:
- simora c010910 docs(evals): round 12, extend-dashboard and extend-alarm-mqtt
- simora 234cf8c docs(reports): round 12
- simora d901ccf feat(evals): responsive-probe, a timing task; prompt v4.2 names Request::body
- simora a8697a8 docs(evals): round 13, timing tasks

## 2026-12-02 17:05 · Evaluation results into the product

Plan: S3-06  
Note: Haiku 5.5 default and recommended; memory faults on the page; STATUS summary  
Checks: pytest 331  
Commits:
- simora a8697a8 docs(evals): round 13, timing tasks
- simora 7a8d8b0 docs(reports): round 13
- simora 4f2f2be feat(workbench): Haiku 5.5 is the default model; memory faults shown on the page

## 2026-12-02 17:25 · Round 14: RAM budget

Plan: evals  
Note: ram-logger with ram_max; 9/9, all int16 tenths  
Checks: selftest 2/2, pytest 332, simora eval --repeat 3, 3 Sonnet answers graded  
Commits:
- simora 4f2f2be feat(workbench): Haiku 5.5 is the default model; memory faults shown on the page
- simora 71e5cb0 docs(reports): evaluation results into the product
- simora 97bb75c feat(evals): ram-logger and a ram_max check
- simora b5df852 docs(plan): S3-05 default model and the evaluation rounds
- simora 554eea6 docs(evals): round 14, RAM budget
- verino 854211a docs: STATUS notes change note 0020 and the evaluation findings

## 2026-12-02 17:42 · Pricing inputs for S3-06

Plan: S3-06  
Note: simulator CPU, assistant cost per request, build times; open items for the maintainer  
Checks: numbers recomputed from results.json  
Commits:
- simora 554eea6 docs(evals): round 14, RAM budget
- simora e266c10 docs(reports): round 14
- simora 6d18c93 docs: pricing inputs for S3-06; an index of the evaluation notes

## 2026-12-02 18:38 · Own STM32 I2C v1 controller on Renode: byte-wise reads, read-address NACK

Plan: S3-02  
Note: Stm32I2c.cs replaces Renode's STM32F1_I2C on F1/F4/generated v1 platforms: no 32-byte read-ahead, SHT4x early read NACKed on BlackPill as on QEMU. Remaining open on that line: MAX31855 power-up read (datasheet silent).  
Checks: pytest 333 passed; i2c-sht4x-early blackpill strict/lenient pass, twin fails; 11 BlackPill I2C spikes + i2c-env F103 pass, twins fail  
Commits:
- simora 6d18c93 docs: pricing inputs for S3-06; an index of the evaluation notes
- simora 699502c docs(reports): pricing inputs
- simora c3daba1 feat(renode): own STM32 I2C v1 controller with read-address NACK
- verino 60e1d3b docs: STATUS under 80 lines

## 2026-12-02 19:59 · Renode session cost re-measured

Plan: S3-02  
Note: Live BlackPill OLED session: 1.8 CPU s per virtual second (1.4 cores, 0.76x real time) with Simora's I2C controller, 2.0 with Renode's; idle in WFI, so it is the base cost of a BlackPill session. Old 4.9-core note replaced.  
Checks: simora live 3 s and 13 s with both I2C models, CPU from bash times  
Commits:
- simora 71af2f6 docs(reports): STM32 I2C v1 controller on Renode
- simora cf6f31e docs(plan): re-measure the Renode OLED session cost, real-model runs

## 2026-12-02 21:54 · DC motor parts (TB6612, L298N, DRV8833)

Plan: S3-04  
Note: First motor step after the competitor review: driver truth tables from datasheets, first-order speed model with brake/coast and load, solver pins per driver input, wheel on the page, spins/stopped checks, eval motor-speed. C3 ADC reads 3.3 V as about 2.7 V. Next: steppers, then small scenes.  
Checks: pytest 354 passed; eval selftest motor-speed 2/2; live spike spikes/motor on C3; page screenshot in headless Chrome  
Commits:
- simora cf6f31e docs(plan): re-measure the Renode OLED session cost, real-model runs
- simora 4a5c54c docs(reports): Renode session cost re-measured
- simora b402c0e feat(parts): DC motor behind a TB6612, L298N or DRV8833

## 2026-12-02 22:03 · Stepper motors (A4988, ULN2003 + 28BYJ-48)

Plan: S3-04  
Note: Motor parts step 2: position from STEP/DIR or coil patterns, lost steps above max_pps and for undecidable patterns, shaft dial on the page, turned check, eval stepper-index with a too-fast twin. Next: small scenes (tank and pump, fan and temperature).  
Checks: pytest 359 passed; eval selftest stepper-index 2/2; live spike spikes/stepper on C3; page screenshot in headless Chrome  
Commits:
- simora b402c0e feat(parts): DC motor behind a TB6612, L298N or DRV8833
- simora 1b1305e docs(reports): DC motor parts
- simora b0d5087 feat(parts): stepper motors on an A4988 or a ULN2003 + 28BYJ-48

## 2026-12-02 22:35 · Water tank scene (pump, level transmitter, drain)

Plan: S3-04  
Note: First small scene: level from pump and drain flows, ADC voltage to the firmware, overflow/dry time; holds check and eval tank-control with a millivolt twin. Next: a room scene with a heater or fan and a temperature sensor.  
Checks: pytest 361 passed; eval selftest tank-control 2/2; page screenshot in headless Chrome with the drain opened  
Commits:
- simora b0d5087 feat(parts): stepper motors on an A4988 or a ULN2003 + 28BYJ-48
- simora 8f38fd7 docs(reports): stepper motors
- simora b1d7123 feat(parts): water tank scene with a pump and a level transmitter

## 2026-12-02 23:01 · Room scene (heater, fan, temperature sensor)

Plan: S3-04  
Note: Second scene: the room sets a real sensor model's temperature, so thermostat firmware runs closed loop through its I2C driver; eval room-thermostat with a reversed twin. Next: small inputs (7-segment, keypad, joystick, rotary encoder, NTC).  
Checks: pytest 362 passed; eval selftest room-thermostat 2/2, tank-control 2/2; page screenshot in headless Chrome  
Commits:
- simora b1d7123 feat(parts): water tank scene with a pump and a level transmitter
- simora defc70a docs(reports): water tank scene
- simora ed70d50 feat(parts): room scene with a heater, a fan and a sensor part

## 2026-12-02 23:19 · Small parts: NTC, joystick, rotary encoder, 7-segment

Plan: S3-04  
Note: Closes the basic-parts gap with the competitors except matrix keypads and multiplexed displays (need microsecond pin answers). Evals ntc-thermometer and encoder-digit with twins.  
Checks: pytest 365 passed; eval selftest ntc-thermometer 2/2, encoder-digit 2/2; page check on BlackPill (four knob clicks show 4)  
Commits:
- simora ed70d50 feat(parts): room scene with a heater, a fan and a sensor part
- simora feb7da0 docs(reports): room scene
- simora 78bd64b feat(parts): NTC, joystick, rotary encoder and 7-segment digit

## 2026-12-02 23:48 · PWM fan part

Plan: S3-04  
Note: Standalone fan (the room scene already had one): duty to speed with spin-up and coasting, 25 kHz pin from the solver, blades on the page, eval fan-curve with a reversed twin. No tachometer (too fast for per-slice drive).  
Checks: pytest 366 passed; eval selftest fan-curve 2/2; page check (36 C gives 60 %, about 1800 rpm)  
Commits:
- simora 9190678 docs(reports): small parts
- simora 64371c3 feat(parts): PWM fan on one pin

## 2026-12-03 00:09 · Eval round 15: motor and panel parts

Plan: S3-06  
Note: Sonnet 5.5 local: 7/7 on the new tasks, no failed build. Fixed the tool path for encoder/joystick inputs found by the encoder run. Haiku and GLM need an OpenRouter key in the session.  
Checks: pytest 366 passed; seven answers graded with the eval checks  
Commits:
- simora 5cc10b7 docs(reports): PWM fan part
- simora 8df8f69 fix(tools): press and part_input reach encoder and joystick inputs

## 2026-12-03 06:24 · Workbench check of the new parts in the editor

Plan: S3-04  
Note: Parts editor and wiring tab with motor, stepper and tank added by hand: fixed duplicate pin chips and a useless pin list for driverless multi-pin parts; wiring draws as expected.  
Checks: headless Chrome on simora app: parts editor and wiring tab, no console errors  
Commits:
- simora 8df8f69 fix(tools): press and part_input reach encoder and joystick inputs
- simora 8480ccd docs(reports): eval round 15
- simora 774c056 fix(web): multi-pin parts in the parts editor's pin chips

## 2026-12-03 06:54 · Fan tachometer and fast encoder on QEMU

Plan: S3-04  
Note: fan4 with TACH pulses and encoder transitions as QEMU timed inputs; found that QEMU's clock drifts ahead of the slice tags (0.3 s per 20 s) and schedule after the engine's own clock. Eval fan-tach with a one-pulse twin.  
Checks: pytest 368 passed; eval selftest fan-tach and fan-curve 4/4; live check: 750 then 1800 rpm read steadily for 20 s  
Commits:
- simora 774c056 fix(web): multi-pin parts in the parts editor's pin chips
- simora b155e38 docs(reports): workbench check of the new parts
- simora 4ae87e1 feat(parts): 4-pin fan tachometer and fast encoder turns on QEMU

## 2026-12-03 07:43 · QEMU clock drift fixed

Plan: S3-02  
Note: Slices now run to the session's slice end instead of a fixed length from QEMU's last stop: drift 0.30 s per 20 s down to 0.2 ms. gpio-dht short-start fails before and after (stale firmware on disk).  
Checks: pytest 368 passed; 22 QEMU scenarios; eval selftests 8/8; 12 s live drift 0.2 ms  
Commits:
- simora 4ae87e1 feat(parts): 4-pin fan tachometer and fast encoder turns on QEMU
- simora 1600fa6 docs(reports): fan tachometer and fast encoder on QEMU
- simora 8aef167 fix(qemu): keep QEMU's clock on the session's timeline

## 2026-12-03 10:12 · Plan revised: publishing deferred, S3-08 local tooling

Plan: S3-08  
Note: After the LabWired review and the maintainer's decision not to publish yet: S3-06/S3-07 deferred; S3-08 a-e (fidelity tiers, proof in report, local MCP, JUnit, GDB port).  
Checks: plan only  
Commits:
- simora 8aef167 fix(qemu): keep QEMU's clock on the session's timeline
- simora 2a1cef5 docs(reports): QEMU clock drift fixed
- simora a2ea492 docs(plan): defer publishing, add S3-08 local tooling after the LabWired review

## 2026-12-03 10:18 · Proof tier per model

Plan: S3-08  
Note: S3-08a: tiers modelled / twin / hardware read from spikes and eval tasks; 32 of 34 models twin-checked, 2 unit tests only, 0 hardware. Fixed stale SHT NACK notes.  
Checks: pytest 370 passed; docs/models.md regenerated  
Commits:
- simora a2ea492 docs(plan): defer publishing, add S3-08 local tooling after the LabWired review
- simora fc8acd7 docs(reports): plan revised
- simora 16f44d1 feat(models): proof tier per model from the spikes and eval tasks

## 2026-12-03 10:29 · Proof in the run report

Plan: S3-08  
Note: S3-08b: report.json proof {proven, lenient, unchecked}; CLI prints not proven with the reason.  
Checks: pytest 371 passed; SHT4x early-read spike strict and lenient on BlackPill  
Commits:
- simora 16f44d1 feat(models): proof tier per model from the spikes and eval tasks
- simora 9fd8837 docs(reports): proof tier per model
- simora 76ec132 feat(report): say what a pass cannot vouch for

## 2026-12-03 10:35 · Local MCP server

Plan: S3-08  
Note: S3-08c: simora mcp on stdio with the workbench tools and run/check/models; register in Claude Code per docs/mcp.md.  
Checks: pytest 372 passed; end-to-end build_and_run through MCP (NTC 50 C)  
Commits:
- simora 4b4e39f docs(reports): proof in the run report
- simora 1f49132 feat(mcp): local MCP server on stdio

## 2026-12-03 10:38 · JUnit output for run and eval

Plan: S3-08  
Note: S3-08d: --junit on simora run and simora eval (and its selftest).  
Checks: pytest 375 passed; JUnit from a failing twin on BlackPill  
Commits:
- simora 1f49132 feat(mcp): local MCP server on stdio
- simora fadc8ac docs(reports): local MCP server
- simora 5515496 feat(cli): JUnit XML for run and eval

## 2026-12-03 10:59 · Debugger port (simora run --gdb)

Plan: S3-08  
Note: S3-08e: GDB on QEMU and Renode with the scenario running; QEMU run control fixed for debugger stops. Open: stepping across slice ends on QEMU. S3-08 complete.  
Checks: pytest 376 passed; GDB sessions on ESP32-C3 and BlackPill; QEMU scenarios without GDB unchanged  
Commits:
- simora 5515496 feat(cli): JUnit XML for run and eval
- simora ba3246a docs(reports): JUnit output
- simora d3f2db5 feat(cli): simora run --gdb PORT opens the engine's GDB server

## 2026-12-03 11:11 · All models twin-checked on both engines

Plan: S3-08  
Note: ILI9341 spike with two twins on C3 and BlackPill; Verino example scenarios count as evidence (sdcard via sdlog). 34/34 models twin-checked on QEMU and Renode, none hardware-compared yet.  
Checks: pytest 377 passed; 6 ILI9341 scenarios (2 pass, 4 twins fail)  
Commits:
- simora 30bb231 docs(reports): debugger port
- simora 33fd060 test(models): ILI9341 spike with twins; Verino examples count as proof

## 2026-12-03 12:38 · gpio-dht short-start fix and status update

Plan: S3-08  
Note: DHT missing can arrive in the same slice as the FAIL line; step 2 uses new: false; twin with a DHT22 fails at step 1; STATUS.md brought up to date (S3-04 parts, round 15, QEMU clock fix, S3-08)  
Checks: scenario pass, twin fails at step 1, pytest  
Commits:
- simora 123e62c docs(reports): all models twin-checked

## 2026-12-03 13:05 · GDB stepping across QEMU time slices

Plan: S3-08e  
Note: Slice pauses reached GDB as SIGINT and Simora resumed the CPU behind GDB, so next failed (reproduced with riscv32-esp-elf-gdb on spikes/i2c-env). gdbstub hides the slice clock's pauses (gdb_slice_pause), answers Ctrl-C during one, and simora_clock.c resumes only a CPU it paused itself. checks/gdb_slices.py: 17 cases pass, incl. 300 single steps across 300 slice ends and Ctrl-C mid-slice (200 s slice, 2.4 s wall). Also: QEMU closing its run control now raises an error with the exit code.  
Checks: checks/gdb_slices.py all passed; gdb next/continue on i2c-env C3 scenario passes; C3 and ESP32 scenarios pass, ESP32 twin fails; patches apply on a clean tree; pytest 377 passed  
Commits:
- simora a9194c9 fix(spikes): gpio-dht short-start matches the same-slice line; status update

## 2026-12-03 13:45 · GDB on Renode: free-running emulation under the debugger

Plan: S3-08e  
Note: Renode's GDB stub reported every RunFor slice end as a stop (S05) and the stub is in the Renode binary, so with --gdb the emulation now runs free and run_for follows machine ElapsedVirtualTime (2 ms polls). checks/gdb_slices.py now starts any scenario through the runner; 18 cases pass on BlackPill/Renode and 17 on C3/QEMU. Real arm-none-eabi-gdb: breakpoint, stepi, nexti, continue work; i2c-sht4x-early passes under GDB (max 11 ms late), twin fails. Starting the emulation after GDB's first continue made GDB's continue return at once (gdb 8 and 13), so it starts on connect; Renode sends one S05 then. Renode quirk: first step after Ctrl-C answers twice.  
Checks: checks/gdb_slices.py on Renode and QEMU all passed; scenario pass and twin fail under GDB; pytest 378 passed  
Commits:
- simora dc16819 fix(qemu): GDB stepping across time slices

## 2026-12-03 14:20 · S3-08 closed; GDB check in local CI

Plan: S3-08  
Note: S3-08 a-e all done, heading ticked. checks/ci.sh runs checks/gdb_slices.py on the ESP32-C3 (QEMU) and, with RENODE set, on the BlackPill, when the spike firmwares are built.  
Checks: sh -n checks/ci.sh; gdb_slices passed on both engines earlier today  
Commits:
- simora 1bff6ce feat(renode): run free under GDB and follow the clock

## 2026-12-03 14:43 · Hardware checklists for the S3-04 parts

Plan: S3-04c  
Note: hwcheck.yaml (wiring, datasheet safety notes, ranges, prompts, manual items), board platformio.ini and sim/run.json for motor, stepper and the new spikes fan4, ntc-stick (ESP32-C3) and panel (BlackPill); pins from the pin solver. motor and stepper loop now. checks/hwcheck_sim.py grades the simulated serial log with Verino's hwcheck evaluate: 5 pass; twins (tach not counted, mirrored encoder, NTC divider reversed) fail. Board builds: fan4 C3 173184 B flash, panel BlackPill 8024 B. In the simulator the NTC reads back 0/25/31/60 C exactly, the fan settles at duty x 3000 rpm, steppers lose no steps.  
Checks: checks/hwcheck_sim.py all passed (5 + 3 twins); pio run fan4 esp32c3 and panel blackpill SUCCESS; pytest 378 passed  
Commits:
- simora 7fb81b2 chore: close S3-08, run the GDB check in local CI

## 2026-12-03 15:40 · Plan S3-09 from the Velxio review

Plan: S3-09  
Note: Velxio (AGPLv3, ideas only) reviewed. Taken: a. voltmeter/oscilloscope on a pin, b. parts and wiring list export, c. 74HC595 part with twin. Not taken: SPICE, Wi-Fi radio emulation (Wi-Fi and BLE code is already checked unchanged over Ethernet and UART HCI), WASM chips, CI action, sharing, tutor mode.  
Checks: plan and STATUS updated  
Commits:
- simora ccea4cb feat(spikes): hardware checklists for the motor, fan and panel parts

## 2026-12-03 15:49 · STATUS.md shortened

Plan: S3  
Note: STATUS.md 35 KB -> about 5 KB (read at every session start): stage, next task, what works, recent, known limits, open questions. Full previous text in docs/status-history.md. Fixed on the way: the header still said S0/S1, and done items S2-31..S2-66 sat under Blocked.  
Checks: counts re-measured (365 Verino example scenarios, 256 spike scenarios, 34 models, 30 eval tasks, 14 hwcheck files)  
Commits:
- simora c75d8a4 docs(plan): S3-09 ideas from the Velxio review
- simora 76a4e49 docs(plan): S3-09 after the older progress notes

## 2026-12-03 15:58 · Voltmeter and oscilloscope on a pin

Plan: S3-09a  
Note: probe request and meter message (mean, RMS, min, max per slice; PWM with Hz and duty over whole periods), vdd in hello, ADC and DAC volt steps in capture; engines record what they put on ADC pins. Page: Voltmeter box, pin picker, volt rows in the capture. Checked on Verino examples/analog BlackPill: LED 49.9 % 1 kHz mean 1.647 V RMS 2.331 V (formula 1.65/2.333), servo 7.4 %/10.0 % at 50 Hz, pot 1.65/3.3 V. Fixed: duty from edges over partial periods skewed a 50 Hz servo.  
Checks: pytest 388 passed (8 probe, 2 live new); end-to-end BlackPill session; page screenshot via headless Chrome, no page errors  
Commits:
- simora d0edd78 docs: shorten STATUS.md, keep the history in docs/status-history.md

## 2026-12-03 16:13 · Parts and wiring list

Plan: S3-09b  
Note: simora/bom.py: board, parts, and the small parts the bench circuit needs with their reason or source (LED 330 ohm, NTC/LDR r_fixed, 7-segment 8x330 ohm, fan TACH 10 k pull-up and PWM 1 k, DHT/DS18B20 pull-ups, HC-SR04 divider, driver supplies, bulk capacitors); wires with what sits in the line. CLI simora bom (Markdown, --out CSV+MD), page WIRING.md/BOM.csv buttons through the server, MCP simora_bom. WIRING.md generated for motor, stepper, fan4, ntc-stick, panel; pins match their checklists. Fixed: 4.7 k showed as 4 k; workbench fan note now says 10 k pull-up like the checklist.  
Checks: pytest 393 passed (6 new); server round trip over WebSocket; page JS parses  
Commits:
- simora 82904b1 feat(live): voltmeter and oscilloscope on a pin (S3-09a)

## 2026-12-03 16:36 · 74HC595 shift register part

Plan: S3-09c  
Note: simora/shiftreg.py (TI SN74HC595 function table) as gpio part shift595 (drives leds or sevenseg), decoded in engine order in live sessions; page drawing and drives picker, wiring (OE GND, SRCLR 3V3), parts list rules, assistant prompt and tool enum, eval checks outputs/shows, task shift-digit (selftest: reference passes, LSB-first twin fails 11110010), spikes/shift595 with hwcheck (8/8 in sim) and WIRING.md. Fixed: simora eval with the default relative --out failed references as not built (Bench now resolves its work folder); eval-results/ ignored.  
Checks: pytest 397 passed (4 new); eval selftest shift-digit and encoder-digit 4/4 with default --out; hwcheck_sim shift595 8/8; page screenshot via headless Chrome, no errors  
Commits:
- simora 4a6598c feat: parts and wiring list for the bench (S3-09b)

## 2026-12-03 17:03 · Eval round 16: 74HC595 task

Plan: S3-05  
Note: Sonnet 5.5 as local subagent on shift-digit: passed 9/9, 3 tools, 1 build, 0 failed builds. Tool gap it found: build_and_run actions and press returned only serial lines, part states only from the 3 s snapshot; now every action and press answer carries the parts' state. Added to the combined report (Claude Doc rev 92). Haiku and GLM not run: no OpenRouter key in this session.  
Checks: graded with the task checks 9/9; pytest 397 passed; tool rerun shows 1, 2, 2 after two presses  
Commits:
- simora 03dc92d feat: 74HC595 shift register part (S3-09c)

## 2026-12-03 17:28 · i.MX RT PIT model for Verino's stream

Plan: S2  
Note: engines/ImxrtPit.cs: PIT with 4 channels (LDVAL, CVAL, TCTRL TEN/TIE, TFLG w1c, MCR MDIS), one IRQ at nvic 122, counts at board key pit_hz (default 24 MHz, Verino's VR_MCUX_PIT_HZ); Renode had the PIT only as a tag. Verino examples/stream on mimxrt1064_evk: 20000 samples/s at 1.65 V and 2.5 V, twin fails at step 4. Other RT examples (timer, analog, weather, can, watchdog) still pass. Not modelled: chained channels, lifetime timer, delayed LDVAL.  
Checks: stream RT scenario pass and twin fail; 5 other RT scenarios pass; pytest  
Commits:
- simora 022b750 fix(tool): part states after every action; eval round 16
- verino d69eab4 feat(mcuxpresso): AnalogStream on i.MX RT by a PIT interrupt per sample

## 2026-12-03 19:21 · Renode idle cost: AdvanceImmediately

Plan: S3-02  
Note: Idle BlackPill firmware cost 1.77 CPU s per virtual second: first a stale pre-WFI build (100 M instructions/s idle), then Renode spinning while the CPU sleeps. emulation SetAdvanceImmediately true (default, not under GDB, SIMORA_ADVANCE_IMMEDIATELY=0 off): 0.32 CPU s per virtual s and 5x real time in CI; live OLED 13 s: engine CPU 24.45 -> 9.72 s, lag 1.80 -> 0.20 s. Full Renode regression: all pass after fixing pre-existing issues it found (Verino RT watchdog twin step, Verino RT delay_ms returning early, check script pairing of lenient/second twins and simora-build firmware).  
Checks: all Renode scenario pairs of Verino examples and spikes; 29 RT pairs after the delay_ms fix; pytest  
Commits:
- simora 399ce10 feat(renode): i.MX RT PIT model

## 2026-12-03 19:54 · Regression rebuilds simora-built firmware

Plan: S3-02  
Note: Stale-build caveat checked: 73 old-dated Renode ELFs relink byte-identical; only the simora-built spi-tft early firmware was stale. checks/verino_examples.py now runs each scenario's Build-first simora build line.  
Checks: verino_examples spi-tft/i2c-sht4x-early/i2c-bmp280 PASS; pytest  
Commits:
- simora 05503ba perf(renode): skip idle time (AdvanceImmediately)
- simora dfc574f fix(checks): rebuild simora-built firmware before each regression run
- verino d10a3de fix(mcuxpresso): delay_ms waits at least the time asked and sleeps

## 2026-12-03 20:08 · TM1637 display part

Plan: S3-09d  
Note: simora/tm1637.py decodes CLK/DIO from the datasheet; pull-ups driven, ACK not answered; eval task tm-counter with a broken twin; spikes/tm1637 with hwcheck; works on QEMU C3 and Renode BlackPill.  
Checks: pytest 402; eval selftest 4/4; hwcheck_sim tm1637 7/7; live run QEMU and Renode  
Commits:
- simora dfc574f fix(checks): rebuild simora-built firmware before each regression run
- simora 638d001 docs: report and status for the regression rebuild
- simora dd67970 feat(parts): TM1637 display part, eval task tm-counter, spikes/tm1637

## 2026-12-03 20:28 · HX711 load-cell ADC model

Plan: S3-09e  
Note: Engine-level pin model (QEMU patch 0003, PinParts.cs), codes from the datasheet formula; spikes/gpio-scale on ESP32/C3/BlackPill with twins; eval kitchen-scale; qemu-build.sh applies new patches to old trees.  
Checks: pytest 405; verino_examples gpio-scale PASS on 3 boards; eval selftest 2/2; hwcheck automatic items pass on a C3 log  
Commits:
- simora dd67970 feat(parts): TM1637 display part, eval task tm-counter, spikes/tm1637
- simora c5cf9fe docs: report for the TM1637 part
- simora 46b57f8 feat(models): HX711 load-cell ADC on both engines, spikes/gpio-scale, eval kitchen-scale

## 2026-12-03 21:12 · HX711 driver in verino-drivers; spike on the driver

Plan: S3-09e  
Note: verino-drivers hx711 (sim level, 3 boards, mutation-checked); gpio-scale uses it; build base links it; ESP spike scenarios name simora build lines (disk 655 MB -> 2.4 GB free).  
Checks: verino_examples gpio-scale + 6 spikes PASS; drivers.py check ok; pytest  
Commits:
- simora 46b57f8 feat(models): HX711 load-cell ADC on both engines, spikes/gpio-scale, eval kitchen-scale
- simora e82a3b3 docs: report for the HX711 model
- simora 055ade1 fix(checks): a scenario's simora build line wins over pio run of its env
- simora d9bb3f6 chore(spikes): explicit simora build lines in the ESP scenarios
- simora 0a4a99f feat(spikes): gpio-scale runs Verino's new hx711 driver; driver in the build base
- verino-drivers 4cfc617 feat(hx711): HX711 load-cell ADC driver

## 2026-12-03 21:18 · TM1637 driver in verino-drivers; spike on the driver

Plan: S3-09d  
Note: verino-drivers tm1637 (sim level via the workbench decode, mutation-checked); spikes/tm1637 uses it; build base links it.  
Checks: hwcheck_sim tm1637 7/7; display decode matches the log; drivers.py check ok; pytest  
Commits:
- simora 0a4a99f feat(spikes): gpio-scale runs Verino's new hx711 driver; driver in the build base
- simora 349523e docs: report for the HX711 driver stage
- simora 39579ca feat(spikes): tm1637 runs Verino's new tm1637 driver; driver in the build base
- verino-drivers e574511 feat(tm1637): TM1637 7-segment display driver

## 2026-12-03 22:24 · Eval round 17 and two fixes it found

Plan: S3-05  
Note: Sonnet subagent 2/2 on tm-counter and kitchen-scale with the new drivers; list_models defaults; Verino ESP-IDF pin re-begin warning fixed; report doc rev 94.  
Checks: graded with run_task; pytest 405; Verino regression of pin examples PASS  
Commits:
- simora 39579ca feat(spikes): tm1637 runs Verino's new tm1637 driver; driver in the build base
- simora f3ef8cc docs: report for the TM1637 driver stage
- simora 01e7e30 feat(tools): list_models carries input defaults; eval round 17
- verino 0f611dc fix(espidf): a second Pin::begin() no longer logs 'gpio: conflict found'

## 2026-12-04 01:02 · TM1637 ACK on both engines

Plan: S3-09d  
Note: QEMU patch 0004 tm_ack and PinParts ArmTm1637; QEMU now reports line changes of driven pins; Renode PinParts reads ODR when a pin becomes an output; tm1637 checklist checks the ACK; verino_examples --slim.  
Checks: 125 scenario pairs PASS on both engines; hwcheck_sim tm1637 8/8; pytest 405  
Commits:
- simora 01e7e30 feat(tools): list_models carries input defaults; eval round 17
- simora 5e10be4 docs: report for eval round 17
- simora 46162ce feat(engines): TM1637 ACK answered on QEMU and Renode

## 2026-12-04 06:13 · 74HC165 parallel-in shift register

Plan: S3-09f  
Note: QEMU patch 0005 sr165 and PinParts ArmShift165; part shift165 with eight switches; eval shift-in; spikes/shift165 on QEMU C3 and Renode BlackPill.  
Checks: hwcheck_sim 10/10; eval selftest 2/2; pytest 406; pin regression PASS  
Commits:
- simora 46162ce feat(engines): TM1637 ACK answered on QEMU and Renode
- simora 7dcd542 docs: report for the TM1637 ACK stage
- simora 4cbee5d feat(parts): 74HC165 parallel-in shift register on both engines
- verino-drivers 41c3201 docs(tm1637): the ACK is checked in Simora on both engines

## 2026-12-04 06:39 · Keypad part and the input_pull solver role

Plan: S3-09g  
Note: QEMU patch 0006 kp_update and PinParts ArmKeypad; part keypad 4x4/4x3; eval keypad-keys; spikes/keypad on ESP32 and BlackPill; Verino solver role input_pull (no ESP32 GPIO34-39 for pulled inputs).  
Checks: hwcheck_sim keypad 10/10; eval selftests 8/8; gpio-sonar PASS; pytest 408  
Commits:
- simora 4cbee5d feat(parts): 74HC165 parallel-in shift register on both engines
- simora c954120 docs: report for the 74HC165 part
- simora fc7ee3a feat(parts): keypad (key matrix) on both engines; buttons use input_pull
- verino 97ce5ab feat(pins): input_pull role for inputs that need the pin's pull resistor

## 2026-12-04 06:51 · Multiplexed display, eval round 18, part_input names

Plan: S3-09h  
Note: sevenseg4 decoded from 12 pins (longest pattern per on-time, refresh rate); spikes/mux4 on ESP32 and BlackPill; eval mux-counter; Sonnet 2/2 on shift-in and keypad-keys; part_input rejects wrong names; report doc rev 96.  
Checks: hwcheck_sim mux4 7/7; eval selftest 2/2; pytest 411  
Commits:
- simora fc7ee3a feat(parts): keypad (key matrix) on both engines; buttons use input_pull
- simora cb02cec docs: report for the keypad stage
- simora c752d22 feat(parts): multiplexed 4-digit display; eval round 18; part_input names checked

## 2026-12-04 14:35 · Full regression after the engine changes

Plan: S3-02  
Note: 188 Verino example pairs and 111 spike pairs pass with twins; hwcheck_sim 10/10 and 3 twins; run in resumable batches with --slim.  
Checks: verino_examples --slim all; hwcheck_sim all  
Commits:
- simora c752d22 feat(parts): multiplexed 4-digit display; eval round 18; part_input names checked
- simora 65a7086 docs: report for the multiplexed display stage
- simora 2a2269e docs(status): full regression after the engine changes passes

## 2026-12-04 16:31 · keypad and hc165 drivers; spikes on them

Plan: S3-09f/g  
Note: verino-drivers keypad (scan, 20 ms debounce) and hc165 (chainable), sim level, mutation-checked; spikes/keypad and spikes/shift165 use them; build base links them.  
Checks: hwcheck_sim 10/10 x2; BlackPill runs; drivers.py check ok; pytest  
Commits:
- simora 2a2269e docs(status): full regression after the engine changes passes
- simora d4885a2 docs: report for the full regression
- simora a5e988b feat(spikes): keypad and shift165 run Verino's new keypad and hc165 drivers
- verino-drivers 44c87de feat(keypad, hc165): key matrix and 74HC165 drivers

## 2026-12-04 17:02 · S3-10a: parts on I/O expander pins and INT lines

Plan: S3-10a  
Note: Simple parts take an expander pin (on: io.GPA0) on PCF8574, MCP23017 and PCA9685; outputs come from the model's latches and PWM registers, inputs drive its pin inputs. PCF8574 and MCP23017 models gained INT (NXP 8.3, Microchip 3.6), version 0.2.0; int: true wires the line to a board pin. verino-drivers mcp23017 interrupt API. Eval task expander-int with check i2c_quiet; spikes/expander-int with a board checklist. Limit: an INT change inside an I2C transfer reaches the pin at the next 50 ms slice.  
Checks: pytest 419 passed; eval --selftest expander-int 2/2 (broken: 190 reads in 1 s); hwcheck_sim expander-int 9/9, twin fails; same app states on esp32c3 (QEMU) and blackpill (Renode); i2c-io-rtc and i2c-air pass+fail scenarios on esp32c3 and blackpill unchanged; verino-drivers native test_mcp23017 4/4, drivers check ok  
Commits:
- simora 3172358 docs: report for the keypad and hc165 drivers
- verino-drivers 82e4175 feat(mcp23017): interrupt-on-change and INT output API

## 2026-12-04 17:25 · S3-10b: TCA9548A I2C multiplexer

Plan: S3-10b  
Note: Model tca9548a (TI SCPS207). Parts behind it name their channel; simora/i2cmux.py serves each address behind a switch through one bridge and routes transfers to parts on connected channels. Bridge protocol gained S (write addressed -> OK/NACK): QEMU patch 0007, Renode Stm32I2c.cs/SocketI2C.cs; Renode's own G0/L4/F7 and i.MX RT controllers do not ask. Board checks for address conflicts per channel. verino-drivers tca9548a. Eval two-sensors-mux, spikes/i2c-mux.  
Checks: pytest 424 passed (tests/test_i2cmux.py: model, NACK over the bridge socket, wired-AND, checks, workbench); two SHT3x at 0x44 read apart on esp32c3 (QEMU) and blackpill (Renode), begin() fails with all channels off; eval --selftest two-sensors-mux 2/2; hwcheck_sim i2c-mux 10/10, twin fails; verino-drivers native test_tca9548a 2/2, example builds esp32dev and blackpill_f411ce, drivers check ok; full regression started (checks/verino_examples.py --slim), result in the next report  
Commits:
- simora f872a68 feat(workbench): parts on I/O expander pins, INT lines on PCF8574 and MCP23017
- verino-drivers 752bed1 feat(tca9548a): TI TCA9548A 8-channel I2C switch driver

## 2026-12-04 17:47 · S3-10c: MCP23008, MCP23S17, PCA9555/TCA9555

Plan: S3-10c  
Note: Models mcp23008 and mcp23s17 share an MCP23x class with mcp23017 (one or two ports; SPI framing with HAEN); pca9555/tca9555 with command byte, alternating register pairs and INT. Workbench pins and int for all. verino-drivers mcp23008, mcp23s17, pca9555. Found: INT counting on chips without a flag register suffers from the slice delay of model lines; planned as S3-10e.  
Checks: pytest 429 passed (model tests with twins); one app with all three chips: same states on esp32c3 (QEMU) and blackpill (Renode); eval --selftest spi-expander 2/2; verino-drivers native tests 4/4 suites, examples build on esp32dev and blackpill_f411ce, drivers check ok  
Commits:
- simora 7b22861 feat(sim): TCA9548A I2C multiplexer and parts behind its channels
- verino-drivers 580d9fa feat(drivers): MCP23008, MCP23S17 and PCA9555/TCA9555 I/O expanders

## 2026-12-04 18:42 · S3-10e: model lines on the same bus cycle

Plan: S3-10e  
Note: A line a model changes while the bridge handles a transfer rides on the answer (' L <pin> <level>') and the engine drives the pin inside that transfer: QEMU patch 0008 (I2C bridge, both SPI bridges), Renode SocketI2C/SocketSPI ApplyLines. Before, INT waited for the next 50 ms slice and naive INT counting on a PCA9555 counted one press nine times. Exposed: the LIS3DH model made a sample ready during the CTRL_REG1 write, so INT1 rose before the accel spike attached its handler; the model now defers the first sample after a CTRL_REG1/CTRL_REG4 write to the next STATUS read or slice, as its docstring says (0.2.0).  
Checks: pytest 433 passed; naive INT counting on TCA9555 and PCF8574: one press counts once on esp32c3 and blackpill; focused regression (checks/verino_examples.py --slim accel i2c-sht4x-early i2c-io-rtc i2c-air i2c-env buses weather): 49 pairs pass, 3 accel pairs failed before the LIS3DH fix and pass after it (twins fail at step 2); hwcheck_sim expander-int, i2c-mux, keypad pass with twins; eval selftest expander-int, two-sensors-mux, spi-expander, keypad-keys 8/8  
Commits:
- simora 05d152a feat(models): MCP23008, MCP23S17 and PCA9555/TCA9555 expanders

## 2026-12-04 18:49 · S3-10d: analog multiplexers

Plan: S3-10d  
Note: Parts amux16 (CD74HC4067) and amux8 (74HC4051); SIG on an ADC pin, channel voltages as part inputs. The engines switch SIG on the select write: QEMU patch 0009 (amux_update), Renode PinParts.cs ArmAmux (ADC SetChannelVoltage, STM32 ADC1 pins). Not modelled: on-resistance, settling, EN (tied low). Eval amux-scan, spikes/amux. S3-10 complete.  
Checks: pytest 433 passed (tests/test_amux.py with a twin); hwcheck_sim amux 10/10, twin fails; the same app on blackpill (Renode) reads C0 299, C1 800, C2 1499 then 499, C3 2100 mV; eval --selftest amux-scan 2/2  
Commits:
- simora 0c5ffad feat(engines): model lines reach the pin on the same bus cycle

## 2026-12-05 00:52 · Full regression after S3-10

Plan: S3-02  
Note: After the bridge and engine changes of S3-10 (QEMU patches 0007-0009, Renode Stm32I2c/SocketI2C/SocketSPI/PinParts): every pair of Verino's examples and the spikes passes with its twin at the expected step; run per name, resumable, with --slim. The BlackPill ILI9341 scenario had its build command split over two comment lines, so the check found no firmware once its build folder was gone; it now has the one-line Build first command.  
Checks: verino_examples --slim, all 75 names: no FAIL (accel, i2c-sht4x-early, i2c-io-rtc, i2c-air, i2c-env, buses and weather from the post-S3-10e run); spi-tft ILI9341 BlackPill pair passes after the fix; hwcheck_sim all: 13/13, 6 twins fail as they must  
Commits:
- simora 6727eed feat(workbench): CD74HC4067 / 74HC4051 analog multiplexers

## 2026-12-05 09:32 · Round 19: Sonnet and Haiku on the S3-10 tasks

Plan: S3-05  
Note: Five tasks new since round 18 (mux-counter, expander-int, two-sensors-mux, spi-expander, amux-scan); Sonnet 5.5 and Haiku 5.5 as local subagents, graded with the tasks' checks: 5/5 each. Fixed: the tool command now accepts the flat part_input form, lists the actions on an unknown one, refuses set on a simple part with a pointer to part_input, and tells that device tools go in build_and_run actions (counted as failed calls). Sonnet amux-scan rerun after the fix: 5 calls, 3 builds (before 12 and 10).  
Checks: grading with run_task: 10/10 runs pass; rerun 7/7; pytest 436 passed (tests/test_toolcli.py with twins)  
Commits:
- simora d861b33 fix(spikes): one-line build command for the BlackPill ILI9341 scenario

## 2026-12-05 11:34 · S3-10 parts on the workbench page

Plan: S3-05  
Note: Parts editor: expander pins (on), INT box, TCA9548A channel; panel: analog mux channel and volts, keypad and 74HC165 states (an old filter skipped them). Catalog carries the expander pins. The server logged nothing and closed the connection on a handler error (found via a missing import in catalog()); it now logs it and sends an end message.  
Checks: headless Chrome on the workbench: MCP23017 button press -> LED on, PRESS 1 (esp32c3); CD74HC4067 C2 1.5 V -> C2 1500 (esp32c3); keypad hold 5 -> held 5 (esp32); no page errors; pytest 437 passed  
Commits:
- simora d4141f6 fix(toolcli): action forms the subagents tried; eval round 19

## 2026-12-05 13:02 · Tests for the workbench page

Plan: S3-05  
Note: tests/test_web_page.py: headless Chrome without a build, the parts editor's expander pins, INT box and multiplexer channel, with a twin. checks/web_page.py: starts simora app, builds and drives the page (MCP23017 press, CD74HC4067 slider, keypad hold); added to checks/ci.sh when playwright and Chrome are installed.  
Checks: checks/web_page.py 3/3; twin: with the old input filter restored the keypad case fails ('panel while held lacks held 5'); pytest 439 passed  
Commits:
- simora e3af5c0 feat(web): S3-10 parts on the workbench page

## 2026-12-05 13:28 · Round 20: hard tasks

Plan: S3-05  
Note: Two hard tasks with traps and broken twins (greenhouse-mux: mux + expander INT + hysteresis; press-counter-int: PCA9555 edges through INT). Sonnet 5.5 and Haiku 5.5 as local subagents: both pass both (18/18, 12/12), two builds each. The set still does not separate them; next: unspelled behaviour, longer programs, or GLM-5.3 with the key.  
Checks: selftest 4/4; grading 4/4 runs pass  
Commits:
- simora c91826c test(web): headless-browser tests for the workbench page
- simora 59e35fb feat(evals): two hard tasks with known traps; select parts by name

## 2026-12-05 14:25 · Contact bounce on a press; task bounce-counter

Plan: S3-05  
Note: A press may carry bounce_ms: the engine flips the button pin seven times over that time on press and release (QEMU timed inputs, Renode PinParts.cs Burst; button pins are now PinParts inputs on Renode). press tool, CLI action and eval press check take it. Task bounce-counter: the prompt names an ordinary push button and says nothing of bounce; the broken twin counts each falling edge.  
Checks: edge logger on esp32c3 and blackpill: 14 edges for a bounced press and release, 2 for a clean one, the same on both engines; selftest bounce-counter 2/2 (twin counts COUNT 14 for two presses); pytest 440 passed  
Commits:
- simora f627d31 docs(evals): round 20, two hard tasks

## 2026-12-05 14:30 · Round 21: contact bounce eval

Plan: S3  
Note: bounce-counter, prompt does not name bounce; Sonnet 11/11 (5 calls, 3 builds), Haiku 11/11 (8 calls, 2 builds); press schema bounce_ms may hint  
Checks: grade.py both models; pytest 440  
Commits:
- simora 0594418 feat(sim): contact bounce on a button press; task bounce-counter
- simora aa290e1 fix(evals): pass bounce to press only when set; regenerate models table

## 2026-12-05 14:36 · Round 22: hidden tool parameters, bounce eval rerun

Plan: S3  
Note: hide_params per task, simora subeval, build sources kept; bounce-counter without hints: Sonnet 11/11 (6 calls, 2 builds), Haiku 11/11 (8 calls, 2 builds), both debounced in the first build  
Checks: pytest 446; subeval grade both models  
Commits:
- simora d58d065 docs(evals): round 21, contact bounce not named in the prompt
- simora 0109ab3 feat(evals): hide tool parameters per task; subagent brief and grade in the repo

## 2026-12-05 15:21 · S3-11a: Quectel modem model

Plan: S3-11  
Note: services.modem: AT basics, SIM, registration, PDP, TCP buffer and direct push, DNS, URCs; family eg91xn|ec200u; sources and gaps in docs/modem.md  
Checks: pytest 457 (11 new)  
Commits:
- simora 053ca71 docs(evals): round 22, bounce-counter without the bounce hints
- simora 16fd412 feat(services): Quectel EG91xN/EC200U modem model on a UART (S3-11a)

## 2026-12-05 15:35 · S3-11b: quectel driver and cellular spike

Plan: S3-11  
Note: verino-drivers quectel (native test, mutation checked); spikes/cellular on ESP32 (QEMU) and BlackPill (Renode): register, PDP, HTTP over modem TCP, coverage loss and reconnect; twins fail at step 7  
Checks: pytest; native test_quectel 5/5; spikes/cellular/check.sh PASS both engines  
Commits:
- simora 16fd412 feat(services): Quectel EG91xN/EC200U modem model on a UART (S3-11a)
- simora c060605 docs(reports): S3-11a
- simora f112250 feat(spikes): cellular spike, modem model checked with the quectel driver (S3-11b)
- verino-drivers ef8436e feat(quectel): Quectel EG91xN/EC200U LTE driver over AT

## 2026-12-05 16:39 · S3-11: EG91xN TCP/IP note applied

Plan: S3-11  
Note: EG91xN TCP/IP note V1.5 from the maintainer confirms the socket frames; prompt without space, formatcfg, result texts per family; driver handles SEND ERROR  
Checks: pytest; native test_quectel 6/6; spikes/cellular/check.sh PASS both engines  
Commits:
- simora 3b261df docs(reports): S3-11b
- simora cc27657 fix(services): modem sockets per the EG91xN TCP/IP note V1.5
- verino-drivers 618e64f fix(quectel): SEND ERROR is a failed send; sources per family

## 2026-12-05 17:21 · S3-11c: modem MQTT

Plan: S3-11  
Note: QMT* commands per both MQTT notes; broker accepts MQTT 3.1 and UNSUBSCRIBE; quectel 0.2.0 MQTT API; cellular MQTT pair on ESP32 and BlackPill, twin without resubscribe fails at step 10  
Checks: pytest; native test_quectel 8/8; spikes/cellular/check.sh 4 pairs PASS  
Commits:
- simora eaf487b docs(reports): S3-11 EG91xN note
- simora 3755736 feat(services): MQTT commands in the Quectel modem model (S3-11c)
- simora 5dea801 docs(modem): MQTT sources, modelled commands and gaps (S3-11c)
- verino-drivers f176cee feat(quectel): MQTT client API (0.2.0)

## 2026-12-05 17:36 · S3-11d: modem in the workbench, lte-telemetry task

Plan: S3-11  
Note: modem from the app's Quectel object, UART_MODEM pins, LTE box, modem_set tool, lte-telemetry eval (selftest 2/2); S3-11 complete  
Checks: pytest 464; selftest lte-telemetry 2/2  
Commits:
- simora 5459315 docs(reports): S3-11c
- simora 3417145 feat(app): LTE modem in the workbench and the lte-telemetry eval task (S3-11d)

## 2026-12-05 17:46 · Round 23: lte-telemetry

Plan: S3  
Note: Sonnet 11/11, Haiku 11/11 (after moving modem_used after the first message); Haiku skips QIDEACT, open question for hardware  
Checks: subeval grade both; selftest 2/2  
Commits:
- simora 3417145 feat(app): LTE modem in the workbench and the lte-telemetry eval task (S3-11d)
- simora 66d81ee docs(reports): S3-11d
- simora 7025e4c docs(evals): round 23, lte-telemetry; run modem_used after the first message

## 2026-12-05 20:34 · S3-11e: dropped connections, lte-silent task

Plan: S3-11  
Note: drop_flows in the modem model (silent dead connections per the notes' timeouts); quectel 0.3.0; eval task lte-silent selftest 2/2  
Checks: pytest 467; native test_quectel 9/9; selftest lte-silent 2/2, lte-telemetry 2/2  
Commits:
- simora 7025e4c docs(evals): round 23, lte-telemetry; run modem_used after the first message
- simora cdfea8c docs(reports): round 23
- simora 2e385ef feat(services): dropped connections in the modem model; lte-silent task (S3-11e)
- verino-drivers f6bc6bd feat(quectel): mqtt_config and mqtt_close; QoS 1 waits past resend notices (0.3.0)

## 2026-12-05 20:48 · Rounds 24-25: lte-silent

Plan: S3  
Note: r24 not counted (driver header hint); r25 Sonnet 8/8, Haiku 8/8; both QoS 1 from the first build  
Checks: subeval grade both rounds  
Commits:
- simora 716d18f docs(reports): S3-11e
- simora 93d12d9 fix(evals): lte-silent hides modem_set.drop_flows; board info does not name it
- simora 3fc2a4c fix(app): modem_set's error does not name drop_flows
- simora 3a80301 docs(evals): rounds 24 and 25, lte-silent
- verino-drivers e3f6937 docs(quectel): API comments describe behaviour, not field failures

## 2026-12-05 21:43 · S3-12a: modem TLS

Plan: S3-12  
Note: SSL sockets and MQTT over TLS from the EC200U SSL note; certificates by path; quectel 0.4.0; TLS spike pair on BlackPill  
Checks: pytest; native test_quectel 10/10; TLS pair pass/fail as expected  
Commits:
- simora 3a80301 docs(evals): rounds 24 and 25, lte-silent
- simora 5200f1c docs(reports): rounds 24-25
- simora 55f19a7 feat(services): TLS in the modem model, SSL sockets and MQTT over TLS (S3-12a)
- verino-drivers e28590f feat(quectel): TLS sockets and MQTT over TLS (0.4.0)

## 2026-12-06 21:15 · Status handoff and LTE browser check

Plan: S3-05  
Note: Simora STATUS.md rewritten (S3-11 done, S3-12 open), Verino handoff; checks/web_page.py lte case, mutation checked  
Checks: web_page.py 4/4; design_check ok=60 fail=1 (known D-012)  
Commits:
- simora d2ef4ef docs(reports): S3-12a
- simora 6b76db1 test(spikes): cellular firmware runs against both Quectel families
- simora b7b7745 docs(status): S3-11 done, S3-12 open; move the 12-02..05 notes to the history
- simora da605fb test(web): the LTE box in the browser check (S3-05)
- verino 02aa965 docs(status): handoff 2026-12-06
- verino 93a3f83 docs(status): keep the handoff under 80 lines

