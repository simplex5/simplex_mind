"""
Tool: Recall Miss (SIMP-L3-030)
Purpose: Record that a memory should have been shown at a prompt and was not,
         so recall can be measured. Every path that logs a miss goes through
         record_miss(): `simplex memory miss` by hand, and memory_write when a
         write re-records a fact recall never showed this session.

A miss is one hooks.db recall_misses row per (session, memory), pointing at
the recall_log row of the prompt that should have shown it.
`simplex memory explain --eval` replays every miss.

Usage:
    simplex memory miss 163                       # this session (CLAUDE_CODE_SESSION_ID)
    simplex memory miss 163 --session 5a2dd641 --prompt-id 42
    simplex memory miss 163 --session 5a2dd641 --at "2026-10-15 18:42:12"
    simplex memory miss --list [--json]

Without --prompt-id or --at the prompt is the session's latest recall_log row
that did not show the memory: run right after the user's correction, the latest
row is the correction itself, which often did show it.
--at builds the row from conversation_history.db for a prompt older than the log.

Exit codes: 0 recorded (or already recorded), 1 refused, 2 usage.
"""

import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from . import hook_state, memory_db
    from .memory_recall import sanitize_session_id
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hook_state
    import memory_db
    from memory_recall import sanitize_session_id

SESSION_ENV = "CLAUDE_CODE_SESSION_ID"
AT_MESSAGE_SECONDS = 2   # --at: the user message must lie this close to the given time
AT_EVENT_SECONDS = 5     # ...and the memory_recall event this close to the message
_HOOKS_TS = "%Y-%m-%d %H:%M:%S"
_VERDICT_ID = re.compile(r"^\s*#(\d+)")


def _conversation_db():
    """conversation_db by the same import route the distiller uses (lazy: the
    memory_write path never needs it)."""
    conv_dir = str(Path(__file__).resolve().parents[1] / "conversation")
    if conv_dir not in sys.path:
        sys.path.insert(0, conv_dir)
    import conversation_db
    return conversation_db


def scope_for_branch(branch):
    """The recall scope a simplex_mind branch stood for: the projects.yaml
    project whose branch it is, else 'global' (master, develop, unmapped)."""
    try:
        from .. import project_resolver
    except ImportError:
        import project_resolver
    for cfg in project_resolver.load_projects().values():
        if branch and cfg.get("branch") == branch:
            return cfg.get("name") or "global"
    return "global"


def _branch_near(rows, at: datetime):
    """git_branch of the (timestamp, git_branch) row nearest `at`, or None."""
    best = None
    for ts_text, branch in rows:
        ts = _parse_ts(ts_text)
        if ts is not None and branch:
            gap = abs((ts - at).total_seconds())
            if best is None or gap < best[0]:
                best = (gap, branch)
    return best[1] if best else None


def session_scope_at(session_id: str, created_at: str):
    """The scope a session was in at `created_at` (a hooks.db time), from the
    git_branch of its conversation_history.db message nearest that time;
    None when the history has no such message. Read-only."""
    at = _parse_ts(created_at)
    cdb = _conversation_db()
    db = Path(cdb.DB_PATH)
    if at is None or not session_id or not db.exists():
        return None
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT timestamp, git_branch FROM messages WHERE session_id = ? "
                           "AND git_branch IS NOT NULL AND git_branch != ''", (session_id,)).fetchall()
    finally:
        con.close()
    branch = _branch_near(rows, at)
    return scope_for_branch(branch) if branch else None


def record_miss(entry_id: int, session_id: str, recall_log_id, detected_by: str) -> dict:
    """Insert one recall_misses row. A second miss for the same (session,
    entry) is not a new row: the existing one comes back with existing=True."""
    conn = hook_state.get_connection()
    try:
        cur = conn.execute(
            "INSERT OR IGNORE INTO recall_misses (session_id, recall_log_id, entry_id, detected_by) "
            "VALUES (?, ?, ?, ?)", (session_id, recall_log_id, int(entry_id), detected_by))
        conn.commit()
        row = conn.execute("SELECT * FROM recall_misses WHERE session_id = ? AND entry_id = ?",
                           (session_id, int(entry_id))).fetchone()
    finally:
        conn.close()
    return {**dict(row), "existing": cur.rowcount == 0}


def shown_ids(session_id: str) -> set:
    """Every entry recall showed in the session: the hook's injected state plus
    every recall_log row's injected ids."""
    state = hook_state.get_state("memory_recall", session_id, default={}) or {}
    shown = set(state.get("injected", []))
    conn = hook_state.get_connection()
    try:
        for r in conn.execute("SELECT injected FROM recall_log WHERE session_id = ?", (session_id,)):
            shown |= set(_json_list(r["injected"]))
    finally:
        conn.close()
    return shown


def latest_log_id(session_id: str):
    """The session's newest recall_log id, or None."""
    conn = hook_state.get_connection()
    try:
        row = conn.execute("SELECT id FROM recall_log WHERE session_id = ? "
                           "ORDER BY created_at DESC, id DESC LIMIT 1", (session_id,)).fetchone()
    finally:
        conn.close()
    return row["id"] if row else None


