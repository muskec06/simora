# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The Nuvoton M031/M032 platform: part numbers, the generated platform, the pin table and what `simora check` says."""
import re
from pathlib import Path

import pytest

from simora import numicro
from simora.check import check, service_uart


@pytest.mark.parametrize("name, flash, ram, pll", [("M032SE3AE", 128, 16, True), ("m031fb0ae", 16, 2, False), ("M031LD2AE", 64, 8, True), ("M032KIAAE", 512, 96, True)])
def test_part_number_gives_the_memory(name, flash, ram, pll):
    p = numicro.part(name)
    assert (p["flash"], p["ram"], p["pll"]) == (flash * 1024, ram * 1024, pll)


@pytest.mark.parametrize("name", ["STM32F411CE", "M480SIDAE", "M032", "M032SX3AE", ""])
def test_other_names_are_no_part(name):
    assert numicro.part(name) is None
    with pytest.raises(ValueError, match="not a part number"):
        numicro.generate(name)


def test_platform_has_the_memory_and_shared_interrupts():
    text = numicro.generate("M032SE3AE")
    assert "size: 0x20000\n" in text and "size: 0x4000\n" in text
    units = re.findall(r"^(\w+): ", text, re.M)
    assert len(units) == len(set(units))
    # UART0 and UART2 share line 12 (M031Series.h: UART02_IRQn), so each has an input of one combiner
    inputs = re.findall(r"IRQ -> nvicInput12@(\d)", text)
    assert sorted(inputs) == ["0", "1"] and re.search(r"nvicInput12: .*\n    numberOfInputs: 2\n    -> nvic@12", text)


def test_units_do_not_overlap():
    text = numicro.generate("M032SE3AE")
    at = sorted(int(a, 16) for a in re.findall(r"@ sysbus (0x4\w+)", text))
    assert len(at) == len(set(at))


def test_pin_table():
    s = numicro.signals()
    assert s["UART0_TXD"]["PB13"] == 6 and s["UART0_RXD"]["PB12"] == 6      # the pins of the NuMaker boards' console
    assert all(0 < n < 16 and re.fullmatch(r"P[A-H]\d+", p) for where in s.values() for p, n in where.items())


def scenario(tmp_path: Path, board: str = "", steps: str = "  - expect: {uart: x}\n", chip="M032SE3AE"):
    (tmp_path / "f.elf").write_bytes(b"")
    p = tmp_path / "s.yaml"
    p.write_text(f'board: {{name: n, engine: renode, platform: "numicro:{chip}", uart: uart0{board}}}\nfirmware: f.elf\nsteps:\n{steps}')
    return check(p)[2]


def test_check_names_what_is_missing(tmp_path):
    assert not [m for m in scenario(tmp_path) if "platform" in m]
    assert any("not a part number" in m for m in scenario(tmp_path, chip="M999"))
    assert scenario(tmp_path, steps="  - analog: {PB15: 1.0}\n") == scenario(tmp_path)
    assert scenario(tmp_path, steps="  - analog: {PA10: 1.0}\n") == scenario(tmp_path)           # an input of the comparators
    assert any("not an input of the ADC" in m for m in scenario(tmp_path, steps="  - analog: {PA0: 1.0}\n"))


def test_comparators_where_the_part_has_them():
    text = numicro.generate("M032SE3AE")
    assert re.search(r"acmp: Miscellaneous\.SimoraNumicroAcmp @ sysbus 0x40045000\n[^\n]*\n    adc: adc1\n    IRQ -> nvic@25\b", text)      # irqn.h: ACMP01_IRQn
    assert 'acmp: Miscellaneous.SimoraNumicroMissing @ sysbus 0x40045000' in numicro.generate("M031FB0AE")


