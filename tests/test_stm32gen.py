# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Platforms generated from stm32-data (simora/stm32gen.py, S2-22)."""
import re

import pytest

from simora.stm32gen import chips, clock_gates, family_of, generate


def block(text, name):
    m = re.search(rf"(?ms)^{name}: .*?(?=^\S|\Z)", text)
    assert m, f"no block {name}"
    return m.group(0)


def test_every_chip_generates():
    assert len(chips()) >= 8
    for c in chips():
        text = generate(c)
        assert "nvic: IRQControllers.NVIC" in text and "iwdg: Timers.SimoraStm32Iwdg" in text
        assert f"// {c} " in text


def test_family_of():
    assert family_of("stm32:STM32F103C8") == "f1"
    assert family_of("stm32:STM32F411CE") == "f4"
    assert family_of("stm32:STM32G071RB") == "g0"
    assert family_of("platforms/cpus/stm32f4.repl") == "f4"
    assert family_of("platforms/cpus/stm32l151.repl") is None
    assert family_of("stm32:STM32XX99") is None


def test_unknown_chip():
    with pytest.raises(ValueError, match="no stm32-data for STM32F999"):
        generate("STM32F999")


def test_f103():
    text = generate("STM32F103C8", timer_hz=72000000, systick_hz=72000000)
    assert "size: 0x10000" in block(text, "flash") and "size: 0x5000" in block(text, "sram")
    assert "SimoraStm32F1Rcc" in text and "f1: true" in block(text, "iwdg") and "frequency: 40000" in text
    assert "systickFrequency: 72000000" in text and "frequency: 72000000" in block(text, "timer2")
    assert "gpioPorts: [gpioPortA, gpioPortB, gpioPortC, gpioPortD, gpioPortE, gpioPortF, gpioPortG]" in text
    assert "bitbandPeripherals" in text and "SimoraStm32Flash @ sysbus 0x40022000" in text   # FLASH_ACR + pages
    assert "series: STM32Series.F4" in block(text, "spi1")
    # F1 pins: the timer number in place of an AF number; partial remap pins included (PB10 = TIM2_CH3)
    assert "2 -> gpioPortA#02@2 | gpioPortB#10@2" in block(text, "timer2")
    assert "initialLimit: 0xffff" in block(text, "timer2")   # TIM2 is 16 bits on F1
    assert "STMCAN" in block(text, "can1")   # the bxCAN Renode's own F103 file leaves out
    assert "I2C.SimoraStm32I2c @" in block(text, "i2c1") and "STM32F1_I2C" not in text   # I2C v1: Stm32I2c.cs


def test_sleep_models():   # PWR with STANDBY and the RTC wake-up on every stand-alone family but F4's own (C-40b/c)
    f1 = generate("STM32F103C8")
    assert "SimoraStm32F4Pwr @ sysbus 0x40007000" in block(f1, "pwr") and "rtcIsr: -1" in block(f1, "pwr")
    rtc = block(f1, "rtc")
    assert "SimoraStm32F1Rtc @ sysbus 0x40002800" in rtc and "exti@17" in rtc and "pwr@1" in rtc
    g0 = generate("STM32G071RB")
    assert "SimoraStm32LpPwr" in block(g0, "pwr") and "rtcIsr: -1" in block(g0, "pwr")
    assert "SimoraStm32G0Rtc @ sysbus 0x40002800" in block(g0, "rtc") and "pwr@1" in block(g0, "rtc")
    for text in (f1, g0):
        assert "pwr@0" in text   # PA0 is the WKUP pin


def test_adc_models():   # F1 and L4 have no Renode ADC: Stm32Adc.cs, channel numbers by family (C-41)
    from simora.engines.renode import adc_channel
    assert 'SimoraStm32Adc @ sysbus 0x40012400' in block(generate("STM32F103C8"), "adc1")
    l4 = block(generate("STM32L476RG"), "adc1")
    assert "SimoraStm32Adc @ sysbus 0x50040000" in l4 and 'layout: "l4"' in l4
    g0 = block(generate("STM32G071RB"), "adc1")
    assert "SimoraStm32Adc @ sysbus 0x40012400" in g0 and 'layout: "g0"' in g0
    assert adc_channel("PB1", "g0") == 9 and adc_channel("PA1", "g0") == 1 and adc_channel("PA9", "g0") is None
    assert adc_channel("PA1", "f1") == 1 and adc_channel("PA1", "l4") == 6 and adc_channel("PB10", "l4") is None


