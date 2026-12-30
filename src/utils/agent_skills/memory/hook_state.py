"""
Tool: Hook State Store (database/hooks.db)
Purpose: Durable per-session state + append-only event log for the hook layer
         (SIMP-D2-038). Replaces the per-session temp-JSON files that
         protocol_gate kept in the system temp dir — those leaked forever (never cleaned),
         died on temp wipes, and left no queryable trail of what the
         enforcement layer actually did.

Seven tables:
    hook_session_state — one JSON blob per (session, hook): the once-per-session
        throttle state the hooks already kept, now durable and inspectable.
        One kind of row is not a session's: hook PROCESS_HOOK, session_id
        "pid-<CLAUDE_PID>", the record of one Claude Code process (a terminal
        tab) that outlives its sessions (SIMP-D2-211). Readers of session rows
        select by hook, so it is never taken for a session.
    hook_events — append-only observability: one row per check outcome plus one
        'invocation' row per hook run (with duration_ms).
    evidence — verification evidence per session (SIMP-D2-042): edits with
        their file suffix, test/lint/build runs with pass/fail, and commits, written by
        evidence_capture.py (PostToolUse) and read by verification_stop.py. This is the
        measurement substrate the reports batch called for: gate fire rates
        decide warn->deny, invocation latency decides the warm-daemon question.
        Rows older than RETENTION_DAYS are pruned opportunistically on write,
        so the log stays bounded (no new unbounded-growth store).
    agent_launches — one row per subagent launch the agent guard saw
        (SIMP-D1-079): the agent type, the ticket named in its prompt, the model
        and effort its definition file sets, and whether it was launched or
        refused. Read by `simplex agents` and the protocol gate's delegation check.
    recall_log — one row per memory_recall decision (SIMP-L3-030): the prompt,
        its situation terms, the memory-tree nodes it lit (SIMP-L3-033) and the
        entry ids injected ([] on no-match), so a recall miss can be pinned to
        the prompt that should have shown the memory.
    recall_misses — one row per memory that should have been shown in a session
        and was not (`simplex memory miss`, or a memory write that re-records a
        fact recall never showed). Never pruned; the recall_log rows they point
        at survive retention. entry_id is TEXT since SIMP-D1-180: a text memory
        id, or the string form of an id from before memory.db v7 ("471"), which
        memory_db.resolve_id still resolves. recall_log.injected stays a JSON
        list; rows written since hold text ids.
    memory_audit_reviews — one row per memory entry reviewed via Memory Audit
        (SIMP-D2-285): entry_id (PRIMARY KEY), action, note, session_id,
        reviewed_at. Never pruned by retention (same permanence guarantee as
        recall_misses).

Contract: every public function is fail-open and silent — hook state must
never crash a hook or block a prompt. A broken hooks.db degrades to
"fresh session every prompt" (once-per-session throttles re-fire: noisy,
never blocking). doctor.py reads this DB for health reporting.
"""

import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

try:
    from .._common import REPO_ROOT as _REPO_ROOT, HARNESS_PROMPT_PREFIXES, connect_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT, HARNESS_PROMPT_PREFIXES, connect_db

DB_PATH = _REPO_ROOT / "database" / "hooks.db"
RETENTION_DAYS = 90

