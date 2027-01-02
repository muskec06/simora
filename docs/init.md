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
| Only an ELF file | nothing else | `simora init app.elf --board STM32F411CE`; Nuvoton: `--board NuMaker-M032SE`, or the part number; `--board ATSAMD21G18A` |

- **Chip.** A chip that Simora lacks is refused with the nearest that it has. `--board <that one>` tries the firmware on it: pins, memory and units can differ.
- **Nuvoton.** Every M031 and M032 by its part number (`M032SE3AE`); it says flash, RAM, units and pins: a unit that the part lacks loses what is written, and a failure names it. UART (with RS-485, flow control, auto-baud and one wire), GPIO, timers (with capture and event counting), the watchdog, I2C, SPI, ADC, PWM, flash (FMC), CRC, divider and power-down are modelled, the other units not yet (docs/limits.md).
- **Microchip SAM D21.** Every E, G and J part from 32 to 256 KB by its part number (`ATSAMD21G18A`); `board = zero` of PlatformIO is known, others with this chip by their `mcu`. UART, I2C, SPI, ADC, DAC, timers, PWM, DMA, flash and the sleep modes; not its USB port: print on `Serial` (the programming port), not on `SerialUSB`.
- **Console.** On STM32, nRF52840, M031 and i.MX RT every UART is listened to, and the one with the first line goes into the file. The USB unit of an STM32 is among them. On the ESP32-C3, S3, C5 and C6 UART0 comes first and then the USB serial unit, where `Serial` of most Arduino boards is. Any other console over USB, RTT or semihosting is not heard. For a firmware without any console, write a
  scenario that expects a pin: `- expect: {pin: {name: PC13, level: 1}, within: 1s}`.
- **First line.** The ROM's, the bootloader's and the system's own lines are passed over, and the time stamp of ESP-IDF's and Zephyr's logs is left out of the expected text.
  An app that prints nothing itself gets the system's last line, and the file says so.
- **Crystal.** From the .ioc or `-DHSE_VALUE`, else the usual one of the chip's board; the report's `clock` line says which was taken.
- **A space in the folder's name** is fine for Simora; ESP-IDF itself refuses to build there.
- **PSRAM.** The project says whether it uses it, not how much: the size in the file is a guess and marked as one.
- **Wi-Fi, BLE.** An ESP32, S3 or C3 firmware with a radio goes to esp-emulator (docs/network.md); set `board.wifi` to the network that your firmware looks for.
- **Pins and buses** that the firmware set up are written into scenario.yaml as a comment, read from the chip's registers after a second of run (docs/limits.md).
- **What stopped it.** `simora init` looks on for two seconds after that line. An abort, a restart or an endless loop with interrupts off (`Error_Handler`; the loop on Cortex-M chips only) is
  told with the firmware's own words, and so is every I2C address that the firmware asked and nobody answered: the file then holds a line to uncomment under `board:` with the bus, the
  address and the parts that can have it. A scenario that fails says the same in its hint. More than eight such addresses on a bus count as a scan. An SPI part has
  no address, but its chip select is low while the firmware talks to it: the bus and that pin are told in the same places.
- **The parts on your board are not guessed.** Add them under `board: parts:`; docs/models.md lists what there is.

A PlatformIO project can run its scenarios with `pio run -t simulate`: docs/platformio.md.

## The same project on the page

```
python -m simora app --project your-project        # -e <env>, or an ELF file with --board, as above
```

The workbench opens with your board instead of its editor. Add the parts that hang on your board, say on which pins, and press "Build & run": a PlatformIO project
is built as it is, any other is taken as you built it, and a copy of the firmware runs live. Your files are never changed; the parts are kept in the browser, by project.

- **Pins.** Before the page opens the firmware runs for a moment, and the pins that it set up are offered first, with what for ("GPIO5 · output"); every other pin
  of the chip can be chosen too. Simora does not check the choice against your source: a part on a pin the firmware does not use stays silent.
- **Parts.** Parts with one pin, and I2C modules on the bus that your firmware uses, found the same way (with two buses you choose). A firmware that switches two pins itself
  (software I2C): pick "By hand" as the part's bus. Two pins that look like such a bus are offered in both orders, since their set-up does not tell SDA from SCL;
  any other pair can be picked. Not on the C5 and C6 (docs/limits.md).
  A part with several connections (an HC-SR04, a motor driver, a keypad) asks for the pin of each. An SPI module asks for its chip select and lines like a display's DC;
  clock and data are those of the bus that your firmware set up, or their pins are asked for too when it set up none and drives the wires by hand (software SPI).
- **Wi-Fi.** Firmware with a radio finds one network: type the name and password that your firmware looks for, and the port that its web server uses. They stay in the
  browser's tab. Nothing leaves your computer: the access point is simulated, and the device's page opens beside the board.
- **Battery.** The Battery tab estimates the average current from data sheets, as in the workbench; on esp-emulator it says that it cannot.
- **Readings.** "Try failures", the stacks, the heap and the functions that never ran work as in the workbench; on the C5, C6 and firmware with a radio, esp-emulator
  shows no memory, so there are no stacks, heap or functions, and the page says so.
- **Boards.** The page needs a board to draw: a chip that no board on the page has is refused with a word on `simora init`, which needs none.
- `simora serve` has no such option: it would run your project's build scripts for whoever opens the page.

A missing part is checked by `python3 checks/init_missing.py`, the page by `python3 checks/own_page.py`, `simora init` by `python3 checks/init_projects.py`: the projects of spikes/own, own-stm32, own-idf, own-arduino and own-zephyr, each copied to an empty folder.
