from __future__ import annotations

import json
import mimetypes
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from .rendering import STATIC_DIR, render_dashboard
from .state import DashboardState
from .utils import normalize_base_path, prefix_url


def make_handler(state: DashboardState, base_path: str = "") -> type[BaseHTTPRequestHandler]:
    normalized_base = normalize_base_path(base_path)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, content: bytes, content_type: str = "text/html; charset=utf-8", status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = self._strip_base_path(parsed.path)
            if path is None:
                self._send(b"not found", "text/plain", 404)
                return
            if path == "/api/snapshot":
                body = json.dumps(state.get(), ensure_ascii=False, default=str).encode("utf-8")
                self._send(body, "application/json; charset=utf-8")
                return
            if path == "/api/status":
                body = json.dumps(state.status(), ensure_ascii=False, default=str).encode("utf-8")
                self._send(body, "application/json; charset=utf-8")
                return
            if path == "/healthz":
                body = json.dumps(state.health(), ensure_ascii=False, default=str).encode("utf-8")
                status_code = 200 if state.health().get("ok") else 503
                self._send(body, "application/json; charset=utf-8", status_code)
                return
            if path.startswith("/static/"):
                self._send_static(path)
                return
            if path == "/refresh":
                state.refresh_async()
                self.send_response(302)
                self.send_header("Location", prefix_url(normalized_base, "/"))
                self.end_headers()
                return
            if path in ("/", "/index.html"):
                if not state.get().get("counts"):
                    state.refresh_async(force=True)
                self._send(render_dashboard(state.get(), normalized_base).encode("utf-8"))
                return
            self._send(b"not found", "text/plain", 404)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = self._strip_base_path(parsed.path)
            if path is None:
                self._send(b"not found", "text/plain", 404)
                return
            if path == "/api/refresh":
                state.refresh_async(force=True)
                body = json.dumps(state.status(), ensure_ascii=False, default=str).encode("utf-8")
                self._send(body, "application/json; charset=utf-8")
                return
            self._send(b"not found", "text/plain", 404)

        def _send_static(self, path: str) -> None:
            rel = path.removeprefix("/static/").strip("/")
            target = (STATIC_DIR / rel).resolve()
            static_root = STATIC_DIR.resolve()
            if not target.is_file() or static_root not in target.parents:
                self._send(b"not found", "text/plain", 404)
                return
            content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            self._send(target.read_bytes(), content_type)

        def do_HEAD(self) -> None:
            parsed = urlparse(self.path)
            path = self._strip_base_path(parsed.path)
            if path is None:
                self.send_response(404)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                return
            if path == "/refresh":
                self.send_response(302)
                self.send_header("Location", prefix_url(normalized_base, "/"))
                self.end_headers()
                return
            if path.startswith("/static/"):
                rel = path.removeprefix("/static/").strip("/")
                target = (STATIC_DIR / rel).resolve()
                static_root = STATIC_DIR.resolve()
                if not target.is_file() or static_root not in target.parents:
                    self.send_response(404)
                    self.send_header("Content-Type", "text/plain")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", mimetypes.guess_type(str(target))[0] or "application/octet-stream")
                self.end_headers()
                return
            if path in ("/api/snapshot", "/api/status", "/healthz", "/", "/index.html"):
                ctype = (
                    "application/json; charset=utf-8"
                    if path in ("/api/snapshot", "/api/status", "/healthz")
                    else "text/html; charset=utf-8"
                )
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.end_headers()
                return
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()

        def _strip_base_path(self, path: str) -> str | None:
            if not normalized_base:
                return path
            if path == normalized_base:
                return "/"
            if path.startswith(normalized_base + "/"):
                return path[len(normalized_base) :]
            return None

        def log_message(self, fmt: str, *args: Any) -> None:
            print(f"{self.address_string()} - {fmt % args}")

    return Handler


def find_free_port(start: int = 8500, end: int = 8999) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("0.0.0.0", port))
            except OSError:
                continue
            return port
    raise RuntimeError(f"No free port in {start}-{end}")


def create_server(host: str, port: int, state: DashboardState, base_path: str = "") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(state, base_path))
