"""
Tool: Project Resolver
Purpose: Shared utility for resolving project config from projects.yaml.
         Used by ticket system, memory tools, and session digest to route
         operations to the correct per-project database.

Functions:
    load_projects()              -> dict of project configs
    get_active_project()         -> config for project whose branch matches
                                    the current simplex_mind git branch, or None
    get_project(name)            -> config for a specific project
    get_ticket_db_path(target)   -> Path to <project_path>/database/tickets.db
    get_memory_db_path(scope)    -> Path to the scope's memory store (SIMP-D1-180)
    get_memory_scopes_dir()      -> folder of the stores of unregistered scopes
    commits_db(name)             -> True when the project's entry says `commit_db: true`
    get_all_projects()           -> list of all project configs
    get_machine_id()             -> this machine's ticket-ID segment (e.g. "L1")
                                    from the top-level `machine:` key
    infer_project_from_prefix(ticket_id) -> project name matching the prefix
    get_active_setting()         -> the `active_project` key of database/config.json
    set_active_setting(name)     -> write (or, with None, remove) that key
    is_valid_project_name(name)  -> a slug registered in projects.yaml
    use_session(session_id)      -> pin this process to a session (hooks only)
    active_source()              -> which step below gave the active project
    choose_session_project(...)  -> the project a new session takes at SessionStart
                                    (pure; the digest and the relay share it)

The active project is answered in this order (project layer spec 1.7, SIMP-D1-121):
    0a. A Hermes session's own record (SIMP-D1-260), when there is a Hermes
        session: the pinned session when this process is a Hermes one
        (hook_state.hermes_session_id) or hooks.db holds a hermes_project row
        for it, else the session HERMES_SESSION_ID names (never in a Claude Code
        process: CLAUDE_PID or CLAUDE_CODE_SESSION_ID set). The record answers,
        and with no record the session's SessionStart stamp (a session open
        before records existed; memory SIMP-M-D1-298): a registered name, else
        no project (an empty record, a stamp naming none, no record and no
        stamp, an unreadable record, an unregistered name). SIMPLEX_PROJECT,
        the setting and the branch are not consulted.
        Read read-only on every resolve, never cached, so a switch written in
        the same process is seen at once.
    0b. An Antigravity CLI session's own record (SIMP-D1-341, Option B2), when
        there is an Antigravity session: the pinned session when this process is
        an Antigravity one (hook_state.agy_session_id) or hooks.db holds an
        agy_project row for it, else the session ANTIGRAVITY_CONVERSATION_ID
        names (never in a Claude Code or Hermes process: CLAUDE_PID,
        CLAUDE_CODE_SESSION_ID, or HERMES_SESSION_ID set). The record answers,
        and with no record the session's SessionStart stamp (pre-existing tab),
        or with neither yet for a subagent its root conversation's answer
        (ANTIGRAVITY_ROOT_CONVERSATION_ID): a registered name, else no project.
        SIMPLEX_PROJECT, the setting and the branch are not consulted.
        Read read-only on every resolve, never cached.
    1. The pinned session's stamp: the `project` the SessionStart hook recorded
       in hooks.db. Only hooks pin a session (use_session), from their input.
    2. The SIMPLEX_PROJECT environment variable, which the SessionStart hook
       exports to the agent's shell for shell-run brain tools.
    3. The `active_project` setting in database/config.json, skipped for a
       session whose SessionStart stamp exists and names no project (SIMP-D2-211):
       that session stays without a project whatever the setting says now. The
       session is the pinned one, else, for a shell-run tool no hook pinned, the
       one CLAUDE_CODE_SESSION_ID names (used for this check only, never for
       step 1). The stamp is read read-only and only when this step would
       answer; no stamp, no hooks.db or an unreadable one leaves the step as it was.
    4. The current simplex_mind git branch, matched against each project's
       `branch:` field in projects.yaml (branch mode). On master, none.
A name at steps 0-3 that is not a registered project is ignored with one
WARN line on stderr. Steps 1 and 2 exist only when the session started with a
project, so with no setting every answer is the branch, as before.

Resolution order for ticket DB:
    1. Explicit target (project name)
    2. Prefix inference from ticket ID
    3. Active project (current git branch)
    4. Fallback: simplex_mind brain DB (prefix SIMP)
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import yaml
except ImportError:
    yaml = None

try:
    from ._common import connect_db
except ImportError:
    from _common import connect_db

_REPO_ROOT = Path(__file__).resolve().parents[3]
_PROJECTS_YAML = _REPO_ROOT / "projects.yaml"
# Local, untracked settings; its `active_project` key is the active-project setting.
_CONFIG_JSON = _REPO_ROOT / "database" / "config.json"

# Per-project keys read from projects.yaml. testing_dir / completed_subdir are
# optional layout hints for checklist_audit.py (SIMP-D2-032) — defaults live
# there, never here.
# manifest: the project's manifest file (project layer, SIMP-D1-121); the digest
# reads the systems file beside it. commit_db: the project commits its
# databases to its own repo (SIMP-D1-180; simplex project db setup).
# private_paths: folders (a list or a comma-separated string, relative to path)
# no agent tool call may name (SIMP-D2-220; private_data_guard.py).
_PROJECT_KEYS = ("path", "ref_file", "ticket_prefix", "branch", "testing_dir", "completed_subdir", "checklists",
                 "manifest", "commit_db", "private_paths")

# simplex_mind is always implicitly a project (brain tickets)
_SIMPLEX_MIND_ENTRY = {
    "name": "simplex_mind",
    "path": str(_REPO_ROOT),
    "ticket_prefix": "SIMP",
    "ref_file": None,
    "branch": "master",
}


def _parse_yaml(text: str) -> dict:
    """Parse projects.yaml. Uses PyYAML if available, otherwise minimal parser."""
    if yaml:
        return yaml.safe_load(text) or {}

    # Minimal fallback parser for the simple projects.yaml structure
    projects = {}
    top_level = {}
    current_project = None
    list_key = None  # a project key with an empty value: deeper `- item` lines are its list
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if list_key and line.startswith("     ") and (stripped == "-" or stripped.startswith("- ")):
            item = stripped[1:].strip().strip("'\"")
            entry = projects[current_project]
            if not isinstance(entry.get(list_key), list):
                entry[list_key] = []
            if item:
                entry[list_key].append(item)
            continue
        list_key = None
        if line.startswith("    ") and ":" in stripped:
            key, _, value = stripped.partition(":")
            key = key.strip()
            value = value.strip().strip("'\"")
            if value.startswith("[") and value.endswith("]"):  # an inline list (`private_paths: [a, b]`)
                value = [v.strip().strip("'\"") for v in value[1:-1].split(",") if v.strip()]
            if current_project and key in _PROJECT_KEYS:
                projects[current_project][key] = value
                if value == "":
                    list_key = key
        elif line.startswith("  ") and not line.startswith("    ") and stripped.endswith(":"):
            current_project = stripped[:-1].strip()
            projects[current_project] = {}
        elif not line.startswith(" ") and ":" in stripped and not stripped.endswith(":"):
            key, _, value = stripped.partition(":")
            top_level[key.strip()] = value.split("#", 1)[0].strip().strip("'\"")

    top_level["projects"] = projects
    return top_level


# Process-lifetime caches. CLI tools are one-shot processes, so staleness
# is bounded to a single invocation; long-lived callers can pass refresh=True.
_projects_cache: Optional[Dict[str, Dict[str, Any]]] = None
_branch_cache: Any = ...  # Ellipsis = "not yet resolved" (None is a valid result)


def load_projects(refresh: bool = False) -> Dict[str, Dict[str, Any]]:
    """Parse projects.yaml and return dict of {name: config}. Cached per process."""
    global _projects_cache
    if _projects_cache is not None and not refresh:
        return _projects_cache

    if not _PROJECTS_YAML.exists():
        _projects_cache = {}
        return _projects_cache
    text = _PROJECTS_YAML.read_text(encoding="utf-8")
    data = _parse_yaml(text)
    raw = data.get("projects", {})

    result = {}
    for name, cfg in raw.items():
        path_str = cfg.get("path", "")
        result[name] = {
            "name": name,
            "path": str(Path(path_str).expanduser()),
            "ticket_prefix": cfg.get("ticket_prefix", name.upper()[:4]),
            "ref_file": cfg.get("ref_file"),
            "branch": cfg.get("branch"),
            "testing_dir": cfg.get("testing_dir"),
            "completed_subdir": cfg.get("completed_subdir"),
            "checklists": cfg.get("checklists", True),
            "manifest": cfg.get("manifest"),
            "commit_db": cfg.get("commit_db", False),
            "private_paths": cfg.get("private_paths"),
        }
    _projects_cache = result
    return result


_machine_cache: Any = ...  # Ellipsis = "not yet resolved" (None is a valid result)


def get_machine_id(refresh: bool = False) -> Optional[str]:
    """Return this machine's ticket-ID segment (e.g. "L1") from the top-level
    `machine:` key in projects.yaml, or None if unset. Per-machine local
    config — this is what keeps ticket IDs unique across machines."""
    global _machine_cache
    if _machine_cache is not ... and not refresh:
        return _machine_cache

    machine = None
    if _PROJECTS_YAML.exists():
        data = _parse_yaml(_PROJECTS_YAML.read_text(encoding="utf-8"))
        raw = data.get("machine")
        if raw:
            machine = str(raw).strip().upper() or None
    _machine_cache = machine
    return machine


def get_all_projects() -> List[Dict[str, Any]]:
    """Return all registered projects including implicit simplex_mind entry."""
    projects = load_projects()
    result = list(projects.values())
    # Add simplex_mind if not explicitly registered
    if "simplex_mind" not in projects:
        result.append(dict(_SIMPLEX_MIND_ENTRY))
    return result


def _get_current_branch() -> Optional[str]:
    """Return the current simplex_mind git branch name, or None if unavailable.
    Cached per process — the branch cannot change mid-invocation."""
    global _branch_cache
    if _branch_cache is not ...:
        return _branch_cache

    branch = None
    try:
        result = subprocess.run(
            ["git", "branch", "--show-current"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(_REPO_ROOT),
            timeout=5,
        )
        if result.returncode == 0:
            branch = result.stdout.strip() or None
    except Exception:
        pass
    _branch_cache = branch
    return branch


_PROJECT_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")   # whole name (fullmatch)


def is_valid_project_name(name) -> bool:
    """True when `name` is a slug registered in projects.yaml. The implicit
    brain entry does not count: simplex_mind is valid only when projects.yaml
    registers it explicitly."""
    if not isinstance(name, str) or not _PROJECT_NAME_RE.fullmatch(name):
        return False
    try:
        return name in load_projects()
    except Exception:
        return False


def get_active_setting() -> Optional[str]:
    """The raw `active_project` string of database/config.json, or None when
    the file is missing or unreadable, is not a JSON object, or the key is
    absent or not a non-empty string. Never raises; not validated."""
    try:
        data = json.loads(_CONFIG_JSON.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    value = data.get("active_project")
    return value if isinstance(value, str) and value else None


def set_active_setting(name: Optional[str]) -> None:
    """Write `active_project` = name into database/config.json, or remove the
    key when name is None. Every other key is kept, in its order. A missing
    file is created. An existing file that is not a JSON object raises and is
    left untouched: it carries the onboarding flag and the commit guard's
    private names. The write goes to a temp file beside it, then os.replace."""
    data: Dict[str, Any] = {}
    if _CONFIG_JSON.exists():
        data = json.loads(_CONFIG_JSON.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{_CONFIG_JSON} is not a JSON object; not rewritten")
    if name is None:
        data.pop("active_project", None)
    else:
        data["active_project"] = name
    _CONFIG_JSON.parent.mkdir(parents=True, exist_ok=True)
    tmp = _CONFIG_JSON.with_name(_CONFIG_JSON.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, _CONFIG_JSON)


# The session a hook process runs for (use_session), and what was said once
# per process. Reset by tests through the module attributes.
_session_id: Optional[str] = None
_stamp_cache: Any = ...      # Ellipsis = "not yet read" (None = no project stamped)
_warned: set = set()         # (source, name) pairs already warned about
_no_stamp_logged = False
_no_hermes_logged = False    # a Hermes session with no record or an unreadable one
_no_agy_logged = False       # an Antigravity session with no record or an unreadable one


def use_session(session_id) -> None:
    """Pin this process to a session: get_active_project then answers from
    that session's SessionStart stamp first. Called once by a hook, first
    thing in its main(), with the session id from its input."""
    global _session_id, _stamp_cache
    sid = re.sub(r"[^A-Za-z0-9_-]", "_", str(session_id or ""))[:64]
    _session_id = sid or None
    _stamp_cache = ...


def _hook_state():
    """hook_state as the hooks load it: the module already loaded under either
    name, else the top-level `hook_state` from the memory folder (ticket_db's
    spelling). Never through the memory package: its __init__ pulls in the
    search and embedding stack, about 0.4 s on every prompt."""
    for name in ("memory.hook_state", "hook_state"):
        mod = sys.modules.get(name)
        if mod is not None:
            return mod
    memory_dir = str(Path(__file__).resolve().parent / "memory")
    if memory_dir not in sys.path:
        sys.path.insert(0, memory_dir)
    import hook_state
    return hook_state


def _stamped_project() -> Optional[str]:
    """The `project` of the pinned session's stamp, or None (no pin, no stamp,
    no project in it, or the stamp could not be read)."""
    global _stamp_cache
    if not _session_id:
        return None
    if _stamp_cache is not ...:
        return _stamp_cache
    project = None
    try:
        hook_state = _hook_state()
        state = hook_state.get_state(hook_state.SESSION_HOOK, _session_id)
        if isinstance(state, dict) and state.get("project"):
            project = state["project"]
    except Exception:
        project = None
    _stamp_cache = project
    return project


def _rule_stamp() -> Optional[str]:
    """The stamp of the session step 3 is about (SIMP-D2-211), read read-only:
    None when there is none (no session, no hooks.db, no row, or anything that
    cannot be read: fail-open), "" for a stamp that names no project, else the
    name it holds. The session is the pinned one, else the one
    CLAUDE_CODE_SESSION_ID names, spelt as use_session spells it. hooks.db is
    opened read-only, never created or migrated, so a shell-run ticket command
    keeps working when it is missing or broken."""
    sid = _session_id
    if not sid:
        sid = re.sub(r"[^A-Za-z0-9_-]", "_", os.environ.get("CLAUDE_CODE_SESSION_ID") or "")[:64]
    if not sid:
        return None
    try:
        path = Path(_hook_state().DB_PATH)
        if not path.is_file():
            return None
        conn = connect_db(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            row = conn.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                               (sid, "session")).fetchone()      # hook_state.SESSION_HOOK
        finally:
            conn.close()
        if not row:
            return None
        state = json.loads(row[0])
        if not isinstance(state, dict):
            return None
        project = state.get("project")
        return project if isinstance(project, str) and project else ""
    except Exception:
        return None


# SessionStart sources after which a new session inherits its tab's project
# (SIMP-D2-211): a /clear, and a compaction that brings a new session id.
_INHERITING_SOURCES = ("clear", "compact")


def choose_session_project(source: str, has_process_key: bool, read=None):
    """The project a new session takes at SessionStart (SIMP-D2-211), from the
    payload's `source`, whether this hook run has a process key
    (hook_state.process_key) and the process record read
    (hook_state.read_process_record: (status, record)). Pure: no I/O, no
    environment. Returns (choice, why): choice is a project name, "" (no
    project) or None ("take the setting"); why is the trace row's word.
      clear/compact, no process key            -> None, no-process-key
      clear/compact, record unreadable         -> None, record-unreadable
      clear/compact, no record                 -> None, no-record
      clear, the record has a `pending` key    -> pending ("" = no project), pending
      clear (no pending) or compact, `current` -> current, inherited
      clear/compact, neither key               -> None, no-record
      any other source                         -> None, setting
    A compaction never takes the waiting switch: it is the same conversation.
    The caller then turns a name that is not a registered project into the
    setting (why `unregistered`) and "take the setting" into today's rule."""
    if source not in _INHERITING_SOURCES:
        return None, "setting"
    if not has_process_key:
        return None, "no-process-key"
    status, record = read if isinstance(read, tuple) and len(read) == 2 else ("none", {})
    if status == "unreadable":
        return None, "record-unreadable"
    if status != "ok" or not isinstance(record, dict):
        return None, "no-record"
    if source == "clear" and isinstance(record.get("pending"), str):
        return record["pending"], "pending"
    if isinstance(record.get("current"), str):
        return record["current"], "inherited"
    return None, "no-record"


