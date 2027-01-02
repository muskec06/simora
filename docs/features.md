# Verino's features checked on every board in the simulator

Written by `python3 checks/feature_matrix.py --table docs/features.md`; do not edit. Each app's numbers are compared with a formula, and its
twin must fail. Nothing here was compared with real hardware.

| Board | timer | pwm set_hz | counter | encoder | analog stream | settings | can | modbus | BLE with a network | rtos | watchdog | light sleep | all together | all with an ADC stream | deep sleep |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlackPill F411 | yes | yes | yes | yes | yes | yes | no | yes | no | yes | yes | yes | yes | yes | yes |
| BlackPill F401CC | yes | yes | yes | yes | yes | yes | no | yes | no | yes | yes | yes | yes | yes | yes |
| Blue Pill F103C8 | yes | yes | yes | yes | yes | yes | yes | yes | no | yes | yes | yes | yes | yes | yes |
| ESP32 DevKit | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| ESP32-C3 DevKitM | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| ESP32-C3-MINI-1 module | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| ESP32-C3-WROOM-02 module | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| ESP32-C5 DevKitC-1 | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | no | yes | yes | yes |
| ESP32-C6 DevKitC-1 | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| ESP32-S3 DevKitC-1 | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| ESP32-S3-WROOM-1 module (N8R8) | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| ESP32-S3-WROOM-1 module (N8, no PSRAM) | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| i.MX RT1064 EVK | yes | yes | yes | yes | yes | yes | yes | yes | no | yes | yes | no | yes | yes | no |
| nRF52840 DK | yes | yes | yes | yes | yes | yes | no | yes | no | yes | yes | yes | yes | yes | yes |
| Nucleo-C071RB | yes | yes | yes | yes | yes | yes | no | yes | no | yes | yes | yes | yes | yes | yes |
| Nucleo-F411RE | yes | yes | yes | yes | yes | yes | no | yes | no | yes | yes | yes | yes | yes | yes |
| Nucleo-F446RE | yes | yes | yes | yes | yes | yes | yes | yes | no | yes | yes | yes | yes | yes | yes |
| Nucleo-F767ZI (Nucleo-144) | yes | yes | yes | yes | yes | yes | yes | yes | no | yes | yes | yes | yes | yes | yes |
| Nucleo-G071RB | yes | yes | yes | yes | yes | yes | no | yes | no | yes | yes | yes | yes | yes | yes |
| Nucleo-G474RE | yes | yes | yes | yes | yes | yes | yes | yes | no | yes | yes | yes | yes | yes | yes |
| Nucleo-H743ZI (Nucleo-144) | yes | yes | yes | yes | yes | yes | yes | yes | no | yes | yes | yes | yes | yes | yes |
| Nucleo-L432KC (Nucleo-32) | yes | yes | yes | yes | yes | yes | yes | yes | no | yes | yes | yes | yes | yes | yes |
| Nucleo-L476RG | yes | yes | yes | yes | yes | yes | yes | yes | no | yes | yes | yes | yes | yes | yes |
| NuMaker-M032SE | yes | yes | yes | yes | yes | yes | no | yes | no | yes | yes | yes | yes | yes | yes |
| Seeed XIAO ESP32S3 | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| Arduino Zero | yes | yes | yes | yes | yes | yes | no | yes | no | yes | yes | yes | yes | yes | yes |

Refused, with these words:

- BLE with a network: vr::ble needs an ESP32 (or the native build for tests)
- can: Arduino Zero has no CAN here: the chip has no CAN controller
- can: BlackPill F401CC has no CAN here: the chip has no CAN controller
- can: BlackPill F411 has no CAN here: the chip has no CAN controller
- can: NuMaker-M032SE has no CAN here: the chip has no CAN controller
- can: Nucleo-C071RB has no CAN here: the chip has no CAN controller
- can: Nucleo-F411RE has no CAN here: the chip has no CAN controller
- can: Nucleo-G071RB has no CAN here: the chip has no CAN controller
- can: nRF52840 DK has no CAN here: the chip has no CAN controller
- deep sleep: vr::sleep is not on the i.MX RT yet (it has no backend there)
- light sleep: ESP32-C5 DevKitC-1: light sleep is not simulated on this board (its emulator restarts the chip); deep sleep is, or use an ESP32-C6
- light sleep: vr::sleep is not on the i.MX RT yet (it has no backend there)