def test_platform_has_adc_and_pwm():
    text = numicro.generate("M032KIAAE")
    for unit, kind, at, irq in (("adc1", "Adc", 0x40043000, 29), ("pwm0", "Pwm", 0x40058000, 6), ("pwm1", "Pwm", 0x40059000, 7), ("bpwm0", "Pwm", 0x4005A000, 20),
                                ("bpwm1", "Pwm", 0x4005B000, 21)):   # M031Series.h: ADC_IRQn, PWM0_IRQn ...
        assert re.search(rf"^{unit}: Miscellaneous\.SimoraNumicro{kind} @ sysbus {at:#x}$", text, re.M)
        assert re.search(rf"{unit}:[^\n]*(\n    [^\n]*)*IRQ -> nvic@{irq}\b", text)


def test_the_page_offers_the_board():
    from simora.appboards import BOARDS, catalog
    from simora.ownproject import workbench_board
    assert workbench_board({"mcu": "m032se3ae", "what": "", "pio_board": "numaker_m032se"}) == "numaker_m032se" in BOARDS
    assert "numaker_m032se" in [b["id"] for b in catalog()["boards"]]


@pytest.mark.verino
def test_the_board_s_data_come_from_verino():
    from simora.appboards import catalog
    from simora.hwcatalog import board_data
    mine = next(b for b in catalog()["boards"] if b["id"] == "numaker_m032se")
    assert mine["hw"]["onboard"] == [{"pin": "PB14", "part": "led", "active": "low", "name": "LEDR1"}]
    pins = [str(e).split(":")[1] for row in board_data("numaker_m032se")["header"].values() for e in row if ":" in str(e)]
    s = numicro.signals()
    assert len(pins) == len(set(pins)) == 22 and "PC0" in s["I2C0_SDA"] and "PC1" in s["I2C0_SCL"]


def parts(bus, more="address: 0x50", model="eeprom_24lc256"):
    return f", parts: [{{name: m, model: {model}, bus: {bus}, {more}}}]"


def test_check_takes_the_buses_there_are(tmp_path):
    clean = scenario(tmp_path, chip="M032KIAAE")
    for board in (parts("i2c0"), parts("i2c1"), parts("spi0", "cs: PA3", "w25q32"), parts("qspi0", "cs: PA3", "w25q32"), parts("usci1", "cs: PB5", "w25q32")):
        assert scenario(tmp_path, board=board, chip="M032KIAAE") == clean
    for board in (parts("i2c2"), parts("spi1", "cs: PA3", "w25q32")):
        assert any("is not a bus of the M031/M032 (use i2c0, i2c1, spi0, qspi0, usci0, usci1)" in m for m in scenario(tmp_path, board=board))


def test_platform_has_the_bus_units_on_their_interrupts():
    text = numicro.generate("M032KIAAE")
    for unit, at, irq in (("i2c0", 0x40080000, 18), ("i2c1", 0x40081000, 19), ("spi0", 0x40061000, 14), ("qspi0", 0x40060000, 15)):
        assert re.search(rf"^{unit}: Miscellaneous\.SimoraNumicro(I2c|Spi) @ sysbus {at:#x}$", text, re.M)
        assert re.search(rf"{unit}:[^\n]*(\n    [^\n]*)*IRQ -> nvic@{irq}\b", text)


def test_services_use_the_uart_by_its_number():
    assert service_uart({"platform": "numicro:M032SE3AE", "uart": "uart4"}, 1) == "uart1"


