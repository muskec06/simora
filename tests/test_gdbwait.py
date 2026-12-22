# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
from simora.engines import gdbwait


def test_an_established_connection_on_the_port_is_seen(tmp_path, monkeypatch):
    head = "  sl  local_address rem_address   st tx_queue rx_queue\n"
    rows = {"/proc/net/tcp": head + "   0: 0100007F:0D05 00000000:0000 0A 00000000:00000000\n",   # 3333 listening
            "/proc/net/tcp6": head}
    real_open = open
    monkeypatch.setattr("builtins.open", lambda f, *a, **k: __import__("io").StringIO(rows[f]) if f in rows else real_open(f, *a, **k))
    assert not gdbwait._established(3333)
    rows["/proc/net/tcp"] += "   1: 0100007F:0D05 0100007F:A1B2 01 00000000:00000000\n"   # a debugger connected
    assert gdbwait._established(3333) and not gdbwait._established(3334)


def test_renode_follow_parses_virtual_time_and_stops_at_target():
    """Under GDB the Renode engine runs free and follows its clock (checks/gdb_slices.py covers the engine)."""
    from simora.engines.renode import Renode
    times = iter([0.1, 0.25, 0.5021])
    sent = []

    class Proc:
        def poll(self):
            return None

    r = Renode.__new__(Renode)
    r.proc = Proc()
    r.FOLLOW_POLL_S = 0

    def cmd(line, timeout=None):
        sent.append(line)
        if line == "machine ElapsedVirtualTime":
            t = next(times)
            return ("[Domain = Elapsed Virtual Time: 00:00:00\n..., TimeElapsed = 00:00:%012.9f]" % t)
        return ""
    r.cmd = cmd
    r._follow(0.5)
    assert sent[0] == "start" and sent.count("start") == 1
    assert abs(r.max_overshoot_s - 0.0021) < 1e-9
    r.cmd = lambda line, timeout=None: "TimeElapsed = 01:02:03.500000000]"
    assert r.virtual_time() == 3723.5
