# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""When each line of the console ended: Renode (LineTimes.cs) and QEMU (patch 0038) write a file with one number, ns of virtual time, for each newline."""
from pathlib import Path


class LineTimes:
    def __init__(self, path: Path):
        self.path, self._off = path, 0
        path.write_bytes(b"")

    def take(self) -> list:
        """The times, in seconds, that came since the last call."""
        with open(self.path, "rb") as f:
            f.seek(self._off)
            data = f.read()
        data = data[:data.rfind(b"\n") + 1]
        self._off += len(data)
        return [int(x) / 1e9 for x in data.split()]
