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
"""

from server.app import Request, register
from server.routes.common import (Fail, answers, capped_limit, checked, fresh_resolver, has_tickets_db,
                                  project_or_404, ticket_db)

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
    return 200, {"tickets": result["tickets"], "total": result["total"],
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
    return 200, result["ticket"]


register("GET", "/api/tickets", list_tickets)
register("GET", "/api/tickets/:id", get_ticket)
