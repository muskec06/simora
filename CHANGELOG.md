# Changes

The number is `simora/__init__.py`'s; reports, the wheel and `simora doctor` carry it. 0.x: a minor number for every finished phase, a patch number for mends handed out in between;
every wheel that leaves this repository has a number of its own. 1.0.0 waits for the first comparison with real hardware. Scenario files carry a format number of their own (now 1).

## 0.17.0 — 2027-01-02

Old answers, and the i.MX RT's UART with DMA (phase 50).

- A DHT sensor answers with its last measurement, as the part does; a failed step's hint now says how old that answer was, and with `timing: warn` the report does when it was over 10 s old.
- Nuvoton: a part that refuses a byte in the middle of a write is seen on the USCI's I2C too.
- i.MX RT1064: the eDMA serves the UARTs (Zephyr's `uart_tx()` and `uart_rx_enable()` as they are), and the PLL registers hold what the firmware writes: Zephyr's UART clock read 0 Hz and its line ran at 1.25 Mbaud.
- Not compared with real hardware.

## 0.16.0 — 2027-01-02

What a firmware sees when a pin is open, a part refuses a byte or is read too early (phase 49).

- i.MX RT1064: a pin that nothing drives follows the pull of its pad.
- i.MX RT1064, nRF52840 and Nuvoton: a part that refuses a byte in the middle of an I2C write is seen by the firmware as on the chip.
- A DS18B20 that is read before its conversion is over is told with both times, on every engine and in both timing settings. On Renode its reset in the middle of a conversion works: the early read gives 85 C, no longer -0.06.
- Workbench: a page opened while closed ones are still stopping their engines waits for its place; it was refused as "all sessions are in use" and stayed empty.
- QEMU has a new archive (`simora setup`).
- Not compared with real hardware.

## 0.15.0 — 2027-01-02

Every driver's own evidence on the ESP32-S3 and C5 (phase 48).

- i.MX RT1064: a byte on a UART takes its time both ways, with the FIFO of 4, the overrun and the idle line; `de:` and `baud:` of a service work there, in the workbench's Modbus meter too.
- verino-drivers: 47 drivers have a run of their own on the ESP32-S3, 45 on the C5.
- Not compared with real hardware.

## 0.14.0 — 2027-01-02

The firmware comes first (phase 46), and Microchip's SAM D21 (phase 47).

- New chip family: Microchip SAM D21 (`platform: samd21:ATSAMD21G18A`, Arduino Zero). Unchanged firmware of Arduino's core and of Verino runs: clocks, pins, interrupts, the six SERCOMs as UART, I2C and SPI, DMA, events, timers, PWM, ADC,
  DAC, flash, watchdog, sleep modes and a falling supply. Not its USB port, touch, I2S and the analog comparator.
- `simora init`, `pio run -t simulate`, the workbench (starter, examples, wiring, battery estimate, project as a zip) and 46 of verino-drivers' 47 drivers know the Arduino Zero.
- `expect: {dac: {pin: PA2, mv: 1650}}` works on the SAM D21 as on the ESP32.
- 60 Arduino libraries of PlatformIO's registry and 37 ESP-IDF components ran as they are, each with the part it is for (docs/libraries.md); the faults they showed in the models are mended (I2C time, refused bytes, second addresses, DS18B20 search, ILI9341, SX1262).
- Scenarios: `after:` counts from the step before, and `simora run --late 200ms` shows which waits are too narrow.
- Own projects: a CPU that leaves the memory ends the run at once with the address; a software reset of an ELF file with its header in the first segment starts again.
- A PWM pin of the SAM D21 whose only channel is taken moves the other pin (Verino).
- QEMU has a new archive (`simora setup`).
- Not compared with real hardware.

## 0.13.0 — 2027-01-01

The console over USB (phase 45).

- `uart: usb`: the console is the chip's USB unit, on the ESP32-C3, S3, C6 and, untried, the C5 (USB serial/JTAG) and on the STM32F1, F4, L4, G4, G0B1 and C071 (ST's driver in STM32duino; TinyUSB on two of them).
- The step `usb: plugged | closed | unplugged` and the same switch on the page: a terminal, a computer without one, a charger. Not on the C5 and C6.
- `simora init` finds a console on USB by itself.
- The workbench tells a part that is used too early instead of refusing it (`board.timing: warn`; the switch is in the head of Events). Scenarios stay strict unless they say otherwise.
- A failure no longer names the ADC's clock when the firmware only wrote a 0 to it.
- QEMU has a new archive (`simora setup`).
- Not compared with real hardware.

## 0.12.0 — 2027-01-01

A byte takes its time (phase 44).

