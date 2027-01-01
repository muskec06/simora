# Live session protocol (version 1)

A live session runs a firmware on a simulated board in real time and streams what changes; the client
(the web renderer, S3-04) draws it and sends the user's inputs back. Implementation: `simora/live.py`
(session), `simora/serve.py` (WebSocket server). Status: first slice of S3-02.

## Running

```bash
python -m simora live <session.yaml> --seconds 5 --set 3:sht.temperature_c=30   # headless, records
python -m simora serve <session.yaml> --port 8765 --watch GPIO2,PA5              # one session per connection
```

`serve` also answers a plain HTTP GET of `/` with the live board page (`simora/web/index.html` with its parts in `simora/web/page/`, joined by the server), which
connects back on the same port: open http://127.0.0.1:8765/. The same page replays a `session.jsonl`
(open or drop the file, or `?replay=<url>`).

A session file is a scenario with `live: true` and no `steps` (example:
`spikes/i2c-env/sim/session-blackpill.yaml`). The server listens on 127.0.0.1 only; the firmware and parts
come from the file on the server, never from the client. `serve` needs the `websockets` package (BSD).

## Timing

Virtual time advances in slices of `slice_s` (0.05 s), paced to the wall clock: the engine runs a slice as
fast as it can, then waits (S3-01: cheaper than a free-running engine). After each slice the server sends
the slice's changes, then a `tick`. An input waits at most one slice. `vt` is virtual seconds since reset.
`lag_s` in `tick` is how far the engine has fallen behind the wall clock so far (0 when it keeps up).

## Server to client

One JSON object per WebSocket text frame (and per line of `session.jsonl`).

