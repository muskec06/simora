# The first ten minutes

You have firmware. At the end of this page it runs on a simulated board with a part on its pins, one check is green, and its twin is red.
You need Linux, and for a PlatformIO project `pio` on the path. Your source files are not changed.

## 1. Set up, once

```
cd simora
bash scripts/setup.sh engines      # Python packages and the simulators; the first time it builds QEMU
. scripts/env.sh                   # in every new terminal
```

## 2. From your project to a first run

```
cd your-project
python -m simora init
```

It builds a PlatformIO project itself (ESP-IDF and CubeMX: build first; only an ELF file: `simora init app.elf --board STM32F411CE`), runs the firmware for a moment
and writes `sim/scenario.yaml` and its twin `sim/scenario-fail.yaml`. It prints what the firmware said and which pins and buses it set up. More: [init.md](init.md).

## 3. Put your parts on the board

Open `sim/scenario.yaml` and add what hangs on your board, with the bus and pins that `init` printed:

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
| on one pin | `{name: room, model: dht22, bus: pin, pin: GPIO4}` |
| on two pins | `{name: far, model: hcsr04, bus: pin, pins: {trig: GPIO4, echo: GPIO5}}` |
| button, switch, any level | no part: `drive: {GPIO9: 0}` in a step |
| potentiometer, any voltage | no part: `analog: {GPIO3: 1.65}` in a step, in volts |
| LED, relay | no part: expect the pin's level |

`python -m simora models` lists every model; `python -m simora models bme280` shows one, with the inputs that `set` takes.

## 4. Say what should happen

`steps` run in order. Times are the board's own, not your computer's.

```yaml
steps:
  - expect: {uart: 'Temperature = 23\.5', within: 3s}       # a line on the console, a regular expression
  - set: {air: {temperature_c: 30}}                         # change what the sensor feels
  - expect: {uart: 'Temperature = 30', within: 3s}          # only lines from now on count
  - drive: {GPIO9: 0}                                       # press a button that pulls to ground
  - at: 5s                                                  # not before the board's fifth second
    drive: {GPIO9: 1}
  - expect: {pin: {name: GPIO5, level: 1}, within: 200ms}   # the LED is on
```

```
python -m simora check sim/scenario.yaml     # is it written right
python -m simora run sim/scenario.yaml       # run it: ends with pass or fail, and why
```

`within` is how long to wait. `timeout` at the top ends the whole run. A failed step says what came instead; everything else is in `sim/.simora/scenario/`:
`uart.log` is the console, `report.json` is for programs.

## 5. Make its twin fail

A check that cannot fail proves nothing. Copy the scenario to `sim/scenario-fail.yaml`, break one real thing, and leave the steps as they are:
the part has another address or is missing, the button is never pressed, the sensor feels another temperature. Run it: it must fail, at the step that you meant.

## 6. Next

- The same project live in the browser, with parts to click: `python -m simora app --project your-project`
- Unplug every part and cut the power, by itself: `python -m simora stress sim/scenario.yaml` ([stress.md](stress.md))
- In CI: `run` returns 0 for pass and 1 for fail; `--junit FILE` writes the steps as test cases.
- What the simulators cannot do: [limits.md](limits.md). Nothing has been compared with real hardware yet.
