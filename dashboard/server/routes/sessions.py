"""The Sessions page and the Overview's recent sessions (DASH-D1-030, DASH-D1-033): the brain's
conversation history, read through server/sessions.py and never written.

    GET /api/sessions?project=&status=&tickets=&subagents=&started=&tz=&automated=&q=&sort=&dir=&limit=&offset=
        {sessions: [Session], total, hidden, hidden_here, without_header, projects: [{name, sessions}], statuses: {running, done},
         with_tickets, with_subagents, started: {today, 7d, 30d, older}, automated, notice}
    GET /api/sessions/:id
        {session: Session, details}
    GET /api/sessions/:id/events?kind=&tool=&result=&call=&sort=&dir=&offset=&limit=
        {events: [{n, at, kind, text, id, call, tool, result}], total, counts: {kind: n},
         tools: {name: n}, results: {ok, error, none}, offset}

Session = {id, project, title, header_built, automated, started, ended, status, messages, tool_calls, tokens,
           subagent_tokens, total_tokens, subagent_total_tokens, subagents, tickets, files, context, window}
(tokens are fresh tokens, total_tokens the same with cache reads: server/sessions.py)

- status: `running` while the session's last stored message is under RUNNING_S old, else `done`. The
  history holds what the ingest has read (after each answer, and every 5 minutes), so a session
  working on one long answer reads `done` until its next message is stored.
- The list: `project` a comma list of project names, `none` for a session with no project; `status`
  a comma list of running and done; `tickets` `yes` (it mentions a ticket id) or `no`; `subagents`
  `yes` (it ran a subagent) or `no`; `started` a comma list of STARTED bands, by the browser's
  calendar days (`tz`, its Date.getTimezoneOffset() in minutes, default 0: UTC): today, 7d (today and
  the 6 days before), 30d (today and the 29 before), older (before those), as the Captures' Taken
  chips count them, so a session of today is in all three; `q` a case-blind substring of the first
  prompt or a keyword. OR within a key, AND across keys.
- Automated sessions (no user prompt) are left out unless `automated=show`; `hidden` is how many
  the other filters would have shown (0 when they are shown); hidden_here how many of those fall
  among the rows up to the end of this page in the list's order (the Overview's table counts these).
  without_header: how many of the
  sessions the filters keep have no stored header (header_built false).
- sort `started` (the default), `last` (the last message), `tokens` (fresh) or `messages`, dir
  `desc` (the default) or `asc`; ties fall to the start time, then the id, in the same direction.
  limit (default LIST_DEFAULT, 0 = all, at most LIMIT_MAX) and offset page the sorted list.
- The chips' counts, whatever the filters, over every session the list can show (the automated ones
  only when shown): `projects` by project (name null for none), most first, which are also the Project
  chips' values; statuses; with_tickets; with_subagents; started by band. `automated` counts every
  automated session.
- details: the first prompt as the stored header keeps it (its first HEADER_PROMPT_CHARS), slug,
  branch and keywords, the distiller's summary
  when there is one, the models of the main session's responses (most first), the subagents by type,
  files_changed (every path an Edit, Write, MultiEdit or NotebookEdit call named, with its count, in
  first-edit order; conversation_db.EDIT_TOOL_RE), the context meter (context, window,
  window_source), memory_in_context ([{id, type, importance, first_line}], all but id null when the entry is in no
  memory store; read through memory_db.entry_chain, which writes nothing, ruling R-D3; id is the stored
  text id, an id from before the text ids resolved to it (SIMP-D1-180), or the id as recorded when it
  names no entry; one entry once, in id order),
  recall_logged_since (the oldest row of the two records memory_in_context reads, recall_log and the
  memory_recall hook state; null when neither has one) and predates_recall_log (true only when
  neither holds a row for this session and it ended before recall_logged_since, or there is no
  record at all: nothing records what recall injected into it), and
  not_recorded: what the details cannot show because the history does not hold it, with why.
- events: `kind` a comma list of EVENT_KINDS; `tool` a comma list of tool names and `result` of
  ok, error and none (a tool call's own result: server/sessions.py), both only on tool rows; `call`
  the rows of one tool call (its use and its result), each with `raw`, the stored row's columns.
  sort `time` (the default: the session's order) or `tool` (the tool name, then time); dir `asc`
  (the default) or `desc`, so `dir=desc` reads a running session's newest rows first. offset and
  limit page the answer, so every row of a session of any length is reached a page at a time.
  counts (by kind), tools (calls by name) and results (calls by result) are over the whole session.
- No conversation_history.db: an empty list with `notice` saying so, and 404 for a session. A
  database from before the token measure: 503 with the brain's text (agent_usage.usage_not_ready).
"""

