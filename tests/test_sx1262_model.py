# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SX1262 model and the other end of its link; expected values from the formulas and tables of DS.SX1261-2 Rev. 1.2."""
import math

import pytest

from simora.model import load
from simora.services.lora import LoraAir, air_symbols, symbol_s

FREQ = 868_100_000


class Radio:
    def __init__(self, spec=None, tcxo=0, air=None):
        self.m = load("sx1262")
        self.m.set_input("tcxo", tcxo)
        self.m.reset()
        self.air = air or LoraAir(lambda: self.m.now, spec)
        self.air.attach(self.m)

    def x(self, *tx, read=0):
        self.m.spi_select()
        out = bytes(self.m.spi_exchange(b) for b in (*tx, *[0] * read))
        self.m.spi_deselect()
        return out[len(tx):]

    def wait(self, s):
        self.m.now += s
        self.m.tick()

    def setup(self, sf=7, length=255, sync=(0x14, 0x24), hz=FREQ, invert=0, dio=0x0243):
        self.x(0x8A, 1)
        self.x(0x86, *round(hz * 2 ** 25 / 32e6).to_bytes(4, "big"))
        self.x(0x95, 4, 7, 0, 1)
        self.x(0x8E, 14, 4)
        self.x(0x8B, sf, 4, 1, int(2 ** sf / 125e3 >= 0.01638))
        self.x(0x8C, 0, 8, 0, length, 1, invert)
        self.x(0x0D, 0x07, 0x40, *sync)
        self.x(0x08, *dio.to_bytes(2, "big"), *dio.to_bytes(2, "big"), 0, 0, 0, 0)

    def irq(self):
        return int.from_bytes(self.x(0x12, 0, read=2), "big")

    def send(self, data, **kw):
        self.setup(length=len(data), **kw)
        self.x(0x0E, 0, *data)
        self.x(0x83, 0, 0, 0)


def air_ms(sf, n):
    """6.1.4 again, written out for 125 kHz, 4/5, 8 preamble symbols, a CRC and an explicit header."""
    ts = 2 ** sf / 125
    de = ts >= 16.38
    return (8 + 4.25 + 8 + math.ceil(max(8 * n + 16 - 4 * sf + 8 + 20, 0) / (4 * (sf - 2 * de))) * 5) * ts


def test_time_on_air():
    assert air_symbols(7, 1, 8, 10, True, True, False) * symbol_s(7, 125e3) * 1000 == pytest.approx(air_ms(7, 10))
    assert air_symbols(12, 1, 8, 10, True, True, True) * symbol_s(12, 125e3) * 1000 == pytest.approx(air_ms(12, 10))


def test_a_packet_goes_out_and_dio1_tells_its_end():
    r = Radio()
    r.send(b"T 21.5")
    assert r.m.lines["busy"] == 1
    plans = {k: ns for k, _, ns in r.m.line_plans()}
    assert plans["busy"] == pytest.approx(126e3, abs=1)                       # table 8-2: STDBY_RC to TX
    end = 126e-6 + 200e-6 + air_ms(7, 6) / 1000                              # and the ramp SetTxParams chose
    assert plans["dio1"] == pytest.approx(end * 1e9, abs=2)
    r.wait(end - 1e-5)
    assert not r.m.lines["dio1"] and not r.air.received()
    r.wait(2e-5)
    assert r.m.lines["dio1"] == 1 and r.irq() == 1
    p = r.air.received()[0]
    assert p["data"] == "T 21.5" and p["power_dbm"] == 14 and p["air_ms"] == pytest.approx(air_ms(7, 6), abs=1e-3)
    r.x(0x02, 0xFF, 0xFF)
    assert r.irq() == 0 and r.m.lines["dio1"] == 0
    assert r.x(0xC0, read=1)[0] >> 4 & 7 == 2                                # back in STDBY_RC


@pytest.mark.parametrize("change,why", [({"sf": 8}, "SF8"), ({"sync": (0x34, 0x44)}, "sync word 0x3444"), ({"hz": 868_300_000}, "868.300 MHz"),
                                        ({"invert": 1}, "inverted IQ")])
def test_settings_that_differ_lose_the_packet(change, why):
    r = Radio()
    r.send(b"x", **change)
    r.wait(1)
    assert r.irq() & 1 and not r.air.received() and why in r.air.log()[0]["lost"]


def test_the_sx1261_amplifier_sends_nothing():
    r = Radio()
    r.setup(length=1)
    r.x(0x95, 4, 0, 1, 1)
    r.x(0x83, 0, 0, 0)
    r.wait(1)
    assert "SetPaConfig" in r.air.log()[0]["lost"]


