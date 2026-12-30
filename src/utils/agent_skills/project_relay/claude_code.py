"""
Tool: Project hook relay, Claude Code translator (project layer spec 4.3, 5; SIMP-D2-177)
Purpose: The hook entry point registered for SessionStart, UserPromptSubmit,
         PreToolUse, PostToolUse, Stop and SubagentStop (matcher ""). It reads
         Claude Code's hook input, hands the neutral event to core.py and turns
         the answer into Claude Code's output JSON.

Inert unless the active_project setting chose the project (ruling 1): the
relay acts only on the project the session's stamp names, or with no stamp on
SIMPLEX_PROJECT, the setting or, on SessionStart after a /clear, the tab's
process record (setting_project). In branch mode, or with no
project, it prints nothing and exits at once; a manifest in the branch's
project folder is never run. A session whose SessionStart stamp exists but
names no project is a branch-mode session for its whole life: a later
`simplex project use` elsewhere on the machine does not make its relay run that
project's commands (spec 4.4 item 1; whole-review I1). Only with no stamp at
all does the relay fall back, and hooks.db says so: on SessionStart (whose
stamp the digest writes beside this hook) to the project the digest is
stamping (after a /clear or a compaction, the tab's process record, else the
setting; SIMP-D2-211), on any other event to SIMPLEX_PROJECT or the live setting.
A Hermes session (SIMP-D1-260: HERMES_SESSION_ID in a process that is not
Claude Code's, or a hermes_project row for the session) acts only on the
project its own record names, read live (with no record, its stamp's), never on
the setting or SIMPLEX_PROJECT.
The relay is registered with matcher "" on every tool call, so the inert path
is kept to a bare Python start-up: setting_possible() reads this session's
stamp (fastcheck.stamp_state, sqlite3, read-only), then SIMPLEX_PROJECT,
config.json's active_project and this process's record, and when nothing can
name a project the relay exits before json, pathlib, the resolver, PyYAML,
_common or the core are imported.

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

# The stamp read, shared with the ticket gate and evidence capture; imports os only.
from project_relay import fastcheck     # noqa: E402

# What setting_possible() reads beside the stamp, the same file the resolver uses.
CONFIG_JSON = os.path.join(_DATABASE, "config.json")      # project_resolver._CONFIG_JSON

EVENTS = {
    "SessionStart": "session_start",
    "UserPromptSubmit": "prompt",
    "PreToolUse": "before_tool",
    "PostToolUse": "after_tool",
    "Stop": "stop",
    "SubagentStop": "subagent_stop",
}
CLAUDE_EVENTS = {neutral: claude for claude, neutral in EVENTS.items()}

EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
SHELL_TOOLS = frozenset({"Bash", "PowerShell", "Monitor"})
AGENT_TOOLS = frozenset({"Agent"})
MCP_PREFIX = "mcp__"

CUT_NOTE = "… (cut to fit Claude Code's 10,000-character hook limit)"


def _session_id(data) -> str:
    return fastcheck.clean_session(data.get("session_id", "unknown"))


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
    return fastcheck.clean_session(value)


def setting_possible(session_id: str) -> bool:
    """False when the relay is surely inert for this session: its SessionStart
    stamp names no project (branch mode, whatever the setting says now), or
    there is no stamp and neither SIMPLEX_PROJECT, nor an `active_project` key
    in config.json, nor this Claude Code process's record could name a project
    (SIMP-D2-211: without the record, a tab on a project whose setting was
    cleared elsewhere would lose its session_start hook after /clear). Then
    nothing more is imported. Each test leans to "possible": the full path then
    decides. A hooks.db or config.json that exists but cannot be read counts as
    possible; only a missing file counts as "nothing there".
    A Hermes session (fastcheck.is_hermes_session, SIMP-D1-260) is decided by
    fastcheck.hermes_answer, and an Antigravity session
    (fastcheck.is_agy_session, SIMP-D1-341) by fastcheck.agy_answer (with
    root-conversation fallback for delegated subagents): each uses its own
    record, which the stamp goes stale behind after a switch, and only with no
    record its stamp (memory SIMP-M-D1-298): possible when that names a project
    or the record cannot be read; never SIMPLEX_PROJECT or the setting."""
    if fastcheck.is_hermes_session(session_id):
        if not os.path.isfile(fastcheck.HOOKS_DB):
            return False            # no hooks.db, no record, no stamp: the session has no project
        status, project = fastcheck.hermes_answer(session_id)
        return status == "unreadable" or bool(project)
    if fastcheck.is_agy_session(session_id):
        if not os.path.isfile(fastcheck.HOOKS_DB):
            return False            # no hooks.db, no record, no stamp: the session has no project
        status, project = _agy_answer_with_root(session_id)
        return status == "unreadable" or bool(project)
    try:
        stamp = fastcheck.stamp_state(session_id)
    except Exception:
        return True
    if stamp is not None:
        return bool(stamp)          # the stamp decides: a project, or branch mode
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
    try:
        key = fastcheck.process_key(session_id)
        return bool(key) and fastcheck.process_record_may_name(key)
    except Exception:
        return True


def _registered(project_resolver, name):
    """The config of `name` when it is a registered project, else None."""
    return project_resolver.load_projects()[name] if project_resolver.is_valid_project_name(name) else None


def _hermes_project(session_id: str):
    """A Hermes session's project (fastcheck.hermes_answer): the registered
    project its record names, or with no record its SessionStart stamp
    (memory SIMP-M-D1-298); None for no hooks.db, no record and no stamp, an
    empty record, a stamp naming none or an unregistered name; raises for a
    record that cannot be read."""
    if not os.path.isfile(fastcheck.HOOKS_DB):
        return None
    status, name = fastcheck.hermes_answer(session_id)
    if status == "unreadable":
        raise RuntimeError("this Hermes session's project record cannot be read")
    if not name:
        return None
    import project_resolver
    return _registered(project_resolver, name)


def _agy_answer_with_root(session_id: str):
    """fastcheck.agy_answer(session_id), falling back to the root conversation
    when the session itself has neither an agy_project row nor a stamp."""
    status, name = fastcheck.agy_answer(session_id)
    if status == "none":
        sid = fastcheck.clean_session(session_id or "")
        root = fastcheck.agy_root_env_session()
        if sid and root and root != sid:
            status, name = fastcheck.agy_answer(root)
    return status, name


def _agy_project(session_id: str):
    """An Antigravity session's project (fastcheck.agy_answer, SIMP-D1-341):
    the registered project its record names, or with no record its SessionStart
    stamp (or, for a subagent with neither yet, its root conversation's
    answer); None for no hooks.db, none, an empty record or an unregistered
    name; raises for a record that cannot be read."""
    if not os.path.isfile(fastcheck.HOOKS_DB):
        return None
    status, name = _agy_answer_with_root(session_id)
    if status == "unreadable":
        raise RuntimeError("this Antigravity session's project record cannot be read")
    if not name:
        return None
    import project_resolver
    return _registered(project_resolver, name)


def setting_project(session_id: str, event: str = None, source: str = ""):
    """The active project when the setting (or, after a /clear, the tab's
    process record) chose it, else None: branch mode and no project are inert.
    Decided from ONE read of this session's stamp (fastcheck.stamp_state),
    never from two reads that can disagree while the digest's SessionStart
    writes the stamp beside the relay's (whole-rereview N1):
      - a stamp naming a project: that project when it is registered, else None;
      - a stamp naming no project: None, a branch-mode session for its whole
        life, whatever the setting says now (spec 4.4 item 1; whole-review I1);
      - no stamp on session_start: what the digest is about to stamp
        (SIMP-D2-211): project_resolver.choose_session_project from the
        payload's `source`, this process's key and record (fastcheck), a name
        that is not registered replaced by the setting, "take the setting" =
        the active_project setting (the digest ignores SIMPLEX_PROJECT). A
        record that names no project is inert. The digest updates the record
        only after its stamp, so a record read after that update gives the
        project the stamp holds;
      - no stamp on any other event (a hook before SessionStart):
        SIMPLEX_PROJECT, then the setting.
        Either way hooks.db says so (`no-stamp`, naming the setting, the env, or
        the chooser's why when the record chose).
    A hooks.db that cannot be read raises: main() logs it and shows the
    degraded marker, never a silent run of the live setting's project and never
    a silent drop. The resolver is not pinned to the session: its own stamp
    read (cached, and fail-open to "no stamp") would be a second read.
    A Hermes session (SIMP-D1-260) or Antigravity session (SIMP-D1-341) answers
    on every event from its own record (a `follow` row: its parent's), and only
    with no record from its stamp (or root conversation for an Antigravity
    subagent): the registered project named, else None; never SIMPLEX_PROJECT
    or the setting. A record that cannot be read raises, as an unreadable stamp
    does."""
    if fastcheck.is_hermes_session(session_id):
        return _hermes_project(session_id)
    if fastcheck.is_agy_session(session_id):
        return _agy_project(session_id)
    stamp = fastcheck.stamp_state(session_id)
    if stamp == "":
        return None                 # a branch-mode session: its stamp names no project
    import project_resolver
    project_resolver.use_session(None)
    if stamp is not None:
        return _registered(project_resolver, stamp)
    project, source_word = None, None
    if event == "session_start":
        key = fastcheck.process_key(session_id)
        read = fastcheck.process_record(key) if key and source in ("clear", "compact") else None
        choice, why = project_resolver.choose_session_project(source, bool(key), read)
        if choice == "":
            return None             # the tab's record says no project: what the digest stamps
        if choice is not None:
            project, source_word = _registered(project_resolver, choice), why
    else:
        project, source_word = _registered(project_resolver, os.environ.get("SIMPLEX_PROJECT")), "env"
    if project is None:
        project, source_word = _registered(project_resolver, project_resolver.get_active_setting()), "setting"
    if project:
        from project_relay import core
        core.log(session_id, f"{event or 'unknown'}/relay", "no-stamp",
                 f"no session stamp: using {source_word} project {project['name']}")
    return project


def tool_of(project_name: str, name, tool_input, output=None):
    """A Claude Code tool call as a neutral core.Tool (spec 3.3)."""
    from project_relay import core, generated
    name = name if isinstance(name, str) else ""
    mcp = None
    if name.startswith(MCP_PREFIX):
        server, sep, tool = name[len(MCP_PREFIX):].partition("__")
        if server and sep and tool:
            mcp = (server, tool)
    # The project's own edit tools only, not generated.watched_edit_tools: this decides which tool
    # kinds the project's own hook commands see, and a project's hook stays about its own project's
    # tools. The ticket gate and evidence capture watch every generated project's (plan step C12a).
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
        project = setting_project(session_id, event, str(data.get("source") or ""))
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
