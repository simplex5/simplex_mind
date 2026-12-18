"""
Tool: Office server — the agent office page and its live event stream
Purpose: the one process behind `simplex office up` (SIMP-D2-161). It runs the
         reader (agent_watch.AgentWatcher) once a second, serves the ready-built
         page from office/dist and the images from office/public, and streams
         the reader's events to the page. The HTTP side is standard library
         only; finding the transcript folders reuses conversation ingest's
         discovery (and so its PyYAML import) unless --only is given.

Usage (normally started by office_cmd.py, not by hand):
    python src/utils/agent_skills/agent_office/office_server.py --port 3333
    python src/utils/agent_skills/agent_office/office_server.py --all
    python src/utils/agent_skills/agent_office/office_server.py --dir <transcript folder> --only

Endpoints, all on 127.0.0.1 only:
    GET  /            the page (office/dist), /rooms/** and /sprites/** (office/public)
    GET  /events      Server-Sent Events: a snapshot on connect, then each event
    GET  /health      {"app": "simplex-office", "pid", "agents", "clients", "watching", "reader_errors"}
    POST /shutdown    stops the server; needs the X-Office-Instance header to match

Nothing is stored: the roster lives in memory and dies with the process. A
request whose Host header is not this server's own loopback address is
refused, and so is one a browser marks as coming from another site, so no
other site can reach the stream through the user's browser.
"""

import argparse
import json
import os
import queue
import secrets
import shutil
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys_path_entry = str(Path(__file__).resolve().parents[1])
if sys_path_entry not in sys.path:
    sys.path.insert(0, sys_path_entry)

try:
    from .._common import REPO_ROOT
except ImportError:
    from _common import REPO_ROOT

try:
    from . import agent_watch
except ImportError:
    from agent_office import agent_watch

APP_NAME = "simplex-office"
DEFAULT_PORT = 3333
HOST = "127.0.0.1"
OFFICE_DIR = REPO_ROOT / "office"
INSTANCE_ENV = "SIMPLEX_OFFICE_INSTANCE"
INSTANCE_HEADER = "X-Office-Instance"
TICK_S = 1.0
KEEPALIVE_S = 15
REQUEST_TIMEOUT_S = 30   # a connection that sends nothing does not hold a thread for good
CLIENT_QUEUE_MAX = 1000
PUBLIC_PREFIXES = ("rooms", "sprites")
SAME_SITE = ("same-origin", "none")  # Sec-Fetch-Site of the page itself / an address typed by the user

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".map": "application/json",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}
# The page may load from this origin only — the browser enforces what the code promises.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; media-src 'self' data: blob:; "
    "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def _log(message: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}", flush=True)


class _Client:
    """One open page. `dropped` tells its stream to close, so the page
    reconnects and gets a fresh snapshot instead of silently missing events."""
    __slots__ = ("events", "dropped")

    def __init__(self):
        self.events = queue.Queue(maxsize=CLIENT_QUEUE_MAX)
        self.dropped = threading.Event()


