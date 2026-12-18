"""
Tool: Office command — start, stop and check the agent office
Purpose: `simplex office up | down | status` (SIMP-D2-161). `up` starts
         office_server.py as one background process and prints the address of
         the page; `down` asks that process to stop; `status` says whether it
         is running and how many agents are in the room.

Usage:
    python src/utils/agent_skills/agent_office/office_cmd.py up [--open] [--port N] [--all] [--dir FOLDER]
    python src/utils/agent_skills/agent_office/office_cmd.py up --foreground     # in this terminal, Ctrl+C stops it
    python src/utils/agent_skills/agent_office/office_cmd.py status
    python src/utils/agent_skills/agent_office/office_cmd.py down

The office is never started on its own: no hook, no scheduled task. One office
per checkout. Local state is database/office_state.json (port, pid, instance
id — gitignored) and logs/office.log. `down` stops the office by asking it,
with the instance id from the state file; it never kills a process by its id.
"""

import argparse
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

sys_path_entry = str(Path(__file__).resolve().parents[1])
if sys_path_entry not in sys.path:
    sys.path.insert(0, sys_path_entry)

try:
    from .._common import REPO_ROOT
except ImportError:
    from _common import REPO_ROOT

try:
    from . import office_server
except ImportError:
    from agent_office import office_server

STATE_FILE = REPO_ROOT / "database" / "office_state.json"
LOG_FILE = REPO_ROOT / "logs" / "office.log"
SERVER_SCRIPT = Path(__file__).resolve().with_name("office_server.py")
START_WAIT_S = 20
STOP_WAIT_S = 10
PROBE_TIMEOUT_S = 3
LOG_ROTATE_BYTES = 1_000_000

# What probe() finds on a port.
OFFICE, OTHER, BUSY, FREE = "office", "other", "busy", "free"


def _url(port: int) -> str:
    return f"http://{office_server.HOST}:{port}"


def read_state() -> dict:
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def write_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    try:  # the instance id lets its reader stop the office: this user only
        os.chmod(STATE_FILE, 0o600)
    except OSError:
        pass


