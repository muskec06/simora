# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""I2C on two pins that the firmware drives by hand (phase 35/03): what bridge.py answers to the engines, and what check says."""
import pytest

from simora.bridge import I2cWires, ModelServer
from simora.check import check
from simora.model import load


@pytest.fixture
def bus():
    wires = I2cWires({"sda": "GPIO6", "scl": "GPIO7"})
    for name, address in (("mpu6050", 0x68), ("ssd1306", 0x3C)):
        srv = ModelServer(load(name), address, lambda: 0.0)
        srv.wires, wires.parts[address] = wires, srv
    yield wires
    for srv in wires.parts.values():
        srv.close()


def transfer(bus, address, write=(), read=0):
    """The lines that an engine sends for a write, a read, or both with a repeated START."""
    acks, got = [], []
    if write or not read:
        acks = [bus.command(f"W {address << 1:02X} 1")] + [bus.command(f"W {b:02X} 0") for b in write]
    if read:
        acks.append(bus.command(f"W {address << 1 | 1:02X} 1"))
        got = [bus.command("R") for _ in range(read)]
    assert bus.command("P") == "OK"
    return acks, got


def test_a_transfer_reaches_the_part_as_from_a_unit(bus):
    imu = bus.parts[0x68]
    assert transfer(bus, 0x68, [0x75], 1) == (["1"] * 3, ["68"])
    transfer(bus, 0x68, [0x6B, 0x01])
    assert transfer(bus, 0x68, [0x6B], 1)[1] == ["01"]
    assert "W 68 6B 01" in [line for _, line in imu.trace]
    # a burst goes on in the registers, as the model says for one long read
    burst = transfer(bus, 0x68, [0x3B], 14)[1]
    imu.command("W 3B")
    assert burst == imu.command("R 14").split()
    assert not bus.parts[0x3C].addressed


def test_an_address_without_a_part(bus):
    assert transfer(bus, 0x76, [0xD0], 1) == (["0", "0", "0"], ["FF"])
    transfer(bus, 0x76)
    assert bus.nobody == [0x76]


def test_a_restarted_chip_leaves_a_write_behind(bus):
    bus.command("W D0 1")
    bus.command("W 6B 0")
    assert bus.command("RESET") == "OK"
    assert transfer(bus, 0x68, [0x75], 1)[1] == ["68"]


def problems(tmp_path, *parts, board="engine: qemu, machine: esp32s3"):
    (tmp_path / "a.elf").write_bytes(b"")
    f = tmp_path / "s.yaml"
    f.write_text(f"board: {{name: b, {board}, parts: [{', '.join(parts)}]}}\nfirmware: a.elf\nsteps: [{{expect: {{uart: x}}}}]\n")
    return " ".join(check(f)[2])


def test_check(tmp_path):
    air = "{name: air, model: bme280, address: 0x76, "
    good = air + "bus: i2c, pins: {sda: GPIO6, scl: GPIO7}}"
    assert problems(tmp_path, good) == ""
    assert problems(tmp_path, good, "{name: more, model: bme280, address: 0x76, bus: i2c, pins: {sda: GPIO8, scl: GPIO9}}") == ""   # another pair of pins
    assert "0x76" in problems(tmp_path, good, good.replace("name: air", "name: more"))
    assert "needs pins: {sda" in problems(tmp_path, air + "bus: i2c}")
    assert "bus: i2c" in problems(tmp_path, air + "bus: i2c0, pins: {sda: GPIO6, scl: GPIO7}}")
    assert "2 to 7 us" in problems(tmp_path, good, board="engine: esp-emu, machine: esp32c6")
