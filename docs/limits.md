# Known limits

What the engines and the workbench do not do; per device model see `docs/models.md` ("not modelled"). Read when a
result looks wrong; not at session start.

- `timing: warn` (the workbench's start): the parts whose busy times are modelled tell a use that is too early. A DS18B20 that is read before its conversion ends is told in both settings (strict: it answers 85 C or the value from before). A DHT that answers with its old value is told in the hint of a
  failed step, and with `timing: warn` when that value is more than 10 s old. Not told: the MFRC522, IIS3DWB, MAX17048. A driver that repeats a read until the SHT3x or SHT4x answers is told although it is right.
- An STM32's clocks follow the RCC registers the firmware writes when the scenario gives no `systick_hz` and no `timer_hz` (engines/ClockTree.cs: SysTick, timers, USARTs,
  I2C and SPI rates; crystal `hse_hz`). With them the scenario's values count, and the report's `clock.note` says where the firmware set others. Not modelled: the switch
  to the HSI on a wake-up from STOP, SysTick from HCLK / 8, H7 units on PLL2 or PLL3. How fast instructions run follows the core's clock (see "CPU speed").
- QEMU: no Wi-Fi/BT radio; a firmware that has one gets a note before the run and in the hint of a failed step (the product's own Wi-Fi and BLE build of these chips runs on esp-emulator, docs/network.md); carrier, glitch filter
  and DMA of the RMT are not modelled, nor the ADC2 arbiter. SPI of two or four data lines and LSB first are not either. The calibration of the S3 and the C3 reads the pin's voltage back; the S3's top code is at 947, 1242, 1713 and 2912 mV (0, 2.5, 6 and 12 dB).
  `board.adc_calibrated: false` is an ESP32 or S3 whose eFuse holds none.
  The ESP32's ADC is a chip with a Vref of 1100 mV: no spread, no noise.
- Tried without Verino: ESP-IDF and Arduino on the ESP32, S3, C3, C5 and C6; Arduino on eight STM32 families, the nRF52840 and the SAM D21; STM32Cube on eight families; Zephyr
  on the nRF52840, STM32F411, G071 and i.MX RT1064; NXP's SDK alone on the i.MX RT1064 (clock tree, UART,
  I2C, PIT, GPIO: spikes/nxp-sdk); Rust (Embassy) once on the F411. Not tried: mbed, libopencm3, esp-hal. An Arduino `delay()` on the nRF52840 reads the RTC all the time: a second of it takes about 9 s here.
- Sleep on the ESP32, S3 and C3: woken by the RTC timer or a pin, not by touch, the ULP or a UART; current is not measured.
- ADC pins that follow a signal: QEMU and Renode; esp-emulator takes one voltage at a time and the check refuses it. No filter, noise or settling of the
  converter; the workbench's meter and capture work the signal out from its formula, at most 50 000 points in a window. On the i.MX RT and the nRF52840 a value belongs to the microsecond the engine's clock shows.
- ADC streams on the ESP32: the I2S0 path gives ADC1 only,
  and the order of the two samples in a word is not modelled. I2S for audio is not modelled.
- Sleep on the C5 and C6 (esp-emulator 1.6.0): the C5's light sleep ends in a watchdog reset (the workbench refuses it); a pin does not end the C6's
  deep sleep, the timer does.
- esp-emulator (ESP32-C5 and C6, and the other chips with `engine: esp-emu`; a closed program): a pin sensor inside the emulator hears an edge 2 to 7 us late (measured),
  so parts read with a clock of about 1 us (HX711, 74HC165) are refused; a UART service hears and answers the firmware
  up to 1 ms late; services on UART1 only; Wi-Fi and BLE as in docs/network.md
  (the access point cannot be switched off, no ESP-NOW); with several parts on one SPI
  bus the firmware must drive chip select as a GPIO. The W5500 examples are held by
  checks/example_stress.py, no scenario pair.
- nRF52840: no BLE, USB, QSPI, NFC. One serial service, on UART1. QDEC without its debounce filter and LED output; a pulse counter's edges raise
  the PORT event too (Renode), so they can wake a light sleep that the chip would sleep through.
- Renode: times pin edges to 1 us, so the duty of a 25 kHz PWM is off by up to 2.5 %; its GDB stub sends one unasked `S05` at start and answers the first step
  after Ctrl-C twice. Firmware built before Verino's WFI delay_ms (2026-12-01) busy-waits; `pio run` picks the change up, and checks/verino_examples.py rebuilds `simora build` firmware itself.
- Chip setup on the STM32 (generated platforms and the F767, which has ADC1 and PWR as on the F4, and of its six wake-up pins PA0 only): a unit whose clock enable bit is clear reads 0 and takes no writes (ClockGate.cs; not the
  RTC and the flash controller), an I2C, SPI or UART signal needs its pin, an ADC pin must be in analog mode (a real chip often still
  converts; the reference manuals demand it). The chip would time out or hang where a bus answers with a NACK or 0xFF. A unit
  whose clock goes off while it runs keeps running. Not checked: port E of the G0B1 (no enable bit in stm32-data), open drain and pull-ups, low-power clock
  gating.
