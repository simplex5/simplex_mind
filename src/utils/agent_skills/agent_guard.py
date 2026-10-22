"""
Tool: Agent Guard (PreToolUse hook - SIMP-D1-079)
Purpose: Deterministic enforcement of how subagents are launched and what the
         report-only ones may write. A rule in prose ("use low effort for
         mechanical work") was rejected by the user on 2026-10-13: "we can't
         make it a suggestion or it won't be followed". On that day three
         bookkeeping jobs went to the built-in general-purpose agent, which has
         no definition file and ran at the session's own model and effort.

Fires on Agent, Write and Skill tool calls (settings.json matcher
`Agent|Write|Skill`).

Agent (a launch):
- DENIED when the call carries its own `model` or `effort`. Model and effort
  are set only in agent definition files; a per-call model overrides the file.
- DENIED, after that check, when the type is a generated `<p>--<role>` agent of
  a project other than the session's own (the project rule below).
- DENIED when the agent type has no definition file and is not on
  ALLOW_WITHOUT_FILE. A definition is looked for in `.claude/agents/` of the
  project and of the brain, in `~/.claude/agents/`, and, for a `plugin:name`
  type, in that installed plugin's `agents/` folder.
- Every decision is one row in hooks.db `agent_launches` (type, the ticket ids
  named in the launch, the model and effort the file sets, launched/refused), so
  agent use can be seen afterwards (`simplex agents`) and the protocol gate can
  count launches against ticket writes.

Write (inside a subagent):
- An agent whose definition lists `Write` without `Edit` is a report-only
  writer: its Write exists so it can save its report as a file. A write of its
  outside every scratch root (`review_package.work_roots()`: `<checkout>/.work`
  of the brain and of each registered project, SIMP-D1-088) is DENIED. The main session and agents that have `Edit` are never touched.
- The convention is the brain's own, so it binds only definitions in a
  `.claude/agents/` folder of the project or the brain. A plugin's agent or one
  in `~/.claude/agents/` may list `Write` without `Edit` and still be meant to
  write project files (the marketplace `plugin-dev:agent-creator` does).
- The agent is identified by `agent_type` in the hook payload. A payload without
  it is the main session: no decision.

Skill (plan step C12a, ruling R2):
- DENIED when the skill is a generated `<p>--<name>` procedure of a project
  other than the session's own. Logged as a hooks.db event (outcome, reason
  `skill:<name>:other-project`), not as a launch. Checked live by L3: the
  payload is `tool_input: {"skill": "<name>"}` and a deny stops the skill
  before its text reaches the session.
  One leading `/` is stripped first: a model may pass the slash form.

The project rule (Agent and Skill): several projects' generated agents and
skills sit side by side in the brain folder (`simplex project use`), so every
session lists all of them; it may launch only its own project's. A name is a
project's when the part before its first `--` is a project registered in
projects.yaml (the generator's slug rule). Names without `--` (the brain's
shared agents, `plugin:name` agents, built-ins, plugin skills) and a prefix that
is no registered project are not this rule's concern. The session's project is
its SessionStart stamp's (fastcheck.stamp_state, as the relay reads it); a stamp
that names no project is branch mode and refuses every `<p>--` name; with no
stamp at all (a session from before the stamp existed) SIMPLEX_PROJECT, then the
`active_project` setting. The stamp is read only for a `<p>--` name.

This is the hook family's second denying hook (after push_guard). Like every
sibling it fails open: a crash prints a degraded marker, once per session, and
exits 0 with no decision.

Accepted limits:
- A resumed agent (SendMessage) is not a new launch and is not logged; launches
  made by the Workflow tool are not known to pass through here.
- A skill the user types as a slash command does not pass through the Skill
  tool: it stays the user's choice and is never refused here. Another project's
  agents and skills are still listed to the session; only their use is refused.
- The guard reads definition files from disk; Claude Code runs the copy it
  loaded at session start. After a mid-session edit the logged model and effort,
  and the report-only rule, describe the file and not the running agent
  (measured 2026-10-13: a reviewer launched eight minutes after its file gained
  `Write` ran without it).
- A definition file that sets no model or no effort still launches, at the
  session's own for the missing one (plugin agents cannot be edited here). The
  launch is logged with the reason `definition-file:no-model` / `:no-effort` so
  `simplex agents` shows it. tests/test_agent_definitions.py holds the brain's
  own files to both.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from ._common import REPO_ROOT as _REPO_ROOT
    from .memory import hook_state
    from . import project_resolver, review_package
    from .project_relay import fastcheck
except ImportError:
    from _common import REPO_ROOT as _REPO_ROOT
    from memory import hook_state
    import project_resolver
    import review_package
    from project_relay import fastcheck

GATED_TOOLS = ("Agent", "Write", "Skill")  # must equal the settings.json matcher
PROJECT_SEP = "--"                         # generator: `<project>--<role>`, `<project>--<procedure>`
ALLOW_WITHOUT_FILE = ("Explore", "Plan", "claude-code-guide")   # user decision 2026-10-13
DEFAULT_TYPE = "general-purpose"          # what an Agent call with no subagent_type runs
OWN_SETTINGS = ("model", "effort")
# Same pattern as conversation_db.TICKET_RE (a test holds the two equal).
TICKET_RE = re.compile(r'\b[A-Z]{2,}-[A-Z0-9]+-[0-9]+\b')
HOOK = "agent_guard"


def parse_definition(path: Path) -> dict:
    """The frontmatter fields the guard needs from one agent definition file."""
    fields, items, current = {}, {}, None
    try:
        # utf-8-sig: a byte-order mark must not hide the frontmatter. ValueError
        # covers a file in another encoding: skipped, never a crash (a crash
        # here would open the gate for every launch in the session).
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, ValueError):
        return fields
    if not lines or lines[0].strip() != "---":
        return fields
    for line in lines[1:]:
        if line.strip() == "---":
            break
        entry = line.strip()
        if entry.startswith("- "):                       # a YAML block list under a key
            if current:
                items.setdefault(current, []).append(entry[2:])
            continue
        if line.startswith((" ", "\t")):
            continue
        key, sep, value = line.partition(":")
        if sep and not key.startswith("#"):
            current = key.strip()
            fields[current] = value.strip()
    raw = fields.get("tools", "").strip("[]").split(",") if fields.get("tools") else items.get("tools", [])
    tools = [t.strip().strip("\"'") for t in raw if t.strip().strip("\"'")]
    return {
        "name": fields.get("name") or path.stem,
        "tools": tools,
        "model": fields.get("model") or None,
        "effort": fields.get("effort") or None,
        "path": str(path),
    }


def load_definitions(dirs) -> dict:
    """name -> definition for every `*.md` in the given folders; earlier folders win.
    `dirs` holds folders or (folder, source) pairs; source is 'project' or 'user'."""
    found = {}
    for item in dirs:
        folder, source = item if isinstance(item, tuple) else (item, "project")
        try:
            paths = sorted(Path(folder).glob("*.md"))
        except OSError:
            continue
        for path in paths:
            d = parse_definition(path)
            if d and d["name"] not in found:
                d["source"] = source
                found[d["name"]] = d
    return found


def definition_dirs(project_dir=None, home=None) -> list:
    home = Path(home) if home else Path.home()
    dirs = []
    for root in (project_dir, _REPO_ROOT):
        if root:
            item = (Path(root) / ".claude" / "agents", "project")
            if item not in dirs:
                dirs.append(item)
    dirs.append((home / ".claude" / "agents", "user"))
    return dirs


def plugin_definition(agent_type: str, home=None):
    """The definition of a `plugin:name` agent type, or None."""
    plugin, sep, name = agent_type.partition(":")
    if not sep or not plugin or not name:
        return None
    home = Path(home) if home else Path.home()
    try:
        installed = json.loads(
            (home / ".claude" / "plugins" / "installed_plugins.json").read_text(encoding="utf-8-sig"))
        plugins = installed.get("plugins") or {}
        for key, entries in plugins.items():
            if str(key).split("@")[0] != plugin:
                continue
            if isinstance(entries, dict):
                entries = [entries]
            for entry in entries or []:
                install = entry.get("installPath") if isinstance(entry, dict) else None
                if not install:
                    continue
                path = Path(install) / "agents" / f"{name}.md"
                if path.is_file():
                    return parse_definition(path) or None
    except (OSError, ValueError, AttributeError, TypeError):
        return None      # an unreadable plugin registry is "no definition", not a crash
    return None


def name_project(name):
    """The project a generated `<p>--<name>` agent or skill belongs to: the part
    before the first `--` when it is a registered project, else None."""
    project, sep, rest = str(name or "").partition(PROJECT_SEP)
    if not sep or not rest or not project_resolver.is_valid_project_name(project):
        return None
    return project


def session_project(session_id: str):
    """This session's project (ruling R2): its SessionStart stamp's, None for a
    stamp that names none (branch mode); with no stamp, SIMPLEX_PROJECT, then the
    `active_project` setting, each only when registered (as the relay falls back).
    Raises when hooks.db exists but cannot be read: main() degrades, failing open."""
    stamp = fastcheck.stamp_state(session_id)
    if stamp is not None:
        return stamp or None
    for name in (os.environ.get("SIMPLEX_PROJECT"), project_resolver.get_active_setting()):
        if project_resolver.is_valid_project_name(name):
            return name
    return None


def decide_project(kind: str, name: str, current):
    """The project rule for one Agent or Skill call. `kind` is 'agent' or 'skill';
    `current` returns the session's project and is called only for a `<p>--` name.
    None when the rule does not apply, else {kind: 'allow'|'deny', reason, marker, message}."""
    owner = name_project(name)
    if owner is None:
        return None
    here = current()
    if here == owner:
        return {"kind": "allow", "reason": "own-project", "marker": "", "message": ""}
    where = (f"this session works in {here}" if here
             else "this session has no project (branch mode)")
    marker = f"[agent-guard: refused {kind} '{name}': it belongs to project {owner}, {where}]"
    return {"kind": "deny", "reason": "other-project", "marker": marker, "message": (
        f"{marker}\nTo use it, start a session in {owner}: run `simplex project use {owner}`, "
        f"then start a new session.")}


def decide_launch(tool_input: dict, definitions: dict, plugin_lookup=plugin_definition,
                  current=None) -> dict:
    """Pure decision for one Agent call. `current` returns the session's project
    for the project rule (decide_project); None leaves the rule out.

    Returns {kind: 'allow'|'deny', reason, agent_type, model, effort, message}
    (and `marker` for a refusal by the project rule).
    """
    agent_type = (tool_input.get("subagent_type") or "").strip() or DEFAULT_TYPE
    definition = definitions.get(agent_type) or plugin_lookup(agent_type)
    out = {
        "kind": "allow", "reason": "definition-file", "agent_type": agent_type, "message": "",
        "model": (definition or {}).get("model"), "effort": (definition or {}).get("effort"),
    }
    own = [k for k in OWN_SETTINGS if tool_input.get(k)]
    if own:
        out.update(kind="deny", reason="own-" + "-".join(own), message=(
            f"a launch must not set its own {' or '.join(own)}. Model and effort come only "
            f"from the agent's definition file. Launch '{agent_type}' again without "
            f"{' and '.join(repr(k) for k in own)}."))
        return out
    if current is not None:
        rule = decide_project("agent", agent_type, current)
        if rule and rule["kind"] == "deny":
            out.update(kind="deny", reason=rule["reason"], marker=rule["marker"],
                       message=rule["message"])
            return out
    if definition:
        missing = [k for k in OWN_SETTINGS if (definition.get(k) or "inherit") == "inherit"]
        if missing:
            out["reason"] = "definition-file:" + ",".join(f"no-{k}" for k in missing)
        return out
    if agent_type in ALLOW_WITHOUT_FILE:
        out["reason"] = "allow-list"
        return out
    with_files = ", ".join(sorted(definitions)) or "(none found)"
    out.update(kind="deny", reason="no-definition-file", message=(
        f"agent type '{agent_type}' has no definition file, so it would run at the session's "
        f"own model and effort. Use a type that has one: {with_files}. Mechanical work, "
        f"record-keeping and document edits go to 'scribe'. Allowed without a file: "
        f"{', '.join(ALLOW_WITHOUT_FILE)}."))
    return out


def _under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def _roots_text(roots) -> str:
    if len(roots) <= 3:
        return " or ".join(str(r) for r in roots)
    return f"the .work folder of the brain or of a registered project ({len(roots)} folders)"


def decide_write(agent_type, file_path, definitions: dict, roots, cwd=".") -> dict:
    """Pure decision for one Write call. {kind: 'skip'|'allow'|'deny', reason, message}.
    `roots` is the list of scratch roots (one Path is taken as a list of one)."""
    roots = [roots] if isinstance(roots, (str, Path)) else list(roots)
    if not agent_type:
        return {"kind": "skip", "reason": "main-session", "message": ""}
    definition = definitions.get(agent_type)
    if not definition:
        return {"kind": "skip", "reason": "no-definition", "message": ""}
    if definition.get("source", "project") != "project":
        return {"kind": "skip", "reason": "not-a-brain-definition", "message": ""}
    tools = definition["tools"]
    if "Write" not in tools or "Edit" in tools:
        return {"kind": "skip", "reason": "not-report-only", "message": ""}
    try:
        target = Path(str(file_path or "")).expanduser()
        if not target.is_absolute():
            target = Path(cwd or ".") / target
        inside = bool(file_path) and any(_under(target, Path(r)) for r in roots)
    except (RuntimeError, OSError, ValueError):
        inside = False       # a path that cannot be resolved is not inside the scratch root
    if inside:
        return {"kind": "allow", "reason": "report-file", "message": ""}
    return {"kind": "deny", "reason": "outside-scratch", "message": (
        f"agent '{agent_type}' may write only its report, under "
        f"{_roots_text(roots)}. "
        f"'{file_path}' is outside it. Write the report to the path your brief names, "
        f"or put it in your reply.")}


MAX_TICKETS = 8


def _tickets(*texts):
    """Every ticket id the launch names, in order, comma-joined (None when none).
    A scribe batch names several; `simplex agents --ticket` matches any of them."""
    seen = []
    for text in texts:
        for tid in TICKET_RE.findall(text or ""):
            if tid not in seen:
                seen.append(tid)
    return ",".join(seen[:MAX_TICKETS]) or None


def _deny(marker: str, message: str) -> None:
    print(json.dumps({
        "systemMessage": marker,
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"Agent guard (SIMP-D1-079): {message}",
        },
    }))


def main() -> int:
    t0 = time.time()
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:
        return 0  # unparseable hook payload: nothing sane to do, fail open
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]

    def _done(outcome: str, reason: str = "") -> int:
        hook_state.log_event(HOOK, session_id, "invocation", outcome,
                             reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    tool = data.get("tool_name")
    if tool not in GATED_TOOLS:
        return _done("skipped", "ungated-tool")
    tool_input = data.get("tool_input") or {}

    def _current():
        return session_project(session_id)

    try:
        if tool == "Write" and not data.get("agent_type"):
            return _done("skipped", "main-session")   # the common case: no file is read
        if tool == "Skill":                           # no definition file is read
            skill = str(tool_input.get("skill") or "").strip()
            skill = skill[1:] if skill.startswith("/") else skill   # a model may pass the slash form
            rule = decide_project("skill", skill, _current)
            if rule and rule["kind"] == "deny":
                _deny(rule["marker"], rule["message"])
                return _done("fired", f"skill:{skill}:{rule['reason']}")
            return _done("skipped", f"skill:{skill}:{rule['reason'] if rule else 'not-a-project-skill'}")
        definitions = load_definitions(
            definition_dirs(os.environ.get("CLAUDE_PROJECT_DIR")))
        if tool == "Agent":
            d = decide_launch(tool_input, definitions, current=_current)
            hook_state.log_launch(
                session_id, d["agent_type"],
                "launched" if d["kind"] == "allow" else "refused", reason=d["reason"],
                ticket=_tickets(tool_input.get("description"), tool_input.get("prompt")),
                model=d["model"], effort=d["effort"],
                tool_use_id=data.get("tool_use_id"), description=tool_input.get("description"))
            if d["kind"] == "deny":
                _deny(d.get("marker")
                      or f"[agent-guard: refused launch of '{d['agent_type']}': {d['reason']}]",
                      d["message"])
                return _done("fired", f"launch:{d['agent_type']}:{d['reason']}")
            return _done("skipped", f"launch:{d['agent_type']}:{d['reason']}")

        agent_type = str(data.get("agent_type"))
        d = decide_write(agent_type, tool_input.get("file_path"), definitions,
                         review_package.work_roots(), data.get("cwd") or ".")
        if d["kind"] == "deny":
            _deny(f"[agent-guard: refused a write by '{agent_type}' outside the scratch folder]",
                  d["message"])
            return _done("fired", f"write:{agent_type}:{d['reason']}")
        return _done("skipped", f"write:{agent_type}:{d['reason']}")
    except Exception as e:
        state = hook_state.get_state(HOOK, session_id, {}) or {}
        if not state.get("degraded_reported"):
            state["degraded_reported"] = True
            hook_state.set_state(HOOK, session_id, state)
            print(json.dumps({"systemMessage":
                              f"[agent-guard degraded: {type(e).__name__}: run doctor.py]"}))
        return _done("degraded", type(e).__name__)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail open: a guard that crashes must never block a tool call