def _checked(source: str, name) -> Optional[Dict[str, Any]]:
    """The config of `name` when it is a registered project; else None, with
    one WARN line per process for this (source, name)."""
    if is_valid_project_name(name):
        return load_projects()[name]
    key = (source, str(name))
    if key not in _warned:
        _warned.add(key)
        print(f"WARN {source} names '{name}', which is not a registered project; ignored",
              file=sys.stderr)
    return None


def _hermes_session() -> Optional[str]:
    """The Hermes session step 0 answers for, or None (step 0 is skipped): the
    pinned session when hook_state.hermes_session_id() says this process is a
    Hermes one or the pinned id has a hermes_project row, else
    hermes_session_id(). With no pin and no HERMES_SESSION_ID nothing is
    loaded or read. Never raises: a failure counts as no Hermes session."""
    if not _session_id and not os.environ.get("HERMES_SESSION_ID"):
        return None
    try:
        hook_state = _hook_state()
        env = hook_state.hermes_session_id()
        if _session_id and (env is not None or hook_state.hermes_row_exists(_session_id)):
            return _session_id
        return env
    except Exception:
        return None


def _resolve_hermes(sid: str):
    """Step 0 for Hermes session `sid` (hook_state.read_hermes_answer): (config,
    'session') for a record, or with no record the SessionStart stamp (ruling
    1 of memory SIMP-M-D1-298), naming a registered project; else (None,
    None). No record and an unreadable one are logged to hooks.db once per
    process."""
    global _no_hermes_logged
    try:
        hook_state = _hook_state()
        status, name = hook_state.read_hermes_answer(sid)
    except Exception:
        hook_state, status, name = None, "unreadable", ""
    if status != "ok" and not _no_hermes_logged:
        _no_hermes_logged = True
        if status == "unreadable":
            outcome, what = "hermes-record-unreadable", "unreadable project record: no project"
        elif status == "stamp":
            outcome, what = "no-hermes-record", (f"no project record: the SessionStart stamp answered: "
                                                 f"{name or 'no project'}")
        else:
            outcome, what = "no-hermes-record", "no project record and no stamp: no project"
        try:
            (hook_state or _hook_state()).log_event("project_resolver", sid, "resolve", outcome,
                                                    reason=f"Hermes session {sid}: {what}")
        except Exception:
            pass
    if status in ("ok", "stamp") and name:
        cfg = _checked("this Hermes session's record" if status == "ok" else "this session's stamp", name)
        if cfg:
            return cfg, "session"
    return None, None