_SCHEMA = """
CREATE TABLE IF NOT EXISTS hook_session_state (
    session_id TEXT NOT NULL,
    hook TEXT NOT NULL,
    state TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (session_id, hook)
);
CREATE TABLE IF NOT EXISTS hook_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    hook TEXT NOT NULL,
    check_name TEXT,
    outcome TEXT NOT NULL,
    reason TEXT,
    duration_ms INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_hook_events_created ON hook_events(created_at);
CREATE INDEX IF NOT EXISTS idx_hook_events_hook ON hook_events(hook, outcome);
CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    kind TEXT NOT NULL,
    tool TEXT,
    passed INTEGER,
    scope TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_evidence_session ON evidence(session_id, created_at);
CREATE TABLE IF NOT EXISTS agent_launches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    tool_use_id TEXT,
    agent_type TEXT NOT NULL,
    ticket TEXT,
    model TEXT,
    effort TEXT,
    outcome TEXT NOT NULL,
    reason TEXT,
    description TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_agent_launches_session ON agent_launches(session_id, created_at);
CREATE TABLE IF NOT EXISTS recall_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    prompt_excerpt TEXT,
    transcript_path TEXT,
    situation_terms TEXT,
    lit_nodes TEXT,
    injected TEXT,
    scope TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_recall_log_session ON recall_log(session_id, created_at);
CREATE TABLE IF NOT EXISTS recall_misses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    recall_log_id INTEGER,
    entry_id TEXT NOT NULL,
    detected_by TEXT NOT NULL,
    refile_state TEXT NOT NULL DEFAULT 'none',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_recall_misses_session_entry ON recall_misses(session_id, entry_id);
CREATE TABLE IF NOT EXISTS memory_audit_reviews (
    entry_id TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    note TEXT,
    session_id TEXT,
    reviewed_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""

RECALL_PROMPT_CHARS = 2000   # recall_log.prompt_excerpt cap
RECALL_LIT_NODES = 10        # recall_log.lit_nodes keeps the brightest this many

# How much of a session transcript's end is read: a first look, then a wider
# one for a transcript that ends in large tool results. Shared by
# protocol_gate.context_tokens and memory_recall's situation (SIMP-L3-033).
TRANSCRIPT_TAIL_BYTES = (512 * 1024, 8 * 1024 * 1024)


def transcript_tail_records(transcript_path, want: bytes = None, windows=None):
    """Parsed records of a session transcript (JSONL), newest first, read from
    its tail: the last windows[0] bytes, then, if the caller keeps reading, the
    bytes before those up to windows[1], and so on (TRANSCRIPT_TAIL_BYTES when
    windows is None). A window's first line is usually cut mid-record and is
    left for the next, wider window; no record is yielded twice. Lines without
    the bytes `want` are passed over unparsed; records that are not JSON
    objects and subagent records (isSidechain) are skipped. Yields nothing
    when there is no path or the file cannot be read."""
    if not transcript_path:
        return
    path = Path(str(transcript_path)).expanduser()
    try:
        size = path.stat().st_size
    except OSError:
        return
    end = size   # every complete record from here on has been yielded
    for window in (windows or TRANSCRIPT_TAIL_BYTES):
        start = max(0, size - window)
        if start >= end:
            continue
        try:
            with open(path, "rb") as f:
                f.seek(max(0, start - 1))
                chunk = f.read(end - start + (1 if start else 0))
        except OSError:
            return
        if start:
            if chunk[:1] == b"\n":          # the window starts on a line boundary
                chunk, next_end = chunk[1:], start
            else:
                cut = chunk.find(b"\n")
                if cut < 0:
                    continue                  # one line longer than this window
                chunk, next_end = chunk[cut + 1:], start - 1 + cut + 1
        else:
            next_end = 0
        for line in reversed(chunk.splitlines()):
            if want is not None and want not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and not rec.get("isSidechain"):
                yield rec
        end = next_end
        if start == 0:
            return


TASK_NOTIFICATION_TAG = "<task-notification>"
# How far into a prompt the envelope may start (SIMP-D2-148). The 2.1.291
# preamble puts <task-notification> at character 512 and <task-id> at 532; the
# old 600-character window held that with ~70 characters to spare.
TASK_NOTIFICATION_HEAD_CHARS = 4000
# The envelope itself: the tag directly followed by its first child. <summary>
# is the id-less shape (background security review, measured 2026-10-06).
_TASK_ENVELOPE_RE = re.compile(r"<task-notification>\s*<(?:task-id|summary)>")


def is_task_notification(prompt: str) -> bool:
    """True when a UserPromptSubmit payload is a background-task completion
    notice rather than the user's own words (SIMP-D2-020).

    The harness delivers a finished subagent's report to the main session as a
    user-turn message wrapped in a fixed ``<task-notification>`` envelope
    (``<task-id>``, ``<summary>``, ``<result>``), sometimes behind a
    ``[SYSTEM NOTIFICATION - NOT USER INPUT]`` preamble. Measured 2026-09-08:
    one session had 6 user prompts but 25 fires of each recall hook, the tail of
    them hours after the last real prompt, each spending the once-per-session
    injection budget on an agent's vocabulary. The memory recall hook skips these; the
    outcome is logged as ``task-notification`` so hooks.db shows the skip.

    A preamble of any length inside TASK_NOTIFICATION_HEAD_CHARS is accepted,
    but only a harness one: it opens with ``<`` (``<system-reminder>``) or
    ``[``. A prompt that opens with the user's own words and quotes the tags
    further down is theirs.
    """
    if not prompt:
        return False
    head = prompt.lstrip()[:TASK_NOTIFICATION_HEAD_CHARS]
    if head.startswith(TASK_NOTIFICATION_TAG):
        return True
    return head.startswith(("<", "[")) and bool(_TASK_ENVELOPE_RE.search(head))


def is_harness_prompt(prompt: str) -> bool:
    """True when a UserPromptSubmit payload is a fixed text the harness sent
    itself, e.g. the resume notice after a usage-limit reset (2026-09-23 it made
    memory_recall inject an unrelated memory). The wordings live in
    _common.HARNESS_PROMPT_PREFIXES. Logged as ``harness-prompt``."""
    return bool(prompt) and prompt.lstrip().startswith(HARNESS_PROMPT_PREFIXES)


def claude_pid() -> Optional[str]:
    """The process id of the running Claude Code, from CLAUDE_PID, or None
    (SIMP-D2-211). Claude Code sets it for the shell commands and hooks it
    starts, and it stays the same across /clear, which gives a new session id;
    it is not documented (read from the Claude Code binary). The one place the
    variable is read: stripped, then 1 to 10 ASCII digits and not all zeros,
    else None (unset, empty, non-digits, longer). Never raises."""
    try:
        value = os.environ.get("CLAUDE_PID", "").strip()
        if re.fullmatch(r"[0-9]{1,10}", value) and value.strip("0"):
            return value
    except Exception:
        pass
    return None


def get_connection() -> sqlite3.Connection:
    """WAL from day one — multiple hooks write here on every prompt."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = connect_db(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(_SCHEMA)
    _add_missing_columns(conn)
    _retype_recall_misses(conn)
    return conn


# Columns added after a table first shipped: CREATE TABLE IF NOT EXISTS leaves
# an existing table as it is, so each is added here when PRAGMA table_info
# lacks it. (table, column, declaration)
_ADDED_COLUMNS = (
    ("recall_log", "scope", "TEXT"),   # SIMP-L3-030 fix round 1: the scope the hook resolved
)


def _add_missing_columns(conn: sqlite3.Connection) -> None:
    for table, column, decl in _ADDED_COLUMNS:
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in have:
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
                conn.commit()
            except sqlite3.OperationalError:
                pass   # a concurrent hook added it first


def _entry_id_is_integer(conn: sqlite3.Connection) -> bool:
    return any(r[1] == "entry_id" and str(r[2]).upper() == "INTEGER"
               for r in conn.execute("PRAGMA table_info(recall_misses)").fetchall())


def _retype_recall_misses(conn: sqlite3.Connection) -> None:
    """recall_misses.entry_id INTEGER -> TEXT (SIMP-D1-180): a column type
    cannot be altered, so a table from before is rebuilt once, rows kept with
    entry_id in its string form ("471"). Checked again inside BEGIN IMMEDIATE
    so two hooks opening at once rebuild it once. Nothing references the
    table. Fail-open like _add_missing_columns: on an error the old table
    stays and the next open tries again."""
    if not _entry_id_is_integer(conn):
        return
    try:
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        if not _entry_id_is_integer(conn):
            conn.rollback()
            return
        conn.execute("DROP TABLE IF EXISTS recall_misses_v2")
        conn.execute("""
            CREATE TABLE recall_misses_v2 (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                recall_log_id INTEGER,
                entry_id TEXT NOT NULL,
                detected_by TEXT NOT NULL,
                refile_state TEXT NOT NULL DEFAULT 'none',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.execute("""
            INSERT INTO recall_misses_v2 (id, session_id, recall_log_id, entry_id, detected_by, refile_state,
                                          created_at)
            SELECT id, session_id, recall_log_id, CAST(entry_id AS TEXT), detected_by, refile_state, created_at
            FROM recall_misses ORDER BY id""")
        conn.execute("DROP TABLE recall_misses")
        conn.execute("ALTER TABLE recall_misses_v2 RENAME TO recall_misses")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_recall_misses_session_entry "
                     "ON recall_misses(session_id, entry_id)")
        conn.commit()
    except sqlite3.Error:
        try:
            conn.rollback()
        except sqlite3.Error:
            pass


SESSION_HOOK = "session"   # the shared per-session row (SIMP-D2-108)
# The ref-file mode SessionStart chose (SIMP-D2-176): {"mode": "inline"}, or
# {"mode": "read", "path", "lines", "read_at"} when the file was too large to
# inject. Written by session_digest, read_at set by evidence_capture, read by
# the protocol gate. `simplex project use` / `--clear` inside a Hermes session
# (SIMP-D1-260) rewrites it with "reason": "switch" and "switched_at" (UTC):
# {"mode": "read", "path", "lines", "project", ...} for the new project's ref
# file (no read_at until the Read), or {"mode": "none", ...} for no project or
# no readable ref file, which nothing demands.
REF_FILE_HOOK = "ref_file"
# The session's typed mode (SIMP-D2-207): {"mode": "careful|debug|talk|quick",
# "set_at": "<UTC>"}. Written by protocol_gate when a message starts with a mode
# word as a command, read by tickets/pretooluse_gate and quick_loop_guard. No row =
# no mode word was typed this session (Quick by default); a typed quick is stored as "quick".
MODE_HOOK = "mode"
# The session's latest real user turn boundary (SIMP-D2-304):
# {"turn": <int>, "started_at": "<UTC>", "evidence_id": <int>}. Written by
# protocol_gate on every real user prompt (never task-notification, harness-prompt,
# or slash commands); read by quick_loop_guard so a new user prompt resets streaks.
TURN_HOOK = "user_turn"
# A brain file was edited since this session's last doctor run (SIMP-D2-207):
# {"edited_at": "<UTC>"}, {} once doctor ran. Written by tickets/pretooluse_gate,
# read and cleared by doctor_stop. Its own row: set_state replaces a whole blob,
# so a flag inside the ticket_gate row would be lost to a concurrent write.
BRAIN_EDIT_HOOK = "brain_edit"
# The rule files read this session (SIMP-D2-223): one row per rule file, hook "rule_read:<rule id>",
# state the UTC time of its latest whole read. Set by evidence_capture, read by rule_guard.
RULE_READ_HOOK = "rule_read"
# One Claude Code process (a terminal tab), SIMP-D2-211: one row per process,
# session_id "pid-<CLAUDE_PID>", state {"current": "<project>" or "",
# "pending": "<project>" or ""}. `current` is the project of the tab's latest
# session ("" = no project; no key = not known). `pending` is a switch that
# waits for the tab's next /clear (no key = none waits; "" = a switch to no
# project). Read and written only through the process_* helpers below, each
# write one transaction; set_state would replace the whole blob.
PROCESS_HOOK = "process"
_PROCESS_KEYS = ("current", "pending")
# One Hermes session's own project (SIMP-D1-260): one row per Hermes session id
# (spelt _clean_session), state exactly one of
#   {"project": "<name>" or "", "by": "start|inherit|use|clear", "at": "<UTC>"}
#   {"follow": "<parent session id>", "by": "child", "at": "<UTC>"}
# "" = no project; a `follow` row answers with its parent's project, read live,
# up to HERMES_FOLLOW_HOPS links. Unlike the SessionStart stamp it is
# overwritten when the session switches. fastcheck mirrors the name, the hop
# limit and hermes_state_from_text.
HERMES_PROJECT_HOOK = "hermes_project"
HERMES_FOLLOW_HOPS = 5
# One Antigravity CLI session's own project (SIMP-D1-341): same record shape
# and follow-chain semantics as HERMES_PROJECT_HOOK, keyed on
# _clean_session(ANTIGRAVITY_CONVERSATION_ID). fastcheck mirrors the name,
# hop limit and read-only helpers.
AGY_PROJECT_HOOK = "agy_project"
SESSION_FOLLOW_HOPS = HERMES_FOLLOW_HOPS
# One interactive Antigravity CLI terminal tab (SIMP-D1-348): pointer row
# keyed on nearest interactive agy ancestor (`agy-<pid>-<start_time>`), state
# {"last_root": "<cleaned sid>", "updated_at": "<UTC>"}. Dedicated hook name
# (never reuses PROCESS_HOOK, whose parser strips non-current/pending keys).
# Stale rows older than AGY_TAB_RETENTION_DAYS are pruned opportunistically on
# write.
AGY_TAB_HOOK = "agy_tab"
AGY_TAB_RETENTION_DAYS = 14
# Per-session Memory Audit toggle (SIMP-D2-285): one row per session id
# (spelt _clean_session), state {"enabled": bool, "set_at": "<UTC>", "by": "chat|cli"}.
# Resets naturally on /clear (new session id).
MEMORY_AUDIT_HOOK = "memory_audit"


def stamp_session_start(session_id: str, when: str = None, project: str = None) -> str:
    """Record the one authoritative session_start for a session (SIMP-D2-108).
    Written by the SessionStart hook (session_digest --hook), read by every
    gate that scopes "this session". Idempotent: a resume re-fires SessionStart
    with the same id and must keep the original start. Fail-open: returns the
    stamp it holds (or just computed) even if the write failed.
    `project` (SIMP-D1-121) is the project the SessionStart hook chose for the
    new session: the active_project setting, or after a /clear or a compaction
    the project of the tab's process record (SIMP-D2-211,
    project_resolver.choose_session_project). It is recorded only on the first
    stamp, so the session keeps its project through a resume. None (branch
    mode, or no project) records no `project` key."""
    state = get_state(SESSION_HOOK, session_id) or {}
    if not state.get("session_start"):
        state["session_start"] = when or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        if project:
            state["project"] = project
        set_state(SESSION_HOOK, session_id, state)
    return state["session_start"]


def get_session_start(session_id: str):
    """The SessionStart stamp for this session, or None when the session
    started before the stamp existed (or SessionStart never ran)."""
    state = get_state(SESSION_HOOK, session_id)
    return state.get("session_start") if isinstance(state, dict) else None


def _clean_session(value) -> str:
    """The hooks' session id spelling."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(value))[:64]


def process_key(session_id) -> Optional[str]:
    """The Claude Code process id this hook run may use for the process
    record (SIMP-D2-211): claude_pid(), except None when CLAUDE_CODE_SESSION_ID
    is set and names another session than `session_id` (both spelt the hooks'
    way). A real hook gets its payload's own session id in that variable, or no
    variable at all. An agent that runs a hook by hand from a tab's shell
    inherits the tab's CLAUDE_PID and the tab's real session id; its made-up
    payload session must never read or write the tab's record. Never raises."""
    try:
        pid = claude_pid()
        if pid is None:
            return None
        own = os.environ.get("CLAUDE_CODE_SESSION_ID")
        if own and _clean_session(own) != _clean_session(session_id or ""):
            return None
        return pid
    except Exception:
        return None


def process_row_id(pid) -> str:
    """The hook_session_state session_id of a process record."""
    return f"pid-{pid}"


def process_record_from_text(text):
    """(status, record) from a process row's stored text: ("unreadable", {})
    when it is not a JSON object, else ("ok", record) with only the
    `current` and `pending` keys whose values are strings (any other value
    counts as absent). fastcheck.process_record_from_text mirrors it."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return "unreadable", {}
    if not isinstance(data, dict):
        return "unreadable", {}
    return "ok", {k: data[k] for k in _PROCESS_KEYS if isinstance(data.get(k), str)}


def read_process_record(pid):
    """The record of Claude Code process `pid` (SIMP-D2-211) as (status, record):
    ("none", {}) when there is no row (or no pid), ("unreadable", {}) when
    hooks.db or the row cannot be read, ("ok", record) otherwise; the caller
    tells "no `pending` key" from `pending == ""` from a name in the record,
    and likewise for `current`. Never raises."""
    if not pid:
        return "none", {}
    try:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                (process_row_id(pid), PROCESS_HOOK)).fetchone()
        finally:
            conn.close()
    except Exception:
        return "unreadable", {}
    if not row:
        return "none", {}
    return process_record_from_text(row["state"])


def _change_process_record(pid, change) -> bool:
    """One transaction on a process row: BEGIN IMMEDIATE, read the row, write
    change(row text or None) unless it returns None. Two hooks cannot lose each
    other's field. Fail-open: returns False, never raises."""
    if not pid:
        return False
    try:
        conn = get_connection()
        try:
            conn.commit()
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                (process_row_id(pid), PROCESS_HOOK)).fetchone()
            new = change(row["state"] if row else None)
            if new is not None:
                conn.execute(
                    "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) VALUES (?, ?, ?)",
                    (process_row_id(pid), PROCESS_HOOK, json.dumps(new)))
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def seed_process_record(pid, current: str) -> bool:
    """Create the record {"current": current} only when process `pid` has no
    row; an existing row, readable or not, is never changed. True when the
    transaction ran (seeded or left alone), False on a failure."""
    return _change_process_record(pid, lambda text: {"current": current} if text is None else None)


