"""
Tool: Hermes Session Ingest Adapter
Purpose: Read Hermes Agent's state.db (SQLite) and map sessions/messages onto
conversation_history.db via conversation_db.py, alongside the Claude JSONL path.

Hermes DB location: state.db in Hermes's home, found by hermes_bridge/hermes_home.py
as Hermes finds it (HERMES_HOME, else %LOCALAPPDATA%/hermes on Windows, ~/.hermes
elsewhere; SIMP-D1-250). ALWAYS opened read-only
(URI mode=ro + busy_timeout) — the live TUI holds it open in WAL mode.

Mapping notes:
- Hermes message ids are ints unique per DB -> synthetic uuid "hermes-<sid>-<mid>".
- Hermes roles include 'tool'; target messages.role CHECK allows only
  user/assistant, so tool messages are skipped (same policy as the Claude path).
- Empty-content assistant messages (tool-call-only) are skipped for messages.
- Timestamps: Hermes REAL unix seconds -> ISO-8601 UTC text.
- Sessions are ingested only when their cwd matches a registered project path
  or the simplex_mind repo itself (same scoping rule as the Claude path).

Usage accounting: per-session aggregates come from session_model_usage, NOT
per-message token_count (single number, would double-count). See ingest_hermes().

Dependencies:
    - conversation_db.py (local)
    - _common.py (connect_db: the database by its real path)
    - hermes_bridge/hermes_home.py (standard library only)
    - conversation_ingest.py (_norm_path_key import — DRY)
    - sqlite3, sys (stdlib)
"""

import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from conversation_db import upsert_session, insert_message, set_ingest_state
try:
    from .._common import connect_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import connect_db
sys.path.append(str(Path(__file__).resolve().parents[1] / "hermes_bridge"))   # last: nothing there shadows a module
from hermes_home import hermes_home  # noqa: E402  standard library only (SIMP-D1-250)


def hermes_db_path() -> Path:
    """Return the expected Hermes state.db path: state.db in Hermes's home
    (hermes_home: HERMES_HOME, then %LOCALAPPDATA%/hermes on Windows, ~/.hermes
    everywhere else, NOT ~/.local/share/hermes; never raises)."""
    return hermes_home() / "state.db"


def hermes_db_available() -> bool:
    return hermes_db_path().is_file()


def _open_ro(db_path):
    """Open Hermes state.db read-only. Never open it writable."""
    uri = "file:" + str(db_path).replace("\\", "/") + "?mode=ro"
    con = connect_db(uri, uri=True)   # by its real path (SIMP-D2-236)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=3000")
    return con


