# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A byte stream between a device UART and a model in the runner (S2-15).

QEMU connects an ESP32 UART (a `-serial chardev:socket`) to the link's listening port; Renode offers a server
socket terminal on a USART and the link connects to it. Either way the model sees the bytes the firmware sends
(`on_bytes`, under `lock`) and answers with `send`. The engine's UART gives each byte its time; `de` and `baud` of a service are for the engine, too.
"""
import socket
import threading


class SerialLink:
    def __init__(self):
        self.lock = threading.RLock()
        self.sock = None
        self.wire = []          # (direction ">" from the device / "<" to it, hex) for the report and debugging
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def qemu_chardev(self, ident: str) -> list:
        """QEMU arguments for one more -serial that reaches this link."""
        return ["-chardev", f"socket,id={ident},host=127.0.0.1,port={self.port},nodelay=on", "-serial", f"chardev:{ident}"]

    def connect(self, port: int):
        """Renode: connect to its server socket terminal instead of waiting for a client."""
        s = socket.create_connection(("127.0.0.1", port), timeout=10)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.settimeout(None)
        self._take(s)

    def _accept(self):
        try:
            self.listener.settimeout(60)
            s, _ = self.listener.accept()
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            return
        self._take(s)

    def _take(self, s):
        with self.lock:
            if self.sock:
                s.close()
                return
            self.sock = s
        threading.Thread(target=self._read, args=(s,), daemon=True).start()

    def _read(self, s):
        try:
            while True:
                data = s.recv(4096)
                if not data:
                    break
                with self.lock:
                    self.wire.append((">", data.hex()))
                    self.on_bytes(data)
        except OSError:
            pass
        with self.lock:   # the engine went away (a hibernated Renode session): its next connection is taken
            if self.sock is s:
                self.sock = None

    def send(self, data: bytes):
        self.wire.append(("<", data.hex()) if self.sock else ("<!", data.hex()))
        if self.sock:
            try:
                self.sock.sendall(data)
            except OSError:
                pass

    def on_bytes(self, data: bytes):   # override
        pass

    def close(self):
        for s in (self.sock, self.listener):
            if s:
                try:
                    s.close()
                except OSError:
                    pass
