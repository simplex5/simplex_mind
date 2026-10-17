"""A live server per test: port 0 on 127.0.0.1, in a thread, with a temporary data/ and web/dist.

A test never touches the repo's data/ or web/dist.
"""

import http.client
import threading
from dataclasses import dataclass
from pathlib import Path

import pytest

from server import routes  # noqa: F401 - registers /api/health and /api/projects
from server.__main__ import build_server, parse_args
from server.app import DashboardServer

SECRET = "SECRET-OUTSIDE-DIST"


@dataclass
class Response:
    status: int
    headers: http.client.HTTPMessage
    body: bytes

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")


class Live:
    def __init__(self, server: DashboardServer, data_dir: Path, dist_dir: Path):
        self.server = server
        self.data_dir = data_dir
        self.dist_dir = dist_dir
        self.secret = SECRET  # the content of every file planted outside dist

    @property
    def port(self) -> int:
        return self.server.port

    @property
    def token(self) -> str:
        return self.server.token

    def request(self, method: str, path: str, headers: dict | None = None, body: bytes | None = None,
                token: bool = True) -> Response:
        """Send `path` raw (no normalising), Host 127.0.0.1:<port> unless headers name one.

        token=True adds `X-SM-Token: <token>` unless headers already carry an X-SM-Token (any case).
        """
        hdrs = dict(headers or {})
        if token and not any(k.lower() == "x-sm-token" for k in hdrs):
            hdrs["X-SM-Token"] = self.token
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=hdrs)
            res = conn.getresponse()
            return Response(res.status, res.headers, res.read())
        finally:
            conn.close()


def make_dist(root: Path) -> Path:
    """A fake build under root/web/dist, with secret files beside and above it."""
    dist = root / "web" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!DOCTYPE html><div id=root></div>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (dist / "assets" / "app.css").write_text("body{}")
    (dist / "assets" / "font.woff2").write_bytes(b"wOF2")
    (dist / "assets" / "mark.svg").write_text("<svg/>")
    (root / "web" / "CLAUDE.md.ref").write_text(SECRET)
    (root / "CLAUDE.md.ref").write_text(SECRET)
    (root / "secret").write_text(SECRET)
    return dist


@pytest.fixture
def start(tmp_path):
    """start(argv=None, dist=True) -> Live; every server started is shut down after the test."""
    started: list[DashboardServer] = []

    def _start(argv: list[str] | None = None, dist: bool = True) -> Live:
        data_dir = tmp_path / "data"
        dist_dir = make_dist(tmp_path) if dist and not (tmp_path / "web").exists() else tmp_path / "web" / "dist"
        server = build_server(parse_args(["--port", "0", *(argv or [])]), data_dir=data_dir, dist_dir=dist_dir)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        started.append(server)
        return Live(server, data_dir, dist_dir)

    yield _start
    for server in started:
        server.shutdown()
        server.server_close()


@pytest.fixture
def live(start) -> Live:
    return start()
