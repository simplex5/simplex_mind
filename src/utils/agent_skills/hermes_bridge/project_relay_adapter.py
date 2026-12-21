"""Hermes translator for the project hook relay (SIMP-D1-248, project layer spec 4, 5).

The Hermes twin of project_relay/claude_code.py: one adapter registered for
several Hermes events (`hook_event_name`). It turns a Hermes hook payload into
the neutral core.Call, runs the active project's manifest commands through the
unchanged project_relay/core.py and answers in Hermes's terms.

    pre_llm_call    session_start then prompt on the session's first call for
                    the active project (a hooks.db record, RELAY_START_HOOK,
                    keyed with `project`, so resumed sessions and mid-session
                    project switches each run session_start once; SIMP-D1-308),
                    prompt alone after; markers and contexts as
                    {"context": ...}, the only answer that reaches the model
    pre_tool_call   before_tool; a block as {"action": "block", ...}; markers
                    to the marker queue (shown on the next prompt)
    post_tool_call  after_tool (output from extra.result, a JSON string
                    parsed); markers and contexts to the marker queue
    pre_verify      stop; a block as {"action": "continue", ...}; extra.attempt
                    >= 1 (a pre_verify hook already kept this turn going) is the
                    core's `continuing`; markers to the marker queue
    subagent_stop   subagent_stop, observe only: markers to the queue; a block
                    is dropped before the core sees it, so every command runs,
                    and queued as a marker (Hermes ignores the answer);
                    child_role is the subagent type

A delegated child (payload platform "subagent", bridge.CHILD_PLATFORM;
SIMP-D1-257) runs no session_start and no prompt commands, as Claude Code
fires neither for a subagent. A session with a parent in Hermes's state.db is
not a child by that alone: a compaction, /branch or reset gives the user's own
session a new id with a parent, and it runs both. Every event runs under the
session's own project (SIMP-D1-260): its hermes_project record, which for a
child follows its parent (written by bridge.ensure_project_record), so a child
of an inert parent stays inert.
Tool input (tools_of): an edit's path is made absolute; a V4A patch is one
edit per file its headers name (before_tool blocks when any file blocks);
execute_code's code is also `command`, delegate_task's goal (each task's)
also `description` and `prompt`.

Inert unless claude_code.setting_possible / setting_project name a project
(a Hermes session: its own record, else its stamp, never the setting; neither
depends on Claude fields). Hermes writes `hook_event_name` first, so the
session id is read with json; nothing else (the bridge, pathlib, PyYAML, the
core) loads before setting_possible() has answered.

Time: one deadline per invocation, RELAY_BUDGET_S from its start, under
Hermes's 30 s hook cap (plugins.hook_callback_timeout). For the call the core's
run_command is wrapped (_bounded): a command does not start with less than
RELAY_MIN_START_S left, and one that runs is given at most the time left minus
RELAY_KILL_RESERVE_S (the core's kill waits). A command not started or cut so
gives one marker `[project-hook: <project> <event> project hooks cut at 25 s
...]` and counts as allow (fail open); a before_tool block already decided
stands.

Every answer, and every queued marker text, stays under SPILL_MAX_CHARS
(Hermes's hooks.output_spill.max_chars); a longer one is cut and ends with
CUT_NOTE. Always exits 0; an internal error is shown as
`[project-hook degraded: <reason> - run simplex doctor]`.
"""

import os
import sys
import time

# Run by path: the agent_skills folder holds project_relay, this folder the bridge;
# claude_code and fastcheck import os, sys and time only.
_HERE = os.path.dirname(os.path.abspath(__file__))
_AGENT_SKILLS = os.path.dirname(_HERE)
sys.path.insert(0, _AGENT_SKILLS)
sys.path.insert(0, _HERE)
from project_relay import claude_code, fastcheck  # noqa: E402
from wiring import SPILL_MAX_CHARS  # noqa: E402  data only (SIMP-D1-250): the cut bridge.SPILL_MAX_CHARS makes

# Hermes hook event -> the neutral events it runs, in order (pre_llm_call adds
# session_start before prompt on the session's first call).
EVENTS = {
    "pre_llm_call": "prompt",
    "pre_tool_call": "before_tool",
    "post_tool_call": "after_tool",
    "pre_verify": "stop",
    "subagent_stop": "subagent_stop",
}

