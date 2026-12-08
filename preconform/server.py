"""A loopback origin that applies preconditions the way RFC 9110 requires.

The server exists so the HTTP corpus can observe real status codes and headers
instead of only the evaluator's return value. It is a fixture, not a file
server: two fixed resources, an in-memory body, and a deterministic clock.

``/artifact.bin``
    Exists with body ``0123456789abcdef``, ``ETag: "v1"`` and a fixed
    ``Last-Modified``.
``/missing.bin``
    Does not exist. ``PUT`` to it creates it.
"""

from __future__ import annotations

import contextlib
import hashlib
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Iterator, Optional

from .corpus import RESET_PATH
from .dates import format_http_date, parse_http_date
from .preconditions import Decision, Representation, evaluate

ARTIFACT_PATH = "/artifact.bin"
MISSING_PATH = "/missing.bin"
ARTIFACT_BODY = b"0123456789abcdef"
ARTIFACT_ETAG = '"v1"'
ARTIFACT_LAST_MODIFIED = datetime(2015, 10, 21, 7, 28, 0, tzinfo=timezone.utc)


@dataclass
class Resource:
    exists: bool = True
    body: bytes = ARTIFACT_BODY
    etag: Optional[str] = ARTIFACT_ETAG
    last_modified: Optional[datetime] = ARTIFACT_LAST_MODIFIED


@dataclass
class Store:
    """The two resources plus the clock that stamps mutations."""

    artifact: Resource = field(default_factory=Resource)
    missing: Resource = field(default_factory=lambda: Resource(exists=False, body=b"", etag=None, last_modified=None))
    clock: datetime = ARTIFACT_LAST_MODIFIED
    lock: threading.Lock = field(default_factory=threading.Lock)

    def reset(self) -> None:
        with self.lock:
            self.artifact = Resource()
            self.missing = Resource(exists=False, body=b"", etag=None, last_modified=None)
            self.clock = ARTIFACT_LAST_MODIFIED

    def resource_for(self, path: str) -> Optional[Resource]:
        if path == ARTIFACT_PATH:
            return self.artifact
        if path == MISSING_PATH:
            return self.missing
        return None

    def write(self, resource: Resource, body: bytes) -> None:
        with self.lock:
            self.clock = self.clock + timedelta(seconds=1)
            resource.exists = True
            resource.body = body
            resource.etag = '"%s"' % hashlib.sha256(body).hexdigest()[:16]
            resource.last_modified = self.clock


def _unconditional_status(method: str, resource: Resource) -> int:
    if method == "PUT":
        return 204 if resource.exists else 201
    if method == "DELETE":
        return 204 if resource.exists else 404
    if method in ("GET", "HEAD", "POST"):
        return 200 if resource.exists else 404
    return 200


def _application_status(method: str, resource: Resource) -> int:
    if method == "PUT":
        return 201 if not resource.exists else 204
    if method == "DELETE":
        return 204
    if method == "POST":
        return 200
    return 200


def make_handler(store: Store):
    class PreconditionHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "preconform"
        sys_version = ""

        def log_message(self, *args):  # silence test output
            return

        def do_GET(self):  # noqa: N802
            self._dispatch("GET")

        def do_HEAD(self):  # noqa: N802
            self._dispatch("HEAD")

        def do_PUT(self):  # noqa: N802
            self._dispatch("PUT")

        def do_POST(self):  # noqa: N802
            self._dispatch("POST")

        def do_DELETE(self):  # noqa: N802
            self._dispatch("DELETE")

        def do_OPTIONS(self):  # noqa: N802
            self._dispatch("OPTIONS")

        def _read_body(self) -> bytes:
            length = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(length) if length else b""

        def _dispatch(self, method: str) -> None:
            path = self.path.split("?", 1)[0]
            if path == RESET_PATH:
                store.reset()
                self._send(204, {}, b"")
                return

            resource = store.resource_for(path)
            if resource is None:
                self._send(404, {"Content-Type": "text/plain"}, b"not found")
                return

            body = self._read_body() if method in ("PUT", "POST") else b""

            unconditional = _unconditional_status(method, resource)
            representation = Representation(
                exists=resource.exists,
                etag=resource.etag,
                last_modified=resource.last_modified,
            )
            decision = evaluate(
                method,
                {key: value for key, value in self.headers.items()},
                representation,
                unconditional,
            )

            if decision.outcome == "precondition-failed":
                self._send(412, {"Content-Type": "text/plain"}, b"precondition failed")
                return
            if decision.outcome == "not-modified":
                headers = {"ETag": resource.etag} if resource.etag else {}
                self._send(304, headers, b"", send_body=False)
                return

            status = _application_status(method, resource)
            headers: Dict[str, str] = {}

            if method == "PUT":
                store.write(resource, body)
                status = 201 if unconditional == 201 else 204
                if resource.etag:
                    headers["ETag"] = resource.etag
                self._send(status, headers, b"", send_body=False)
                return

            if method == "DELETE":
                with store.lock:
                    resource.exists = False
                    resource.body = b""
                    resource.etag = None
                    resource.last_modified = None
                self._send(204, {}, b"", send_body=False)
                return

            if method == "OPTIONS":
                self._send(204, {"Allow": "GET, HEAD, PUT, POST, DELETE, OPTIONS"}, b"", send_body=False)
                return

            if not resource.exists:
                self._send(404, {"Content-Type": "text/plain"}, b"not found")
                return

            headers["Content-Type"] = "application/octet-stream"
            if resource.etag:
                headers["ETag"] = resource.etag
            if resource.last_modified is not None:
                headers["Last-Modified"] = format_http_date(resource.last_modified)

            if method == "HEAD":
                headers["Content-Length"] = str(len(resource.body))
                self._send(200, headers, b"", send_body=False)
                return

            if method == "POST":
                self._send(200, {"Content-Type": "text/plain"}, b"accepted")
                return

            self._send(200, headers, resource.body)

        def _send(self, status: int, headers: Dict[str, str], body: bytes, send_body: bool = True) -> None:
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            # Statuses that are defined to carry no content (1xx, 204) must not
            # carry Content-Length, and 304 does not need it. Every other
            # status must delimit its body, including an empty one: on a
            # persistent HTTP/1.1 connection a missing length leaves the client
            # waiting for bytes that will never arrive.
            no_content = status in (204, 304) or 100 <= status < 200
            declared = any(name.lower() == "content-length" for name in headers)
            if not no_content and not declared:
                self.send_header("Content-Length", str(len(body) if send_body else 0))
            self.end_headers()
            if send_body and body:
                self.wfile.write(body)

    return PreconditionHandler


@contextlib.contextmanager
def serve() -> Iterator[str]:
    """Run the loopback origin and yield its base URL."""

    store = Store()
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    try:
        yield "http://%s:%d" % (host, port)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
