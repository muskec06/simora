# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The platform copy renode.py loads: Simora's models and clocks put into Renode's files."""
import re
from pathlib import Path

from simora.engines import renode
from simora.engines.renode import platform_copy, timed_uarts

G0 = """exti: IRQControllers.STM32F4_EXTI @ sysbus 0x40021800
    numberOfOutputLines: 34
    firstDirectLine: 19
    [0, 1] -> nvicInput5@[0, 1]

nvic: IRQControllers.NVIC @ sysbus 0xE000E000
    systickFrequency: 72000000

gpioPortA: GPIOPort.STM32_GPIOPort @ sysbus <0x50000000, +0x400>
    numberOfAFs: 16
    [0-15] -> exti@[0-15]

gpioPortC: GPIOPort.STM32_GPIOPort @ sysbus <0x50000800, +0x400>
    [0-15] -> exti@[0-15]

timer2: Timers.SimoraStm32Timer @ sysbus 0x40000000
    frequency: 10000000
"""


def test_g0_exti_and_ports():
    text = platform_copy(G0, "stm32g0.repl", {})
    assert "exti: IRQControllers.SimoraStm32G0Exti @ sysbus 0x40021800\n    [0, 1] -> nvicInput5@[0, 1]" in text
    assert "numberOfOutputLines" not in text
    assert "    [0-15] -> exti@[64-79]" in text   # port A
    assert "    [0-15] -> exti@[96-111]" in text  # port C
    assert "systickFrequency: 72000000" in text


def test_clocks():
    text = platform_copy(G0, "other.repl", {"systick_hz": 16000000, "timer_hz": 64000000})
    assert "systickFrequency: 16000000" in text and "frequency: 64000000" in text
    assert "STM32F4_EXTI" in text   # only the G0 file gets the G0 EXTI


def test_f4_dma():
    assert platform_copy("dma1: DMA.STM32DMA @ sysbus 0x40026000\n", "stm32f4.repl", {}).startswith(
        "dma1: DMA.SimoraStm32F4Dma")


def test_f4_pwr_for_standby():
    text = platform_copy("pwr: Miscellaneous.STM32_PWR @ sysbus 0x40007000\n", "stm32f4.repl", {})
    assert text == "pwr: Miscellaneous.SimoraStm32F4Pwr @ sysbus 0x40007000\n"
    assert "STM32_PWR" in platform_copy("pwr: Miscellaneous.STM32_PWR @ sysbus 0x40007000\n", "stm32g0.repl", {})


def test_i2c_v1_is_simoras():   # byte-wise reads and read-address NACK (Stm32I2c.cs); I2C v2 stays Renode's
    i2c = "i2c1: I2C.STM32F1_I2C @ sysbus 0x40005400\n"
    for name in ("stm32f4.repl", "stm32f103.repl"):
        assert platform_copy(i2c, name, {}).startswith("i2c1: I2C.SimoraStm32I2c @ sysbus 0x40005400\n")
    assert "SimoraStm32I2cV2" in platform_copy("i2c1: I2C.STM32F7_I2C @ sysbus 0x40005400\n", "stm32g0.repl", {})


def test_f4_iwdg_with_reset_flags():
    src = ("iwdg: Timers.STM32_IndependentWatchdog @ sysbus 0x40003000\n    frequency: 32000\n    windowOption: false\n"
           "    defaultPrescaler: 0x4\n\nrtc: Timers.STM32F4_RTC @ sysbus 0x40002800\n    AlarmIRQ -> nvic@41\n")
    text = platform_copy(src, "stm32f4.repl", {})
    assert text.startswith("iwdg: Timers.SimoraStm32Iwdg @ sysbus 0x40003000\n    frequency: 32000\n\nrtc:")
    assert "AlarmIRQ -> nvic@41" in text and "windowOption" not in text


def test_a_warm_machine_is_used_only_for_the_same_platform(tmp_path):
    from simora.engines import renode
    eng = object.__new__(renode.Renode)
    sent = []
    eng.cmd = lambda line, timeout=60.0: sent.append(line) or ""
    f = tmp_path / "board.repl"
    f.write_text("cpu: CPU.CortexM @ sysbus\n")
    old, renode.POOL = renode.POOL, None
    try:
        eng.proc = type("P", (), {})()
        eng._machine(f, "/x/renode")                       # a fresh process: create and load
        assert sent == ['mach create "simora"', f"machine LoadPlatformDescription @{f}"] and not eng.preloaded_platform
        import hashlib
        eng.proc.simora_platform = hashlib.sha1(f.read_text().encode()).hexdigest()[:16]
        sent.clear()
        eng._machine(f, "/x/renode")                       # the pool made this machine: nothing to do
        assert sent == [] and eng.preloaded_platform
        eng.proc.simora_platform = "another board"
        eng._machine(f, "/x/renode")                       # twin: another board's machine goes first
        assert sent[0] == 'mach rem "simora"' and not eng.preloaded_platform
    finally:
        renode.POOL = old


