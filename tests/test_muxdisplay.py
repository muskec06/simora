# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Multiplexed 4-digit display: each digit shows the pattern that lasts longest in its on-time (common cathode,
digits on low, so the firmware writes the segments then pulls one digit low)."""
from simora.muxdisplay import MuxDisplay, check, params

FONT = {"1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg"}


def run(text, frames=5, ghost=False, period=0.004):
    m = MuxDisplay()
    t = 0.0
    for d in ("d1", "d2", "d3", "d4"):
        m.edge(t, d, 1)
    for _ in range(frames):
        for i, ch in enumerate(text):
            for s in "abcdefg":                     # segments of the next digit, while the last one is still on
                m.edge(t, s, 1 if s in FONT[ch] else 0)
                if ghost:
                    t += 1e-6
            if i:
                m.edge(t, f"d{i}", 1)              # the previous digit off
            elif t:
                m.edge(t, "d4", 1)
            m.edge(t, f"d{i + 1}", 0)              # this digit on
            t += period
    m.edge(t, "d4", 1)
    return m


def test_reads_each_digit_and_refresh():
    st = run("1234").state()
    assert st["text"] == "1234" and st["refresh_hz"] == 62.5   # 4 digits x 4 ms = 16 ms a round


def test_ghost_between_writes_loses():
    assert run("1234", ghost=True).state()["text"] == "1234"


def test_params():
    assert params({"common": "anode"})["digit_on"] == "high" and check(params({"common": "x"}))