def test_line_wires_and_transceiver_are_for_the_m031(tmp_path):
    (tmp_path / "fw.elf").write_bytes(b"\x7fELF")
    def problems(platform, extra="", modbus="", uart="uart0"):
        (tmp_path / "s.yaml").write_text(
            f"board: {{name: b, engine: renode, platform: '{platform}', uart: {uart}{extra}}}\nfirmware: fw.elf\n"
            f"services: {{modbus: {{uart: 2{modbus}, devices: {{m: {{unit: 1, input: {{start: 0, values: [1]}}}}}}}}}}\n"
            "steps:\n  - send: {line: {uart: 1, bytes: [1], baud: 9600}}\n")
        return " ".join(check(tmp_path / "s.yaml")[2])
    assert "only on" not in (ok := problems("numicro:M031SE3AE", ", uart_wires: [[1, 2]]", ", de: PA0")) and "uart_wires" not in ok
    assert "has no uart7" in problems("numicro:M031SE3AE", ", uart_wires: [[1, 7]]")
    other = problems("stm32:STM32F411CE", ", uart_wires: [[1, 2]], pin_wires: [[PA0, PA1]]", ", de: PA0", "usart1")
    assert all(f"{what}: only on Nuvoton" in other for what in ("board.uart_wires", "board.pin_wires", "send line"))
    assert "services.modbus.de" not in other and "services.modbus.de" not in problems("platforms/cpus/nrf52840.repl", "", ", de: P1.03")
    assert "services.modbus.de" not in problems("platforms/boards/mimxrt1064_evk.repl", "", ", de: GPIO1_IO10", "lpuart1")
    assert "services.modbus.de: on the ESP32" in problems("platforms/cpus/nrf52833.repl", "", ", de: P1.03")   # twin: a UART of Renode's own has no time


def test_a_line_step_reads_well():
    from simora.runtext import _describe
    assert _describe({"drive": {"PA0": {"hz": 440, "duty": 0.3, "pulses": 5}, "PA1": 1}}) == "drive PA0=440 Hz, 30% high, 5 pulses, PA1=1"
    assert _describe({"send": {"line": {"uart": 1, "bytes": [1, 0xC0], "baud": 57600}}}) == "on UART1 at 57600 baud: 01 c0"


def test_the_other_side_has_a_rate():
    from simora.runexpect import setup_note
    assert setup_note("the rate of the other side 9600 not 115108").startswith("this UART runs at 115108 baud and the other side at 9600")


def test_a_dma_request_without_a_channel_is_named():
    from simora.runexpect import setup_note
    assert setup_note("a channel for source 2").startswith("LPUART1's transmitter asks for a transfer")
    assert setup_note("a channel for source 73").startswith("LPUART8's receiver")
    assert setup_note("a channel for source 13").startswith("a unit asks")


def test_a_ds18b20_read_too_early_is_told():
    from types import SimpleNamespace

    from simora.runexpect import Expectations, setup_note
    said = setup_note("a finished conversion 402 of 750 ms")
    assert said.startswith("the DS18B20 was read 402 ms after the start of a conversion that takes 750 ms")
    run = SimpleNamespace(models={"probe": SimpleNamespace(warn=True, told={})}, setup_notes=lambda: [f"PA4: {said}", "i2c1: no pin carries SCL"])
    assert Expectations.timing_notes(run) == [f"PA4: {said}"]
    run.models["probe"].warn = False
    assert Expectations.timing_notes(run) == []   # strict: the answer itself is wrong, and a failure names it


def test_pdma():
    from simora.runexpect import request_name, setup_note
    assert [request_name(n) for n in (4, 9, 16, 19, 20, 22, 33, 36, 45)] == ["UART0_TX", "UART2_RX", "QSPI0_TX", "SPI0_RX", "the ADC", "PWM0's capture 2/3", "TIMER1", "UART3_TX", "UART7_RX"]
    assert setup_note("a channel for request 5").startswith("UART0_RX asks for a transfer")
    assert "channel 2 is of burst type" in setup_note("TXTYPE single of channel 2")
    assert re.search(r"^pdma: Miscellaneous\.SimoraNumicroPdma @ sysbus 0x40008000\n    sys: sys\n    channels: 2\n    IRQ -> nvic@26$", numicro.generate("M031TC1AE"), re.M)
    assert re.search(r"^pdma: Miscellaneous\.SimoraNumicroMissing", numicro.generate("M031FB0AE"), re.M)


