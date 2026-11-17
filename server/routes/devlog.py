"""Each project's devlog and known issues, derived from its tickets.db alone (DASH-D2-003). Read only, except
the build mark.

    GET /api/devlog?project=    {projects: [{project, prefix, build_mark, changes: [ticket row + changed_at,
                                             state: confirmed|waiting], known: [ticket row]}],
                                 errors: [{project, error}]}
    PUT /api/devlog/build       body {project, at: "YYYY-MM-DD HH:MM:SS" (UTC) | "now" | null} -> the
                                project's entry as in GET

What counts as a change and as a known issue is server/devlog.py. A project whose folder or tickets.db is
not there is answered with empty lists (a read never creates a tickets.db). build_mark is the project's
last build in data/settings.json (null: none marked, and then every finished ticket is a change). PUT writes
data/settings.json and nothing else; "now" is this moment in UTC, null clears the mark.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from server import devlog, settings
from server.app import Request, register
from server.routes.common import (Fail, answers, checked, fresh_resolver, has_tickets_db, project_or_404,
                                  projects_in_order, ticket_db)


def _data_dir(req: Request) -> Path:
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    return req.data_dir


def project_devlog(pr, project: dict, marks: dict) -> dict:
    name = project["name"]
    mark = marks.get(name)
    tickets: list[dict] = []
    if Path(project["path"]).is_dir() and has_tickets_db(pr, project):
        tickets = checked(ticket_db().list_tickets(target=name, show_all=True, limit=0), status=500)["tickets"]
    return {"project": name, "prefix": project.get("ticket_prefix"), "build_mark": mark,
            "changes": devlog.changes_since(tickets, mark), "known": devlog.known_issues(tickets)}


@answers
def get_devlog(req: Request) -> tuple[int, dict]:
    pr = fresh_resolver()
    name = req.query.get("project") or None
    projects = [project_or_404(pr, name)] if name else projects_in_order(pr)
    marks = settings.build_marks(_data_dir(req))
    out, errors = [], []
    for project in projects:
        try:
            out.append(project_devlog(pr, project, marks))
        except (OSError, sqlite3.Error, Fail) as exc:
            reason = exc.error if isinstance(exc, Fail) else f"{type(exc).__name__}: {exc}"
            errors.append({"project": project["name"], "error": reason})
    return 200, {"projects": out, "errors": errors}


@answers
def put_build_mark(req: Request) -> tuple[int, dict]:
    body = req.body
    if not isinstance(body, dict) or set(body) != {"project", "at"} or not isinstance(body["project"], str):
        raise Fail(400, 'body must be {"project": "<name>", "at": "YYYY-MM-DD HH:MM:SS" | "now" | null}')
    pr = fresh_resolver()
    project = project_or_404(pr, body["project"])
    at = body["at"]
    if at == "now":
        at = datetime.now(timezone.utc).strftime(settings.BUILD_MARK_FORMAT)
    try:
        mark = settings.check_build_mark(at)
    except settings.BadMark as exc:
        raise Fail(400, str(exc)) from None
    data_dir = _data_dir(req)
    try:
        marks = settings.save_build_mark(data_dir, project["name"], mark)
    except settings.Unreadable as exc:
        raise Fail(409, str(exc)) from None
    return 200, project_devlog(pr, project, marks)


register("GET", "/api/devlog", get_devlog)
register("PUT", "/api/devlog/build", put_build_mark)
