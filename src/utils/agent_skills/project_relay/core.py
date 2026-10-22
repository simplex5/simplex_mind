"""
Tool: Project hook relay, the agent-neutral core (project layer spec 3, 4; SIMP-D2-177)
Purpose: Runs the active project's hook commands for one brain event. It loads
         and checks the hooks part of the project's manifest, picks the commands
         of the event (and, before and after a tool, of the tool's kind), runs
         them one after another with the documented input and environment, reads
         their answers and gives back markers, contexts and at most one block.

It never sees an agent's field names: a translator (claude_code.py) builds the
neutral Call and turns the Answer into the agent's output. Another agent later
means one more translator, not a change here.

    events      session_start | prompt | before_tool | after_tool | stop | subagent_stop
    manifest    projects.yaml `manifest:` (relative to the project path), default
                simplex.yaml in the project root; outside the project folder is refused;
                a missing default file means no extras
    commands    run in the order written; the first block ends the chain
    failures    a non-zero exit, a timeout, a command that cannot start or an answer
                that is not one JSON object is treated as allow, with a marker
                `[project-hook: <project> <event>/<id> <what> - run simplex doctor]`
    manifest    any error: no command of the manifest runs, the error is logged on
    errors      every event and the marker is shown once per session (ruling 3)
    repeat      true only on stop / subagent_stop, when the agent says this stop
                follows a block and this same command blocked the previous call of
                that event in this session (ruling 4)

Every command run is one hooks.db event (hook `project_relay`, check `<event>/<id>`).
Other top-level manifest keys (roles, procedures, mcp_servers, ...) belong to the
generator (plan step C8) and are accepted here unchecked.
"""

import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from typing import Any, Dict, List, Optional, Tuple

# core.py lives at src/utils/agent_skills/project_relay/; four parents up is the repo root.
REPO_ROOT = Path(__file__).resolve().parents[4]
# SIMPLEX_STATE_DIR is <STATE_ROOT>/<project>/<session>/ (ruling 7), created by the relay.
STATE_ROOT = REPO_ROOT / "database" / "relay-state"

CONTRACT = 1
MANIFEST_VERSION = 1
DEFAULT_MANIFEST = "simplex.yaml"
HOOK = "project_relay"                  # hooks.db hook name: events, the once-per-session marker flag
REPEAT_HOOK = "project_relay_repeat"    # hooks.db state: the command that blocked the last stop call

EVENTS = ("session_start", "prompt", "before_tool", "after_tool", "stop", "subagent_stop")
# Spec 5.3: the most one event's commands may take together, in seconds. Each is
# the timeout the relay is registered with in .claude/settings.json (60 s on
# SessionStart, 30 s on UserPromptSubmit, PreToolUse and PostToolUse, 180 s on
# Stop and SubagentStop) minus 5 s for the relay itself; Claude Code kills the
# whole relay at its registered timeout. A test holds the two together.
EVENT_TIMEOUT_LIMITS = {"session_start": 55, "prompt": 25, "before_tool": 25, "after_tool": 25,
                        "stop": 175, "subagent_stop": 175}
TOOL_EVENTS = frozenset({"before_tool", "after_tool"})
BLOCK_EVENTS = frozenset({"before_tool", "stop", "subagent_stop"})
CONTEXT_EVENTS = frozenset({"session_start", "prompt", "after_tool"})
REPEAT_EVENTS = frozenset({"stop", "subagent_stop"})

RUN_KINDS = ("brain-python", "project-python", "program")
TOOL_KINDS = ("edit", "shell", "agent", "mcp", "other")      # what a command receives as tool.kind
COMMAND_KEYS = frozenset({"id", "run", "script", "program", "args", "timeout", "tools"})
_ID_RE = re.compile(r"[a-z0-9_-]+")
_TOOLS_RE = re.compile(r"edit|shell|agent|any|mcp:[^/\s]+/[^/\s]+")
_WINDOWS = os.name == "nt"
_KILL_WAIT = 1      # seconds to collect a killed command's pipes, once its whole tree is gone


class ManifestError(Exception):
    """The manifest cannot be used; its message is the marker's short reason."""


@dataclass
class Tool:
    """A tool call in brain terms. `kind` is one of TOOL_KINDS, `name` the
    agent's own name (logging only), `mcp` the (server, tool) pair of an MCP
    tool, which `mcp:<server>/<tool>` entries match."""
    kind: str
    name: str
    input: Any = None
    output: Any = None
    mcp: Optional[Tuple[str, str]] = None


