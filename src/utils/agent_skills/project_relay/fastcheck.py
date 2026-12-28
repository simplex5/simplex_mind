"""
Tool: Fast hook checks (project layer spec 5.1, SIMP-D2-177, memory #575)
Purpose: What the hooks registered on every tool call (the relay) or on every
         MCP call (the ticket gate, evidence capture) read before anything heavy
         loads: this session's SessionStart stamp, straight from hooks.db,
         this Claude Code process's record (SIMP-D2-211), a Hermes session's
         own project record (SIMP-D1-260), an Antigravity session's own project
         record (SIMP-D1-341), and whether an MCP tool can be an edit.

Only os at import time, so the relay's inert path stays a bare start-up:
sqlite3, json (only when a stamp, a process record, a Hermes record or an
Antigravity record must be parsed) and generated.py (json, pathlib) load inside
the calls that need them. The path, tables and keys are the ones
memory/hook_state.py writes (DB_PATH, hook_session_state, SESSION_HOOK,
PROCESS_HOOK, HERMES_PROJECT_HOOK, AGY_PROJECT_HOOK); the tests write through
hook_state and read back here, and pin each mirror below (claude_pid,
process_key, process_record_from_text, hermes_env_session,
hermes_state_from_text, hermes_project, hermes_answer, agy_env_session,
agy_root_env_session, agy_state_from_text, agy_project, agy_answer,
stamp_project_from_text) to hook_state's answer.
"""

import os

# fastcheck.py lives at src/utils/agent_skills/project_relay/; the fifth dirname is the repo root.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))))
HOOKS_DB = os.path.join(_REPO_ROOT, "database", "hooks.db")      # hook_state.DB_PATH
STAMP_HOOK = "session"                                           # hook_state.SESSION_HOOK
PROCESS_HOOK = "process"                                         # hook_state.PROCESS_HOOK
_PROCESS_KEYS = ("current", "pending")                           # hook_state._PROCESS_KEYS
HERMES_PROJECT_HOOK = "hermes_project"                           # hook_state.HERMES_PROJECT_HOOK
HERMES_FOLLOW_HOPS = 5                                           # hook_state.HERMES_FOLLOW_HOPS
AGY_PROJECT_HOOK = "agy_project"                                 # hook_state.AGY_PROJECT_HOOK
SESSION_FOLLOW_HOPS = HERMES_FOLLOW_HOPS                         # hook_state.SESSION_FOLLOW_HOPS
_SESSION_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")
_DIGITS = frozenset("0123456789")


def clean_session(value) -> str:
    """The hooks' session id spelling (re.sub(r"[^A-Za-z0-9_-]", "_", ...)[:64]), without re."""
    return "".join(c if c in _SESSION_CHARS else "_" for c in str(value))[:64]


def claude_pid():
    """hook_state.claude_pid without re: CLAUDE_PID stripped, 1 to 10 ASCII
    digits and not all zeros, else None."""
    value = os.environ.get("CLAUDE_PID", "").strip()
    if 1 <= len(value) <= 10 and all(c in _DIGITS for c in value) and value.strip("0"):
        return value
    return None


def process_key(session_id):
    """hook_state.process_key without re: claude_pid(), except None when
    CLAUDE_CODE_SESSION_ID is set and names another session than `session_id`."""
    pid = claude_pid()
    if pid is None:
        return None
    own = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if own and clean_session(own) != clean_session(session_id or ""):
        return None
    return pid


def process_record_from_text(text):
    """hook_state.process_record_from_text: ("unreadable", {}) for text that is
    not a JSON object, else ("ok", the `current` and `pending` string values)."""
    import json
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return "unreadable", {}
    if not isinstance(data, dict):
        return "unreadable", {}
    return "ok", {k: data[k] for k in _PROCESS_KEYS if isinstance(data.get(k), str)}


def _process_row(pid):
    """The stored text of process `pid`'s record, or None (no pid, no hooks.db,
    no row). Raises when hooks.db exists but cannot be read."""
    if not pid or not os.path.isfile(HOOKS_DB):
        return None
    import sqlite3
    conn = sqlite3.connect(sqlite_uri(os.path.realpath(HOOKS_DB)), uri=True)  # db-real-path
    try:
        row = conn.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                           ("pid-" + str(pid), PROCESS_HOOK)).fetchone()
    finally:
        conn.close()
    return row[0] if row else None


def process_record(pid):
    """The record of Claude Code process `pid`, read-only, shaped as
    hook_state.read_process_record shapes it: ("none", {}) with no row,
    ("unreadable", {}) for a row that is not a JSON object, ("ok", record).
    Raises when hooks.db exists but cannot be read (as the stamp read does);
    each caller decides what that means."""
    text = _process_row(pid)
    if text is None:
        return "none", {}
    return process_record_from_text(text)


def process_record_may_name(pid) -> bool:
    """False only when process `pid` has no row, or one whose text plainly
    names no project ({}, {"current": ""}, {"current": "", "pending": ""});
    any other text counts as "could name one". Read without json. Raises when
    hooks.db exists but cannot be read."""
    text = _process_row(pid)
    if text is None:
        return False
    compact = "".join(str(text).split())
    for empty in ('"current":""', '"pending":""'):
        compact = compact.replace(empty, "")
    return not all(c in "{}," for c in compact)