RELAY_BUDGET_S = 25          # one invocation, at most; the hook entry's timeout goes just above it
RELAY_KILL_RESERVE_S = 2     # kept back from a command's run for the core's kill waits (_KILL_WAIT x 2)
RELAY_MIN_START_S = 1        # a command does not start with less run time than this
RELAY_START_HOOK = "hermes_bridge_relay_start"   # hooks.db state key: session_start has run

EDIT_TOOLS = frozenset({"write_file", "patch"})
SHELL_TOOLS = frozenset({"terminal", "execute_code"})
AGENT_TOOLS = frozenset({"delegate_task"})
MCP_PREFIX = "mcp__"
# Hermes clamps an mcp__<server>__<tool> name over 64 characters to its first 55
# and "_" + 8 hex digits of its sha256 (tools/mcp_tool_schema.py, v0.22.7).
MCP_NAME_MAX = 64
MCP_HASH_LEN = 8

CUT_NOTE = f"(cut to fit Hermes's {SPILL_MAX_CHARS:,}-character hook context)"
_CUT_TAG = "project hooks cut at"


# ── tools ─────────────────────────────────────────────────────────────────────

def hermes_mcp_name(server: str, tool: str) -> str:
    """The name Hermes registers an MCP tool under: each part with every
    character outside [A-Za-z0-9_] as "_", clamped to MCP_NAME_MAX with a hash
    suffix (mcp_tool_schema.mcp_prefixed_tool_name)."""
    import hashlib
    import re
    full = MCP_PREFIX + re.sub(r"[^A-Za-z0-9_]", "_", server) + "__" + re.sub(r"[^A-Za-z0-9_]", "_", tool)
    if len(full) <= MCP_NAME_MAX:
        return full
    suffix = "_" + hashlib.sha256(full.encode("utf-8")).hexdigest()[:MCP_HASH_LEN]
    return full[:MCP_NAME_MAX - len(suffix)] + suffix


def _manifest_mcp_entries(project):
    """The (server, tool) pairs the project's before_tool / after_tool commands
    name in `mcp:<server>/<tool>` entries; tool "*" for a server glob. Empty
    when the manifest is missing or has an error (the core reports that)."""
    from project_relay import core
    try:
        manifest = core.load_manifest(project)
    except Exception:
        return []
    if manifest is None:
        return []
    pairs = []
    for event in core.TOOL_EVENTS:
        for cmd in manifest.hooks.get(event, []):
            for entry in cmd.tools or ():
                if entry.startswith("mcp:"):
                    server, _, tool = entry[4:].partition("/")
                    pairs.append((server, tool))
    return pairs


def mcp_pair(name: str, project):
    """The (server, tool) pair of a Hermes MCP tool name, or None when it is not
    one. A pair the manifest names whose Hermes name is `name` wins (Hermes
    renames a server "my-server" to my_server and clamps long names); then a
    server glob whose Hermes prefix starts the name; then the name split at
    its first "__" as Claude Code's are (a clamped name then keeps its cut
    tool part, which a server glob still matches)."""
    if not name.startswith(MCP_PREFIX):
        return None
    entries = _manifest_mcp_entries(project)
    for server, tool in entries:
        if tool != "*" and hermes_mcp_name(server, tool) == name:
            return server, tool
    for server, tool in entries:
        if tool == "*":
            prefix = hermes_mcp_name(server, "")
            if len(prefix) < MCP_NAME_MAX and name.startswith(prefix) and len(name) > len(prefix):
                return server, name[len(prefix):]
    server, sep, tool = name[len(MCP_PREFIX):].partition("__")
    return (server, tool) if server and sep and tool else None


def _hermes_edit_tools(project_name: str) -> frozenset:
    """The generation record's edit tools of the project, by their Claude Code
    names and by the names Hermes gives them."""
    from project_relay import generated
    names = set(generated.edit_tools(project_name))
    for full in list(names):
        server, sep, tool = full[len(MCP_PREFIX):].partition("__") if full.startswith(MCP_PREFIX) else ("", "", "")
        if server and sep and tool:
            names.add(hermes_mcp_name(server, tool))
    return frozenset(names)


def tool_of(project, name, tool_input, output=None):
    """A Hermes tool call as a neutral core.Tool, its input as given (tools_of
    adds the keys a command reads in Claude Code's input)."""
    from project_relay import core
    name = name if isinstance(name, str) else ""
    mcp = mcp_pair(name, project)
    if name in EDIT_TOOLS or (mcp is not None and name in _hermes_edit_tools(project["name"])):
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


