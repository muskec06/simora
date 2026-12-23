# Known limits

What the engines and the workbench do not do; per device model see `docs/models.md` ("not modelled"). Read when a
result looks wrong; not at session start.

- QEMU: no Wi-Fi/BT radio (radio-level behaviour such as reconnects and provisioning is not tested); S3 RMT RX,
  ADC2 arbiter, eFuse ADC calibration not modelled.
- ESP32-C6 (esp-emulator, a closed program): no pin sensors, UART services or workbench yet (phase-6/03b, 03c); no
  network or radio; with several parts on one SPI bus the firmware must drive chip select as a GPIO.
- Renode: fan tachometer not on Renode; its GDB stub sends one unasked `S05` at start and answers the first step
  after Ctrl-C twice. Firmware built before Verino's WFI delay_ms (2026-12-01) busy-waits; `pio run` picks the change up, and checks/verino_examples.py rebuilds `simora build` firmware itself.
- Keypads model no bounce or ghosting; the multiplexed display does not judge flicker (it reports the refresh
  rate); the 74HC595 does
  not model OE/SRCLR as pins, setup/hold times or QH' cascading. The TM1637's key scan is not modelled (its ACK is
  answered on both engines: QEMU patch 0004, PinParts.cs).
- i.MX RT: the ADC pad-to-channel table comes from the Teensy 4 core (RT1062), not verified for the RT1064
  (`IMXRT_ADC` in `engines/renode.py` and Verino's `mcuxpresso.cpp`); ws2812 not on the RT.
- Modem model: from Quectel's notes and the maintainer's EC200U firmware, not from a board. The EG91xN SSL and
  GNSS notes are not public (asked for); open question for a board: does QIACT work after pdpdeact without
  QIDEACT (round 23)?
- Nothing hardware-compared yet (Verino A-12).

