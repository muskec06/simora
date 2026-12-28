# Start from your own project

```
cd your-project
python -m simora init
```

`simora init` reads the project, builds it when it has to (PlatformIO only), runs the firmware for a moment and writes two files into `sim/`:
`scenario.yaml`, which expects the first line that the app printed, and `scenario-fail.yaml`, its twin that must fail. Both are run before the command ends.
It never writes over a file.

| What you have | What it reads | Command |
| --- | --- | --- |
| PlatformIO (any framework) | platformio.ini, PlatformIO's board file | `simora init`, or `-e <env>` for another environment (writes `scenario-<env>.yaml`) |
| ESP-IDF | build/project_description.json and flasher_args.json, sdkconfig | `idf.py build`, then `simora init` |
| CubeMX, CubeIDE | the .ioc: chip, crystal, UARTs; the newest ELF file in Debug, Release or build | build, then `simora init` |
| Only an ELF file | nothing else | `simora init app.elf --board STM32F411CE` |

- **Chip.** A chip that Simora lacks is refused with the nearest that it has. `--board <that one>` tries the firmware on it: pins, memory and units can differ.
- **Console.** On STM32, nRF52840 and i.MX RT every UART is listened to, and the one with the first line goes into the file. A console over USB, RTT or semihosting is not heard. For a firmware without any console, write a
  scenario that expects a pin: `- expect: {pin: {name: PC13, level: 1}, within: 1s}`.
- **First line.** The ROM's, the bootloader's and the system's own lines are passed over, and the time stamp of ESP-IDF's and Zephyr's logs is left out of the expected text.
  An app that prints nothing itself gets the system's last line, and the file says so.
- **Crystal.** From the .ioc or `-DHSE_VALUE`, else the usual one of the chip's board; the report's `clock` line says which was taken.
- **PSRAM.** The project says whether it uses it, not how much: the size in the file is a guess and marked as one.
- **Wi-Fi, BLE.** An ESP32, S3 or C3 firmware with a radio goes to esp-emulator (docs/network.md); set `board.wifi` to the network that your firmware looks for.
- **The parts on your board are not guessed.** Add them under `board: parts:`; docs/models.md lists what there is.

Checked by `python3 checks/init_projects.py`: the projects of spikes/own, own-stm32, own-idf, own-arduino and own-zephyr, each copied to an empty folder.