@dataclass
class Call:
    """One brain event of one session. `project` is the resolved project config
    (name, path, manifest). `continuing` is the agent's word that this stop
    follows a block in the same turn (Claude Code's stop_hook_active)."""
    event: str
    session: str
    project: Dict[str, Any]
    continuing: bool = False
    tool: Optional[Tool] = None
    prompt: Optional[str] = None
    subagent_type: Optional[str] = None


@dataclass
class Answer:
    markers: List[str] = field(default_factory=list)
    contexts: List[str] = field(default_factory=list)
    block: Optional[str] = None         # the reason, when a command blocked


@dataclass
class Command:
    id: str
    event: str
    run: str
    timeout: float
    script: Optional[Path] = None
    program: Optional[str] = None
    args: List[str] = field(default_factory=list)
    tools: Optional[Tuple[str, ...]] = None


@dataclass
class Manifest:
    root: Path
    hooks: Dict[str, List[Command]]
    python: Optional[Path] = None


# ── hooks.db ──────────────────────────────────────────────────────────────────

def hook_state():
    """hook_state as the hooks load it: the module already loaded under either
    name, else the top-level `hook_state` from the memory folder (the
    resolver's spelling, so a hook process holds one copy)."""
    for name in ("memory.hook_state", "hook_state"):
        mod = sys.modules.get(name)
        if mod is not None:
            return mod
    memory_dir = str(Path(__file__).resolve().parents[1] / "memory")
    if memory_dir not in sys.path:
        sys.path.insert(0, memory_dir)
    import hook_state as mod
    return mod


def log(session: str, check: str, outcome: str, reason: str = "", duration_ms: int = None) -> None:
    try:
        hook_state().log_event(HOOK, session, check, outcome, reason=reason[:500], duration_ms=duration_ms)
    except Exception:
        pass


# ── manifest ──────────────────────────────────────────────────────────────────

def _root(project) -> Path:
    return Path(os.path.abspath(Path(str(project["path"])).expanduser()))


def manifest_path(project) -> Optional[Path]:
    """The project's manifest file, or None when the default file is missing.
    Raises ManifestError for a path outside the project folder or a named
    `manifest:` file that does not exist."""
    root = _root(project)
    named = project.get("manifest")
    path = root / Path(str(named or DEFAULT_MANIFEST)).expanduser()
    if not path.resolve().is_relative_to(root.resolve()):
        raise ManifestError(f"manifest {named} is outside the project folder")
    if not path.is_file():
        if named:
            raise ManifestError(f"manifest {named} not found")
        return None
    return path


def load_manifest(project) -> Optional[Manifest]:
    """The checked hooks part of the project's manifest, or None (no manifest).
    Raises ManifestError on any error."""
    path = manifest_path(project)
    if path is None:
        return None
    try:
        import yaml
    except ImportError:
        raise ManifestError("PyYAML is not installed for the hook's Python") from None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        raise ManifestError(f"{path.name} unreadable: {type(e).__name__}") from None
    return validate(data, _root(project))


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_python(root: Path, value) -> Path:
    """The `python:` path as written: normalized, symlinks NOT followed (a
    venv's interpreter is a symlink out of the project on macOS and Linux),
    inside the project folder, with a pyvenv.cfg in the venv folder above the
    interpreter's folder (spec 3.2)."""
    if not isinstance(value, str) or not value.strip():
        raise ManifestError("python: must be a path")
    path = Path(os.path.normpath(os.path.join(str(root), os.path.expanduser(value))))
    if not PurePath(path).is_relative_to(PurePath(os.path.normpath(str(root)))):
        raise ManifestError(f"python: {value} is outside the project folder")
    if not (path.parent.parent / "pyvenv.cfg").is_file():
        raise ManifestError(f"python: {value} has no pyvenv.cfg in its venv folder")
    return path


def _program_refused(name: str) -> Optional[str]:
    """Why a program is refused on this platform, or None. On Windows only an
    .exe runs: .cmd and .bat go through cmd.exe, which re-parses arguments."""
    if not _WINDOWS:
        return None
    suffix = PurePath(name).suffix.lower()
    if suffix and suffix != ".exe":
        return f"program {name} is not an .exe"
    resolved = shutil.which(name)
    if resolved and not resolved.lower().endswith(".exe"):
        return f"program {name} resolves to {PurePath(resolved).name}, not an .exe"
    return None