def test_usci(tmp_path):
    from simora.check import _numicro
    from simora.init import board_of, consoles
    from simora.runexpect import request_name, setup_note
    from simora.runtext import _describe
    text = numicro.generate("M032KIAAE")
    assert re.search(r"^usci1: Miscellaneous\.SimoraNumicroUsci @ sysbus 0x400d1000\n    sys: sys\n    number: 1\n    IRQ -> nvicInput22@1$", text, re.M)
    small = numicro.generate("M031FB0AE")
    assert re.search(r"^usci0: Miscellaneous\.SimoraNumicroMissing", small, re.M) and "USCI0_" not in small
    assert [request_name(n) for n in range(10, 14)] == ["USCI0_TX", "USCI0_RX", "USCI1_TX", "USCI1_RX"]
    assert "holds two" in setup_note("room for a third word") and "USCI_PDMACTL is off" in setup_note("PDMA enable USCI_PDMACTL")
    assert _describe({"send": {"line": {"uart": "usci0", "bytes": [0x55], "baud": 9600}}}) == "on USCI0 at 9600 baud: 55"
    assert "usci1" in consoles(board_of("M032KIAAE")) and "usci0" not in consoles(board_of("M031FB0AE"))
    flash = {"name": "f", "model": "w25q32", "bus": "usci1", "cs": "PB5"}
    assert _numicro({"platform": "numicro:M032KIAAE", "uart": "usci0", "parts": [flash], "uart_wires": [[1, "usci0"]]}, [], tmp_path) == []
    assert _numicro({"platform": "numicro:M031FB0AE", "uart_wires": [[1, "usci0"]]}, [], tmp_path) == ["board.uart_wires: the M031FB0AE has no usci0"]
    (tmp_path / "fw.elf").write_bytes(b"\x7fELF")
    def problems(platform, more):
        (tmp_path / "s.yaml").write_text(f"board: {{name: b, engine: renode, platform: '{platform}', uart: {'usart2' if 'stm32' in platform else 'uart0'}}}\nfirmware: fw.elf\n{more}\nsteps:\n  - expect: {{uart: x}}\n")
        return " ".join(check(tmp_path / "s.yaml")[2])
    gps = "services: {gps: {uart: usci0, fix: {lat: 39.9, lon: 32.8}}}"
    assert "usci0" not in problems("numicro:M031SE3AE", gps)
    assert "the M031FB0AE has no usci0" in problems("numicro:M031FB0AE", gps)
    assert "usci0 is a unit of Nuvoton's M031/M032" in problems("stm32:STM32F411RE", gps)


def test_usci_is_an_i2c_bus_for_a_part_with_an_address(tmp_path):
    from simora.check import _numicro
    from simora.faults import can_hold
    from simora.runexpect import setup_note
    air, flash = {"name": "air", "model": "sht3x", "bus": "usci0", "address": 0x44}, {"name": "flash", "model": "w25q32", "bus": "usci0", "cs": "PB5"}
    assert numicro.on_i2c(air) and can_hold(air) and not numicro.on_i2c(flash) and not can_hold(flash)
    assert _numicro({"platform": "numicro:M032KIAAE", "parts": [air]}, [], tmp_path) == []
    assert _numicro({"platform": "numicro:M032KIAAE", "parts": [air, flash]}, [], tmp_path) == ["board.parts: usci0 carries I2C or SPI, not both"]
    clean = scenario(tmp_path, chip="M032KIAAE")
    assert scenario(tmp_path, board=parts("usci0"), chip="M032KIAAE") == clean
    assert any("needs address" in m for m in scenario(tmp_path, board=", parts: [{name: air, model: sht3x, bus: usci0}]", chip="M032KIAAE"))
    assert any("needs cs" in m for m in scenario(tmp_path, board=", parts: [{name: flash, model: w25q32, bus: usci0}]", chip="M032KIAAE"))
    assert "not 8 bits" in setup_note("LINECTL 0x800")


