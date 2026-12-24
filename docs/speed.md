# Time to the first run

Written by `python3 checks/first_run.py --table docs/speed.md` on a machine with 4 cores; do not edit. Seconds of the starter project with
the toolchain installed. First build: an empty build store; next to it the parts of that time and the files compiled. One line changed: the
usual build while working. First Wi-Fi project: the MQTT example after that. Start: from the click to the first serial line when the firmware is already built.

| Board | First build | prepare | compile | link | Files | One line changed | First Wi-Fi project | Start |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BlackPill F411 | 6 | 1 | 5 | 0 | 162 | 2.0 |  | 2.8 |
| Nucleo-C071RB | 7 | 1 | 5 | 0 | 127 | 1.8 |  | 3.0 |
| Nucleo-H743ZI (Nucleo-144) | 10 | 2 | 8 | 0 | 193 | 2.7 |  | 3.3 |
| nRF52840 DK | 4 | 1 | 3 | 0 | 72 | 1.6 |  | 3.2 |
| i.MX RT1064 EVK | 4 | 1 | 2 | 0 | 71 | 1.9 |  | 3.3 |
| ESP32 DevKit | 69 | 16 | 52 | 2 | 1086 | 8.7 | 9.4 | 1.6 |
| ESP32-S3 DevKitC-1 | 72 | 18 | 53 | 2 | 1145 | 8.0 | 9.3 | 0.5 |
| ESP32-C3 DevKitM | 73 | 16 | 55 | 2 | 1081 | 7.2 | 7.3 | 0.4 |
| ESP32-C6 DevKitC-1 | 72 | 17 | 54 | 1 | 1160 | 7.7 |  | 0.4 |