def test_f411_wiring():
    text = generate("STM32F411CE")
    # EXTI 5-9 and 10-15 share NVIC lines: one CombinedInput each, as on the chip
    assert "numberOfInputs: 5\n    -> nvic@23" in block(text, "nvicInput23")
    assert "numberOfInputs: 6\n    -> nvic@40" in block(text, "nvicInput40")
    # TIM1_BRK_TIM9: timer1's break interrupt and timer9 share line 24
    assert "BreakInterrupt -> nvicInput24@0" in block(text, "timer1")
    assert "IRQ -> nvicInput24@1" in block(text, "timer9")
    assert "initialLimit: 0xffffffff" in block(text, "timer2")
    # one block per pin with every input it feeds: SYSCFG (EXTI), timer inputs, STANDBY wake-up
    assert "    0 -> syscfg#0@0 | timer2@0 | timer5@0 | pwr@0" in block(text, "gpioPortA")
    assert "WakeupIRQ -> exti@22 | pwr@1" in block(text, "rtc")
    assert "22 -> nvic@3" in block(text, "exti")   # RTC_WKUP
    assert "SimoraStm32F4Dma" in block(text, "dma2") and "SimoraStm32F4Adc" in block(text, "adc1")
    assert "can1" not in text   # the F411 has no CAN


def test_g071():
    text = generate("STM32G071RB", systick_hz=64000000)
    assert "SimoraStm32G0Exti" in block(text, "exti") and "SimoraStm32G0Rcc" in text
    assert "    5 -> exti@69 | timer2@1" not in text
    assert "    1 -> exti@65 | timer2@1" in block(text, "gpioPortA")   # PA1: EXTI input and TIM2_CH2
    assert "modeResetValue: 0xebffffff" in block(text, "gpioPortA")
    assert "STM32F7_USART" in block(text, "usart1") and "frequency: 64000000" in block(text, "usart1")
    assert "SimoraStm32I2cV2" in block(text, "i2c1")
    # USART3, USART4 and LPUART1 share line 29
    assert "IRQ -> nvicInput29@0" in block(text, "usart3") and "IRQ -> nvicInput29@1" in block(text, "usart4")
    assert "series: STM32Series.G0" in block(text, "spi2")
    assert "bitband" not in text   # Cortex-M0+


def test_unsupported_family(tmp_path, monkeypatch):
    import json
    import simora.stm32gen as g
    monkeypatch.setattr(g, "DATA", tmp_path)
    (tmp_path / "STM32L152RE.json").write_text(json.dumps({"name": "STM32L152RE", "family": "STM32L1"}))
    with pytest.raises(ValueError, match="family STM32L1 has no Simora rules"):
        generate("STM32L152RE")


def test_check_names_a_missing_chip(tmp_path):
    from simora.check import check
    sc = tmp_path / "s.yaml"
    sc.write_text("board: {name: b, engine: renode, platform: 'stm32:STM32F999ZZ', uart: usart1}\n"
                  "firmware: fw.elf\nsteps:\n  - expect: {uart: 'hi', within: 1s}\n")
    (tmp_path / "fw.elf").write_bytes(b"\x7fELF")
    problems = check(sc)[2]
    assert any("board.platform: no stm32-data for STM32F999ZZ" in p for p in problems), problems


