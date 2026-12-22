# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Voltmeter on a pin (S3-09a): the expected values are the formulas in simora/probe.py, worked by hand."""
import math

import pytest

from simora.probe import meter, steps_stats

VDD = 3.3


def test_steps_stats_time_weighted():
    # 1 V for 0.25 s, then 3 V for 0.75 s: mean 2.5, rms sqrt(0.25 + 6.75) = sqrt(7)
    s = steps_stats([(0.0, 1.0), (0.25, 3.0)], None, 0.0, 1.0)
    assert s["mean_v"] == pytest.approx(2.5) and s["rms_v"] == pytest.approx(math.sqrt(7))
    assert (s["min_v"], s["max_v"], s["v"]) == (1.0, 3.0, 3.0)


def test_adc_input_wins_and_holds_its_last_value():
    m = meter("GPIO3", 1.0, 1.1, VDD, analog=[("GPIO3", 1.2, 0.5), ("GPIO4", 2.0, 0.9)])
    assert (m["kind"], m["v"], m["mean_v"]) == ("adc", 1.2, 1.2)


def test_dac_steps_inside_the_window():
    m = meter("GPIO25", 0.0, 0.1, VDD, dac=[("GPIO25", 1000, 0.0), ("GPIO25", 2000, 0.05)])
    assert m["kind"] == "dac" and m["mean_v"] == pytest.approx(1.5, abs=1e-3) and m["max_v"] == 2.0


def test_pwm_summary_mean_and_rms():
    m = meter("GPIO10", 0.0, 0.1, VDD, pwm=[("GPIO10", 25.0, 1000.0, 0.01)])
    assert m["kind"] == "pwm" and m["mean_v"] == pytest.approx(0.25 * VDD, abs=1e-3) and "v" not in m
    assert m["rms_v"] == pytest.approx(0.5 * VDD, abs=1e-3) and m["hz"] == 1000.0


def test_pwm_from_edges_gives_frequency_and_duty():
    # 1 kHz, 30 %: high 0.3 ms, low 0.7 ms, ten periods in [0, 10 ms]
    edges = []
    for k in range(10):
        edges += [("GPIO2", 1, k * 1e-3, 0), ("GPIO2", 0, k * 1e-3 + 0.3e-3, 1)]
    m = meter("GPIO2", 0.0, 10e-3, VDD, edges=edges)
    assert m["kind"] == "pwm" and m["hz"] == pytest.approx(1000, rel=1e-3)
    assert m["duty_pct"] == pytest.approx(30, abs=0.1) and m["mean_v"] == pytest.approx(0.3 * VDD, abs=1e-3)


def test_edge_pwm_uses_whole_periods_only():
    # 50 Hz servo pulse 1.5 ms (7.5 %) seen through a 50 ms window starting mid-period: 2.5 periods
    edges = []
    for k in range(6):
        edges += [("PB6", 1, 0.012 + k * 0.02, 0), ("PB6", 0, 0.012 + k * 0.02 + 0.0015, 1)]
    m = meter("PB6", 0.0, 0.05, VDD, edges=edges, level=0)
    assert m["kind"] == "pwm" and m["duty_pct"] == 7.5 and m["hz"] == 50.0
    assert m["mean_v"] == round(0.075 * VDD, 3) and m["rms_v"] == round(math.sqrt(0.075) * VDD, 3)


def test_digital_level_before_the_window_and_a_single_edge():
    m = meter("GPIO8", 0.0, 1.0, VDD, edges=[("GPIO8", 1, 0.5, 0)])
    assert m["kind"] == "digital" and m["mean_v"] == pytest.approx(VDD / 2, abs=1e-3) and m["v"] == VDD
    steady = meter("GPIO8", 1.0, 2.0, VDD, level=1)
    assert steady["mean_v"] == VDD and steady["min_v"] == VDD


def test_unknown_pin_has_no_reading():
    assert meter("GPIO7", 0.0, 1.0, VDD) is None
