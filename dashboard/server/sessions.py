"""The brain's sessions, read from its conversation_history.db and never written (DASH-D1-030,
DASH-D1-033).

    rows(projects) -> [Row]                 every session, newest first
    detail(row) -> dict                     one session's details (row: one of rows())
    events(session_id) -> [Event]           every stored transcript row of the session, mapped
    memory_in_context(session_id) -> [ids]  the memories recall injected into the session
    not_ready() -> str | None               agent_usage.usage_not_ready(): a database from before the token measure
    database_found() -> bool
    clear_cache()

Row = {id, project, title, header_built, automated, started, ended, messages, tool_calls, tokens, subagent_tokens,
       total_tokens, subagent_total_tokens, subagents, tickets, files, context, window, keywords};
       status (running or done) is the caller's, from `ended`.
Event = {n, at, kind, text, id, call, tool, result}

- Every query runs read-only through agent_usage._usage (mode=ro on conversation_db.DB_PATH) or
  agent_usage._rows (mode=ro on hook_state.DB_PATH, an absent file or table an empty answer).
  conversation_db.get_connection() and hook_state.get_connection() are never called: both create
  the file and migrate it.
- tokens: the fresh tokens, input + cache write + output (spend.FRESH_COLUMNS: no cache reads), of
  every API response counted once (message_usage.counted = 1), main session and subagents together:
  the measure the Issues screen's spend uses (ruling R-D30, as amended). total_tokens: the same with
  cache reads, `simplex cost`'s total for the session (conversation_db.USAGE_TOTAL_SQL).
  subagent_tokens and subagent_total_tokens: the two over the subagents' rows; subagents: how many.
- automated: the session has no user prompt (its stored header says `(no user prompt)`): every user
  text row is one the harness wrote, as in an automated run (a security review started by a hook).
- header_built: false for a session ingested before the brain stored headers (sessions.header NULL)
  and not rebuilt since (`simplex history ingest --rebuild-headers`, a brain write this server never
  makes): its title is NO_HEADER, its tickets and files empty, and it is not counted as automated.
- title, tickets, files: the stored header, read by spend.header_parts (conversation_db.build_session_header:
  `<first prompt>[ · tickets: a, b][ · edited: x, y]`), so tickets are the ids its messages mention (at most
  HEADER_MAX_TICKETS) and files the base names its edit tool calls name (at most HEADER_MAX_FILES).
  The title is the first prompt cut to TITLE_CHARS; `(no user prompt)` when the session has none.
- context: the largest single main-session response's input + cache write + cache read (the size of
  the context that response was sent with). window: the context window, which the history does not
  record: WINDOW_DEFAULT (200k, the size the brain's statusline assumes when Claude Code reports
  none, scripts/statusline.sh), or WINDOW_LARGE (1M) once a response was larger than that, since no
  response can exceed its window. WINDOW_SOURCE says so.
- project: the session's launch folder, else its branch (project_of).
- Event kinds: a tool_use row is `tool`; a tool_result row `error` when the ingester stored it as
  `[tool_result ERROR: ...]` (the call's is_error), else `ok`; a user text row the harness wrote
  (conversation_db.is_harness_row: a task notification, a command echo, an interruption, hook
  feedback) `warn`, any other user text `user`; assistant text `agent`. `call` is the tool call's
  block id for the tool rows (the ingester stores both rows of a call as `<record uuid>#<block id>`),
  null otherwise. tool: the tool's name, read from the row's `[tool_use: <name>]` or `[tool_result:
  <name>]` / `[tool_result ERROR: <name>]` label (null on other rows). result, on a tool_use row: its
  call's result, `error` when a result row of the call is an error, `ok` when one is stored, `none`
  when no result row is stored (the call was cut off, or its result is not ingested yet); null on
  other rows. Rows come in the brain's order: sequence_num, then timestamp.
- Caching: rows() and the per-session reads are kept while conversation_history.db (and its -wal)
  keep their size and modification time. Any ingest changes one of them, and the Stop hook ingests
  after every answer of any Claude session, so while one runs everything is read again after each
  answer (about 40 ms for the list on D1); the cache saves the reads between ingests (the 5 s polls).
  Up to SESSION_CACHE sessions are kept.
"""

import json
import os
import re
import threading
from pathlib import Path

from server import brain, spend

TITLE_CHARS = 120
WINDOW_DEFAULT = 200_000
WINDOW_LARGE = 1_000_000
WINDOW_SOURCE = ("The context window is not recorded in the conversation history: 200k is the size the brain's "
                 "statusline assumes when Claude Code reports none (scripts/statusline.sh), and 1M once a "
                 "response was larger than 200k, which only the 1M window allows.")