from datetime import datetime, timedelta, timezone

from server import sessions, spend
from server.app import Request, register
from server.routes.common import Fail, answers, capped_limit, fresh_resolver, int_param, memory_db

LIST_DEFAULT = 50
EVENTS_DEFAULT = 200
RUNNING_S = 120
SORTS = ("started", "last", "tokens", "messages")    # the first is the default
DIRS = ("desc", "asc")                       # desc is the default
STATUSES = ("running", "done")
STARTED = ("today", "7d", "30d", "older")
YES_NO = ("yes", "no")
RESULTS = ("ok", "error", "none")
EVENT_SORTS = ("time", "tool")
NO_PROJECT = "none"


def not_recorded() -> list[dict]:
    """What the details leave out because the history does not hold it, and why."""
    cut = sessions.conversation_ingest().TOOL_RESULT_CHARS
    return [
        {"field": "tests", "why": f"The history keeps no test result of its own, only each tool's output cut to "
                                  f"{cut} characters; the Tool calls tab shows the test commands that ran."},
        {"field": "diff", "why": "The history keeps the path of each edit, not the text it changed."},
    ]


def now() -> datetime:
    return datetime.now(timezone.utc)


def notice() -> str:
    return (f"No conversation history yet: {sessions.db_path()} does not exist. The brain's ingest creates it "
            "after each answer (simplex history ingest).")


def _ready() -> bool:
    """False when there is no database; Fail(503) when it is from before the token measure."""
    if not sessions.database_found():
        return False
    why = sessions.not_ready()
    if why:
        raise Fail(503, why)
    return True


def status_of(row: dict, at: datetime) -> str:
    ended = spend.instant(row.get("ended"))
    return "running" if ended is not None and (at - ended).total_seconds() < RUNNING_S else "done"


PUBLIC = ("id", "project", "title", "header_built", "automated", "started", "ended", "messages", "tool_calls", "tokens",
          "subagent_tokens", "total_tokens", "subagent_total_tokens", "subagents", "tickets", "files", "context",
          "window")


def started_bands(row: dict, at: datetime, tz: int) -> tuple[str, ...]:
    """The STARTED bands of the session's start, by the calendar days of the zone `tz` minutes behind UTC
    (Date.getTimezoneOffset): today is also within 7d and 30d; a start later than now is today."""
    t = spend.instant(row.get("started"))
    if t is None:
        return ()
    shift = timedelta(minutes=tz)
    local = at - shift
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0) + shift   # back in UTC
    if t >= midnight:
        return ("today", "7d", "30d")
    if t >= midnight - timedelta(days=6):
        return ("7d", "30d")
    if t >= midnight - timedelta(days=29):
        return ("30d",)
    return ("older",)


def _tz(q: dict) -> int:
    raw = (q.get("tz") or "").strip()
    try:
        value = int(raw) if raw else 0
    except ValueError:
        raise Fail(400, f"tz must be a whole number of minutes, not '{raw}'") from None
    if abs(value) > 24 * 60:
        raise Fail(400, f"tz must be within a day, not {value}")
    return value


def _yes_no(q: dict, key: str) -> str:
    value = q.get(key) or ""
    if value not in ("", *YES_NO):
        raise Fail(400, f"invalid {key} '{value}': yes or no")
    return value


def public(row: dict, at: datetime) -> dict:
    return {**{k: row[k] for k in PUBLIC}, "status": status_of(row, at)}


def _all_rows() -> list[dict]:
    return sessions.rows(fresh_resolver().get_all_projects())