# V4A patch file headers, as Hermes reads them (tools/file_tools.py, v0.22.7).
_V4A_SINGLE_RE = r"^\*\*\*\s*(?:Update|Add|Delete)\s+File:\s*(.+)$"
_V4A_MOVE_RE = r"^\*\*\*\s*Move\s+File:\s*(.+?)\s*->\s*(.+)$"


def v4a_paths(patch: str) -> list:
    """The files a V4A patch names, in header order: Update, Add and Delete
    headers, then both paths of each Move header; no repeats."""
    import re
    found = [m.group(1).strip() for m in re.finditer(_V4A_SINGLE_RE, patch, re.MULTILINE)]
    for m in re.finditer(_V4A_MOVE_RE, patch, re.MULTILINE):
        found += [m.group(1).strip(), m.group(2).strip()]
    out = []
    for path in found:
        if path and path not in out:
            out.append(path)
    return out


def _edit_base(data):
    """The folder a relative edit path is resolved against: the first of
    bridge.command_cwds (no worktrees), the guards' order: the call's workdir
    (a leading ~ expanded), the folder the bridge recorded for the session,
    TERMINAL_CWD, the ancestors' recorded folders (a subagent starts in its
    parent's), the state.db cwd of the session then of each ancestor, the
    payload cwd, this process's folder; None when none is known."""
    import bridge
    cwds = bridge.command_cwds(data, worktrees=False)
    return cwds[0] if cwds else None


def absolute_path(path: str, base) -> str:
    """`path` as a command reads Claude Code's file_path: absolute. A leading ~
    is expanded (an unknown ~user stays as given); a relative path is joined to
    `base` and normalised (as given when no base is known)."""
    expanded = os.path.expanduser(path)
    if expanded.startswith("~"):
        return path
    if os.path.isabs(expanded):
        return expanded
    return os.path.normpath(os.path.join(base, expanded)) if base else path


def _delegate_tasks(tasks):
    """delegate_task's `tasks` as Hermes reads it (delegate_tool_tasks.
    _recover_tasks_from_json_string): a list as it is; a string holding a JSON
    array, that array; any other non-empty string, the raw text; else None."""
    if isinstance(tasks, list):
        return tasks
    if not isinstance(tasks, str) or not tasks.strip():
        return None
    import json
    try:
        parsed = json.loads(tasks.strip())
    except ValueError:
        return tasks
    return parsed if isinstance(parsed, list) else tasks


def tools_of(project, data, output=None) -> list:
    """A Hermes tool call as the neutral core.Tools its commands run for, with
    the keys a command reads in Claude Code's input added beside Hermes's own:
    an edit gives one Tool per file (`file_path` absolute; a V4A patch, which
    has no `path`, one per file in its headers); execute_code's `code` is also
    `command`; delegate_task's `goal`, or each of its `tasks`' goal (one Tool
    each), is also `description` and `prompt`; a `tasks` string Hermes cannot
    parse is one call with that text as `prompt`. A generated MCP edit tool
    keeps its input as given, as under Claude Code."""
    import bridge
    name = data.get("tool_name")
    args = bridge.tool_input(data)
    if name in EDIT_TOOLS:
        paths = [args["path"]] if isinstance(args.get("path"), str) and args["path"] else []
        if not paths and isinstance(args.get("patch"), str):
            paths = v4a_paths(args["patch"])
        if not paths:
            return [tool_of(project, name, args, output)]
        base = _edit_base(data)
        return [tool_of(project, name, {**args, "file_path": absolute_path(p, base)}, output) for p in paths]
    if name in SHELL_TOOLS and isinstance(args.get("code"), str) and "command" not in args:
        return [tool_of(project, name, {**args, "command": args["code"]}, output)]
    if name in AGENT_TOOLS:
        tasks = _delegate_tasks(args.get("tasks"))
        if isinstance(tasks, str):
            return [tool_of(project, name, {**args, "prompt": tasks}, output)]
        goals = [t["goal"] for t in tasks if isinstance(t, dict) and isinstance(t.get("goal"), str)] \
            if isinstance(tasks, list) else []
        if not goals and isinstance(args.get("goal"), str):
            goals = [args["goal"]]
        if goals:
            return [tool_of(project, name, {**args, "description": g, "prompt": g}, output) for g in goals]
    return [tool_of(project, name, args, output)]


# ── calls ─────────────────────────────────────────────────────────────────────

