"""GET /api/goals: each registered project's goal.md with its phases and their tickets (DASH-D1-076). Read only.

    /api/goals?project=   {goals: [{project, prefix, file, worktree, branch, title, phases_found,
                                    phases: [{index, title, description, finish_line, epic, epic_ticket,
                                              status, done_count, total_count, work}]}],
                           errors: [{project, error}]}

The shape and the status rule are the contract, .work/DASH-D1-076/api-contract.md; finding and parsing
the files is server/goals.py.

- No `project`: every registered project, in projects_in_order; `project`: that one, 404 when unknown.
  A project whose folder does not exist is skipped.
- Its goal files: the folder's own goal.md and one per git worktree of its repo (goals.find_goal_files).
- A phase's epic through ticket_db.get_ticket, its work through ticket_db.list_tickets(epic=..., all
  statuses, merged left out), only when the project's tickets.db is there: a read never creates one, so
  without it every phase with an epic id is epic_missing. work is sorted priority, then id.
- A goal file whose read fails (the file, its text, a ticket read) goes into errors; the others answer. So
  does a project whose folder or tickets.db cannot be looked at, and a worktree whose goal.md cannot be
  (a permission error, a dropped network mount). goal.md is read as UTF-8, a byte-order mark dropped.
- An epic that is itself merged gives epic_missing (contract rule 2b), its epic_ticket still shown.
"""

import re
import sqlite3
from pathlib import Path

from server import goals
from server.app import Request, register
from server.routes.common import (Fail, answers, checked, fresh_resolver, project_or_404, projects_in_order,
                                  ticket_db)

EPIC_FIELDS = ("id", "title", "status", "priority")
WORK_FIELDS = ("id", "title", "status", "priority", "ticket_type", "created_at", "updated_at", "findings_open")


def _id_key(ticket_id: str) -> list:
    """An id's sort key with its numbers as numbers, so TBOT-D1-999 comes before TBOT-D1-1000."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", ticket_id or "")]


def has_tickets_db(pr, project: dict) -> bool:
    """common.has_tickets_db's question (a read never creates a tickets.db) through goals.is_file, so a
    tickets.db that cannot be looked at raises OSError, reported, instead of reading as absent."""
    return goals.is_file(pr.get_ticket_db_path(project["name"]))


def phase_of(name: str, phase: dict, tickets: bool) -> dict:
    """A parsed phase with its epic ticket, work, status and counts (tickets: the project has a tickets.db)."""
    epic, epic_ticket, work = phase["epic"], None, []
    if epic and tickets:
        tdb = ticket_db()
        got = tdb.get_ticket(epic, target=name)
        if got.get("success"):
            epic_ticket = {k: got["ticket"].get(k) for k in EPIC_FIELDS}
        listed = checked(tdb.list_tickets(target=name, show_all=True, epic=epic, limit=0), status=500)
        rows = [{k: t.get(k) for k in WORK_FIELDS} for t in listed["tickets"]]
        rank = tdb.PRIORITY_ORDER
        work = sorted(rows, key=lambda t: (rank.get(t["priority"], len(rank)), _id_key(t["id"])))
    status, done, total = goals.phase_status(epic_ticket, work, epic)
    return {**phase, "epic_ticket": epic_ticket, "status": status, "done_count": done, "total_count": total,
            "work": work}


def goal_of(project: dict, found: dict, tickets: bool) -> dict:
    prefix = project.get("ticket_prefix")
    parsed = goals.parse_goal(Path(found["file"]).read_text(encoding="utf-8-sig"), prefix)
    return {"project": project["name"], "prefix": prefix, **found, "title": parsed["title"],
            "phases_found": parsed["phases_found"],
            "phases": [phase_of(project["name"], p, tickets) for p in parsed["phases"]]}


@answers
def list_goals(req: Request) -> tuple[int, dict]:
    pr = fresh_resolver()
    name = req.query.get("project") or None
    projects = [project_or_404(pr, name)] if name else projects_in_order(pr)
    out, errors = [], []
    for project in projects:
        problems: list[str] = []
        try:
            if not goals.is_dir(project["path"]):
                continue
            tickets = has_tickets_db(pr, project)
            files = goals.find_goal_files(project["path"], problems)
        except OSError as exc:
            errors.append({"project": project["name"], "error": f"{project['path']}: {type(exc).__name__}: {exc}"})
            continue
        errors += [{"project": project["name"], "error": problem} for problem in problems]
        for found in files:
            try:
                out.append(goal_of(project, found, tickets))
            except (OSError, UnicodeDecodeError, sqlite3.Error, Fail) as exc:
                reason = exc.error if isinstance(exc, Fail) else f"{type(exc).__name__}: {exc}"
                errors.append({"project": project["name"], "error": f"{found['file']}: {reason}"})
    return 200, {"goals": out, "errors": errors}


register("GET", "/api/goals", list_goals)