def _agy_session() -> Optional[str]:
    """The Antigravity session step 0b answers for, or None (step 0b is
    skipped): the pinned session when hook_state.agy_session_id() says this
    process is an Antigravity one or the pinned id has an agy_project row, else
    agy_session_id(). With no pin and no ANTIGRAVITY_CONVERSATION_ID nothing is
    loaded or read. Never raises: a failure counts as no Antigravity session."""
    if not _session_id and not os.environ.get("ANTIGRAVITY_CONVERSATION_ID"):
        return None
    try:
        hook_state = _hook_state()
        env = hook_state.agy_session_id()
        if _session_id and (env is not None or hook_state.agy_row_exists(_session_id)):
            return _session_id
        return env
    except Exception:
        return None


def _resolve_agy(sid: str):
    """Step 0b for Antigravity session `sid` (hook_state.read_agy_answer,
    SIMP-D1-341): (config, 'session') for a record, or with no record the
    SessionStart stamp (or, for a subagent with neither yet, its root
    conversation's answer), naming a registered project; else (None, None).
    No record and an unreadable one are logged to hooks.db once per process."""
    global _no_agy_logged
    try:
        hook_state = _hook_state()
        status, name = hook_state.read_agy_answer(sid)
        if status == "none":
            root = hook_state.agy_root_session_id()
            if root and root != sid:
                status, name = hook_state.read_agy_answer(root)
    except Exception:
        hook_state, status, name = None, "unreadable", ""
    if status != "ok" and not _no_agy_logged:
        _no_agy_logged = True
        if status == "unreadable":
            outcome, what = "agy-record-unreadable", "unreadable project record: no project"
        elif status == "stamp":
            outcome, what = "no-agy-record", (f"no project record: the SessionStart stamp answered: "
                                              f"{name or 'no project'}")
        else:
            outcome, what = "no-agy-record", "no project record and no stamp: no project"
        try:
            (hook_state or _hook_state()).log_event("project_resolver", sid, "resolve", outcome,
                                                    reason=f"Antigravity session {sid}: {what}")
        except Exception:
            pass
    if status in ("ok", "stamp") and name:
        cfg = _checked("this Antigravity session's record" if status == "ok" else "this session's stamp", name)
        if cfg:
            return cfg, "session"
    return None, None


