# Phase 6 / 03c — ESP32-C6: workbench, assistant, examples

**Needs:** 03a (03b for pin sensors).

**Goal:** the C6 is a board like the C3 for the user.

**To do**
- Workbench board with template (simora/appboards.py; the build base has the env already), live session, `BUS_PIN_BOARDS`
  from Verino's board file, a clear message when esp-emu is not installed.
- From 03b: keypad, analog multiplexer and TM1637 (only the workbench wires them) as modes of engines/esp-part/pins.c
  with `arm_keypad`, `arm_amux`, `arm_tm1637`. A part hears an edge 2 to 7 us late: the drivers wait 10 us (keypad), 20 us
  (multiplexer spike) and 5 us per clock edge (TM1637: measure first). 74HC165 and HX711 (1 us) stay refused.
- Two assistant tasks; the driver matrix of 01 on the C6 (checks/driver_evidence.py).
- The C6 env in Verino's examples (pushing to verino needs the owner's word).

**Done when:** a template builds and runs live on the C6 in the workbench; the matrix has a C6 column.

**Result:** the C6 is a workbench board: template, live session in real time, wiring drawing, W5500 and Modbus examples,
and a message before the build when esp-emu is missing or a part cannot work on it. Keypad, multiplexer and TM1637 are
part-module modes. 37 of 39 drivers have a passing run and a failing twin on the C6. Not done: a C6 env in Verino's
examples (owner's word).

**Out of scope:** Thread, Zigbee, Wi-Fi 6 features.
