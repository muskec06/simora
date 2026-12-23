# Phase 6 / 03b — ESP32-C6: pin sensors and UART services

**Needs:** 03a.

**Goal:** what QEMU answers inside the engine works on the C6: DHT, DS18B20, HC-SR04, HX711, keypad, 74HC165, analog
multiplexer, TM1637; GPS, modem and Modbus on UART1.

**To do**
- `arm_wave`, `arm_echo`, `arm_onewire`, `arm_hx711`, `arm_keypad`, `arm_shift165`, `arm_amux`, `arm_tm1637` of
  simora/engines/qemu.py for esp-emu. First measure how soon the adapter can answer an edge: the chip runs on while an
  edge is on its way (a 1-Wire read slot needs the answer within 15 us). If a socket is too slow, look at the
  emulator's own part modules (`--cosim-board`, WebAssembly) before anything else.
- `UartClaim` for UART1 (pads in `board.buses`), the services of simora/services on it.
- The C3's gpio-* and cellular scenarios on the C6.

**Done when:** those scenarios pass on the C6 and their twins fail; what cannot work is named in docs/limits.md.

**Out of scope:** the workbench (03c), Wi-Fi and network services.