def validate(data, root: Path) -> Manifest:
    """Check the hooks part of a parsed manifest (spec 3, 3.2, 3.3)."""
    if not isinstance(data, dict):
        raise ManifestError("not a YAML mapping")
    version = data.get("version")
    if type(version) is not int or version != MANIFEST_VERSION:
        raise ManifestError("version is missing" if version is None else f"unknown version {version!r}")
    python = _check_python(root, data["python"]) if data.get("python") is not None else None
    programs = data.get("programs") or []
    if not isinstance(programs, list) or not all(isinstance(p, str) and p for p in programs):
        raise ManifestError("programs: must be a list of names")
    hooks = data.get("hooks") or {}
    if not isinstance(hooks, dict):
        raise ManifestError("hooks: must be a mapping of events")
    root_real = root.resolve()
    seen = set()
    result: Dict[str, List[Command]] = {}
    for event, entries in hooks.items():
        if event not in EVENTS:
            raise ManifestError(f"unknown hook event {event!r}")
        entries = entries or []
        if not isinstance(entries, list):
            raise ManifestError(f"hooks.{event} must be a list")
        for n, entry in enumerate(entries):
            where = f"hooks.{event}[{n}]"
            if not isinstance(entry, dict):
                raise ManifestError(f"{where} is not a mapping")
            cid = entry.get("id")
            if not isinstance(cid, str) or not _ID_RE.fullmatch(cid):
                raise ManifestError(f"{where}: id must be a slug (a-z, 0-9, -, _)")
            where = f"{event}/{cid}"
            if cid in seen:
                raise ManifestError(f"duplicate id {cid}")
            seen.add(cid)
            unknown = sorted(set(entry) - COMMAND_KEYS)
            if unknown:
                raise ManifestError(f"{where}: unknown key {', '.join(map(str, unknown))}")
            run = entry.get("run", "brain-python")
            if run not in RUN_KINDS:
                raise ManifestError(f"{where}: run must be one of {', '.join(RUN_KINDS)}")
            timeout = entry.get("timeout")
            if timeout is None:
                raise ManifestError(f"{where}: timeout is required")
            if not _is_number(timeout) or timeout <= 0:
                raise ManifestError(f"{where}: timeout must be a positive number")
            args = entry.get("args", [])
            if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
                raise ManifestError(f"{where}: args must be a list of strings")
            tools = entry.get("tools")
            if tools is not None:
                if event not in TOOL_EVENTS:
                    raise ManifestError(f"{where}: tools is allowed on before_tool and after_tool only")
                if not isinstance(tools, list) or not tools or \
                        not all(isinstance(t, str) and _TOOLS_RE.fullmatch(t) for t in tools):
                    raise ManifestError(f"{where}: tools must list edit, shell, agent, any or mcp:<server>/<tool>")
                tools = tuple(tools)
            cmd = Command(id=cid, event=event, run=run, timeout=float(timeout), args=list(args), tools=tools)
            if run == "program":
                program = entry.get("program")
                if entry.get("script") is not None:
                    raise ManifestError(f"{where}: script is for brain-python and project-python")
                if not isinstance(program, str) or not program:
                    raise ManifestError(f"{where}: program is required for run: program")
                if program not in programs:
                    raise ManifestError(f"{where}: program {program} is not listed in programs:")
                refused = _program_refused(program)
                if refused:
                    raise ManifestError(f"{where}: {refused}")
                cmd.program = program
            else:
                script = entry.get("script")
                if entry.get("program") is not None:
                    raise ManifestError(f"{where}: program is for run: program")
                if not isinstance(script, str) or not script:
                    raise ManifestError(f"{where}: script is required for run: {run}")
                resolved = (root / Path(script).expanduser()).resolve()
                if not resolved.is_relative_to(root_real):
                    raise ManifestError(f"{where}: script {script} is outside the project folder")
                if run == "project-python" and python is None:
                    raise ManifestError(f"{where}: run: project-python needs python:")
                cmd.script = resolved
            result.setdefault(event, []).append(cmd)
        _check_event_timeouts(event, result.get(event, []))
    return Manifest(root=root, hooks=result, python=python)


def _check_event_timeouts(event: str, commands: List[Command]) -> None:
    """One event's commands run one after another, so their timeouts add up;
    the sum must stay within the event's limit (spec 5.3)."""
    limit = EVENT_TIMEOUT_LIMITS[event]
    total = math.fsum(c.timeout for c in commands)
    if total > limit:
        listed = ", ".join(f"{c.id} {_seconds(c.timeout)}" for c in commands)
        raise ManifestError(f"hooks.{event}: timeouts add up to {_seconds(total)} s ({listed}); "
                            f"the limit for {event} is {limit} s (Claude Code's {limit + 5} s minus 5)")


