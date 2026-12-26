# SPDX-License-Identifier: Apache-2.0
"""HTTP response and request checks for local browser panels."""

import gzip
import hashlib
import json
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from .views import CSS, HTML, JS


class LocalPanelServer(ThreadingHTTPServer):
    # Finish any selection being published when the backend exits.
    daemon_threads = False
    # Inventory grids load dozens of separate artwork requests as a page opens.
    request_queue_size = 64
    closing = False
    # On Windows SO_REUSEADDR lets two live dashboards serve the same endpoint.
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")
    allow_reuse_port = False

    def __init__(self, port, handler):
        super().__init__(("127.0.0.1", port), handler)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def server_close(self):
        self.closing = True
        super().server_close()

    def start(self):
        Thread(target=self.serve_forever, name="Local web panel", daemon=True).start()

    def stop(self):
        self.shutdown()
        self.server_close()


class LocalPanelHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 8

    def parse_request(self):
        self.connection.settimeout(self.timeout)
        return super().parse_request()

    def end_headers(self):
        # Only bodyless GETs can be followed by another request on this socket.
        headers = getattr(self, "headers", {})
        if (
            self.server.closing
            or self.command != "GET"
            or "Transfer-Encoding" in headers
            or "Content-Length" in headers
        ):
            self.send_header("Connection", "close")
        super().end_headers()

    def handle_one_request(self):
        # A browser can drop an idle keep-alive socket when switching pages.
        # Only ignore a reset before the next request line has been received.
        self.raw_requestline = None
        try:
            super().handle_one_request()
        except (ConnectionResetError, ConnectionAbortedError):
            if self.raw_requestline is not None:
                raise
            self.close_connection = True
            return
        if not self.close_connection:
            # Release idle browser sockets promptly on a service restart.
            self.connection.settimeout(2)

    def reply(self, status, mime, data, *, artwork=False, compressed=False):
        cache = "no-store"
        etag = None
        if self.command == "GET" and status == 200:
            if artwork or mime.startswith("image/"):
                cache = "private, max-age=900"
            elif mime in (CSS, JS):
                cache = "private, no-cache"
        if cache != "no-store":
            etag = '"' + hashlib.sha256(data).hexdigest() + '"'
            validators = self.headers.get("If-None-Match", "").split(",")
            if any(value.strip().removeprefix("W/") in ("*", etag) for value in validators):
                status = 304
        self.send_response(status)
        if status != 304:
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        if mime.startswith("application/json"):
            self.send_header("X-Panel-Instance", self.server.instance)
        if etag:
            self.send_header("ETag", etag)
        if compressed:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        if status == 304:
            return
        chunk_size = 16 * 1024
        if sys.platform == "win32" and self.close_connection and len(data) > chunk_size:
            # Large single writes can stall Windows loopback readers on immediate close.
            body = memoryview(data)
            for offset in range(0, len(body), chunk_size):
                self.wfile.write(body[offset : offset + chunk_size])
        else:
            self.wfile.write(data)

    def json(self, status, value):
        self.reply(status, "application/json; charset=utf-8", json.dumps(value).encode())

    def list_json(self, value):
        payload = json.dumps(value, separators=(",", ":")).encode()
        compressed = "gzip" in {
            coding.strip().lower() for coding in self.headers.get("Accept-Encoding", "").split(",")
        }
        if compressed:
            payload = gzip.compress(payload, compresslevel=2)
        return self.reply(200, "application/json; charset=utf-8", payload, compressed=compressed)

    def serve_registered(self, path, pages, files, render):
        """Serve only explicitly registered pages and assets, preserving page precedence."""
        if path in pages:
            self.reply(200, HTML, render(pages[path], instance=self.server.instance))
        elif path in files:
            file, mime = files[path]
            self.reply(200, mime, file.read_bytes())
        else:
            return False
        return True

    def accept_local_json(self, type_error):
        """Check edit headers after the endpoint has consumed its bounded request body."""
        if not self.allowed_origin():
            self.json(403, {"error": "Apply changes from the local panel."})
            return False
        if self.headers.get_content_type() != "application/json":
            self.json(415, {"error": type_error})
            return False
        # A different save can reuse both the loopback address and the same revision.
        if self.headers.get_all("X-Panel-Instance", []) != [self.server.instance]:
            self.json(
                409, {"error": "The dashboard session changed. Reload this page before saving."}
            )
            return False
        return True

    def allowed_host(self):
        port = self.server.server_port
        hosts = self.headers.get_all("Host", [])
        valid = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if port == 80:
            valid.update(("127.0.0.1", "localhost"))
        return len(hosts) == 1 and hosts[0] in valid

    def allowed_origin(self):
        return self.allowed_host() and self.headers.get_all("Origin") == [
            "http://" + self.headers["Host"].removesuffix(":80")
        ]

    def read_body(self, limit, error):
        lengths = self.headers.get_all("Content-Length", [])
        if (
            len(lengths) != 1
            or "Transfer-Encoding" in self.headers
            or not 0 < int(lengths[0]) <= limit
        ):
            raise ValueError(error)
        return self.rfile.read(int(lengths[0]))

    def log_message(self, format, *args):
        pass
