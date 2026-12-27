# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Writes platformio.ini and the scenarios of this spike: python3 spikes/own-stm32/gen.py. A board, its chip, console, crystal, and whether CubeMX's set-up runs from it."""
from pathlib import Path

HERE = Path(__file__).parent
MCU = {"bluepill_f103c8": ("stm32:STM32F103C8", "usart1", 8, True), "blackpill_f411ce": ("stm32:STM32F411CE", "usart1", 25, True),
       "nucleo_l476rg": ("stm32:STM32L476RG", "usart2", 8, False), "nucleo_g071rb": ("stm32:STM32G071RB", "usart2", 8, False),
       "nucleo_g474re": ("stm32:STM32G474RE", "usart2", 24, True), "nucleo_c071rb": ("stm32:STM32C071RB", "usart2", 8, False),
       "nucleo_f767zi": ("simora:stm32f767.repl", "usart3", 8, True), "nucleo_h743zi": ("simora:stm32h743.repl", "usart3", 8, True)}
KINDS = {"cube": "CubeMX's usual clock set-up", "reset": "the clock of the reset, no set-up", "arduino": "the Arduino core's own set-up"}

ini = ["; Simora phase 31/01b, written by gen.py: an app without Verino on every STM32 family of the workbench, with nothing about its clock in the scenario.",
       "[env]", "platform = ststm32", "platform_packages = platformio/toolchain-gccarmnoneeabi@~1.120301.0", "",
       "[cube]", "framework = stm32cube", "build_src_filter = +<cube.c>", "",
       "[arduino]", "framework = arduino", "build_src_filter = +<arduino.cpp>"]
for kind, what in KINDS.items():
    for board, (platform, uart, crystal, from_crystal) in MCU.items():
        if kind == "arduino" and board in ("nucleo_g071rb", "nucleo_g474re"):
            continue   # the core's Serial is LPUART1 on these two, which Simora has no model of yet (01c)
        from_crystal = from_crystal and (kind, board) != ("arduino", "nucleo_f767zi")   # the core runs this one from the HSI
        env = f"{kind}_{board}"
        ini += ["", f"[env:{env}]", f"extends = {'arduino' if kind == 'arduino' else 'cube'}", f"board = {board}",
                *(["build_flags = -DRESET_CLOCK"] if kind == "reset" else [f"build_flags = -DHSE_VALUE={crystal}000000"] if kind == "cube" and from_crystal else [])]
        # the twin's fault: a crystal half as fast as the firmware believes, or a scenario that says a wrong clock
        crystal_twin = kind != "reset" and from_crystal
        for twin in (False, True):
            fault = ((f"  hse_hz: {int(crystal * 0.5e6)}   # the firmware counts on {crystal} MHz\n" if crystal_twin else
                      "  systick_hz: 2000000   # not what the firmware set\n  timer_hz: 2000000\n") if twin else
                     f"  hse_hz: {crystal * 1_000_000}\n" if from_crystal else "")
            head = (f"# Failing twin of scenario-{env}.yaml: the clock is not what the firmware believes, must fail at step 2.\n" if twin else
                    f"# Phase 31/01b: an app without Verino, {what}. Time, two timers and a software reset. Build first: pio run -e {env}\n")
            reset = "" if kind == "arduino" else ("  - expect: {uart: 'TICK 3\\b', within: 600ms}\n"
                                                  "  - expect: {uart: 'START 2 LEFT 0', within: 100ms, new: false}\n  - expect: {uart: 'TICK 1\\b', within: 520ms}\n"
                                                  "  - expect: {uart: 'TICK 2\\b', absent: true, within: 350ms}\n")
            sleep = "  - hibernate: true   # the clock, the reset and its flags must work in the engine that wakes, too\n" if env == "cube_nucleo_l476rg" else ""
            pwm = ("  - expect: {pwm: {pin: PA6, hz: [990, 1010]}, within: 100ms}\n" if kind != "arduino" else "") + \
                  ("  - expect: {pwm: {pin: PA8, hz: [1980, 2020]}, within: 100ms}\n" if kind != "arduino" else "")
            (HERE / "sim" / f"scenario-{env}{'-fail' if twin else ''}.yaml").write_text(
                f"{head}board:\n  name: own-{env.replace('_', '-')}\n  engine: renode\n  platform: {platform}\n  uart: {uart}\n{fault}"
                f"firmware: ../.pio/build/{env}/firmware.elf\ntimeout: 8s\nsteps:\n  - expect: {{uart: 'START 1\\b', within: 1s}}\n"
                "  - expect: {uart: 'TICK 1\\b', within: 520ms}\n  - expect: {uart: 'TICK 2\\b', absent: true, within: 350ms}\n"
                f"  - expect: {{uart: 'TICK 2\\b', within: 200ms}}\n{pwm}{sleep}{reset}")
(HERE / "platformio.ini").write_text("\n".join(ini) + "\n")
