"""simplex — unified CLI dispatcher (SIMP-D2-023).

Thin by design: every subcommand rewrites argv and calls the existing
agent-skills module's main(), so flags and --help come from the modules
themselves and no tool logic lives here. Script paths remain canonical
(hooks, cron, non-Claude agents call them directly); the CLI is an installed
convenience. Supported install is editable only (`pip install -e .`) — the
dispatcher resolves the agent-skills tree relative to this file inside the
repo checkout.

`simplex project use <name>` writes the local `active_project` setting in
database/config.json (project layer, SIMP-D1-121) and never runs git
checkout; `--clear` removes it. Branch mode, where the brain's branch picks
the project, is reached by a plain `git checkout <branch>` with no setting.
"""
import importlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS = REPO_ROOT / "src" / "utils" / "agent_skills"

# (command words) -> (agent-skills module, injected argv prefix)
COMMANDS = {
    ("init",): ("init", []),
    ("doctor",): ("doctor", []),
    ("status",): ("doctor", ["--status"]),
    ("digest",): ("memory.session_digest", []),
    ("ticket", "create"): ("tickets.ticket_create", []),
    ("ticket", "list"): ("tickets.ticket_list", []),
    ("ticket", "read"): ("tickets.ticket_read", []),
    ("ticket", "update"): ("tickets.ticket_update", []),
    ("ticket", "merge"): ("tickets.ticket_merge", []),
    ("memory", "write"): ("memory.memory_write", []),
    ("memory", "search"): ("memory.hybrid_search", []),
    ("memory", "read"): ("memory.memory_read", []),
    ("memory", "sync"): ("memory.memory_sync", []),
    ("memory", "explain"): ("memory.memory_recall", ["--explain"]),
    ("memory", "retire"): ("memory.memory_retire", []),
    ("memory", "restore"): ("memory.memory_restore", []),
    ("memory", "sweep"): ("memory.memory_sweep", []),
    ("memory", "miss"): ("memory.recall_miss", []),
    ("memory", "tree"): ("memory.memory_tree_cli", []),
    ("memory", "battery"): ("memory.recall_battery", []),
    ("history", "ingest"): ("conversation.conversation_ingest", []),
    ("history", "search"): ("conversation.conversation_read", ["--action", "search"]),
    ("history", "stats"): ("conversation.conversation_read", ["--action", "stats"]),
    ("history", "purge"): ("conversation.conversation_purge", []),
    ("backup",): ("backup_db", []),
    ("checklist", "audit"): ("checklist_audit", []),
    ("checklist", "new"): ("checklist_new", []),
    ("checklist", "complete"): ("checklist_complete", []),
    ("checklist", "marks"): ("checklist_marks", []),
    ("distill",): ("memory.distiller", []),
    ("subconscious", "audit"): ("subconscious_audit", []),
    ("subconscious", "index"): ("subconscious_index", []),
    ("bench",): ("agent_bench", []),
    ("office", "up"): ("agent_office.office_cmd", ["up"]),
    ("office", "down"): ("agent_office.office_cmd", ["down"]),
    ("office", "status"): ("agent_office.office_cmd", ["status"]),
    ("review-package",): ("review_package", []),
    ("agents",): ("agent_usage", ["launches"]),
    ("cost",): ("agent_usage", ["cost"]),
    ("ci",): ("local_ci", ["run"]),
    ("ci", "status"): ("local_ci", ["status"]),
    ("ci", "report"): ("local_ci", ["report"]),
}


def _print_usage(file=None):
    file = file or sys.stdout
    print("simplex — simplex_mind brain CLI\n", file=file)
    print("  simplex project use <name>   set the active project (database/config.json)", file=file)
    print("  simplex project use --clear  remove the setting: branch mode", file=file)
    print("  simplex project list         the setting, then registered projects, active one starred", file=file)
    for words in sorted(COMMANDS):
        print(f"  simplex {' '.join(words)}", file=file)
    print("\nEvery subcommand forwards to the corresponding agent-skills tool —", file=file)
    print("append --help for its flags (e.g. simplex ticket create --help).", file=file)


def _ensure_skills_path():
    # The tools' import fallbacks assume script-mode sys.path (their own dir
    # present) — recreate that environment for package-mode dispatch too.
    for d in (SKILLS, SKILLS / "memory", SKILLS / "tickets", SKILLS / "conversation",
              SKILLS / "subconscious"):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))


def _dispatch(module_name: str, args: list, label: str) -> int:
    _ensure_skills_path()
    mod = importlib.import_module(module_name)
    saved_argv = sys.argv
    sys.argv = [f"simplex {label}"] + args
    try:
        rc = mod.main()
    except SystemExit as e:
        code = e.code
        return code if isinstance(code, int) else (0 if code is None else 1)
    finally:
        sys.argv = saved_argv
    return rc if isinstance(rc, int) else 0


_USE_USAGE = "usage: simplex project use <name> | --clear"


