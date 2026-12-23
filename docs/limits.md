# Known limits

What the engines and the workbench do not do; per device model see `docs/models.md` ("not modelled"). Read when a
result looks wrong; not at session start.

- QEMU: no Wi-Fi/BT radio (radio-level behaviour such as reconnects and provisioning is not tested); S3 RMT RX,
  ADC2 arbiter, eFuse ADC calibration not modelled.
- ESP32-C6 (esp-emulator, a closed program): a pin sensor inside the emulator hears an edge 2 to 7 us late (measured),
  so parts read with a clock of about 1 us (HX711, 74HC165) are refused; a UART service hears and answers the firmware
  up to 1 ms late; services on UART1 only; no CAN or radio, network only through a W5500; with several parts on one SPI
  bus the firmware must drive chip select as a GPIO. The W5500 example is run by hand, no scenario pair holds it yet.
- nRF52840: no BLE, USB, QSPI, NFC; `vr::Counter`, `vr::Encoder`, `vr::AnalogStream` are not in Verino's nRF52 backend yet: the
  workbench says so before a build. One serial service, on UART1.
- Renode: times pin edges to 1 us, so the duty of a 25 kHz PWM is off by up to 2.5 %; fan tachometer not on Renode; its GDB stub sends one unasked `S05` at start and answers the first step
  after Ctrl-C twice. Firmware built before Verino's WFI delay_ms (2026-12-01) busy-waits; `pio run` picks the change up, and checks/verino_examples.py rebuilds `simora build` firmware itself.
- Chip setup (ChipSetup.cs): on the generated STM32 platforms an I2C or SPI unit without its pins or its clock enable bit reaches no
  part. The chip would time out or hang where this answers with a NACK or 0xFF. Not checked: UART, PWM, ADC, GPIO port clocks,
  open drain and pull-ups; the F767 and the ESP32 family (docs/steps/phase-8).
- nRF52840 chip setup: TWIM, SPIM and UARTE need ENABLE and their PSEL pins, SPIM also the GPIO direction of its pins. Not checked: drive
  strength, the GPIO settings of TWIM and UARTE (demanded only while the unit is off), PSEL written while the unit is on.
- i.MX RT1064 chip setup: LPI2C and LPSPI need their pad multiplexer mode, input select and clock gate. The other units (LPUART,
  FlexPWM, FlexCAN, ADC, GPIO) work without; the root clocks are assumed, not derived from the clock tree.
- STM32C0: no RTC, USB or `vr::sleep`; the Nucleo-C071RB has no morpho map on the workbench.
- STM32G4: ADC1 only (so not A2 of the Nucleo-G474RE), no FDCAN, no high-resolution timer, DAC, comparator or op-amp; no `vr::sleep`
  in Verino yet. The workbench board has no Modbus or modem example yet.
- Keypads model no bounce or ghosting; the multiplexed display does not judge flicker (it reports the refresh
  rate); the 74HC595 does
  not model OE/SRCLR as pins, setup/hold times or QH' cascading. The TM1637's key scan is not modelled (its ACK is
  answered on both engines: QEMU patch 0004, PinParts.cs).
- i.MX RT: conversions take no time and only software triggers are modelled (ImxrtAdc.cs); ws2812 not on the RT. Verino does
  not write the pad multiplexer yet, so its firmware runs here but not on a real EVK. No CAN on the workbench for this board.
- Modem model: from Quectel's notes and the maintainer's EC200U firmware, not from a board. The EG91xN SSL and
  GNSS notes are not public (asked for); open question for a board: does QIACT work after pdpdeact without
  QIDEACT (round 23)?
- Nothing hardware-compared yet (Verino A-12).

