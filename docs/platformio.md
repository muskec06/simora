# Simora inside PlatformIO

```
python -m simora init            # in the project, once: writes sim/ and names the line below
```

Then in platformio.ini, for the environment that has a scenario:

```
extra_scripts = post:sim/simora_pio.py
```

`pio run -t simulate` now builds the project and runs the environment's scenarios with their twins. The target is also in the task list of PlatformIO's IDE extension
("Simulate"; the listing was tried in a trial, the click in VS Code was not). It works for every board that Simora runs, whatever the framework.

- **What runs.** The files `sim/scenario*.yaml` whose `firmware:` lies in this environment's build folder, two at a time. A file that ends in `-fail` must fail.
- **When it fails.** The target ends with an error when a scenario fails, when a twin passes, when either could not run, when the build breaks and when the environment has no scenario.
- **Where Simora is.** `simora init` notes it for this computer (pio.json in Simora's cache folder), with the engines it used. On another computer run `simora init` once in any
  project, or set `SIMORA_ROOT` (and `SIMORA_PYTHON`, when PlatformIO's Python lacks Simora's packages). sim/simora_pio.py itself has no path in it and can be committed.

- **What PlatformIO sends.** Its telemetry is on by default (board, platform, a hash of the project's path; no source). Builds that Simora starts (the page,
  `simora init`) go without it, unless `PLATFORMIO_SETTING_ENABLE_TELEMETRY=yes` is set. For your own runs: `pio settings set enable_telemetry No`.

## Nuvoton boards

PlatformIO has no Arm chip of Nuvoton. Simora brings a platform for the M031 and M032, used from its folder:

```
[env:m032se]
platform = symlink:///path/to/simora/simora/pio/numicro
board = numaker_m032se            ; or numaker_m031se, numaker_m031ki, numaker_m032ki; generic_m031sd2ae, generic_m031fc1ae, generic_m031eb0ae, generic_m031fb0ae
framework = stddriver
```

- `stddriver` is Nuvoton's own StdDriver library and start-up code, fetched once from github.com/OpenNuvoton/m031bsp (Apache-2.0) by commit; `M031BSP=<folder>` names a copy of your own.
- The linker script takes the memory of the board file; another chip of the series: a file of your own in `boards/` with its `mcu` and the two sizes.
- Verino brings the same platform (`tools/platformio/numicro`, Apache-2.0); there a project has no `framework` line.
- `simora app --project <folder>` shows the project on the page, on the board NuMaker-M032SE (M032SE only).
- `pio run` leaves firmware.elf and firmware.bin. Upload and debugging from PlatformIO are not there: write the .bin with Nuvoton's NuLink tool.

Checked by `python3 checks/pio_target.py`: projects for the M032, SAM D21 (Arduino Zero), STM32F411, nRF52840, ESP32-S3, C3 and C6, each copied to an empty folder. The i.MX RT was not tried.
