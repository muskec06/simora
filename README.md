# Tezgah (codename)

Run unchanged firmware on a simulated board — microcontroller plus sensors, displays and buses — drive it
with a scenario file and get a machine-readable report. Built for CI and for AI coding agents; works with
any framework (Arduino, ESP-IDF, STM32Cube, Zephyr, Rust). Grew out of [Verino](../verino)'s phase C.

Early stage (S0). What runs today, with Renode 1.15.3 and a Verino checkout:

```sh
export RENODE=/path/to/renode VERINO_DIR=../verino VERINO_DRIVERS_DIR=../verino-drivers
sh spikes/renode-bme280/check.sh          # builds the firmware, runs a passing and a failing scenario
python -m tezgah run spikes/renode-bme280/scenario.yaml   # report in spikes/renode-bme280/.tezgah/
```

- Design: [docs/design.md](docs/design.md)
- Lessons from Verino: [docs/lessons.md](docs/lessons.md)
- Plan: [docs/plan/S0.md](docs/plan/S0.md) · status: [STATUS.md](STATUS.md)
- First spike: [spikes/renode-stm32](spikes/renode-stm32) (needs `VERINO_DIR` and `RENODE`)
