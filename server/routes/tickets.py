"""GET /api/tickets and /api/tickets/:id, read only through ticket_db (ruling R-D4, memory #369).

    /api/tickets?project=&status=&type=&q=&limit=   {tickets, total, findings_summary}
    /api/tickets/:id                                the ticket with its notes and findings

- No `project`: every project's tickets.db, merged in the brain's order (priority, then oldest)
  by ticket_db.list_tickets_all(), as `simplex ticket list --all-projects` lists them.
  `project`: that project only, ticket_db.list_tickets(target=...).
- No `status`: every status (merged tickets hidden, as `--all` hides them), for the board.
- `limit` 0 (the default) is all, capped at LIMIT_MAX rows; `total` is the uncapped count.
- A project whose tickets.db is not there (its path missing, or no tickets yet) is skipped,
  never created: ticket_db makes a missing database on connect.
- Every ticket also carries `checklist_project` and `checklist_path_rel` (ruling R-D15, memory
  #376): the project whose testing tree holds its `checklist` file, and the file's path relative to
  that project's folder; both null when there is no checklist or no testing tree holds it. See
  checklist_location().
"""

from pathlib import Path

from server import paths
from server.app import Request, register
from server.routes.common import (Fail, answers, capped_limit, checked, fresh_resolver, has_tickets_db,
                                  project_or_404, projects_in_order, ticket_db)

def _bases(pr, routed: str | None) -> list[tuple[str, Path]]:
    """The folders a relative checklist path is tried against, in ticket_db._validate_checklist_path's
    order: the writer's working directory, then the routed project's folder.

    The brain's first base is Path.cwd() of the process that recorded the checklist. Every brain
    tool runs from the simplex_mind checkout (CLAUDE.md: simplex_mind is the launch directory), so
    that base is the brain root, the resolver's simplex_mind entry. The server's own cwd is not the
    writer's, so it is never used. The brain's third base, Path(ticket_db.__file__).parents[3], is
    <brain>/src, which holds no testing tree; it is left out (a brain defect, reported, not fixed here).
    """
    out: list[tuple[str, Path]] = []
    for name in ("simplex_mind", routed):
        project = pr.get_project(name) if name else None
        if project and all(n != name for n, _ in out):
            out.append((name, Path(project["path"])))
    return out


def _owner(file: Path, order: list[str], pr) -> str | None:
    """The project whose testing tree holds `file` (real paths): the bases' projects first, then any."""
    real = file.resolve()
    names = [*order, *(p["name"] for p in projects_in_order(pr) if p["name"] not in order)]
    for name in names:
        try:
            if real.is_relative_to(paths.testing_root(name).resolve()):
                return name
        except paths.UnknownProject:
            continue
    return None


def checklist_location(pr, ticket: dict) -> dict:
    """{checklist_project, checklist_path_rel} for a ticket's recorded checklist path (R-D15).

    The file is found the way the brain accepted it (_bases): an absolute path as given, a relative
    one against each base in order, the first existing file winning. When none exists, the path may
    have moved under its day's completed/ folder since (simplex checklist complete); then the
    runner's own lookup, paths.resolve_checklist(), is tried for the same projects in the same order.
    Only reads the filesystem (stat); never opens a database.
    """
    none = {"checklist_project": None, "checklist_path_rel": None}
    raw = ticket.get("checklist")
    if not raw or not str(raw).endswith("-manual-tests.md"):
        return none
    candidate = Path(str(raw).replace("\\", "/"))
    bases = _bases(pr, pr.infer_project_from_prefix(str(ticket.get("id") or "")))
    order = [name for name, _ in bases]
    files = [candidate] if candidate.is_absolute() else [base / candidate for _, base in bases]
    found = next((f for f in files if f.is_file()), None)
    if found is None and paths.DATE_RE.fullmatch(candidate.parent.name):
        for name in order:
            try:
                found = paths.resolve_checklist(name, candidate.parent.name, candidate.name)
                break
            except (paths.PathRefused, paths.UnknownProject, FileNotFoundError):
                continue
    owner = _owner(found, order, pr) if found is not None else None
    if owner is None or found is None:
        return none
    project_dir = Path(pr.get_project(owner)["path"])
    real, real_dir = found.resolve(), project_dir.resolve()
    rel = real.relative_to(real_dir).as_posix() if real.is_relative_to(real_dir) else real.as_posix()
    return {"checklist_project": owner, "checklist_path_rel": rel}


def with_checklist(pr, ticket: dict) -> dict:
    return {**ticket, **checklist_location(pr, ticket)}


# ticket_db.list_tickets_all()'s empty summary: a project with no tickets.db has no findings.
NO_FINDINGS = {"open": 0, "tickets": 0, "top": [], "closed_looking": []}


@answers
def list_tickets(req: Request) -> tuple[int, dict]:
    pr = fresh_resolver()
    tdb = ticket_db()
    q = req.query
    status = q.get("status") or None
    ticket_type = q.get("type") or None
    text = q.get("q") or None
    limit = capped_limit(q, 0)
    # list_tickets_all() drops a project whose list_tickets() fails, so a bad filter would read
    # as "no tickets"; it is refused here instead, against the brain's own lists.
    if status and status not in tdb.LIST_STATUSES:
        raise Fail(400, f"invalid status '{status}': one of {', '.join(tdb.LIST_STATUSES)}")
    if ticket_type and ticket_type not in tdb.VALID_TYPES:
        raise Fail(400, f"invalid type '{ticket_type}': one of {', '.join(tdb.VALID_TYPES)}")
    filters = dict(status=status, ticket_type=ticket_type, query=text, limit=limit, show_all=status is None)
    name = q.get("project") or None
    if name:
        project = project_or_404(pr, name)
        if not has_tickets_db(pr, project):
            return 200, {"tickets": [], "total": 0, "findings_summary": dict(NO_FINDINGS)}
        result = checked(tdb.list_tickets(target=name, **filters))
    else:
        result = checked(tdb.list_tickets_all(**filters))
    return 200, {"tickets": [with_checklist(pr, t) for t in result["tickets"]], "total": result["total"],
                 "findings_summary": result["findings_summary"]}


@answers
def get_ticket(req: Request) -> tuple[int, dict]:
    pr = fresh_resolver()
    ticket_id = req.params["id"]
    name = pr.infer_project_from_prefix(ticket_id)
    # An unknown prefix would fall through to the active project's database; a known one whose
    # database is missing would have it created. Both are simply not found.
    if not name or not has_tickets_db(pr, pr.get_project(name)):
        raise Fail(404, f"Ticket {ticket_id} not found")
    result = checked(ticket_db().get_ticket(ticket_id, target=name), status=404)
    return 200, with_checklist(pr, result["ticket"])


register("GET", "/api/tickets", list_tickets)
register("GET", "/api/tickets/:id", get_ticket)