def test_l476():
    text = generate("STM32L476RG", systick_hz=80000000)
    assert "// simora-family: l4" in text and family_of("stm32:STM32L476RG") == "l4"
    assert "SimoraStm32L4Rcc" in block(text, "rcc") and "l4: true" in block(text, "iwdg")
    assert "SimoraStm32LpPwr @ sysbus 0x40007000" in block(text, "pwr")                  # VOSF reads 0, STANDBY
    fc = block(text, "flash_controller")   # Stm32Flash.cs: ACR reads back, pages erase
    assert "SimoraStm32Flash @ sysbus 0x40022000" in fc and 'layout: "new"' in fc and "bank2Base: 0x8080000" in fc
    assert "size: 0x100000" in block(text, "flash") and "size: 0x18000" in block(text, "sram")
    assert "size: 0x8000" in block(text, "ram0")   # SRAM2 at 0x10000000
    assert "STM32_SYSCFG" in block(text, "syscfg") and "    0 -> syscfg#0@0 | timer2@0 | timer5@0" in text
    assert "modeResetValue: 0xabffffff" in block(text, "gpioPortA")
    assert "series: STM32Series.G0" in block(text, "spi1") and "STM32F7_USART" in block(text, "uart4")
    assert "SimoraStm32I2cV2" in block(text, "i2c1") and "STMCAN" in block(text, "can1")
    assert "BreakInterrupt -> nvicInput24@0" in block(text, "timer1") and "IRQ -> nvicInput24@1" in block(text, "timer15")
    assert "bitbandPeripherals" in text


def test_g474():
    """The L4 rules with G4 facts: RCC reset values, two flash banks (the factory layout), 7-bit pages, RTC v3, other ADC bits."""
    text = generate("STM32G474RE", systick_hz=170000000)
    assert "// simora-family: g4" in text and family_of("stm32:STM32G474RE") == "g4"
    assert "SimoraStm32L4Rcc" in block(text, "rcc") and "g4: true" in block(text, "rcc") and "l4: true" in block(text, "iwdg")
    fc = block(text, "flash_controller")
    assert "bank2Base: 0x8040000" in fc and "pnbBits: 7" in fc
    assert "size: 0x80000" in block(text, "flash") and "size: 0x20000" in block(text, "sram")   # 80 + 16 + 32 KB in one run
    assert "SimoraStm32G0Rtc" in block(text, "rtc") and "rtcIsr: -1" in block(text, "pwr")
    assert "ram: 0x4000a400" in block(text, "can1") and "ram: 0x4000a750" in block(text, "can2")   # 0x350 bytes an instance (RM0440)
    assert "58,25,can1" in clock_gates("STM32G474RE", text)
    adc = block(text, "adc1")
    assert "SimoraStm32Adc @ sysbus 0x50000000" in adc and 'layout: "g4"' in adc
    assert 'adc2: "0x50000000"' in block(text, "dma1") and "channels: 8" in block(text, "dma1")
    assert "series: STM32Series.G0" in block(text, "spi1") and "SimoraStm32I2cV2" in block(text, "i2c4")


def test_c071():
    """The G0 rules without a PLL: RCC reset values, 5 DMA channels, 6-bit pages, an RTC with alarm A only."""
    text = generate("STM32C071RB", systick_hz=48000000)
    assert "// simora-family: c0" in text and family_of("stm32:STM32C071RB") == "c0"
    assert "SimoraStm32G0Rcc" in block(text, "rcc") and "c0: true" in block(text, "rcc") and "g0: true" in block(text, "iwdg")
    assert "SimoraStm32G0Exti" in block(text, "exti") and "channels: 5" in block(text, "dma1")
    assert "pnbBits: 6" in block(text, "flash_controller") and "size: 0x6000" in block(text, "sram")
    assert 'layout: "c0"' in block(text, "adc1") and "SimoraStm32G0Rtc" in block(text, "rtc") and "timer15:" not in text


def test_c0_adc_pins():
    from simora.engines.renode import adc_channel
    assert adc_channel("PA8", "c0") == 8 and adc_channel("PB0", "c0") == 17 and adc_channel("PC5", "c0") == 12
    assert adc_channel("PA9", "c0") is None and adc_channel("PC0", "c0") is None


def test_g4_adc_pins():
    from simora.engines.renode import G4_ADC, adc_channel
    assert adc_channel("PA1", "g4") == 2 and adc_channel("PB1", "g4") == 12
    assert adc_channel("PA4", "g4") is None   # ADC2 only
    assert len(set(G4_ADC.values())) == len(G4_ADC) == 14