def hermes_env_session():
    """hook_state.hermes_session_id without re: HERMES_SESSION_ID stripped and
    spelt the hooks' way, None when it is unset or empty, and None whenever
    CLAUDE_PID or CLAUDE_CODE_SESSION_ID is set (a Claude Code process)."""
    if os.environ.get("CLAUDE_PID") or os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return None
    return clean_session((os.environ.get("HERMES_SESSION_ID") or "").strip()) or None


def hermes_state_from_text(text):
    """hook_state.hermes_state_from_text: ("project", name), ("follow", parent
    id spelt the hooks' way), or None for a row of neither shape."""
    import json
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict) or (("project" in data) == ("follow" in data)):
        return None
    if "project" in data:
        return ("project", data["project"]) if isinstance(data["project"], str) else None
    parent = data["follow"]
    parent = clean_session(parent) if isinstance(parent, str) else ""
    return ("follow", parent) if parent else None


def _session_text(conn, sid, hook: str):
    row = conn.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                       (sid, hook)).fetchone()
    return row[0] if row else None


def _hermes_text(conn, sid):
    return _session_text(conn, sid, HERMES_PROJECT_HOOK)


def _agy_text(conn, sid):
    return _session_text(conn, sid, AGY_PROJECT_HOOK)


def is_hermes_session(session_id) -> bool:
    """The resolver's rule for a given session id (SIMP-D1-260): True when this
    process is a Hermes one (hermes_env_session) or hooks.db holds a
    hermes_project row for `session_id`, whatever its content. Read-only;
    False with no hooks.db or on any error, so a broken hooks.db never makes a
    Claude Code session a Hermes one. Never raises."""
    try:
        if hermes_env_session() is not None:
            return True
        sid = clean_session(session_id or "")
        if not sid or not os.path.isfile(HOOKS_DB):
            return False
        import sqlite3
        conn = sqlite3.connect(sqlite_uri(os.path.realpath(HOOKS_DB)), uri=True)  # db-real-path
        try:
            return _hermes_text(conn, sid) is not None
        finally:
            conn.close()
    except Exception:
        return False


def _session_chain(conn, sid, hook: str):
    seen = set()
    for _ in range(SESSION_FOLLOW_HOPS + 1):
        if sid in seen:
            return "unreadable", ""
        seen.add(sid)
        text = _session_text(conn, sid, hook)
        if text is None:
            return "none", sid
        parsed = hermes_state_from_text(text)
        if parsed is None:
            return "unreadable", ""
        kind, value = parsed
        if kind == "project":
            return "ok", value
        sid = value
    return "unreadable", ""


def _hermes_chain(conn, sid):
    """hook_state._hermes_chain: ("ok", name or ""), ("none", the session in
    the chain with no row), or ("unreadable", "")."""
    return _session_chain(conn, sid, HERMES_PROJECT_HOOK)


def _agy_chain(conn, sid):
    """Follow Antigravity session `sid`'s agy_project record through `follow`
    links: ("ok", name or ""), ("none", the session in the chain with no row),
    or ("unreadable", "")."""
    return _session_chain(conn, sid, AGY_PROJECT_HOOK)


def stamp_project_from_text(text):
    """hook_state.stamp_project_from_text: the name, "" for a stamp naming
    none, None for text that is not a JSON object."""
    import json
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    project = data.get("project")
    return project if isinstance(project, str) and project else ""


def _session_read(hook: str, session_id, stamp_fallback: bool):
    try:
        sid = clean_session(session_id or "")
        if not sid:
            return "none", ""
        if not os.path.isfile(HOOKS_DB):
            return "unreadable", ""
        import sqlite3
        conn = sqlite3.connect(sqlite_uri(os.path.realpath(HOOKS_DB)), uri=True)  # db-real-path
        try:
            status, value = _session_chain(conn, sid, hook)
            if status != "none":
                return status, value
            if not stamp_fallback:
                return "none", ""
            row = conn.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                               (value, STAMP_HOOK)).fetchone()
        finally:
            conn.close()
        stamped = stamp_project_from_text(row[0]) if row else None
        return ("none", "") if stamped is None else ("stamp", stamped)
    except Exception:
        return "unreadable", ""


def hermes_project(session_id):
    """hook_state.read_hermes_project, read-only: ("ok", name or ""), a `follow`
    row answered by its parent's record up to HERMES_FOLLOW_HOPS links;
    ("none", "") when the session or a parent it follows has no row;
    ("unreadable", "") with no hooks.db, a row of neither shape, a loop, a sixth
    link or any error. Never raises."""
    return _session_read(HERMES_PROJECT_HOOK, session_id, stamp_fallback=False)


