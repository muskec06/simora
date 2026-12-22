# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Simora S0-02: serves one I2C device model to Renode's SimoraSocketI2C over TCP.

    python model_server.py --port 5555 --trace trace.log
One request line, one answer line (protocol in SocketI2C.cs). Every bus transaction is written to the
trace file in Verino's replay-script syntax, so a failing run shows what the firmware did."""
import argparse
import time
import socket
import socketserver
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from simora import model  # noqa: E402

ADDR = 0x76


class Handler(socketserver.StreamRequestHandler):
    def setup(self):
        self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        super().setup()

    def handle(self):
        model, trace = self.server.model, self.server.trace
        pending_write = None

        def flush_write():
            # Renode 1.15.3 sends no stop (FinishTransmission), so a write is complete when the next
            # command arrives; a lone register address followed by R is a register read instead.
            nonlocal pending_write
            if pending_write is not None and len(pending_write) > 1:
                trace.write(f"W {ADDR:02X} " + " ".join(f"{b:02X}" for b in pending_write) + "\n")
            pending_write = None

        for raw in self.rfile:
            line = raw.decode().strip()
            if self.server.raw:
                self.server.raw.write("%.4f %s\n" % (time.monotonic(), line)); self.server.raw.flush()
            cmd, _, rest = line.partition(" ")
            answer = "OK"
            if cmd != "R":
                flush_write()
            if cmd == "W":
                data = bytes(int(h, 16) for h in rest.split())
                model.i2c_write(data)
                pending_write = data
            elif cmd == "R":
                n = int(rest)
                data = model.i2c_read(n)
                answer = " ".join(f"{b:02X}" for b in data)
                if pending_write is not None and len(pending_write) == 1:   # register read: W reg, R n
                    trace.write(f"R {ADDR:02X} {pending_write[0]:02X} > {answer}\n")
                    pending_write = None
                else:
                    trace.write(f"R {ADDR:02X} > {answer}\n")
            elif cmd == "F":
                pass   # flush_write() above
            elif cmd == "RESET":
                model.reset()
            elif cmd == "SET":
                name, value = rest.split()
                model.set_input(name, float(value))
                t, p, h = model.expected()
                trace.write(f"# SET {name} {value} -> expect T={t:.2f} P={p:.0f} H={h:.1f}\n")
            else:
                answer = "ERR unknown command"
            trace.flush()
            self.wfile.write((answer + "\n").encode())
            self.wfile.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=5555)
    ap.add_argument("--trace", default="trace.log")
    ap.add_argument("--raw", help="also log every protocol line here")
    ap.add_argument("--chip-id", type=lambda s: int(s, 0), help="answer another chip id (negative test)")
    a = ap.parse_args()
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", a.port), Handler) as srv:
        srv.model = model.load("bme280")
        if a.chip_id is not None:
            srv.model.chip_id = a.chip_id
            srv.model.reset()
        srv.trace = open(a.trace, "w")
        srv.raw = open(a.raw, "w") if a.raw else None
        srv.serve_forever()


if __name__ == "__main__":
    main()