def set_process_current(pid, current: str, keep_pending: bool) -> bool:
    """Write `current`; keep the waiting `pending` when keep_pending, else drop
    it. A row that cannot be read is replaced. Fail-open: False, never raises."""
    def change(text):
        status, record = process_record_from_text(text) if text is not None else ("none", {})
        new = {"current": current}
        if keep_pending and status == "ok" and "pending" in record:
            new["pending"] = record["pending"]
        return new
    return _change_process_record(pid, change)


def set_process_pending(pid, pending: str) -> bool:
    """Write the waiting switch `pending` (a project name, or "" for a switch
    to no project) and keep `current` as it is; with no row, the record holds
    `pending` alone. A row that cannot be read is replaced. Fail-open."""
    def change(text):
        status, record = process_record_from_text(text) if text is not None else ("none", {})
        new = {"current": record["current"]} if status == "ok" and "current" in record else {}
        new["pending"] = pending
        return new
    return _change_process_record(pid, change)


def hermes_session_id() -> Optional[str]:
    """This process's Hermes session (SIMP-D1-260): HERMES_SESSION_ID, stripped
    and spelt the hooks' way, or None when it is unset or empty, and None
    whenever CLAUDE_PID or CLAUDE_CODE_SESSION_ID is set (any non-empty value):
    a Claude Code process is never a Hermes session, even one started from a
    Hermes terminal. The one owner of "is this process a Hermes session";
    fastcheck.hermes_env_session mirrors it. Never raises."""
    try:
        if os.environ.get("CLAUDE_PID") or os.environ.get("CLAUDE_CODE_SESSION_ID"):
            return None
        return _clean_session((os.environ.get("HERMES_SESSION_ID") or "").strip()) or None
    except Exception:
        return None


