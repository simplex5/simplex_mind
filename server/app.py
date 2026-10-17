"""The route table and the HTTP handler.

Routes are added only through register():

    from server.app import register

    def get_ticket(req):                      # req: Request
        return 200, {"id": req.params["id"]}  # (status, payload)

    register("GET", "/api/tickets/:id", get_ticket)

- A pattern is a path with literal segments and `:name` segments; each `:name` matches one
  non-empty segment and lands URL-decoded in req.params. Registering the same method and
  pattern again replaces the earlier handler.
- The handler returns (status, payload). A dict or list payload is sent as JSON, a str as
  one line of text/plain.
- An unknown /api route answers 404 {"error": "not found"}; a handler that raises answers
  500 {"error": "<ExcType>: <msg>"} and prints the traceback to stderr.

- req.headers is the request's email.message.Message: lookups ignore case, so
  req.headers.get("Content-Type") works whether the browser or the Vite dev proxy (which
  lowercases every name) sent it.
- req.body is the parsed JSON body of a POST or PUT (None when empty, 400 when not JSON).
- req.data_dir is the server's data/ folder (the token, checklist marks under data/marks/).

Every request passes the Host check, then (POST, PUT) the Origin check (server/auth.py). A GET
outside /api is a static file (server/static.py) and needs no token; everything else needs a
valid X-SM-Token header or answers 401 JSON before it reaches a route.
"""

import json
import sys
import traceback
from dataclasses import dataclass, field
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qsl, unquote, urlsplit

from server import VERSION, auth, static

Payload = Any
Handler = Callable[["Request"], tuple[int, Payload]]


@dataclass
class Request:
    method: str
    path: str
    params: dict[str, str] = field(default_factory=dict)
    query: dict[str, str] = field(default_factory=dict)
    body: Any = None
    headers: Message = field(default_factory=Message)  # case-insensitive .get()/[]
    data_dir: Path | None = None


WRITE_METHODS = ("POST", "PUT")   # the methods that carry a body and pass the Origin check


_ROUTES: list[tuple[str, str, list[str], Handler]] = []


def _segments(path: str) -> list[str]:
    return [s for s in path.split("/") if s]


def register(method: str, pattern: str, handler: Handler) -> None:
    """Add (or replace) the handler for method + pattern."""
    method = method.upper()
    for i, (m, p, _, _) in enumerate(_ROUTES):
        if m == method and p == pattern:
            _ROUTES[i] = (method, pattern, _segments(pattern), handler)
            return
    _ROUTES.append((method, pattern, _segments(pattern), handler))


def match(method: str, path: str) -> tuple[Handler, dict[str, str]] | None:
    got = [unquote(s) for s in _segments(path)]
    for m, _, want, handler in _ROUTES:
        if m != method or len(want) != len(got):
            continue
        params: dict[str, str] = {}
        for w, g in zip(want, got):
            if w.startswith(":"):
                params[w[1:]] = g
            elif w != g:
                break
        else:
            return handler, params
    return None


class BadRequest(Exception):
    pass


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int, token: str, dist_dir: Path, data_dir: Path | None = None):
        self.token = token
        self.dist_dir = dist_dir
        self.data_dir = data_dir
        super().__init__((auth.HOST, port), DashboardHandler)

    @property
    def port(self) -> int:
        return self.server_address[1]

    @property
    def url(self) -> str:
        return f"http://{auth.HOST}:{self.port}"


class DashboardHandler(BaseHTTPRequestHandler):
    server: DashboardServer
    server_version = "simplex_dashboard/" + VERSION
    sys_version = ""

    # -- logging: one line per request, never the query string (it may carry anything)
    def log_request(self, code: Any = "-", size: Any = "-") -> None:
        path = urlsplit(getattr(self, "path", "") or "").path or "-"
        status = int(code) if isinstance(code, int) else code
        sys.stderr.write(f"{getattr(self, 'command', None) or '-'} {path} {status}\n")

    def log_message(self, format: str, *args: Any) -> None:
        # BaseHTTPRequestHandler logs the raw request line here (query and all); log_request covers it.
        pass

    # -- responses
    def _send(self, status: int, payload: Payload) -> None:
        if isinstance(payload, (dict, list)):
            body = json.dumps(payload).encode("utf-8")
            ctype = "application/json"
        else:
            body = (str(payload).rstrip("\n") + "\n").encode("utf-8")
            ctype = "text/plain; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file: Path) -> None:
        body = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", static.content_type(file))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache" if file.suffix == ".html" else "max-age=31536000, immutable")
        self.end_headers()
        self.wfile.write(body)

    # -- methods
    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def do_PUT(self) -> None:
        self._handle()

    def _handle(self) -> None:
        port = self.server.port
        url = urlsplit(self.path)
        if not auth.host_ok(self.headers.get("Host"), port):
            return self._send(403, "forbidden: Host must be 127.0.0.1:%d or localhost:%d" % (port, port))
        if self.command in WRITE_METHODS and not auth.origin_ok(self.headers.get("Origin"), port):
            return self._send(403, "forbidden: Origin does not match this server")
        is_api = url.path == "/api" or url.path.startswith("/api/")
        if self.command == "GET" and not is_api:
            return self._static(url.path)
        # Only the header counts: a token in the query string or a cookie is never accepted.
        if not auth.token_matches(self.headers.get(auth.TOKEN_HEADER), self.server.token):
            return self._send(401, {"error": auth.unauthorized_message(port)})
        query = dict(parse_qsl(url.query, keep_blank_values=True))
        self._route(url.path, query)

    def _route(self, path: str, query: dict[str, str]) -> None:
        hit = match(self.command, path)
        if hit is None:
            return self._send(404, {"error": "not found"})
        handler, params = hit
        try:
            req = Request(method=self.command, path=path, params=params, query=query,
                          body=self._json_body(), headers=self.headers, data_dir=self.server.data_dir)
        except BadRequest as exc:
            return self._send(400, {"error": str(exc)})
        try:
            status, payload = handler(req)
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            return self._send(500, {"error": f"{type(exc).__name__}: {exc}"})
        self._send(status, payload)

    def _json_body(self) -> Any:
        if self.command not in WRITE_METHODS:
            return None
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise BadRequest("bad Content-Length") from None
        raw = self.rfile.read(length) if length > 0 else b""
        if not raw.strip():
            return None
        try:
            return json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BadRequest(f"body is not JSON: {exc}") from None

    def _static(self, path: str) -> None:
        status, file = static.resolve(self.server.dist_dir, path)
        if status == 503:
            return self._send(503, static.NOT_BUILT)
        if file is None:
            return self._send(404, "not found")
        self._send_file(file)
