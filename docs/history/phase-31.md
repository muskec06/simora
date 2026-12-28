# Phase 31 — Bring your own project

## Handoff notes

### phase-31/01a — done (c57e22d)
- QEMU patch 0030: QIO, QOUT and DOUT flash, the S3's and C3's PLL_FREQ_SEL; docs/upstream/espressif-qemu-qio-flash.md. spikes/own: ESP-IDF and Arduino without
  Verino on the ESP32, S3 and C3. Run: `bash scripts/scenarios.sh own`

### phase-31/01b — done (c57e22d)
- engines/ClockTree.cs: an STM32 runs at the clock its firmware writes to RCC when the scenario has no `systick_hz` and `timer_hz`; crystal `board.hse_hz`; report key `clock`
  with a `note` where the scenario says otherwise. spikes/own-stm32 (gen.py writes it): STM32Cube on eight families, with and without a clock set-up, Arduino on six.
- Found: a second write hook on a Renode unit replaces the first (reset flags could not be cleared on strict boards); F1 timers had no default pins without AFIO.
- The full run 52151955810 has all STM32 scenarios green; its notes found seven scenarios with a wrong clock (F446, F767), corrected. Next step will use: `Renode.stm32_clock()`.
- Run: `bash scripts/scenarios.sh own-stm32`

### phase-31/01c — done (6bfd407)
- Runs unchanged: ESP-IDF on the C5 and C6, Arduino on the nRF52840 (spikes/own) and, over LPUART1, on the G071 and G474 (spikes/own-stm32), Zephyr on four chips
  (spikes/own-zephyr); an Embassy app in Rust once on the F411. docs/limits.md lists what was not tried.
- Found: an i.MX RT flash image was loaded wrong as soon as the scenario drove a pin (`name` overwritten), and its boot header was not read; the nRF52840's
  LFCLK did not change from the RC to the crystal while it ran.
- simora/elfsym.py `radio_note`: a firmware with Wi-Fi or Bluetooth on QEMU is told before the run and in the hint that `engine: esp-emu` runs it.
- Actions runs 52161966161, 52161978534 and 52163965073 green: 190 pairs, 39 of them without Verino. Next step will use: spikes/own-zephyr, own-stm32 as projects a user brings. Run: `bash scripts/scenarios.sh own-zephyr`