def hermes_state_from_text(text):
    """What a hermes_project row's stored text says: ("project", name) with name
    a string ("" = no project), ("follow", parent id spelt the hooks' way), or
    None for anything else (not JSON, not an object, neither key or both, a
    value of the wrong type, an empty parent). fastcheck.hermes_state_from_text
    mirrors it."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict) or (("project" in data) == ("follow" in data)):
        return None
    if "project" in data:
        return ("project", data["project"]) if isinstance(data["project"], str) else None
    parent = data["follow"]
    parent = _clean_session(parent) if isinstance(parent, str) else ""
    return ("follow", parent) if parent else None


def _hermes_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _set_session_project(hook: str, session_id, project, by) -> bool:
    try:
        sid = _clean_session(session_id or "")
        if not sid or not isinstance(project, str):
            return False
        return set_state(hook, sid, {"project": project, "by": str(by), "at": _hermes_now()})
    except Exception:
        return False


def _set_session_follow(hook: str, session_id, parent_id) -> bool:
    try:
        sid, parent = _clean_session(session_id or ""), _clean_session(parent_id or "")
        if not sid or not parent or sid == parent:
            return False
        return set_state(hook, sid, {"follow": parent, "by": "child", "at": _hermes_now()})
    except Exception:
        return False


def set_hermes_project(session_id, project, by) -> bool:
    """Write Hermes session `session_id`'s record {"project": project, "by": by,
    "at": now}; project is a name or "" (no project), by one of start, inherit,
    use, clear. Overwrites the row (a `follow` row too): the record changes
    when the session switches. Fail-open: False, never raises."""
    return _set_session_project(HERMES_PROJECT_HOOK, session_id, project, by)


def set_hermes_follow(session_id, parent_id) -> bool:
    """Write Hermes session `session_id`'s record {"follow": parent, "by":
    "child", "at": now}: a delegated child that uses its parent's project, read
    live. Refused (False) for an empty id or a session that would follow
    itself. Fail-open: False, never raises."""
    return _set_session_follow(HERMES_PROJECT_HOOK, session_id, parent_id)


def _open_read_only():
    """A read-only connection to hooks.db (never created or migrated), or None
    when the file does not exist."""
    path = Path(DB_PATH)
    if not path.is_file():
        return None
    return connect_db(path.resolve().as_uri() + "?mode=ro", uri=True)


def _session_project_row_text(conn, sid, hook: str):
    row = conn.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                       (sid, hook)).fetchone()
    return row[0] if row else None


def _hermes_row_text(conn, sid):
    return _session_project_row_text(conn, sid, HERMES_PROJECT_HOOK)


def _session_row_exists(hook: str, session_id) -> bool:
    try:
        sid = _clean_session(session_id or "")
        conn = _open_read_only() if sid else None
        if conn is None:
            return False
        try:
            return _session_project_row_text(conn, sid, hook) is not None
        finally:
            conn.close()
    except Exception:
        return False


def hermes_row_exists(session_id) -> bool:
    """True when hooks.db holds a hermes_project row for this session, whatever
    its content (a row that cannot be parsed still marks a Hermes session).
    Read-only; False for no hooks.db, no row, or any error: a broken hooks.db
    never turns a Claude Code session into a Hermes one."""
    return _session_row_exists(HERMES_PROJECT_HOOK, session_id)


def _read_session_record(hook: str, session_id):
    try:
        sid = _clean_session(session_id or "")
        if not sid:
            return "none", {}
        conn = _open_read_only()
        if conn is None:
            return "unreadable", {}
        try:
            text = _session_project_row_text(conn, sid, hook)
        finally:
            conn.close()
        if text is None:
            return "none", {}
        if hermes_state_from_text(text) is None:
            return "unreadable", {}
        return "ok", json.loads(text)
    except Exception:
        return "unreadable", {}


def read_hermes_record(session_id):
    """The session's own hermes_project row, not followed: ("ok", state) with
    the stored object (a `follow` row shows as {"follow": ...}), ("none", {}) with
    no row (or no id), ("unreadable", {}) with no hooks.db, a row of neither
    shape, or any error. Read-only. Never raises."""
    return _read_session_record(HERMES_PROJECT_HOOK, session_id)


def _session_project_chain(conn, sid, hook: str):
    seen = set()
    for _ in range(SESSION_FOLLOW_HOPS + 1):
        if sid in seen:
            return "unreadable", ""           # a loop
        seen.add(sid)
        text = _session_project_row_text(conn, sid, hook)
        if text is None:
            return "none", sid
        parsed = hermes_state_from_text(text)
        if parsed is None:
            return "unreadable", ""
        kind, value = parsed
        if kind == "project":
            return "ok", value
        sid = value
    return "unreadable", ""                   # a sixth link


def _hermes_chain(conn, sid):
    """Follow Hermes session `sid`'s record through `follow` links: ("ok", name
    or ""), ("none", <the session in the chain with no row>), or ("unreadable",
    "") for a row of neither shape, a loop or a sixth link."""
    return _session_project_chain(conn, sid, HERMES_PROJECT_HOOK)


def stamp_project_from_text(text):
    """The project a SessionStart stamp row's text names: the name, "" for a
    stamp naming none, None when the text is not a JSON object (counted as no
    stamp, as project_resolver._rule_stamp counts it).
    fastcheck.stamp_project_from_text mirrors it."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    project = data.get("project")
    return project if isinstance(project, str) and project else ""