def test_receive_with_signal_strength_and_wrong_crc():
    r = Radio()
    r.setup()
    r.x(0x82, 0xFF, 0xFF, 0xFF)
    r.wait(0.01)
    r.air.send({"data": "LED on", "rssi_dbm": -97, "snr_db": -5})
    r.x(0xC0)
    r.wait(air_ms(7, 6) / 1000 - 1e-4)
    assert not r.m.lines["dio1"]
    r.wait(2e-4)
    assert r.m.lines["dio1"] == 1 and r.irq() == 2
    n, start = r.x(0x13, 0, read=2)
    assert r.x(0x1E, start, 0, read=n) == b"LED on"
    rssi, snr, _ = r.x(0x14, 0, read=3)
    assert -rssi / 2 == -97 and (snr - 256) / 4 == -5
    r.x(0x02, 0xFF, 0xFF)
    r.air.send({"data": "LED on", "corrupt": True})                          # continuous: it still listens
    r.wait(0.1)
    assert r.irq() == 0x42
    assert not any("lost" in p for p in r.air.log())


def test_receive_timeout_and_a_packet_too_late():
    r = Radio()
    r.setup()
    r.x(0x82, *round(0.05 / 15.625e-6).to_bytes(3, "big"))
    assert {k: ns for k, _, ns in r.m.line_plans()}["dio1"] == pytest.approx(50e6, abs=8000)
    r.wait(0.0501)
    assert r.irq() == 0x200
    r.air.send({"data": "late"})
    assert "standby" in r.air.log()[0]["lost"]


def test_the_header_stops_the_receive_timer():
    r = Radio()
    r.setup()
    r.x(0x82, *round(0.05 / 15.625e-6).to_bytes(3, "big"))
    r.wait(0.02)
    r.air.send({"data": "y" * 60})                                           # longer than what is left of the 50 ms
    r.wait(air_ms(7, 60) / 1000 + 0.001)
    assert r.irq() == 2


def test_a_command_while_busy_is_lost():
    r = Radio()
    r.setup()
    r.x(0x82, 0xFF, 0xFF, 0xFF)
    r.x(0x80, 0)                                                             # 83 us have not passed
    assert r.m.dropped == 1 and r.m.mode == 5
    r.wait(100e-6)
    r.x(0x80, 0)
    assert r.m.mode == 2 and r.m.lines["busy"] == 0


def test_sleep_with_and_without_retention():
    for warm, us in ((4, 340), (0, 3500)):
        r = Radio()
        r.setup()
        r.x(0x84, warm)
        assert r.m.lines["busy"] == 1
        r.wait(0.1)
        assert r.m.lines["busy"] == 1
        r.x(0xC0, read=1)                                                    # NSS wakes it
        assert {k: ns for k, _, ns in r.m.line_plans()}["busy"] == pytest.approx(us * 1000, abs=2)
        r.wait(0.004)
        assert r.x(0x11, 0, read=1)[0] == (1 if warm else 0)
        assert (r.m.settings is not None) == bool(warm)


def test_a_tcxo_wants_its_supply():
    r = Radio(tcxo=1)
    r.send(b"x")
    r.wait(1)
    assert not r.air.received() and int.from_bytes(r.x(0x17, 0, read=2), "big") == 0x20 and "TCXO" in r.air.log()[0]["text"]
    r.x(0x97, 2, 0, 1, 0x40)                                                 # 1.8 V, 320 steps = 5 ms
    r.x(0x83, 0, 0, 0)
    assert {k: ns for k, _, ns in r.m.line_plans()}["busy"] == pytest.approx(5.126e6, abs=2)
    r.wait(1)
    assert len(r.air.received()) == 1


def test_two_radios_hear_each_other():
    a = Radio()
    b = Radio(air=a.air)
    b.setup()
    b.x(0x82, 0, 0, 0)
    b.wait(0.01)
    a.send(b"hello")
    a.wait(0.1)
    b.wait(0.2)
    assert b.irq() == 2


def test_a_cancelled_plan_tells_the_level_again():
    r = Radio()
    r.setup()
    r.x(0x82, 0, 0x10, 0)
    r.m.line_changes()
    assert "dio1" in {k for k, _, _ in r.m.line_plans()}
    r.wait(1e-3)
    r.x(0x80, 0)                                                             # no timeout will come
    assert dict(r.m.line_changes())["dio1"] == 0 and "dio1" not in {k for k, _, _ in r.m.line_plans()}
