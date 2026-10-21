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
checkout; `--clear` removes the setting only. Since plan step C8
(SIMP-D2-179) it first refuses a project whose old brain branch still
carries more than its systems.md section (project_relay/changeover.py), then
generates the project's agents, skills and MCP servers from its manifest
(project_relay/generator.py), writing the setting last. Several projects'
generated files sit side by side (plan step C12a, SIMP-D1-131);
`simplex project clean <name> | --all` removes them. The way back to branch
mode is `simplex project use --clear`, then `simplex project clean --all`,
then `git checkout <branch>`.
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
    print("  simplex project use <name>   set the active project (database/config.json) and generate "
          "its agents, skills and MCP servers", file=file)
    print("  simplex project use --clear  clear the setting only; back to branch mode: then "
          "simplex project clean --all, then git checkout <branch>", file=file)
    print("  simplex project clean <name> | --all   remove one project's or every project's generated "
          "files", file=file)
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
_CLEAN_USAGE = "usage: simplex project clean <name> | --all"


class _SettingError(Exception):
    """database/config.json could not be written; the generator puts its files back."""


def _read_config(project_resolver):
    """database/config.json as a dict, or None when there is no file. Raises
    when the file is not a readable JSON object: it carries the onboarding
    flag, so it is refused, never rewritten."""
    config = project_resolver._CONFIG_JSON
    if not config.exists():
        return None
    data = json.loads(config.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{config} is not a JSON object; not rewritten")
    return data


def _setting_refused(e) -> None:
    print(f"ERROR database/config.json cannot be read ({e}); the setting was not written",
          file=sys.stderr)


def _setter(project_resolver, name):
    """The callable the generator runs last: writes (or, name None, removes)
    active_project; a failure raises _SettingError so the generator undoes."""
    def write():
        try:
            project_resolver.set_active_setting(name)
        except Exception as e:
            raise _SettingError(str(e)) from e
    return write


def _generator_refused(e) -> None:
    """A generator failure. "nothing was changed" holds unless the undo failed
    too: that GeneratorError is raised from the original error and names what
    was not put back and where the backup is."""
    from project_relay.generator import GeneratorError
    if isinstance(e, GeneratorError):
        text = str(e)
        undo_failed = e.__cause__ is not None
    else:
        text, undo_failed = f"{type(e).__name__}: {e}", False
    print(f"ERROR {text}" + ("" if undo_failed else "; nothing was changed"), file=sys.stderr)


def _counts(active) -> str:
    """`<a> agent(s), <s> skill(s), <m> MCP server(s), <p> plugin(s)` from one
    generated project's entry in the generation record."""
    servers = (active.get("mcp_json") or {}).get("servers") or {}
    plugins = (active.get("settings_local") or {}).get("enabledPlugins") or []
    return (f"{len(active.get('files') or {})} agent(s), {len(active.get('dirs') or {})} skill(s), "
            f"{len(servers)} MCP server(s), {len(plugins)} plugin(s)")


def _had_outputs(active) -> bool:
    """True when a generated project's record entry lists any file, folder, server or key."""
    local = active.get("settings_local") or {}
    return bool(active.get("files") or active.get("dirs")
                or (active.get("mcp_json") or {}).get("servers")
                or local.get("enabledMcpjsonServers") or local.get("enabledPlugins"))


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
    project = project_resolver.get_project(name)
    if not project:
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
    from project_relay import changeover, core, generator
    from project_relay.core import DEFAULT_MANIFEST, ManifestError
    message = changeover.refusal(project)          # spec 6 item 2: before anything is written
    if message:
        print(f"ERROR {message}", file=sys.stderr)
        return 1
    try:
        _read_config(project_resolver)             # an unreadable config.json: refused before any write
    except Exception as e:
        _setting_refused(e)
        return 1
    already = project_resolver.get_active_setting() == name
    # The same project again regenerates; its config.json is not rewritten.
    set_setting = (lambda: None) if already else _setter(project_resolver, name)
    try:
        before = generator.read_record()["generated"].get(name) or {}
    except Exception:
        before = {}              # use() refuses a damaged record itself
    try:
        warnings = generator.use(project, set_setting=set_setting)
    except _SettingError as e:
        _setting_refused(e)
        return 1
    except ManifestError as e:
        print(f"ERROR manifest of {name}: {e}; nothing was changed", file=sys.stderr)
        return 1
    except Exception as e:
        _generator_refused(e)
        return 1
    for line in warnings:
        print(line)
    try:
        has_manifest = core.manifest_path(project) is not None
    except Exception:
        has_manifest = True      # use() accepted it a moment ago; never claim there is none
    counts = ""
    if has_manifest:
        try:
            counts = ": " + _counts(generator.read_record()["generated"].get(name) or {})
        except Exception as e:
            print(f"WARN the generation record cannot be read back ({e}); the counts are unavailable")
    if already:
        print(f"OK active_project already {name}"
              + (f"; generated files refreshed{counts} — start a new session (/clear or a fresh claude) "
                 "for them to take effect" if has_manifest else ""))
    else:
        print(f"OK active_project: {name} — start a new session (/clear or a fresh claude) for it to "
              "take effect; a resumed session keeps its project")
        if has_manifest:
            print(f"OK generated for {name}{counts}")
    if not has_manifest and before.get("project") == name and _had_outputs(before):
        # its manifest is gone, so use() removed what it generated earlier
        print(f"OK removed the generated files of {name} — start a new session (/clear or a fresh claude)")
    if not has_manifest:
        print(f"OK {name} has no manifest ({DEFAULT_MANIFEST}): nothing to generate")
    branch = project_resolver._get_current_branch()
    if branch and branch != "develop":   # ruling R8: warn, never refuse
        print(f"WARN the brain is on branch {branch}; the setting overrides that branch's project. "
              "The project layer expects develop: git checkout develop")
    return 0


def _project_clear(project_resolver) -> int:
    """Clears the setting only (ruling R1 of plan step C12a): every generated
    project's files stay for the sessions still using them; a NOTE names them.
    A damaged generation record does not stop it: the setting does not depend
    on the record, and a WARN says the remaining files are unknown."""
    import re
    from project_relay import generator
    had = project_resolver.get_active_setting()
    # A missing file is not created. An existing one is read first: an unparseable
    # file is refused rather than called branch mode, and a file with no
    # active_project key is left exactly as it is (no rewrite, no reformat).
    try:
        data = _read_config(project_resolver)
    except Exception as e:
        _setting_refused(e)
        return 1
    damaged = None
    try:
        entries = generator.read_record()["generated"]
    except generator.GeneratorError as e:
        why = re.search(r"is damaged \((.*)\); move it aside", str(e))
        damaged, entries = (why.group(1) if why else str(e)), {}
    remaining = [n for n, entry in sorted(entries.items()) if _had_outputs(entry)]
    if data is not None and "active_project" in data:
        try:
            _setter(project_resolver, None)()
        except _SettingError as e:
            _setting_refused(e)
            return 1
    if had:
        print("OK active_project cleared — branch mode (the brain's branch picks the project); "
              "start a new session (/clear or a fresh claude)")
    else:
        print("OK no active_project set — already branch mode")
    if damaged is not None:
        print(f"WARN database/generated.json is damaged ({damaged}); the setting was cleared but which "
              "generated files remain is unknown: run simplex doctor")
    elif remaining:
        print(f"NOTE generated files remain for {', '.join(remaining)}: run simplex project clean --all "
              "before any git checkout of a brain branch")
    return 0


def _project_clean(args: list) -> int:
    everything = "--all" in args
    names = [a for a in args if a != "--all"]
    if (args.count("--all") > 1 or (everything and names) or (not everything and len(names) != 1)
            or any(n.startswith("-") for n in names)):
        print(_CLEAN_USAGE, file=sys.stderr)
        return 2
    _ensure_skills_path()
    from project_relay import generator
    try:
        removed, warnings = generator.clean(None if everything else names[0], all=everything)
    except Exception as e:
        _generator_refused(e)
        return 1
    for line in warnings:
        print(line)
    for name in removed:
        print(f"OK removed the generated files of {name}")
    if not removed:
        print("OK nothing generated" if everything else f"OK {names[0]} has nothing generated")
    return 0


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
        if sub == "clean":
            return _project_clean(args[2:])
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