def _seconds(value: float) -> str:
    """`170` for 170.0; the full value when the short form would round it (a sum
    of 175.0000001 must not print as the limit it exceeds)."""
    short = f"{value:g}"
    return short if float(short) == value else repr(value)


# ── matching ──────────────────────────────────────────────────────────────────

def _kind_matches(entry: str, tool: Tool) -> bool:
    if entry == "any":
        return True
    if entry.startswith("mcp:"):
        server, _, name = entry[4:].partition("/")
        return tool.mcp is not None and tool.mcp[0] == server and name in ("*", tool.mcp[1])
    return tool.kind == entry


def matches(cmd: Command, tool: Optional[Tool]) -> bool:
    """Whether a command runs for this call's tool. A command with no `tools:`
    matches every tool; outside before_tool / after_tool there is no tool."""
    if cmd.tools is None or cmd.event not in TOOL_EVENTS:
        return True
    return tool is not None and any(_kind_matches(entry, tool) for entry in cmd.tools)


# ── one command ───────────────────────────────────────────────────────────────

def command_input(call: Call, repeat: bool) -> Dict[str, Any]:
    """The JSON object a command reads on stdin (spec 4.2): exactly these
    fields, `tool` / `prompt` / `subagent` only on their events."""
    data: Dict[str, Any] = {
        "contract": CONTRACT,
        "event": call.event,
        "session": call.session,
        "project": {"name": call.project["name"], "path": str(_root(call.project))},
        "repeat": repeat,
    }
    if call.event in TOOL_EVENTS:
        tool = call.tool or Tool(kind="other", name="")
        data["tool"] = {"kind": tool.kind, "name": tool.name, "input": tool.input}
        if call.event == "after_tool":
            data["tool"]["output"] = tool.output
    if call.event == "prompt":
        data["prompt"] = call.prompt or ""
    if call.event == "subagent_stop":
        data["subagent"] = {"type": call.subagent_type}
    return data


def command_env(call: Call, state_dir: Path) -> Dict[str, str]:
    env = dict(os.environ)
    env.update({
        "SIMPLEX_CONTRACT": str(CONTRACT),
        "SIMPLEX_EVENT": call.event,
        "SIMPLEX_PROJECT": call.project["name"],
        "SIMPLEX_PROJECT_PATH": str(_root(call.project)),
        "SIMPLEX_SESSION": call.session,
        "SIMPLEX_STATE_DIR": str(state_dir),
    })
    return env


def _argv(cmd: Command, manifest: Manifest) -> Tuple[Optional[List[str]], str]:
    """(argument list, resolved interpreter or program path); the list is None
    when the command cannot run, the second item then says why."""
    if cmd.run == "brain-python":
        return [sys.executable, "-S", str(cmd.script), *cmd.args], sys.executable
    if cmd.run == "project-python":
        return [str(manifest.python), str(cmd.script), *cmd.args], str(manifest.python)
    resolved = shutil.which(cmd.program)
    if not resolved:
        return None, f"program {cmd.program} not found on the hook's PATH"
    if _WINDOWS and not resolved.lower().endswith(".exe"):
        return None, f"program {cmd.program} resolves to {resolved}, not an .exe"
    return [resolved, *cmd.args], resolved