def _json_list(text) -> list:
    try:
        value = json.loads(text or "[]")
    except ValueError:
        return []
    return value if isinstance(value, list) else []


def parse_injected(reason: str) -> list:
    """Entry ids a memory_recall hook_events reason says were injected: the
    leading #<id> of each '; '-separated verdict ('#149 emb b=0.00 ...; #147 ...').
    [] for a no-match reason or any skip reason."""
    if not reason or reason.startswith("no-match"):
        return []
    ids = []
    for part in reason.split(" | ")[0].split("; "):
        m = _VERDICT_ID.match(part)
        if m:
            ids.append(int(m.group(1)))
    return ids


def resolve_session(raw: str):
    """(session_id, error): a full id or a unique prefix, matched against
    recall_log, then hook_events, then conversation_history.db sessions."""
    key = sanitize_session_id(raw)
    sources = []
    conn = hook_state.get_connection()
    try:
        for table in ("recall_log", "hook_events"):
            sources.append([r[0] for r in conn.execute(
                f"SELECT DISTINCT session_id FROM {table} WHERE substr(session_id, 1, ?) = ?",
                (len(key), key))])
    finally:
        conn.close()
    cdb = _conversation_db()
    if Path(cdb.DB_PATH).exists():
        con = cdb.get_connection()
        try:
            sources.append([r[0] for r in con.execute(
                "SELECT session_id FROM sessions WHERE substr(session_id, 1, ?) = ?", (len(key), key))])
        finally:
            con.close()
    for matches in sources:
        if key in matches:
            return key, None
        if len(matches) == 1:
            return matches[0], None
        if len(matches) > 1:
            return None, f"session prefix '{key}' is ambiguous: {', '.join(sorted(matches))}"
    return None, f"unknown session '{key}': no recall_log, hook_events or conversation history row"


def _entry_exists(entry_id: int) -> bool:
    conn = memory_db.get_connection()
    try:
        return conn.execute("SELECT 1 FROM memory_entries WHERE id = ?", (entry_id,)).fetchone() is not None
    finally:
        conn.close()


def _log_row(conn, log_id: int):
    row = conn.execute("SELECT * FROM recall_log WHERE id = ?", (log_id,)).fetchone()
    return dict(row) if row else None


def _default_row(conn, session_id: str, entry_id: int):
    """The session's latest recall_log row whose injected does not hold the entry."""
    for row in conn.execute("SELECT * FROM recall_log WHERE session_id = ? "
                            "ORDER BY created_at DESC, id DESC", (session_id,)):
        if entry_id not in _json_list(row["injected"]):
            return dict(row)
    return None


def _parse_ts(text: str):
    """A transcript ISO timestamp or a hooks.db 'YYYY-MM-DD HH:MM:SS' as an aware UTC datetime."""
    try:
        parsed = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _row_from_history(conn, session_id: str, at: datetime):
    """(recall_log row, error) for --at: the session's user text message within
    AT_MESSAGE_SECONDS of `at`, with injected from the memory_recall event of the
    session within AT_EVENT_SECONDS of it and scope from the message's git_branch
    (scope_for_branch; NULL when the message recorded none, so --eval derives it
    or says so). Reuses a recall_log row already built for that message."""
    cdb = _conversation_db()
    if not Path(cdb.DB_PATH).exists():
        return None, "no conversation history database to read --at from"
    con = cdb.get_connection()
    try:
        msgs = [dict(r) for r in con.execute(
            "SELECT content, timestamp, git_branch FROM messages WHERE session_id = ? AND role = 'user' "
            "AND kind = 'text'", (session_id,))]
    finally:
        con.close()
    near = []
    for m in msgs:
        ts = _parse_ts(m["timestamp"])
        if ts is not None and not cdb.is_harness_row(m["content"]) \
                and abs((ts - at).total_seconds()) <= AT_MESSAGE_SECONDS:
            near.append((abs((ts - at).total_seconds()), ts, m["content"], m["git_branch"]))
    if not near:
        return None, (f"no user message of session {session_id[:8]} within {AT_MESSAGE_SECONDS} s of "
                      f"{at.strftime(_HOOKS_TS)} in conversation history")
    _, ts, content, branch = min(near, key=lambda n: n[0])
    created_at = ts.astimezone(timezone.utc).strftime(_HOOKS_TS)
    prompt = (content or "").strip()[:hook_state.RECALL_PROMPT_CHARS]
    existing = conn.execute("SELECT * FROM recall_log WHERE session_id = ? AND created_at = ? "
                            "AND prompt_excerpt = ?", (session_id, created_at, prompt)).fetchone()
    if existing:
        return dict(existing), None
    events = conn.execute(
        "SELECT reason, created_at FROM hook_events WHERE hook = 'memory_recall' AND session_id = ? "
        "AND check_name = 'invocation' AND created_at BETWEEN datetime(?, ?) AND datetime(?, ?)",
        (session_id, created_at, f"-{AT_EVENT_SECONDS} seconds", created_at,
         f"+{AT_EVENT_SECONDS} seconds")).fetchall()
    injected = []
    if events:
        best = min(events, key=lambda e: abs((_parse_ts(e["created_at"]) - ts).total_seconds()))
        injected = parse_injected(best["reason"])
    cur = conn.execute(
        "INSERT INTO recall_log (session_id, prompt_excerpt, transcript_path, situation_terms, "
        "injected, scope, created_at) VALUES (?, ?, NULL, NULL, ?, ?, ?)",
        (session_id, prompt, json.dumps(injected), scope_for_branch(branch) if branch else None, created_at))
    conn.commit()
    return _log_row(conn, cur.lastrowid), None