SESSION_CACHE = 16
EVENT_KINDS = ("user", "agent", "tool", "ok", "warn", "error")
NO_PROMPT = "(no user prompt)"
NO_HEADER = "(no stored header)"

_lock = threading.Lock()
_rows_cache: dict = {}                     # {"key": (signature, projects key), "rows": [...]}
_session_cache: dict[tuple, dict] = {}     # (what, session id, signature) -> value


def agent_usage():
    return spend.agent_usage()


def conversation_ingest():
    """The ingester, by the route memory_tree._conversation_modules() takes (the bare module)."""
    brain.ensure_importable()
    from memory import memory_tree
    return memory_tree._conversation_modules()[0]


def db_path() -> Path:
    return Path(agent_usage().conversation_db.DB_PATH)


def database_found() -> bool:
    return db_path().is_file()


def not_ready() -> str | None:
    return agent_usage().usage_not_ready()


def clear_cache() -> None:
    with _lock:
        _rows_cache.clear()
        _session_cache.clear()


def signature() -> tuple:
    """The database file's and its -wal's size and modification time: any write changes one."""
    out = []
    for p in (db_path(), Path(str(db_path()) + "-wal")):
        try:
            st = os.stat(p)
            out.append((st.st_size, st.st_mtime_ns))
        except OSError:
            out.append(None)
    return tuple(out)


def _q(sql: str, params: tuple = ()) -> list[dict]:
    return agent_usage()._usage(sql, params)


# -- the header

def title_of(prompt: str) -> str:
    prompt = prompt.strip() or NO_PROMPT
    return prompt if len(prompt) <= TITLE_CHARS else prompt[:TITLE_CHARS - 1].rstrip() + "…"


def window_of(context: int | None) -> int:
    return WINDOW_LARGE if context and context > WINDOW_DEFAULT else WINDOW_DEFAULT


# -- the project of a session

def folder_keys(projects: list[dict]) -> dict[str, str]:
    """{ingest_state.source_dir: project name}: the key the ingester gives the transcript folder Claude
    Code names after a launch folder (conversation_ingest._dir_key of _path_to_claude_slug(path))."""
    ingest = conversation_ingest()
    keys: dict[str, str] = {}
    for p in projects:
        try:
            folder = ingest._path_to_claude_slug(Path(p["path"]).expanduser())
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if folder is not None:
            keys[ingest._dir_key(str(folder / "x.jsonl"))] = p["name"]
    return keys


def project_of(folder_project: str | None, branch: str | None, branches: dict[str, str]) -> str | None:
    """The project a session worked on.

    - Launched in a registered project's folder other than the brain's: that project.
    - Launched in the brain (simplex_mind), where the active project is the brain's branch (the
      brain's own rule, project_resolver.get_active_project): the project whose `branch:` the session
      was on, else simplex_mind.
    - Launch folder not recorded (a row ingested before the ingester kept it): the project whose
      `branch:` the session was on, else None. `branches` holds no brain branch, since master or
      develop says nothing about which repository it was.
    """
    if folder_project and folder_project != "simplex_mind":
        return folder_project
    by_branch = branches.get(branch or "")
    if folder_project == "simplex_mind":
        return by_branch or "simplex_mind"
    return by_branch


def _projects_key(projects: list[dict]) -> tuple:
    return tuple(sorted((p["name"], str(p.get("path")), str(p.get("branch"))) for p in projects))


# -- the list

