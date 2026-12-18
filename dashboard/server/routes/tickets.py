"""GET /api/tickets and /api/tickets/:id, read through ticket_db (ruling R-D4, memory #369), and PATCH
/api/tickets/:id, the Board's status change through ticket_db.update_ticket (DASH-D1-035, memory #408).

    /api/tickets?project=&status=&type=&q=&limit=   {tickets, total, findings_summary}
    /api/tickets?...&meta=1                         the same, each ticket adding the Board's card meta
                                                    {captures, attempts, tokens, main_tokens,
                                                     subagent_tokens, circling}, and spend_error
    /api/tickets/:id                                the ticket with its notes and findings
    PATCH /api/tickets/:id   body {status, confirmed?, still_broken?}  -> the ticket (+ warning)

- No `project`: every project's tickets.db, merged in the brain's order (priority, then oldest)
  by ticket_db.list_tickets_all(), as `simplex ticket list --all-projects` lists them.
  `project`: that project only, ticket_db.list_tickets(target=...).
- No `status`: every status (merged tickets hidden, as `--all` hides them), for the board.
- `limit` 0 (the default) is all, capped at LIMIT_MAX rows; `total` is the uncapped count.
- A project whose tickets.db is not there (its path missing, or no tickets yet) is skipped,
  never created: ticket_db makes a missing database on connect.
- Every ticket also carries `checklist_project` and `checklist_path_rel` (ruling R-D15, memory
  #376): the project whose testing tree holds its `checklist` file, and the file's path relative to
  that project's folder as registered (routes/checklists.py as_registered: the checklist list's
  path_rel, also through a symlinked folder); both null when there is no checklist or no testing
  tree holds it. See checklist_location().

Card meta (`meta=1`; the Board asks for it, the other readers do not pay for it):
- captures: how many captures under data/captures/ are linked to the ticket (their `issue` field).
- attempts: routes/issues.py fix_rounds(status, notes), the fix rounds the user saw.
- tokens, main_tokens, subagent_tokens: server/spend.py of_board, every ticket in one pass over the
  conversation history, cached 60 s (zero for a ticket the history never names). It matches the
  uppercase hyphenated id only, so a figure can read below the Issues spend of the same ticket.
- circling: routes/issues.py circling(attempts, main_tokens, limit), the limit being the circle limit
  (routes/settings.py) of the project the id's prefix names, the default for none.
- origin is the brain's own column of the row (user_report, agent_found, checklist_review, automated or
  null), so it is not added.
- spend_error: null, or, for a conversation database written before the token measure, the brain's
  text; then every ticket's tokens are null and circling counts attempts alone. The list still answers.

PATCH (CLAUDE.md.ref rule 1; the Origin check and the token as every write): only `status` changes.
- The body is {status, confirmed?, still_broken?}; any other key is 400, and so is a status that is not
  the brain's or a confirmed that is not non-blank text. An unknown id is 404.
- still_broken (DASH-D1-048, ruling memory #412): text, blank allowed, what the user saw. The Board's
  Still broken on a drop out of Awaiting you: the ticket must be an issue (routes/issues.py
  load_issue's rule, 404 otherwise) at pending_user_verification (409 otherwise), the status open,
  in_progress or blocked, and no confirmed with it (400). It is Verify's own Still broken step,
  routes/issues.py still_broken(), to the dropped status: the note at the top of Actual and the
  `Still broken (<stamp>)` note the attempts and Going in circles count. When that note could not be
  written the answer carries `warning`, as Verify's does.
- merged is neither set nor left here (the brain's merge tool owns it): 409 with a sentence saying so,
  and update_ticket is never called.
- A status equal to the ticket's own writes nothing and answers the ticket.
- The one write: ticket_db.update_ticket(id, target <the project the prefix names>, status, and, only
  with `confirmed`, user_confirmed "<the words, trimmed> (moved to <status> by the user on the dashboard
  Board)"). A refusal (the closure guard: open findings, a park without a checklist, a closure without
  the user's words) is 409 {"error": <the brain's own text>}, and the ticket is unchanged.
"""

from collections import Counter
from pathlib import Path

from server import captures, paths, settings, spend
from server.app import Request, register
from server.routes.common import (Fail, answers, capped_limit, checked, fresh_resolver, has_tickets_db,
                                  project_or_404, projects_in_order, ticket_db)
from server.routes.issues import (EDITOR_STATUSES, VERIFY_FROM, _text, circling, fix_rounds, load_issue, registered_prefixes,
                                  still_broken)

PATCH_KEYS = {"status", "confirmed", "still_broken"}
TOKEN_FIELDS = ("tokens", "main_tokens", "subagent_tokens")   # what card meta takes from spend.of_board
BOARD_SUFFIX = " (moved to {status} by the user on the dashboard Board)"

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
    from server.routes.checklists import as_registered, path_rel   # checklists.py imports this module
    project = pr.get_project(owner)
    rel = path_rel(as_registered(project, found.resolve()), Path(project["path"]))   # as the checklist list gives it
    return {"checklist_project": owner, "checklist_path_rel": rel}


def with_checklist(pr, ticket: dict) -> dict:
    return {**ticket, **checklist_location(pr, ticket)}


