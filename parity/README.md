# Parity kit

The same firmware on a real board and in Simora, and a report with the two logs side by side. Nothing in this
repository has been compared with hardware yet; a run of this kit on a board is the first step towards it.

| Board | Wiring | Parts list | Log | Upload |
|---|---|---|---|---|
| ESP32 DevKit | [WIRING](esp32/WIRING.md) | [BOM](esp32/BOM.csv) | USB socket | USB |
| ESP32-C3 DevKitM-1 | [WIRING](esp32c3/WIRING.md) | [BOM](esp32c3/BOM.csv) | USB socket (USB-serial chip) | USB |
| BlackPill F411CE | [WIRING](blackpill/WIRING.md) | [BOM](blackpill/BOM.csv) | USB-serial adapter: RX to PA9, GND to GND | ST-LINK, or `--env blackpill_dfu` |

A C3 board without a USB-serial chip (most "Super Mini" boards) shows no log on its own USB: use an adapter on
GPIO21 (TX). Any subset of the five parts will do, also none: the board alone checks its timer.

## At the board

1. Unplug the board, wire the parts you have, check 3V3 and GND, plug it in. The HC-SR04's ECHO needs its divider.
2. Put the MPU-6050 flat and still, component side up; point the HC-SR04 at a flat, hard surface.
3. Measure what you can with something else: a thermometer beside the sensors, a hygrometer, a ruler, the station
   pressure of a nearby weather station (not the value reduced to sea level). Write how sure you are after `+-`.
   What you did not measure, leave out: it is then listed as "not compared". Never copy a sensor's own reading.
4. Close other serial monitors and run, with the parts and values you have:

```bash
python checks/parity.py run esp32 --fitted bmp280,mpu6050,dht22,ds18b20,hcsr04 --ref temperature_c=22.5+-0.5,humidity_pct=48+-3,pressure_hpa=1008+-1,distance_cm=50+-0.5
```

It uploads the firmware, reads one minute and writes `parity/out/<run>/`: `serial.log`, `meta.json` and the firmware's
files. Needs PlatformIO, pyserial, PyYAML and the folders `verino` and `verino-drivers` beside this repository.

With Simora's engines installed the report follows at once. Without them, bring the run folder to a machine that has
them (it holds compiled Verino code: do not commit or publish it):

```bash
python checks/parity.py compare parity/out/<run>
```

## The report

`REPORT.md` lists the differences first, then every quantity with its verdict and the source of its tolerance, then
the lines side by side. **equal**: within the tolerance. **different**: outside it, or missing on one side.
**not compared**: no reference was given. Tolerances: [parts.yaml](parts.yaml), from the datasheets.

Every difference is worth a look: a wrong wire, a clone chip, a fault of the model or a line for docs/limits.md.

## Without a board

`python checks/parity.py dry` puts Simora in the place of the board: other values within the tolerances must be equal,
and two twins (a DS18B20 that reads too warm, a missing BMP280) must be reported, and nothing else. Such a report is
headed "Parity dry run" and says nothing about a real board.