| `t` | Fields | When |
|---|---|---|
| `hello` | `protocol`, `engine`, `board`, `platform`, `vdd` (the board's I/O supply in volts, board key `vdd`, default 3.3), `supply` (the lowest and highest volts that the message `supply` takes; only where the supply is modelled), `usb` ("plugged"; only when the console is the chip's USB serial unit), `slice_s`, `watch` (pins streamed), `parts`: `name`, `model`, `bus`, `inputs` (name: `unit`, `range`), `values` (the inputs now), `fidelity`; `gpio_parts`: `name`, `type`, `pin`, `dir` (out, in, analog), `input`, `params`; `services` (names: `mqtt`, `http`, `ble`, `can`, `modbus`, `gps`, ...), `served` (device ports reachable with `http`), `modbus_devices` (slave names, sessions with `services.modbus`) | first |
| `uart` | `vt`, `line` | each line the firmware printed |
| `pin` | `vt` (to the microsecond), `pin`, `level` | each edge of a watched pin, when a slice has 8 edges or fewer on it |
| `pwm` | `vt`, `pin`, `duty_pct`, `hz`, `level` | a PWM output changed: from the LEDC model directly (QEMU, `pwm_summary`, on in live sessions), or from the edges when a slice has more than 8 |
| `ws2812` | `vt`, `pin`, `leds` (`#rrggbb` per LED, as the strip shows them) | a watched pin carried a WS2812 frame that differs from the last one sent (instead of `pin`/`pwm`) |
| `dac` | `vt`, `pin`, `mv` | a DAC output changed: its last value in the slice |
| `display` | `vt`, `part`, `width`, `height`, `on`, `rows` | a display's pixels changed: rows of bits, MSB first, each row padded to whole bytes, base64 |
| `hibernated` | `vt`, `save_s` | the session was paused for the server's `hibernate_s`: its Renode engine went to disk (Save) and ended; nothing runs until `resume` |
| `woken` | `vt`, `load_s` | `resume` after `hibernated`: a new engine loaded the snapshot; the session goes on from the same virtual time |
| `mqtt` | `vt`, `client` (the device's client id, or `user`), `topic`, `payload`, `retain` | a message published on the session's broker (sessions with an Ethernet part or `network: user`) |
| `ble` | `vt`, `kind` (`advertising` with `name`, `connected` with `phone`, `refused` with `reason`, `ready`, `notify` with `char` and `data`, `disconnected`; `user_connect`, `user_write` with `data`, `user_disconnect` for the page's own actions) | what Simora's BLE controller model saw (sessions with `services.ble`) |
| `http` | `vt`, `kind` (`route`: an answer the page set; `served`: a request the device made to the stub, with `method`, `path`, `status`, `body`; `request`: `method`, `path`, `body`; `reply`: also `status` and the reply `body`), `port` | a request from the page to the server on the device and its answer (sessions with `board.serve`) |
| `note` | `vt`, `text` | what the firmware does that a part does not take: (also `chip setup: ...`, what the app left out or took from a bus, e.g. \"i2c0: no pin carries SCL\") an SPI clock mode or rate outside its data sheet, or that a flash sector is worn out within a year at this pace of erases; once each |
| `lora` | `vt`, `dir` (`rx`: the device sent it, `tx`: to the device, `note`: a command that could not be done, in `text`), `data`, `hex`, `air_ms`, `sf`, `bw_khz`, `frequency_hz`, `lost` (why nobody received it) | a LoRa packet (SX1262) |
| `can` | `vt`, `dir` (`rx`: the device sent it, `tx`: to the device, from a scenario reply or the page), `id`, `ext`, `rtr`, `data` | each frame on the bus (sessions with `services.can`) |
| `modbus` | `vt`, `device`, `kind` (`read` with `table`, `addr`, `count`; `write` also with `values`; `exception` with `fc`, `code`, `addr`; `crc` with `frame`; `user_set` with `table`, `addr`, `values` for the page's own changes) | each request the device's Modbus master made to a simulated slave (sessions with `services.modbus`) |
| `gps` | `vt`, `kind` (`tx`: an NMEA sentence to the device, `rx`: a line the device sent, `text`; `user_move` with `lat`, `lon`, ...) | the GPS receiver's traffic (sessions with `services.gps`) |
| `capture` | `vt`, `t0`, `t1` (the window), `pins`, `start` (each pin's level at `t0`, `null` if never seen), `edges` (pin: `[[t, level], ...]` to the nanosecond), `truncated` (more than 50 000 edges on a pin), optionally `summarized` (pins whose PWM a model reports as duty and period, so without edges: QEMU LEDC), `vdd`, and for the oscilloscope `analog` and `dac` (pin: `[[t, volts], ...]` steps, the first one the value at `t0`; any pin with an ADC input or DAC output in the window) | a `capture` request's window has passed: every edge of those pins in it, not coalesced |
| `input`, `drive`, `analog`, `supply`, `usb`, `timing` | `vt` and what was applied; `signal` (short text) when it follows one, the value is then its mean | an input from the client took effect |
| `keep` | `key` (`env.temperature_c`, `knob`; `mux.*`: all that begin so), `input`: the client's message (`set`, `part` or `signal`) or `null` | workbench only: what a saved project keeps of this input from now on; a button, a key, a turn or a touch is not kept (simora/keptinputs.py) |
| `probe` | `vt`, `pin`, `on` | a voltmeter probe was put on or taken off a pin |
| `meter` | `vt`, `pin`, `kind` (`adc`: a voltage put on an ADC input; `dac`; `pwm`; `digital`; `null`: nothing known about the pin yet), `v` (the value at the slice's end; not for `pwm`), `mean_v`, `rms_v`, `min_v`, `max_v` over the slice, for `pwm` also `hz` and `duty_pct` (whole periods only) | after a slice, for each probed pin whose reading changed (mV, 0.1 %, 0.1 Hz); from the engine's records, `simora/probe.py` |
| `part` | `vt`, `name`, `state` (`on`, `brightness_pct`, `hz`, `angle`, `pulse_us`) | a gpio part's state changed (led, relay, buzzer, servo; `simora/gpioparts.py`) |
| `part_input` | `vt`, `name`, `value`, and `drive` (level) or `analog` (volts) | a user action on a gpio part took effect |
| `update` | `vt`, `state`: `offered` (`version`, `path`, `kb`, `interrupt`), `interrupted` (`how`), `runs` (`version`, `partition`, `after`: `start` or `no restart`, `went_back`, `kept`), `kept` (`version`) | an update over the air (simora/liveupdate.py): what the bootloader started and what the flash says, never the app's own words; version 0: an image this session did not build. `hello` has `updates: true` when the app can take one |
| `power` | `vt` | the board was switched off and on: outputs, displays and RAM start again |
| `stress` | `vt`, `state`: `running` with `what`, or `done` with `result` (`pass`, `warning`, `fail`, `error`), `trials`, `findings` (docs/stress.md) | the robustness check goes on or is finished |
| `memory` | `vt`, `stacks` (`stack`, `left`, `size`, `used`; least left first), `heap` (`in_use`, `most`, `lost_per_hour`, `over_s`) | about once a device second when something changed: bytes of each stack that were never used since power-up, and the heap (simora/livememory.py; QEMU and Renode). A `note` says once when a stack has less than 256 bytes left, when it ran over, and when the heap keeps growing |
| `coverage` | `vt`, `functions`, `percent`, `ran`, `never`, `not_linked` (names), `lines` (file → `ran`, `never`, `unsure`: line numbers), `lines_percent`, `lines_exact`; `ended` (version) once an update runs | about once a device second when something changed: what of the app has run since the session started (simora/livecoverage.py; QEMU and Renode). |
| `battery` | `vt`, `from_s`, `average_ma`, `shares` (`what`, `ma`, `percent`), `not_known`, `chip`, `chip_mhz`, `source`; or `unknown` with the reason | once a device second: the average current since `from_s`, estimated from data sheets (simora/battery.py) |
| `paused`, `resumed` | `vt` | the session stopped or started advancing (virtual time stands still while paused) |
| `error` | `error`, optionally `vt` and `input` | a bad client message or input; the session goes on |
| `tick` | `vt`, `lag_s` | after every slice |
| `end` | `vt`, `reason` (`stopped`, `time`, `error`, `busy`: no free session, sent alone), `wall_s`, `engine_cpu_s`, `lag_max_s`, optionally `error` | last |

## Client to server

| `t` | Fields | Effect |
|---|---|---|
| `set` | `part`, `input`, `value` | a sensor model input (within the model's `range`) |
| `fault` | `part`, `mode` (`unplugged`, `noisy`, `stuck`, `stretching`, `none`) | an I2C or SPI part that fails, or works again (simora/faults.py); answered by an event `fault` |
| `drive` | `pin`, `level` (0 or 1) | drives a board pin (a button) |
| `analog` | `pin`, `volts` | puts a voltage on an ADC pin |
| `supply` | `volts` (within `hello.supply`) | the chip's supply from now on, on a board that models it; answered by an event `supply` |
| `usb` | `state`: `plugged`, `closed` or `unplugged` | what is on the cable of the USB console: a terminal with the port open, a computer without one, a charger |
| `timing` | `mode`: `warn` or `strict` | a part that is used before it is ready goes on and a `note` tells it, or refuses as on a board |
| `signal` | `part` and `input`, or `part` (a pot, LDR or NTC: volts at its pin), or `pin` (volts); `signal`: as in a scenario (`sine`, `offset`, `noise`, ...), a recording as text: `csv` with `rate_hz` | the input follows the signal until it is set again; refused with a sentence when it leaves the input's range |
| `part` | `name`, `value` | acts on a gpio part: button or pir 1/0, pot position 0..1, ldr lux |
| `mqtt` | `topic`, `payload` | publishes on the session's broker as another client (the device gets it if subscribed) |
| `ble` | `action` (`connect`, `disconnect`, `write`), `data` for write | the page as the phone: connects to the advertising device, writes to the Nordic UART Service RX characteristic |
| `http` | `method` (GET, POST, PUT, DELETE), `path`, `body` | sends an HTTP/1.0 request to the device's server port (QEMU hostfwd or the W5500 model); no answer within 10 s wall time is an `error` |
| `http_route` | `method`, `path`, `status`, `body` | sets what the session's HTTP stub (10.0.2.100:80) answers; it replaces an earlier answer for the same method and path |
| `build_run` | workbench only: `board`, `files`, `parts`, `watch`, `inputs` (optional: kept messages, as `keep` gave them), `exact` (optional: the app's own files with -O0, so that `coverage` knows every line) | builds and starts a session; the inputs are there before the firmware runs. One that a part does not take is an `error`, the rest goes on |
| `project_pack`, `project_open` | workbench only: `board`, `files`, `parts`, `inputs`; `data` (the zip, base64) | answered by `project_zip` (`name`, `data`) and `project` (with `opened`); simora/projectzip.py |
| `offer_update` | workbench only: `files`, `parts` (as `build_run`), `path` (default `/fw.bin`), `interrupt` (`none`, `power`, `server`, `damaged`) | builds the files while the session goes on (`build` messages with `update: true`) and lets the HTTP stub answer GET `path` with the image; the first download breaks in the middle as `interrupt` says; answered by `update` messages |
| `can` | `frame`: `id`, `data` (0..8 bytes), `ext` (29-bit id), `rtr` | the page as another CAN node: one frame onto the bus; an id out of range or a controller not yet on the bus is an `error` |
| `modbus` | `device`, `table` (`coils`, `discrete`, `holding`, `input`), `start`, `values` | changes a simulated slave's registers or bits (what a meter measures) |
| `gps` | `lat`, `lon`, `alt`, `sats` (any of them) | moves the simulated GPS receiver; the next fix carries it |
| `probe` | `pin`, `on` (default true) | voltmeter on a pin (S3-09a): `meter` messages after every slice whose reading changed; at most 4 pins; `on: false` removes it |
| `capture` | `seconds` (0.001 to 2), optionally `pins` (default: every watched pin) | logic analyzer: collects every edge of the pins for that much virtual time, then sends one `capture`; one at a time; only watched pins (`--watch`) |
| `power` | | switches the board off and on: flash, EEPROM and what the user holds or set stay |
| `stress` | optionally `window` (2 to 20 device seconds) | runs the robustness check of docs/stress.md in this session, as fast as the computer can |
| `battery` | | the average current starts again from now |
| `pause` | | stops advancing; the engine waits between slices (measured: 0.13 core for a paused Renode BlackPill) |
| `resume` | | advances again, real-time pacing restarts from here (no catching up) |
| `stop` | | ends the session |

## Limits (server)

`--max-sessions` (default 4) sessions at once, more connections get `end` with reason `busy`;
`--max-minutes` (30) of wall time per session and `--paused-minutes` (5) paused, then the session ends with
an `error` "session time limit reached".

## Not yet

Authentication (the server is
local only). The warm Renode process also holds the last board's machine (BlackPill i2c-env: first output 3.8 s
without the pool, 2.0 s with a warm process, 0.9 to 1.1 s with its platform preloaded). QEMU sessions need no pool and no hibernation: an ESP32-C3
session holds 40 MB and shows its first app line 0.24 s after the start.
