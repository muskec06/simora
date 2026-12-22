# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Host side of the network spike: answers GET with one line (port 8099, 127.0.0.1 = 10.0.2.2 in QEMU)."""
import http.server
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"hello from the host\n"
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): print("host got", self.requestline, flush=True)
http.server.HTTPServer(("127.0.0.1", 8099), H).serve_forever()
