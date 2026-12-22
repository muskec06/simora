# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""HTTP stub: answers configured routes, 404 otherwise, and records every request with virtual time."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class HttpStub:
    def __init__(self, routes: list, clock):
        self.routes = routes or []
        self.clock = clock
        self.requests = []   # dicts: at_s, method, path, body, status
        self.lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _serve(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n).decode(errors="replace") if n else ""
                route = next((r for r in outer.routes if r.get("method", "GET") == self.command
                              and r["path"] == self.path.split("?")[0]), None)
                status = route.get("status", 200) if route else 404
                if route and "file" in route:   # bytes of a file, e.g. a firmware image (OTA)
                    with open(route["file"], "rb") as f:
                        reply = f.read()
                else:
                    reply = (route.get("body", "") if route else "not found\n").encode()
                with outer.lock:
                    outer.requests.append({"at_s": outer.clock(), "method": self.command, "path": self.path,
                                           "body": body, "status": status})
                self.send_response(status)
                self.send_header("Content-Type", route.get("type", "text/plain") if route else "text/plain")
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _serve

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
