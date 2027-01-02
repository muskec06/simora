# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
import pytest
"""BH1750, INA226, MCP4725 and PCA9685 models."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402


def test_bh1750_counts_and_power_states():
    b = model.load("bh1750")
    b.strict = False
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
    i.strict = False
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


def _crc(data):
    crc = 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc << 1 ^ 0x31) & 0xFF if crc & 0x80 else crc << 1 & 0xFF
    return crc


def test_pcf8574_latch_and_external_pins():
    p = model.load("pcf8574")
    assert p.i2c_read(1) == b"\xff"                      # power-on: all high
    p.i2c_write(bytes([0xFE]))
    assert p.i2c_read(1) == b"\xfe"                      # written low reads low
    p.set_input("pins", 0x7F)                            # outside pulls pin 7 low
    assert p.i2c_read(1) == b"\x7e"
    p.i2c_write(bytes([0x00]))
    p.set_input("pins", 0xFF)
    assert p.i2c_read(1) == b"\x00"                      # a pin written low cannot be pulled high


def test_sht4x_measure_and_serial():
    s = model.load("sht4x")
    s.strict = False
    s.set_input("temperature_c", 23.5)
    s.set_input("humidity_pct", 45)
    s.i2c_write(bytes([0xFD]))
    r = s.i2c_read(1) + s.i2c_read(5)                    # byte-wise
    assert abs(-45 + 175 * (r[0] << 8 | r[1]) / 65535 - 23.5) < 0.01
    assert abs(-6 + 125 * (r[3] << 8 | r[4]) / 65535 - 45) < 0.01
    assert r[2] == _crc(r[:2]) and r[5] == _crc(r[3:5])
    s.i2c_write(bytes([0x89]))
    f = s.i2c_read(6)
    assert f[0] << 24 | f[1] << 16 | f[3] << 8 | f[4] == 0x0A1B2C3D


def test_scd4x_periodic_cycle_on_the_virtual_clock():
    c = model.load("scd4x")
    c.set_input("co2_ppm", 800)
    c.set_input("temperature_c", 24.0)
    c.set_input("humidity_pct", 40)
    c.now = 0.0
    c.i2c_write(bytes([0x21, 0xB1]))
    c.now = 4.9
    c.i2c_write(bytes([0xE4, 0xB8]))
    assert c.i2c_read(3)[:2] == b"\x80\x00"              # nothing yet: bits 10..0 are zero
    c.now = 5.0
    c.i2c_write(bytes([0xE4, 0xB8]))
    assert int.from_bytes(c.i2c_read(3)[:2], "big") & 0x7FF
    c.i2c_write(bytes([0xEC, 0x05]))
    f = c.i2c_read(1) + c.i2c_read(8)
    assert int.from_bytes(f[0:2], "big") == 800
    assert abs(-45 + 175 * int.from_bytes(f[3:5], "big") / 65536 - 24.0) < 0.01
    assert abs(100 * int.from_bytes(f[6:8], "big") / 65536 - 40) < 0.01
    assert f[2] == _crc(f[0:2]) and f[5] == _crc(f[3:5]) and f[8] == _crc(f[6:8])
    c.i2c_write(bytes([0xE4, 0xB8]))
    assert c.i2c_read(3)[:2] == b"\x80\x00"              # reading cleared it
    c.now = 10.0
    c.i2c_write(bytes([0xE4, 0xB8]))
    assert int.from_bytes(c.i2c_read(3)[:2], "big") & 0x7FF
    c.i2c_write(bytes([0x3F, 0x86]))                     # stop
    c.i2c_write(bytes([0xE4, 0xB8]))
    assert c.i2c_read(3)[:2] == b"\x80\x00"


def _burst(dev, reg, n):
    dev.i2c_write(bytes([reg]))
    return dev.i2c_read(n)


def test_lis2dw12_id_scaling_and_drdy():
    a = model.load("lis2dw12")
    assert _burst(a, 0x0F, 1) == b"\x44"
    a.set_input("x_mg", 500)
    a.set_input("z_mg", -250)
    assert _burst(a, 0x27, 1) == b"\x00"                 # ODR 0: powered down
    a.i2c_write(bytes([0x20, 0x51]))                     # 100 Hz, high performance
    assert _burst(a, 0x27, 1) == b"\x01"
    r = _burst(a, 0x28, 6)
    x, z = (int.from_bytes(r[i:i + 2], "little", signed=True) >> 2 for i in (0, 4))
    assert abs(x * 0.244 - 500) < 0.3 and abs(z * 0.244 + 250) < 0.3
    assert a.regs[0x27] == 0                             # reading OUT_Z_H consumed the sample
    assert _burst(a, 0x27, 1) == b"\x01"                 # the next one is in at the next status read
    a.i2c_write(bytes([0x25, 0x30]))                     # 16 g: 1.952 mg per digit
    r = _burst(a, 0x28, 6)
    assert abs((int.from_bytes(r[0:2], "little", signed=True) >> 2) * 1.952 - 500) < 1.0


def test_lsm6dso_id_scaling_and_flags():
    m = model.load("lsm6dso")
    assert _burst(m, 0x0F, 1) == b"\x6c"
    m.set_input("az_mg", 1000)
    m.set_input("gx_dps", 87.5)
    m.i2c_write(bytes([0x10, 0x40]))                     # accelerometer 104 Hz, 2 g
    assert _burst(m, 0x1E, 1) == b"\x01"                 # the gyroscope is still off
    m.i2c_write(bytes([0x11, 0x40]))                     # gyroscope 104 Hz, 250 dps
    assert _burst(m, 0x1E, 1) == b"\x03"
    g = _burst(m, 0x22, 6)
    assert int.from_bytes(g[0:2], "little", signed=True) == 10000   # 87.5 dps / 8.75 mdps
    assert m.regs[0x1E] & 2 == 0 and m.regs[0x1E] & 1        # GDA cleared, XLDA still waiting
    a = _burst(m, 0x28, 6)
    assert abs(int.from_bytes(a[4:6], "little", signed=True) * 0.061 - 1000) < 0.1
    m.i2c_write(bytes([0x10, 0x48]))                     # FS_XL = 2: 4 g, 0.122 mg per digit
    a = _burst(m, 0x28, 6)
    assert int.from_bytes(a[4:6], "little", signed=True) == 8197
    m.i2c_write(bytes([0x12, 0x01]))                     # SW_RESET
    assert m.regs[0x12] == 0x04 and m.regs[0x10] == 0


def test_mpu6050_sleep_ranges_temperature_and_reset():
    m = model.load("mpu6050")
    assert _burst(m, 0x75, 1) == b"\x68" and m.regs[0x6B] == 0x40
    assert _burst(m, 0x3B, 14) == bytes(14)                       # asleep after power-on: outputs hold at 0
    m.i2c_write(bytes([0x6B, 0x01]))                              # wake, CLKSEL 1
    d = _burst(m, 0x3B, 14)
    v = [int.from_bytes(d[i:i + 2], "big", signed=True) for i in range(0, 14, 2)]
    assert v[2] == 16384 and v[0] == v[1] == 0                    # lying flat: 1 g on Z at 2 g full scale
    assert abs(v[3] / 340 + 36.53 - 25.0) < 0.003                 # default 25 C
    m.set_input("gx_dps", 100)
    m.i2c_write(bytes([0x1B, 0x18, 0x08]))                        # FS_SEL 3 (16.4 LSB/dps), AFS_SEL 1 (8192 LSB/g)
    d = _burst(m, 0x3B, 14)
    assert int.from_bytes(d[8:10], "big", signed=True) == 1640
    assert int.from_bytes(d[4:6], "big", signed=True) == 8192
    m.i2c_write(bytes([0x1B, 0x00]))                              # back to 250 dps full scale
    m.set_input("gx_dps", 300)                                    # beyond full scale: saturates
    assert int.from_bytes(_burst(m, 0x43, 2), "big", signed=True) == 32767
    m.i2c_write(bytes([0x6B, 0x80]))                              # DEVICE_RESET
    assert m.regs[0x6B] == 0x40 and m.regs[0x1B] == 0


def test_mpu6500_and_mpu9250_differ_where_their_register_map_does():
    for name, who in (("mpu6500", 0x70), ("mpu9250", 0x71)):
        m = model.load(name)
        assert _burst(m, 0x75, 1)[0] == who and m.regs[0x6B] == 0x01
        m.set_input("temperature_c", 45)
        d = _burst(m, 0x3B, 14)                                   # awake after power-on
        assert int.from_bytes(d[4:6], "big", signed=True) == 16384
        assert int.from_bytes(d[6:8], "big", signed=True) == round((45 - 21) * 333.87)
        assert int.from_bytes(_burst(model.load(name), 0x3F, 2), "big", signed=True) == 16384   # one axis alone, as the first read
        m.i2c_write(bytes([0x1C, 0x08, 0x03]))                    # 4 g, filter 3 in ACCEL_CONFIG_2
        assert m.regs[0x1D] == 3 and int.from_bytes(_burst(m, 0x3F, 2), "big", signed=True) == 8192
        for stopped in (0x41, 0x07):                              # asleep, or without a clock
            m.i2c_write(bytes([0x6B, stopped]))
            m.set_input("az_mg", -500 if stopped == 7 else 500)
            assert int.from_bytes(_burst(m, 0x3B, 6)[4:6], "big", signed=True) == 8192
        m.i2c_write(bytes([0x6B, 0x80]))                          # H_RESET
        assert m.regs[0x6B] == 0x01 and m.regs[0x1C] == m.regs[0x1D] == 0


def test_dht_frames_carry_tenths_sign_and_checksum():
    m = model.load("dht22")
    m.set_input("temperature_c", -10.1)
    m.set_input("humidity_pct", 65.2)
    f = m.frame()
    assert f["nbits"] == 40 and f["min_low_ns"] == 1_000_000
    assert f["bits"].to_bytes(5, "big") == bytes([0x02, 0x8C, 0x80, 0x65, 0x73])   # 652, sign + 101, sum
    assert (f["high0_ns"], f["high1_ns"], f["bit_low_ns"]) == (27_000, 70_000, 50_000)
    d = model.load("dht11")
    d.set_input("temperature_c", 23.4)
    d.set_input("humidity_pct", 50)
    f = d.frame()
    assert f["min_low_ns"] == 18_000_000 and f["bits"].to_bytes(5, "big") == bytes([50, 0, 23, 4, 77])


def test_a_dht_tells_an_old_answer():
    """An answer carries what was measured at the one before: told until the next answer, and with `timing: warn` only after a long pause."""
    for warn in (False, True):
        m = model.load("dht22")
        m.warn = warn
        m.set_input("temperature_c", 20.0)
        m.frame()
        m.frame_sent(2.0)
        assert m.early == ""                              # the value has not changed
        m.set_input("temperature_c", 30.0)
        m.frame_sent(4.0)
        assert m.early.startswith("answered with what it measured 2.0 s before") and not m.told   # an app that reads every 2 s is right
        m.frame_sent(6.0)
        assert m.early == ""
        m.set_input("temperature_c", 25.0)
        m.frame_sent(18.0)
        assert m.early.startswith("answered with what it measured 12.0 s before") and bool(m.told) == warn
    m = model.load("dht22")
    m.strict = False                                      # lenient: always the value of now
    m.set_input("temperature_c", 30.0)
    m.frame()
    m.frame_sent(20.0)
    assert m.early == ""


def test_pin_parts_are_checked():
    from simora.check import _wiring
    spec = {"name": "dht22", "bus": {"pin": {}}}
    assert _wiring({"name": "t", "model": "dht22", "bus": "pin", "pin": "GPIO4"}, spec, "qemu", "p") == []
    assert any("needs pin" in e for e in _wiring({"name": "t", "model": "dht22", "bus": "pin"}, spec, "qemu", "p"))
    assert not _wiring({"name": "t", "model": "dht22", "bus": "pin", "pin": "PA1"}, spec, "renode", "p")   # Renode: PinParts.cs
    assert any("not a single-wire" in e for e in _wiring({"name": "t", "model": "bme280", "bus": "pin", "pin": "GPIO4"},
                                                         {"name": "bme280", "bus": {"i2c": {}}}, "qemu", "p"))


def test_hcsr04_echo_width_is_the_round_trip_at_340_m_s():
    m = model.load("hcsr04")
    m.set_input("distance_cm", 150)
    e = m.echo()
    assert e["width_ns"] == round(2 * 1.5 / 340 * 1e9) and e["min_high_ns"] == 10_000 and e["delay_ns"] == 200_000
    with pytest.raises(ValueError, match="outside 2..400"):   # the datasheet's 2-400 cm range
        m.set_input("distance_cm", 1)


def _lcd_send(m, byte, rs, bl=0x08):
    out = []
    for n in (byte >> 4, byte & 15):
        d = n << 4 | bl | (1 if rs else 0)
        out += [d | 0x04, d]
    m.i2c_write(bytes(out))


def test_lcd1602_init_text_lines_shift_and_backlight():
    m = model.load("lcd1602")
    m.strict = False
    for n in (3, 3, 3, 2):                                  # initialisation by instruction, single nibbles
        m.i2c_write(bytes([n << 4 | 0x0C, n << 4 | 0x08]))
    for c in (0x28, 0x0C, 0x06, 0x01):
        _lcd_send(m, c, False)
    for ch in b"Hi\\":                                       # 0x5C is the yen sign in ROM A00
        _lcd_send(m, ch, True)
    _lcd_send(m, 0xC0 | 3, False)                           # line 2, column 3
    for ch in b"ok":
        _lcd_send(m, ch, True)
    assert m.text() == "Hi¥" + " " * 13 + "\n   ok" + " " * 11
    _lcd_send(m, 0x1C, False)                               # display shift right
    assert m.rows()[0].startswith(" Hi")
    assert m.backlight
    m.i2c_write(bytes([0x00]))
    assert not m.backlight
    _lcd_send(m, 0x08, False, bl=0)                         # display off: no text
    assert m.text() == "" and m.lit() == 0


def test_bmp280_is_a_bme280_without_humidity():
    m = model.load("bmp280")
    assert m.regs[0xD0] == 0x58
    m.set_input("temperature_c", 21.5)
    m.set_input("pressure_pa", 95000)
    t, p, _ = m.expected()
    assert abs(t - 21.5) < 0.01 and abs(p - 95000) < 2
    assert "humidity_pct" not in m.current_inputs()
    assert 0xE1 not in m.access and 0xF2 not in m.access   # no humidity calibration or ctrl_hum


def test_lcd1602_strict_drops_strobes_while_busy():
    m = model.load("lcd1602")
    m.i2c_write(bytes([0x3C, 0x38]))          # 10 ms after power-up: ignored
    assert m.dropped == 1
    m.now = 0.05
    for n in (3, 3, 3, 2):
        m.i2c_write(bytes([n << 4 | 0x0C, n << 4 | 0x08]))
    for c in (0x28, 0x0C, 0x06, 0x01):
        _lcd_send(m, c, False)
    _lcd_send(m, ord("A"), True)              # still inside the 1.52 ms of clear: both nibbles dropped
    assert m.dropped == 3 and m.text().strip() == ""
    m.now += 1.6e-3
    _lcd_send(m, ord("B"), True)
    assert m.text().startswith("B")


def test_ds18b20_rom_family_and_crc():
    m = model.load("ds18b20")
    rom = m.rom()
    assert rom[0] == 0x28 and len(rom) == 8
    crc8 = type(m).onewire.__globals__["crc8"]   # the model module is loaded from its file
    assert crc8(rom[:7]) == rom[7] and crc8(rom) == 0          # a ROM with its CRC sums to 0
    m.set_input("temperature_c", -10.0625)
    assert m.onewire()["temp16"] == -161 and m.onewire()["cfg"] == 0x7F


def _tft_cmd(m, c, *args):
    m.dc = 0
    m.spi_exchange(c)
    m.dc = 1
    for a in args:
        m.spi_exchange(a)


def _tft_start(m, madctl):
    for c, a in ((0x01, ()), (0x11, ()), (0x3A, (0x55,)), (0x36, (madctl,)), (0x29, ())):
        _tft_cmd(m, c, *a)
        m.now += 0.150 if c in (0x01, 0x11) else 0.0          # the waits the datasheets ask for


def test_ili9341_reset_asleep_needs_5_ms_before_sleep_out():
    m = model.load("ili9341")
    m.now = 1.0
    _tft_cmd(m, 0x01)                                        # asleep since power-on
    m.now = 1.020
    _tft_cmd(m, 0x11)
    assert not m.sleep
    m.now = 1.2
    _tft_cmd(m, 0x01)                                        # awake: 120 ms
    m.now = 1.220
    _tft_cmd(m, 0x11)
    assert m.sleep and m.dropped == 1


def test_tft_strict_drops_commands_inside_reset_and_sleep_out_waits():
    m = model.load("st7789")
    m.now = 1.0
    _tft_cmd(m, 0x01)
    m.now = 1.004
    _tft_cmd(m, 0x3A, 0x66)                                  # inside the 5 ms after software reset
    m.now = 1.010
    _tft_cmd(m, 0x11)                                        # before 120 ms: sleep out ignored
    assert m.sleep and m.bpp == 2 and m.dropped == 2
    m.now = 1.121
    _tft_cmd(m, 0x11)
    m.now = 1.123
    _tft_cmd(m, 0x29)                                        # inside the 5 ms after sleep out
    assert not m.sleep and not m.on and m.dropped == 3
    m.now = 1.2
    _tft_cmd(m, 0x10)                                        # sleep in 79 ms after sleep out: ignored
    assert not m.sleep and m.dropped == 4
    m.strict = False
    _tft_cmd(m, 0x01)
    _tft_cmd(m, 0x11)
    _tft_cmd(m, 0x29)
    assert not m.sleep and m.on and m.dropped == 4           # lenient: nothing is checked


def test_ili9341_bgr_panel_window_and_rotation():
    m = model.load("ili9341")
    assert (m.w, m.mux) == (240, 320)
    _tft_start(m, 0x48)                                     # BGR and MX set: match the panel, true colours, the right way round
    _tft_cmd(m, 0x2A, 0, 0, 0, 1)                           # columns 0..1
    _tft_cmd(m, 0x2B, 0, 0, 0, 0)                           # row 0
    _tft_cmd(m, 0x2C, 0xF8, 0x00, 0x00, 0x1F)               # red, then blue
    assert m.rgb_rows()[0][:6] == bytes([0xF8, 0, 0, 0, 0, 0xF8])
    _tft_cmd(m, 0x36, 0x28)                                  # MV: x and y exchanged
    _tft_cmd(m, 0x2A, 0, 5, 0, 5)
    _tft_cmd(m, 0x2B, 0, 9, 0, 9)
    _tft_cmd(m, 0x2C, 0xFF, 0xFF)
    assert m.rgb_rows()[5][230 * 3:230 * 3 + 3] == b"\xf8\xfc\xf8"   # a quarter turn: row 5, the tenth column from the right
    assert m.lit() == 3


@pytest.mark.parametrize("madctl, turned", [(0x48, 0), (0x28, 1), (0x88, 2), (0xE8, 3)])
def test_ili9341_rotations_of_the_known_libraries_turn_the_picture_and_never_mirror_it(madctl, turned):
    """Adafruit_ILI9341::setRotation(0..3) and TFT_eSPI: an L of three pixels stays an L."""
    m = model.load("ili9341")
    _tft_start(m, madctl)
    for x, y in ((0, 0), (1, 0), (0, 1), (0, 2)):
        _tft_cmd(m, 0x2A, 0, x, 0, x)
        _tft_cmd(m, 0x2B, 0, y, 0, y)
        _tft_cmd(m, 0x2C, 0xFF, 0xFF)
    got = {(i // 3, y) for y, row in enumerate(m.rgb_rows()) for i in range(0, len(row), 3) if row[i]}
    want = {(0, 0), (1, 0), (0, 1), (0, 2)}
    w, h = (240, 320) if turned % 2 == 0 else (320, 240)
    for _ in range(turned):                                  # a quarter turn clockwise
        want, w, h = {(h - 1 - y, x) for x, y in want}, h, w
    assert got == want


def test_st7789_ips_panel_needs_inversion_on():
    m = model.load("st7789")
    _tft_start(m, 0x00)
    assert m.lit() == 240 * 240                              # inversion off on an IPS panel: all white
    _tft_cmd(m, 0x21)
    assert m.lit() == 0
    _tft_cmd(m, 0x28)
    assert m.lit() == 0 and not m.on


def test_vl53l0x_pages_spad_handshake_and_single_shot_timing():
    m = model.load("vl53l0x")
    w = lambda a, v: m.i2c_write(bytes([a, v]))                   # noqa: E731
    assert _burst(m, 0xC0, 1) == b"\xEE"
    w(0xFF, 0x07); w(0x94, 0x6B); w(0x83, 0x00)
    assert _burst(m, 0x83, 1) != b"\x00" and _burst(m, 0x92, 1) == bytes([0x85])
    w(0xFF, 0x00)
    assert _burst(m, 0x83, 1) == b"\x00"                          # page 0 is its own register file
    m.set_input("distance_mm", 412)
    m.now = 1.0
    w(0x00, 0x01)
    assert _burst(m, 0x00, 1) == b"\x00"                          # start bit reads back clear
    assert _burst(m, 0x13, 1)[0] & 7 == 0                         # strict: not ready before 30 ms
    m.now = 1.031
    assert _burst(m, 0x13, 1)[0] & 7 and _burst(m, 0x1E, 2) == (412).to_bytes(2, "big")
    w(0x0B, 0x01)
    assert _burst(m, 0x13, 1)[0] & 7 == 0
    m.strict = False
    w(0x00, 0x01)
    assert _burst(m, 0x13, 1)[0] & 7                              # lenient: ready at once
