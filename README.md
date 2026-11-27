# Simora

_Formerly Tezgah._

Run unchanged firmware on a simulated board — microcontroller plus sensors, displays and buses — drive it
with a scenario file and get a machine-readable report. Built for CI and for AI coding agents; works with
any framework (Arduino, ESP-IDF, STM32Cube, Zephyr, Rust). Grew out of [Verino](../verino)'s phase C.

Early stage (S0). What runs today, with Renode 1.17.0 (STM32; PWM and DMA need 1.17, 1.15.3 runs the rest), Espressif QEMU with Simora's patch (ESP32,
build it with `sh simora/engines/qemu-build.sh`) and a Verino checkout:

```sh
export RENODE=/path/to/renode QEMU_XTENSA=/path/to/qemu-system-xtensa VERINO_DIR=../verino VERINO_DRIVERS_DIR=../verino-drivers
sh spikes/bme280/check.sh          # builds the firmware; per engine a passing and a failing scenario
python3 checks/verino_examples.py  # every scenario in Verino's examples and spikes/*/sim, each with its twin
python -m simora check spikes/bme280/scenario.yaml # validate a scenario (schemas/)
python -m simora run spikes/bme280/scenario.yaml   # report in spikes/bme280/.simora/
```

- Design: [docs/design.md](docs/design.md)
- Lessons from Verino: [docs/lessons.md](docs/lessons.md)
- More STM32 chips and other Arm vendors on Renode (research): [docs/renode-platforms.md](docs/renode-platforms.md);
  STM32 boards use platforms generated from stm32-data: `platform: stm32:STM32F411CE` (`python -m simora.stm32gen --list`)
- Plan: [docs/plan/S0.md](docs/plan/S0.md) · status: [STATUS.md](STATUS.md)
- First spike: [spikes/renode-stm32](spikes/renode-stm32) (needs `VERINO_DIR` and `RENODE`)
