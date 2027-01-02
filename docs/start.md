# The first ten minutes

You have firmware. At the end of this page it runs on a simulated board with a part on its pins, one check is green, and its twin is red.
You need Linux (or Windows with WSL2, see the end), and for a PlatformIO project PlatformIO (installed below). Your source files are not changed.

## 1. Set up, once

```
python3 -m venv ~/simora && . ~/simora/bin/activate   # an environment of its own, Python 3.10 or newer; the second half again in every new terminal
pip install <folder of the wheel>/simora-0.17.0-py3-none-any.whl platformio   # without platformio if you bring an ELF file
simora setup --qemu <folder with the QEMU archive>   # Renode from its own releases; QEMU for the ESP32, S3 and C3, ready-made
```

`simora doctor` shows what is there, what is missing and the command that brings it; "no" is fine for what your chip does not need. For the ESP32-C5 and C6, Wi-Fi and BLE add `--esp-emu`: Espressif's own program,
from Espressif's release page. Every page that this one or a message names: `simora docs limits`, `simora docs init` ... Everything goes to `~/.cache/simora`; nothing needs `sudo` or a compiler.

From a checkout of this repository instead: `bash scripts/setup.sh engines` (builds QEMU the first time), then `. scripts/env.sh` in every new terminal.
The wheel and the QEMU archive are not published yet: `scripts/wheel.sh` and `scripts/qemu-pack.sh` make them.

## 2. From your project to a first run

```
cd your-project
simora init
```

It builds a PlatformIO project itself, whatever its framework (a project of `idf.py` or CubeMX: build it first; only an ELF file: `simora init app.elf --board STM32F411CE`), runs the firmware for a moment
and writes `sim/scenario.yaml` and its twin `sim/scenario-fail.yaml`. It prints what the firmware said and which pins and buses it set up. More: [init.md](init.md).

## 3. Put your parts on the board

Open `sim/scenario.yaml` and add what hangs on your board. The bus is the one that `init` wrote into the file's comment (`i2c0`, `i2c1`); the
address and the pins are those that your source uses. No address in your source (`bme.begin()`)? Then it is the library's own default: 0x77 for
Adafruit's BME280. A wrong one is no harm: the failed run names the other. No bus in the comment: the firmware set none up in its first seconds, or drives the wires itself (the row on software SPI).

```yaml
board:
  # ... what init wrote stays
  parts:
    - {name: air, model: bme280, bus: i2c0, address: 0x76, set: {temperature_c: 23.5}}
```

| Part | How it is written |
| --- | --- |
| on I2C | `{name: air, model: bme280, bus: i2c0, address: 0x76}` |
| on I2C pins that the firmware drives by hand ("software I2C") | `{name: air, model: bme280, bus: i2c, address: 0x76, pins: {sda: GPIO6, scl: GPIO7}}` |
| on SPI | `{name: mem, model: w25q32, bus: spi2, cs: GPIO10}`; a display also `dc: GPIO3` |
| on SPI pins that the firmware drives by hand ("software SPI") | `{name: oven, model: max31855, bus: spi, cs: GPIO4, pins: {sck: GPIO5, miso: GPIO3}, set: {thermocouple_c: 180}}` |
| on one pin | `{name: room, model: dht22, bus: pin, pin: GPIO4}` |
| on two pins | `{name: far, model: hcsr04, bus: pin, pins: {trig: GPIO4, echo: GPIO5}}` |
| button, switch, any level | no part: `drive: {GPIO9: 0}` in a step |
| potentiometer, any voltage | no part: `analog: {GPIO3: 1.65}` in a step, in volts |
| LED, relay | no part: expect the pin's level |

`simora models bme280` shows a model: the line to paste, its addresses, and the inputs that `set` takes, with the value each has when you do not set it.
`set` stands on the part (from the start) or in a step (from then on). [models.md](models.md) lists them all.
A wrong name is answered with names like it.

Your part is not in the list? A relative with the same registers can stand in. What your firmware reads as the part's identity (WHO_AM_I; `simora models <name>` shows it) is then
the relative's, and a firmware that insists on its own will refuse it. Without a relative: leave the part out and check what your firmware does without it.

