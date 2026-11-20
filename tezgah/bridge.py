"""Serves a device model to an engine's socket peripheral (protocol in engines/SocketI2C.cs) and keeps
a trace of bus transactions in Verino's replay-script syntax, each tagged with virtual time."""
import socket
import socketserver
import threading


class ModelServer:
    def __init__(self, model, address: int, clock):
        self.model, self.address, self.clock = model, address, clock
        self.trace = []   # (virtual seconds, line)
        self.lock = threading.Lock()
        outer = self

        class Handler(socketserver.StreamRequestHandler):
            def setup(self):
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # one round trip per byte
                super().setup()

            def handle(self):
                pending = None

                def flush_write():
                    nonlocal pending
                    if pending is not None and len(pending) > 1:
                        outer.log("W %02X " % outer.address + " ".join(f"{b:02X}" for b in pending))
                    pending = None

                for raw in self.rfile:
                    cmd, _, rest = raw.decode().strip().partition(" ")
                    answer = "OK"
                    with outer.lock:
                        if cmd != "R":
                            flush_write()   # no stop condition from Renode 1.15.3: a write ends at the next command
                        if cmd == "W":
                            pending = bytes(int(h, 16) for h in rest.split())
                            outer.model.i2c_write(pending)
                        elif cmd == "R":
                            data = outer.model.i2c_read(int(rest))
                            answer = " ".join(f"{b:02X}" for b in data)
                            reg = f"{pending[0]:02X} " if pending is not None and len(pending) == 1 else ""
                            outer.log(f"R {outer.address:02X} {reg}> {answer}")
                            pending = None
                        elif cmd == "RESET":
                            outer.model.reset()
                        elif cmd != "F":
                            answer = "ERR unknown command"
                    self.wfile.write((answer + "\n").encode())
                    self.wfile.flush()

        socketserver.ThreadingTCPServer.allow_reuse_address = True
        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def log(self, line: str):
        self.trace.append((self.clock(), line))

    def set_input(self, name: str, value: float):
        with self.lock:
            self.model.set_input(name, value)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
