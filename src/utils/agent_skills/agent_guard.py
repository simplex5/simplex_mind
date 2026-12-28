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
- DENIED, after those two and for every agent type, when the launch names a
  report file Claude Code will refuse: a `.md` file whose name starts with
  `report`, `summary`, `findings` or `analysis` (any case; Claude Code refuses a
  subagent's Write of one, SIMP-D1-137, SIMP-D1-196). The description and the
  prompt are scanned whole; a brief file the prompt names (an existing `.md` of at
  most 256 KB under a scratch root whose name contains `brief`, any case; reports,
  reviews and diffs are never opened) only on its lines that say where the report
  goes (`report file`, `report to`), so a brief that quotes such a name elsewhere
  passes. Reason `report-name`; the refusal names the path, where it was found
  and the safe name (`out-` + the name, user decision 2026-11-09).
- DENIED when the agent type has no definition file and is not on
  ALLOW_WITHOUT_FILE. A definition is looked for in `.claude/agents/` of the
  project and of the brain, in `~/.claude/agents/`, and, for a `plugin:name`
  type, in that installed plugin's `agents/` folder.
- DENIED, last and only for a sized agent that has a definition, when the
  launch's work ticket has no size or one the variant does not serve
  (SIMP-D1-202, user decision 2026-11-04). A sized agent is a `<base>-s/-m/-l`
  type loaded from a `.claude/agents/` folder of the project or the brain, and
  the `rechecker`. The work ticket is the first id in the description, else the
  first in the prompt; a launch that names none is refused. The ticket is read
  read-only from the database its prefix routes to (never the active project's).
  A ticket of size T expects the `-t` variant when its base declares it, else
  the smallest declared one larger, else the largest declared (the skill's rule
  for a partly sized project role). `code-reviewer-*` must match exactly and the
  `rechecker` serves M and L only: an S ticket gets no review agent.
- DENIED, beside the size rule, when the type is a fast-mode builder
  (`prototyper`, `project-prototyper`) with a definition and the launch's work
  ticket (found as the size rule finds it) has no fast mark: fast mode skips
  tests, lint and review on purpose, so it runs only for a ticket that carries
  `tickets.fast_base` (SIMP-D1-208, user decision 2026-11-05). A launch that
  names no ticket, or a ticket in no database, is refused too; unmarked work
  goes to the sized implementers.
- Every decision is one row in hooks.db `agent_launches` (type, the ticket ids
  named in the launch, the model and effort the file sets, launched/refused), so
  agent use can be seen afterwards (`simplex agents`) and the protocol gate can
  count launches against ticket writes. rule_guard.py runs beside this hook on the
  same call: a launch allowed here that it will refuse (a rule file unread,
  `rule_guard.unread_rule_files`) is logged `refused`, reason `rule-guard:<ids>`;
  this hook prints and denies nothing for it, and a failure to ask logs `launched`
  (SIMP-D2-223).

Write (inside a subagent):
- DENIED, first and for every agent type, when the file name is a report name
  Claude Code refuses (the rule above); the refusal names the safe path in the
  same folder. If Claude Code refuses the call before the hook runs, this never
  fires; the launch check is the main one.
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
`active_project` setting. The stamp is read only for a `<p>--` name. A Hermes
session's project is its own record's (SIMP-D1-260), read live; with no record, its stamp's.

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
- The size rule trusts the first ticket id in the description to be the work
  ticket: a launch whose description cites another ticket first is checked
  against that one. It sees only the size on the ticket, not whether the work
  fits it. Any brain or project definition whose name ends in `-s`, `-m` or `-l`
  is taken for a size variant. A database read that fails (locked past the
  timeout, a corrupt file) degrades the hook and the launch goes ahead.
- The fast rule trusts the same first ticket id, and sees only that the mark is
  set, not that the launch builds that ticket's fast branch. A read error fails
  open the same way.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from ._common import REPO_ROOT as _REPO_ROOT, connect_db
    from .memory import hook_state
    from . import project_resolver, review_package
    from .project_relay import fastcheck
except ImportError:
    from _common import REPO_ROOT as _REPO_ROOT, connect_db
    from memory import hook_state
    import project_resolver
    import review_package
    from project_relay import fastcheck

GATED_TOOLS = ("Agent", "Write", "Skill")  # must equal the settings.json matcher
PROJECT_SEP = "--"                         # generator: `<project>--<role>`, `<project>--<procedure>`
ALLOW_WITHOUT_FILE = ("Explore", "Plan", "claude-code-guide", "browser", "image-generator")   # user decisions 2026-10-13, 2026-12-20 (SIMP-D2-302)
DEFAULT_TYPE = "general-purpose"          # what an Agent call with no subagent_type runs
OWN_SETTINGS = ("model", "effort")
# Same pattern as conversation_db.TICKET_RE (a test holds the two equal).
TICKET_RE = re.compile(r'\b[A-Z]{2,}-[A-Z0-9]+-[0-9]+\b')
HOOK = "agent_guard"
# The size rule (SIMP-D1-202). Same names as project_relay.manifest.SIZE_NAMES
# (a test holds the two equal; the manifest module imports yaml, too slow for a hook).
SIZE_NAMES = ("s", "m", "l")
RECHECKER = "rechecker"
RECHECKER_SIZES = ("M", "L")
REVIEWER_BASE = "code-reviewer"
NO_SIZE = ""               # ticket_size(): the ticket exists and has no size
# The fast rule (SIMP-D1-208): these run only for a ticket with a fast mark.
FAST_AGENTS = ("prototyper", "project-prototyper")
NO_FAST = ""               # ticket_fast(): the ticket exists and has no fast mark
DB_TIMEOUT_S = 2.0
# The report-name rule (SIMP-D1-137, SIMP-D1-196): Claude Code refuses a subagent's Write
# of a .md file whose NAME starts with one of these words (any case; seen in 2.1.306).
REFUSED_REPORT_NAME = re.compile(r"^(report|summary|findings|analysis).*\.md$", re.IGNORECASE)
SAFE_PREFIX = "out-"                      # user decision 2026-11-09
# A path token: no whitespace, backtick, quote, bracket or <>; it must end in .md.
PATH_TOKEN = re.compile(r"""[^\s`'"()\[\]{}<>]+""")
# The lines of a brief file that say where the report goes (the template's
# `Write the full report to [REPORT_FILE]`, a dispatch's `Report to:`, `Report file: ...`).
REPORT_LINE = re.compile(r"report file|report to|write the full report to", re.IGNORECASE)
BRIEF_MAX_BYTES = 256 * 1024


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
    Raises when hooks.db exists but cannot be read: main() degrades, failing open.
    A Hermes session (fastcheck.is_hermes_session, SIMP-D1-260) or Antigravity
    session (fastcheck.is_agy_session, SIMP-D1-341) answers from its own record
    (a `follow` row: its parent's), and only with no record its stamp (or root
    conversation for an Antigravity subagent with neither yet); the registered
    project named, else None; never SIMPLEX_PROJECT or the setting. A record
    that cannot be read raises."""
    if fastcheck.is_hermes_session(session_id):
        if not os.path.isfile(fastcheck.HOOKS_DB):
            return None
        status, name = fastcheck.hermes_answer(session_id)
        if status == "unreadable":
            raise RuntimeError("this Hermes session's project record cannot be read")
        return name if project_resolver.is_valid_project_name(name) else None
    if fastcheck.is_agy_session(session_id):
        if not os.path.isfile(fastcheck.HOOKS_DB):
            return None
        status, name = fastcheck.agy_answer(session_id)
        if status == "none":
            sid = fastcheck.clean_session(session_id or "")
            root = fastcheck.agy_root_env_session()
            if sid and root and root != sid:
                status, name = fastcheck.agy_answer(root)
        if status == "unreadable":
            raise RuntimeError("this Antigravity session's project record cannot be read")
        return name if project_resolver.is_valid_project_name(name) else None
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
        f"{marker}\nTo use it, start a session in {owner}: run `simplex project use {owner}` "
        f"in this session, then /clear (or start a fresh session).")}


def ticket_size(ticket_id: str):
    """The size of one ticket, read from the database its id's prefix routes to.

    Returns "S", "M" or "L"; NO_SIZE ("") when the ticket exists without a size
    (or its database predates the size column); None when it is not found (an
    unknown prefix, no database file, no row with that id). Never falls back to
    the active project. Opens the database read-only, so it creates nothing; a
    genuine read error (locked past the timeout, a corrupt file) raises.
    """
    project = project_resolver.infer_project_from_prefix(ticket_id or "")
    if not project:
        return None
    path = project_resolver.get_ticket_db_path(project)
    if not path.is_file():
        return None
    con = connect_db(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=DB_TIMEOUT_S)
    try:
        cur = con.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
        row = cur.fetchone()
        if row is None:
            return None
        size = dict(zip((c[0] for c in cur.description), row)).get("size")
    finally:
        con.close()
    size = str(size or "").strip().upper()
    return size if size in ("S", "M", "L") else NO_SIZE


def ticket_fast(ticket_id: str):
    """The fast mark of one ticket (tickets.fast_base, the commit its fast build
    is unchecked since), read like ticket_size(): from the database its id's
    prefix routes to, read-only, never the active project's.

    Returns the sha; NO_FAST ("") when the ticket exists without a mark (or its
    database predates the fast_base column); None when it is not found. A
    genuine read error raises.
    """
    project = project_resolver.infer_project_from_prefix(ticket_id or "")
    if not project:
        return None
    path = project_resolver.get_ticket_db_path(project)
    if not path.is_file():
        return None
    con = connect_db(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=DB_TIMEOUT_S)
    try:
        cur = con.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
        row = cur.fetchone()
        if row is None:
            return None
        fast = dict(zip((c[0] for c in cur.description), row)).get("fast_base")
    finally:
        con.close()
    return str(fast or "").strip() or NO_FAST


def size_variant(agent_type: str, definition):
    """(base, x) for a sized agent: a `<base>-<x>` type, x in SIZE_NAMES, whose
    definition is a brain or project one; (RECHECKER, None) for the rechecker;
    None for every other agent."""
    if not definition or definition.get("source") != "project":
        return None
    if agent_type == RECHECKER:
        return (RECHECKER, None)
    base, sep, x = agent_type.rpartition("-")
    if sep and base and x in SIZE_NAMES:
        return (base, x)
    return None


def _work_ticket(tool_input: dict):
    """The launch's work ticket: the first id in the description, else in the prompt."""
    for key in ("description", "prompt"):
        found = TICKET_RE.search(str(tool_input.get(key) or ""))
        if found:
            return found.group(0)
    return None


def expected_variant(base: str, size: str, definitions: dict):
    """The `<base>-<x>` agent that serves a ticket of `size`: x when declared, else the
    smallest declared size larger, else the largest declared (SKILL.md section 1)."""
    declared = [x for x in SIZE_NAMES
                if (definitions.get(f"{base}-{x}") or {}).get("source") == "project"]
    want = size.lower()
    if not declared or want in declared:
        return f"{base}-{want}"
    larger = [x for x in declared if SIZE_NAMES.index(x) > SIZE_NAMES.index(want)]
    return f"{base}-{larger[0] if larger else declared[-1]}"


def decide_size(agent_type: str, variant, tool_input: dict, definitions: dict, lookup):
    """The size rule for one sized launch: None when it passes, else (reason, message)."""
    base, x = variant
    tid = _work_ticket(tool_input)
    if tid is None:
        return ("size-no-ticket", (
            f"'{agent_type}' is a sized agent: sized agents are launched only for a ticket that "
            f"has a size. Name the work ticket's id in the launch description (the first id in "
            f"it is the one checked), then launch it again."))
    size = lookup(tid)
    if size is None:
        return ("size-ticket-not-found", (
            f"'{agent_type}' names {tid}, which is in no ticket database on this machine. Name "
            f"the work ticket's id first in the launch description."))
    if size == NO_SIZE:
        return ("size-unset", (
            f"{tid} has no size, so no variant of '{agent_type}' can be chosen. Size it first: "
            f"`python3 src/utils/agent_skills/tickets/ticket_update.py --id {tid} --size S|M|L "
            f"--note \"Size <X>: <reason>\"`, then launch the variant for that size."))
    reviewer = base == RECHECKER or base == REVIEWER_BASE
    if reviewer and size == "S":
        who = "the rechecker" if base == RECHECKER else f"'{agent_type}'"
        return ("size-mismatch", (
            f"{tid} is size S; S tickets get no review agent, so {who} is not launched for it. "
            f"Re-size the ticket to M first if it needs one."))
    if base == RECHECKER:
        return None if size in RECHECKER_SIZES else ("size-mismatch", (
            f"{tid} is size {size}; the rechecker serves M and L only."))
    expected = f"{base}-{size.lower()}" if reviewer else expected_variant(base, size, definitions)
    if expected == agent_type:
        return None
    return ("size-mismatch", (
        f"{tid} is size {size}; '{agent_type}' is the {x.upper()} variant; use '{expected}'."))


def decide_fast(agent_type: str, tool_input: dict, lookup):
    """The fast rule for one launch of a FAST_AGENTS type: None when it passes,
    else (reason, message)."""
    tid = _work_ticket(tool_input)
    if tid is None:
        return ("fast-no-ticket", (
            f"'{agent_type}' builds in fast mode, which skips tests, lint and review, so it is "
            f"launched only for a ticket with a fast mark. Name the work ticket's id in the "
            f"launch description (the first id in it is the one checked), then launch it again."))
    fast = lookup(tid)
    if fast is None:
        return ("fast-ticket-not-found", (
            f"'{agent_type}' names {tid}, which is in no ticket database on this machine. Name "
            f"the work ticket's id first in the launch description."))
    if fast == NO_FAST:
        return ("fast-unset", (
            f"{tid} has no fast mark, so '{agent_type}' is not launched for it: fast mode skips "
            f"tests, lint and review. To build it fast, mark it first: "
            f"`python3 src/utils/agent_skills/tickets/ticket_update.py --id {tid} --fast "
            f"<base sha>`. Unmarked work goes to the sized implementers."))
    return None


def safe_report_name(name: str) -> str:
    """The name to use instead of a refused report name: `out-` + the name."""
    return SAFE_PREFIX + name


def _basename(path: str) -> str:
    return re.split(r"[\\/]", path)[-1]


def _md_paths(text) -> list:
    """Every `.md` path token in `text`, in order, without duplicates."""
    found = []
    for token in PATH_TOKEN.findall(text or ""):
        token = token.rstrip(".,:;")
        if token.lower().endswith(".md") and token not in found:
            found.append(token)
    return found


def refused_report_paths(text) -> list:
    """The `.md` paths named in `text` whose file name Claude Code refuses, in order."""
    return [p for p in _md_paths(text) if REFUSED_REPORT_NAME.match(_basename(p))]


def safe_report_path(path: str) -> str:
    """`path` with its file name replaced by safe_report_name() (same folder)."""
    name = _basename(path)
    return path[:len(path) - len(name)] + safe_report_name(name)


def _brief_files(prompt, roots, cwd):
    """The brief files the prompt names, as (token, Path): an existing `.md` under a
    scratch root whose file name contains `brief` (any case). Reports, reviews and
    diffs are never opened: one that discusses the rule must not block a launch."""
    paths = [p for p in _md_paths(prompt) if "brief" in _basename(p).lower()]
    if not paths:
        return []
    roots = roots() if callable(roots) else roots
    roots = [roots] if isinstance(roots, (str, Path)) else list(roots or ())
    out = []
    for token in paths:
        try:
            target = Path(token).expanduser()
            if not target.is_absolute():
                target = Path(cwd or ".") / target
            if (target.is_file() and target.stat().st_size <= BRIEF_MAX_BYTES
                    and any(_under(target, Path(r)) for r in roots)):
                out.append((token, target))
        except (RuntimeError, OSError, ValueError):
            continue
    return out


def decide_report_name(tool_input: dict, roots=(), cwd="."):
    """The report-name rule for one launch: None when it passes, else (path, where).
    The description and the prompt are scanned whole; a brief file the prompt names
    (an existing .md under a scratch root) only on its report-instruction lines."""
    for where, key in (("the launch description", "description"), ("the prompt", "prompt")):
        hits = refused_report_paths(str(tool_input.get(key) or ""))
        if hits:
            return hits[0], where
    for token, path in _brief_files(str(tool_input.get("prompt") or ""), roots, cwd):
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except (OSError, ValueError):
            continue
        for line in lines:
            if REPORT_LINE.search(line):
                hits = refused_report_paths(line)
                if hits:
                    return hits[0], f"the brief file {token}"
    return None


def decide_launch(tool_input: dict, definitions: dict, plugin_lookup=plugin_definition,
                  current=None, ticket_size=None, ticket_fast=None, roots=(), cwd=".") -> dict:
    """Pure decision for one Agent call. `current` returns the session's project
    for the project rule (decide_project); None leaves the rule out. `ticket_size`
    returns a ticket's size (as ticket_size() above) for the size rule, called only
    for a sized agent; None leaves the rule out. `ticket_fast` returns a ticket's
    fast mark (as ticket_fast() above) for the fast rule, called only for a
    FAST_AGENTS type; None leaves the rule out. `roots` (a list of scratch roots,
    or a callable returning one, called only when the prompt names a brief file)
    and `cwd` place the brief files the report-name rule reads. The default, no
    roots, skips the brief scan: a dry call without roots reads no file and scans
    only the description and the prompt.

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
    named = decide_report_name(tool_input, roots, cwd)
    if named:
        path, where = named
        out.update(kind="deny", reason="report-name", message=(
            f"the report file '{path}' named in {where} has a name Claude Code refuses: it "
            f"refuses a subagent's Write of a .md file whose name starts with report, summary, "
            f"findings or analysis (SIMP-D1-137). Name it '{safe_report_path(path)}' instead "
            f"(in the brief too), then launch '{agent_type}' again."))
        return out
    if definition:
        missing = [k for k in OWN_SETTINGS if (definition.get(k) or "inherit") == "inherit"]
        if missing:
            out["reason"] = "definition-file:" + ",".join(f"no-{k}" for k in missing)
        variant = size_variant(agent_type, definition) if ticket_size is not None else None
        if variant:
            refused = decide_size(agent_type, variant, tool_input, definitions, ticket_size)
            if refused:
                out.update(kind="deny", reason=refused[0], message=refused[1])
        if ticket_fast is not None and agent_type in FAST_AGENTS:
            refused = decide_fast(agent_type, tool_input, ticket_fast)
            if refused:
                out.update(kind="deny", reason=refused[0], message=refused[1])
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


def _rule_guard_refusal(data: dict, tool_input: dict, outcome: str, reason: str):
    """(outcome, reason) for the launch row of a launch this hook allows (SIMP-D2-223, fix
    round 2): rule_guard runs beside this hook on the same Agent call and refuses it when a
    rule file it needs is unread, so the row says `refused`, reason `rule-guard:<ids>`
    (rule_guard prints the one denial; this hook prints and denies nothing). One decision
    in one place: rule_guard.unread_rule_files. An import or a call that raises leaves the
    row `launched` as before."""
    try:
        try:
            from . import rule_guard
        except ImportError:
            import rule_guard
        unread = rule_guard.unread_rule_files(data.get("session_id"), "Agent", tool_input,
                                              data.get("agent_type"), data.get("cwd"))
        if unread:
            return "refused", "rule-guard:" + ",".join(rule_guard.rule_ids(unread))
    except Exception:
        pass
    return outcome, reason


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
            d = decide_launch(tool_input, definitions, current=_current, ticket_size=ticket_size,
                              ticket_fast=ticket_fast, roots=review_package.work_roots,
                              cwd=data.get("cwd") or ".")
            outcome, reason = ("launched" if d["kind"] == "allow" else "refused"), d["reason"]
            if d["kind"] == "allow":
                outcome, reason = _rule_guard_refusal(data, tool_input, outcome, reason)
            hook_state.log_launch(
                session_id, d["agent_type"], outcome, reason=reason,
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
        file_path = str(tool_input.get("file_path") or "")
        if REFUSED_REPORT_NAME.match(_basename(file_path)):   # every subagent type
            _deny(f"[agent-guard: refused a write by '{agent_type}' to a report name Claude Code refuses]",
                  f"'{file_path}' has a name Claude Code refuses: it refuses a subagent's Write of "
                  f"a .md file whose name starts with report, summary, findings or analysis "
                  f"(SIMP-D1-137). Write it to '{safe_report_path(file_path)}' instead and name "
                  f"that path in your reply.")
            return _done("fired", f"write:{agent_type}:report-name")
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
