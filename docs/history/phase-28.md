# Phase 28 — How long the battery lasts

| Step | State | Commit |
| --- | --- | --- |
| [01-time-asleep](../steps/phase-28/01-time-asleep.md) | done | 3c439bf |
| [02-current-and-battery](../steps/phase-28/02-current-and-battery.md) | done | 642b6de |
| [03-battery-in-the-workbench](../steps/phase-28/03-battery-in-the-workbench.md) | done | 495ac91 |
| [04-gate](../steps/phase-28/04-gate.md) | done | 924a106 |

Gate: full run 51978741337 on 4b45381: 860 of 861 pairs, 539 part tasks, 337 features (23 refused), 1804 pin checks, 20 stress runs. What was red is in the note of 04.

## Handoff notes

### phase-28/04 — done (924a106)
- Full run 51978741337 on 4b45381: 860 of 861 pairs, 539 part tasks, 337 features, 1804 pin checks, the page with its battery cases; two jobs red.
- battery_logger under stress: the check watched 4 s, the app prints every 5 s. `Stress.rhythm()` makes the window longer by itself (two rounds, at most 20 s), and the
  example now says when its sensor does not answer. Passes on the BlackPill and the ESP32-C3 now.
- vibration/esp32s3: failed once in the full run, cause not known; it passed in three runs on Actions afterwards, and here, also with six copies at once.
  A `uart` step that fails now quotes the line that came nearest (`nearest` in simora/runexpect.py).
- Found: a sleeping ESP32-C3 runs three times slower than real time → step 29/04.
- Run: `python3 checks/example_stress.py --examples battery_logger --boards blackpill,esp32c3`
- Decision: T-046, phase 29.

### phase-28/03 — done (495ac91)
- simora/livebattery.py: every live session sends `battery` once a device second (simora/battery.py from 2 s on; `{"t": "battery"}` starts the average again). Page: tab
  "Battery" (js/battery.js) with the average, the life for a capacity, the shares, and a word when the chip waits awake. Boards without numbers say why.
- Assistant and MCP action `battery` (`Bench.tool_battery(seconds, mah)`); evaluation checks `battery: {max_ma}` and `screen: {model}, is: true`; tasks battery-half and battery-left-on.
- Example battery_logger (19 boards): measures every 5 s, sleeps, a button wakes it. ESP32-C3 and Nucleo L476RG: page case and its twin (it waits awake) pass; ten boards by example_try.
- Next step will use: the full Actions run (it has the two page cases and the example on all its boards now).
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium battery_c3 battery_l476`
- Open: Verino's SSD1306 driver has no on/off; the example writes the command itself.

### phase-28/02 — done (642b6de)
- simora/battery.py `Battery.report(...)` → report `battery`: `average_ma`, `days`, `shares` (largest first), `not_known`, `source`. Scenario key
  `battery: {mah: 2400, days: 200, average_ma: {min, max}, from: 1s, mhz: 80}`; a failure names what costs most. An estimate from data sheets, never a measurement.
- simora/chipdata/currents.yaml: 14 chips, table and page beside each number. Parts: `current:` in models/*.yaml and `draws()` in ten models; `RegisterDevice.now` adds up what they draw.
- spikes/battery: four rhythms within 5 % of the formula; twins: no sleep, no deep sleep, sensor in normal mode, display left on.
- Next step will use: `Battery(want, board, since)`, `.attach(models)`, `.slice(...)` after each slice, `.report(...)` at any time.
- Run: `bash scripts/scenarios.sh battery`
- Open: parts without a number (AHT20, SCD4x, TFTs, W5500, ...) say "not known".

### phase-28/01 — done (3c439bf)
- simora/powertime.py `PowerTime.summary(engine, vt)`: seconds of `run`, `idle`, `light`, `deep` (and `radio` on QEMU with a network), in the report as `power_time`; scenario key
  `power_time: {light: {min: 24, max: 26}}` in percent of the run. Survives a power cut and a snapshot. esp-emulator does not tell it: refused by the check.
- Engines: `power_time()` in renode.py (PowerTime.cs: STOP and STANDBY from the core, running from executed instructions) and qemu.py (patch 0028).
- spikes/power-time: a known rhythm on nine boards, each state within 1.3 percentage points of its formula on the STM32s and nRF52840; on the ESP32s the start takes up to 0.4 s more.
- Next step will use: `report["power_time"]`; the states' currents per chip belong in a table with data sheet pages.
- Run: `bash scripts/scenarios.sh power-time`