def test_a_wave_needs_renode(tmp_path):
    (tmp_path / "fw.elf").write_bytes(b"\x7fELF")
    def problems(board, pin):
        (tmp_path / "s.yaml").write_text(f"board: {{name: b, {board}}}\nfirmware: fw.elf\nsteps:\n  - drive: {{{pin}: {{hz: 50, duty: 0.1}}}}\n")
        return " ".join(check(tmp_path / "s.yaml")[2])
    assert "square wave" not in problems("engine: renode, platform: 'numicro:M031SE3AE', uart: uart0", "PB5")
    assert "square wave needs a Renode board" in problems("engine: qemu, machine: esp32", "GPIO4")


def test_names_as_users_write_them():
    from simora.init import board_of, consoles, nearest
    assert numicro.chip_of("NuMaker-M032SE") == numicro.chip_of("m032se3ae") == "M032SE3AE"
    assert board_of("numaker_m031se") == {"engine": "renode", "platform": "numicro:M031SE3AE"}
    assert consoles(board_of("M032SE"))[0] == "uart0"
    assert board_of("M480SIDAE") == {} and nearest("M480SIDAE") == ""
    assert board_of("M032XX") == {} and nearest("M032XX") == "M032SE3AE"


class Registers:
    def __init__(self, values):
        self.values = values

    def registers(self, at, words):
        return [self.values.get(at + 4 * i, 0) for i in range(words)]


def test_pin_scan_reads_functions_and_modes():
    from simora.pinscan import Scan
    regs = Registers({0x4000003C: 0x660000, 0x40000034: 0, 0x40000030: 0x44, 0x40000058: 0xEE, 0x40004000: 1 << 10, 0x40004040: 2 << 4})
    scan = Scan({"engine": "renode", "platform": "numicro:M032SE3AE"})
    found = scan.after(regs)
    assert found["pins"]["PB12"] == "UART0 RX" and found["pins"]["PB13"] == "UART0 TX"
    assert found["pins"]["PA5"] == "output" and found["pins"]["PB2"] == "output, open drain"
    assert "PF0" not in found["pins"] and "PF1" not in found["pins"]      # the debugger's
    assert found["pins"]["PA0"].startswith("SPI0 ")


def test_every_part_has_its_own_units_and_pins():
    for name in numicro.parts():
        chip = numicro.part(name)
        assert chip["name"] == name and {"PF0", "PF1"} <= chip["pins"]   # the debugger's
    small, big = numicro.part("M031FB0AE"), numicro.part("M032KIAAE")
    assert [u for u in ("timer1", "timer2", "uart2", "uart3", "pwm0", "pwm1", "bpwm0", "qspi0", "i2c1", "spi0") if numicro.lacks(small, u)] == ["timer2", "uart3", "pwm1", "bpwm0", "qspi0"]
    assert not any(numicro.lacks(big, u) for u in ("timer3", "uart7", "pwm1", "bpwm1", "qspi0", "rtc", "usbd"))
    assert numicro.part("M031LC2AE")["pll"] and not numicro.part("M031FC1AE")["pll"]   # both 32 KB


def test_a_missing_unit_takes_no_interrupt_and_a_missing_pin_carries_nothing():
    text = numicro.generate("M031FB0AE")
    assert re.search(r'^timer2: Miscellaneous\.SimoraNumicroMissing @ sysbus 0x40051000\n    size: 0x20\n    part: "M031FB0AE"$', text, re.M)
    assert "PWM1_CH0=" not in text and "UART0_TXD=A1:" in text and "hasLxt: false" in text
    at = {m[1]: m[0] for m in re.finditer(r"^(\w+): .*(?:\n .*)*", text, re.M)}
    assert not any("IRQ ->" in at[u] for u in ("timer2", "uart3", "pwm1", "qspi0"))