def _read_rows(projects: list[dict]) -> list[dict]:
    cdb = agent_usage().conversation_db
    total = cdb.USAGE_TOTAL_SQL
    fresh = " + ".join(spend.FRESH_COLUMNS)
    context = "input_tokens + cache_creation_tokens + cache_read_tokens"
    sessions = _q("SELECT session_id, source_file, git_branch, first_message_at, last_message_at, message_count, "
                  "header, keywords FROM sessions")
    tools = {r["session_id"]: r["n"] for r in _q(
        "SELECT session_id, COUNT(*) AS n FROM messages WHERE kind = 'tool_use' GROUP BY session_id")}
    usage = {r["session_id"]: r for r in _q(f"""
        SELECT session_id,
               COALESCE(SUM({fresh}), 0) AS tokens,
               COALESCE(SUM(CASE WHEN agent_id IS NOT NULL THEN {fresh} ELSE 0 END), 0) AS subagent_tokens,
               COALESCE(SUM({total}), 0) AS total_tokens,
               COALESCE(SUM(CASE WHEN agent_id IS NOT NULL THEN {total} ELSE 0 END), 0) AS subagent_total_tokens,
               COUNT(DISTINCT agent_id) AS subagents,
               MAX(CASE WHEN agent_id IS NULL THEN {context} END) AS context
        FROM message_usage WHERE counted = 1 GROUP BY session_id""")}
    folders: dict[str, set] = {}
    for r in _q("SELECT file_name, source_dir FROM ingest_state"):
        folders.setdefault(r["file_name"], set()).add(r["source_dir"] or "")
    keys = folder_keys(projects)
    branches = {p["branch"]: p["name"] for p in projects if p.get("branch") and p["name"] != "simplex_mind"}
    out = []
    for s in sessions:
        sid = s["session_id"]
        prompt, tickets, files = spend.header_parts(s["header"])
        folder = next((keys[k] for k in folders.get(s["source_file"] or "", ()) if k in keys), None)
        use = usage.get(sid, {})
        ctx = use.get("context")
        try:
            keywords = [str(k) for k in json.loads(s["keywords"] or "[]")]
        except (ValueError, TypeError):
            keywords = []
        out.append({
            "id": sid,
            "project": project_of(folder, s["git_branch"], branches),
            "title": title_of(prompt) if s["header"] is not None else NO_HEADER,
            "header_built": s["header"] is not None,
            "automated": s["header"] is not None and prompt.strip() in ("", NO_PROMPT),
            "started": s["first_message_at"],
            "ended": s["last_message_at"],
            "messages": s["message_count"] or 0,
            "tool_calls": tools.get(sid, 0),
            "tokens": use.get("tokens", 0),
            "subagent_tokens": use.get("subagent_tokens", 0),
            "total_tokens": use.get("total_tokens", 0),
            "subagent_total_tokens": use.get("subagent_total_tokens", 0),
            "subagents": use.get("subagents", 0),
            "tickets": tickets,
            "files": files,
            "context": ctx or 0,
            "window": window_of(ctx),
            "branch": s["git_branch"],
            "prompt": (prompt.strip() or NO_PROMPT) if s["header"] is not None else NO_HEADER,
            "keywords": keywords,
        })
    out.sort(key=lambda r: (r["started"] or "", r["id"]), reverse=True)
    return out


def rows(projects: list[dict]) -> list[dict]:
    """Every session (_read_rows), read again only when the database or the registered projects changed."""
    key = (signature(), _projects_key(projects))
    with _lock:
        if _rows_cache.get("key") == key:
            return _rows_cache["rows"]
    value = _read_rows(projects)
    with _lock:
        _rows_cache["key"] = key
        _rows_cache["rows"] = value
    return value


# -- one session

def _cached(what: str, session_id: str, read):
    key = (what, session_id, signature())
    with _lock:
        if key in _session_cache:
            return _session_cache[key]
    value = read()
    with _lock:
        while len(_session_cache) >= SESSION_CACHE:
            _session_cache.pop(next(iter(_session_cache)))
        _session_cache[key] = value
    return value


def _read_detail(row: dict) -> dict:
    au = agent_usage()
    cdb = au.conversation_db
    sid = row["id"]
    total = cdb.USAGE_TOTAL_SQL
    fresh = " + ".join(spend.FRESH_COLUMNS)
    head = _q("SELECT slug, summary, summary_source FROM sessions WHERE session_id = ?", (sid,))
    head = head[0] if head else {}
    models = _q("SELECT model, COUNT(*) AS responses FROM message_usage WHERE counted = 1 AND agent_id IS NULL "
                "AND session_id = ? AND model IS NOT NULL AND model != '<synthetic>' "
                "GROUP BY model ORDER BY responses DESC, model", (sid,))
    subagents = _q(f"""
        SELECT COALESCE(agent_type, '(type not recorded)') AS type, COUNT(DISTINCT agent_id) AS agents,
               COALESCE(SUM({fresh}), 0) AS tokens, COALESCE(SUM({total}), 0) AS total_tokens
        FROM message_usage WHERE counted = 1 AND agent_id IS NOT NULL AND session_id = ?
        GROUP BY 1 ORDER BY tokens DESC, 1""", (sid,))
    edited: dict[str, int] = {}
    for r in _q("SELECT content FROM messages WHERE session_id = ? AND kind = 'tool_use' "
                "ORDER BY sequence_num, timestamp", (sid,)):
        m = cdb.EDIT_TOOL_RE.match(r["content"] or "")
        if m:
            edited[m.group(1)] = edited.get(m.group(1), 0) + 1
    return {
        "slug": head.get("slug"),
        "summary": head.get("summary"),
        "summary_source": head.get("summary_source"),
        "models": models,
        "subagents": subagents,
        "files_changed": [{"path": p, "edits": n} for p, n in edited.items()],
    }


def detail(row: dict) -> dict:
    return _cached("detail", row["id"], lambda: _read_detail(row))