- LoRa (SX1262): a packet between ends with the same settings always arrives; no range, noise, collisions, duty cycle limits, LoRaWAN or FSK. NRESET is not wired. On
  esp-emulator (ESP32-C5 and C6) BUSY rises too late after a command, because the chip does not wait for a bus write, so a command sent while the radio
  is busy is refused on the other engines only.
- CPU speed: the ESP32 family, the nRF52840 and the i.MX RT run a fixed number of instructions per virtual second, whatever clock the firmware set (measured, 4 million register instructions): about 30 million on
  the ESP32, S3 and C3 (QEMU; `icount: 3` gives 125), 160 on the C6 (esp-emulator), and 80 on the nRF52840. An STM32 or a Nuvoton chip follows the clock
  that its firmware sets: Arm's DMIPS for each MHz of the core, whole millions rounded down, at least 1 (so a core on 32 kHz is too fast) and at most the family's speed or 100: STM32C0
  45, G0 60, F103 90 at the top clock. `mips:` fixes the number. Delays and peripherals keep their time; code and interrupts are up to 8 times slower than the chip on the ESP32. Do not judge from a run how
  fast a computation is on the chip.
- Time awake and asleep (`power_time` in the report, scenario key `power_time`; simora/powertime.py): QEMU and Renode; esp-emulator does not tell it. `run` is executed instructions at the
  speeds above, so on the ESP32 family it is an upper bound, up to 8 times the chip's. `radio` is the time an ESP32, S3 or C3 had its network switched on (the Ethernet card that stands for
  Wi-Fi); Bluetooth is not seen, nor that a real radio sleeps between beacons. The RTC wake-up of the STM32F4, F7, L4 and H7 comes 2.3 % early (Renode's RTC counts at 32768 Hz, their LSI at 32000).
- Average current and battery life (`battery` in the report, scenario key `battery`; simora/battery.py): an estimate from data sheets, no measurement, and never compared with one. The seconds of
  `power_time` times the typical current of each state at 25 C (simora/chipdata/currents.yaml, table and page beside each number), peripheral clocks off, at one clock for the whole run; the
  ESP32's own data sheet gives a range for a running CPU: its upper end is taken, for an idle one its lower end. On the ESP32 family code runs longer than on the chip, so the estimate is too high
  there. The radio counts as receiving while the network is on; sending takes three times as much and is not seen. Parts with currents: bme280, bmp280, sht3x, sht4x, ina219, ina226, ads1115,
  lis3dh, ssd1306 (no pre-charge, an ideal charge pump: a floor), sx1262 (LDO only); others appear under `not_known` and count as nothing. Not in it: regulator, flash chip, LEDs and leakage of
  the board, pull-ups, peaks, voltage drop, ageing and temperature of the battery. No i.MX RT, C5 or C6; waiting with the crystal on is not known for the nRF52840.
  In the workbench (tab "Battery") the average runs from 2 s after the start: it means something only over several rounds of the app's rhythm.
- Pins that a firmware set up (simora/pinscan.py: `simora init`, `simora app --project`): as the registers stand after 1 s, or 3 s when no I2C or SPI bus is there by then. Not told: a pin left as the
  reset leaves it (on the F1, F4 and F7 also a plain input without a pull; on the F1 an analog one), ESP32 family: UART RX by name (it shows as an input); i.MX RT: all but I2C.
- Stack depth (`stacks` in the report, scenario key `stacks: {min_left: 512, of: [app]}`; simora/stacks.py): QEMU and Renode, firmware with its ELF file beside it; not esp-emulator, whose RAM
  cannot be read. It is a lower bound: a frame that reserves bytes and never writes them is seen only by what lies below it. Tasks that have ended are not in it, nor stacks in PSRAM. The
  size of a task's stack is known only where the kernel records its end (ESP-IDF; `configRECORD_STACK_HIGH_ADDRESS`). `main` on Cortex-M is start-up and interrupts under FreeRTOS;
  its limit is the end of the static data, or of the heap where newlib's malloc() has taken memory. An app that fills its own stack with 0xA5 looks untouched.
- Lost memory (`heap` in the report, scenario key `heap: {max_lost_per_hour: 0, from: 2s}`; simora/heap.py): QEMU (ESP-IDF's heap) and Renode (newlib-nano's malloc(), as PlatformIO builds
  for STM32, nRF52840 and i.MX RT); not esp-emulator, the large newlib, or FreeRTOS' own heap_1 to heap_5. The time after `from` is cut into five parts, and memory is lost when the low point
  of the bytes in use rises in every one: a leak that comes less than once a part needs a longer run, and a cache that is still filling up looks like a leak until it is full. Which line took
  the memory is not said. A power cut begins the count again. Without the key the report has it from 20 s on.
  The workbench looks once a second, from outside: a stack that overflows and restarts the chip in between is told by the chip's own panic line, not by a note about the stack.
- Code that never ran (`coverage` in the report, scenario key `coverage: {min_percent: 80, ran: [Pump::stop]}` or `simora run --coverage`; `simora coverage a/report.json b/report.json` adds
  runs up; simora/coverage.py): QEMU and Renode, not esp-emulator. By function: one counts as run when its first instruction runs, whatever part of it follows. The functions are those of the
  object files in build/<env>/src, so the build directory must be there. A function that the compiler put into its caller is not in the list (only the caller is), nor are templates of
  Verino or the standard library; one that nothing calls is under `not_linked`. No firmware built with link-time optimisation. Not a certified tool.
  Lines (`lines`, `min_lines_percent`, `--lcov FILE`) need debug information: `build_src_flags = -g`, which leaves the code as it is. They are exact when the app's own files are compiled with
  -O0 (`lines_exact`; equal to gcov's, checks/coverage_lines.py): the switch labels have no code and are missing. In a release build about half of the lines are not known (`unsure`), and
  a line can be wrong where the optimiser moved code ahead of its branch: 1 of 38 with the nRF52840's GCC 7, none with the others tried. No branches, no counts (lcov gets 1 or 0).
  The workbench shows the same beside the editor's lines, of the release build; "Make the lines exact" builds with -O0, which is not the app that ships: slower, more stack, other timing.
  After an update over the air the marks stay those of the version before it.
- ESP32-C3 on QEMU: the cycle counter goes on through a software reset, where the chip starts at 0, so the times in ESP-IDF's log lines jump after a restart; `expect`, `at` and
  the report use the run's own time.
- Two cores (ESP32, S3): QEMU runs them in turn, 100 us each, and they share the instructions of a virtual second: when both compute, each has half (15 million with the default,
  125 with `icount: 2`). A firmware that samples on one core and computes on the other needs `icount: 2` or lower; it takes 1.5 to 3 times the wall time (measured, spikes/two-cores).
- Inputs that follow a signal (`x_mg: {sine: ...}` or `{file: ..., rate_hz: n}`, simora/signals.py): a part reads the value of the moment its transfer begins, a part that nobody
  talks to follows once per slice (0.1 s at most). A file's sample holds until the next one, without interpolation.
- A saved project keeps slider values, knobs and signals, not what is held for a moment (buttons, keys, turns, a touch), pins driven by hand, faults, the
  modem's, meter's or phone's state, or the flash. Its `sim/scenario.yaml` is there where the real board's build runs in the simulator: not for apps with
  Wi-Fi, BLE or updates, and not on the i.MX RT; motors, tanks and multiplexer voltages are the page's alone.
- Updates over the air in the workbench: ESP32, S3 and C3, apps with ESP-IDF's OTA over plain HTTP, slots of 1 MB, not together with Bluetooth; "half way" is the middle of the image. Not on the C5 and C6
  (esp-emulator writes its flash file when it ends; scenarios can, spikes/update). An ESP32, S3 or C3 app with a
  network keeps real time (checks/net_pace.py) as long as the computer can: at most 0.1 s that it fell behind is made up for.
- IIS3DWB: samples at 26.667 kHz without the part's filters, so a tone above 6.3 kHz is not damped and one above 13.3 kHz folds back. What it says in the first 10 ms after power-down is a
  stand-in (an even rise); the data sheet only says that it is not valid. Wall time at the full rate (measured, spikes/vibration): 0.9 s per virtual second on the ESP32-S3 (QEMU,
  `icount: 2`), 11 s on the STM32F411 (Renode).
- Flash size (ESP32 family): what the bootloader's image header asks for, at least the usual board's (4 or 8 MB), at most 16 MB. That the board really has it is not checked.
- `drive: {PB5: {hz: 440, duty: 0.3, pulses: 100}}` puts a square wave on an input of any Renode board, from the moment of the step (high first, 0.5 without `duty`, without end without `pulses`); `drive: {PB5: 0}` ends it. Edges are exact to 1 ns of virtual time; an interrupt sees them at an instruction. Tried on the M031, STM32F411 and nRF52840. A pin that a part of the board sits on takes no wave.
- `pin_wires: [[PB5, PB4]]` (board, M031/M032): a wire on the board from one pin of the chip to another, one direction.
- TIMER0 counting events for TIMER1 (inter-timer trigger): by the manual's figure 6.7-7 the time runs from the first event to the last, one period less than the number of events; Nuvoton's sample reckons with all of them and reads 10100 Hz for 10000.
- M031/M032 UARTs: `send: {line: {uart: 1, bytes: [1], baud: 57600, ninth: 1}}` puts bytes on RXD with their own bit time and a ninth bit; the UART samples every bit in its middle, so a wrong rate gives wrong bytes, parity and framing errors. What the console and the services send always has the receiver's rate and good parity. `uart_wires: [[1, 2]]` (board) joins two UARTs of the chip, nRTS and nCTS too.
- PDMA of the M031/M032: a transfer takes two clocks of HCLK (a read and a write) because the manual gives no time; a burst moves in one go. SA and DA keep what was written while the channel works, TXCNT counts down. PWM capture of both edges begins with the edge that CAPORD names; a reload of the counter at an edge takes no clock here, so Nuvoton's 1 MHz sample reads 1020 ns.
- `pin_wires` from SPI's MOSI to its MISO gives back what is sent (when no part is on the bus); for a UART to itself write `uart_wires: [[1, 1]]`.
- USCI of the M031/M032: write `usci0` or `usci1` as `board.uart`, as the bus of a part (one with `address` is on I2C: DAT0 is SDA, CLK is SCL; one with `cs` on SPI; not both on one unit), as the `uart` of a service (Modbus without `de`, GPS, modem) or of `send: {line}`, and in `uart_wires`. Two received words fit; the receiver takes a word in the middle of its stop bit. Words to a part have 8 or 16 bits. Where the manual leaves it open: nRTS rests high without RTSAUTOEN and RTSAUDIREN; with RTSAUDIREN it is active while a word goes out (as Nuvoton's RS-485 samples use it; the register's text says the opposite); TXENDIF comes after every word; a word written while TXFULL replaces the one that waits. After an I2C STOP together with STA the START waits until STORIF has been cleared; a part with a 10-bit address does not exist here, so its first byte gets a NACK.
- SAM D21 (`samd21:ATSAMD21G18A`, Arduino Zero): `board.uart`, `parts[].bus` and the `uart` of a service take `sercom0` to `sercom5`; pins are PA0 to PB31. Written from the data sheet (Atmel-42181G), no byte
  compared with a chip. Oscillators are stable and registers synchronised at once; the chip's own USB, touch (PTC), I2S, the analog comparator, PAC write protection (said in the engine's log), SERCOM
  slaves, LIN, IrDA and the periodic events of the RTC are not modelled; on the TCC no dead time, swap, RAMP2, dithering, recoverable faults and circular buffers. The ADC is ideal; a block that the DMAC
  moves as a whole takes four clocks a beat (an assumption: the data sheet gives no time). While a sketch does nothing but wait in `delay()`, SysTick reads let a little time pass: the wait may end up to
  1.5 % and 30 us late. The core runs 2 instructions in 3 cycles, which makes Arduino's `delayMicroseconds()` right; `pulseIn()` counts turns of a loop that takes longer on the chip (13 cycles, by the core's own comment) and so reads a quarter too much here: take `micros()`. `supply` cannot go below 1.5 V, where the chip's power-on detector would act (0.99 V): take the power away with `power: cycle`. A sketch that prints on `SerialUSB` shows nothing: use `Serial` (the Zero's programming port) or a UART.