- The UARTs of the STM32, ESP32, S3 and C3 send and receive a byte in the time that its baud rate says: a log costs time, a receive buffer can overrun, and the report names a byte that was lost.
- An RS-485 transceiver between the chip and a Modbus device: key `de` (the driver pin) on every chip; a driver that drops too early cuts the last byte off.
- Key `baud` of the services `modbus`, `gps` and `modem`: a device that speaks at another rate than the firmware is heard as broken bytes, and the failure names both rates.
- QEMU has a new archive (`simora setup`).
- Not compared with real hardware.

## 0.11.0 — 2027-01-01

The app that is warned, the bus that is held (phase 43).

- Nuvoton M031/M032: the two analog comparators, with hysteresis, window, latch, filter, the timers' capture and waking the chip. Nuvoton's samples for them run unchanged.
- `fault: {rh: {mode: stretching, after_bytes: 2, for: 3ms}}`: a part holds SCL inside each transfer, on the chip's own I2C unit, on all boards but the C5 and C6.
- `fault: stuck` (SDA low) on the ESP32's, S3's and C3's own I2C units too; `simora stress` and the page have it there.
- Workbench: the example "Keeps its count" with the supply slider; the assistant can set the supply (`supply`). One evaluation task more (pulse-meter).
- QEMU has a new archive (`simora setup`).

## 0.10.0 — 2027-01-01

The supply falls, the clock is stretched (phase 42).

- The step `supply: 2.4` works on the STM32 (voltage detector, power-down reset, ADC), the nRF52840 (power-fail comparator, brownout reset, locked flash controller, ADC) and the ESP32, S3 and C3
  (brown-out detector) as well. On the page a slider over the board sets it; it is kept with the project and its scenario.
- `simora stress` lets the supply sag for a moment and for a second; an app that waits for the end of the power after the warning is a hang.
- `fault: stretching` (SCL held low) on the chips' own I2C units, on all boards but the C5 and C6; in `simora stress` and on the page too.
- Mended: a reset of the ESP32 family reports the outputs that it lets go; the voltages on the STM32's ADC pins outlive a reset of the chip; an interrupt that came right after a snapshot was loaded wakes the CPU.
- QEMU has a new archive (`simora setup`).
- Not compared with real hardware.

## 0.9.0 — 2027-01-01

The clocks of every board, and what wakes or holds it (phase 41).

- The F767 and H743 follow the clocks that their firmware sets too, in the workbench and in scenarios: no board needs `systick_hz` or `timer_hz` any more, and a report says so when they are given.
- New fault `stretching`: a part holds SCL low until `none`, on an I2C bus that the firmware drives by hand; `stuck` (SDA low) works there as well. In scenarios, in the page and in `simora stress`,
  on Renode boards and on the ESP32, S3 and C3.
- Nuvoton M031/M032: the RTC with alarm and tick, which wake the chip; the brown-out detector and the low voltage reset with the new step `supply: 2.4`; the ADC's band gap. Nuvoton's samples
  for them run unchanged.
- QEMU has a new archive (`simora setup`).
- Not compared with real hardware.

## 0.8.0 — 2027-01-01

Exact times, cheaper restarts (phase 40).

- A line of the console has a time of its own, to 1 ms on the C5 and C6 and exact elsewhere; it used to count from the end of its slice, up to 100 ms late. The next step's window begins at that
  line, so a scenario whose window was too short, but passed by the slack, fails now.
- The STM32 boards of the workbench follow the clock that the firmware sets (not yet the F767 and H743). A wrong PLL setup shows.
- A board that starts again and again ends its step after 200 starts and says so; a 30 s window took about 40 minutes, now 15 s.
- ESP32-C5 and C6: a missing SPI part is named on a bus with other parts too, and so is a chip select that the SPI unit drives itself (ESP-IDF).
- QEMU has a new archive (`simora setup`).
- Not compared with real hardware.

## 0.7.0 — 2026-12-31

Closer to the chip and to own projects (phase 39).

- A `within` holds to the millisecond: it could be up to 200 ms longer than it read. After a step that found a change of a pin the time runs from that change. A scenario that only passed by the
  old slack fails now.
- STM32 and Nuvoton boards compute at the speed of the clock that the firmware sets; `board.mips` works on every Renode board again.
- A missing SPI part is named with its bus and chip select, in a failed run, in `simora init` and in the page. On the ESP32-C5 and C6 only on a bus without any part.
- Own projects: a software I2C bus ("By hand") in the page, with the two likely pins proposed.
- `simora init` finds the buses of an app that starts the chip again and again because its sensor is missing.
- The ESP32's SPI reads 0xFF where no part answers, as the other chips do; it read 0. QEMU has a new archive (`simora setup`).
- Not compared with real hardware.

