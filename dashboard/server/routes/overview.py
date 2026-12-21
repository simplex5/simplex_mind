"""GET /api/overview: the counts the Overview screen shows.

    {open, awaiting_you, pending_checklists, memories_active,
     per_project: [{name, open, awaiting_you, pending_checklists}],
     resume_line, distill_pending, sweep_pending}

- open: open tickets less open considerations, as the digest counts `Open: N` (SIMP-D2-157);
  awaiting_you: pending_user_verification. Both are ticket_db.list_tickets() totals, per
  project, for each project whose tickets.db exists.
- pending_checklists: checklist_audit.pending_checklists(), less a symlink out of the testing
  tree (routes/checklists.py lists none either); 0 for a project with `checklists: false`,
  whose checklist line the digest leaves out too.
- memories_active: memory_db.list_entries(project_scope='*') total.
- resume_line: session_digest._get_resume_line() (private, so any failure is null), only when
  the database it routes to exists; '' is null.
- distill_pending / sweep_pending: the length of the `pending` list in the two state files the
  digest reads for PENDING MEMORY CANDIDATES and PENDING RETIRE CANDIDATES
  (session_digest.DISTILLER_STATE, SWEEP_STATE); 0 when the file is missing, null when it
  cannot be read (the digest prints UNAVAILABLE then).
- A project whose folder is gone is left out of per_project.
"""

import json
from pathlib import Path

from server.app import Request, register
from server.routes.checklists import pending_count
from server.routes.common import (answers, checked, fresh_resolver, has_tickets_db, memory_db, projects_in_order,
                                  session_digest, ticket_db)


def _total(tdb, name: str, **filters) -> int:
    return checked(tdb.list_tickets(target=name, limit=1, **filters))["total"]


def project_counts(pr, project: dict) -> dict:
    tdb = ticket_db()
    name = project["name"]
    open_n = awaiting = 0
    if has_tickets_db(pr, project):
        open_n = _total(tdb, name, status="open") - _total(tdb, name, status="open", ticket_type="consideration")
        awaiting = _total(tdb, name, status="pending_user_verification")
    pending = pending_count(project) if pr.checklists_enabled(name) else 0
    return {"name": name, "open": open_n, "awaiting_you": awaiting, "pending_checklists": pending}


def _resume_line(pr) -> str | None:
    try:
        if not Path(pr.get_ticket_db_path(None)).is_file():   # the digest's read would create it
            return None
        return session_digest()._get_resume_line() or None
    except Exception:
        return None


def _queue_length(state_file: Path) -> int | None:
    try:
        if not state_file.exists():
            return 0
        return len(json.loads(state_file.read_text(encoding="utf-8")).get("pending", []))
    except Exception:
        return None


@answers
def overview(req: Request) -> tuple[int, dict]:
    pr = fresh_resolver()
    per_project = [project_counts(pr, p) for p in projects_in_order(pr) if Path(p["path"]).is_dir()]
    sd = session_digest()
    return 200, {
        "open": sum(p["open"] for p in per_project),
        "awaiting_you": sum(p["awaiting_you"] for p in per_project),
        "pending_checklists": sum(p["pending_checklists"] for p in per_project),
        "memories_active": checked(memory_db().list_entries(project_scope="*", limit=1))["total"],
        "per_project": per_project,
        "resume_line": _resume_line(pr),
        "distill_pending": _queue_length(Path(sd.DISTILLER_STATE)),
        "sweep_pending": _queue_length(Path(sd.SWEEP_STATE)),
    }


register("GET", "/api/overview", overview)
