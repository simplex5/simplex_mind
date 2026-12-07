"""Who may talk to the server: the bind address, the token, Host and Origin checks.

- The server binds 127.0.0.1 only (HOST); nothing in the CLI can change that.
- The token is made once with secrets.token_urlsafe(32), kept in <data>/token (mode 0600) and
  reused on restart; --new-token rotates it.
- The start line carries it in the URL fragment (`/#token=<token>`), which never reaches the
  server. The page keeps it in localStorage and sends it as the X-SM-Token header; every /api
  request needs that header. No cookie: browsers send cookies to every port of 127.0.0.1
  (ruling R-D8). Static files hold no data and need no token.
- Host must be 127.0.0.1:<port> or localhost:<port> (blocks DNS rebinding).
- A POST's Origin, when present, must be http://<one of those hosts>. One route, marked
  @extension_origin in server/app.py (POST /api/captures/:id/context), also accepts the Origin of a
  Chrome extension, `chrome-extension://` + 32 lowercase letters (ruling R-D36): a web page cannot
  send that Origin, and the token header is still required, so the token stays the authority.
"""

import hmac
import os
import re
import secrets
from pathlib import Path

HOST = "127.0.0.1"
DEFAULT_PORT = 4317
TOKEN_HEADER = "X-SM-Token"
TOKEN_FILE = "token"
EXTENSION_ORIGIN = re.compile(r"chrome-extension://[a-z]{32}", re.ASCII)


def load_or_create_token(data_dir: Path, rotate: bool = False) -> str:
    """Read <data_dir>/token, or write a fresh one (also when rotate is set). The file is mode 0600."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / TOKEN_FILE
    if not rotate and path.is_file():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            os.chmod(path, 0o600)
            return token
    token = secrets.token_urlsafe(32)
    tmp = path.with_name(TOKEN_FILE + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return token


def allowed_hosts(port: int) -> tuple[str, ...]:
    return (f"127.0.0.1:{port}", f"localhost:{port}")


def host_ok(host_header: str | None, port: int) -> bool:
    return (host_header or "").strip().lower() in allowed_hosts(port)


def origin_ok(origin_header: str | None, port: int) -> bool:
    """No Origin at all is accepted; otherwise it must be http://<an allowed host>."""
    if origin_header is None:
        return True
    return origin_header.strip().lower() in tuple("http://" + h for h in allowed_hosts(port))


def extension_origin_ok(origin_header: str | None) -> bool:
    """Whether the Origin is a Chrome extension's own: `chrome-extension://` + 32 lowercase letters."""
    return origin_header is not None and EXTENSION_ORIGIN.fullmatch(origin_header.strip()) is not None


def token_matches(candidate: str | None, token: str) -> bool:
    if not candidate:
        return False
    return hmac.compare_digest(candidate.encode("utf-8"), token.encode("utf-8"))


def start_url(port: int, token: str) -> str:
    """The URL the start line prints; the token rides in the fragment, never sent to the server."""
    return f"http://{HOST}:{port}/#token={token}"


def unauthorized_message(port: int) -> str:
    """The 401 error text: names the URL form, never the token."""
    return (f"not linked: open the URL the server printed at start "
            f"(http://{HOST}:{port}/#token=<token>)")
