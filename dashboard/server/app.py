"""The route table and the HTTP handler.

Routes are added only through register():

    from server.app import register

    def get_ticket(req):                      # req: Request
        return 200, {"id": req.params["id"]}  # (status, payload)

    register("GET", "/api/tickets/:id", get_ticket)

- A pattern is a path with literal segments and `:name` segments; each `:name` matches one
  non-empty segment and lands URL-decoded in req.params. Registering the same method and
  pattern again replaces the earlier handler. When two patterns match a path, the one with a
  literal segment where the other has a `:name` wins (GET /api/memory/review, not /api/memory/:id).
- The handler returns (status, payload). A dict or list payload is sent as JSON, a str as
  one line of text/plain, a Raw as its bytes with its own Content-Type (an image).
- An unknown /api route answers 404 {"error": "not found"}; a handler that raises answers
  500 {"error": "<ExcType>: <msg>"} and prints the traceback to stderr.

- req.headers is the request's email.message.Message: lookups ignore case, so
  req.headers.get("Content-Type") works whether the browser or the Vite dev proxy (which
  lowercases every name) sent it.
- req.body is the parsed JSON body of a POST, PUT, PATCH or DELETE (None when empty, 400 when not JSON).
  A handler marked @raw_body(limit) gets the body's bytes instead, unparsed: 400 without a
  Content-Length or with an empty body, 413 when it is over `limit` bytes.
- req.data_dir is the server's data/ folder (the token, checklist marks under data/marks/).
- A handler marked @extension_origin also takes a write whose Origin is a Chrome extension's own
  (auth.extension_origin_ok; ruling R-D36): only POST /api/captures/:id/context is marked. Every other
  write keeps the plain Origin check, and the token is required either way.

Every request passes the Host check, then (POST, PUT, PATCH, DELETE) the Origin check (server/auth.py). A GET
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


WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")   # the methods that change data: they pass the Origin check
JSON_MAX_BYTES = 2 * 1024 * 1024                     # cap on JSON write bodies (413 above this)
HTML_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'"
)


@dataclass
class Raw:
    """A payload sent as it is: `body` with `content_type` (an image, not JSON)."""
    body: bytes
    content_type: str


def raw_body(limit: int) -> Callable[[Handler], Handler]:
    """Mark a handler as taking the request body as bytes (at most `limit` of them), not JSON."""
    def mark(handler: Handler) -> Handler:
        handler.raw_body_limit = limit  # type: ignore[attr-defined]
        return handler
    return mark


def extension_origin(handler: Handler) -> Handler:
    """Mark a write handler as also taking a Chrome extension's Origin (the token is still required)."""
    handler.extension_origin = True  # type: ignore[attr-defined]
    return handler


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
    """The handler for method + path. When several patterns match, a literal segment beats a
    `:name` segment at the first place they differ (`/api/memory/review` before `/api/memory/:id`),
    whatever order they were registered in."""
    got = [unquote(s) for s in _segments(path)]
    best: tuple[tuple[bool, ...], Handler, dict[str, str]] | None = None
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
            rank = tuple(w.startswith(":") for w in want)   # False (literal) sorts first
            if best is None or rank < best[0]:
                best = (rank, handler, params)
    return None if best is None else (best[1], best[2])


class BadRequest(Exception):
    pass


class TooLarge(Exception):
    pass


DRAIN_FACTOR = 4   # a body over its limit is read and dropped up to this many times the limit, so the
                   # client can read the 413; a bigger one is not read at all and the connection closes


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
        if isinstance(payload, Raw):
            body, ctype = payload.body, payload.content_type
        elif isinstance(payload, (dict, list)):
            body = json.dumps(payload).encode("utf-8")
            ctype = "application/json"
        else:
            body = (str(payload).rstrip("\n") + "\n").encode("utf-8")
            ctype = "text/plain; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file: Path) -> None:
        body = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", static.content_type(file))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache" if file.suffix == ".html" else "max-age=31536000, immutable")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if file.suffix == ".html":
            self.send_header("Content-Security-Policy", HTML_CSP)
        self.end_headers()
        self.wfile.write(body)

    # -- methods
    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def do_PUT(self) -> None:
        self._handle()

    def do_PATCH(self) -> None:
        self._handle()

    def do_DELETE(self) -> None:
        self._handle()

    def _handle(self) -> None:
        port = self.server.port
        url = urlsplit(self.path)
        if not auth.host_ok(self.headers.get("Host"), port):
            return self._send(403, "forbidden: Host must be 127.0.0.1:%d or localhost:%d" % (port, port))
        origin = self.headers.get("Origin")
        if self.command in WRITE_METHODS and not auth.origin_ok(origin, port) and not (
                auth.extension_origin_ok(origin) and self._takes_extension_origin(url.path)):
            return self._send(403, "forbidden: Origin does not match this server")
        is_api = url.path == "/api" or url.path.startswith("/api/")
        if self.command == "GET" and not is_api:
            return self._static(url.path)
        # Only the header counts: a token in the query string or a cookie is never accepted.
        if not auth.token_matches(self.headers.get(auth.TOKEN_HEADER), self.server.token):
            return self._send(401, {"error": auth.unauthorized_message(port)})
        query = dict(parse_qsl(url.query, keep_blank_values=True))
        self._route(url.path, query)

    def _takes_extension_origin(self, path: str) -> bool:
        """Whether the route this write reaches is marked @extension_origin."""
        hit = match(self.command, path)
        return hit is not None and getattr(hit[0], "extension_origin", False) is True

    def _route(self, path: str, query: dict[str, str]) -> None:
        hit = match(self.command, path)
        if hit is None:
            return self._send(404, {"error": "not found"})
        handler, params = hit
        limit = getattr(handler, "raw_body_limit", None)
        try:
            body = self._json_body() if limit is None else self._raw_body(limit)
            req = Request(method=self.command, path=path, params=params, query=query,
                          body=body, headers=self.headers, data_dir=self.server.data_dir)
        except BadRequest as exc:
            return self._send(400, {"error": str(exc)})
        except TooLarge as exc:
            return self._send(413, {"error": str(exc)})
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
        if length > JSON_MAX_BYTES:
            if length <= DRAIN_FACTOR * JSON_MAX_BYTES:
                left = length
                while left > 0:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    left -= len(chunk)
            else:
                self.close_connection = True
            raise TooLarge(f"the body is over {JSON_MAX_BYTES // (1024 * 1024)} MB")
        raw = self.rfile.read(length) if length > 0 else b""
        if not raw.strip():
            return None
        try:
            return json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BadRequest(f"body is not JSON: {exc}") from None

    def _raw_body(self, limit: int) -> bytes:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise BadRequest("bad Content-Length") from None
        if length <= 0:
            raise BadRequest("the body is empty")
        if length > limit:
            if length <= DRAIN_FACTOR * limit:
                left = length
                while left > 0:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    left -= len(chunk)
            else:
                self.close_connection = True
            raise TooLarge(f"the body is over {limit // (1024 * 1024)} MB")
        raw = self.rfile.read(length)
        if len(raw) < length:
            raise BadRequest("the body ended early")
        return raw

    def _static(self, path: str) -> None:
        status, file = static.resolve(self.server.dist_dir, path)
        if status == 503:
            return self._send(503, static.NOT_BUILT)
        if file is None:
            return self._send(404, "not found")
        self._send_file(file)