def test_l432_has_no_i2c2():
    text = generate("STM32L432KC")
    assert "i2c1:" in text and "i2c3:" in text and "i2c2:" not in text and "timer3:" not in text


def test_channel_dma():
    """S2-24: F1, G0 and L4 get Simora's channel DMA, told which SPI / USART register blocks to read requests from."""
    f1 = block(generate("STM32F103C8"), "dma1")
    assert "SimoraStm32ChannelDma" in f1 and "channels: 7" in f1
    assert 'spi: "0x40003800 0x40013000"' in f1 and 'usart: "0x40004400 0x40004800 0x40013800"' in f1
    assert 'usart3: ""' in f1 and "0 -> nvic@11" in f1
    assert 'adc: "0x40012400"' in f1 and "TimerHz: 72000000" in block(generate("STM32F103C8", 72000000), "adc1")   # S2-44: ADC1 requests and trigger
    assert 'adc: ""' in block(generate("STM32G071RB"), "dma1")
    assert 'adc2: "0x40012400"' in block(generate("STM32G071RB"), "dma1")   # S2-51: G0 and L4 ADC1 requests (DR 0x40, CFGR.DMAEN)
    assert 'adc2: "0x50040000"' in block(generate("STM32L476RG"), "dma1")
    assert 'adc2: ""' in block(generate("STM32F103C8"), "dma1")
    g0 = generate("STM32G071RB")
    d = block(g0, "dma1")
    assert 'usart: ""' in d and 'usart3: "0x40004400 0x40004800 0x40004c00 0x40013800"' in d
    assert "0 -> nvic@9" in d and "1 -> nvicInput10@0" in d and "3 -> nvicInput11@0" in d   # shared lines
    assert "Memory.MappedMemory @ sysbus 0x40020800" in block(g0, "dmamux1")   # routing only
    l4 = generate("STM32L476RG")
    assert "SimoraStm32ChannelDma @ sysbus 0x40020400" in block(l4, "dma2")
    assert "SimoraStm32F4Dma" in block(generate("STM32F411CE"), "dma1")   # F4 keeps its stream model


def test_timer_hz_apb2_splits_the_timer_clock():
    from simora.stm32gen import generate
    text = generate("STM32F446RE", 50000000, 100000000, 100000000)
    import re
    def freq(name):
        return int(re.search(rf"{name}: Timers\.SimoraStm32Timer.*?frequency: (\d+)", text, re.S).group(1))
    assert freq("timer2") == 50000000     # APB1
    assert freq("timer1") == 100000000    # APB2


def test_bus_needs():
    from simora.stm32gen import SIGNALS, bus_needs, chips, load
    # F411 I2C1: SCL on PB6 or PB8, AF4 (DS10314 table 9); RCC_APB1ENR (0x40) bit 21 (RM0383 6.3.11)
    scl, sda, clock = bus_needs("STM32F411CE", "i2c1").split(";")
    pin, af = 6, 4
    assert scl.split("|")[0] == f"SCL:40020400,{3 << 2 * pin:x},{2 << 2 * pin:x}&40020420,{15 << 4 * pin:x},{af << 4 * pin:x}"
    assert len(scl.split("|")) == 2 and clock == f"clock:{0x40023800 + 0x40:x},{1 << 21:x},{1 << 21:x}"
    # F103: PB6 without I2C1_REMAP, PB8 with it (AFIO_MAPR bit 1, RM0008 9.4.2); MISO is a plain input
    a, b = bus_needs("STM32F103C8", "i2c1").split(";")[0].split("|")
    assert a.endswith("&40010004,2,0") and b.endswith("&40010004,2,2") and "40010c04" in b
    assert "MISO" not in bus_needs("STM32F103C8", "spi1") and "MISO" in bus_needs("STM32F411CE", "spi1")
    assert bus_needs("STM32F411CE", "i2c9") == ""
    for c in chips():   # every I2C and SPI unit has a pin for every signal
        for p in load(c)["peripherals"]:
            if p["kind"] in SIGNALS and p["name"][:3] in ("I2C", "SPI"):
                assert ":;" not in bus_needs(c, p["name"].lower()), (c, p["name"])


