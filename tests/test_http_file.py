# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""services.http routes with file: answer with the file's bytes (OTA images)."""
import urllib.request
from simora.services.http import HttpStub


def test_route_serves_file_bytes(tmp_path):
    f = tmp_path / "fw.bin"
    data = bytes(range(256)) * 40
    f.write_bytes(data)
    s = HttpStub([{"path": "/fw.bin", "file": str(f), "type": "application/octet-stream"}], lambda: 0.0)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{s.port}/fw.bin") as r:
            assert r.read() == data and r.headers["Content-Type"] == "application/octet-stream"
        assert s.requests[0]["path"] == "/fw.bin" and s.requests[0]["status"] == 200
    finally:
        s.close()


def test_a_server_that_fails_once(tmp_path):
    """cut_at, flip and times (phase 24/02): the first answer stops, the second has a changed byte, the third is whole, then 404."""
    import http.client
    f = tmp_path / "fw.bin"
    f.write_bytes(bytes(range(200)))
    r = {"path": "/fw.bin", "file": str(f), "times": 1}
    stub = HttpStub([dict(r, cut_at=50), dict(r, flip=7), r], lambda: 0.0)

    def get():
        c = http.client.HTTPConnection("127.0.0.1", stub.port, timeout=5)
        c.request("GET", "/fw.bin")
        a = c.getresponse()
        try:
            return a.status, a.read()
        except http.client.IncompleteRead as e:
            return "cut", e.partial
    whole = bytes(range(200))
    try:
        assert get() == ("cut", whole[:50])
        assert get() == (200, whole[:7] + bytes([7 ^ 0xFF]) + whole[8:])
        assert get() == (200, whole) and get()[0] == 404
    finally:
        stub.close()
