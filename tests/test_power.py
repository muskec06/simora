# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`power: cycle`: what an external part keeps, the time of the second engine, and that a restart of the chip alone changes no part."""
import socket

import pytest

from simora.bridge import ModelServer, SpiBusServer
from simora.model import load


def ask(srv, *lines):
    with socket.create_connection(("127.0.0.1", srv.port), timeout=5) as s:
        f = s.makefile("rw")
        out = []
        for line in lines:
            f.write(line + "\n")
            f.flush()
            out.append(f.readline().strip())
        return out


@pytest.fixture
def eeprom():
    m = load("eeprom_24lc256")
    m.now = 1.0
    m.i2c_write(bytes([0, 0, 1, 2]))
    return m


def test_an_eeprom_keeps_what_was_written(eeprom):
    eeprom.now += 0.006   # TWC is 5 ms
    eeprom.power_cycle()
    assert eeprom.mem[:2] == bytes([1, 2]) and not eeprom.busy()


def test_an_interrupted_write_cycle_is_lost(eeprom):
    eeprom.mem[2] = 7
    eeprom.power_cycle()
    assert eeprom.mem[:3] == bytes([0xFF, 0xFF, 7]) and not eeprom.busy()


def test_the_second_engine_starts_at_the_time_of_the_cut(eeprom):
    srv = ModelServer(eeprom, 0x50, lambda: 0.0)
    try:
        srv.start_s = 1.002
        assert ask(srv, "S @1000000", "S @5000000") == ["NACK", "OK"]   # 1.003 s: busy; 1.007 s: done
        assert eeprom.now == pytest.approx(1.007)
    finally:
        srv.close()


def test_a_restart_of_the_chip_is_none_of_the_part():
    m = load("bme280")
    srv = ModelServer(m, 0x76, lambda: 0.0)
    try:
        ask(srv, "W F4 27", "RESET")
        assert m.regs[0xF4] == 0x27
    finally:
        srv.close()
    tc = load("max31855")
    tc.set_input("thermocouple_c", 100)
    bus = SpiBusServer([("tc", "PA4", tc)], lambda: 0.0)
    try:
        bus.chip_select("PA4", True)
        bus.chip_select("PA4", False)
        assert ask(bus, "RESET") == ["OK"]
        assert not bus.by_cs["PA4"].selected and tc.inputs["thermocouple_c"] == 100
    finally:
        bus.close()