def hermes_answer(session_id):
    """hook_state.read_hermes_answer, read-only: the record's ("ok", name or
    ""); with no record, the SessionStart stamp of the session that lacks one
    ("stamp", name or ""); no record and no stamp ("none", ""); ("unreadable",
    "") as hermes_project. What the relay and the agent guard decide a Hermes
    session's project from. Never raises."""
    return _session_read(HERMES_PROJECT_HOOK, session_id, stamp_fallback=True)


def agy_env_session():
    """hook_state.agy_session_id without re: ANTIGRAVITY_CONVERSATION_ID
    stripped and spelt the hooks' way, None when it is unset or empty, and None
    whenever CLAUDE_PID, CLAUDE_CODE_SESSION_ID or HERMES_SESSION_ID is set
    (a Claude Code or Hermes process)."""
    if (os.environ.get("CLAUDE_PID") or os.environ.get("CLAUDE_CODE_SESSION_ID")
            or os.environ.get("HERMES_SESSION_ID")):
        return None
    return clean_session((os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "").strip()) or None


def agy_root_env_session():
    """hook_state.agy_root_session_id without re: ANTIGRAVITY_ROOT_CONVERSATION_ID
    stripped and spelt the hooks' way, None when agy_env_session() is None or
    the root variable is unset or empty."""
    if agy_env_session() is None:
        return None
    return clean_session((os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID") or "").strip()) or None


def agy_state_from_text(text):
    """hook_state.agy_state_from_text: ("project", name), ("follow", parent id
    spelt the hooks' way), or None for a row of neither shape."""
    return hermes_state_from_text(text)


def is_agy_session(session_id) -> bool:
    """The resolver's rule for a given session id (SIMP-D1-341): True when this
    process is an Antigravity one (agy_env_session) or hooks.db holds an
    agy_project row for `session_id`, whatever its content. Read-only; False
    with no hooks.db or on any error. Never raises."""
    try:
        if agy_env_session() is not None:
            return True
        sid = clean_session(session_id or "")
        if not sid or not os.path.isfile(HOOKS_DB):
            return False
        import sqlite3
        conn = sqlite3.connect(sqlite_uri(os.path.realpath(HOOKS_DB)), uri=True)  # db-real-path
        try:
            return _agy_text(conn, sid) is not None
        finally:
            conn.close()
    except Exception:
        return False


def agy_project(session_id):
    """hook_state.read_agy_project, read-only: ("ok", name or ""), a `follow`
    row answered by its parent's record up to SESSION_FOLLOW_HOPS links;
    ("none", ""); or ("unreadable", ""). Never raises."""
    return _session_read(AGY_PROJECT_HOOK, session_id, stamp_fallback=False)


def agy_answer(session_id):
    """hook_state.read_agy_answer, read-only: the record's ("ok", name or "");
    with no record, the SessionStart stamp of the session that lacks one
    ("stamp", name or ""); no record and no stamp ("none", ""); ("unreadable",
    "") as agy_project. Never raises."""
    return _session_read(AGY_PROJECT_HOOK, session_id, stamp_fallback=True)


def sqlite_uri(path: str) -> str:
    """A read-only SQLite URI for a file path, without pathlib or urllib."""
    path = os.path.abspath(path).replace("\\", "/")
    for char, code in (("%", "%25"), ("?", "%3f"), ("#", "%23")):
        path = path.replace(char, code)
    return ("file://" if path.startswith("/") else "file:///") + path + "?mode=ro"


def stamp_state(session_id: str):
    """This session's SessionStart stamp: None when there is none (no hooks.db,
    no row: a hook before SessionStart), "" for a stamp that names no project
    (a branch-mode session), else the project it names. Raises when hooks.db
    exists but cannot be read; each caller decides what that means."""
    if not os.path.isfile(HOOKS_DB):
        return None
    import sqlite3
    conn = sqlite3.connect(sqlite_uri(os.path.realpath(HOOKS_DB)), uri=True)  # db-real-path
    try:
        row = conn.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                           (session_id, STAMP_HOOK)).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    if '"project"' not in str(row[0]):
        return ""                       # branch mode: decided without json
    import json
    state = json.loads(row[0])
    project = state.get("project") if isinstance(state, dict) else None
    return project if isinstance(project, str) and project else ""


def stamped_project(session_id: str):
    """The project this session's SessionStart stamp names, or None: no hooks.db,
    no stamp, or a stamp without a project (branch mode). Raises when hooks.db
    exists but cannot be read; each caller decides what that means."""
    return stamp_state(session_id) or None


def not_an_mcp_edit(tool, session_id: str) -> bool:
    """True only for an `mcp__` tool that the generation record does not list
    as an edit for any generated project, nor for this session's stamped
    project (generated.watched_edit_tools; plan step C12a: every session
    watches every generated project's edit tools, branch mode too). A read
    action of a listed tool is False here: the full path skips it. Any other
    tool is False: the hook's full path decides. Raises when hooks.db cannot be
    read; a caller that must never skip an edit treats that as False."""
    if not isinstance(tool, str) or not tool.startswith("mcp__"):
        return False
    project = stamped_project(session_id)
    try:
        from . import generated
    except ImportError:
        from project_relay import generated
    return tool not in generated.watched_edit_tools(project)