### phase-31/02a — done (cb70090)
- docs/drivers.md, made by checks/vendor_drivers.py from the runs: I2C, SPI, UART, ADC and PWM through ST's HAL, polled, by interrupt and by DMA, on eight STM32 boards.
  App spikes/own-stm32/src/hal.c, scenarios and twins from gen.py (the twin's fault is in another bus from board to board).
- Mended: engines/Stm32DmaAsk.cs (I2C and timers ask the DMA, CR3.DMAT kept, SPI FIFO packing, FRLVL), ADC sequences and continuous mode, the time of a refused I2C address,
  BTF after TXE, the F1's output register behind an input pin. Limits: docs/limits.md, "STM32 through ST's HAL".
- Next step will use: the lines "`BUS HOW ok`" of hal.c and SETS in checks/vendor_drivers.py. Run: `bash scripts/scenarios.sh own-stm32`

### phase-31/02b — done (3ea9154)
- docs/drivers.md has a second table: ESP-IDF 6.1.1's `i2c_master`, `spi_master`, `uart`, `esp_adc` and `ledc` on the ESP32, S3, C3 (QEMU), C5 and C6 (esp-emulator), waiting, by
  interrupt and by DMA. App spikes/own-idf/src/main.c, scenarios and twins from its gen.py; `python3 checks/vendor_drivers.py own-idf` makes that table alone.
- Mended: QEMU patch 0031 (LEDC fades and their end, the ESP32's SPI interrupt, I2C's BUS_BUSY at END); espemu.py judges once, at the first transfer, who drives a chip select.
- Next step will use: SETS in checks/vendor_drivers.py (rows per bus). Run: `bash scripts/scenarios.sh own-idf`
- Open: the S3's eFuse has no ADC calibration (docs/limits.md, with the message); to mend it changes the raw codes of every S3 scenario.

### phase-31/02c — done (a02e90c)
- docs/drivers.md has a third table: one Arduino sketch (spikes/own-arduino, boards and twins from its gen.py) on eight STM32 boards, the ESP32, S3, C3, C5, C6 and the
  nRF52840: Wire, SPI, Serial1, analogRead, analogWrite, and Adafruit's BME280 and SSD1306 libraries as PlatformIO's registry has them. Not there, by name: GAPS in the check.
- Mended: engines/Dwt.cs (the cycle counter), QEMU patch 0032 (the ESP32's high-speed LEDC group), Stm32I2c.cs (ADDR falls after SR1 and SR2 only), the nRF52840's PWM with four channels on one pin, the BME280's soft reset
  (keeps the scenario's inputs), the I2C clock limit (edges counted), services on USART1 beside a console on LPUART1 (check.py `service_uart`).
- Next step will use: spikes/own and spikes/own-arduino as folders a user brings. Run: `bash scripts/scenarios.sh own-arduino`
- Open: Arduino's SPI and analogWrite on the nRF52840 need `pinMode` lines (data sheet; docs/limits.md); whether a chip works without them only a board can say.

### phase-31/03 — done (98453d8)
- `simora init [folder | file.elf]` (simora/init.py: `find`, `listen`, `own_lines`, `board_of`, `nearest`; docs/init.md): PlatformIO, ESP-IDF, CubeMX folders or an ELF file with `--board`;
  the console UART and the first line come from a short run, both files are run before it ends, none is overwritten, a missing chip is named with the nearest.
- Mended: Renode with a space in a folder's name (renode.py `link_folder`), QEMU and esp-emulator from `idf.py build`'s own folder (qemu.py `idf_files`).
- Next step will use: `find(path, env, board, say)` and `listen(p, board, work)`. Run: `python3 checks/init_projects.py --spikes own-idf`
- Open: CubeMX was tried with a hand-written .ioc and ST's HAL built by PlatformIO, not with a project that CubeMX itself wrote.

### phase-31/04a — done (c622077)
- `simora app --project <folder | file.elf> [-e ENV] [--board CHIP]` (simora/ownproject.py `OwnProject`: `look`, `spec`, `console`, `chip_pins`; bench.py `run_own`; page
  js/bench.js `benchOwn`): the project's own build, a copy of its firmware, parts on any pin (`resolve_parts(..., own=True)`, no solver); docs/init.md.
- Mended: Renode wrote zeros into RAM segments without bytes, so STM32duino's `.noinit` was lost at a reset and its stack looked full (renode.py `without_ram_zeros`); the local
  server refuses pages of other sites (app.py `_page`); ESP-IDF refuses a folder with a space (the 31/03 check, which now installs toolchains one at a time and shows the error line of a build).
- Next step will use: `OwnProject.spec(p, spec, work)`, `chip_pins(board)`, the filters `own` in bench.js. Run: `python3 checks/own_page.py bluepill`
- Open: a chip without a board on the page is refused; a live nRF52840 Arduino project runs far slower than real time (its `delay()`); the battery panel is not in the page check.

### phase-31/04b — done (ccb0d7e)
- simora/pinscan.py (`Scan(board)`: `before`, `finish`, `found`): the pins and buses that an unchanged firmware set up, from the chip's registers (`engine.registers(at, words)` on
  QEMU, Renode and, by its debugger port, esp-emulator). `init.listen(p, board, work, scan)`; `OwnProject.ask`, `i2c`, `found`; `resolve_parts(..., own={bus: (SDA, SCL)})`.
- The page offers those pins first and hangs an I2C module on the firmware's own bus; `simora init` writes the pins into its scenario as a comment.
- Checked: 14 boards against the cores' own pins; Adafruit's BME280 library on the page, with twins, on the ESP32-S3, C6, STM32L476 and nRF52840.
- Next step will use: `found["buses"]["spi2"]` (sck, mosi, miso, cs), `ownUnit` and `pinOptions` in bench.js. Run: `python3 checks/pin_scan.py`
- Open: checks/pin_scan.py is not on Actions; i.MX RT: I2C pads only; a pin like after a reset is not told (docs/limits.md).

### phase-31/04c — done (198f79f)
- On the page for an own project: SPI modules and parts with several connections, a pin for each (`appparts.connections`, `_own_pins`; page `p.pins[role]`, server `wiring.connections`);
  Wi-Fi name, password and served port (`OwnProject._network`); `resolve_parts(..., own=own.now["buses"])`: {bus: {line: pin}}, `None` for the workbench's own boards.
- `OwnProject.ask(p, work)` before `spec(p, spec, net)`; pinscan names MISO of the ESP32 family (`IN_SEL`).
- Mended: checks that build in parallel do the first PlatformIO build alone; Actions input `first` runs chosen first-use jobs only.
- Run: `python3 checks/own_page.py wifi_esp32c6 bluepill`. Next step will use: `simora app --project`, `simora init`, docs/init.md.
- Open: STM32duino's `pulseIn()` answers 0 on pins 8 to 15 (its own mask, docs/lessons.md); the page checks one part with two pins and one SPI memory, the others only by unit test.

### phase-31/05 — done (7153870)
- docs/start.md, tried by agents that saw only it and a project of somebody else's: BME280 on a BlackPill (green after 82 s, red twin after 91), ESP-IDF i2c_basic with an MPU6050 on a C3
  (178, 184), DHT22 on a C6 (108, 121): 3 of 3. A fourth, on the mended page: a MAX31855 on an S3 by software SPI: not possible → 05b. Agents, not people: a person is slower.
- Mended: steps in a row find lines of one burst (runner.py `_uart_at`); hints on a part nobody asked, a line that came too early, a firmware that stopped itself (runexpect.py `silent_parts`,
  `restarts`); BME280 read before its first result (`model.early`, report `early_reads`); `simora models NAME` (`model.describe`); an unknown key is answered with the known ones.
- Next step will use: PinParts.cs `HxEdge`, `Sr165`; QEMU patches 0003, 0005; esp-part/pins.c. Run: `python -m simora models max31855`
- Open: Adafruit's bme280test reads 100 ms after it starts a measurement that can take 112.8 ms; the C3's cycle counter runs through a software reset on QEMU (docs/limits.md).

### phase-31/05b — done (899e029)
- `bus: spi` with `pins: {sck, mosi, miso}`: SPI by hand on QEMU (patch 0033, `wires_update`) and Renode (PinParts.cs `WireEdge`); bridge.py `ahead` answers a byte before it is in, `wire_edges` says
  how a part hears its clock. Adafruit's MAX31855 example as it comes: right on an ESP32-S3 and a BlackPill. spikes/spi-hand: four modes, three parts, eight boards.
- `simora init` names the pins; the page asks for them when the firmware set up no SPI unit (appparts.py `HAND`, `connections`). The SX1262 no longer answers its first byte with what it says.
- Not on the C5 and C6 (a pin change reaches a part 2 to 7 us late), and no software I2C (docs/limits.md). Run: `bash scripts/scenarios.sh spi-hand`
- Next step will use: the full run of this step (new engine key, about 2 h).

### phase-33/01a — done (b19d736), while phase 31's last full run went on
- `platform: "numicro:M032SE3AE"`: Numicro.cs (`SimoraNumicroSys` holds clocks, locks, pin functions; every unit asks it with `Clocked`, `HasPin`), numicro.py (`part`, `signals`, `generate`).
- Seven of Nuvoton's samples run as they come (UART, GPIO twice, TIMER twice, WDT, PLL), and setup.c with three ways to forget something: ten pairs. Reset values from the manual, Rev 2.02.
- Next step will use: `sysbus.sys Report`, `numicro.signals()`, check.py `_numicro`. Run: `bash scripts/scenarios.sh nuvoton`
- Open: power-down only idles; units without a model keep what is written (docs/limits.md).

### phase-33/01b — done (6909784)
- `simora init app.elf --board NuMaker-M032SE` (or a part number): console, first line, pins (pinscan.py `numicro`), scenario and twin. numicro.py `chip_of`, `BOARDS`.
- Report `clock`: core_hz, pclk0_hz, pclk1_hz. A write to a locked register is a "chip setup" hint (Numicro.cs `Lacks(…, "unlock …")`).
- Next step will use: `init.find` (a PlatformIO project's `board_build.mcu` reaches `board_of`), spikes/nuvoton/build.sh. Run: `python3 checks/init_projects.py --spikes nuvoton`
- Found: Renode could not open an ELF file with a space in its name (folders were mended in 31/04c). Open: the page has no NuMaker board (33/04).

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [01a-firmware-without-verino](../steps/phase-31/01a-firmware-without-verino.md) | done | c57e22d |
| [01b-the-clock-the-firmware-set](../steps/phase-31/01b-the-clock-the-firmware-set.md) | done | c57e22d |
| [01c-other-tools-and-chips](../steps/phase-31/01c-other-tools-and-chips.md) | done | 6bfd407 |
| [02a-stm32-hal](../steps/phase-31/02a-stm32-hal.md) | done | cb70090 |
| [02b-esp-idf-drivers](../steps/phase-31/02b-esp-idf-drivers.md) | done | 3ea9154 |
| [02c-arduino-libraries](../steps/phase-31/02c-arduino-libraries.md) | done | a02e90c |
| [03-start-from-a-folder](../steps/phase-31/03-start-from-a-folder.md) | done | 98453d8 |
| [04a-own-project-in-the-workbench](../steps/phase-31/04a-own-project-in-the-workbench.md) | done | c622077 |
| [04b-own-buses-and-pins](../steps/phase-31/04b-own-buses-and-pins.md) | done | ccb0d7e |
| [04c-own-project-the-rest](../steps/phase-31/04c-own-project-the-rest.md) | done | 198f79f |
| [05-first-user](../steps/phase-31/05-first-user.md) | done | 7153870 |
| [05b-buses-by-hand](../steps/phase-31/05b-buses-by-hand.md) | done | 899e029 |