def card_meta(req: Request, pr, tickets: list[dict]) -> tuple[list[dict], str | None]:
    """The tickets with the Board's card meta added, and spend_error (see the module docstring)."""
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    linked = Counter(c["issue"] for c in captures.CaptureStore(req.data_dir).list() if c.get("issue"))
    limits = settings.circle_limits(req.data_dir)
    try:
        spent, error = spend.of_board(registered_prefixes(pr)), None
    except spend.NotReady as exc:
        spent, error = None, str(exc)
    projects: dict[str, str | None] = {}
    out = []
    for t in tickets:
        prefix = spend.prefix(t["id"])
        if prefix not in projects:
            projects[prefix] = pr.infer_project_from_prefix(t["id"])
        name = projects[prefix]
        limit = (limits.get(name) if name else None) or dict(settings.CIRCLE_LIMIT_DEFAULT)
        attempts = fix_rounds(t.get("status"), t.get("notes"))
        if spent is None:
            tokens = {"tokens": None, "main_tokens": None, "subagent_tokens": None}
        else:   # the token figures only: of_board's sessions count is the Issues list's, not the Board's
            got = spent.get(t["id"]) or {}
            tokens = {k: got.get(k, 0) for k in TOKEN_FIELDS}
        out.append({**t, "captures": linked.get(t["id"], 0), "attempts": attempts, **tokens,
                    "circling": circling(attempts, tokens["main_tokens"] or 0, limit)})
    return out, error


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
    meta = q.get("meta") == "1"
    if name:
        project = project_or_404(pr, name)
        if not has_tickets_db(pr, project):
            empty = {"tickets": [], "total": 0, "findings_summary": dict(NO_FINDINGS)}
            return 200, {**empty, "spend_error": None} if meta else empty
        result = checked(tdb.list_tickets(target=name, **filters))
    else:
        result = checked(tdb.list_tickets_all(**filters))
    rows = [with_checklist(pr, t) for t in result["tickets"]]
    answer = {"tickets": rows, "total": result["total"], "findings_summary": result["findings_summary"]}
    if meta:
        answer["tickets"], answer["spend_error"] = card_meta(req, pr, rows)
    return 200, answer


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


@answers
def patch_ticket(req: Request) -> tuple[int, dict]:
    body = req.body
    if not isinstance(body, dict):
        raise Fail(400, "body must be a JSON object")
    unknown = sorted(set(body) - PATCH_KEYS)
    if unknown:
        raise Fail(400, f"only the status changes here; unknown field(s): {', '.join(unknown)}")
    tdb = ticket_db()
    status = body.get("status")
    if not isinstance(status, str) or status not in tdb.LIST_STATUSES:
        raise Fail(400, f"status must be one of {', '.join(tdb.LIST_STATUSES)}")
    words = None
    if "confirmed" in body:
        confirmed = body["confirmed"]
        if not isinstance(confirmed, str) or not confirmed.strip():
            raise Fail(400, "confirmed must be the user's own words, not blank")
        words = confirmed.strip()
    broken = None
    if "still_broken" in body:
        if not isinstance(body["still_broken"], str):
            raise Fail(400, "still_broken must be text: what you saw (it may be blank)")
        if status not in EDITOR_STATUSES or words is not None:
            raise Fail(400, f"still_broken goes with a status of {', '.join(EDITOR_STATUSES)} and no confirmed")
        broken = _text("still_broken", body["still_broken"])   # cleaned as Verify's note is
    ticket_id = req.params["id"]
    if status == tdb.MERGED_STATUS:
        raise Fail(409, f"{ticket_id} cannot be moved to merged from the Board: merging is done with the "
                        f"brain's merge tool (ask your agent)")
    pr = fresh_resolver()
    name = pr.infer_project_from_prefix(ticket_id)
    # as get_ticket: an unknown prefix, or a project with no tickets.db, is simply not found
    if not name or not has_tickets_db(pr, pr.get_project(name)):
        raise Fail(404, f"Ticket {ticket_id} not found")
    ticket = checked(tdb.get_ticket(ticket_id, target=name), status=404)["ticket"]
    if ticket.get("status") == tdb.MERGED_STATUS:
        raise Fail(409, f"{ticket_id} is merged into {ticket.get('merged_into')}: a merged ticket does not "
                        f"move on the Board (undoing a merge is the brain's merge tool's, ask your agent)")
    if broken is not None:
        name, ticket = load_issue(pr, ticket_id)
        if ticket.get("status") != VERIFY_FROM:
            raise Fail(409, f"{ticket_id} is {ticket.get('status')}: Still broken is only for an issue at {VERIFY_FROM}")
        stored, warning = still_broken(req, name, ticket, broken, status)
        return 200, {**with_checklist(pr, stored), **({"warning": warning} if warning else {})}
    if ticket.get("status") == status:
        return 200, with_checklist(pr, ticket)
    confirmed = words + BOARD_SUFFIX.format(status=status) if words else None
    result = tdb.update_ticket(ticket_id, target=name, user_confirmed=confirmed, status=status)
    if not result.get("success"):
        raise Fail(409, str(result.get("error") or "the brain refused the change"))
    return 200, with_checklist(pr, result["ticket"])


register("GET", "/api/tickets", list_tickets)
register("GET", "/api/tickets/:id", get_ticket)
register("PATCH", "/api/tickets/:id", patch_ticket)
