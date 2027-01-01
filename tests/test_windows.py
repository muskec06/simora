# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The window of a step (`within`) without an engine: it begins at the change of a pin that the step before found, and ends to the microsecond."""
from simora import runner

EDGES = [(0, 0.0), (1, 0.2300), (0, 0.4360), (1, 0.6420)]   # half periods of 206 ms, all within slices of 100 ms


def run(steps, edges=EDGES, lines=(), timed=False):
    r = runner.Run.__new__(runner.Run)
    r.sc, r.timeout, r.vt, r.engine = {"steps": steps}, 3.0, 0.0, None
    r.uart, r.parts, r.models, r.services, r.pin_events, r.pin_level, r._pins_from = [], {}, {}, {}, [], {}, 0
    r._hint = lambda e: "not seen"

    def advance(dt):
        for level, at in edges:
            if (r.vt < at or r.vt == at == 0) and at <= r.vt + dt:
                r.pin_events.append(("P", level, at, r.pin_level.get("P")))
                r.pin_level["P"] = level
        r.uart += [(at if timed else round(r.vt + dt, 3), text) for text, at in lines if r.vt < at <= r.vt + dt]
        r._timed = set(range(len(r.uart))) if timed else set()
        r.vt += dt
    r.advance = advance
    return [(x["result"], x.get("at_s")) for x in r.steps()], r


def pin(within, **want):
    return {"expect": {"pin": {"name": "P", **want}, "within": within}}


def test_the_window_begins_at_the_edge_before_it():
    up, down = pin("1s", edge="rising"), {"edge": "falling"}
    assert run([up, pin("206ms", **down)])[0] == [("pass", 0.23), ("pass", 0.436)]
    assert run([up, pin("186ms", **down)])[0][1] == ("fail", 0.416)   # the twin: 20 ms short, though the slice would end behind the edge
    assert run([up, pin("206ms", level=0), pin("206ms", edge="rising")])[0][2] == ("pass", 0.642)
    assert run([up, pin("1ms", level=1), pin("206ms", **down)])[0][2] == ("pass", 0.436)   # a level that is there already takes no time
    assert run([up, pin("150ms", edge="any")])[0][1][0] == "fail"   # the edge that was found is not found again


def test_a_line_must_come_before_the_end_of_the_window():
    line = {"expect": {"uart": "DOWN", "within": "210ms"}}
    assert run([pin("1s", edge="rising"), line], lines=[("DOWN", 0.4365)])[0][1][0] == "pass"
    assert run([pin("1s", edge="rising"), line], lines=[("DOWN", 0.4600)])[0][1][0] == "fail"


def test_a_change_behind_the_window_fails_where_the_engine_stops_late():
    edges = [(0, 0.0), (1, 0.05), (0, 0.33)]

    def late(steps):   # QEMU can stop some ms after the slice
        r = runner.Run.__new__(runner.Run)
        r.sc, r.timeout, r.vt, r.engine, r._pins_from = {"steps": steps}, 3.0, 0.0, None, 0
        r.uart, r.parts, r.models, r.services, r.pin_events = [], {}, {}, {}, []

        def advance(dt):
            r.pin_events += [("P", lv, at, None if at == 0 else 1 - lv) for lv, at in edges if r.vt <= at < r.vt + dt + 0.02]
            r.vt += dt + 0.02
        r.advance = advance
        return r.steps()[-1]
    got = late([pin("1s", edge="rising"), pin("275ms", edge="falling")])
    assert got["result"] == "fail" and "5 ms after the window" in got["hint"]
    assert late([pin("1s", edge="rising"), pin("285ms", edge="falling")])["result"] == "pass"


def test_a_step_ends_when_the_chip_only_starts_again():
    starts = [("rst:0xc (SW_CPU_RESET)", 0.001 + n * 0.01) for n in range(290)]
    step = {"expect": {"uart": "sensor found", "within": "2.9s"}}
    result, at = run([step], lines=starts)[0][0]
    assert result == "fail" and 2.0 <= at <= 2.2   # 200 restarts, not the 2.9 s
    assert run([step], lines=starts[:150])[0][0] == ("fail", 2.9)   # the twin: a chip that comes through is waited for
    assert run([{"expect": {"uart": "sensor found", "absent": True, "within": "2.9s"}}], lines=starts)[0][0] == ("pass", 2.9)


