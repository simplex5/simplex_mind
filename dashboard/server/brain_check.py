"""Whether the simplex_mind brain has everything the server uses, checked once at startup (DASH-D1-072).

The server imports the brain's modules by path (server/brain.py). A brain checkout on an older line
(master, an old project branch) lacks some of them, and the dashboard would fail screen by screen;
`python -m server` runs check() first and refuses to start, printing message(), when anything is missing.

    REQUIRED              every brain module the server imports (dotted, as imported after
                          brain.ensure_importable()) and every attribute the server reads on it
    check(agent_skills)   the missing items, [] when the brain is fine
    brain_identity(root)  `branch <b>, commit <sha>` (or `detached at <sha>`) of the brain checkout,
                          '' when git cannot say
    message(root, items)  the text printed when the server refuses to start

A new brain call in server/ goes into REQUIRED; server/tests/test_brain_check.py reads the server's
code and fails naming each use the table lacks. A server already running is not checked again, and a
brain switched while it runs is not noticed.
"""

import importlib
import subprocess
import sys
from pathlib import Path

from server import brain

# module -> the attributes the server reads on it (one it only assigns, like fresh_resolver's
# project_resolver._branch_cache, needs nothing of the brain and is not listed). conversation.conversation_db and memory.hook_state are
# reached through agent_usage's attributes, conversation.conversation_ingest through
# memory_tree._conversation_modules() (which loads it under its bare name; the file is the same).
REQUIRED: dict[str, tuple[str, ...]] = {
    "agent_usage": ("_rows", "_usage", "conversation_db", "cost_of_ticket", "hook_state", "usage_not_ready"),
    "checklist_audit": ("CHECKLIST_GLOB", "DEFAULT_COMPLETED_SUBDIR", "DEFAULT_TESTING_DIR", "SUMMARY_PREFIX",
                        "audit", "is_this_machines", "owner_machines", "parse_header", "pending_checklists",
                        "ticket_refs"),
    "conversation.conversation_db": ("DB_PATH", "EDIT_TOOL_RE", "TICKET_RE", "USAGE_TOTAL_SQL", "is_harness_row"),
    "conversation.conversation_ingest": ("TOOL_RESULT_CHARS", "_dir_key", "_path_to_claude_slug"),
    "memory.distiller": ("STATE_PATH", "load_state", "resolve"),
    "memory.hook_state": ("DB_PATH",),
    "memory.memory_db": ("VALID_TYPES", "entry_chain", "list_entries", "restore_entry", "retire_entry",
                         "row_to_dict", "scope_predicate", "store_files", "visible_scopes"),
    "memory.memory_recall": ("EVENT_MAX_AGE_DAYS", "MIN_IMPORTANCE", "_decided_at", "_tickets_in_tags"),
    "memory.memory_tree": ("_conversation_modules", "links_of"),
    "memory.memory_write": ("write_to_memory",),
    "memory.session_digest": ("DISTILLER_STATE", "SWEEP_STATE", "_get_resume_line"),
    "project_resolver": ("checklists_enabled", "get_active_project", "get_all_projects", "get_machine_id",
                         "get_project", "get_ticket_db_path", "infer_project_from_prefix", "load_projects"),
    "tickets.ticket_db": ("LIST_STATUSES", "MERGED_STATUS", "PRIORITY_ORDER", "VALID_TYPES", "_escape_like",
                          "add_finding", "append_note", "create_ticket", "get_ticket", "list_tickets",
                          "list_tickets_all", "update_ticket"),
}

GIT_TIMEOUT_S = 5
NOT_FOUND = "simplex_mind not found: {folder}"
REMEDY = ("The dashboard needs simplex_mind's develop: in {root} run git checkout develop && git pull, "
          "or with a project switched on (simplex project use <name>) keep the brain on develop.")
REMEDY_NOT_FOUND = "The dashboard/ folder must sit inside a simplex_mind checkout, beside its src/ folder."


def _agent_skills(root: Path) -> Path:
    return root / "src" / "utils" / "agent_skills"


def _importable(folder: Path) -> None:
    """brain.ensure_importable()'s path rule for another folder: it goes first on sys.path."""
    path = str(folder)
    if path in sys.path:
        sys.path.remove(path)
    sys.path.insert(0, path)


def check(agent_skills: Path | None = None) -> list[str]:
    """The items REQUIRED names that the brain lacks: a missing brain folder (one item), a module that
    fails to import (`module: <exception type>: <first line>`), each missing attribute (`module.attribute`).

    agent_skills=None checks the brain the server uses (brain.AGENT_SKILLS); the modules are imported
    in-process, as the routes import them later anyway.
    """
    folder = brain.AGENT_SKILLS if agent_skills is None else agent_skills
    if not folder.is_dir():
        return [NOT_FOUND.format(folder=folder)]
    if agent_skills is None:
        brain.ensure_importable()
    else:
        _importable(folder)
    importlib.invalidate_caches()
    missing: list[str] = []
    for name, attributes in REQUIRED.items():
        try:
            module = importlib.import_module(name)
        except (Exception, SystemExit) as exc:
            first = (str(exc).strip().splitlines() or [""])[0]
            missing.append(f"{name}: {type(exc).__name__}: {first}" if first else f"{name}: {type(exc).__name__}")
            continue
        missing += [f"{name}.{attr}" for attr in attributes if not hasattr(module, attr)]
    return missing


def brain_identity(root: Path) -> str:
    """`branch develop, commit 2f2f3f9` for the checkout at root, `detached at 2f2f3f9` on a detached HEAD;
    '' when git is missing or fails."""
    def git(*args: str) -> str:
        res = subprocess.run(["git", "-C", str(root), "rev-parse", *args], capture_output=True, text=True,
                             timeout=GIT_TIMEOUT_S)
        return res.stdout.strip() if res.returncode == 0 else ""
    try:
        branch, commit = git("--abbrev-ref", "HEAD"), git("--short", "HEAD")
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""
    if not (branch and commit):
        return ""
    return f"detached at {commit}" if branch == "HEAD" else f"branch {branch}, commit {commit}"


def message(root: Path, problems: list[str]) -> str:
    """What `python -m server` prints when it refuses to start: a headline, one indented line per item,
    then the remedy (where the dashboard must sit when the brain folder itself is missing)."""
    identity = brain_identity(root)
    where = f"{root} ({identity})" if identity else f"{root}"
    count = len(problems)
    head = (f"simplex_dashboard: cannot run on the simplex_mind brain at {where}: {count} "
            f"{'item' if count == 1 else 'items'} it uses {'is' if count == 1 else 'are'} missing")
    remedy = REMEDY_NOT_FOUND if not _agent_skills(root).is_dir() else REMEDY.format(root=root)
    return "\n".join([head, *(f"  {item}" for item in problems), remedy])