def test_clock_gates_and_analog_pins():
    from simora.engines.renode import adc_channel
    from simora.stm32gen import analog_pins, chips, clock_gates, generate, load
    gates = clock_gates("STM32F411CE", generate("STM32F411CE")).split()
    assert {"30,1,gpioPortB", "44,4,usart1", "44,8,adc1", "40,1,timer3"} <= set(gates)   # RM0383 6.3.9, 6.3.11, 6.3.12
    assert "18,2,gpioPortA" in clock_gates("STM32F103C8", generate("STM32F103C8")).split()   # RM0008 7.3.7
    assert analog_pins("STM32F411CE", lambda p: adc_channel(p, "f4")).split()[0] == "0,PA0,40020000,3,3"   # MODER = analog
    assert analog_pins("STM32F103C8", lambda p: adc_channel(p, "f1")).split()[8] == "8,PB0,40010c00,f,0"   # CRL: CNF = MODE = 0
    for c in chips():   # every GPIO port of a platform has its gate
        platform = generate(c)
        ports = {f"gpioPort{p['name'][4:]}" for p in load(c)["peripherals"] if p["kind"] == "gpio"}
        missing = {p for p in ports if f"\n{p}: " in platform} - {g.split(",")[2] for g in clock_gates(c, platform).split()}
        assert missing == ({"gpioPortE"} if c == "STM32G0B1RE" else set()), c   # stm32-data has no enable for that one


def test_hand_written_f767_has_its_setup_data():
    from simora.stm32gen import HAND_CHIPS, bus_needs, chips, clock_gates
    chip = HAND_CHIPS["stm32f767.repl"]
    assert chip not in chips()   # no platform is generated for it
    tx = bus_needs(chip, "usart3").split(";")[0]
    assert "40020c00,30000,20000&40020c24,f,7" in tx   # PD8 in AF7 (DS11532 table 13)
    assert bus_needs(chip, "usart3").endswith("clock:40023840,40000,40000")   # RM0410: APB1ENR bit 18
    assert clock_gates(chip, "gpioPortB: x\nethernet: x\n") == "30,25,ethernet 30,1,gpioPortB"


def test_setup_faults_reach_the_hint(tmp_path):
    from simora.engines.renode import Renode
    from simora.runexpect import Expectations
    log = tmp_path / "renode.log"
    run = Expectations.__new__(Expectations)
    run.engine = Renode.__new__(Renode)
    run.engine._log_path, run.uart = log, [(0.1, "[I] no answer")]

    def hint(*lines):
        log.write_text("".join(f"[WARNING] x: chip setup: {ln}\n" for ln in lines))
        return run._hint({"uart": "ok"})
    assert hint("i2c1 lacks SCL", "i2c1 lacks SCL SDA").endswith("; chip setup: i2c1: no pin carries SCL, SDA")
    assert hint("spi1 lacks SCK clock").endswith("; chip setup: spi1: the unit's clock is off")
    assert hint("i2c0 lacks ENABLE").endswith("; chip setup: i2c0: the unit is not enabled")   # nRF52840
    assert run.setup_notes() == ["i2c0: the unit is not enabled"]   # what build_and_run answers as chip_setup
    assert "chip setup" not in hint() and "chip setup" not in hint("spi1 lacks MISO")


def test_qemu_setup_faults(tmp_path):
    from types import SimpleNamespace
    from simora.engines.qemu import Qemu
    log = tmp_path / "qemu.log"
    log.write_text("simora: chip setup: i2c0 lacks SCL\nother\nsimora: chip setup: spi3 lacks SCK MOSI\nsimora: chip setup: i2c0 lacks SDA\n")
    e = Qemu.__new__(Qemu)
    e.log = SimpleNamespace(name=str(log))
    assert e.setup_faults() == [("i2c0", "SDA"), ("spi3", "SCK MOSI")]


