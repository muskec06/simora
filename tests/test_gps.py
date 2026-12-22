# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
from simora.services.gps import GpsReceiver, checksum, dm, sentence


def test_checksum_and_format():
    assert checksum("PMTK220,1000") == "1F"
    assert sentence("PMTK220,1000") == b"$PMTK220,1000*1F\r\n"
    assert dm(41.0082, 2) == "4100.4920"
    assert dm(-28.9784, 3) == "02858.7040"


def test_fixes_follow_virtual_time_and_commands_are_logged():
    now = [0.0]
    g = GpsReceiver(lambda: now[0], {"uart": 2, "every": 1})
    sent = []
    g.send = sent.append
    g.tick(0.5)
    assert not sent
    g.tick(2.0)                               # two fixes came due
    assert len(sent) == 2 and sent[0].startswith(b"$GPGGA,000001.00,4100.4920,N,02858.7040,E,1,08,0.9,40.0,M")
    assert b"$GPRMC,000001.00,A," in sent[0]
    for part in sent[0].split(b"\r\n")[:-1]:   # every sentence carries its own checksum
        body, cs = part[1:].split(b"*")
        assert checksum(body.decode()) == cs.decode()
    g.set(lat=-33.9, lon=151.2)
    g.tick(3.0)
    assert b",S," in sent[2] and b",E," in sent[2]
    g.on_bytes(b"$PMTK220,1000*1F\r\n$PM")
    g.on_bytes(b"TK3*00\r\n")
    assert [e["text"] for e in g.events if e["kind"] == "rx"] == ["$PMTK220,1000*1F", "$PMTK3*00"]
    g.close()