def _read_session_project(hook: str, session_id):
    try:
        sid = _clean_session(session_id or "")
        if not sid:
            return "none", ""
        conn = _open_read_only()
        if conn is None:
            return "unreadable", ""
        try:
            status, value = _session_project_chain(conn, sid, hook)
        finally:
            conn.close()
        return (status, "") if status == "none" else (status, value)
    except Exception:
        return "unreadable", ""


def _read_session_answer(hook: str, session_id):
    try:
        sid = _clean_session(session_id or "")
        if not sid:
            return "none", ""
        conn = _open_read_only()
        if conn is None:
            return "unreadable", ""
        try:
            status, value = _session_project_chain(conn, sid, hook)
            if status != "none":
                return status, value
            row = conn.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                               (value, SESSION_HOOK)).fetchone()
        finally:
            conn.close()
        stamped = stamp_project_from_text(row[0]) if row else None
        return ("none", "") if stamped is None else ("stamp", stamped)
    except Exception:
        return "unreadable", ""


def read_hermes_project(session_id):
    """(status, project) of Hermes session `session_id` (SIMP-D1-260), read-only:
    ("ok", name or "") from its record, a `follow` row answered by the parent's
    record, followed up to HERMES_FOLLOW_HOPS links; ("none", "") when the
    session, or a parent it follows, has no row (or there is no id);
    ("unreadable", "") with no hooks.db, a row of neither shape, a loop, a
    sixth link, or any error. Never creates or migrates hooks.db. Never raises."""
    return _read_session_project(HERMES_PROJECT_HOOK, session_id)


def read_hermes_answer(session_id):
    """The project every reader gives Hermes session `session_id` (SIMP-D1-260,
    ruling 1 of memory SIMP-M-D1-298), read-only, as (status, project):
    ("ok", name or "") from the record (a `follow` row: its parent's);
    ("stamp", name or "") when the session in the chain that has no record has
    a SessionStart stamp (a Hermes session open before records existed): the
    stamp's project, "" for a stamp naming none; ("none", "") with no record and
    no stamp (a stamp that is not a JSON object counts as none);
    ("unreadable", "") as read_hermes_project. fastcheck.hermes_answer mirrors
    it. Never raises."""
    return _read_session_answer(HERMES_PROJECT_HOOK, session_id)


def agy_session_id() -> Optional[str]:
    """This process's Antigravity session (SIMP-D1-341): ANTIGRAVITY_CONVERSATION_ID,
    stripped and spelt the hooks' way, or None when it is unset or empty, and
    None whenever CLAUDE_PID, CLAUDE_CODE_SESSION_ID or HERMES_SESSION_ID is
    set (any non-empty value): a Claude Code or Hermes process is never an
    Antigravity session, even one started from an Antigravity terminal.
    fastcheck.agy_env_session mirrors it. Never raises."""
    try:
        if (os.environ.get("CLAUDE_PID") or os.environ.get("CLAUDE_CODE_SESSION_ID")
                or os.environ.get("HERMES_SESSION_ID")):
            return None
        return _clean_session((os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "").strip()) or None
    except Exception:
        return None