def _iso(ts_real) -> str:
    """Unix REAL seconds -> ISO-8601 UTC string."""
    return datetime.fromtimestamp(float(ts_real), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm(p) -> str:
    """Same normalisation as conversation_ingest._norm_path_key (kept local to
    avoid an import cycle with the CLI module): forward slashes, casefolded."""
    return str(Path(p).expanduser()).replace("\\", "/").rstrip("/").casefold()


def collect_sessions(db_path, allowed_cwds: set, after_ids: dict = None) -> dict:
    """Collect ingestable sessions from a Hermes state.db.

    db_path: path to state.db (opened read-only).
    allowed_cwds: set of normalised cwd strings (projects + simplex_mind root).
    after_ids: optional {session_id: max_message_id_already_ingested} watermark map.

    Returns {session_id: {slug, git_branch, first_ts, last_ts, messages: [...]}}
    with messages filtered to role user/assistant, active=1, non-empty content,
    id > watermark, ordered by id.
    """
    after_ids = after_ids or {}
    out = {}
    con = _open_ro(db_path)
    try:
        sessions = con.execute(
            "SELECT id, title, cwd, git_branch, started_at, last_activity_at "
            "FROM sessions WHERE archived = 0"
        ).fetchall()
        for s in sessions:
            cwd = s["cwd"]
            if not cwd or _norm(cwd) not in allowed_cwds:
                continue
            watermark = after_ids.get(s["id"], 0)
            rows = con.execute(
                "SELECT id, role, content, timestamp FROM messages "
                "WHERE session_id = ? AND role IN ('user','assistant') "
                "AND active = 1 AND content IS NOT NULL AND TRIM(content) != '' "
                "AND id > ? ORDER BY id",
                (s["id"], watermark),
            ).fetchall()
            if not rows and watermark:
                continue  # nothing new for a previously-ingested session
            msgs = [{
                "uuid": f"hermes-{s['id']}-{r['id']}",
                "parent_uuid": None,
                "role": r["role"],
                "content": r["content"],
                "timestamp": _iso(r["timestamp"]),
                "git_branch": s["git_branch"],
                "_max_id": r["id"],
            } for r in rows]
            out[s["id"]] = {
                "slug": s["title"],
                "source_file": f"hermes:{s['id']}",
                "git_branch": s["git_branch"],
                "first_ts": _iso(s["started_at"]) if s["started_at"] else None,
                "last_ts": _iso(s["last_activity_at"]) if s["last_activity_at"] else None,
                "messages": msgs,
            }
    finally:
        con.close()
    return out


def _watermarks(target_conn) -> dict:
    """{session_id: max ingested Hermes message id} from ingest_state.

    Watermark is stored in byte_offset (the max message id), keyed by the
    synthetic file_name "hermes:<session_id>".
    """
    rows = target_conn.execute(
        "SELECT file_name, byte_offset FROM ingest_state WHERE file_name LIKE 'hermes:%'"
    ).fetchall()
    return {r["file_name"].split(":", 1)[1]: (r["byte_offset"] or 0) for r in rows}


def _hermes_message_id(uuid: str) -> int:
    """The Hermes messages.id inside a synthetic uuid "hermes-<sid>-<mid>" (-1 when unreadable)."""
    try:
        return int(str(uuid).rsplit("-", 1)[1])
    except (IndexError, ValueError):
        return -1


def renumber_hermes_sessions(target_conn) -> int:
    """Number again, in Hermes message order, the stored rows of every Hermes
    session whose sequence numbers repeat: until SIMP-D1-198 each incremental
    chunk restarted at 1, so a session ingested in several chunks reads
    interleaved wherever it is ordered by sequence_num. Idempotent (a session
    already numbered 1..n has no repeat and is not touched); returns the
    number of sessions renumbered."""
    sids = [r[0] for r in target_conn.execute(
        "SELECT m.session_id FROM messages m JOIN sessions s ON s.session_id = m.session_id "
        "WHERE s.source_file LIKE 'hermes:%' GROUP BY m.session_id "
        "HAVING COUNT(*) != COUNT(DISTINCT m.sequence_num)").fetchall()]
    for sid in sids:
        rows = target_conn.execute(
            "SELECT uuid, timestamp FROM messages WHERE session_id = ?", (sid,)).fetchall()
        rows = sorted(rows, key=lambda r: (_hermes_message_id(r[0]), r[1] or ""))
        target_conn.executemany("UPDATE messages SET sequence_num = ? WHERE uuid = ?",
                                [(i + 1, r[0]) for i, r in enumerate(rows)])
    return len(sids)


def ingest_hermes(hermes_db, target_conn, allowed_cwds: set) -> dict:
    """Ingest new Hermes sessions/messages into conversation_history.db.

    Incremental: per-session watermark = max Hermes messages.id ingested,
    stored in ingest_state under "hermes:<session_id>" (byte_offset column).
    Returns stats dict.
    """
    watermarks = _watermarks(target_conn)
    sessions = collect_sessions(hermes_db, allowed_cwds, after_ids=watermarks)
    stats = {"sessions_seen": len(sessions), "sessions_new": 0,
             "messages_inserted": 0, "usage_inserted": 0,
             "sessions_renumbered": renumber_hermes_sessions(target_conn)}

    # Per-session-per-model token usage from session_model_usage (Task 4
    # decision: one row per session+model; per-message token_count is a single
    # undifferentiated number and would double-count, so it is NOT used).
    # cache_write_tokens maps to cache_creation_tokens. session_model_usage is
    # CUMULATIVE, so rows are upserted (changed values rewrite in place);
    # stats count inserted-or-updated rows.
    usage_rows = []
    con = _open_ro(hermes_db)
    try:
        try:
            usage_rows = con.execute(
                "SELECT session_id, model, input_tokens, output_tokens, "
                "cache_read_tokens, cache_write_tokens, last_seen "
                "FROM session_model_usage"
            ).fetchall()
        except sqlite3.OperationalError:
            usage_rows = []  # older Hermes schema without the table
    finally:
        con.close()
    for u in usage_rows:
        if u["session_id"] not in sessions and u["session_id"] not in watermarks:
            continue  # session out of scope
        uuid = f"hermes-usage-{u['session_id']}-{u['model']}"
        new_vals = (u["input_tokens"] or 0, u["output_tokens"] or 0,
                    u["cache_write_tokens"] or 0, u["cache_read_tokens"] or 0)
        existing = target_conn.execute(
            "SELECT input_tokens, output_tokens, cache_creation_tokens, "
            "cache_read_tokens FROM message_usage WHERE uuid = ?", (uuid,)
        ).fetchone()
        if existing and tuple(existing) == new_vals:
            continue  # nothing changed
        target_conn.execute(
            "INSERT INTO message_usage (uuid, session_id, timestamp, model, "
            "input_tokens, output_tokens, cache_creation_tokens, cache_read_tokens) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(uuid) DO UPDATE SET timestamp=excluded.timestamp, "
            "input_tokens=excluded.input_tokens, output_tokens=excluded.output_tokens, "
            "cache_creation_tokens=excluded.cache_creation_tokens, "
            "cache_read_tokens=excluded.cache_read_tokens",
            (uuid, u["session_id"], _iso(u["last_seen"]) if u["last_seen"] else "",
             u["model"], *new_vals),
        )
        stats["usage_inserted"] += 1
    for sid, s in sessions.items():
        if not s["messages"]:
            continue
        if sid not in watermarks:
            stats["sessions_new"] += 1
        upsert_session(
            target_conn, session_id=sid, slug=s["slug"],
            source_file=s["source_file"], git_branch=s["git_branch"],
            first_message_at=s["first_ts"], last_message_at=s["last_ts"],
            message_count=len(s["messages"]),
        )
        # An incremental chunk continues after the session's stored numbering, as the
        # Claude path does (conversation_ingest.ingest_file, seq_base).
        row = target_conn.execute(
            "SELECT MAX(sequence_num) FROM messages WHERE session_id = ?", (sid,)).fetchone()
        seq_base = row[0] if row and row[0] is not None else 0
        max_id = 0
        for i, m in enumerate(s["messages"]):
            if insert_message(
                target_conn, uuid=m["uuid"], session_id=sid, role=m["role"],
                content=m["content"], timestamp=m["timestamp"],
                parent_uuid=m["parent_uuid"], git_branch=m["git_branch"],
                sequence_num=seq_base + i + 1,
            ):
                stats["messages_inserted"] += 1
            max_id = max(max_id, m["_max_id"])
        set_ingest_state(target_conn, f"hermes:{sid}", file_size=max_id,
                         file_mtime=0.0, lines_processed=max_id, byte_offset=max_id)
        # message_count must reflect the whole session, not just this chunk
        # (same fix-up as the Claude path in conversation_ingest.ingest_file)
        target_conn.execute(
            "UPDATE sessions SET message_count = "
            "(SELECT COUNT(*) FROM messages WHERE session_id = ?) WHERE session_id = ?",
            (sid, sid),
        )
    return stats
