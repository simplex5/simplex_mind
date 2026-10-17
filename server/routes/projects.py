"""GET /api/projects: every registered project, the brain first, then by name.

    [{name, path, prefix, branch, active, checklists_enabled, path_exists,
      created_at, modified_at, dates_estimated}]

From project_resolver.get_all_projects(), get_active_project() and checklists_enabled(name).

The dates (DASH-D1-015), UTC ISO 8601 (`2026-10-17T05:43:30Z`), for the Overview's sorts:
- created_at: the project folder's first git commit (the earliest root commit on any ref).
- modified_at: the later of its newest commit (any ref) and its newest ticket update
  (updated_at, resolved_at or created_at), the tickets read through ticket_db.list_tickets.
- A folder with no git history of its own (no repository, or none with a commit; git is not
  allowed to find a repository above the folder) falls back to the folder's mtime for both,
  with dates_estimated true; modified_at still counts its ticket updates.
- A folder that is gone has both null.
- A project whose ticket read fails (a locked or broken tickets.db) takes modified_at from git (or
  the mtime) alone and carries dates_error with the message; the other projects are unaffected.
The git reads are cached for GIT_CACHE_S per folder, and each project's newest ticket update for the same
60 s (TICKET_CACHE_S): the Shell polls this route every 5 s on every screen. A project with no tickets.db is
looked at again on every request (a file test), and a ticket read that fails is not cached.
"""

import os
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from server.app import Request, register
from server.routes.common import Fail, answers, checked, fresh_resolver, has_tickets_db, projects_in_order, ticket_db

GIT_CACHE_S = 60
GIT_TIMEOUT_S = 5
TICKET_CACHE_S = GIT_CACHE_S

_git_cache: dict[str, tuple[float, tuple[float, float] | None]] = {}
_git_lock = threading.Lock()
_ticket_cache: dict[tuple[str, str], tuple[float, float | None]] = {}
_ticket_lock = threading.Lock()


def _git_times(folder: Path) -> tuple[float, float] | None:
    """(first commit, newest commit) as epoch seconds, or None when the folder has no history."""
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(folder.parent)}

    def stamps(*args: str) -> list[float]:
        res = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(folder), "log", "--all", *args,
                              "--format=%ct"], capture_output=True, text=True, timeout=GIT_TIMEOUT_S, env=env)
        if res.returncode != 0:
            return []
        return [float(line) for line in res.stdout.split() if line.strip().isdigit()]

    try:
        roots = stamps("--max-parents=0")
        newest = stamps("-1")
    except (OSError, subprocess.SubprocessError):
        return None
    if not roots or not newest:
        return None
    return min(roots), max(newest)


def git_times(folder: Path) -> tuple[float, float] | None:
    """_git_times(folder), read again only once GIT_CACHE_S have passed since the last read."""
    key = str(folder)
    now = time.monotonic()
    with _git_lock:
        hit = _git_cache.get(key)
        if hit and now - hit[0] < GIT_CACHE_S:
            return hit[1]
    value = _git_times(folder)
    with _git_lock:
        _git_cache[key] = (now, value)
    return value


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _db_epoch(ts) -> float | None:
    """A tickets.db timestamp (`YYYY-MM-DD HH:MM:SS`, UTC) in epoch seconds; None when unreadable."""
    try:
        return datetime.strptime(str(ts)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def _newest_ticket_update(project: dict) -> float | None:
    result = checked(ticket_db().list_tickets(target=project["name"], show_all=True, include_merged=True, limit=0))
    stamps = [e for t in result["tickets"] for k in ("updated_at", "resolved_at", "created_at")
              if t.get(k) and (e := _db_epoch(t[k])) is not None]
    return max(stamps) if stamps else None


def newest_ticket_update(pr, project: dict) -> float | None:
    """The newest updated_at / resolved_at / created_at of the project's tickets, merged ones included;
    read again only once TICKET_CACHE_S have passed since the last read. None without a tickets.db (not
    cached); a read that raises (Fail or a database error) is not cached either."""
    if not has_tickets_db(pr, project):
        return None
    key = (project["name"], str(project["path"]))
    now = time.monotonic()
    with _ticket_lock:
        hit = _ticket_cache.get(key)
        if hit and now - hit[0] < TICKET_CACHE_S:
            return hit[1]
    value = _newest_ticket_update(project)
    with _ticket_lock:
        _ticket_cache[key] = (now, value)
    return value


def project_dates(pr, project: dict) -> dict:
    folder = Path(project["path"])
    if not folder.is_dir():
        return {"created_at": None, "modified_at": None, "dates_estimated": False}
    times = git_times(folder)
    estimated = times is None
    created, newest = (folder.stat().st_mtime,) * 2 if times is None else times
    error = None
    try:
        tickets = newest_ticket_update(pr, project)
    except Fail as fail:
        tickets, error = None, fail.error
    except Exception as exc:   # one project's database must not take the whole project list down
        tickets, error = None, str(exc) or type(exc).__name__
    modified = max(newest, tickets) if tickets is not None else newest
    dates = {"created_at": _iso(created), "modified_at": _iso(modified), "dates_estimated": estimated}
    if error is not None:
        dates["dates_error"] = error
    return dates


def project_rows(pr) -> list[dict]:
    active = pr.get_active_project()
    active_name = active["name"] if active else None
    return [{
        "name": p["name"],
        "path": p["path"],
        "prefix": p["ticket_prefix"],
        "branch": p.get("branch"),
        "active": p["name"] == active_name,
        "checklists_enabled": pr.checklists_enabled(p["name"]),
        "path_exists": Path(p["path"]).is_dir(),
        **project_dates(pr, p),
    } for p in projects_in_order(pr)]


@answers
def list_projects(req: Request) -> tuple[int, list]:
    return 200, project_rows(fresh_resolver())


register("GET", "/api/projects", list_projects)
