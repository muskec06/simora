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