def _resolve():
    """(project config or None, source) by the order in the module docstring;
    source is 'session', 'env', 'setting', 'branch' or None."""
    global _no_stamp_logged
    hermes = _hermes_session()
    if hermes:
        return _resolve_hermes(hermes)
    agy = _agy_session()
    if agy:
        return _resolve_agy(agy)
    stamped = _stamped_project()
    if stamped:
        cfg = _checked("this session's stamp", stamped)
        if cfg:
            return cfg, "session"
    env = os.environ.get("SIMPLEX_PROJECT")
    if env:
        cfg = _checked("SIMPLEX_PROJECT", env)
        if cfg:
            return cfg, "env"
    setting = get_active_setting()
    if setting:
        cfg = _checked("database/config.json active_project", setting)
        if cfg:
            stamp = _rule_stamp()
            if stamp != "":         # a stamp naming no project skips this step (SIMP-D2-211)
                if _session_id and stamp is None and not _no_stamp_logged:
                    # A hook whose session has no stamp at all (it ran before
                    # SessionStart): spec 4.4.1 says the live setting is used
                    # and hooks.db says so.
                    _no_stamp_logged = True
                    try:
                        _hook_state().log_event("project_resolver", _session_id, "resolve", "no-stamp",
                                                reason=f"no session stamp: using setting {setting}")
                    except Exception:
                        pass
                return cfg, "setting"
    current = _get_current_branch()
    if current:
        for cfg in load_projects().values():
            if cfg.get("branch") == current:
                return cfg, "branch"
    return None, None