def _attempt(ex) -> int:
    try:
        return int(ex.get("attempt") or 0)
    except (TypeError, ValueError):
        return 0


def build_call(data, event: str, session_id: str, project, tool=None):
    import bridge
    from project_relay import core
    ex = bridge.extra(data)
    call = core.Call(event=event, session=session_id, project=project, tool=tool)
    if event == "prompt":
        call.prompt = bridge.hermes_prompt(data)
    elif event == "stop":
        call.continuing = _attempt(ex) >= 1
    elif event == "subagent_stop":
        role = ex.get("child_role")
        call.subagent_type = role if isinstance(role, str) and role else None
    return call


def first_call(session_id: str, data, project_name=None) -> bool:
    """True on the session's first pre_llm_call for `project_name`, resumed
    sessions and mid-session project switches included (SIMP-D1-308): no
    RELAY_START_HOOK record yet, or the record names a different project. A
    legacy record without a `project` key still suppresses session_start. The
    record is written before session_start runs; a session with no id, or a
    record that cannot be written, falls back to extra.is_first_turn, and a
    record that cannot be read runs no session_start (never twice wins over a
    missed one)."""
    import bridge
    first_turn = bool(bridge.extra(data).get("is_first_turn"))
    if session_id == "unknown":
        return first_turn
    record = bridge.read_state(RELAY_START_HOOK, session_id)
    if record is bridge.UNREADABLE or (record is not None and not isinstance(record, dict)):
        return False
    if isinstance(record, dict):
        if "project" not in record or project_name is None or record.get("project") == project_name:
            return False
    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    state = {"started_at": stamp} if project_name is None else {"started_at": stamp, "project": project_name}
    return bridge.hook_state.set_state(RELAY_START_HOOK, session_id, state) or first_turn


# ── time ──────────────────────────────────────────────────────────────────────

class _bounded:
    """core.run_command within one deadline, for the duration of a `with`. A
    subagent_stop command's block is dropped here (Hermes ignores the answer,
    so it must not end the core's chain); each drop is logged and its marker
    kept in `dropped`."""

    def __init__(self, core, deadline: float, budget: float):
        self.core, self.deadline = core, deadline
        self.words = f"{_CUT_TAG} {budget:g} s"
        self.original = None
        self.dropped = []

    def __enter__(self):
        self.original = self.core.run_command
        self.core.run_command = self.run
        return self

    def __exit__(self, *exc):
        self.core.run_command = self.original
        return False

    def run(self, cmd, manifest, payload, env):
        import dataclasses
        left = self.deadline - time.monotonic() - RELAY_KILL_RESERVE_S
        if left < RELAY_MIN_START_S:
            return "failed", None, f"not started: {self.words}", "-"
        if left >= cmd.timeout:
            outcome, data, failure, resolved = self.original(cmd, manifest, payload, env)
        else:
            outcome, data, failure, resolved = self.original(dataclasses.replace(cmd, timeout=left), manifest,
                                                              payload, env)
            if failure and failure.startswith("timed out"):
                failure = f"stopped after {left:.1f} s: {self.words}"
        if cmd.event == "subagent_stop" and isinstance(data, dict) and data.get("block") is True:
            data = self._drop_block(cmd, payload, data)
        return outcome, data, failure, resolved

    def _drop_block(self, cmd, payload, data):
        reason = data.get("reason")
        reason = reason.strip()[:200] if isinstance(reason, str) and reason.strip() else "no reason given"
        name, session = payload["project"]["name"], payload["session"]
        self.core.log(session, f"subagent_stop/{cmd.id}", "block-dropped",
                      f"project={name}: Hermes ignores a subagent_stop answer: {reason}")
        self.dropped.append(f"[project-hook: {name} subagent_stop/{cmd.id} answered block ({reason}), "
                            f"which Hermes ignores - let through]")
        return {k: v for k, v in data.items() if k not in ("block", "reason")}


def collapse_cut(markers, project: str, event: str, budget: float):
    """The core's markers with every command the deadline stopped or never
    started folded into one marker naming the project, the event and them."""
    kept, cut = [], []
    prefix = f"[project-hook: {project} {event}/"
    for marker in markers:
        if _CUT_TAG in marker and marker.startswith(prefix):
            cut.append(marker[len(prefix):].split(" ", 1)[0])
        else:
            kept.append(marker)
    if cut:
        kept.append(f"[project-hook: {project} {event} {_CUT_TAG} {budget:g} s ({', '.join(cut)} stopped "
                    f"or not run, let through) - run simplex doctor]")
    return kept


