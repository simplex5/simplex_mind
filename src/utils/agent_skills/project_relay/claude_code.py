"""
Tool: Project hook relay, Claude Code translator (project layer spec 4.3, 5; SIMP-D2-177)
Purpose: The hook entry point registered for SessionStart, UserPromptSubmit,
         PreToolUse, PostToolUse, Stop and SubagentStop (matcher ""). It reads
         Claude Code's hook input, hands the neutral event to core.py and turns
         the answer into Claude Code's output JSON.

Inert unless the active_project setting chose the project (ruling 1): the
resolver is pinned to the hook's session and the relay acts only when the
answer came from the session's stamp, SIMPLEX_PROJECT or the setting. In branch
mode, or with no project, it prints nothing and exits at once; a manifest in
the branch's project folder is never run. The relay is registered with matcher
"" on every tool call, so the inert path is kept to a bare Python start-up:
setting_possible() looks at SIMPLEX_PROJECT, config.json's active_project and
this session's stamp (sqlite3, read-only), and when none names a project the
relay exits before json, pathlib, the resolver, PyYAML, _common or the core are
imported.

    reads    hook_event_name, session_id, stop_hook_active, tool_name, tool_input,
             tool_response, prompt, and agent_type on SubagentStop. Never
             transcript_path or cwd. Fields checked live on Claude Code 2.1.304.
    writes   markers joined with a space as systemMessage; contexts joined with a
             blank line as hookSpecificOutput.additionalContext; a before_tool block
             as permissionDecision "deny" (push_guard's shape); a stop or
             subagent_stop block as {"decision": "block", "reason": ...}. Nothing
             to say: nothing printed.
    budget   every printed string stays within HOOK_TEXT_BUDGET UTF-16 units; a
             longer one is cut and ends with CUT_NOTE, and the cut is logged.

Guarantees: always exits 0; an internal error is logged to hooks.db and shown as
`[project-hook degraded: <reason> - run simplex doctor]`.
"""

import os
import sys
import time

# Hooks run this file by path: the agent_skills folder holds project_resolver,
# _common and the project_relay package. Only os, sys and time (and sqlite3 when
# hooks.db exists) load before setting_possible() has answered: json and
# pathlib each cost about 10 ms of start-up on D2, and this runs on every tool call.
_AGENT_SKILLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _AGENT_SKILLS)
_DATABASE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(_AGENT_SKILLS))), "database")

# What setting_possible() reads, the same files the resolver and hook_state use.
CONFIG_JSON = os.path.join(_DATABASE, "config.json")      # project_resolver._CONFIG_JSON
HOOKS_DB = os.path.join(_DATABASE, "hooks.db")            # hook_state.DB_PATH
STAMP_HOOK = "session"                                    # hook_state.SESSION_HOOK
_SESSION_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")

EVENTS = {
    "SessionStart": "session_start",
    "UserPromptSubmit": "prompt",
    "PreToolUse": "before_tool",
    "PostToolUse": "after_tool",
    "Stop": "stop",
    "SubagentStop": "subagent_stop",
}
CLAUDE_EVENTS = {neutral: claude for claude, neutral in EVENTS.items()}
ACTIVE_SOURCES = ("session", "env", "setting")

EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
SHELL_TOOLS = frozenset({"Bash", "PowerShell", "Monitor"})
AGENT_TOOLS = frozenset({"Agent"})
MCP_PREFIX = "mcp__"

CUT_NOTE = "… (cut to fit Claude Code's 10,000-character hook limit)"


def _clean_session(value) -> str:
    """The hooks' session id spelling (re.sub(r"[^A-Za-z0-9_-]", "_", ...)[:64]), without re."""
    return "".join(c if c in _SESSION_CHARS else "_" for c in str(value))[:64]


def _session_id(data) -> str:
    return _clean_session(data.get("session_id", "unknown"))


def leading_session_id(raw: str):
    """The session id when it is the payload's FIRST key with a plain string
    value, as Claude Code writes it ({"session_id":"<uuid>",...}), read without
    json; else None and the caller parses the payload. Only the first key of the
    top-level object is taken, so a session_id key nested in tool_input can
    never be read in its place."""
    rest = raw.lstrip()
    if not rest.startswith("{"):
        return None
    rest = rest[1:].lstrip()
    if not rest.startswith('"session_id"'):
        return None
    rest = rest[len('"session_id"'):].lstrip()
    if not rest.startswith(":"):
        return None
    rest = rest[1:].lstrip()
    if not rest.startswith('"'):
        return None
    end = rest.find('"', 1)
    value = rest[1:end] if end > 0 else ""
    if not value or "\\" in value:
        return None
    return _clean_session(value)


def _sqlite_uri(path: str) -> str:
    """A read-only SQLite URI for a file path, without pathlib or urllib."""
    path = os.path.abspath(path).replace("\\", "/")
    for char, code in (("%", "%25"), ("?", "%3f"), ("#", "%23")):
        path = path.replace(char, code)
    return ("file://" if path.startswith("/") else "file:///") + path + "?mode=ro"