def get_active_project() -> Optional[Dict[str, Any]]:
    """Return the active project's config, or None (module docstring has the
    order). In a Hermes session (step 0) or an Antigravity session (step 0b),
    its own record, else its stamp. Otherwise, with no setting and no session
    stamp this is the project whose branch matches the current simplex_mind
    git branch; on master, None.
    The new steps never raise (an unreadable stamp or setting counts as none);
    the branch step reads projects.yaml exactly as before."""
    return _resolve()[0]


def active_source() -> Optional[str]:
    """Which step gave get_active_project's answer: 'session', 'env',
    'setting', 'branch', or None when no project is active."""
    try:
        return _resolve()[1]
    except Exception:
        return None


def get_project(name: str) -> Optional[Dict[str, Any]]:
    """Look up a project by name. Returns None if not found."""
    projects = load_projects()
    if name in projects:
        return projects[name]
    if name == "simplex_mind":
        # Check if explicitly registered first
        return projects.get("simplex_mind", dict(_SIMPLEX_MIND_ENTRY))
    return None


def get_ticket_db_path(target: Optional[str] = None) -> Path:
    """
    Resolve the ticket database path for a project.

    Args:
        target: Project name. If None, uses active project.

    Returns:
        Path to <project_path>/database/tickets.db
    """
    if target:
        proj = get_project(target)
        if not proj:
            # An explicitly named target must resolve — falling through to the
            # active project would silently misroute tickets into the wrong DB.
            raise ValueError(
                f"Unknown project target '{target}' — not registered in projects.yaml"
            )
        return Path(proj["path"]) / "database" / "tickets.db"

    # Fall back to active project
    active = get_active_project()
    if active:
        return Path(active["path"]) / "database" / "tickets.db"

    # Last resort: simplex_mind brain DB
    return _REPO_ROOT / "database" / "tickets.db"


