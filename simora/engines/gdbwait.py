# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Wait for a debugger on an engine's GDB port (simora run --gdb, plan S3-08e)."""
import subprocess
import sys
import time


def mac_established(netstat: str, port: int) -> bool:
    rows = [r.split() for r in netstat.splitlines()]
    return any(len(r) > 5 and r[3] == f"127.0.0.1.{port}" and r[5] == "ESTABLISHED" for r in rows)


def _established(port: int) -> bool:
    """An established TCP connection whose local end is 127.0.0.1:port. Linux: /proc/net/tcp, hex fields; a Mac: netstat."""
    if sys.platform == "darwin":
        said = subprocess.run(["/usr/sbin/netstat", "-an", "-p", "tcp"], capture_output=True, text=True).stdout
        return mac_established(said, port)
    want = f":{port:04X}"
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            rows = open(f).read().splitlines()[1:]
        except OSError:
            continue
        for r in rows:
            parts = r.split()
            if len(parts) > 3 and parts[1].endswith(want) and parts[3] == "01":   # 01 = ESTABLISHED
                return True
    return False


def wait_for_client(port: int, engine_gone, poll_s: float = 0.2):
    print(f"simora: waiting for GDB on 127.0.0.1:{port} (target remote 127.0.0.1:{port}); the firmware "
          "starts when it connects", file=sys.stderr, flush=True)
    while not _established(port):
        if engine_gone():
            raise RuntimeError("the engine stopped before a debugger connected")
        time.sleep(poll_s)
    print("simora: GDB connected", file=sys.stderr, flush=True)
