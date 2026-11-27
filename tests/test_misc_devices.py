"""BH1750, INA226, MCP4725 and PCA9685 models."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402


def test_bh1750_counts_and_power_states():
    b = model.load("bh1750")
    b.set_input("lux", 300)
    assert b.i2c_read(2) == b"\x00\x00"                  # powered down
    b.i2c_write(bytes([0x01]))
    b.i2c_write(bytes([0x10]))
    r = b.i2c_read(1) + b.i2c_read(1)                    # byte-wise
    assert (r[0] << 8 | r[1]) == 360                     # 300 lx * 1.2
    b.i2c_write(bytes([0x42]))                           # MTreg high bits: 69 -> 0x42 << ... keeps the model alive
    b.i2c_write(bytes([0x20]))                           # one-time: powers down after the read
    assert b.i2c_read(2) != b"\x00\x00"
    assert b.i2c_read(2) == b"\x00\x00"


def test_ina226_ids_and_scaling():
    i = model.load("ina226")
    i.set_input("bus_v", 12)
    i.set_input("shunt_mv", 25)
    i.i2c_write(bytes([0xFF]))
    assert i.i2c_read(2) == bytes([0x22, 0x60])
    i.i2c_write(bytes([1]))
    assert int.from_bytes(i.i2c_read(2), "big") == 10000   # 2.5 uV per digit
    i.i2c_write(bytes([5, 0x08, 0x00]))                    # calibration 2048: current = shunt digits
    i.i2c_write(bytes([4]))
    assert int.from_bytes(i.i2c_read(2), "big") == 10000


def test_mcp4725_frames_and_eeprom_busy():
    m = model.load("mcp4725")
    m.now = 0.0
    assert m.i2c_read(5)[1:3] == bytes([0x80, 0x00])      # power-up: DAC = EEPROM = 800h
    m.i2c_write(bytes([0x08, 0x00]))                       # fast mode: 800h again, no EEPROM
    m.i2c_write(bytes([0x60, 0x3E, 0x80]))                 # DAC and EEPROM: 3E8h
    assert m.i2c_read(1)[0] & 0x80 == 0                    # busy
    m.now = 0.03
    f = m.i2c_read(5)
    assert f[0] & 0x80 and f[1] == 0x3E and f[2] == 0x80 and f[3] == 0x03 and f[4] == 0xE8


def test_pca9685_prescale_needs_sleep():
    p = model.load("pca9685")
    p.i2c_write(bytes([0x00, 0x20]))                       # awake (power-up has SLEEP set)
    p.i2c_write(bytes([0xFE, 50]))                         # awake: ignored
    p.i2c_write(bytes([0xFE]))
    assert p.i2c_read(1)[0] == 0x1E
    p.i2c_write(bytes([0x00, 0x30]))                       # AI + SLEEP
    p.i2c_write(bytes([0xFE, 121]))
    p.i2c_write(bytes([0xFE]))
    assert p.i2c_read(1)[0] == 121
    p.i2c_write(bytes([0x06, 0, 0, 0, 0x08]))              # LED0 off count 800h, auto-increment
    p.i2c_write(bytes([0x09]))
    assert p.i2c_read(1)[0] == 0x08