def setting_possible(session_id: str) -> bool:
    """False only when nothing can make the setting choose a project for this
    session: no SIMPLEX_PROJECT, no `active_project` key in config.json and no
    project in this session's SessionStart stamp (hook_session_state, hook
    'session', read-only). Then the relay is inert whatever the resolver would
    say, and nothing more is imported. Each test leans to "possible": the full
    resolver then decides. A config.json or hooks.db that exists but cannot be
    read counts as possible; only a missing file counts as "nothing there"."""
    if os.environ.get("SIMPLEX_PROJECT"):
        return True
    try:
        with open(CONFIG_JSON, "rb") as f:        # bytes: no decoding to fail
            if b'"active_project"' in f.read():
                return True
    except FileNotFoundError:
        pass
    except Exception:
        return True
    if not os.path.isfile(HOOKS_DB):
        return False
    try:
        import sqlite3
        conn = sqlite3.connect(_sqlite_uri(HOOKS_DB), uri=True)
        try:
            row = conn.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                               (session_id, STAMP_HOOK)).fetchone()
        finally:
            conn.close()
        return bool(row) and '"project"' in str(row[0])
    except Exception:
        return True


def setting_project(session_id: str):
    """The active project when the setting chose it (session stamp, SIMPLEX_PROJECT
    or the setting itself), else None: branch mode and no project are inert."""
    import project_resolver
    project_resolver.use_session(session_id)
    if project_resolver.active_source() not in ACTIVE_SOURCES:
        return None
    return project_resolver.get_active_project()


def tool_of(project_name: str, name, tool_input, output=None):
    """A Claude Code tool call as a neutral core.Tool (spec 3.3)."""
    from project_relay import core, generated
    name = name if isinstance(name, str) else ""
    mcp = None
    if name.startswith(MCP_PREFIX):
        server, sep, tool = name[len(MCP_PREFIX):].partition("__")
        if server and sep and tool:
            mcp = (server, tool)
    if name in EDIT_TOOLS or (mcp is not None and name in generated.edit_tools(project_name)):
        kind = "edit"
    elif name in SHELL_TOOLS:
        kind = "shell"
    elif name in AGENT_TOOLS:
        kind = "agent"
    elif mcp is not None:
        kind = "mcp"
    else:
        kind = "other"
    return core.Tool(kind=kind, name=name, input=tool_input, output=output, mcp=mcp)


def build_call(data, event: str, session_id: str, project):
    from project_relay import core
    call = core.Call(event=event, session=session_id, project=project,
                     continuing=bool(data.get("stop_hook_active")))
    if event in core.TOOL_EVENTS:
        call.tool = tool_of(project["name"], data.get("tool_name"), data.get("tool_input"),
                            data.get("tool_response") if event == "after_tool" else None)
    elif event == "prompt":
        prompt = data.get("prompt")
        call.prompt = prompt if isinstance(prompt, str) else ""
    elif event == "subagent_stop":
        agent_type = data.get("agent_type")
        call.subagent_type = agent_type if isinstance(agent_type, str) and agent_type else None
    return call


def fit(text: str, what: str, session_id: str, event: str) -> str:
    """`text` within HOOK_TEXT_BUDGET units; a longer one is cut, ends with
    CUT_NOTE, and the cut is logged."""
    from _common import HOOK_TEXT_BUDGET, hook_text_len
    size = hook_text_len(text)
    if size <= HOOK_TEXT_BUDGET:
        return text
    room = HOOK_TEXT_BUDGET - hook_text_len(CUT_NOTE)
    # A surrogate pair split at the cut is dropped whole.
    head = text.encode("utf-16-le")[:room * 2].decode("utf-16-le", errors="ignore")
    from project_relay import core
    core.log(session_id, f"{event}/output", "cut", f"{what} {size} units cut to {HOOK_TEXT_BUDGET}")
    return head + CUT_NOTE


def render(event: str, answer, session_id: str) -> dict:
    """Claude Code's output JSON for a core.Answer; {} when there is nothing to say."""
    out = {}
    if answer.markers:
        out["systemMessage"] = fit(" ".join(answer.markers), "systemMessage", session_id, event)
    if answer.block is not None:
        reason = answer.block
        if event == "before_tool":
            out["hookSpecificOutput"] = {
                "hookEventName": CLAUDE_EVENTS[event],
                "permissionDecision": "deny",
                "permissionDecisionReason": fit(reason, "permissionDecisionReason", session_id, event),
            }
        else:
            out["decision"] = "block"
            out["reason"] = fit(reason, "reason", session_id, event)
    elif answer.contexts:
        out["hookSpecificOutput"] = {
            "hookEventName": CLAUDE_EVENTS[event],
            "additionalContext": fit("\n\n".join(answer.contexts), "additionalContext", session_id, event),
        }
    return out


def main() -> int:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8-sig")
    except Exception:
        return 0
    data = None
    session_id = leading_session_id(raw)
    if session_id is None:
        import json
        try:
            data = json.loads(raw)
        except Exception:
            return 0
        if not isinstance(data, dict):
            return 0
        session_id = _session_id(data)
    try:
        possible = setting_possible(session_id)
    except Exception:
        possible = True     # the check itself broke: the full path decides, and logs
    if not possible:
        return 0            # branch mode or no project: nothing more is imported
    import json
    t0 = time.time()
    event = None
    try:
        if data is None:
            try:
                data = json.loads(raw)
            except ValueError:
                return 0
            if not isinstance(data, dict):
                return 0
        event = EVENTS.get(data.get("hook_event_name"))
        if event is None:
            return 0
        project = setting_project(session_id)
        if not project:
            return 0
        from project_relay import core
        out = render(event, core.run_event(build_call(data, event, session_id, project)), session_id)
    except Exception as e:
        reason = f"{type(e).__name__}: {e}"
        try:
            from project_relay import core
            core.log(session_id, f"{event or 'unknown'}/relay", "degraded", reason, int((time.time() - t0) * 1000))
        except Exception:
            pass
        out = {"systemMessage": f"[project-hook degraded: {type(e).__name__} - run simplex doctor]"}
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