def get_memory_scopes_dir() -> Path:
    """The folder holding the memory store of every scope that is no project
    registered on this machine: <brain>/database/memory/scopes/ (SIMP-D1-180).
    Creates nothing."""
    return _REPO_ROOT / "database" / "memory" / "scopes"


def get_memory_db_path(scope: str) -> Path:
    """
    The memory store file of one scope (SIMP-D1-180), beside the project's
    tickets.db. Returns a path and creates nothing.

        'you'                          -> <brain>/database/memory/you.db
        'simplex_mind'                 -> <brain>/database/memory.db (its path
                                          from projects.yaml when registered there)
        a project in projects.yaml     -> <project path>/database/memory.db
        any other scope                -> <brain>/database/memory/scopes/<scope>.db

    Raises ValueError for an empty scope, and for an unregistered one that
    cannot name a file (the project-name pattern: letters, digits, '_', '.',
    '-', starting with a letter or digit).
    """
    if not isinstance(scope, str) or not scope.strip():
        raise ValueError(f"no memory store for scope {scope!r}: a scope name is required")
    scope = scope.strip()
    if scope == "you":
        return _REPO_ROOT / "database" / "memory" / "you.db"
    projects = load_projects()
    if scope in projects:
        return Path(projects[scope]["path"]) / "database" / "memory.db"
    if scope == "simplex_mind":
        # _REPO_ROOT read now, not _SIMPLEX_MIND_ENTRY's copy of it from import time.
        return _REPO_ROOT / "database" / "memory.db"
    if not _PROJECT_NAME_RE.fullmatch(scope):
        raise ValueError(f"scope {scope!r} cannot name a memory store file: letters, digits, '_', '.' "
                         f"and '-', starting with a letter or digit")
    return get_memory_scopes_dir() / f"{scope}.db"


