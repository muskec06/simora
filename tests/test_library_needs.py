# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What well-known libraries ask of the parts (46/03): second addresses, results that stay, settings that read back. The libraries themselves: checks/libraries.py."""
from simora import model
from simora.bridge import ModelServer
from simora.secondaddr import serve

from models.scd4x import word


def _second(name, address=0x50):
    m = model.load(name)
    board = {"parts": [{"name": "a", "model": name, "bus": "i2c0", "address": address}]}
    first = ModelServer(m, address, lambda: 0.0)
    seconds = serve(board, {"a": m}, {"a": first}, lambda: 0.0, ModelServer)
    return m, first, seconds


def test_fram_tells_its_identity_for_its_own_address_only():
    m, first, seconds = _second("mb85rc256v", 0x51)
    srv = seconds["a_at_7c"]
    try:
        assert srv.entry == {"name": "a_at_7c", "bus": "i2c0", "address": 0x7C} and srv.lock is first.lock
        srv.command("W A2")
        assert srv.command("R 3") == "00 A5 10"
        srv.command("W A0")                       # the identity of 0x50, which is not there
        assert srv.command("R 3") == "FF FF FF"
    finally:
        srv.close()
        first.close()


def test_a_part_at_the_second_address_goes_first():
    m = model.load("mpu9250")
    board = {"parts": [{"name": "a", "model": "mpu9250", "bus": "i2c0", "address": 0x68}, {"name": "b", "model": "mpu9250", "bus": "i2c0", "address": 0x0C}]}
    assert serve(board, {"a": m, "b": m}, {}, lambda: 0.0, ModelServer) == {}


def test_magnetometer_at_its_address_with_bypass():
    m, first, seconds = _second("mpu9250", 0x68)
    srv = seconds["a_at_0c"]
    try:
        m.set_input("mx_ut", 30.0)
        assert srv.command("S") == "NACK"         # not connected to the bus
        m.i2c_write(bytes([0x37, 0x02]))
        assert srv.command("S") == "OK"
        srv.command("W 00")
        assert srv.command("R 1") == "48"
        m.now = 1.0
        srv.command("W 0A 11")                    # one measurement, 16 bits
        srv.command("W 02")
        assert srv.command("R 1") == "00"
        m.now = 1.0073
        srv.command("W 02")
        assert srv.command("R 1") == "01"
        srv.command("W 03")
        assert int.from_bytes(bytes.fromhex(srv.command("R 2")), "little") == round(30 / 4912 * 32760)
        m.i2c_write(bytes([0x6A, 0x20]))          # the part's own master takes the bus
        assert srv.command("S") == "NACK"
    finally:
        srv.close()
        first.close()


def test_magnetometer_through_the_parts_own_master():
    m = model.load("mpu9250")
    m.set_input("mz_ut", -40.0)

    def put(reg, *values):
        m.i2c_write(bytes([reg, *values]))
    put(0x6A, 0x20)
    put(0x63, 0x16)                               # SLV0 writes CNTL1: 16 bits, 100 Hz
    put(0x25, 0x0C, 0x0A, 0x81)
    m.now = 0.02
    put(0x25, 0x8C, 0x03, 0x87)                   # and then reads seven bytes from HXL on
    put(0x49)
    got = m.i2c_read(7)
    assert int.from_bytes(got[4:6], "little", signed=True) == round(-40 / 4912 * 32760) and got[6] == 0x10


def test_data_ready_follows_the_sample_rate():
    m = model.load("mpu6500")
    m.i2c_write(bytes([0x19, 9]))                 # 1 kHz / 10
    m.i2c_write(bytes([0x1A, 1]))

    def ready(at):
        m.now = at
        m.i2c_write(bytes([0x3A]))
        return m.i2c_read(1)[0]
    ready(1.0)
    assert [ready(1.005), ready(1.0101), ready(1.0102)] == [0, 1, 0]


def test_ina219_keeps_its_result_over_a_new_configuration():
    m = model.load("ina219")
    m.set_input("bus_v", 12.0)

    def bus(at):
        m.now = at
        m.i2c_write(bytes([2]))
        return (int.from_bytes(m.i2c_read(2), "big") >> 3) * 4
    assert bus(0.0005) == 0 and bus(0.002) == 12000
    m.i2c_write(bytes([0, 0x39, 0x9F]))
    m.set_input("bus_v", 5.0)
    assert bus(0.0021) == 12000 and bus(0.0040) == 5000
    m.i2c_write(bytes([0, 0x80, 0x00]))           # a reset clears it
    assert bus(0.0041) == 0


def test_scd4x_settings_single_shot_and_low_power():
    m = model.load("scd4x")
    m.set_input("co2_ppm", 800)

    def ask(cmd, count=3, *value):
        m.i2c_write(cmd.to_bytes(2, "big") + b"".join(value))
        return m.i2c_read(count)
    assert ask(0x202F) == word(0x1000) and ask(0x2313) == word(1)
    ask(0x2416, 3, word(0))
    assert ask(0x2313) == word(0)
    ask(0x3646)                                   # re-initialisation: what was not persisted is gone
    assert ask(0x2313) == word(1)
    ask(0x2427, 3, word(900))
    ask(0x3615)
    ask(0x3646)
    assert ask(0x2322) == word(900)
    ask(0x219D)
    m.now += 4.9
    assert ask(0xE4B8) == word(0x8000)
    m.now += 0.2
    assert ask(0xE4B8) == word(0x8006) and ask(0xEC05)[:2] == (800).to_bytes(2, "big")
    m.now += 10
    assert ask(0xE4B8) == word(0x8000)            # one only
    ask(0x21AC)
    m.now += 29
    assert ask(0xE4B8) == word(0x8000)
    m.now += 1.1
    assert ask(0xE4B8) == word(0x8006)


def test_aht20_status_polls_do_not_eat_the_frame():
    m = model.load("aht20")
    m.set_input("temperature_c", 25.0)
    m.i2c_write(bytes([0xAC, 0x33, 0x00]))
    m.now += 0.081
    status = m.i2c_read(1)
    m.i2c_stop()
    assert m.i2c_read(7)[0] == status[0] == 0x18


def test_max17048_refuses_the_last_byte_of_its_reset():
    m = model.load("max17048")
    srv = ModelServer(m, 0x36, lambda: 0.0)
    try:
        assert srv.command("S 100000") == "OK N FE5400"
        m.r[0x0C] = 0
        srv.command("W FE 54 00")
        assert m.r[0x0C] != 0
    finally:
        srv.close()