def _list_of(q: dict, key: str, allowed: tuple | None = None) -> set[str]:
    values = {v.strip() for v in (q.get(key) or "").split(",") if v.strip()}
    if allowed is not None:
        bad = sorted(values - set(allowed))
        if bad:
            raise Fail(400, f"invalid {key} '{bad[0]}': one of {', '.join(allowed)}")
    return values


def _choice(q: dict, key: str, allowed: tuple) -> str:
    value = q.get(key) or allowed[0]
    if value not in allowed:
        raise Fail(400, f"invalid {key} '{value}': one of {', '.join(allowed)}")
    return value


def _matches(row: dict, needle: str) -> bool:
    """The needle in the first prompt or a keyword. A session with no prompt text (no stored header, or an
    automated run) is searched by its keywords only: its title is a placeholder, not words it holds."""
    prompt = row["prompt"] if row["header_built"] and not row["automated"] else ""
    return needle in prompt.lower() or any(needle in k.lower() for k in row["keywords"])


def sort_key(sort: str):
    if sort == "last":
        return lambda r: (r["ended"] or "", r["started"] or "", r["id"])
    if sort == "tokens":
        return lambda r: (r["tokens"], r["started"] or "", r["id"])
    if sort == "messages":
        return lambda r: (r["messages"], r["started"] or "", r["id"])
    return lambda r: (r["started"] or "", r["id"])


def project_counts(rows: list[dict]) -> list[dict]:
    counts: dict = {}
    for r in rows:
        counts[r["project"]] = counts.get(r["project"], 0) + 1
    return [{"name": n, "sessions": c} for n, c in sorted(counts.items(), key=lambda nc: (-nc[1], nc[0] is None, nc[0] or ""))]


@answers
def list_sessions(req: Request) -> tuple[int, dict]:
    q = req.query
    projects = _list_of(q, "project")
    statuses = _list_of(q, "status", STATUSES)
    bands = _list_of(q, "started", STARTED)
    tickets = _yes_no(q, "tickets")
    subagents = _yes_no(q, "subagents")
    automated = q.get("automated") or ""
    if automated not in ("", "show"):
        raise Fail(400, f"invalid automated '{automated}': show")
    tz = _tz(q)
    sort = _choice(q, "sort", SORTS)
    direction = _choice(q, "dir", DIRS)
    limit = capped_limit(q, LIST_DEFAULT)
    offset = int_param(q, "offset", 0)
    needle = (q.get("q") or "").strip().lower()
    if not _ready():
        return 200, {"sessions": [], "total": 0, "hidden": 0, "hidden_here": 0, "without_header": 0, "projects": [], "statuses": {"running": 0, "done": 0},
                     "with_tickets": 0, "with_subagents": 0, "started": {b: 0 for b in STARTED}, "automated": 0,
                     "notice": notice()}
    at = now()
    every = _all_rows()
    shown = every if automated else [r for r in every if not r["automated"]]
    passing = [r for r in every
               if (not projects or (r["project"] or NO_PROJECT) in projects)
               and (not statuses or status_of(r, at) in statuses)
               and (not bands or bands & set(started_bands(r, at, tz)))
               and (not tickets or bool(r["tickets"]) == (tickets == "yes"))
               and (not subagents or bool(r["subagents"]) == (subagents == "yes"))
               and (not needle or _matches(r, needle))]
    passing.sort(key=sort_key(sort), reverse=direction == "desc")
    kept = passing if automated else [r for r in passing if not r["automated"]]
    # the automated sessions hidden among the rows up to this page's last one (in the list's order)
    hidden_here, shown_n = 0, 0
    for r in passing:
        if shown_n >= offset + limit:
            break
        if r["automated"] and not automated:
            hidden_here += 1
        else:
            shown_n += 1
    running = sum(1 for r in shown if status_of(r, at) == "running")
    started = {b: 0 for b in STARTED}
    for r in shown:
        for b in started_bands(r, at, tz):
            started[b] += 1
    return 200, {"sessions": [public(r, at) for r in kept[offset:offset + limit]], "total": len(kept),
                 "hidden": len(passing) - len(kept), "hidden_here": hidden_here, "without_header": sum(1 for r in kept if not r["header_built"]),
                 "projects": project_counts(shown), "statuses": {"running": running, "done": len(shown) - running},
                 "with_tickets": sum(1 for r in shown if r["tickets"]),
                 "with_subagents": sum(1 for r in shown if r["subagents"]), "started": started,
                 "automated": sum(1 for r in every if r["automated"]), "notice": None}