class Office:
    """The roster and the connected pages. tick() is the only writer."""

    def __init__(self, watcher, office_dir: Path = OFFICE_DIR, instance_id: str = None,
                 clock=time.time):
        self.watcher = watcher
        self.office_dir = Path(office_dir)
        self.instance_id = instance_id or secrets.token_hex(16)
        self.clock = clock
        self.stopping = threading.Event()
        self._lock = threading.Lock()
        self._clients = set()
        self._spawned_at = {}
        self._agent_count = 0
        self._reader_errors = 0

    def _now_ms(self) -> int:
        return int(self.clock() * 1000)

    def _stamp(self, event: dict) -> dict:
        now = self._now_ms()
        event = dict(event, timestamp=now)
        if event["type"] == "agent_spawned":
            self._spawned_at[event["agent"]["id"]] = now
            event["agent"] = dict(event["agent"], state="new-hire", spawnedAt=now)
        elif event["type"] == "agent_completed":
            self._spawned_at.pop(event.get("agentId"), None)
        return event

    def _snapshot(self) -> dict:
        now = self._now_ms()
        agents = [{"id": a["id"], "name": a["name"], "role": a["role"], "task": a["task"],
                   "status": a.get("status", ""), "state": "working",
                   "spawnedAt": self._spawned_at.get(a["id"], now)}
                  for a in self.watcher.alive()]
        return {"type": "snapshot", "activeAgents": agents, "mcpServers": [], "timestamp": now}

    def tick(self) -> list:
        """One reader pass; every event goes to every connected page."""
        with self._lock:
            events = [self._stamp(e) for e in self.watcher.poll()]
            self._agent_count = len(self.watcher.alive())
            for event in events:
                for client in list(self._clients):
                    try:
                        client.events.put_nowait(event)
                    except queue.Full:  # a page that stopped reading
                        self._clients.discard(client)
                        client.dropped.set()
            errors = getattr(self.watcher, "errors", 0)
            new_errors, self._reader_errors = errors - self._reader_errors, errors
        for event in events:
            who = event.get("agentId") or event.get("agent", {}).get("id")
            _log(f"{event['type']} {who}")
        if new_errors > 0:
            _log(f"reader skipped {new_errors} unreadable pass(es): "
                 f"{getattr(self.watcher, 'last_error', '')}")
        return events

    def subscribe(self) -> _Client:
        """A new page: its queue starts with a snapshot taken under the same
        lock as tick(), so no event is lost or doubled around the connect."""
        client = _Client()
        with self._lock:
            client.events.put_nowait(self._snapshot())
            self._clients.add(client)
        return client

    def unsubscribe(self, client: _Client) -> None:
        with self._lock:
            self._clients.discard(client)

    def health(self) -> dict:
        """Lock-free on purpose: `up`, `down` and `status` must get an answer
        while a slow reader pass holds the lock."""
        watching = getattr(self.watcher, "watch_count", len(self.watcher.dirs))
        return {"app": APP_NAME, "status": "ok", "pid": os.getpid(),
                "agents": self._agent_count, "clients": len(self._clients),
                "watching": watching, "reader_errors": self._reader_errors}

    def close(self) -> None:
        self.stopping.set()
        with self._lock:
            for client in list(self._clients):
                client.dropped.set()


def resolve_static(office_dir: Path, url_path: str):
    """The file a URL path names, or None. /rooms and /sprites come from
    office/public, everything else from office/dist; nothing outside either."""
    rel = unquote(url_path).lstrip("/") or "index.html"
    parts = rel.split("/")
    if any(p in ("", ".", "..") or "\\" in p or ":" in p or "\0" in p for p in parts):
        return None
    root = office_dir / ("public" if parts[0] in PUBLIC_PREFIXES else "dist")
    try:
        root = root.resolve()
        target = root.joinpath(*parts).resolve()
        target.relative_to(root)
        return target if target.is_file() else None
    except (OSError, ValueError):
        return None


