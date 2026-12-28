# The first ten minutes

You have firmware. At the end of this page it runs on a simulated board with a part on its pins, one check is green, and its twin is red.
You need Linux, and for a PlatformIO project `pio` on the path. Your source files are not changed.

## 1. Set up, once

```
pip install simora-0.0.1-py3-none-any.whl            # in a Python environment of its own (3.10 or newer)
simora setup --qemu <folder with the QEMU archive>   # Renode from its own releases; QEMU for the ESP32, S3 and C3, ready-made
```

`simora doctor` shows what is there, what is missing and the command that brings it. For the ESP32-C5 and C6, Wi-Fi and BLE add `--esp-emu`: Espressif's own program,
from Espressif's release page. Everything goes to `~/.cache/simora`; nothing needs `sudo` or a compiler.

From a checkout of this repository instead: `bash scripts/setup.sh engines` (builds QEMU the first time), then `. scripts/env.sh` in every new terminal.
The wheel and the QEMU archive are not published yet: `scripts/wheel.sh` and `scripts/qemu-pack.sh` make them.

## 2. From your project to a first run

```
cd your-project
simora init
```

It builds a PlatformIO project itself (ESP-IDF and CubeMX: build first; only an ELF file: `simora init app.elf --board STM32F411CE`), runs the firmware for a moment
and writes `sim/scenario.yaml` and its twin `sim/scenario-fail.yaml`. It prints what the firmware said and which pins and buses it set up. More: [init.md](init.md).

## 3. Put your parts on the board

Open `sim/scenario.yaml` and add what hangs on your board. The bus is the one that `init` wrote into the file's comment (`i2c0`, `i2c1`); the
address and the pins are those that your source uses. No bus in the comment: the firmware set none up in its first seconds, or drives the wires itself (the row on software SPI).

```yaml
board:
  # ... what init wrote stays
  parts:
    - {name: air, model: bme280, bus: i2c0, address: 0x76, set: {temperature_c: 23.5}}
```

| Part | How it is written |
| --- | --- |
| on I2C | `{name: air, model: bme280, bus: i2c0, address: 0x76}` |
| on SPI | `{name: mem, model: w25q32, bus: spi2, cs: GPIO10}`; a display also `dc: GPIO3` |
| on SPI pins that the firmware drives by hand ("software SPI") | `{name: oven, model: max31855, bus: spi, cs: GPIO4, pins: {sck: GPIO5, miso: GPIO3}}` |
| on one pin | `{name: room, model: dht22, bus: pin, pin: GPIO4}` |
| on two pins | `{name: far, model: hcsr04, bus: pin, pins: {trig: GPIO4, echo: GPIO5}}` |
| button, switch, any level | no part: `drive: {GPIO9: 0}` in a step |
| potentiometer, any voltage | no part: `analog: {GPIO3: 1.65}` in a step, in volts |
| LED, relay | no part: expect the pin's level |

`simora models bme280` shows a model: the line to paste, its addresses and the inputs that `set` takes. [models.md](models.md) lists them all.
A wrong name is answered with the nearest.

## 4. Say what should happen

`steps` run in order. Times are the board's own, not your computer's. One pattern is looked for in one line. Each step looks at the lines after the one that the
step before it found; after a `set`, `drive` or `at`, only at lines from then on.

```yaml
steps:
  - expect: {uart: 'Temperature = 23\.5', within: 3s}       # a line on the console holds this regular expression
  - set: {air: {temperature_c: 30}}                         # change what the sensor feels
  - expect: {uart: 'Temperature = 30', within: 3s}
  - drive: {GPIO9: 0}                                       # press a button that pulls to ground
  - at: 5s                                                  # not before the board's fifth second
    drive: {GPIO9: 1}
  - expect: {pin: {name: GPIO5, level: 1}, within: 200ms}   # the LED is on
```

```
simora check sim/scenario.yaml     # is it written right
simora run sim/scenario.yaml       # run it: ends with pass or fail, and why
```

`within` is how long to wait: two of the firmware's reading periods after a `set`, since a sensor may still hand out what it measured before. `timeout` at the top ends
the whole run. A failed step says what came instead, and whether the firmware ever talked to the part. The rest is in `sim/.simora/scenario/`: `uart.log` is the console,
`trace.log` every transfer with the parts, `report.json` is for programs.

`expect` also takes `pwm: {pin: GPIO5, duty: [48, 52]}`, `i2c: {device: air, write: [0xE0, 0xB6]}`, `display:`, `http:`, `mqtt:` and more; `check` names what a key can hold.
`absent: true` beside `uart` says that the line must not come.

## 5. Make its twin fail

A check that cannot fail proves nothing. When your scenario passes, copy it over `sim/scenario-fail.yaml` (the twin that `init` wrote was for its first line only) and
break one real thing, leaving the steps as they are: the part has another address or hangs on another pin, the sensor feels another temperature, the button is never
pressed. Run it: it must fail, at the step that you meant and for the reason that you meant.

## 6. Next

- The same project live in the browser, with parts to click: `simora app --project your-project`
- Unplug every I2C and SPI part and cut the power, by itself: `simora stress sim/scenario.yaml` ([stress.md](stress.md))
- In CI: `run` returns 0 for pass and 1 for fail; `--junit FILE` writes the steps as test cases.
- What the simulators cannot do: [limits.md](limits.md). Nothing has been compared with real hardware yet.