## 0.6.0 — 2026-12-31

Fewer gaps (phase 38).

- ESP32-S3: the ADC is calibrated in the eFuse, as chips leave the factory. `adc_cali` works at all four attenuations and Arduino's `analogReadMilliVolts()` gives the pin's voltage.
  Raw codes changed: at 12 dB, 1.65 V was 2179 and is 2220, and the top is 2912 mV. `board.adc_calibrated: false` is a chip without calibration.
- nRF52840: a polling Arduino `delay()` runs almost twice as fast.
- Robustness check: the later power cuts end when the app's normal work is back; about a quarter less time for a small sketch.
- Verino: a driver is named once, under `devices:`; `gpio: onboard` takes a board's own button and LED; `pio run -t pins` on every platform.
- Not compared with real hardware.

## 0.5.0 — 2026-12-30

Drivers say what they need (phase 37; most of it is in Verino and verino-drivers).

- Verino: a driver's manifest names the parts of the Core and the pins it uses; with `devices:` in verino.yaml the pin solver needs no pin list. button, sleep and settings are one source for every chip.
- A test holds the wires that the workbench draws for a part against the pins that its driver takes.
- `scripts/scenarios.sh` says how long it built and how long it ran, per engine.
- Not compared with real hardware.

## 0.4.0 — 2026-12-30

Verino on Nuvoton's M031 and M032 (phase 36).

- The workbench offers the NuMaker-M032SE: starter, examples, tasks, wiring and parts list, battery estimate and the project as a zip. CAN and BLE are refused in words, the chip has neither.
- 46 of the 47 drivers of verino-drivers have a scenario with its failing twin on that board; the 47th, ws2812, sends with the ESP32's RMT.
- Corrected: a DS18B20 did not see the open-drain output of an M031 or M032.
- Corrected: `simora init` could propose a software I2C bus at 0x76 for a firmware that restarts all the time and asks its I2C unit for another address.
- Corrected: from a checkout, each page that opened waited 6 to 8 s and held up every other page, because the server read all scenarios for a list the page does not show; a run's report
  read them too. Four pages at once: 30.7 s before, 0.75 s now. An installed wheel did not have this.
- The PlatformIO platform for these chips has no upload yet: the binary goes on the board with Nuvoton's own tool.
- Not compared with real hardware.

## 0.3.0 — 2026-12-29

What the newcomers missed (phase 35).

- Models MPU-6500 (identity 70h) and MPU-9250 (71h, without its magnetometer); `simora models NAME` prints a part's identity register.
- `simora init` and the hints of a failed run say more: which I2C address the firmware asked for without an answer, and, on Cortex-M, in which endless loop it stands.
- I2C on two pins that the firmware drives by hand ("software I2C"): `bus: i2c` with `pins: {sda: .., scl: ..}`, on QEMU and Renode. Not on the ESP32-C5 and C6.
- Corrected: an STM32F1 pin keeps what is written while it is an input; an MPU-6050 whose axes are read one by one gave 0.
- The PlatformIO platforms of what Simora writes have a version.
- The QEMU archives are new (two patches): run `simora setup` again.
- Not compared with real hardware.

## 0.2.0 — 2026-12-29

Nuvoton's M031 and M032 in depth (phase 34).

- Each of the 38 part numbers has the units, pins and memory of its own; a firmware that uses a unit that its part lacks fails and the report names it. Four more PlatformIO boards.
- New units: flash (with wear), CRC, divider, power-down and waking, RS-485 with a direction pin, flow control, auto-baud, one-wire UART, capture and event counting, PDMA, USCI as a UART, SPI
  master or I2C master. What is left out: `simora docs limits`.
- Scenarios: `drive: {PB5: {hz, duty, pulses}}` puts a square wave on an input of any Renode board; for the M031/M032 also `send: {line: ...}`, `uart_wires`, `pin_wires`, `services.modbus.de`
  and the buses `usci0`, `usci1`.
- Not compared with real hardware.

## 0.1.0 — 2026-12-28

The first number that means something; everything up to phase 33 had 0.0.1.

- Unchanged firmware for the ESP32, S3, C3 (QEMU), C5, C6 (Espressif's esp-emulator, fetched by the user), STM32, i.MX RT1064, nRF52840, Nuvoton M031 and M032 (Renode).
- Scenario files with a twin that must fail, machine-readable reports, the workbench page, PlatformIO's `pio run -t simulate`.
- Installs with `pip install <wheel>`, `simora setup`, `simora init`, without a compiler: Linux on x86-64 and arm64, Windows with WSL2, Macs with Apple chips.
- Not compared with real hardware. What each model leaves out: docs/models.md; limits: `simora docs limits`.
