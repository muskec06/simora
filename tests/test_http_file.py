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