- Auto-baud of the M031/M032 comes out low, by the manual (figure 6.13-3, the same in the M451's): the clocks of one bit go into BRD as they are, and the divider is BRD + 2. At 48 MHz that is -0.2 % at 57600 (57485), -0.3 % at 115200, -3.6 % at 921600, -5.9 % at 1.5 Mbaud. Up to about 460800 this breaks nothing; above it a failure says so. Not compared with a chip: UART_AutoBaudRate on a board at 921600 should print 888888; 923076 would mean that the chip takes the 2 off.
- `services.modbus.de: PA0` (ESP32, S3 and C3, STM32, nRF52840, i.MX RT1064, SAM D21, M031/M032; not the C5 and C6) puts an RS-485 transceiver between UART and meter: a byte sent with DE low is lost, one cut off by DE arrives broken, an answer while DE is high is lost, and the meter waits 3.5 characters. Without `de` the bus has no direction. Reflections, bias and two talkers at once are not modelled.
- `baud: 9600` on a service of a UART (`modbus`, `gps`, `modem`; the same boards, not on the USCI) gives the other side a rate of its own: every bit is looked at in its middle, so up to about 5 % goes well and
  beyond it bytes come broken both ways (framing error on the chip; the service drops them) and the report names both rates. Without `baud` the other side understands every rate. Bytes in a row are
  looked at one by one; `AT+IPR` changes nothing. The workbench's Modbus meter is set to 9600.
- UARTs: on the STM32, nRF52840, i.MX RT1064, SAM D21, M031/M032, ESP32, S3 and C3 each byte takes its frame time both ways (phase 44), the FIFO has the chip's size, and a byte that
  finds it full is lost (overrun). On the C5 and C6 bytes take no time and none is lost. The i.MX RT's LPUART clock follows CCM_CSCDR1 (80 MHz of PLL3 after a reset, or the crystal), not the PLL's own registers. The i.MX RT's eDMA serves the LPUARTs; the requests of its SPI, I2C, ADC and timers are not connected, a transfer takes no time, and minor loop offsets and the periodic triggers are told as not modelled. Not modelled: break, mute mode, half duplex, CTS and RTS (but on the M031), auto-baud and
  waking from STOP by a byte on the STM32; on the ESP32 family flow control, the RS-485 mode that works DE through RTS, UHCI and UART wake-up.
- Typing on the console (`send: {serial: "text\n"}`): UART0 of the ESP chips, the board's `uart` on Renode. Bytes that are sent together come one after another without a pause, as from a program;
  with `uart: usb`, the USB unit of the C3, S3, C5 and C6 (`Serial` of most Arduino boards with these chips) or of an STM32.
- The USB serial unit of the ESP32-C3 and S3 (`board: {uart: usb}`, phase 45): packets of 64 bytes, fetched 30 us after they are ready and at 12 Mbit/s, its interrupts, start-of-frame
  packets and IN tokens once a millisecond. The step `usb` says what is on the cable: `plugged` (a terminal has the port open), `closed` (a computer without one), `unplugged` (a charger).
  The cable is there from the chip's start, without the time of a computer that finds a new device. Not modelled: JTAG, the PHY and its pull-ups, the reset by DTR and RTS, the OTG unit of the S3 (`ARDUINO_USB_MODE=0`, TinyUSB).
  On the C5 and C6 esp-emulator shows the unit's console; its computer is always there, so the step `usb` is refused and typed bytes come without a time.
- The full-speed USB unit of an STM32 as a device (`board: {uart: usb}` with `platform: stm32:<CHIP>`): the OTG unit with FIFOs of the F4 and L476 (Stm32Otg.cs) and the unit with a packet memory of the
  F1, L432, L452, G4, G0B1 and C071 (Stm32UsbFs.cs). At the other end (UsbComputer.cs) a computer resets the bus 100 ms after the pull-up, reads the descriptors, sets 115200 8N1, DTR and RTS, as
  Linux does for a CDC port, and fetches packets at 12 Mbit/s. It wants 48 MHz within 0.25 % and, on the F4 and L4, PA11 and PA12 with AF10; the failure names what lacks. Tried with STM32duino on
  eight chips and with TinyUSB on the F411 and F103, not with CubeMX; the L452 not at all. Not modelled: host mode, VBUS sensing, the high-speed unit, isochronous transfers, two buffers of an IN endpoint,
  remote wake-up, CRS, other classes than CDC; on the F1 the resistor at D+ counts as there as soon as the unit is on. The F7 and H7 have no USB unit here.
- Flash life from the bytes written (`flash_fill`, with `flash_years`; simora/flashfill.py): for a run without three erases of a sector, and the only way on esp-emulator, where only
  the whole run is known, its start included. Outside the ESP32 family the scenario says the size of the store (`flash_store`). It takes a store that goes round evenly.
- Flash wear (`flash_wear` in the report, scenario key `flash_years`): sector erases are counted on Renode and QEMU, not on esp-emulator; not mass erases, not external
  parts (W25Q, EEPROM). The life is the data sheet's cycles times the time between erases in this run, so the run must be longer than two rounds through the
  store: until a sector was erased three times the report says "not known". A flash that wears out does not fail here.
- The ESP32-C3's cycle counter follows the clock that the firmware sets (80 or 160 MHz, or the crystal divided); how fast its instructions run does not (see "CPU speed").
- A DS18B20 is found by a search (Search ROM); more than one on a line is not modelled.
- An input that neither the scenario nor a part drives follows its pull-up: 1 with it, else 0 (a chip's floating input can read either). From the first `drive:` on, the scenario says the level, also against the
  resistor. ESP32, S3, C3, STM32, i.MX RT1064, nRF52840, SAM D21 and Nuvoton (spikes/pulls); only for pins in input mode, not for those of a unit (a UART's RX, a timer's input), and not the pulls that some pins have right after a
  reset, before the firmware sets them. On the C5 and C6 such an input always reads 1. The i.MX RT's pad keeper (PKE without PUE) holds no last level: such an input reads 0.
- Known Arduino libraries that were run as they are: docs/libraries.md, which also names those that do not build or do not run on a chip either. A part that refuses a byte of a write (the reset of a MAX17048) does so on every board (spikes/refused-byte; the M031's USCI: spikes/nuvoton refused.c); the write ends there.
- I2C clock rate: a part does not acknowledge above its data sheet's clock (10 % tolerance, 20 % at 400 kHz: the registers do not hold the time of the edges; hint, and `i2c_clock` in the report) on QEMU, STM32 and nRF52840; not on the i.MX
  RT1064, on esp-emulator, or behind a TCA9548A. One slow part should slow its whole bus; only the part that is addressed is checked. On the bench many 100 kHz parts answer at
  400 kHz all the same.
- A missing SPI part ("spi1: the firmware talks with PA4 low and no part is there") is worked out: of the pins that no part has, the one that was low for the most of
  these bytes. On a bus with parts, bytes without any such pin are not told. SPI by hand without a part is not heard. On esp-emulator (C5, C6) a bus is heard only when
  `board: buses:` has its pins (`simora init` writes them), and a bus with parts once the firmware has driven every part's chip select as a GPIO; a select that the SPI unit drives itself is named too.
- Software SPI (`bus: spi` with `pins`): the answer is on MISO at the clock's edge, without the part's output delay, and the clock's rate is not compared with the
  data sheet (an instruction's time is not the chip's). Interrupt lines of such a part change between time slices. Not on esp-emulator (C5, C6): it hands a pin change to a part 2 to 7 us late.
- Software I2C (`bus: i2c` with `pins: {sda, scl}`): the part changes SDA at the falling edge of SCL, without its data hold time, and never stretches the clock. The clock's rate is not
  compared with the data sheet. The fastest that was tried works: without any wait between the edges, 763 kHz on an STM32F411, 681 kHz on an F103, 1.37 MHz on the nRF52840, 93 kHz
  on the ESP32 (Arduino's pin functions). A second master is not there. Not on esp-emulator (C5, C6), for the same reason.
- SPI clock rate: compared with what the part takes on QEMU, on STM32 and nRF52840 (strict boards; the part then answers one bit late, the hint and the report's `spi_clock` say why).
  Not on the i.MX RT1064 and not on esp-emulator. Displays (ST7789, ILI9341) have no limit: most boards run them faster than their data sheet. On an STM32 the clock is the one that the
  firmware sets.
- STM32 STOP (Renode): a timer that the app left running goes on and its interrupt ends the sleep; on the chip its clock stops. Stop timers before vr::sleep::light.
- ESP32-C3 (no PCNT) and i.MX RT1064: Verino counts pulses and encoders by interrupts, 4 pins and 2 encoders at most; no rate is given, none was measured on a board.
- STM32F767 and STM32H743 (Cortex-M7): caches are not modelled. Verino keeps the data cache off; firmware that turns it on and forgets to clean a DMA buffer passes here.
- `clock: {millis_turns_in: 3s}` starts the firmware as after 49.7 days by writing HAL's `uwTick` or Verino's `g_ms` and `g_us_off` when main() begins on Renode
  boards (firmware with symbols), and on the ESP32, S3 and C3 through the counter of esp_timer when the chip starts, so main() begins a few 100 ms later.
  FreeRTOS's own tick starts at 0 (Verino's times do not use it). A `vr::Every` that is made with such a clock comes due at once, or
  up to one period late just after the turn; on a board it was made weeks before. Not on the ESP32-C5 and C6 (it would take a breakpoint through esp-emulator's GDB port).
- Faults (`fault: {part: unplugged | noisy | stuck | stretching | none}`) work on I2C and SPI parts. `stuck` (SDA held low until nine clocks came, the most a real part can wait for) and `stretching`
  (SCL held low until `none`, no clock frees it) are for I2C parts on all boards but the C5 and C6, on the chips' own units and by hand. The line falls at once, between two transfers.
  `{mode: stretching, after_bytes: 2, for: 3ms}` holds SCL after the address and so many bytes of a transfer on the chip's own unit, once in each, for the time given or without an end. Never in the middle
  of a byte; SDA not inside a transfer; with the DMA of an STM32 not tried. On a unit a START waits. Its own time-out ends that on the ESP32, S3 and C3 (I2C_TIME_OUT_REG, 13 ms at most on
  the ESP32) and the M031 (I2C_TOCTL); the STM32's TIMEOUTR and SMBus time-out and the i.MX RT's PINLOW are not modelled, the nRF52840 has none (its specification does not say what TWIM does with a held
  line: here the START waits). With SDA low the units of the ESP32 family read the bus as busy and lose the arbitration of a START. Not covered: shorts, a part whose supply sags, a refused data byte (only
  the address phase is refused), parts on plain pins (use `drive` and `analog`). An unplugged part's outputs go to their level after power-up.
- The supply of an STM32 (`supply: 2.6`, 1.5 to 3.6 V): the programmable voltage detector with EXTI line 16, the power-down reset with the flags of a power-on,
  and the ADC against the new VDDA. Levels are the data sheets' typical ones; the brown-out levels of the option bytes (off, or the power-down level, as delivered), the PVD's input pin,
  the analog detectors (PVM, AVD) and the filters are left out. The C0 has no such detector. RAM keeps its content, and a voltage at an analog pin stays what the scenario set:
  a divider from the same supply has to be moved with it. A flash write at a voltage that the chip does not allow for its width (F4, F7) is not refused.
- The supply of the ESP32, S3 and C3 (`supply: 2.4`): the brown-out detector with its interrupt, its reset and, on the S3 and C3, the reset of the whole chip that
  ESP-IDF's bootloader sets. Levels are the typical ones of ESP-IDF's Kconfig, without hysteresis (none is published). Not modelled: the voltage at which the chip stops
  altogether (none is published: use `power: cycle`), the ADC (it does not follow the supply), flash trouble at a low voltage. The ESP32-C5 and C6 have no such step: esp-emulator has no supply.
- The supply of the nRF52840 in normal voltage mode: the power-fail comparator with its event, interrupt and 50 mV of hysteresis, the flash controller that writes nothing while it warns,
  the brownout reset at 1.6 V (typical) and the SAADC's VDD. Not modelled: VDDH, the comparator as a PPI source.
- Power cut (`power: cycle`): the supply drops and returns at once, between two flash operations of the chip (a program or erase that has begun is
  completed; on a chip its content is open). Bytes of a 24LC256 inside their write cycle are lost. Not covered: brown-out, slow ramps, how long
  capacitors hold, a modem's or another service's own supply (it stays on). RAM means nothing
  afterwards, as after every power-up (`board: {ram: zero}` turns that off), but on the ESP32-C5 and C6 it is zero (esp-emulator). What a chip really
  holds there, often a part of the old content, is not modelled.
- STM32H743: single core; its clocks follow PLL1 alone. ADC1 (and ADC3 for VREFINT), no ADC2; CAN is Renode's MCAN, which takes frames without
  its kernel clock; flash writes are not checked for the 32-byte unit or its ECC; STOP leaves the PLL on; no cache effects, no Ethernet, USB, BDMA or MDMA use.
- ESP32, S3 and C3 chip setup (QEMU patch 0012): I2C needs SCL and SDA on pins through the GPIO matrix, SPI its clock and data lines through
  the matrix or on the IO_MUX pins, inputs their input enable; GPIO34 to 39 of the ESP32 drive nothing. Forgiven: I2C without
  pull-ups (measured; the chip's own are weak and a scenario does not say whether the board has resistors, so check the
  schematic). Not checked: an I2C pin that is not open drain, a unit's clock gate, UART and TWAI pins, the ESP32-C5 and C6 (closed emulator).
- SPI clock mode (phase 22/03): a transfer in a mode that the part's data sheet does not list arrives one bit late, both ways, and the report names the
  modes. Where a data sheet only draws the edges, a part that samples on the rising edge takes modes 0 and 3. Not checked on esp-emulator
  (C5, C6): it does not tell the mode. A board can do something else in a wrong mode: near the edges the bits are a matter of nanoseconds.
- nRF52840 chip setup: TWIM, SPIM and UARTE need ENABLE and their PSEL pins, SPIM also the GPIO direction of its pins. Not checked: drive
  strength, the GPIO settings of TWIM and UARTE (demanded only while the unit is off), PSEL written while the unit is on.
- i.MX RT1064 FlexSPI2 and its flash: IP commands for erase, program and status; no timing (never busy), pads or DMA; a read or fetch during an operation is not caught. An image that runs from flash starts at the entry of its image vector table; the boot ROM and the other headers are not simulated.
- i.MX RT1064: no `vr::sleep` (T-029).
- i.MX RT1064 chip setup: LPI2C and LPSPI need their pad multiplexer mode, input select and clock gate. The other units (LPUART,
  FlexPWM, FlexCAN, ADC, GPIO) work without. SysTick, the cycle counter and the PIT follow the clock tree from the firmware's first write to it (ImxrtRegs.cs;
  `systick_hz` and `pit_hz` of the board win); before that they run at 72 and 24 MHz, not at what the boot ROM leaves. The roots of LPI2C, LPSPI, FlexCAN, FlexPWM and ADC are assumed. CCM and PLL reset values are not looked up: most read 0.
  NXP's own drivers run for the clocks, LPUART, LPI2C, PIT, GPIO, ADC1, FlexPWM, FlexCAN and WDOG1 (spikes/nxp-sdk). Not yet: LPSPI with its own chip select (PCS) or by interrupt, GPT2, the SNVS clock.
- STM32 RTC v3 (G0, G4, C0): alarm A without its date, no alarm B, time stamp or tamper. STM32C0: the Nucleo-C071RB has no morpho map on the workbench.
- STM32G4: ADC1 only (so not A2 of the Nucleo-G474RE); FDCAN with classic frames only (Stm32Fdcan.cs: no bit timing, errors or bus-off); no high-resolution timer, DAC, comparator or op-amp.
- ESP32 family through ESP-IDF's drivers (docs/drivers.md, the rows that ran): transfers take no time on QEMU. LEDC fades are the simple ones of the ESP32, S3 and C3
  (one range; the C5's and C6's gamma ranges are esp-emulator's); a fade that goes on past an update of its channel was not tried. Not tried: I2C and SPI slave modes, 10-bit
  addresses, dual and quad SPI, a UART's DMA (UHCI), the ADC's filter and monitor. On esp-emulator a chip select that the firmware drives as a GPIO, never high before, and
  more than 5 us before the first transfer (30 us in the slots 3 to 5 of the controller, which ESP-IDF gives such devices first) is taken for the controller's own.
- Arduino (docs/drivers.md, the rows that ran). STM32H7: Adafruit GFX 2.0.1 does not compile (`'GPIO_TypeDef' has no member named 'BRR'`, in the core's own
  `portClearRegister()`); drawing without it works. nRF52840: the core has one UART, `Serial`; `analogWrite` runs at 62.7 kHz (255 counts of 16 MHz), of
  which a scenario sees whole microseconds (6 % of its duty); SPI and
  `analogWrite` work only after `pinMode(pin, OUTPUT)` for SCK, MOSI and the PWM's pin, which the core leaves out and the data sheet asks for: the hints say "chip
  setup: spi2: no pin carries SCK, MOSI" and "pwm0: P0.14 is an input (GPIO direction)". Not tried: Wi-Fi and BLE libraries, USB.
- The cycle counter `DWT->CYCCNT` (Renode: M3, M4, M7) counts virtual time at the core's clock; it counts without `DEMCR.TRCENA` too, which a chip asks for.
- STM32 through ST's HAL (docs/drivers.md, the rows that ran): transfers on SPI and by DMA take no time. I2C: the address takes its clocks, data bytes come at once and their time is owed to the next address, without the time of the edges
  (spikes/i2c-time); a refused I2C address takes longer (25 us, 100 us in standard
  mode); ADC sequences and continuous mode take 10 us a conversion whatever the sampling time and the clock, and have no overrun; a timer's DMA requests come at the
  update, one a period. Not there: slave modes, SMBus and PEC, SPI CRC, injected conversions, the analog watchdog, DMA bursts of a timer (DCR, DMAR), double-buffer DMA.
  The workbench board has no Modbus or modem example yet.
- Keypads model no bounce or ghosting; the multiplexed display does not judge flicker (it reports the refresh
  rate); the 74HC595 does
  not model OE/SRCLR as pins, setup/hold times or QH' cascading. The TM1637's key scan is not modelled (its ACK is
  answered on both engines: QEMU patch 0004, PinParts.cs).
- i.MX RT: conversions take no time and only software triggers are modelled (ImxrtAdc.cs); ws2812 not on the RT. Verino
  routes its pads since its change note 0026; no EVK has run it. No CAN on the workbench for this board.
- Nuvoton M031/M032 (Numicro.cs, Renode): each part has the units and pins that the manual gives it (an M031FB0AE has two timers and no BPWM). Modelled are SYS, CLK, GPIO, UART, TIMER, WDT, I2C0/1, SPI0, QSPI0 (masters), USCI0/1 (UART, SPI master or I2C master), ADC, PWM0/1, BPWM0/1, PDMA, FMC, CRC, HDIV, RTC, ACMP0/1. Oscillators and the PLL are ready at once; `CPURST` restarts the whole chip (RAM is kept). Not there, and said in the log when used: de-bounce of the timers' pins, the PWM units' brake and counting of timer events, IrDA, LIN, the PDMA requests of I2C, the USCI as an SPI slave, in half duplex, as an I2C slave or monitor, and waking by its I2C address;
  All other units only keep what is written. SYS_PDID has only the digit of the flash size that Nuvoton's header names, the unique IDs are made up. CONFIG0 is taken as erased. WDT_CTL's reset value: the
  manual gives two (0x800 and 0x700), 0x800 is used. The GPIO units' clock (none on this chip) and the pins' drive strength are not looked at.
  I2C as a slave, general call, SMBus, 10-bit and clock stretching; SPI as a slave, half duplex, receive only, I2S, word sizes that are no whole bytes; QSPI with two or four data lines
  (one line works; the package's two flash samples use more). A line of I2C rests high without a pull-up in the scenario; SDA held low is seen by the unit as a busy bus.
- Its power-down (SLEEPDEEP, PDEN, WFI) stops HXT, HIRC, PLL and the bus clocks. GPIO, the timers and the watchdog on LIRC or LXT, the UART (nCTS, data, FIFO threshold and pause) and the USCI as a UART (nCTS, data) the RTC (alarm, tick), the comparators and the brown-out detector wake it; an address on
  I2C and USB do not yet. Waking takes no time (12 us on the chip, data sheet table 8.3-8). A transfer of SPI, I2C or the ADC that is under way when the chip falls asleep ends as if it
  were awake. The manual does not say what WFI does while a wake flag is still set, only that the chip cannot enter power-down again: here it idles. Currents are the data sheet's typical ones for parts with up to 128 KB.
- Its comparators see the voltages that the scenario puts on PA10, PA11 and PB2 to PB13, and a pin of the chip wired to them (`pin_wires`) as 0 V or VDD. Typical values: band gap 1.23 V, 90 mV of hysteresis
  (the data sheet allows 40 to 140 mV), no offset (10 mV typical on the chip). They answer at once; the filter's samples count for nothing, and a signal from a formula or a file is looked at every 50 us.
  The calibration always succeeds. Their output does not brake the PWM units.
- Its supply follows the step `supply` (1.5 to 3.6 V): brown-out detector, low voltage reset and the ADC with its band gap. Levels are the data sheet's typical ones (2.0, 2.5, 1.6, 1.7 V; 1.23 V); respond times,
  the de-glitch and the hysteresis are left out. The manual says both that writing BODIF clears it and that the interrupt stays while the voltage is low: here the flag counts, set when VDD goes through the level.
  The RTC starts at once and counts while RTCCKEN is on, so it stands still between a reset and the firmware's start of its clock. A date or time that is no BCD is refused; the chip would take it. No 1 Hz output on CLKO.
- Its flash controller takes the data sheet's typical times (20 ms a page, 60 us a word), during which the CPU stands still unless it runs from RAM; an interrupt that would fetch from the flash
  meanwhile is not stopped then. Not there: a start from LDROM, the vector page remap, the two banks' address model, the SPROM's secured mode and the FMC interrupt. A bank erase takes a page's time.
  A power cut falls between two operations: an erase cut in half leaves a clean page here, on the chip anything.
- Its ADC converts without noise or error against 3.3 V; no band-gap channel, STADC pin; the manual gives no time for the calibration (16 conversions here). Its PWM has no
  brake, capture or counting of timer events; an output that is switched off reads low; edges come on whole microseconds (Renode), so 240 kHz shows a duty of 25, 50 or 75 %.
- Modem model: from Quectel's notes and the maintainer's EC200U firmware, not from a board. The EG91xN SSL and
  GNSS notes are not public (asked for); open question for a board: does QIACT work after pdpdeact without
  QIDEACT (round 23)?
- Nothing hardware-compared yet (Verino A-12).