def _row_or_404(session_id: str) -> dict:
    if _ready():
        for r in _all_rows():
            if r["id"] == session_id:
                return r
    raise Fail(404, f"unknown session '{session_id}'")


def first_line(text: str) -> str:
    return next((line.strip() for line in (text or "").splitlines() if line.strip()), "")


def memory_rows(session_id: str) -> list[dict]:
    ids = sessions.memory_in_context(session_id)
    if not ids:
        return []
    mdb = memory_db()
    found = bool(mdb.store_files())   # memory_db's combined connection would create a missing file
    out: dict[str, dict] = {}
    for i in ids:
        chain = mdb.entry_chain(i) if found else {"success": False}
        entry = chain.get("entry") if chain.get("success") else None
        shown = entry["id"] if entry else i
        out.setdefault(shown, {"id": shown, "type": entry.get("type") if entry else None,
                               "importance": entry.get("importance") if entry else None,
                               "first_line": first_line(entry.get("content") or "") if entry else None})
    return [out[k] for k in sorted(out)]


@answers
def get_session(req: Request) -> tuple[int, dict]:
    row = _row_or_404(req.params["id"])
    d = sessions.detail(row)
    record = sessions.recall_record(row["id"])
    first, ended = spend.instant(record["since"]), spend.instant(row["ended"])
    predates = not record["recorded"] and (first is None or (ended is not None and ended < first))
    since = record["since"]
    return 200, {"session": public(row, now()), "details": {
        "prompt": row["prompt"], "slug": d["slug"], "branch": row["branch"], "keywords": row["keywords"],
        "summary": d["summary"], "summary_source": d["summary_source"],
        "models": d["models"], "subagents": d["subagents"], "files_changed": d["files_changed"],
        "context": row["context"], "window": row["window"], "window_source": sessions.WINDOW_SOURCE,
        "memory_in_context": memory_rows(row["id"]),
        "recall_logged_since": since, "predates_recall_log": predates,
        "not_recorded": not_recorded(),
    }}


@answers
def get_events(req: Request) -> tuple[int, dict]:
    q = req.query
    kinds = _list_of(q, "kind", sessions.EVENT_KINDS)
    tools = _list_of(q, "tool")
    results = _list_of(q, "result", RESULTS)
    sort = _choice(q, "sort", EVENT_SORTS)
    direction = _choice(q, "dir", ("asc", "desc"))
    call = (q.get("call") or "").strip()
    limit = capped_limit(q, EVENTS_DEFAULT)
    offset = int_param(q, "offset", 0)
    row = _row_or_404(req.params["id"])
    every = sessions.events(row["id"])
    counts = {k: 0 for k in sessions.EVENT_KINDS}
    by_tool: dict[str, int] = {}
    by_result = {r: 0 for r in RESULTS}
    for e in every:
        counts[e["kind"]] += 1
        if e["kind"] == "tool":
            by_tool[e["tool"]] = by_tool.get(e["tool"], 0) + 1
            by_result[e["result"]] += 1
    kept = [e for e in every if (not kinds or e["kind"] in kinds) and (not call or e["call"] == call)
            and (not tools or (e["kind"] == "tool" and e["tool"] in tools))
            and (not results or (e["kind"] == "tool" and e["result"] in results))]
    key = (lambda e: (e["tool"] or "", e["n"])) if sort == "tool" else (lambda e: e["n"])
    kept = sorted(kept, key=key, reverse=direction == "desc")
    shown = [{k: v for k, v in e.items() if k != "raw" or call} for e in kept[offset:offset + limit]]
    return 200, {"events": shown, "total": len(kept), "counts": counts,
                 "tools": dict(sorted(by_tool.items(), key=lambda kv: (-kv[1], kv[0]))), "results": by_result,
                 "offset": offset}


register("GET", "/api/sessions", list_sessions)
register("GET", "/api/sessions/:id", get_session)
register("GET", "/api/sessions/:id/events", get_events)
