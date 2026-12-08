"""Start the dashboard server: `../venv/bin/python -m server` (Windows: `../venv/Scripts/python.exe`) from simplex_mind's dashboard/ folder.

    --port N       port on 127.0.0.1 (default 4317)
    --new-token    rotate the access token in data/token

First checks the simplex_mind brain (server/brain_check.py): when anything the server uses is missing it
prints what, and how to put it right, to stderr and exits 1 before the token file or the port is touched.
Otherwise prints one line, `simplex_dashboard: http://127.0.0.1:<port>/#token=<token>`, then logs one
line per request to stderr. It also starts the screenshot watcher (server/captures.py) on the
folder data/settings.json names. Ctrl-C stops it.
"""

import argparse
import sys
from pathlib import Path

from server import auth, brain, brain_check, captures, routes  # noqa: F401 - importing routes registers them
from server.app import DashboardServer

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
DIST_DIR = REPO_ROOT / "web" / "dist"


class StartError(Exception):
    """The server cannot start; the message is the one line to print."""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m server", description="simplex_dashboard local server")
    parser.add_argument("--port", type=int, default=auth.DEFAULT_PORT, help="port on 127.0.0.1 (default 4317)")
    parser.add_argument("--new-token", action="store_true", help="rotate the access token in data/token")
    return parser.parse_args(argv)


def build_server(args: argparse.Namespace, data_dir: Path = DATA_DIR, dist_dir: Path = DIST_DIR) -> DashboardServer:
    """Load (or make) the token, then bind. Raises StartError naming the token file or the port."""
    try:
        token = auth.load_or_create_token(data_dir, rotate=args.new_token)
    except OSError as exc:
        path = data_dir / auth.TOKEN_FILE
        raise StartError(f"simplex_dashboard: cannot use the token file {path}: {exc}") from None
    try:
        return DashboardServer(args.port, token, dist_dir, data_dir)
    except OSError as exc:
        raise StartError(f"simplex_dashboard: cannot listen on {auth.HOST}:{args.port}: {exc}") from None


def start_line(server: DashboardServer) -> str:
    return f"simplex_dashboard: {auth.start_url(server.port, server.token)}"


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    problems = brain_check.check()
    if problems:
        print(brain_check.message(brain.BRAIN_ROOT, problems), file=sys.stderr)
        return 1
    try:
        server = build_server(args)
    except StartError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(start_line(server), flush=True)
    captures.start_watcher(DATA_DIR)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
