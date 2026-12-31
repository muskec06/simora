# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The Renode log cap: past SIMORA_ENGINE_LOG_MB only errors are logged (a firmware fault loop filled the disk)."""
from simora.engines import renode
from simora.runexpect import Expectations


def test_log_over_the_cap_switches_renode_to_errors_once(tmp_path, monkeypatch):
    monkeypatch.setattr(renode, "LOG_CAP", 1000)
    e = renode.Renode.__new__(renode.Renode)
    sent = []
    e.cmd = lambda line, timeout=60: sent.append(line) or ""
    e._log_path, e._log_muted = tmp_path / "renode.log", False
    e._log_path.write_text("x" * 999)
    e._cap_log()
    assert sent == []
    e._log_path.write_text("x" * 1001)
    e._cap_log()
    e._cap_log()
    assert sent == ["logLevel 3"] and "only errors" in e._log_path.read_text()


def test_bus_faults_counts_unmapped_accesses_across_calls(tmp_path):
    e = renode.Renode.__new__(renode.Renode)
    e._log_path = tmp_path / "renode.log"
    line = "[07:53:49.5850]  [WARNING] sysbus: [cpu: 0x80073E0] ReadByte from non existing peripheral at 0x2005439{}.\n"
    e._log_path.write_text("[INFO] simora: Machine started.\n")
    assert e.bus_faults() is None
    with open(e._log_path, "a") as f:
        f.write(line.format("E") + line.format("F"))
    first = e.bus_faults()
    with open(e._log_path, "a") as f:
        f.write("[WARNING] sysbus: [cpu: 0x8000100] WriteDoubleWord to non existing peripheral at 0x60000000.\n")
    both = e.bus_faults()
    assert first["count"] == 2 and first["first"] == {"pc": "0x80073E0", "access": "ReadByte", "address": "0x2005439E"}
    assert both["count"] == 3 and both["last"]["access"] == "WriteDoubleWord" and both["first"] == first["first"]


def test_a_pwm_on_an_input_pin_is_a_fault_of_the_chips_setup(tmp_path):
    e = renode.Renode.__new__(renode.Renode)
    e._log_path = tmp_path / "renode.log"
    e._log_path.write_text("[ERROR] pwm0: Simora: PWM on P0.14, which is not an output (DIR)\n")
    assert e.setup_faults() == [("pwm0", "output P0.14")]
    e._log_path.write_text("[INFO] pwm0: nothing\n")
    assert e.setup_faults() == []


def test_an_i2c_address_that_nobody_has_reaches_the_hint(tmp_path):
    e = renode.Renode.__new__(renode.Renode)
    e._log_path = tmp_path / "renode.log"
    e._log_path.write_text("".join(f"[WARNING] {u}: nobody at I2C address 0x{a:02X}\n" for u, a in (("i2c1", 0x76), ("lpi2c2", 0x20), ("i2c1", 0), ("i2c1", 0x77))))
    assert e.i2c_nobody() == {"i2c1": [0x76, 0x77], "lpi2c2": [0x20]}
    r = Expectations.__new__(Expectations)
    r.engine = e
    assert r.unanswered()[0].startswith("nobody answers on i2c1 at 0x76, 0x77, which the firmware asks")
    e._log_path.write_text("".join(f"[WARNING] i2c1: nobody at I2C address 0x{a:02X}\n" for a in range(8, 120)))
    assert r.unanswered() == ["the firmware asked 112 addresses on i2c1 without an answer, as a bus scan does"]


def test_spi_bytes_that_no_part_gets_reach_the_hint(tmp_path):
    e = renode.Renode.__new__(renode.Renode)
    e._log_path = tmp_path / "renode.log"
    e._log_path.write_text("[WARNING] spiNobody: nobody on SPI: spi1 1 gpioPortA:4=1/1\n"
                           "[WARNING] spiNobody: nobody on SPI: spi1 64 gpioPortA:4=64/8 gpioPortB:0=12/1 gpioPortC:13=64/1\n[WARNING] spiNobody: nobody on SPI: spi2 8\n")
    assert e.spi_nobody() == {"spi1": (64, {"PA4": (64, 8), "PB0": (12, 1), "PC13": (64, 1)}), "spi2": (8, {})}   # PC13: a lamp that stays on
    r = Expectations.__new__(Expectations)
    r.engine, r.board = e, {}
    assert r.unselected()[0].startswith("spi1: the firmware talks with PA4 low and no part is there") and "no part is on this bus" in r.unselected()[1]
    r.board = {"parts": [{"name": "f", "bus": "spi2", "cs": "PB1"}], "gpio_parts": [{"name": "l", "pin": "PA4"}]}   # PA4 is somebody's; clocks without a select are no fault
    assert ["PC13 low" in n for n in r.unselected()] == [True]
    e._log_path.write_text("nobody on SPI: spi2 1 gpio0:22=1/1\n")
    assert list(e.spi_nobody()["spi2"][1]) == ["P0.22"]
    e.imxrt = True
    assert list(e.spi_nobody()["spi2"][1]) == ["GPIO0_IO22"]


def test_esp_engines_tell_spi_bytes_without_a_part(tmp_path):
    from types import SimpleNamespace

    from simora.engines import espemu, qemu
    q = qemu.Qemu.__new__(qemu.Qemu)
    log = tmp_path / "qemu.log"
    log.write_text("simora: nobody on SPI: spi2 1 GPIO5=1/1\nsimora: nobody on SPI: spi2 32 GPIO5=32/4 GPIO2=20/9\n")
    q.log = SimpleNamespace(name=str(log))
    assert q.spi_nobody() == {"spi2": (32, {"GPIO5": (32, 4), "GPIO2": (20, 9)})}
    e = espemu.EspEmu.__new__(espemu.EspEmu)
    e._unowned, e._falls, e._spi_buses = {}, {10: 1}, set()
    for low, sent, falls in ((10, b"\x9f", 1), (10, b"\0\0", 1), (10, b"\x03", 2), (16, b"\0", 2)):   # the levels of all pins come with each; GPIO16 never was high
        e._falls[10] = falls
        assert e._spi_unowned({1: 2, 3: sent, 4: len(sent), 5: ~(1 << low) & 0x7FFFFFFF}) == b"\xff" * len(sent)
    assert e.spi_nobody() == {"spi2": (5, {"GPIO10": (4, 2)})}
    board = {"machine": "esp32c6", "buses": {"spi2": {"sck": "GPIO6", "mosi": "GPIO7", "miso": "GPIO2"}}}
    heard = len(espemu.claims(board, [], {})) - len(espemu.claims({**board, "buses": {}}, [], {}))
    assert heard == len(espemu.GPIOS["esp32c6"]) - 3   # one for each pin that is no line of the bus
