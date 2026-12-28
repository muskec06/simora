# Changes

The number is `simora/__init__.py`'s; reports, the wheel and `simora doctor` carry it. 0.x: a minor number for every finished phase, a patch number for mends handed out in between;
every wheel that leaves this repository has a number of its own. 1.0.0 waits for the first comparison with real hardware. Scenario files carry a format number of their own (now 1).

## 0.1.0 — 2026-12-28

The first number that means something; everything up to phase 33 had 0.0.1.

- Unchanged firmware for the ESP32, S3, C3 (QEMU), C5, C6 (Espressif's esp-emulator, fetched by the user), STM32, i.MX RT1064, nRF52840, Nuvoton M031 and M032 (Renode).
- Scenario files with a twin that must fail, machine-readable reports, the workbench page, PlatformIO's `pio run -t simulate`.
- Installs with `pip install <wheel>`, `simora setup`, `simora init`, without a compiler: Linux on x86-64 and arm64, Windows with WSL2, Macs with Apple chips.
- Not compared with real hardware. What each model leaves out: docs/models.md; limits: `simora docs limits`.