def _fail(message: str, as_json: bool) -> int:
    print(json.dumps({"success": False, "error": message}) if as_json else f"ERROR {message}")
    return 1


def _list(as_json: bool) -> int:
    conn = hook_state.get_connection()
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM recall_misses ORDER BY created_at DESC, id DESC")]
    finally:
        conn.close()
    if as_json:
        print(json.dumps({"success": True, "misses": rows}, default=str))
        return 0
    for r in rows:
        prompt = r["recall_log_id"] if r["recall_log_id"] is not None else "-"
        print(f"#{r['id']}  memory #{r['entry_id']}  {r['detected_by']}  session {(r['session_id'] or '')[:8]}  "
              f"prompt {prompt}  {r['created_at']}")
    print(f"{len(rows)} miss(es)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Record that a memory should have been shown at a prompt and was not (SIMP-L3-030)")
    ap.add_argument("entry_id", nargs="?", type=int, help="memory entry id that should have been shown")
    ap.add_argument("--session", help=f"session id or unique prefix (default: ${SESSION_ENV})")
    ap.add_argument("--prompt-id", type=int, metavar="N", help="recall_log id of the prompt (same session)")
    ap.add_argument("--at", metavar="UTC", help='time of a prompt older than the log, "YYYY-MM-DD HH:MM:SS" UTC: '
                    "the row is built from conversation history")
    ap.add_argument("--list", action="store_true", help="every recorded miss, newest first")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    args = ap.parse_args(argv)

    if args.list:
        return _list(args.json)
    if args.entry_id is None:
        ap.print_usage(sys.stderr)
        print("error: an entry id is required (or --list)", file=sys.stderr)
        return 2
    if args.prompt_id is not None and args.at:
        return _fail("pass --prompt-id or --at, not both", args.json)
    at = None
    if args.at:
        try:
            at = datetime.strptime(args.at.strip(), _HOOKS_TS).replace(tzinfo=timezone.utc)
        except ValueError:
            return _fail(f'--at "{args.at}" is not "YYYY-MM-DD HH:MM:SS" (UTC)', args.json)
    raw_session = args.session or os.environ.get(SESSION_ENV)
    if not raw_session:
        return _fail(f"no session: pass --session ({SESSION_ENV} is not set)", args.json)
    session_id, error = resolve_session(raw_session)
    if error:
        return _fail(error, args.json)
    if not _entry_exists(args.entry_id):
        return _fail(f"memory entry {args.entry_id} not found in memory.db", args.json)

    conn = hook_state.get_connection()
    try:
        already = conn.execute("SELECT id FROM recall_misses WHERE session_id = ? AND entry_id = ?",
                               (session_id, args.entry_id)).fetchone()
        row = None
        if already:
            pass   # record_miss returns the existing row; build no recall_log row for it
        elif args.prompt_id is not None:
            row = _log_row(conn, args.prompt_id)
            if row is None:
                return _fail(f"recall_log row {args.prompt_id} not found", args.json)
            if row["session_id"] != session_id:
                return _fail(f"recall_log row {args.prompt_id} belongs to session "
                             f"{(row['session_id'] or '')[:8]}, not {session_id[:8]}", args.json)
        elif at is not None:
            row, error = _row_from_history(conn, session_id, at)
            if error:
                return _fail(error, args.json)
        else:
            row = _default_row(conn, session_id, args.entry_id)
            if row is None:
                return _fail(f"no recall_log row of session {session_id[:8]} without memory "
                             f"#{args.entry_id}: pass --prompt-id N or --at \"YYYY-MM-DD HH:MM:SS\"",
                             args.json)
    finally:
        conn.close()

    miss = record_miss(args.entry_id, session_id, row["id"] if row else None, "manual")
    if miss["existing"]:
        if args.json:
            print(json.dumps({"success": True, **miss}, default=str))
        else:
            print(f"OK miss #{miss['id']} already recorded for memory #{args.entry_id} in session {session_id[:8]}")
        return 0
    if args.json:
        print(json.dumps({"success": True, **miss, "recall_log": row}, default=str))
    else:
        prompt = " ".join((row["prompt_excerpt"] or "").split())[:80]
        print(f"OK miss #{miss['id']} recorded: memory #{args.entry_id} should have been shown at prompt "
              f"{row['id']} (session {session_id[:8]}, {row['created_at']}): \"{prompt}\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
