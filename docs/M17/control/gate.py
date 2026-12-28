"""Disposable M17.3 write-only gate. Never log headers or body."""

import hashlib
import http.client
import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Gate(BaseHTTPRequestHandler):
    def do_POST(self):
        query = self.path.startswith("/api/v2/query?")
        assert query or self.path.startswith("/api/v2/write?")
        data = self.rfile.read(int(self.headers["Content-Length"]))
        released = Path("/tmp/release").exists()
        status = 503
        if released or query:
            client = http.client.HTTPConnection("actualdb", 8086, timeout=8)
            try:
                client.request(
                    "POST",
                    self.path,
                    data,
                    {
                        key: self.headers[key]
                        for key in ("Authorization", "Content-Type")
                    },
                )
                response = client.getresponse()
                status = response.status
                body = response.read()
                if query:
                    self.send_response(status)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
            finally:
                client.close()
        print(
            json.dumps(
                dict(
                    utc_ns=time.time_ns(),
                    released=released,
                    status=status,
                    digest=hashlib.sha256(data).hexdigest(),
                )
            ),
            flush=True,
        )
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("", 8086), Gate).serve_forever()