def test_check_asks_the_part_for_its_pins_and_buses(tmp_path):
    from simora.check import _numicro
    board = {"platform": "numicro:M031FB0AE", "uart": "uart4", "parts": [{"name": "f", "model": "w25q32", "bus": "qspi0", "cs": "PA3"}]}
    assert _numicro(board, [{"drive": {"PC5": 1}}, {"drive": {"PB5": 1}}], tmp_path) == [
        "board.parts f: the M031FB0AE has no qspi0", "board.uart: the M031FB0AE has no uart4", "PC5: the M031FB0AE has no such pin"]


def test_flash_units_have_the_parts_sizes():
    text = numicro.generate("M031FB0AE")
    assert re.search(r"^fmc: .*0x4000C000\n(    .*\n)+    apromSize: 0x4000\n    ldromSize: 0x800\n    spromSize: 0x200\n    pageSize: 0x200$", text, re.M)
    big = numicro.generate("M031KIAAE")
    assert "pageSize: 0x800" in big and "spromSize: 0x800" in big and "ldromSize: 0x2000" in big
    assert "pdid: 0xb00" in text and "pdid: 0x100" in big   # CHIP_SERIES_NUM_B and _I


def test_flash_wear_counts_the_data_sheets_cycles():
    from simora.flashwear import endurance
    assert endurance({"platform": "numicro:M031FB0AE", "engine": "renode"}) == 20_000


def test_setup_notes_say_why_the_chip_does_not_sleep_or_wake():
    from simora.runexpect import setup_note
    assert "clock stops in power-down" in setup_note("a running source") and "wake-up (WKEN)" in setup_note("WKEN")
    assert setup_note("clock") == "the unit's clock is off" and setup_note("SDA SCL") == "no pin carries SDA, SCL"
    assert setup_note("a place on the M032SE3AE") == "the M032SE3AE has no such unit"
    assert "sys: Miscellaneous.SimoraNumicroSys" in (text := numicro.generate("M031FB0AE")) and "IRQ -> nvic@28" in text


def test_battery_knows_the_m031():
    from simora.battery import chip_of, currents
    assert chip_of({"platform": "numicro:M031FB0AE"}) == "m031" and chip_of({"platform": "numicro:M032SE3AE"}) == "m032"
    assert currents("m032")["light"] == 0.0125 and currents("m031", 48)["idle"] == 3.85


def test_the_rtc_and_the_brown_out_detector_have_their_interrupts():
    text = numicro.generate("M031KIAAE")
    assert re.search(r"^rtc: Miscellaneous\.SimoraNumicroRtc @ sysbus 0x40041000\n    sys: sys\n    IRQ -> nvic@31$", text, re.M)   # M031Series.h: RTC_IRQn, BOD_IRQn
    assert "    BOD -> nvic@0\n" in text
    assert re.search(r"^rtc: Miscellaneous\.SimoraNumicroMissing", numicro.generate("M032SE3AE"), re.M)   # the data sheet's selection guide: no RTC


def test_the_supply_step_is_for_the_boards_that_model_it(tmp_path):
    from simora.check import check
    from simora.runtext import _describe
    p = tmp_path / "s.yaml"
    for board, told in (('engine: renode, platform: "numicro:M031KIAAE", uart: uart0', False), ("engine: renode, platform: platforms/cpus/stm32f4.repl, uart: usart1", False),
                        ("engine: renode, platform: platforms/cpus/nrf52840.repl, uart: uart0", False), ("engine: qemu, platform: esp32c3, uart: uart0", False),
                        ("engine: esp-emu, platform: esp32c6, uart: uart0", True), ("engine: renode, platform: platforms/cpus/imxrt1064.repl, uart: lpuart1", True)):
        p.write_text(f"board: {{name: n, {board}}}\nfirmware: f.elf\nsteps:\n  - supply: 2.4\n")
        assert any("steps[0].supply: the supply voltage is modelled on" in m for m in check(p)[2]) == told
    assert _describe({"supply": 2.4}) == "supply 2.4 V"