def kill_tree(proc) -> None:
    """Kill a command and every process it started (spec 5.3: the relay kills a
    command at its own timeout; `uv run ... python` is two processes). On
    Windows through taskkill /T from System32, on macOS and Linux by killing
    the command's own process group. Never raises."""
    try:
        if _WINDOWS:
            taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
            subprocess.run([str(taskkill), "/T", "/F", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=_KILL_WAIT)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


def run_command(cmd: Command, manifest: Manifest, payload: Dict[str, Any], env: Dict[str, str]):
    """Run one command. Returns (outcome, answer dict or None, failure or None,
    resolved path); outcome is 'ok' or 'failed', failure the marker's words."""
    argv, resolved = _argv(cmd, manifest)
    if argv is None:
        return "failed", None, "could not start: " + resolved, resolved
    try:
        # Its own session on macOS and Linux, so a timeout kills what it started too.
        proc = subprocess.Popen(argv, cwd=str(manifest.root), env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                start_new_session=not _WINDOWS)
    except (OSError, ValueError) as e:
        return "failed", None, f"could not start: {type(e).__name__}", resolved
    stdin = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    try:
        out, _err = proc.communicate(stdin, timeout=cmd.timeout)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        try:
            proc.communicate(timeout=_KILL_WAIT)
        except Exception:
            pass
        return "failed", None, f"timed out after {cmd.timeout:g} s", resolved
    if proc.returncode != 0:
        return "failed", None, f"exited {proc.returncode}", resolved
    text = out.decode("utf-8-sig", errors="replace").strip()
    if not text:
        return "ok", {}, None, resolved
    try:
        answer = json.loads(text)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        return "failed", None, "answered unreadable JSON", resolved
    return "ok", answer, None, resolved


# ── one event ─────────────────────────────────────────────────────────────────

def _marker_once(session: str, project: str) -> bool:
    """True the first time this session meets a manifest error of `project`."""
    hs = hook_state()
    state = hs.get_state(HOOK, session) or {}
    marked = state.get("manifest_error_marked") or []
    if project in marked:
        return False
    state["manifest_error_marked"] = marked + [project]
    hs.set_state(HOOK, session, state)
    return True


def _take_answer(call: Call, cmd: Command, data: Dict[str, Any], answer: Answer) -> bool:
    """Fold one command's answer into `answer`; True when it blocked. Fields
    the event does not allow are ignored and noted in hooks.db."""
    allowed = {"marker"}
    if call.event in BLOCK_EVENTS:
        allowed |= {"block", "reason"}
    if call.event in CONTEXT_EVENTS:
        allowed.add("context")
    ignored = sorted(k for k in data if k not in allowed)
    marker, context, block = data.get("marker"), data.get("context"), data.get("block")
    if "marker" in data and not isinstance(marker, str):
        ignored.append("marker (not text)")
    elif marker:
        answer.markers.append(marker)
    if "context" in allowed and "context" in data and not isinstance(context, str):
        ignored.append("context (not text)")
    elif "context" in allowed and context:
        answer.contexts.append(context)
    blocked = False
    if "block" in allowed and "block" in data:
        if block is True:
            reason = data.get("reason")
            answer.block = reason if isinstance(reason, str) and reason.strip() else \
                f"[project-hook: {call.project['name']} {call.event}/{cmd.id}] blocked (no reason given)"
            blocked = True
        elif block is not False:
            ignored.append("block (not true or false)")
    if ignored:
        log(call.session, f"{call.event}/{cmd.id}", "ignored-field",
            f"not allowed on {call.event}: {', '.join(ignored)}")
    return blocked


def run_event(call: Call) -> Answer:
    """Run the project's commands for one event and return what they said."""
    answer = Answer()
    name = call.project["name"]
    try:
        manifest = load_manifest(call.project)
    except ManifestError as e:
        log(call.session, f"{call.event}/manifest", "manifest-error", f"project={name}: {e}")
        if _marker_once(call.session, name):
            answer.markers.append(f"[project-hook: {name} manifest error: {e} - run simplex doctor]")
        return answer
    if manifest is None:
        return answer
    commands = [c for c in manifest.hooks.get(call.event, []) if matches(c, call.tool)]
    if not commands:
        return answer
    state_dir = STATE_ROOT / name / call.session
    state_dir.mkdir(parents=True, exist_ok=True)
    env = command_env(call, state_dir)
    track = call.event in REPEAT_EVENTS
    last_block = (hook_state().get_state(REPEAT_HOOK, call.session) or {}).get(call.event) if track else None
    blocked_by = None
    for cmd in commands:
        repeat = track and call.continuing and last_block == cmd.id
        t0 = time.time()
        outcome, data, failure, resolved = run_command(cmd, manifest, command_input(call, repeat), env)
        duration = int((time.time() - t0) * 1000)
        check = f"{call.event}/{cmd.id}"
        if failure:
            log(call.session, check, outcome, f"project={name} path={resolved}: {failure}", duration)
            answer.markers.append(f"[project-hook: {name} {check} {failure} - run simplex doctor]")
            continue
        blocked = _take_answer(call, cmd, data, answer)
        log(call.session, check, "blocked" if blocked else outcome,
            f"project={name} path={resolved} repeat={repeat}", duration)
        if blocked:
            blocked_by = cmd.id
            break
    if track:
        hs = hook_state()
        state = hs.get_state(REPEAT_HOOK, call.session) or {}
        state[call.event] = blocked_by
        hs.set_state(REPEAT_HOOK, call.session, state)
    return answer