def agy_root_session_id() -> Optional[str]:
    """This process's root Antigravity conversation (SIMP-D1-341):
    ANTIGRAVITY_ROOT_CONVERSATION_ID, stripped and spelt the hooks' way, or
    None whenever agy_session_id() is None or the variable is unset or empty.
    fastcheck.agy_root_env_session mirrors it. Never raises."""
    try:
        if agy_session_id() is None:
            return None
        return _clean_session((os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID") or "").strip()) or None
    except Exception:
        return None


def agy_state_from_text(text):
    """What an agy_project row's stored text says: ("project", name) with name
    a string ("" = no project), ("follow", parent id spelt the hooks' way), or
    None for anything else. fastcheck.agy_state_from_text mirrors it."""
    return hermes_state_from_text(text)


def set_agy_project(session_id, project, by) -> bool:
    """Write Antigravity session `session_id`'s record {"project": project,
    "by": by, "at": now}; project is a name or "" (no project), by one of
    start, inherit, tab, use, clear. Overwrites the row. Fail-open: False,
    never raises."""
    return _set_session_project(AGY_PROJECT_HOOK, session_id, project, by)


def set_agy_follow(session_id, parent_id) -> bool:
    """Write Antigravity session `session_id`'s record {"follow": parent,
    "by": "child", "at": now}: a delegated subagent that uses its parent's
    project, read live. Refused (False) for an empty id or self-follow.
    Fail-open: False, never raises."""
    return _set_session_follow(AGY_PROJECT_HOOK, session_id, parent_id)


def agy_row_exists(session_id) -> bool:
    """True when hooks.db holds an agy_project row for this session, whatever
    its content. Read-only; False for no hooks.db, no row, or any error."""
    return _session_row_exists(AGY_PROJECT_HOOK, session_id)


def read_agy_record(session_id):
    """The session's own agy_project row, not followed: ("ok", state),
    ("none", {}), or ("unreadable", {}). Read-only. Never raises."""
    return _read_session_record(AGY_PROJECT_HOOK, session_id)


def read_agy_project(session_id):
    """(status, project) of Antigravity session `session_id` (SIMP-D1-341),
    read-only: ("ok", name or ""), following `follow` links up to
    SESSION_FOLLOW_HOPS; ("none", ""); or ("unreadable", ""). Never raises."""
    return _read_session_project(AGY_PROJECT_HOOK, session_id)


def read_agy_answer(session_id):
    """The project every reader gives Antigravity session `session_id`
    (SIMP-D1-341, Option B2), read-only, as (status, project): ("ok", name or
    "") from its agy_project record (a `follow` row: its parent's); ("stamp",
    name or "") when the session in the chain with no record has a
    SessionStart stamp (pre-existing tab); ("none", "") with neither;
    ("unreadable", "") as read_agy_project. fastcheck.agy_answer mirrors it.
    Never raises."""
    return _read_session_answer(AGY_PROJECT_HOOK, session_id)


_AGY_RENAMED_RE = re.compile(r"^agy\.\d+\.old(?:\.exe)?$")
_AGY_NONINTERACTIVE_ARGS = frozenset({
    "-p", "--print", "--prompt", "--hub",
    "acp", "server", "update", "install", "login", "logout",
    "mcp", "plugin", "plugins", "agent", "agents",
    "conversations", "models", "usage", "changelog", "help",
    "remote-control", "mic-serve",
})
_AGY_NONINTERACTIVE_PREFIXES = ("-p=", "--print=", "--prompt=")
_AGY_ANCESTOR_MAX_HOPS = 16


def agy_tab_suppressed() -> bool:
    """True when Antigravity tab-anchor persistence is suppressed by the
    environment (`SIMPLEX_AGY_NO_TAB=1`, SIMP-D1-348). Fail-open: never raises."""
    try:
        return os.environ.get("SIMPLEX_AGY_NO_TAB") == "1"
    except Exception:
        return False


def _is_agy_binary_name(name: str, *, case_insensitive: Optional[bool] = None) -> bool:
    """True when `name` (basename or path) names the Antigravity CLI binary:
    exact `agy`, `agy.exe`, or auto-update renamed `agy.<digits>.old[.exe]`.
    Never matches helper scripts like `agy_trinity.py` or `agy_statusline.sh`."""
    if not isinstance(name, str) or not name:
        return False
    base = name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].strip()
    if not base:
        return False
    if case_insensitive is None:
        case_insensitive = (sys.platform == "win32")
    if case_insensitive:
        base = base.lower()
    return base in ("agy", "agy.exe") or bool(_AGY_RENAMED_RE.fullmatch(base))


def _is_noninteractive_agy_argv(argv) -> bool:
    """True when an `agy` command line's `argv[1:]` carries a headless, daemon,
    or utility subcommand/flag so it must never anchor an interactive tab."""
    if not argv or len(argv) < 2:
        return False
    for arg in argv[1:]:
        if not isinstance(arg, str):
            continue
        if arg in _AGY_NONINTERACTIVE_ARGS or arg.startswith(_AGY_NONINTERACTIVE_PREFIXES):
            return True
    return False


def _find_agy_ancestor_linux(
    start_pid: Optional[int] = None,
    proc_root: str = "/proc",
) -> Optional[Tuple[int, str]]:
    """Walk `/proc/<pid>/stat` and `/proc/<pid>/cmdline` upward (zero
    subprocesses, max 16 ancestor hops, cycle-guarded) and return
    `(pid, start_time)` for the nearest interactive `agy` ancestor, or None.
    Stops immediately at the nearest matching `agy` binary even if it is
    non-interactive (never walks past headless `agy -p` to an outer tab)."""
    try:
        pid = os.getpid() if start_pid is None else int(start_pid)
        root = Path(proc_root)
        seen = set()
        for _ in range(_AGY_ANCESTOR_MAX_HOPS + 1):
            if pid <= 1 or pid in seen:
                return None
            seen.add(pid)
            try:
                stat_text = (root / str(pid) / "stat").read_text(encoding="utf-8", errors="replace")
            except OSError:
                return None
            lp = stat_text.find("(")
            rp = stat_text.rfind(")")
            if lp < 0 or rp <= lp:
                return None
            comm = stat_text[lp + 1:rp]
            rest = stat_text[rp + 1:].split()
            if len(rest) <= 19:
                return None
            try:
                ppid = int(rest[1])
            except ValueError:
                return None
            start_time = rest[19]
            if not start_time.isdigit():
                return None
            argv = []
            try:
                raw_cmd = (root / str(pid) / "cmdline").read_bytes().rstrip(b"\x00")
                if raw_cmd:
                    argv = [part.decode("utf-8", errors="replace") for part in raw_cmd.split(b"\x00")]
            except OSError:
                argv = []
            if _is_agy_binary_name(comm, case_insensitive=False) or (
                argv and _is_agy_binary_name(argv[0], case_insensitive=False)
            ):
                if _is_noninteractive_agy_argv(argv):
                    return None
                return (pid, start_time)
            pid = ppid
    except Exception:
        pass
    return None


def _walk_windows_proc_map(start_pid: int, proc_map, get_creation_time) -> Optional[Tuple[int, str]]:
    """Walk a `pid -> (ppid, exe_name)` map upward (max 16 ancestor hops,
    cycle-guarded) and return `(pid, str(creation_time))` for the nearest
    matching `agy` ancestor, or None. Factored out for cross-platform tests."""
    pid = int(start_pid)
    seen = set()
    for _ in range(_AGY_ANCESTOR_MAX_HOPS + 1):
        if pid <= 0 or pid in seen:
            return None
        seen.add(pid)
        info = proc_map.get(pid)
        if info is None:
            return None
        ppid, exe_name = info
        if _is_agy_binary_name(exe_name, case_insensitive=True):
            ct = get_creation_time(pid)
            if ct is None:
                return None
            return (pid, str(ct))
        pid = int(ppid)
    return None


def _find_agy_ancestor_windows(start_pid: Optional[int] = None) -> Optional[Tuple[int, str]]:
    """Walk Windows ancestor processes via Win32 Toolhelp32 + GetProcessTimes
    (zero subprocesses, handles always closed). Returns `(pid, creation_time)`
    for the nearest `agy.exe` ancestor, or None. Note: Toolhelp32 does not
    expose process argv on Windows; headless suppression relies on
    SIMPLEX_AGY_NO_TAB / agy_trinity env stripping."""
    try:
        import ctypes
        from ctypes import wintypes

        TH32CS_SNAPPROCESS = 0x00000002
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32FirstW.restype = wintypes.BOOL
        kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32NextW.restype = wintypes.BOOL
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetProcessTimes.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
        ]
        kernel32.GetProcessTimes.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == INVALID_HANDLE_VALUE:
            return None
        proc_map = {}
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                proc_map[int(entry.th32ProcessID)] = (int(entry.th32ParentProcessID), entry.szExeFile)
                ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snap)

        def _get_creation_time(target_pid: int) -> Optional[int]:
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(target_pid))
            if not handle:
                return None
            try:
                ct = wintypes.FILETIME()
                et = wintypes.FILETIME()
                kt = wintypes.FILETIME()
                ut = wintypes.FILETIME()
                if not kernel32.GetProcessTimes(
                    handle, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)
                ):
                    return None
                return (int(ct.dwHighDateTime) << 32) | int(ct.dwLowDateTime)
            finally:
                kernel32.CloseHandle(handle)

        pid = os.getpid() if start_pid is None else int(start_pid)
        return _walk_windows_proc_map(pid, proc_map, _get_creation_time)
    except Exception:
        return None