## 4. Say what should happen

`steps` run in order. Times are the board's own, not your computer's. One pattern is looked for in one line. Each step looks at the lines after the one that the
step before it found; after a `set`, `drive` or `at`, only at lines from then on.

```yaml
steps:
  - expect: {uart: 'Temperature = 23\.5', within: 3s}       # a line on the console holds this regular expression
  - set: {air: {temperature_c: 30}}                         # change what the sensor feels
  - expect: {uart: 'Temperature = 30', within: 3s}
  - drive: {GPIO9: 0}                                       # press a button that pulls to ground
  - after: 200ms                                            # so long after the step before; `at: 5s` would be the board's fifth second
    drive: {GPIO9: 1}
  - expect: {pin: {name: GPIO5, level: 1}, within: 200ms}   # the LED is on
```

```
simora check sim/scenario.yaml     # is it written right
simora run sim/scenario.yaml       # run it: ends with pass or fail, and why
```

Leave room in `within`: one more line in the boot log must not fail a right firmware. `simora check` names the waits that the last run met in the last fifth of their window, and
`simora run --late 200ms` powers the board up later than the scenario starts, which a scenario with enough room still passes. An input at a fixed time (`at`) does not wait for a slower start; `after` does. Shares of a run (`power_time`, `battery`) are not judged with `--late`.

`within` is how long to wait: two of the firmware's reading periods after a `set`, since a sensor may still hand out what it measured before; the very first reading needs the same. The time runs from the step before: from the change itself when that step found one of a pin or a line
of the console (to 1 ms on the C5 and C6), else from the end of the slice of 100 ms in which it was found. `timeout` at the top ends
the whole run. A failed step says what came instead, and whether the firmware ever talked to the part. The rest is in `sim/.simora/scenario/`: `uart.log` is the console,
`trace.log` every transfer with the parts, `report.json` is for programs.

`expect` also takes `pwm: {pin: GPIO5, duty: [48, 52]}`, `i2c: {device: air, write: [0xE0, 0xB6]}`, `display:`, `http:`, `mqtt:` and more; `check` names what a key can hold.
`absent: true` beside `uart` says that the line must not come.

## 5. Make its twin fail

A check that cannot fail proves nothing. When your scenario passes, copy it over `sim/scenario-fail.yaml` (the twin that `init` wrote was for its first line only) and
break one real thing, leaving the steps as they are: the part has another address or hangs on another pin, the sensor feels another temperature, the button is never
pressed. Change the comment at its top too. For example `address: 0x76` in place of `0x77`, and the run says:

```
FAIL  2 uart /Temperature = 31\.5/ within 3s
hint: ... nothing was sent to air at 0x76: does the firmware use another address (the part can also have 0x77) or another bus?
{"result": "fail", ...}
```

Run it: it must fail, at the step that you meant and for the reason that you meant.

## 6. Next

- The same project live in the browser, with parts to click: `simora app --project your-project`
- Unplug every I2C and SPI part and cut the power, by itself: `simora stress sim/scenario.yaml` ([stress.md](stress.md))
- In CI: `run` returns 0 for pass and 1 for fail; `--junit FILE` writes the steps as test cases.
- What the simulators cannot do: [limits.md](limits.md). Nothing has been compared with real hardware yet.

## Which computers

| Computer | What was run there |
| --- | --- |
| Linux x86-64 and arm64: Ubuntu 22.04 and 24.04, Debian 12, Fedora 42 | this page's steps 1 and 2 in empty containers, a BlackPill and an ESP32-C3 project, both with their twins |
| Windows 2025 with WSL2, Ubuntu 24.04 in it | the same. In a terminal: `wsl --install`, then everything inside it. The live page (`simora app`) opens from Windows at the address that it prints |
| Mac with an Apple chip | macOS 15: the same. Not there: the simulated Wi-Fi (`--esp-emu` with `network: user`), which needs Linux |
| Windows without WSL2, Mac with an Intel chip | not possible |

Disk: Simora and its simulators 0.3 GB; PlatformIO's compilers 2 GB for STM32, 8 GB with the ESP32 family.
