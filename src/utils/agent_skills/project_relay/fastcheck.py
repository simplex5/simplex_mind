"""
Tool: Fast hook checks (project layer spec 5.1, SIMP-D2-177, memory #575)
Purpose: What the hooks registered on every tool call (the relay) or on every
         MCP call (the ticket gate, evidence capture) read before anything heavy
         loads: this session's SessionStart stamp, straight from hooks.db, and
         whether an MCP tool can be an edit.

Only os at import time, so the relay's inert path stays a bare start-up:
sqlite3, json (only when a stamp names a project) and generated.py (json,
pathlib) load inside the calls that need them. The path, table and key are the ones
memory/hook_state.py writes (DB_PATH, hook_session_state, SESSION_HOOK); the
tests write the stamp through hook_state and read it back here.
"""

import os

# fastcheck.py lives at src/utils/agent_skills/project_relay/; the fifth dirname is the repo root.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))))
HOOKS_DB = os.path.join(_REPO_ROOT, "database", "hooks.db")      # hook_state.DB_PATH
STAMP_HOOK = "session"                                           # hook_state.SESSION_HOOK
_SESSION_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")


def clean_session(value) -> str:
    """The hooks' session id spelling (re.sub(r"[^A-Za-z0-9_-]", "_", ...)[:64]), without re."""
    return "".join(c if c in _SESSION_CHARS else "_" for c in str(value))[:64]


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