def _port_unbound(port: int) -> bool:
    """True when nothing holds the port. Asked by binding it, because on
    Windows a connection to a closed local port takes seconds to be refused."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_socket:
        if os.name == "nt":
            probe_socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe_socket.bind((office_server.HOST, port))
        except OSError:
            return False
    return True


def probe(port: int, timeout: float = None, bind_check: bool = True) -> tuple:
    """(what, health): OFFICE with its /health dict; OTHER when something else
    answers; BUSY when something is listening but does not answer in time (a
    busy office reads the same as a stuck stranger — never treated as stopped);
    FREE when nothing is listening. Loopback only, so never through a proxy.
    bind_check=False skips the bind test, for the moments a server of ours may
    be binding the port itself."""
    if bind_check and _port_unbound(port):
        return FREE, {}
    conn = http.client.HTTPConnection(office_server.HOST, port,
                                      timeout=PROBE_TIMEOUT_S if timeout is None else timeout)
    try:
        conn.request("GET", "/health")
        response = conn.getresponse()
        body = response.read(65536)
    except ConnectionRefusedError:
        return FREE, {}  # bound a moment ago, gone now
    except (TimeoutError, socket.timeout):
        return BUSY, {}
    except (http.client.HTTPException, OSError):
        return OTHER, {}  # not HTTP at all, or it hung up
    finally:
        conn.close()
    try:
        payload = json.loads(body.decode("utf-8", errors="replace"))
    except ValueError:
        return OTHER, {}
    if isinstance(payload, dict) and payload.get("app") == office_server.APP_NAME:
        return OFFICE, payload
    return OTHER, {}


def _request_shutdown(port: int, instance: str) -> int:
    """HTTP status of POST /shutdown; 0 when the connection failed."""
    conn = http.client.HTTPConnection(office_server.HOST, port, timeout=PROBE_TIMEOUT_S)
    try:
        conn.request("POST", "/shutdown", body=b"",
                     headers={office_server.INSTANCE_HEADER: instance})
        response = conn.getresponse()
        response.read(65536)
        return response.status
    except (http.client.HTTPException, OSError):
        return 0
    finally:
        conn.close()


def _spawn(command: list, env: dict, log) -> subprocess.Popen:
    """Start the server so it outlives this command and its terminal."""
    common = dict(stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                  cwd=str(REPO_ROOT), env=env, close_fds=True)
    if os.name != "nt":
        return subprocess.Popen(command, start_new_session=True, **common)
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    try:  # leave the launching terminal's job when it allows that, so closing it does not end the office
        return subprocess.Popen(command, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB,
                                **common)
    except OSError:
        return subprocess.Popen(command, creationflags=flags, **common)


def _server_args(args) -> list:
    extra = ["--port", str(args.port)]
    if args.all:
        extra.append("--all")
    if args.only:
        extra.append("--only")
    for folder in args.dir:
        extra += ["--dir", folder]
    if args.office_dir:
        extra += ["--office-dir", str(args.office_dir)]
    return extra


def _watching_note(health: dict) -> str:
    """Zero watched folders means an empty room for good — say so, do not report success alone."""
    if health.get("watching", 1):
        return ""
    return ("WARN the office is watching 0 folders: no transcript source resolves for "
            "this checkout yet (Claude Code, Antigravity CLI, or Hermes Agent). Restart it with "
            "`simplex office up --all` to watch every folder under ~/.claude/projects too.")


def _rotate_log() -> None:
    try:
        if LOG_FILE.stat().st_size > LOG_ROTATE_BYTES:
            os.replace(LOG_FILE, LOG_FILE.with_name(LOG_FILE.name + ".1"))
    except OSError:
        pass


def cmd_up(args) -> int:
    what, health = probe(args.port)
    if what == OFFICE:
        print(f"OK office already running at {_url(args.port)} "
              f"({health.get('agents', 0)} agent(s) in the room)")
        if _watching_note(health):
            print(_watching_note(health))
        if args.open:
            webbrowser.open(_url(args.port))
        return 0
    if what == OTHER:
        print(f"ERROR port {args.port} is in use by something that is not the office - "
              f"pick another with --port", file=sys.stderr)
        return 1
    if what == BUSY:
        print(f"ERROR something is listening on port {args.port} but did not answer within "
              f"{PROBE_TIMEOUT_S}s. If it is the office it is busy - try again in a moment; "
              f"nothing was started", file=sys.stderr)
        return 1
    state = read_state()
    other_port = state.get("port")
    if isinstance(other_port, int) and other_port != args.port and probe(other_port)[0] != FREE:
        print(f"ERROR this checkout's office is already running on port {other_port} - stop it "
              f"first with `simplex office down`", file=sys.stderr)
        return 1
    office_dir = Path(args.office_dir) if args.office_dir else office_server.OFFICE_DIR
    if not (office_dir / "dist" / "index.html").is_file():
        print(f"ERROR the page bundle is missing ({office_dir / 'dist'}) - "
              f"run `npm ci` and `npm run build` in office/", file=sys.stderr)
        return 1

    if args.foreground:
        sys.argv = [str(SERVER_SCRIPT)] + _server_args(args)
        print(f"Office at {_url(args.port)} - Ctrl+C stops it")
        return office_server.main()

    instance = secrets.token_hex(16)
    env = dict(os.environ, **{office_server.INSTANCE_ENV: instance, "PYTHONUTF8": "1"})
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    _rotate_log()
    with open(LOG_FILE, "ab") as log:
        process = _spawn([sys.executable, str(SERVER_SCRIPT)] + _server_args(args), env, log)
    state = {"port": args.port, "pid": process.pid, "instance": instance,
             "started_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    write_state(state)

    deadline = time.monotonic() + START_WAIT_S
    while time.monotonic() < deadline:
        what, health = probe(args.port, bind_check=False)
        if what == OFFICE:
            write_state(dict(state, pid=health.get("pid", process.pid)))  # the real pid, not a launcher's
            print(f"OK office running at {_url(args.port)} (pid {health.get('pid')})")
            print("   stop it with: simplex office down")
            if _watching_note(health):
                print(_watching_note(health))
            if args.open:
                webbrowser.open(_url(args.port))
            return 0
        if process.poll() is not None and what != OFFICE:
            STATE_FILE.unlink(missing_ok=True)
            print(f"ERROR the office did not start - see {LOG_FILE}", file=sys.stderr)
            return 1
        time.sleep(0.25)
    # Still starting: the state file stays, so `down` can stop it.
    print(f"ERROR the office was started but has not answered within {START_WAIT_S}s. It may still "
          f"be starting: check `simplex office status`, stop it with `simplex office down`; "
          f"log: {LOG_FILE}", file=sys.stderr)
    return 1


def cmd_down(args) -> int:
    state = read_state()
    port = args.port or state.get("port") or office_server.DEFAULT_PORT
    what, _ = probe(port)
    if what == FREE:
        STATE_FILE.unlink(missing_ok=True)
        print(f"OK office is not running (nothing on port {port})")
        return 0
    if what == OTHER:
        STATE_FILE.unlink(missing_ok=True)
        print(f"OK office is not running (port {port} is in use by something that is not the office)")
        return 0
    if what == BUSY:
        print(f"ERROR something is listening on port {port} but did not answer within "
              f"{PROBE_TIMEOUT_S}s. If it is the office it is busy - try `simplex office down` "
              f"again in a moment", file=sys.stderr)
        return 1
    status = _request_shutdown(port, str(state.get("instance", "")))
    if status == 403:
        print(f"ERROR the office on port {port} refused to stop: this checkout holds no matching "
              f"instance id for it (it was started with --foreground, or by another checkout). "
              f"Stop it from the terminal that started it", file=sys.stderr)
        return 1
    deadline = time.monotonic() + STOP_WAIT_S
    while time.monotonic() < deadline:
        if probe(port, timeout=1)[0] == FREE:
            STATE_FILE.unlink(missing_ok=True)
            print("OK office stopped")
            return 0
        time.sleep(0.25)
    print(f"ERROR the office on port {port} did not stop within {STOP_WAIT_S}s - see {LOG_FILE}",
          file=sys.stderr)
    return 1


def cmd_status(args) -> int:
    state = read_state()
    port = args.port or state.get("port") or office_server.DEFAULT_PORT
    what, health = probe(port)
    if what == OFFICE:
        print(f"RUNNING {_url(port)} - {health.get('agents', 0)} agent(s) in the room, "
              f"{health.get('clients', 0)} page(s) open, watching {health.get('watching', 0)} "
              f"folder(s), pid {health.get('pid')}")
        if _watching_note(health):
            print(_watching_note(health))
    elif what == FREE:
        print(f"STOPPED nothing on port {port} - start it with: simplex office up")
    elif what == BUSY:
        print(f"BUSY something is listening on port {port} but did not answer within "
              f"{PROBE_TIMEOUT_S}s - if it is the office, try again in a moment")
    else:
        print(f"STOPPED port {port} is in use by something that is not the office")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Agent office: a page showing what the running subagents are doing")
    sub = parser.add_subparsers(dest="action", required=True)
    up = sub.add_parser("up", help="Start the office in the background and print its address")
    up.add_argument("--port", type=int, default=office_server.DEFAULT_PORT,
                    help=f"Port on 127.0.0.1 (default {office_server.DEFAULT_PORT})")
    up.add_argument("--open", action="store_true", help="Open the page in the default browser")
    up.add_argument("--foreground", action="store_true",
                    help="Run in this terminal instead of the background (Ctrl+C stops it)")
    up.add_argument("--all", action="store_true",
                    help="Watch every folder under ~/.claude/projects alongside Antigravity and "
                         "Hermes sessions, not only the brain's and the registered projects'")
    up.add_argument("--dir", action="append", default=[], metavar="FOLDER",
                    help="Extra transcript folder to watch (Claude Code or Antigravity; repeatable)")
    up.add_argument("--only", action="store_true", help="Watch the --dir folders and nothing else")
    up.add_argument("--office-dir", type=Path, default=None,
                    help="Folder holding dist/ and public/ (default: office/ in the repo)")
    up.set_defaults(func=cmd_up)
    for name, func, text in (("down", cmd_down, "Stop the office"),
                             ("status", cmd_status, "Say whether the office is running")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--port", type=int, default=None,
                       help="Port to look at (default: the one `up` recorded, else "
                            f"{office_server.DEFAULT_PORT})")
        p.set_defaults(func=func)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
