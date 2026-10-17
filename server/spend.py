"""What an issue cost, and the sessions that worked on it (DASH-D1-010, rulings R-D30 as amended and
R-D32), read from the brain's conversation_history.db and never written.

    of_ticket(ticket_id, prefixes) -> {tokens, main_tokens, subagent_tokens, sessions: [Session]}
                                        cached CACHE_S per ticket
    clear_cache()
    instant(text) -> datetime | None    a brain or capture time as an aware UTC datetime
    iso(dt) -> str                      `YYYY-MM-DDTHH:MM:SSZ`

Session = {session, first_at, tokens, shared_with, prompt, files}, oldest first.

- Tokens are fresh tokens: input + cache creation + output (FRESH_COLUMNS), never cache reads,
  counted once per API response (message_usage.counted = 1).
- A session mentions a ticket in its user prompts or agent text: a stored message of kind `text`
  (not `tool_use`, not `tool_result`) that, for a user row, is not one the harness wrote
  (conversation_db.is_harness_row: task notifications, command echoes, reminders). The sessions of
  a ticket are those with such a message holding its id as a phrase (the FTS match
  agent_usage.cost_of_ticket uses, so ALPH-T9-001 does not match ALPH-T9-0011), also those with no
  usage recorded.
- R-D32: a session's fresh main tokens are split evenly among the tickets it mentions: the ids
  conversation_db.TICKET_RE finds in those same messages whose prefix (the part before the first
  `-`) is in `prefixes`, the registered projects' ticket prefixes and SIMP (the caller's; a string
  such as ISO-8601-1 takes no share), the ticket itself always among them. Session.tokens is the
  ticket's share (rounded), shared_with the number of tickets it was split among.
  main_tokens = the sum of the shares (rounded once); subagent_tokens = the fresh tokens of the
  subagents whose brief names the ticket (agent_usage.cost_of_ticket's per-agent-type sums, its
  `agents`); tokens = the two together. The figures are cached per ticket, whatever prefixes a
  later call passes, until CACHE_S have passed.
- A session's ticket ids (every TICKET_RE id, before the prefix filter) are read once and kept (not
  only CACHE_S) until the session's text rows change: they are keyed by their count and highest
  rowid (query VERSIONS), so a running session is read again when it grows, and the list's tickets
  share one read per session.
- The queries of this module's own, each run read-only through agent_usage._usage (mode=ro; an
  absent database is an empty answer):
    MENTIONS   SELECT m.session_id, m.role, substr(m.content, 1, 200) FROM messages m JOIN messages_fts f
               ON m.rowid = f.rowid WHERE messages_fts MATCH <phrase> AND m.kind = 'text'
    FRESH      SELECT session_id, MIN(timestamp), SUM(input + cache creation + output) FROM message_usage
               WHERE counted = 1 AND agent_id IS NULL AND session_id IN (...) GROUP BY session_id
    SESSIONS   SELECT session_id, first_message_at, header FROM sessions WHERE session_id IN (...)
    VERSIONS   SELECT session_id, COUNT(*), MAX(rowid) FROM messages WHERE kind = 'text'
               AND session_id IN (...) GROUP BY session_id
    TEXTS      SELECT session_id, role, content FROM messages WHERE kind = 'text' AND session_id IN (...)
               (only for the sessions whose VERSIONS key changed)
  prompt is the header's first prompt (header_parts, the one parse of
  conversation_db.build_session_header's `<first prompt>[ · tickets: ...][ · edited: a, b]`), cut to HEADER_PROMPT_CHARS; files are its edited files (base
  names, as the header keeps them). first_at is the session's first message, else its first usage
  time.
- An absent conversation database is zero spend: no tokens, no sessions. A database written before
  the token measure (agent_usage.usage_not_ready()) raises NotReady with the brain's text, and
  nothing is cached.
- conversation_db.get_connection() is never called: it creates the file and migrates it.
"""

import threading
import time
from datetime import datetime, timezone

from server import brain

CACHE_S = 60
HEADER_PROMPT_CHARS = 200
TICKETS_PART = " · tickets: "
EDITED_PART = " · edited: "
_CHUNK = 500   # session ids per IN (...) query, as cost_of_ticket chunks them
FRESH_COLUMNS = ("input_tokens", "cache_creation_tokens", "output_tokens")   # conversation_db.USAGE_COLUMNS less cache reads

_cache: dict[str, tuple[float, dict]] = {}
_cache_lock = threading.Lock()
_tickets_of: dict[str, tuple[tuple, frozenset]] = {}   # session id -> (VERSIONS key, tickets it mentions)


class NotReady(RuntimeError):
    pass


def agent_usage():
    brain.ensure_importable()
    import agent_usage
    return agent_usage


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()
        _tickets_of.clear()


def instant(text) -> datetime | None:
    """`YYYY-MM-DD HH:MM:SS` (tickets.db) or ISO 8601 with Z, an offset or neither (conversation
    history, captures), as an aware UTC datetime; a time with no zone is UTC. None when unreadable."""
    if not isinstance(text, str) or not text.strip():
        return None
    raw = text.strip().replace(" ", "T", 1)
    if raw.endswith(("Z", "z")):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def header_parts(header: str | None) -> tuple[str, list[str], list[str]]:
    """(first prompt, tickets, edited files) of a sessions.header, the one parse of the brain's header format
    (conversation_db.build_session_header: `<first prompt>[ · tickets: a, b][ · edited: x, y]`); the
    Sessions page reads it too (server/sessions.py)."""
    head = header or ""
    files: list[str] = []
    tickets: list[str] = []
    i = head.rfind(EDITED_PART)
    if i >= 0:
        files = [f for f in head[i + len(EDITED_PART):].split(", ") if f]
        head = head[:i]
    j = head.rfind(TICKETS_PART)
    if j >= 0:
        tickets = [t for t in head[j + len(TICKETS_PART):].split(", ") if t]
        head = head[:j]
    return head, tickets, files