def get_ticket_prefix(target: Optional[str] = None) -> str:
    """
    Resolve the ticket prefix for a project.

    Args:
        target: Project name. If None, uses active project.

    Returns:
        Prefix string (e.g. "CORN", "SHOP", "SIMP")
    """
    if target:
        proj = get_project(target)
        if not proj:
            raise ValueError(
                f"Unknown project target '{target}' — not registered in projects.yaml"
            )
        return proj["ticket_prefix"]

    active = get_active_project()
    if active:
        return active["ticket_prefix"]

    return "SIMP"


def checklists_enabled(project: Optional[str]) -> bool:
    """False only when the project's projects.yaml entry says `checklists: false`
    (SIMP-L3-025, user decision 2026-10-07 for cad). Then the user-facing checklist
    rule (SIMP-D2-080) does not apply to that project's tickets: work closes on the
    user's word in chat. The brain (simplex_mind) and unknown projects always keep
    checklists; anything unreadable counts as on, so the rule is never lost by accident."""
    if not project or project == "simplex_mind":
        return True
    try:
        proj = get_project(project)
    except Exception:
        return True
    if not proj:
        return True
    value = proj.get("checklists", True)
    if isinstance(value, bool):
        return value
    return str(value).split("#", 1)[0].strip().strip("'\"").lower() not in ("false", "no", "off", "0")


def flag_on(value) -> bool:
    """A projects.yaml yes/no value that defaults to off: True only for true
    (or the text true, yes, on, 1, any letter case, a trailing comment
    aside)."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).split("#", 1)[0].strip().strip("'\"").lower() in ("true", "yes", "on", "1")


def commits_db(name: Optional[str]) -> bool:
    """True when the project's projects.yaml entry says `commit_db: true`
    (SIMP-D1-180): its database/tickets.db and database/memory.db are
    committed to its own git repo and both computers' records are combined on
    pull (simplex project db setup). Off by default, off for the brain
    (simplex_mind's databases are never committed), for an unknown project and
    for anything unreadable."""
    if not name or name == "simplex_mind":
        return False
    try:
        proj = load_projects().get(name)
    except Exception:
        return False
    return bool(proj) and flag_on(proj.get("commit_db"))


def checklists_enabled_for_ticket(ticket_id: str) -> bool:
    """checklists_enabled() for the project a ticket ID's prefix belongs to."""
    return checklists_enabled(infer_project_from_prefix(ticket_id or ""))


def infer_project_from_prefix(ticket_id: str) -> Optional[str]:
    """
    Given a ticket ID like 'PROJ-122', extract the prefix and find the
    matching project in projects.yaml.

    Returns:
        Project name or None if no match found.
    """
    if "-" not in ticket_id:
        return None
    prefix = ticket_id.split("-", 1)[0].upper()

    for proj in get_all_projects():
        if proj["ticket_prefix"].upper() == prefix:
            return proj["name"]

    return None
