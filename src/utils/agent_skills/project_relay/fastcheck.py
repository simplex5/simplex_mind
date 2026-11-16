"""
Tool: Fast hook checks (project layer spec 5.1, SIMP-D2-177, memory #575)
Purpose: What the hooks registered on every tool call (the relay) or on every
         MCP call (the ticket gate, evidence capture) read before anything heavy
         loads: this session's SessionStart stamp, straight from hooks.db,
         this Claude Code process's record (SIMP-D2-211), and whether an MCP
         tool can be an edit.

Only os at import time, so the relay's inert path stays a bare start-up:
sqlite3, json (only when a stamp or a process record must be parsed) and
generated.py (json, pathlib) load inside the calls that need them. The path,
tables and keys are the ones memory/hook_state.py writes (DB_PATH,
hook_session_state, SESSION_HOOK, PROCESS_HOOK); the tests write through
hook_state and read back here, and pin each mirror below (claude_pid,
process_key, process_record_from_text) to hook_state's answer.
"""

import os

# fastcheck.py lives at src/utils/agent_skills/project_relay/; the fifth dirname is the repo root.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))))
HOOKS_DB = os.path.join(_REPO_ROOT, "database", "hooks.db")      # hook_state.DB_PATH
STAMP_HOOK = "session"                                           # hook_state.SESSION_HOOK
PROCESS_HOOK = "process"                                         # hook_state.PROCESS_HOOK
_PROCESS_KEYS = ("current", "pending")                           # hook_state._PROCESS_KEYS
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
    conn = sqlite3.connect(sqlite_uri(HOOKS_DB), uri=True)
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
    conn = sqlite3.connect(sqlite_uri(HOOKS_DB), uri=True)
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
