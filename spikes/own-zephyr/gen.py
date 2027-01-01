# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Writes the scenarios of this spike: python3 spikes/own-zephyr/gen.py. A board, its platform and console, the pins of Zephyr's sw0 (pressed: low, the F411's too) and led0."""
from pathlib import Path

HERE = Path(__file__).parent
BOARDS = {"nrf52840_dk": ("platforms/cpus/nrf52840.repl", "uart0", "P0.11", "P0.13", 0),   # its LEDs light when low, the EVK's too
          "nucleo_f411re": ("stm32:STM32F411RE", "usart2", "PC13", "PA5", 1),
          "nucleo_g071rb": ("stm32:STM32G071RB", "usart2", "PC13", "PA5", 1),
          "mimxrt1064_evk": ("platforms/boards/mimxrt1064_evk.repl", "lpuart1", "GPIO5_IO00", "GPIO1_IO09", 0)}
CLOCK = {"mimxrt1064_evk": 600000000}   # its clocks are not followed; Zephyr's SysTick runs from the core: CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC

for env, (platform, uart, button, led, on) in BOARDS.items():
    for twin in (False, True):
        release = "" if twin else f"  - drive: {{{button}: 1}}\n"
        (HERE / "sim" / f"scenario-{env}{'-fail' if twin else ''}.yaml").write_text(
            (f"# Failing twin of scenario-{env}.yaml: the button is never released, must fail at step 11.\n" if twin else
             f"# Phase 31/01c: a Zephyr app without Verino: time, a button's interrupt, an LED. Build first: pio run -e {env}\n") +
            f"board:\n  name: own-zephyr-{env.replace('_', '-')}\n  engine: renode\n  platform: {platform}\n  uart: {uart}\n" + (f"  systick_hz: {CLOCK[env]}   # the i.MX RT's clocks are not followed\n" if env in CLOCK else "") +
            f"firmware: ../.pio/build/{env}/firmware.elf\ntimeout: 8s\nsteps:\n  - at: 0\n    drive: {{{button}: 1}}\n"
            "  - expect: {uart: 'START 1\\b', within: 1s}\n  - expect: {uart: 'TICK 1\\b', within: 520ms}\n  - expect: {uart: 'TICK 2\\b', absent: true, within: 350ms}\n"
            f"  - expect: {{uart: 'TICK 2\\b', within: 200ms}}\n  - drive: {{{button}: 0}}\n  - expect: {{uart: 'PRESSED 1\\b', within: 50ms}}\n"
            f"  - expect: {{pin: {{name: {led}, level: {on}}}, within: 10ms}}\n{release}  - expect: {{uart: 'PRESSED 2\\b', absent: true, within: 100ms}}\n  - drive: {{{button}: 0}}\n  - expect: {{uart: 'PRESSED 2\\b', within: 50ms}}\n")