def test_timer_pins_keep_their_exti_line():
    from simora.engines.renode import keep_exti
    repl = ("gpioPortA: GPIOPort.STM32_GPIOPort @ sysbus <0x40020000, +0x400>\n    numberOfAFs: 16\n    [0-15] -> syscfg#0@[0-15]\n\n"
            "timer2: x\n    3 -> dma@1\n\ngpioPortA:\n    3 -> timer2@03 | timer5@03\n")
    got = keep_exti(repl)
    assert "    3 -> syscfg#0@3 | timer2@03 | timer5@03\n" in got and "    3 -> dma@1\n" in got
    assert keep_exti(repl.replace("    [0-15]", "\n    [0-15]")).count("syscfg#0@3 |") == 1   # Renode's stm32h7.repl: port B has an empty line there


def test_models_compile_once(tmp_path, monkeypatch):
    from simora.engines import renode
    calls = []
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(renode, "compile_models", lambda exe: calls.append(exe) or len(calls) > 1)
    exe = tmp_path / "renode"
    exe.write_text("")
    for _ in range(3):   # the first fails and is tried again, the second is remembered
        renode.models_ready(str(exe))
    assert len(calls) == 2


def test_a_renode_that_ended_tells_its_own_reason(tmp_path, monkeypatch):
    import subprocess
    from types import SimpleNamespace
    from simora.engines import renode
    monkeypatch.setattr(renode.tempfile, "gettempdir", lambda: str(tmp_path))
    p = subprocess.Popen(["true"])
    me = SimpleNamespace(proc=p)
    assert renode.Renode._why_closed(me) == "Renode closed the monitor connection"
    d = tmp_path / f"renode-{p.pid}-crash"
    d.mkdir()
    (d / "1").write_text("Exception has been thrown by the target of an invocation.\n   at A.B()\nInner exception:\nValue cannot be null.\n   at C.D()\n")
    assert renode.Renode._why_closed(me) == "Renode ended: Value cannot be null."


def test_each_triggered_conversion_goes_to_the_dmas_at_once():
    """Without the line the DMA looks every 50 us and a stream above 20 kHz loses samples."""
    for chip, dmas in (("stm32g071rb", "dma1@100"), ("stm32f411re", "dma1@100 | dma2@100")):
        assert f"DmaRequest -> {dmas}" in generate(chip), chip


def test_the_rtc_line_wakes_the_c0_and_the_g4():
    c0, g4 = generate("stm32c071rb"), generate("stm32g474re")
    assert "SimoraStm32G0Rtc" in c0 and "SimoraStm32G0Rtc" in g4
    assert re.search(r"rtc: .*\n(    .*\n)*    IRQ -> .*exti@20", g4) and re.search(r"rtc: .*\n(    .*\n)*    IRQ -> .*pwr@1", c0)


def test_the_f767_copy_gets_simoras_power_and_flash():
    from simora.engines.renode import platform_copy
    flip = '    size: 0x4\n    initable: true\n    filename: "scripts/pydev/flipflop.py"\n'
    text = platform_copy(f"pwrCr1: Python.PythonPeripheral @ sysbus 0x40007000\n{flip}\npwrCsr1: Python.PythonPeripheral @ sysbus 0x40007004\n{flip}\n"
                         "flash_regs: Memory.MappedMemory @ sysbus 0x40023C00\n    size: 0x400\n\n"
                         "gpioPortA:\n    0 -> syscfg#0@0 | timer2@0\n", "stm32f767.repl", {})
    assert "flipflop" not in text and "f7: true" in block(text, "pwr") and 'layout: "f7"' in block(text, "flash_regs")
    assert "0 -> syscfg#0@0 | pwr@0 | timer2@0" in text