def test_uarts_take_time_and_get_the_clock_of_the_baud_divider():
    """Without `frequency` Renode takes 8 MHz, and 9600 baud at a 100 MHz bus becomes 767 baud (checks/gps_pace.py)."""
    src = "usart1: UART.STM32_UART @ sysbus <0x40011000, +0x100>\n    -> nvic@37\n"
    got = timed_uarts(src, {"systick_hz": 100000000}).splitlines()
    assert got == ["usart1: UART.SimoraStm32Uart @ sysbus 0x40011000", "    frequency: 100000000", "    old: true", "    -> nvic@37"]
    assert "frequency: 50000000" in timed_uarts(src, {"systick_hz": 100000000, "uart_hz": 50000000})
    assert "frequency: 180000000" in timed_uarts(src, {})
    own = src.replace("\n    ->", "\n    frequency: 42\n    ->")
    assert "frequency: 42" in timed_uarts(own, {"systick_hz": 100000000}) and "100000000" not in timed_uarts(own, {"systick_hz": 100000000})
    h7 = "uart8: UART.STM32F7_USART @ {\n        sysbus 0x40007C00;\n        rcc RegistrationPeripheralAlias.UART8\n    }\n    IRQ -> nvic@83\n"
    assert timed_uarts(h7, {}, "h7").splitlines() == ["uart8: UART.SimoraStm32Uart @ sysbus 0x40007C00", "    frequency: 180000000", "    fifo: 16", "    IRQ -> nvic@83"]


def test_uart_hz_is_a_board_key():
    from simora.check import schema_problems
    assert schema_problems({"engine": "renode", "platform": "stm32:STM32F411CE", "uart": "usart1", "uart_hz": 8000000}, "board") == []


def test_simoras_own_units_have_addresses_of_their_own():
    """Two at one address: the power cut did not work on the F103, whose pin remap unit was where the flash keeper went."""
    engines = Path(__file__).resolve().parents[1] / "simora/engines"
    names = {}
    for f in [engines / "renode.py", *engines.glob("*.cs")]:
        for unit, at in re.findall(r"(\w+) @ sysbus \{?(0xDFF[0-9A-F]{5})", f.read_text()):
            names.setdefault(at, set()).add(unit)
    assert len(names) >= 6 and all(len(n) == 1 for n in names.values()), names


def test_a_file_name_with_a_space_goes_to_renode_as_a_link(tmp_path):
    from simora.engines.renode import by_links, link_folder
    folder = tmp_path / "their project"
    folder.mkdir()
    elf = folder / "their app.elf"
    elf.write_bytes(b"x")
    link_folder(elf)
    line = by_links(f"sysbus LoadELF @{elf}")
    assert line.count(" ") == 2 and Path(line.rpartition("@")[2]).read_bytes() == b"x"


def test_no_class_has_the_same_name_in_two_model_files():
    """Renode leaves out the rest of a file from a class that an earlier file of the same process has too: a live session after another board's."""
    seen = {}
    for f in sorted(renode.HERE.glob("*.cs")):
        if f in (renode.ANALOG_SIGNAL, renode.STM32_DMA_ASK) or renode.part_of_samd21(f):   # only ever part of another file
            continue
        text = renode.model_file(f).read_text()
        space = re.search(r"^namespace (\S+)", text, re.M)[1]
        for name in re.findall(r"^    (?:(?:public|internal|static|sealed|abstract) )*(?:class|interface|struct|enum) (\w+)", text, re.M):
            assert (space, name) not in seen, f"{name}: {f.name} and {seen[space, name]}"
            assert not name.startswith(("SimoraVolts", "SimoraDmaAsk")) or name.endswith(f.stem)
            seen[space, name] = f.name
    assert sum(name.startswith("SimoraVolts") for _, name in seen) == 6


def test_a_cpu_outside_the_memory_is_told(tmp_path):
    engine = renode.Renode.__new__(renode.Renode)
    engine._log_path = tmp_path / "renode.log"
    assert engine._lost() == ""
    engine._log_path.write_text("[INFO] simora: Machine resumed.\n[ERROR] cpu: CPU abort [PC=0x50000]: Trying to execute code outside RAM or ROM at 0x00050000.\n")
    assert "jumped to 0x50000" in engine._lost()