def split_header(header: str | None) -> tuple[str, list[str]]:
    """(first prompt cut to HEADER_PROMPT_CHARS, edited files) of a sessions.header (header_parts)."""
    prompt, _, files = header_parts(header)
    return prompt[:HEADER_PROMPT_CHARS], files


def _in(ids: list[str], sql: str, params: tuple = ()) -> list[dict]:
    """`sql` (holding `{marks}` where the IN list goes) over `ids` in chunks, read-only."""
    au = agent_usage()
    rows: list[dict] = []
    for k in range(0, len(ids), _CHUNK):
        chunk = ids[k:k + _CHUNK]
        rows.extend(au._usage(sql.format(marks=",".join("?" * len(chunk))), params + tuple(chunk)))
    return rows


def _spoken(cdb, role: str, content: str) -> bool:
    """A user prompt or agent text, not a row the harness wrote."""
    return role != "user" or not cdb.is_harness_row(content)


def ticket_sets(ids: list[str]) -> dict[str, frozenset]:
    """{session: the ticket ids its user prompts and agent text mention}, read again only for a
    session whose text rows changed since (VERSIONS)."""
    au = agent_usage()
    cdb = au.conversation_db
    versions = {r["session_id"]: (r["n"], r["last"]) for r in _in(
        ids, "SELECT session_id, COUNT(*) AS n, MAX(rowid) AS last FROM messages "
             "WHERE kind = 'text' AND session_id IN ({marks}) GROUP BY session_id")}
    with _cache_lock:
        known = {sid: hit[1] for sid in ids if (hit := _tickets_of.get(sid)) and hit[0] == versions.get(sid)}
    stale = [sid for sid in ids if sid not in known]
    found: dict[str, set] = {sid: set() for sid in stale}
    for r in _in(stale, "SELECT session_id, role, content FROM messages WHERE kind = 'text' "
                        "AND session_id IN ({marks})"):
        if _spoken(cdb, r["role"], r["content"]):
            found[r["session_id"]].update(cdb.TICKET_RE.findall(r["content"] or ""))
    with _cache_lock:
        for sid in stale:
            known[sid] = frozenset(found[sid])
            _tickets_of[sid] = (versions.get(sid), known[sid])
    return known


def prefix(ticket_id: str) -> str:
    return ticket_id.split("-", 1)[0]


def _read(ticket_id: str, prefixes: frozenset) -> dict:
    au = agent_usage()
    cdb = au.conversation_db
    not_ready = au.usage_not_ready()
    if not_ready:
        raise NotReady(not_ready)
    phrase = '"' + ticket_id.replace('"', '""') + '"'
    mentions = au._usage("SELECT m.session_id AS session_id, m.role AS role, substr(m.content, 1, 200) AS head "
                         "FROM messages m JOIN messages_fts f ON m.rowid = f.rowid "
                         "WHERE messages_fts MATCH ? AND m.kind = 'text'", (phrase,))
    ids = sorted({r["session_id"] for r in mentions if _spoken(cdb, r["role"], r["head"])})
    fresh_sql = " + ".join(FRESH_COLUMNS)
    used = {r["session_id"]: r for r in _in(ids, f"""
        SELECT session_id, MIN(timestamp) AS first_at, COALESCE(SUM({fresh_sql}), 0) AS tokens
        FROM message_usage WHERE counted = 1 AND agent_id IS NULL AND session_id IN ({{marks}})
        GROUP BY session_id""")}
    rows = {r["session_id"]: r for r in _in(
        ids, "SELECT session_id, first_message_at, header FROM sessions WHERE session_id IN ({marks})")}
    tickets = ticket_sets(ids)
    sessions, total = [], 0.0
    for sid in ids:
        row, use = rows.get(sid, {}), used.get(sid, {})
        prompt, files = split_header(row.get("header"))
        among = len({t for t in tickets.get(sid, frozenset()) if prefix(t) in prefixes} | {ticket_id})
        share = use.get("tokens", 0) / among
        total += share
        sessions.append({"session": sid, "first_at": row.get("first_message_at") or use.get("first_at"),
                         "tokens": round(share), "shared_with": among, "prompt": prompt, "files": files})
    sessions.sort(key=lambda x: (x["first_at"] or "", x["session"]))
    agents = au.cost_of_ticket(ticket_id)["agents"]
    subagent = sum(a[c] for a in agents for c in FRESH_COLUMNS)
    return {"tokens": subagent + round(total), "main_tokens": round(total), "subagent_tokens": subagent,
            "sessions": sessions}


def of_ticket(ticket_id: str, prefixes: frozenset) -> dict:
    """_read(ticket_id), read again only once CACHE_S have passed since the last read of that ticket."""
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(ticket_id)
        if hit and now - hit[0] < CACHE_S:
            return hit[1]
    value = _read(ticket_id, prefixes)
    with _cache_lock:
        _cache[ticket_id] = (now, value)
    return value
