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
       "[env]", "platform = ststm32@20.1.0", "platform_packages = platformio/toolchain-gccarmnoneeabi@~1.120301.0", "",
       "[cube]", "framework = stm32cube", "build_src_filter = +<cube.c>", "",
       "[hal]", "framework = stm32cube", "build_src_filter = +<hal.c>", "",
       "[arduino]", "framework = arduino", "build_src_filter = +<arduino.cpp>"]
for kind, what in KINDS.items():
    for board, (platform, uart, crystal, from_crystal) in MCU.items():
        if kind == "arduino" and board in ("nucleo_g071rb", "nucleo_g474re"):
            uart = "lpuart1"   # the core's Serial on these two, on the same pins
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

# Phase 31/02a: every bus through ST's HAL, polled, by interrupt and by DMA (src/hal.c). The twin's fault is in another bus from board to board.
PA0, PA1 = 1.0, 2.0   # V
COUNT = {v: round(v / 3.3 * 4095) for v in (PA0, PA1)}   # 12 bit, VDDA 3.3 V
TWIN = {"i2c": "the EEPROM answers at 0x51, the firmware asks 0x50", "spi": "the flash hangs on another chip select",
        "uart": "another text arrives than the firmware waits for", "adc": "the pin has 1.5 V", "pwm": "the timers run at half the clock that the firmware set"}
FAULT = {"bluepill_f103c8": "i2c", "blackpill_f411ce": "spi", "nucleo_l476rg": "uart", "nucleo_g071rb": "adc", "nucleo_g474re": "pwm",
         "nucleo_c071rb": "i2c", "nucleo_f767zi": "spi", "nucleo_h743zi": "uart"}
for board, (platform, uart, crystal, from_crystal) in MCU.items():
    env = f"hal_{board}"
    ini += ["", f"[env:{env}]", "extends = hal", f"board = {board}", *([f"build_flags = -DHSE_VALUE={crystal}000000"] if from_crystal else [])]
    for twin in (False, True):
        bad = FAULT[board] if twin else ""
        row = lambda bus, how, says="ok", within="1s": f"  - expect: {{uart: '{bus} {how} {says}\\b', within: {within}, new: false}}\n"   # noqa: E731
        steps = "".join(row("I2C", how) for how in ("POLL", "IT", "DMA")) + "".join(row("SPI", how) for how in ("POLL", "IT", "DMA"))
        for how, text in (("POLL", "polled__"), ("IT", "by_intr_"), ("DMA", "with_dma")):
            steps += f"  - expect: {{uart: 'UART {how}\\?', within: 1s, new: false}}\n  - send: {{serial: '{'anything' if bad == 'uart' else text}'}}\n  - expect: {{uart: '{text}\\b', within: 1s, new: false}}\n" + row("UART", how)
        steps += "".join(row("ADC", how, f"{COUNT[PA0]}") for how in ("POLL", "IT")) + row("ADC", "DMA", f"{COUNT[PA0]} {COUNT[PA1]}")
        for how, duty in (("POLL", 25), ("IT", 50), ("DMA", 70)):
            steps += row("PWM", how) + f"  - expect: {{pwm: {{pin: PA8, duty: [{duty - 1}, {duty + 1}], hz: [990, 1010]}}, within: 90ms}}\n"
        half = {"nucleo_g474re": 170}   # MHz, what clocks() in src/family.h sets
        head = (f"# Failing twin of scenario-{env}.yaml: {TWIN[bad]}, must fail at the first {bad.upper()} row.\n" if twin else
                f"# Phase 31/02a: I2C, SPI, UART, ADC and PWM through ST's HAL, without Verino. Build first: pio run -e {env}\n")
        (HERE / "sim" / f"scenario-{env}{'-fail' if twin else ''}.yaml").write_text(
            f"{head}board:\n  name: own-{env.replace('_', '-')}\n  engine: renode\n  platform: {platform}\n  uart: {uart}\n"
            + (f"  hse_hz: {crystal * 1_000_000}\n" if from_crystal else "") + (f"  timer_hz: {half[board] * 500_000}   # half of what the firmware set\n" if bad == "pwm" else "")
            + f"  parts:\n    - {{name: eeprom, model: eeprom_24lc256, bus: i2c1, address: {'0x51' if bad == 'i2c' else '0x50'}}}\n"
            f"    - {{name: flash, model: w25q32, bus: spi1, cs: {'PB0' if bad == 'spi' else 'PA4'}}}\n"
            f"firmware: ../.pio/build/{env}/firmware.elf\ntimeout: 12s\nsteps:\n"
            f"  - analog: {{PA0: {1.5 if bad == 'adc' else PA0}, PA1: {PA1}}}\n{steps}")
(HERE / "platformio.ini").write_text("\n".join(ini) + "\n")