# ── answers ───────────────────────────────────────────────────────────────────

def fit(text: str, what: str, session_id: str, event: str) -> str:
    """`text` under SPILL_MAX_CHARS; a longer one is cut, ends with CUT_NOTE, and
    the cut is logged."""
    import bridge
    limit = bridge.SPILL_MAX_CHARS
    if len(text) < limit:
        return text
    from project_relay import core
    core.log(session_id, f"{event}/output", "cut", f"{what} {len(text)} chars cut to {limit - 1}")
    return text[:limit - 2 - len(CUT_NOTE)] + "\n" + CUT_NOTE


def _queue(session_id: str, parts, event: str) -> None:
    import bridge
    text = "\n".join(p for p in parts if p)
    if text:
        bridge.queue_marker(session_id, fit(text, "queued marker", session_id, event))


def main() -> int:
    start = time.monotonic()
    try:
        raw = sys.stdin.buffer.read().decode("utf-8-sig")
    except Exception:
        return 0
    import json
    try:
        data = json.loads(raw)
    except ValueError:
        return 0
    if not isinstance(data, dict):
        return 0
    hermes_event = data.get("hook_event_name")
    if hermes_event not in EVENTS:
        return 0
    session_id = fastcheck.clean_session(data.get("session_id") or "unknown")
    try:
        possible = claude_code.setting_possible(session_id)
    except Exception:
        possible = True     # the check itself broke: the full path decides, and logs
    if not possible:
        return 0            # branch mode or no project: nothing more is imported
    event = EVENTS[hermes_event]
    try:
        import bridge
        from project_relay import core
        # A delegated child (payload platform "subagent", SIMP-D1-257) runs no session_start
        # and no prompt commands: Claude Code fires SessionStart and UserPromptSubmit for the
        # main session only. A compacted / branched / reset session is the user's own and runs
        # them. Every session's project is its own record's: a child's follows its parent.
        if hermes_event == "pre_llm_call" and bridge.payload_platform(data) == bridge.CHILD_PLATFORM:
            return 0
        if hermes_event == "pre_llm_call":
            initial = session_id == "unknown" or bridge.read_state(RELAY_START_HOOK, session_id) is None
            project = claude_code.setting_project(session_id, "session_start" if initial else event)
            if not project:
                return 0
            events = ["session_start", event] if first_call(session_id, data, project["name"]) else [event]
        else:
            project = claude_code.setting_project(session_id, event)
            if not project:
                return 0
            events = [event]
        budget = RELAY_BUDGET_S
        output = bridge.tool_result(data) if event == "after_tool" else None
        tools = tools_of(project, data, output) if event in core.TOOL_EVENTS else [None]
        markers, contexts, block = [], [], None
        with _bounded(core, start + budget, budget) as bound:
            for name in events:
                for tool in tools if name == event else [None]:
                    answer = core.run_event(build_call(data, name, session_id, project, tool))
                    markers += answer.markers
                    contexts += answer.contexts
                    block = answer.block
                    if block is not None:
                        break       # before_tool: one file blocked is the call blocked
        for name in events:
            markers = collapse_cut(markers, project["name"], name, budget)
        markers += bound.dropped
        if hermes_event == "pre_llm_call":
            text = "\n".join(p for p in (*markers, "\n\n".join(contexts)) if p)
            if text:
                print(json.dumps({"context": fit(text, "context", session_id, event)}))
        elif hermes_event == "pre_tool_call":
            if block is not None:
                bridge.emit_block(fit(block, "block message", session_id, event))
            _queue(session_id, markers, event)
        elif hermes_event == "pre_verify":
            if block is not None:
                bridge.emit_continue(fit(block, "continue message", session_id, event))
            _queue(session_id, markers, event)
        else:               # post_tool_call, subagent_stop: nothing printed reaches the model
            _queue(session_id, [*markers, *contexts], event)
    except Exception as e:
        reason = f"{type(e).__name__}: {e}"
        marker = f"[project-hook degraded: {type(e).__name__} - run simplex doctor]"
        try:
            from project_relay import core
            core.log(session_id, f"{event}/relay", "degraded", reason, int((time.monotonic() - start) * 1000))
        except Exception:
            pass
        if hermes_event == "pre_llm_call":
            print(json.dumps({"context": marker}))
        else:
            try:
                import bridge
                bridge.queue_marker(session_id, marker)
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