def _find_agy_ancestor() -> Optional[Tuple[int, str]]:
    """Platform dispatcher for nearest interactive `agy` ancestor lookup."""
    if sys.platform.startswith("linux"):
        return _find_agy_ancestor_linux()
    if sys.platform == "win32":
        return _find_agy_ancestor_windows()
    return None


def agy_tab_key() -> Optional[str]:
    """Stable per-tab anchor key `agy-<pid>-<start_time>` for the nearest
    interactive Antigravity CLI ancestor (SIMP-D1-348), or None when suppressed,
    running under Claude Code / Hermes, or no interactive `agy` ancestor exists.
    Fail-open: never raises."""
    try:
        if agy_tab_suppressed():
            return None
        if (os.environ.get("CLAUDE_PID") or os.environ.get("CLAUDE_CODE_SESSION_ID")
                or os.environ.get("HERMES_SESSION_ID")):
            return None
        found = _find_agy_ancestor()
        if not found:
            return None
        pid, start_time = found
        key = _clean_session(f"agy-{pid}-{start_time}")
        return key or None
    except Exception:
        return None


def agy_tab_from_text(text) -> Optional[str]:
    """Parse an `agy_tab` row's JSON blob (`{"last_root": "<sid>", ...}`) and
    return the cleaned non-empty `last_root`, or None if malformed/missing."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    raw = data.get("last_root")
    if not isinstance(raw, str):
        return None
    cleaned = _clean_session(raw.strip())
    return cleaned or None


def read_agy_tab(tab_key: str) -> Tuple[str, str]:
    """Read-only lookup of an `agy_tab` pointer row (SIMP-D1-348):
    `("ok", last_root)`, `("none", "")`, or `("unreadable", "")`.
    Never creates or migrates hooks.db. Never raises."""
    try:
        key = _clean_session(tab_key or "")
        if not key:
            return "none", ""
        conn = _open_read_only()
        if conn is None:
            return "none", ""
        try:
            text = _session_project_row_text(conn, key, AGY_TAB_HOOK)
        finally:
            conn.close()
        if text is None:
            return "none", ""
        last_root = agy_tab_from_text(text)
        if not last_root:
            return "unreadable", ""
        return "ok", last_root
    except Exception:
        return "unreadable", ""


def set_agy_tab(tab_key: str, session_id: str) -> bool:
    """Upsert `agy_tab` pointer `(clean_key -> {"last_root": clean_sid, "updated_at": now})`
    and opportunistically prune `agy_tab` rows older than AGY_TAB_RETENTION_DAYS.
    Refuses empty keys/ids. Fail-open: returns False, never raises."""
    try:
        clean_key = _clean_session((tab_key or "").strip())
        clean_sid = _clean_session((session_id or "").strip())
        if not clean_key or not clean_sid:
            return False
        conn = get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state, updated_at) "
                "VALUES (?, ?, ?, CURRENT_TIMESTAMP)",
                (clean_key, AGY_TAB_HOOK, json.dumps({"last_root": clean_sid, "updated_at": _hermes_now()})),
            )
            conn.execute(
                "DELETE FROM hook_session_state WHERE hook = ? AND updated_at < datetime('now', ?)",
                (AGY_TAB_HOOK, f"-{AGY_TAB_RETENTION_DAYS} days"),
            )
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def get_state(hook: str, session_id: str, default=None):
    """Load the JSON state blob for (session, hook). Fail-open: `default`."""
    try:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                (session_id, hook)).fetchone()
        finally:
            conn.close()
        if row:
            return json.loads(row["state"])
    except Exception:
        pass
    return default


def set_state(hook: str, session_id: str, state) -> bool:
    """Upsert the JSON state blob. Fail-open: returns False, never raises."""
    try:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) VALUES (?, ?, ?)",
                (session_id, hook, json.dumps(state)))
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def log_evidence(session_id: str, kind: str, tool: str = None, passed=None,
                 scope: str = None) -> bool:
    """Append one verification-evidence row (SIMP-D2-042): kind is 'edit',
    'test' | 'lint' | 'build', or 'commit'; passed is 1/0/None. Pruned with the same
    retention as hook_events. Fail-open: returns False, never raises."""
    try:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO evidence (session_id, kind, tool, passed, scope) VALUES (?, ?, ?, ?, ?)",
                (session_id, kind, tool, passed, scope))
            conn.execute("DELETE FROM evidence WHERE created_at < datetime('now', ?)",
                         (f"-{RETENTION_DAYS} days",))
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def latest_evidence_id(session_id: str) -> int:
    """Newest evidence.id for `session_id`, or 0 when none/unreadable (read-only,
    fail-open; SIMP-D2-304). Used by protocol_gate to stamp user-turn boundaries."""
    try:
        sid = _clean_session(session_id or "")
        if not sid:
            return 0
        conn = _open_read_only()
        if conn is None:
            return 0
        try:
            row = conn.execute(
                "SELECT COALESCE(MAX(id), 0) FROM evidence WHERE session_id = ?",
                (sid,),
            ).fetchone()
        finally:
            conn.close()
        return int(row[0]) if row and row[0] is not None else 0
    except Exception:
        return 0


def log_launch(session_id: str, agent_type: str, outcome: str, reason: str = "",
               ticket: str = None, model: str = None, effort: str = None,
               tool_use_id: str = None, description: str = None) -> bool:
    """Append one agent-launch row (SIMP-D1-079): outcome is 'launched' or
    'refused'; model and effort are what the agent's definition file sets, None
    for a type that has no file. Read by `simplex agents` and by the protocol
    gate's delegation check. Pruned with the same retention as hook_events.
    Fail-open: returns False, never raises."""
    try:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO agent_launches (session_id, tool_use_id, agent_type, ticket, model, "
                "effort, outcome, reason, description) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (session_id, tool_use_id, agent_type, ticket, model, effort, outcome,
                 reason or None, (description or "")[:200] or None))
            conn.execute("DELETE FROM agent_launches WHERE created_at < datetime('now', ?)",
                         (f"-{RETENTION_DAYS} days",))
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def log_recall(session_id: str, prompt: str, transcript_path: str = None,
               situation_terms=None, injected=None, scope: str = None, lit_nodes=None):
    """Append one recall_log row (SIMP-L3-030): one per memory_recall decision.
    situation_terms, injected and lit_nodes are stored as JSON lists:
    situation_terms in the weighted form [[term, weight, source], ...] since
    SIMP-L3-033 (older rows hold plain strings; readers accept both), lit_nodes
    as [[path, strength], ...], the brightest RECALL_LIT_NODES (NULL when not
    given); scope is the session scope the hook decided in (a project name,
    'simplex_mind', or 'global' in a row logged before the scope split,
    SIMP-D1-180), which --eval replays the row under.
    Rows past RETENTION_DAYS are pruned on the way, except the ones a
    recall_misses row points at. Fail-open: returns the new row id, or None."""
    try:
        conn = get_connection()
        try:
            lit = None if lit_nodes is None else json.dumps(list(lit_nodes)[:RECALL_LIT_NODES])
            cur = conn.execute(
                "INSERT INTO recall_log (session_id, prompt_excerpt, transcript_path, situation_terms, "
                "lit_nodes, injected, scope) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (session_id, (prompt or "")[:RECALL_PROMPT_CHARS], transcript_path,
                 json.dumps(list(situation_terms or [])), lit, json.dumps(list(injected or [])), scope))
            row_id = cur.lastrowid
            conn.execute(
                "DELETE FROM recall_log WHERE created_at < datetime('now', ?) AND id NOT IN "
                "(SELECT recall_log_id FROM recall_misses WHERE recall_log_id IS NOT NULL)",
                (f"-{RETENTION_DAYS} days",))
            conn.commit()
        finally:
            conn.close()
        return row_id
    except Exception:
        return None


def log_event(hook: str, session_id: str = None, check_name: str = None,
              outcome: str = "fired", reason: str = "",
              duration_ms: int = None) -> bool:
    """Append one observability row; prunes rows past retention on the way.
    Fail-open: returns False, never raises."""
    try:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO hook_events (session_id, hook, check_name, outcome, reason, duration_ms) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (session_id, hook, check_name, outcome, reason or None, duration_ms))
            conn.execute(
                "DELETE FROM hook_events WHERE created_at < datetime('now', ?)",
                (f"-{RETENTION_DAYS} days",))
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def current_session_id() -> Optional[str]:
    """Current CLI session id from the environment, cleaned via _clean_session
    (None when unset/empty; SIMP-D2-285). Precedence:
    CLAUDE_CODE_SESSION_ID > ANTIGRAVITY_CONVERSATION_ID > HERMES_SESSION_ID
    (Hermes is ignored whenever CLAUDE_PID or CLAUDE_CODE_SESSION_ID is set,
    matching hermes_session_id()). Fail-open: never raises."""
    try:
        cc = _clean_session((os.environ.get("CLAUDE_CODE_SESSION_ID") or "").strip())
        if cc:
            return cc
        agy = _clean_session((os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "").strip())
        if agy:
            return agy
        return hermes_session_id()
    except Exception:
        return None


def get_memory_audit(session_id: str) -> dict:
    """Read-only per-session Memory Audit state (SIMP-D2-285). Never creates
    or migrates hooks.db. Returns the parsed JSON dict, or {} when absent,
    empty id, or unreadable. Fail-open: never raises."""
    try:
        sid = _clean_session(session_id or "")
        if not sid:
            return {}
        conn = _open_read_only()
        if conn is None:
            return {}
        try:
            row = conn.execute(
                "SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                (sid, MEMORY_AUDIT_HOOK),
            ).fetchone()
        finally:
            conn.close()
        if not row:
            return {}
        data = json.loads(row[0])
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def is_memory_audit_on(session_id: str) -> bool:
    """True when Memory Audit is enabled for `session_id` (read-only, fail-open)."""
    try:
        return bool(get_memory_audit(session_id).get("enabled"))
    except Exception:
        return False


def set_memory_audit(session_id: str, enabled: bool, by: str = "chat") -> bool:
    """Persist per-session Memory Audit toggle in hooks.db (SIMP-D2-285).
    Fail-open: returns True on success, False on empty id or error."""
    try:
        sid = _clean_session(session_id or "")
        if not sid:
            return False
        payload = {
            "enabled": bool(enabled),
            "set_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "by": str(by),
        }
        return set_state(MEMORY_AUDIT_HOOK, sid, payload)
    except Exception:
        return False


def record_audit_review(entry_id: str, action: str, note: Optional[str] = None,
                        session_id: Optional[str] = None) -> bool:
    """Upsert one permanent Memory Audit review row in hooks.db (SIMP-D2-285).
    Never pruned by retention. Fail-open: returns False on invalid input or error."""
    try:
        if not isinstance(entry_id, str) or not isinstance(action, str):
            return False
        eid = entry_id.strip()
        act = action.strip()
        if not eid or not act:
            return False
        clean_note = note.strip() if isinstance(note, str) and note.strip() else None
        clean_sid = _clean_session(session_id) if session_id else None
        if clean_sid == "":
            clean_sid = None
        conn = get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO memory_audit_reviews "
                "(entry_id, action, note, session_id, reviewed_at) "
                "VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
                (eid, act, clean_note, clean_sid),
            )
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def reviewed_entry_ids() -> set:
    """All entry_ids recorded in memory_audit_reviews (read-only, fail-open).
    Never creates or migrates hooks.db."""
    try:
        conn = _open_read_only()
        if conn is None:
            return set()
        try:
            rows = conn.execute("SELECT entry_id FROM memory_audit_reviews").fetchall()
        finally:
            conn.close()
        return {r[0] for r in rows}
    except Exception:
        return set()


def get_audit_reviews(entry_ids=None) -> dict:
    """Read-only lookup of memory_audit_reviews rows keyed by entry_id.
    When entry_ids is None, returns all rows; when an iterable is given,
    queries in chunks of <= 500. Never creates or migrates hooks.db. Fail-open."""
    try:
        ids = None
        if entry_ids is not None:
            ids = list(dict.fromkeys(str(i) for i in entry_ids if i is not None and str(i) != ""))
            if not ids:
                return {}
        conn = _open_read_only()
        if conn is None:
            return {}
        conn.row_factory = sqlite3.Row
        out = {}
        try:
            if ids is None:
                rows = conn.execute("SELECT * FROM memory_audit_reviews").fetchall()
                for row in rows:
                    out[row["entry_id"]] = dict(row)
            else:
                for i in range(0, len(ids), 500):
                    batch = ids[i:i + 500]
                    marks = ",".join("?" * len(batch))
                    rows = conn.execute(
                        f"SELECT * FROM memory_audit_reviews WHERE entry_id IN ({marks})",
                        batch,
                    ).fetchall()
                    for row in rows:
                        out[row["entry_id"]] = dict(row)
        finally:
            conn.close()
        return out
    except Exception:
        return {}