def _project_use(args: list) -> int:
    clear = "--clear" in args
    names = [a for a in args if a != "--clear"]
    if (clear and names) or (not clear and len(names) != 1):
        print(_USE_USAGE, file=sys.stderr)
        return 2
    _ensure_skills_path()
    import project_resolver
    if clear:
        return _project_clear(project_resolver)
    name = names[0]
    if not project_resolver.get_project(name):
        print(f"ERROR unknown project '{name}' — not registered in projects.yaml", file=sys.stderr)
        return 1
    if not project_resolver.is_valid_project_name(name):
        if name == "simplex_mind":   # the implicit brain entry, not registered in projects.yaml
            print("ERROR simplex_mind is the brain, not a project — use "
                  "simplex project use --clear for no project", file=sys.stderr)
        else:
            print(f"ERROR project name '{name}' must be a slug (letters, digits, . _ -) "
                  "to be exported as SIMPLEX_PROJECT", file=sys.stderr)
        return 1
    if project_resolver.get_active_setting() == name:
        print(f"OK active_project already {name}")
    else:
        if not _write_setting(project_resolver, name):
            return 1
        print(f"OK active_project: {name} — start a new session (/clear or a fresh claude) for it to "
              "take effect; a resumed session keeps its project")
    branch = project_resolver._get_current_branch()
    if branch and branch != "develop":   # ruling R8: warn, never refuse
        print(f"WARN the brain is on branch {branch}; the setting overrides that branch's project. "
              "The project layer expects develop: git checkout develop")
    return 0


def _project_clear(project_resolver) -> int:
    had = project_resolver.get_active_setting()
    # A missing file is not created. An existing one is read first: an unparseable
    # file is refused rather than called branch mode, and a file with no
    # active_project key is left exactly as it is (no rewrite, no reformat).
    config = project_resolver._CONFIG_JSON
    if config.exists():
        try:
            data = json.loads(config.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError(f"{config} is not a JSON object; not rewritten")
        except Exception as e:
            print(f"ERROR database/config.json cannot be read ({e}); the setting was not written",
                  file=sys.stderr)
            return 1
        if "active_project" in data and not _write_setting(project_resolver, None):
            return 1
    if had:
        print("OK active_project cleared — branch mode (the brain's branch picks the project); "
              "start a new session (/clear or a fresh claude)")
    else:
        print("OK no active_project set — already branch mode")
    return 0


def _write_setting(project_resolver, name) -> bool:
    try:
        project_resolver.set_active_setting(name)
    except Exception as e:
        print(f"ERROR database/config.json cannot be read ({e}); the setting was not written",
              file=sys.stderr)
        return False
    return True


def _project_list() -> int:
    _ensure_skills_path()
    import project_resolver
    setting = project_resolver.get_active_setting()
    if not setting:
        print("active_project: none (branch mode)")
    elif project_resolver.is_valid_project_name(setting):
        print(f"active_project: {setting}")
    else:
        print(f"active_project: {setting} (ignored: not a registered project or not a slug)")
    active = project_resolver.get_active_project()
    active_name = active["name"] if active else None
    for proj in project_resolver.get_all_projects():
        marker = "*" if proj["name"] == active_name else " "
        print(f"{marker} {proj['name']}  (branch {proj.get('branch') or '-'}, "
              f"prefix {proj['ticket_prefix']})")
    return 0


def _force_utf8() -> None:
    """Make stdout/stderr UTF-8 whatever the shell says (SIMP-D2-104).

    In a Git Bash pipe with PYTHONUTF8 unset, Windows Python encodes stdout as
    cp1252: every em dash the tools print becomes byte 0x97, grep answers
    'Binary file (standard input) matches' and the terminal shows a block
    character (round 13, 2026-09-06). Hooks are protected by the PYTHONUTF8=1
    in settings.json; the installed command is not — so it protects itself.
    Streams without reconfigure() (pytest capture, custom wrappers) are left
    alone; never raises."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        try:
            if stream is None or not hasattr(stream, "reconfigure"):
                continue
            if (getattr(stream, "encoding", "") or "").lower().replace("-", "") == "utf8":
                continue
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv=None) -> int:
    _force_utf8()
    args = list(sys.argv[1:] if argv is None else argv)
    if not SKILLS.is_dir():
        print("ERROR simplex requires an editable install from the simplex_mind repo: "
              "pip install -e .", file=sys.stderr)
        return 1
    if not args or args[0] in ("-h", "--help"):
        _print_usage()
        return 0
    if args[0] == "project":
        sub = args[1] if len(args) > 1 else ""
        if sub == "use":
            return _project_use(args[2:])
        if sub == "list":
            return _project_list()
        print(f"ERROR unknown command: project {sub}".rstrip(), file=sys.stderr)
        _print_usage(file=sys.stderr)
        return 2
    for length in (2, 1):  # longest prefix wins
        key = tuple(args[:length])
        if key in COMMANDS:
            module_name, injected = COMMANDS[key]
            return _dispatch(module_name, injected + args[length:], " ".join(key))
    print(f"ERROR unknown command: {' '.join(args[:2])}", file=sys.stderr)
    _print_usage(file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
