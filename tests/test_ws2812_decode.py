# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""WS2812 frames decoded from pin edges (runner._ws2812)."""
from simora.runner import Run


def wave(data: bytes, t0=1.0, t1=0.9e-6, t0h=0.3e-6, period=1.25e-6):
    ev, t, prev = [], t0, 0
    for byte in data:
        for k in range(7, -1, -1):
            hi = t1 if byte >> k & 1 else t0h
            ev += [("GPIO18", 1, t, prev), ("GPIO18", 0, t + hi, 1)]
            prev, t = 0, t + period
    return ev, t


def runner(events, vt):
    r = Run.__new__(Run)
    r.pin_events, r._pin_since, r.vt = events, 0.0, vt
    return r


def test_two_frames_last_wins():
    a, end = wave(bytes([0, 255, 0]))
    b, end = wave(bytes([0, 255, 0, 0, 0, 255]), t0=end + 100e-6)
    r = runner(a + b, end + 60e-6)
    assert r._ws2812_leds(r._ws2812("GPIO18")) == ["#ff0000", "#0000ff"]   # GRB on the wire


def test_frame_not_ended_yet():
    a, end = wave(bytes([1, 2, 3]))
    assert runner(a, end + 10e-6)._ws2812("GPIO18") is None   # line low < 50 us: still sending
    assert runner(a, end + 60e-6)._ws2812("GPIO18") == bytes([1, 2, 3])