def event_kind(cdb, role: str, kind: str, content: str) -> str:
    if kind == "tool_use":
        return "tool"
    if kind == "tool_result":
        return "error" if content.startswith("[tool_result ERROR") else "ok"
    if role == "user":
        return "warn" if cdb.is_harness_row(content) else "user"
    return "agent"


def call_of(uuid: str, kind: str) -> str | None:
    """The tool call's block id: the part of a tool row's uuid after `#` (`<record uuid>#<block id>`)."""
    if kind not in ("tool_use", "tool_result") or "#" not in uuid:
        return None
    block = uuid.split("#", 1)[1]
    return None if block.startswith((kind + "-", "tool_use-", "tool_result-")) else block


TOOL_LABEL = re.compile(r"^\[tool_(?:use|result|result ERROR): ([^\]]+)\]")


def _read_events(session_id: str) -> list[dict]:
    cdb = agent_usage().conversation_db
    out = []
    for n, r in enumerate(_q("SELECT uuid, parent_uuid, role, kind, content, timestamp, sequence_num, git_branch "
                             "FROM messages WHERE session_id = ? ORDER BY sequence_num, timestamp", (session_id,))):
        content = r["content"] or ""
        kind = event_kind(cdb, r["role"], r["kind"] or "text", content)
        label = TOOL_LABEL.match(content) if kind in ("tool", "ok", "error") else None
        out.append({"n": n, "at": r["timestamp"], "kind": kind, "text": content, "id": r["uuid"],
                    "call": call_of(r["uuid"], r["kind"] or "text"), "tool": label.group(1) if label else None,
                    "result": None, "raw": r})
    outcome: dict[str, str] = {}
    for e in out:
        if e["kind"] in ("ok", "error") and e["call"] and outcome.get(e["call"]) != "error":
            outcome[e["call"]] = e["kind"]
    for e in out:
        if e["kind"] == "tool":
            e["result"] = outcome.get(e["call"] or "", "none")
    return out


def events(session_id: str) -> list[dict]:
    """Every stored row of the session as an Event, with `raw` (the stored columns) kept for the caller."""
    return _cached("events", session_id, lambda: _read_events(session_id))


# -- memory in context

def _ids(raw) -> set[str]:
    """The ids of one stored injected list, as text: the brain's text ids, and the whole numbers rows
    written before them hold (SIMP-D1-180), which the route resolves."""
    try:
        value = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return set()
    if isinstance(value, dict):
        value = value.get("injected")
    if not isinstance(value, list):
        return set()
    return {str(v).strip() for v in value
            if (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, str) and v.strip())}


def memory_in_context(session_id: str) -> list[str]:
    """The memory ids recall injected into the session, each injection marked `[memory-recall: <id>]`:
    what recall_miss.shown_ids() reads (the memory_recall hook's session state and every recall_log row
    of the session), here on a read-only connection to hooks.db, as stored (text ids, or the whole
    numbers of rows from before them). The conversation history does not store the injected context
    itself."""
    au = agent_usage()
    path = au.hook_state.DB_PATH
    found: set[str] = set()
    for r in au._rows(path, "SELECT injected FROM recall_log WHERE session_id = ?", (session_id,)):
        found |= _ids(r["injected"])
    for r in au._rows(path, "SELECT state FROM hook_session_state WHERE session_id = ? AND hook = 'memory_recall'",
                      (session_id,)):
        found |= _ids(r["state"])
    return sorted(found)


def recall_record(session_id: str) -> dict:
    """{recorded, since}: whether hooks.db holds a record of what recall injected into the session (a
    recall_log row or a memory_recall state row for it: the two sources memory_in_context reads), and
    since, the oldest of either (UTC `YYYY-MM-DD HH:MM:SS`), or None when neither table has a row.

    The state row is the hook's whole once-per-session set and is not pruned; recall_log keeps
    RETENTION_DAYS (90) of rows. A session with neither, that ended before `since`, predates the record."""
    au = agent_usage()
    path = au.hook_state.DB_PATH
    sources = (("recall_log", "created_at", ""), ("hook_session_state", "updated_at", " AND hook = 'memory_recall'"))
    recorded, firsts = False, []
    for table, column, where in sources:   # each on its own: a missing table is an empty answer, not a failure
        rows = au._rows(path, f"SELECT COUNT(*) AS n FROM {table} WHERE session_id = ?{where}", (session_id,))
        recorded = recorded or bool(rows and rows[0]["n"])
        rows = au._rows(path, f"SELECT MIN({column}) AS first FROM {table} WHERE 1 = 1{where}")
        if rows and rows[0]["first"]:
            firsts.append(rows[0]["first"])
    known = [t for t in firsts if spend.instant(t) is not None]
    since = min(known, key=spend.instant) if known else None
    return {"recorded": recorded, "since": since}