class _Handler(BaseHTTPRequestHandler):
    server_version = APP_NAME
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = REQUEST_TIMEOUT_S

    @property
    def office(self) -> Office:
        return self.server.office

    def log_message(self, format, *args):  # quiet: lifecycle and agent events are logged by Office
        pass

    def _origins(self) -> tuple:
        port = self.server.server_address[1]
        return (f"{HOST}:{port}", f"localhost:{port}")

    def _allowed(self) -> bool:
        """This server's own loopback address, and not a request another site's
        page made through the browser."""
        if (self.headers.get("Host") or "").strip().lower() not in self._origins():
            return False
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in tuple(f"http://{o}" for o in self._origins()):
            return False
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        return not site or site in SAME_SITE

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

    def _refuse(self, status: int, reason: str) -> None:
        self._json(status, {"error": reason})

    def do_GET(self):
        if not self._allowed():
            return self._refuse(403, "not allowed")
        path = urlsplit(self.path).path
        if path == "/health":
            return self._json(200, self.office.health())
        if path == "/events":
            return self._events()
        return self._static(path)

    do_HEAD = do_GET

    def do_POST(self):
        if not self._allowed():
            return self._refuse(403, "not allowed")
        try:
            length = max(0, int(self.headers.get("Content-Length") or 0))
        except ValueError:
            length = 0
        if length:
            self.rfile.read(min(length, 65536))
        if urlsplit(self.path).path != "/shutdown":
            return self._refuse(404, "not found")
        given = self.headers.get(INSTANCE_HEADER) or ""
        if not secrets.compare_digest(given.encode("utf-8", errors="replace"),
                                      self.office.instance_id.encode("utf-8")):
            return self._refuse(403, "instance id does not match")
        self._json(200, {"status": "stopping"})
        _log("shutdown requested")
        self.office.close()
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def _static(self, path: str) -> None:
        target = resolve_static(self.office.office_dir, path)
        if target is None:
            if path in ("/", "/index.html"):
                return self._send(503, b"The office page bundle is missing (office/dist). "
                                       b"Build it: npm ci && npm run build in office/.\n",
                                  "text/plain; charset=utf-8")
            return self._refuse(404, "not found")
        suffix = target.suffix.lower()
        try:
            size = target.stat().st_size
        except OSError:
            return self._refuse(404, "not found")
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(size))
        self.send_header("X-Content-Type-Options", "nosniff")
        if suffix == ".html":
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Security-Policy", CONTENT_SECURITY_POLICY)
            self.send_header("Referrer-Policy", "no-referrer")
        else:
            self.send_header("Cache-Control", "max-age=3600")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(target, "rb") as fh:
                shutil.copyfileobj(fh, self.wfile)
        except OSError:
            self.close_connection = True

    def _events(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.close_connection = True
        if self.command == "HEAD":
            return
        client = self.office.subscribe()
        last_write = time.monotonic()
        try:
            while not client.dropped.is_set() and not self.office.stopping.is_set():
                try:
                    item = client.events.get(timeout=1.0)
                except queue.Empty:
                    if time.monotonic() - last_write >= KEEPALIVE_S:
                        self.wfile.write(b": keep-alive\n\n")
                        self.wfile.flush()
                        last_write = time.monotonic()
                    continue
                self.wfile.write(b"data: " + json.dumps(item, separators=(",", ":")).encode("ascii")
                                 + b"\n\n")
                self.wfile.flush()
                last_write = time.monotonic()
        except OSError:
            pass  # the page went away
        finally:
            self.office.unsubscribe(client)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows lets a second process bind a port that is in use when SO_REUSEADDR
    # is set; two offices on one port would each see half the requests.
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False

    def server_bind(self):
        """HTTPServer.server_bind without its socket.getfqdn(): that reverse DNS
        lookup runs after the bind and before listen(), and where it is slow the
        port stays bound but refuses every connection (SIMP-D2-173)."""
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port

    def handle_error(self, request, client_address):
        error = sys.exc_info()[1]
        if not isinstance(error, (ConnectionError, TimeoutError)):  # a dropped connection is not news
            _log(f"request failed: {type(error).__name__}")


def build_server(office: Office, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    httpd = _Server((HOST, port), _Handler)
    httpd.office = office
    return httpd


def serve(httpd, poll_interval: float = 0.5) -> None:
    """Serve until shutdown, then free the port."""
    try:
        httpd.serve_forever(poll_interval=poll_interval)
    finally:
        httpd.office.close()
        httpd.server_close()


def run_ticker(office: Office, interval: float = TICK_S) -> None:
    """The reader loop. It starts with a pass, so /health answers before the
    first (possibly slow) listing of the folders is done."""
    while True:
        try:
            office.tick()
        except Exception as e:  # one bad pass must not end the office
            _log(f"reader pass failed: {type(e).__name__}")
        if office.stopping.wait(interval):
            return


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve the agent office page and its event stream")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"Port on 127.0.0.1 (default {DEFAULT_PORT})")
    parser.add_argument("--dir", action="append", default=[], metavar="FOLDER",
                        help="Extra transcript folder to watch (Claude Code or Antigravity; repeatable)")
    parser.add_argument("--all", action="store_true",
                        help="Watch every transcript folder under ~/.claude/projects alongside "
                             "Antigravity and Hermes sessions")
    parser.add_argument("--only", action="store_true",
                        help="Watch the --dir folders and nothing else")
    parser.add_argument("--office-dir", type=Path, default=OFFICE_DIR,
                        help="Folder holding dist/ and public/ (default: office/ in the repo)")
    args = parser.parse_args()

    if args.only:
        dirs = [Path(d).expanduser().resolve() for d in args.dir]
        hermes_db = None
    else:
        dirs = agent_watch.default_watch_dirs(scan_all=args.all, extra_dirs=args.dir)
        hermes_db = agent_watch.default_hermes_db()
    watcher = agent_watch.AgentWatcher(dirs, hermes_db=hermes_db)
    office = Office(watcher, office_dir=args.office_dir,
                    instance_id=os.environ.get(INSTANCE_ENV) or None)
    try:
        httpd = build_server(office, args.port)
    except OSError as e:
        print(f"ERROR cannot listen on {HOST}:{args.port}: {e}", file=sys.stderr, flush=True)
        return 1
    _log(f"office listening on http://{HOST}:{httpd.server_address[1]} "
         f"(pid {os.getpid()}, watching {watcher.watch_count} source(s))")
    threading.Thread(target=run_ticker, args=(office,), daemon=True).start()
    try:
        serve(httpd)
    except KeyboardInterrupt:
        pass
    _log("office stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
