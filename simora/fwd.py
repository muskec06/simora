# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Connects QEMU's guestfwd to a runner service: `guestfwd=tcp:10.0.2.100:80-cmd:python3 fwd.py 127.0.0.1 PORT`.
QEMU starts this once per guest connection with the connection on stdin/stdout; it pipes both ways to
the service until either side closes. Keeps the guest's address fixed while the host port is free."""
import os
import socket
import sys
import threading


def main():
    host, port = sys.argv[1], int(sys.argv[2])
    s = socket.create_connection((host, port))
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def up():   # guest -> service
        while True:
            data = os.read(0, 65536)
            if not data:
                break
            s.sendall(data)
        try:
            s.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    threading.Thread(target=up, daemon=True).start()
    while True:   # service -> guest
        data = s.recv(65536)
        if not data:
            break
        os.write(1, data)


if __name__ == "__main__":
    main()
