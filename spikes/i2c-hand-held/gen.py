# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Writes sim/scenario-<board>-{sda,scl}.yaml and their failing twins, which run the driver that waits without a limit."""
from pathlib import Path

HERE = Path(__file__).parent
BOARDS = {"blackpill_f411ce": ("engine: renode\n  platform: stm32:STM32F411CE\n  uart: usart1", "PB4", "PB5"),
          "esp32c3": ("engine: qemu\n  machine: esp32c3", "GPIO6", "GPIO7"),
          "esp32": ("engine: qemu\n  machine: esp32", "GPIO16", "GPIO17")}
STEPS = {"sda": ("The part holds SDA low, as after a reset in the middle of a read", """  - fault: {imu: stuck}
  - expect: {uart: 'SDA was held, free after 9 clocks', within: 200ms}
  - expect: {uart: 'who 68', within: 200ms}
  - expect: {uart: 'nobody|held', absent: true, within: 500ms}
"""), "scl": ("The part keeps SCL low for a while", """  - fault: {imu: stretching}
  - expect: {uart: 'SCL is held', within: 400ms}
  - expect: {uart: 'SCL is held', within: 400ms}
  - expect: {uart: 'who', absent: true, within: 300ms}
  - fault: {imu: none}
  - expect: {uart: 'who 68', within: 400ms}
  - expect: {uart: 'nobody|held', absent: true, within: 500ms}
""")}

for env, (board, sda, scl) in BOARDS.items():
    for line, (what, steps) in STEPS.items():
        for twin in ("", "-fail"):
            build = env + ("_patient" if twin else "")
            (HERE / "sim" / f"scenario-{env}-{line}{twin}.yaml").write_text(
                f"# {what}; the driver {'waits without a limit and stands still: must fail at step 3' if twin else 'goes on'}. Build first: pio run -e {build}\n"
                f"board:\n  name: {env.replace('_', '-')}-i2c-hand-held\n  {board}\n  parts:\n"
                f"    - {{name: imu, model: mpu6050, bus: i2c, pins: {{sda: {sda}, scl: {scl}}}, address: 0x68}}\n"
                f"firmware: ../.pio/build/{build}/firmware.elf\ntimeout: 8s\nsteps:\n  - expect: {{uart: 'who 68', within: 3s}}\n{steps}")
