# Pins checked in the simulator

Written by `python3 checks/pin_matrix.py --table docs/pins.md`; do not edit. Each pin that the workbench offers ran once: as an input
with an interrupt (presses counted), as an output (blinks in its own rhythm), as an ADC input (0.5 to 2.5 V, within 66 mV) and as a PWM
output (1 kHz, frequency and duty). Checked against the formulas, not against real boards. PA8 of the Arduino Zero has no interrupt: not among its inputs.

| Board | Input | Output | ADC | PWM |
|---|---:|---:|---:|---:|
| BlackPill F411 | 24 | 24 | 10 | 17 |
| BlackPill F401CC | 24 | 24 | 10 | 17 |
| Blue Pill F103C8 | 24 | 24 | 10 | 17 |
| ESP32 DevKit | 18 | 18 | 16 | 18 |
| ESP32-C3 DevKitM | 7 | 7 | 4 | 7 |
| ESP32-C3-MINI-1 module | 11 | 11 | 4 | 11 |
| ESP32-C3-WROOM-02 module | 11 | 11 | 4 | 11 |
| ESP32-C5 DevKitC-1 | 13 | 13 | 6 | 13 |
| ESP32-C6 DevKitC-1 | 15 | 15 | 6 | 15 |
| ESP32-S3 DevKitC-1 | 26 | 26 | 16 | 26 |
| ESP32-S3-WROOM-1 module (N8R8) | 29 | 29 | 18 | 29 |
| ESP32-S3-WROOM-1 module (N8, no PSRAM) | 32 | 32 | 18 | 32 |
| i.MX RT1064 EVK | 18 | 18 | 9 | 8 |
| nRF52840 DK | 20 | 20 | 6 | 20 |
| Nucleo-C071RB | 20 | 20 | 10 | 20 |
| Nucleo-F411RE | 39 | 39 | 14 | 22 |
| Nucleo-F446RE | 39 | 39 | 14 | 23 |
| Nucleo-F767ZI (Nucleo-144) | 20 | 20 | 6 | 9 |
| Nucleo-G071RB | 48 | 48 | 14 | 34 |
| Nucleo-G474RE | 40 | 40 | 11 | 33 |
| Nucleo-H743ZI (Nucleo-144) | 20 | 20 | 5 | 13 |
| Nucleo-L432KC (Nucleo-32) | 17 | 17 | 7 | 8 |
| Nucleo-L476RG | 40 | 40 | 14 | 25 |
| NuMaker-M032SE | 20 | 20 | 8 | 20 |
| Seeed XIAO ESP32S3 | 9 | 9 | 7 | 9 |
| Arduino Zero | 21 | 22 | 12 | 18 |
