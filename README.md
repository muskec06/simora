# Simora

Runs unchanged firmware on a simulated board (microcontroller plus sensors, displays, buses and network), drives it with
a scenario file and writes a machine-readable report. Built for CI and for AI coding agents; ESP32, ESP32-S3 and ESP32-C3
run on Espressif's QEMU (the ESP32-C5 and C6, and the family's own Wi-Fi and Bluetooth LE, on Espressif's esp-emulator), STM32, i.MX RT, nRF52840, Nuvoton M031/M032 and Microchip SAM D21 (Arduino Zero) on Renode. A local web workbench (`simora app`) edits, builds and runs live.

New here: [docs/start.md](docs/start.md), from your own project to a green and a red run in ten minutes.

Nothing has been compared with real hardware yet; `docs/models.md` says how far each device model is proven.

```sh
bash scripts/setup.sh engines        # Python packages, Renode, patched QEMU
. scripts/env.sh                     # paths; expects ../verino and ../verino-drivers
bash scripts/check.sh                # lint and unit tests
bash scripts/scenarios.sh i2c-env    # one spike on every board, each scenario with its failing twin
python -m simora init ../my-project  # a first scenario for a project of your own (docs/init.md)
python -m simora app --project ../my-project  # the same project on the workbench page
python -m simora app                 # the workbench
python -m simora warm all            # optional: build every board's starter project ahead (slow, once)
```

Development: rules in [CLAUDE.md](CLAUDE.md), state in [docs/STATUS.md](docs/STATUS.md), design in
[docs/PROJECT.md](docs/PROJECT.md).

## License

Copyright (C) 2026 Mustafa Keceli. All rights reserved. This is not open-source software: no right to use, copy,
modify or distribute it is granted. See [LICENSE](LICENSE); third-party parts are listed in [NOTICE.md](NOTICE.md).