def test_the_h743_copy_has_simoras_units_in_place_of_renodes():
    from simora.engines.renode import platform_copy
    alias = "    rcc RegistrationPeripheralAlias."
    pwr = "pwr: Python.PythonPeripheral @ sysbus 0x58024800\n    size: 0x400\n    script: '''\nrequest.Value = 0\n'''\n"
    text = platform_copy("nvic: IRQControllers.NVIC @ sysbus 0xE000E000\n    -> cpu@0\n\n"
                         "rcc: Miscellaneous.STM32H7_RCC @ sysbus 0x58024400\n    systick: nvic\n\n"
                         "sdramBank2: Memory.MappedMemory @ sysbus 0xD0000000\n    size: 0x10000000\n\n"
                         "timer2: Timers.STM32_Timer @ sysbus 0x40000000\n    frequency: 250000000\n\n"
                         f"i2c1: I2C.STM32F7_I2C @ {{\n    sysbus 0x40005400;\n{alias}I2C1\n    }}\n    EventInterrupt -> nvic@31\n\n"
                         f"spi4: SPI.STM32H7_SPI @ {{\n    sysbus 0x40013400;\n{alias}SPI4\n    }}\n    DMARecieve -> dmamux1@83\n\n"
                         f"adc3: Analog.STM32H7_ADC @ {{\n    sysbus 0x58026000;\n{alias}ADC3\n    }}\n    referenceVoltage: 3.3\n\n"
                         f"{pwr}\nfdcan1: CAN.MCAN @ sysbus 0x4000A000\n    Line0 -> nvic@19\n\n"
                         "rtc: Timers.STM32F4_RTC @ sysbus 0x58004000\n    WakeupIRQ -> exti@19\n", "stm32h743.repl", {"timer_hz": 200000000})
    assert "RegistrationPeripheralAlias" not in text and "STM32H7_" not in text and "PythonPeripheral" not in text and "0xD0000000" not in text
    assert "frequency: 200000000" in block(text, "timer2") and "SimoraStm32I2cV2 @" in block(text, "i2c1") and "EventInterrupt" in block(text, "i2c1")
    assert "nvic@84" in block(text, "spi4") and "nvic@35" in block(text, "spi1") and 'layout: "h7-3"' in block(text, "adc3")
    assert "pwr@1" in block(text, "rtc") and "SimoraStm32H7Pwr" in text and "can1: CAN.MCAN" in text


def test_the_h743_adc_inputs_are_those_of_adc1():
    from simora.engines.renode import adc_channel
    from simora.stm32gen import analog_pins
    assert adc_channel("PA3", "h7") == 15 and adc_channel("PC2", "h7") is None   # RM0433 table: PC2_C and PC3_C belong to ADC3
    assert "15,PA3,58020000,c0,c0" in analog_pins("STM32H743ZI", lambda p: adc_channel(p, "h7"))


def test_the_nrf52840_has_three_priority_bits():
    """Renode's platform keeps eight; FreeRTOS reads them back when it starts and stops if they are not the chip's (PS 4.1)."""
    from simora.engines.renode import platform_copy
    text = platform_copy("nvic: IRQControllers.NVIC @ sysbus 0xE000E000\n    -> cpu@0\n", "nrf52840.repl", {})
    assert "priorityMask: 0xE0" in block(text, "nvic") and "-> cpu@0" in block(text, "nvic")


def test_the_pvd_is_wired_where_the_chip_has_one():
    """EXTI line 16 (RM0008, RM0383, RM0351, RM0440, RM0444), and levels from the data sheets: each falling one below its rising one, in order."""
    import re
    from pathlib import Path
    from simora import stm32gen
    for chip, has in (("STM32F103C8", 1), ("STM32F411CE", 1), ("STM32L476RG", 1), ("STM32G474RE", 1), ("STM32G071RB", 1), ("STM32G0B1RE", 1), ("STM32C071RB", 0)):
        exti = re.search(r"(?m)^exti: .*\n(?:    .*\n)+", stm32gen.generate(chip)).group(0)
        assert len(re.findall(r"(?m)^    16 -> nvic", exti)) == has, chip
    model = (Path(stm32gen.__file__).parent / "engines" / "Stm32Supply.cs").read_text()
    levels = {n: [float(v) for v in re.findall(r"\d\.\d+", row)] for n, row in re.findall(r"double\[\] (\w+) = \{(.*?)\}", model.replace("}, ", "};\ndouble[] "))}
    assert set(levels) == {f + e for f in ("F1", "F4", "H7", "L4", "G0") for e in ("Falling", "Rising")}
    for f in ("F1", "F4", "H7", "L4", "G0"):
        down, up = levels[f + "Falling"], levels[f + "Rising"]
        assert down == sorted(down) and up == sorted(up) and len(down) == len(up)
        assert all(0.07 <= b - a <= 0.12 for a, b in zip(down, up)), f   # hysteresis 100 mV typical