def reader(tmp_path, times):
    """A run that only reads its console; the engine tells `times` in turn, a list for each look."""
    r = runner.Run.__new__(runner.Run)
    r.uart, r._uart_off, r._timed, r._late_times, r.t0, r.vt, r.uart_path = [], 0, set(), 0, 10.0, 11.0, tmp_path / "uart.log"

    class Engine:
        def line_times(self):
            return times.pop(0)
    r.engine = Engine()
    return r


def test_each_line_has_the_time_of_its_newline(tmp_path):
    r = reader(tmp_path, [[0.25, 0.5], [0.75]])
    r.uart_path.write_bytes(b"a\r\nb\rc\nhal")
    r._read_uart()
    assert r.uart == [(10.25, "a"), (10.5, "b"), (10.5, "c")] and r._timed == {0, 1, 2}   # the engine's time counts from t0; a lone \r ends a line too
    r.uart_path.write_bytes(b"a\r\nb\rc\nhalf\n")
    r._read_uart()
    assert r.uart[3:] == [(10.75, "half")]


def test_a_time_that_comes_later_is_not_given_to_the_next_line(tmp_path):
    r = reader(tmp_path, [[], [0.1, 0.9]])
    r.uart_path.write_bytes(b"a\n")
    r._read_uart()
    r.uart_path.write_bytes(b"a\nb\n")
    r._read_uart()
    assert r.uart == [(11.0, "a"), (10.9, "b")] and r._timed == {1}


def test_a_signal_is_measured_from_the_line_before_it_to_the_end_of_the_window():
    """A PWM of 25 % for 90 ms from the line on, then one of 75 %: both within one slice."""
    edges = [(0, 0.0)] + [e for n in range(9) for e in ((1, 0.011 + n / 100), (0, 0.0135 + n / 100))] + \
        [e for n in range(9) for e in ((1, 0.101 + n / 100), (0, 0.1085 + n / 100))]

    def steps(duty):
        r = [{"expect": {"uart": "PWM", "within": "1s"}}, {"expect": {"pwm": {"pin": "P", "duty": duty}, "within": "80ms"}}]
        return run(r, edges=edges, lines=[("PWM", 0.0101)], timed=True)[0][1][0]
    assert steps([24, 26]) == "pass" and steps([74, 76]) == "fail"   # the twin: 75 % comes behind the window


def test_after_counts_from_what_the_step_before_found():
    """`after` moves with the firmware, `at` does not."""
    def second(start, **when):
        lines = [("READY", start + 0.05), ("AGAIN", start + 0.45)]
        steps = [{"expect": {"uart": "READY", "within": "2s"}}, {**when, "expect": {"uart": "AGAIN", "within": "300ms"}}]
        return run(steps, lines=lines)[0][1][0]
    assert second(0.0, after="300ms") == second(0.7, after="300ms") == "pass"
    assert second(0.0, at="350ms") == "pass" and second(0.7, at="350ms") == "fail"
    assert second(0.0, after="600ms") == "fail"   # the line has come before the wait is over


def test_a_late_board_has_less_of_the_first_window():
    wait = [{"expect": {"uart": "READY", "within": "500ms"}}]
    r = run(wait, lines=[("READY", 0.45)])
    assert r[0][0][0] == "pass"
    late = runner.Run.__new__(runner.Run)
    late.__dict__.update(r[1].__dict__)
    late.late = late.vt = late.t0 = 0.2
    late.advance = lambda dt: (late.uart.append((0.65, "READY")) if late.vt < 0.65 <= late.vt + dt else None, setattr(late, "vt", late.vt + dt))
    late.uart = []
    assert late.steps()[0]["result"] == "fail" and abs(late.vt - 0.5) < 1e-6
