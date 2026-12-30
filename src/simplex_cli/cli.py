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
checkout; `--clear` removes the setting only. Run inside a Claude Code
session (CLAUDE_PID set), either one also writes that tab's waiting switch
in hooks.db, which the tab's next /clear takes; other open tabs keep their
project (SIMP-D2-211). Since plan step C8
(SIMP-D2-179) it first refuses a project whose old brain branch still
carries more than its systems.md section (project_relay/changeover.py), then
generates the project's agents, skills and MCP servers from its manifest
(project_relay/generator.py), writing the setting last. Several projects'
generated files sit side by side (plan step C12a, SIMP-D1-131). Leaving a
project is `simplex project use --clear` or `simplex project use <other>`;
`simplex project clean <name> | --all` removes generated files, only right
before a `git checkout` of a brain branch and on the user's word: it refuses
while a session of the project was active in the last 24 hours unless
`--user-confirmed "<the user's words>"` is given (SIMP-D1-259). The way back
to branch mode is `simplex project use --clear`, then that clean, then
`git checkout <branch>`. `simplex project add` (plan step C13a,
SIMP-D1-139) registers a project the project-layer way: a projects.yaml entry
with no `branch:`, and the project's ref file, simplex-systems.md and
tickets.db in its own folder; it never touches a brain branch.
`simplex project db setup|pull|status` (SIMP-D1-180) forwards to
project_db_git.py: a `commit_db: true` project commits its databases.
"""
import importlib
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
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
    ("memory", "eval"): ("memory.recall_eval", []),
    ("memory", "split"): ("memory.memory_split", []),
    ("memory", "audit"): ("memory.memory_audit", []),
    ("memory", "set-importance"): ("memory.memory_set_importance", []),
    ("hooks", "timing"): ("memory.hook_timing", []),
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
    ("bench",): ("agent_bench", []),
    ("office", "up"): ("agent_office.office_cmd", ["up"]),
    ("office", "down"): ("agent_office.office_cmd", ["down"]),
    ("office", "status"): ("agent_office.office_cmd", ["status"]),
    ("review-package",): ("review_package", []),
    ("agents",): ("agent_usage", ["launches"]),
    ("agents", "sync"): ("antigravity_agents", []),
    ("trinity",): ("agy_trinity", []),
    ("cost",): ("agent_usage", ["cost"]),
    ("ci",): ("local_ci", ["run"]),
    ("ci", "status"): ("local_ci", ["status"]),
    ("ci", "report"): ("local_ci", ["report"]),
    ("files", "scan"): ("file_sweep", ["scan"]),
    ("files", "sweep"): ("file_sweep", ["sweep"]),
    ("files", "review"): ("file_sweep", ["review"]),
    ("files", "resolve"): ("file_sweep", ["resolve"]),
    ("files", "archive"): ("file_sweep", ["archive"]),
    ("files", "roles"): ("repo_consistency", ["roles"]),
    ("files", "chains"): ("repo_consistency", ["chains"]),
    ("files", "audit"): ("repo_consistency", ["audit"]),
    ("files", "sync"): ("file_index", ["sync"]),
    ("files", "query"): ("file_index", ["query"]),
    ("files", "tag"): ("file_index", ["tag"]),
    ("files", "summarize"): ("file_index", ["summarize"]),
}


def _print_usage(file=None):
    file = file or sys.stdout
    print("simplex — simplex_mind brain CLI\n", file=file)
    print("  simplex project use <name>   set the project new sessions start on (database/config.json), "
          "and this tab's after /clear when run inside a session; generate its agents, skills and MCP "
          "servers", file=file)
    print("  simplex project use --clear  clear the setting only (inside a session: this tab has no project "
          "after /clear); this is all leaving a project needs", file=file)
    print("  simplex project clean <name> | --all [--user-confirmed \"<words>\"]   remove one project's or "
          "every project's generated files, only right before a git checkout of a brain branch and on the "
          "user's word; refused while a session of the project was active in the last 24 hours unless "
          "--user-confirmed gives the user's words", file=file)
    print("  simplex project list         the setting, then registered projects, active one starred", file=file)
    print("  simplex project add <name> --path <dir> --prefix <PFX> [--ref-file <file>]   register a "
          "project with no brain branch and create its ref file, simplex-systems.md and tickets.db", file=file)
    print("  simplex project db setup <name> [--apply]   wire a commit_db project's repo to commit its "
          "databases (dry run without --apply)", file=file)
    print("  simplex project db pull <name> [--commit]   checkpoint the databases, git pull, integrity check; "
          "--commit commits the two databases first (never pushes)", file=file)
    print("  simplex project db status [<name>]   each commit_db project's wiring on this computer", file=file)
    for words in sorted(COMMANDS):
        print(f"  simplex {' '.join(words)}", file=file)
    print("\nEvery subcommand forwards to the corresponding agent-skills tool —", file=file)
    print("append --help for its flags (e.g. simplex ticket create --help).", file=file)


def _ensure_skills_path():
    # The tools' import fallbacks assume script-mode sys.path (their own dir
    # present) — recreate that environment for package-mode dispatch too.
    for d in (SKILLS, SKILLS / "memory", SKILLS / "tickets", SKILLS / "conversation"):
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
_CLEAN_USAGE = "usage: simplex project clean <name> | --all [--user-confirmed \"<the user's words>\"]"
_ADD_USAGE = "simplex project add <name> --path <dir> --prefix <PFX> [--ref-file <file>]"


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
    files = active.get("files") or {}
    # Count unique agent role stems and skill folder names so Claude + Antigravity + Hermes
    # pairs don't double-count one role or procedure.
    agent_names = {Path(rel).stem for rel in files}
    skill_names = {Path(rel).name for rel in (active.get("dirs") or {})}
    servers = (active.get("mcp_json") or {}).get("servers") or {}
    plugins = (active.get("settings_local") or {}).get("enabledPlugins") or []
    return (f"{len(agent_names)} agent(s), {len(skill_names)} skill(s), "
            f"{len(servers)} MCP server(s), {len(plugins)} plugin(s)")


def _had_outputs(active) -> bool:
    """True when a generated project's record entry lists any file, folder, server or key."""
    local = active.get("settings_local") or {}
    return bool(active.get("files") or active.get("dirs")
                or (active.get("mcp_json") or {}).get("servers")
                or local.get("enabledMcpjsonServers") or local.get("enabledPlugins"))


def _seed_tab(hook_state, pid: str) -> None:
    """Give tab `pid` its record before a waiting switch is written
    (SIMP-D2-211, F14): a tab open before records existed whose first act is
    `! simplex project use` (a `!` command fires no prompt hook, so the gate has
    not seeded it) would otherwise hold the switch alone, and a compaction with
    a new session id would take the setting. Seeded with the project of the
    SessionStart stamp of CLAUDE_CODE_SESSION_ID's session ("" for none); no
    variable or no stamp, no seed. The seed never changes an existing row; its
    result is ignored."""
    try:
        own = os.environ.get("CLAUDE_CODE_SESSION_ID")
        if not own:
            return
        stamp = hook_state.get_state(hook_state.SESSION_HOOK, hook_state._clean_session(own))
        if not isinstance(stamp, dict) or not stamp.get("session_start"):
            return
        project = stamp.get("project")
        hook_state.seed_process_record(pid, project if isinstance(project, str) else "")
    except Exception:
        pass


def _switch_tab(project_resolver, name: str, label: str) -> None:
    """The lines after a successful `project use` (SIMP-D2-211). Inside a
    Claude Code session (hook_state.claude_pid()) it writes this tab's waiting
    switch (`name`, "" for no project), which the tab's next /clear takes;
    outside one it writes nothing and says how to switch an open tab. `label`
    is the project as printed (`Y` or `no project`)."""
    hook_state = project_resolver._hook_state()
    pid = hook_state.claude_pid()
    new = (f"new sessions start on {name}" if name
           else "new sessions start with no project (branch mode: the brain's branch picks the project)")
    if pid is None:
        again = f"simplex project use {name}" if name else "simplex project use --clear"
        print(f"OK {new}; open sessions keep their project - to switch one, run this inside it "
              f"(! {again}), then /clear")
        return
    _seed_tab(hook_state, pid)
    if hook_state.set_process_pending(pid, name):
        print(f"OK this session's tab: {label} after /clear; other open sessions keep their project; {new}")
    else:
        print(f"OK {new}")
        print("WARN this tab's switch could not be recorded in database/hooks.db; the tab keeps its project "
              "at /clear - run simplex doctor")


class _RecordError(Exception):
    """This Hermes or Antigravity session's record could not be written to
    database/hooks.db; the generator puts its files back."""


_HERMES_CHILD = ("ERROR this is a delegated Hermes session; it uses its parent's project and cannot switch "
                 "(run simplex project use in the parent session)")
_AGY_CHILD = ("ERROR this is a delegated Antigravity session; it uses its parent's project and cannot switch "
              "(run simplex project use in the parent session)")
_SESSION_UNCHANGED = "the shared setting and other sessions are unchanged"
_HERMES_UNCHANGED = _SESSION_UNCHANGED


def _hermes_session(project_resolver):
    """(hook_state, session id) when this process is a Hermes session
    (hook_state.hermes_session_id, SIMP-D1-260), else None: the Claude Code
    path, unchanged."""
    hook_state = project_resolver._hook_state()
    sid = hook_state.hermes_session_id()
    return (hook_state, sid) if sid is not None else None


def _hermes_child(hook_state, sid) -> bool:
    """True when the session's own record is a `follow` row: a delegated child,
    which uses its parent's project and has no switch of its own."""
    status, record = hook_state.read_hermes_record(sid)
    return status == "ok" and "follow" in record


def _hermes_record(hook_state, sid, name: str, by: str):
    """The callable the generator runs last on the Hermes path: writes this
    session's record (`name`, "" for no project) in place of the setting; a
    failed write raises _RecordError so the generator undoes."""
    def write():
        if not hook_state.set_hermes_project(sid, name, by):
            raise _RecordError("database/hooks.db write failed")
    return write


def _agy_session(project_resolver):
    """(hook_state, session id) when this process is an Antigravity session
    (hook_state.agy_session_id, SIMP-D1-341), else None."""
    hook_state = project_resolver._hook_state()
    sid = hook_state.agy_session_id()
    return (hook_state, sid) if sid is not None else None


def _agy_child(hook_state, sid) -> bool:
    """True when this Antigravity session is a delegated subagent: either its
    own agy_project record is a `follow` row, or ANTIGRAVITY_ROOT_CONVERSATION_ID
    names a different conversation than `sid`."""
    status, record = hook_state.read_agy_record(sid)
    if status == "ok" and "follow" in record:
        return True
    root = hook_state.agy_root_session_id()
    return root is not None and root != sid


def _agy_record(hook_state, sid, name: str, by: str):
    """The callable the generator runs last on the Antigravity path: writes
    this session's agy_project record (`name`, "" for no project) in place of
    the setting; a failed write raises _RecordError so the generator undoes."""
    def write():
        if not hook_state.set_agy_project(sid, name, by):
            raise _RecordError("database/hooks.db write failed")
    return write


def _record_refused(label: str = "Hermes") -> None:
    print(f"ERROR this {label} session's project could not be written to database/hooks.db; nothing was "
          "changed - run simplex doctor", file=sys.stderr)


def _session_ref(hook_state, sid, project) -> None:
    """After a per-session switch (Hermes SIMP-D1-260 or Antigravity SIMP-D1-341)
    to `project` (None: no project), write the session's ref-file row so the
    protocol gate demands the new ref file and evidence capture ends the demand
    on a whole Read (SIMP-D2-176's row, with reason `switch` and the UTC
    `switched_at` the gate's ref-drift check compares with): mode `read` for a
    project whose ref file can be read, mode `none` otherwise, so no demand for
    the old file remains. Prints the NOTE, or a WARN when the file cannot be
    read or the row cannot be written."""
    switched_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")   # the gate's ref drift reads it
    state = {"mode": "none", "reason": "switch", "switched_at": switched_at}
    path = None
    if project and project.get("ref_file"):
        path = Path(project["path"]) / project["ref_file"]
        try:
            lines = len(path.read_text(encoding="utf-8").splitlines())
            state = {"mode": "read", "path": path.as_posix(), "lines": lines, "reason": "switch",
                     "project": project["name"], "switched_at": switched_at}
        except OSError as e:
            print(f"WARN {path.as_posix()} cannot be read ({type(e).__name__}): this session has no project "
                  "instructions - run simplex doctor")
    if not hook_state.set_state(hook_state.REF_FILE_HOOK, sid, state):
        print("WARN this session's ref-file demand could not be recorded in database/hooks.db - run simplex doctor")
    if state["mode"] == "read":
        print(f"NOTE read {path.resolve().as_posix()} before going on: it is this session's project instructions")


_hermes_ref = _session_ref


def _project_use(args: list) -> int:
    clear = "--clear" in args
    names = [a for a in args if a != "--clear"]
    if (clear and names) or (not clear and len(names) != 1):
        print(_USE_USAGE, file=sys.stderr)
        return 2
    _ensure_skills_path()
    import project_resolver
    hermes = _hermes_session(project_resolver)
    agy = None if hermes else _agy_session(project_resolver)
    if hermes and _hermes_child(*hermes):        # refused before anything is read or written
        print(_HERMES_CHILD, file=sys.stderr)
        return 1
    if agy and _agy_child(*agy):                 # refused before anything is read or written
        print(_AGY_CHILD, file=sys.stderr)
        return 1
    if clear:
        if hermes:
            return _hermes_clear(*hermes)
        if agy:
            return _agy_clear(*agy)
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
    if hermes:
        # A Hermes session (SIMP-D1-260): its own record changes, at once; the shared
        # setting and config.json are neither read nor written.
        current = project_resolver.get_active_project()
        already = bool(current) and current.get("name") == name
        set_setting = (lambda: None) if already else _hermes_record(*hermes, name, "use")
    elif agy:
        # An Antigravity session (SIMP-D1-341): its own record changes, at once; the
        # shared setting and config.json are neither read nor written.
        current = project_resolver.get_active_project()
        already = bool(current) and current.get("name") == name
        set_setting = (lambda: None) if already else _agy_record(*agy, name, "use")
    else:
        try:
            _read_config(project_resolver)         # an unreadable config.json: refused before any write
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
    except _RecordError:
        _record_refused("Antigravity" if agy else "Hermes")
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
    if (hermes or agy) and already:
        label = "Hermes" if hermes else "Antigravity"
        print(f"OK this {label} session is already on {name}"
              + (f"; generated files refreshed{counts}" if has_manifest else "") + f"; {_SESSION_UNCHANGED}")
    elif hermes or agy:
        label = "Hermes" if hermes else "Antigravity"
        session = hermes or agy
        print(f"OK this {label} session: {name} now; {_SESSION_UNCHANGED}")
        _session_ref(*session, project)
        if has_manifest:
            print(f"OK generated for {name}{counts}")
    elif already:
        print(f"OK active_project already {name}"
              + (f"; generated files refreshed{counts} — start a new session (/clear or a fresh session) "
                 "for them to take effect" if has_manifest else ""))
        _switch_tab(project_resolver, name, name)
    else:
        _switch_tab(project_resolver, name, name)
        if has_manifest:
            print(f"OK generated for {name}{counts}")
    if not has_manifest and before.get("project") == name and _had_outputs(before):
        # its manifest is gone, so use() removed what it generated earlier
        print(f"OK removed the generated files of {name} — start a new session (/clear or a fresh session)")
    if not has_manifest:
        print(f"OK {name} has no manifest ({DEFAULT_MANIFEST}): nothing to generate")
    branch = project_resolver._get_current_branch()
    if branch and branch != "develop":   # ruling R8: warn, never refuse
        print(f"WARN the brain is on branch {branch}; the setting overrides that branch's project. "
              "The project layer expects develop: git checkout develop")
    return 0


def _remaining_outputs():
    """(why the generation record is damaged or None, the projects whose
    generated files remain), for the NOTE after --clear."""
    import re
    from project_relay import generator
    damaged = None
    try:
        entries = generator.read_record()["generated"]
    except generator.GeneratorError as e:
        why = re.search(r"is damaged \((.*)\); move it aside", str(e))
        damaged, entries = (why.group(1) if why else str(e)), {}
    return damaged, [n for n, entry in sorted(entries.items()) if _had_outputs(entry)]


def _remaining_note(remaining) -> str:
    return (f"NOTE generated files remain for {', '.join(remaining)} for the sessions still using them; "
            "leave them. Only right before a git checkout of a brain branch, and on the user's word: "
            "simplex project clean --all")


def _hermes_clear(hook_state, sid) -> int:
    """--clear inside a Hermes session (SIMP-D1-260): this session's record
    becomes "" (no project) at once; the shared setting and config.json are
    neither read nor written. Generated files stay, as after the setting's
    --clear, and the same NOTE names them."""
    damaged, remaining = _remaining_outputs()
    if not hook_state.set_hermes_project(sid, "", "clear"):
        _record_refused("Hermes")
        return 1
    print(f"OK this Hermes session: no project now (the simplex_mind brain); {_SESSION_UNCHANGED}")
    _session_ref(hook_state, sid, None)
    if damaged is not None:
        print(f"WARN database/generated.json is damaged ({damaged}); which generated files remain is unknown: "
              "run simplex doctor")
    elif remaining:
        print(_remaining_note(remaining))
    return 0


def _agy_clear(hook_state, sid) -> int:
    """--clear inside an Antigravity session (SIMP-D1-341): this session's
    record becomes "" (no project) at once; the shared setting and config.json
    are neither read nor written. Generated files stay, as after the setting's
    --clear, and the same NOTE names them."""
    damaged, remaining = _remaining_outputs()
    if not hook_state.set_agy_project(sid, "", "clear"):
        _record_refused("Antigravity")
        return 1
    print(f"OK this Antigravity session: no project now (the simplex_mind brain); {_SESSION_UNCHANGED}")
    _session_ref(hook_state, sid, None)
    if damaged is not None:
        print(f"WARN database/generated.json is damaged ({damaged}); which generated files remain is unknown: "
              "run simplex doctor")
    elif remaining:
        print(_remaining_note(remaining))
    return 0


def _project_clear(project_resolver) -> int:
    """Clears the setting only (ruling R1 of plan step C12a): every generated
    project's files stay for the sessions still using them; a NOTE names them.
    A damaged generation record does not stop it: the setting does not depend
    on the record, and a WARN says the remaining files are unknown."""
    had = project_resolver.get_active_setting()
    # A missing file is not created. An existing one is read first: an unparseable
    # file is refused rather than called branch mode, and a file with no
    # active_project key is left exactly as it is (no rewrite, no reformat).
    try:
        data = _read_config(project_resolver)
    except Exception as e:
        _setting_refused(e)
        return 1
    damaged, remaining = _remaining_outputs()
    if data is not None and "active_project" in data:
        try:
            _setter(project_resolver, None)()
        except _SettingError as e:
            _setting_refused(e)
            return 1
    if not had:
        print("OK no active_project set — already branch mode")
    _switch_tab(project_resolver, "", "no project")
    if damaged is not None:
        print(f"WARN database/generated.json is damaged ({damaged}); the setting was cleared but which "
              "generated files remain is unknown: run simplex doctor")
    elif remaining:
        print(_remaining_note(remaining))
    return 0


def _project_clean(args: list) -> int:
    """Refused while a session of a project it would remove was active in the
    last 24 hours (or hooks.db cannot be read) unless --user-confirmed carries
    the user's words (SIMP-D1-259): REFUSED lines on stdout, exit 1."""
    rest, confirmed, flags = [], None, 0
    i = 0
    while i < len(args):
        if args[i] == "--user-confirmed":
            flags += 1
            value = args[i + 1] if i + 1 < len(args) else None
            confirmed = None if value in ("--all", "--user-confirmed") else value   # a flag is not the words
            i += 2
        else:
            rest.append(args[i])
            i += 1
    everything = "--all" in rest
    names = [a for a in rest if a != "--all"]
    if (rest.count("--all") > 1 or (everything and names) or (not everything and len(names) != 1)
            or any(n.startswith("-") for n in names)
            or (flags and (flags > 1 or confirmed is None or not confirmed.strip()))):
        print(_CLEAN_USAGE, file=sys.stderr)
        return 2
    _ensure_skills_path()
    from project_relay import generator
    try:
        removed, warnings = generator.clean(None if everything else names[0], all=everything,
                                            confirmed=confirmed)
    except generator.InUseError as e:
        for line in e.lines:
            print(line)
        print("To leave a project, simplex project use --clear (or simplex project use <name>) is enough: "
              "generated files stay for the sessions using them")
        print("Clean only right before a git checkout of a brain branch, and only on the user's word: "
              f"simplex project clean {'--all' if everything else names[0]} "
              "--user-confirmed \"<the user's words>\"")
        return 1
    except Exception as e:
        _generator_refused(e)
        return 1
    for line in warnings:
        print(line)
    suffix = f' (user confirmed: "{confirmed}")' if confirmed else ""
    for name in removed:
        print(f"OK removed the generated files of {name}{suffix}")
    if not removed:
        print("OK nothing generated" if everything else f"OK {names[0]} has nothing generated")
    return 0


def _project_list() -> int:
    _ensure_skills_path()
    import project_resolver
    setting = project_resolver.get_active_setting()
    # Two labelled lines (SIMP-D2-213): the machine setting and this tab's own project can
    # differ since a tab keeps its project across /clear (SIMP-D2-211).
    if not setting:
        print("active_project: none (branch mode) - the setting: a new session starts on it")
    elif project_resolver.is_valid_project_name(setting):
        print(f"active_project: {setting} - the setting: a new session starts on it")
    else:
        print(f"active_project: {setting} (ignored: not a registered project or not a slug)")
    active = project_resolver.get_active_project()
    active_name = active["name"] if active else None
    print(f"* = this tab's project: {active_name or 'none'}")
    for proj in project_resolver.get_all_projects():
        marker = "*" if proj["name"] == active_name else " "
        commits = ", commits its databases" if project_resolver.commits_db(proj["name"]) else ""
        print(f"{marker} {proj['name']}  (branch {proj.get('branch') or '-'}, "
              f"prefix {proj['ticket_prefix']}{commits})")
    return 0


_PREFIX_RE = re.compile(r"[A-Z]{3,5}")            # whole prefix (fullmatch)
_PROJECTS_KEY_RE = re.compile(r"projects:(?P<rest>[^\r\n]*)")
_ADD_COMMIT_MESSAGE = "docs: simplex_mind project files"
_DEFAULT_REF_FILE = "AGENTS.md.ref"
_LEGACY_REF_FILE = "CLAUDE.md.ref"
_REF_TEMPLATE = """\
# {name}: project reference

Facts every agent needs about this project. simplex_mind reads this file at session start when the project is
active (`simplex project use {name}`).

Keep this file lean: under 46,080 bytes and 800 lines (Antigravity single-read cap; target <= 20-30 KB).
Move large file trees, inventories, and component maps into `docs/code-map.md` and link them here.

## Project
- Path: {path}
- Ticket prefix: {prefix}
- What it is:
- Tech stack:

## Code map
- Detailed file/component inventory: `docs/code-map.md` (create when this file approaches 20-30 KB).

## Git
- Working branch: {branch}
- Pushing: the user's

## Testing
- How a change is checked:

## Claude Code only: subagent delegation
Code in this repo goes to simplex_mind's `project-implementer-<size>` agent and its review to
`code-reviewer-<size>` (size from the ticket: S, M or L; S has no review), unless this project's `simplex.yaml`
declares its own roles.
"""
_SYSTEMS_TEMPLATE = """\
# Systems: {name}

The session digest reads this file when {name} is the active project (`simplex project use {name}`).
"""


def _git(folder, *args):
    """`git -C <folder> <args>` as a CompletedProcess, or None when git cannot run."""
    try:
        return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=10)
    except Exception:
        return None


def _yaml_scalar(value: str, yaml_mod, key: bool = False) -> str:
    """value as written into projects.yaml: plain when YAML reads it back as the
    same string, else single-quoted. Without PyYAML (the resolver's own parser,
    which reads values plain) it is always plain."""
    if yaml_mod is None:
        return value
    probe = f"{value}: x" if key else f"k: {value}"
    try:
        if yaml_mod.safe_load(probe) == ({value: "x"} if key else {"k": value}):
            return value
    except Exception:
        pass
    return "'" + value.replace("'", "''") + "'"


def _with_entry(text: str, entry_lines: list) -> str:
    """projects.yaml's text with entry_lines appended at the end of its
    `projects:` block, every other byte kept. A `projects: {}` (as bootstrap
    writes it) becomes `projects:`; no `projects:` key appends one at the end.
    Raises ValueError for any other value on the `projects:` line."""
    nl = "\r\n" if "\r\n" in text else "\n"
    entry = "".join(line + nl for line in entry_lines)
    lines = text.splitlines(keepends=True)
    at = next((i for i, line in enumerate(lines) if _PROJECTS_KEY_RE.match(line)), None)
    if at is None:
        sep = "" if not text or text.endswith(("\n", "\r")) else nl
        return text + sep + "projects:" + nl + entry
    line = lines[at]
    body = line.rstrip("\r\n")
    ending = line[len(body):] or nl
    value, hash_, comment = _PROJECTS_KEY_RE.match(body).group("rest").partition("#")
    if value.strip() == "{}":
        lines[at] = "projects:" + (" #" + comment if hash_ else "") + ending
    elif value.strip():
        raise ValueError(f"its projects: line holds '{value.strip()}'; add the entry by hand")
    elif not line.endswith(("\n", "\r")):
        lines[at] = line + nl
    # The block runs to the next top-level key; blank lines and column-0
    # comments inside it do not end it. The entry goes after its last indented line.
    last = at
    for j in range(at + 1, len(lines)):
        stripped = lines[j].strip()
        if lines[j][:1] in (" ", "\t") and stripped:
            last = j
        elif stripped and not stripped.startswith("#"):
            break
    if not lines[last].endswith(("\n", "\r")):
        lines[last] += nl
    lines.insert(last + 1, entry)
    return "".join(lines)


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _read_back(project_resolver, name, target, prefix, ref, names_before) -> str:
    """'' when projects.yaml, read again by the resolver, registers `name` as
    written and still every project it registered before; else what is wrong."""
    try:
        projects = project_resolver.load_projects(refresh=True)
    except Exception as e:
        return f"unparseable: {type(e).__name__}: {e}"
    lost = sorted(names_before - set(projects))
    if lost:
        return f"{', '.join(lost)} no longer read"
    cfg = project_resolver.get_project(name)
    if not cfg or name not in projects:
        return f"{name} not found"
    if Path(cfg["path"]).expanduser().resolve() != target:
        return f"path reads as {cfg['path']}"
    if cfg.get("ticket_prefix") != prefix or cfg.get("ref_file") != ref or cfg.get("branch"):
        return "its keys read differently"
    return ""


def _add_refusals(project_resolver, name, given_path, prefix, ref) -> list:
    """Every reason `simplex project add` cannot go ahead, as ERROR texts."""
    errors = []
    if name == "simplex_mind":
        errors.append("simplex_mind is the brain, not a project")
    elif not project_resolver._PROJECT_NAME_RE.fullmatch(name):
        errors.append(f"project name '{name}' must be a slug (letters, digits, . _ -, "
                      "starting with a letter or digit)")
    if not _PREFIX_RE.fullmatch(prefix):
        errors.append(f"ticket prefix '{prefix}' must be 3 to 5 uppercase letters A-Z")
    if not ref or "/" in ref or "\\" in ref or ".." in ref or ref == ".":
        errors.append(f"--ref-file '{ref}' must be a plain file name (no /, no ..)")
    elif ref.lower() == "simplex-systems.md":      # any case: macOS and Windows folders ignore it
        errors.append(f"--ref-file '{ref}' would make the ref file and the systems file one file")
    folder = Path(given_path).expanduser()
    if not folder.is_dir():
        errors.append(f"--path {given_path} is not an existing directory")
    try:
        project_resolver.load_projects(refresh=True)
        known = project_resolver.get_all_projects()
    except Exception as e:
        return errors + [f"projects.yaml cannot be read ({type(e).__name__}: {e})"]
    target = folder.resolve()
    for proj in known:
        if proj["name"] == name and name != "simplex_mind":
            errors.append(f"project '{name}' is already registered in projects.yaml")
        elif proj["name"].lower() == name.lower() and name != "simplex_mind":
            errors.append(f"project '{name}' differs only in letter case from the registered "
                          f"'{proj['name']}'")
        if str(proj.get("ticket_prefix") or "").upper() == prefix.upper():
            errors.append(f"ticket prefix {prefix} is already used by {proj['name']} "
                          f"({proj['ticket_prefix']})")
        if proj.get("path") not in (None, "", "."):
            if Path(proj["path"]).expanduser().resolve() == target:
                errors.append(f"path {given_path} is already registered as {proj['name']}")
    return errors


def _project_add(args: list) -> int:
    import argparse
    parser = argparse.ArgumentParser(
        prog="simplex project add", usage=_ADD_USAGE,
        description="Register a project with no brain branch (project layer) in projects.yaml, and create "
                    "its ref file, simplex-systems.md and database/tickets.db in its folder when missing.")
    parser.add_argument("name", help="the project's name, a slug")
    parser.add_argument("--path", required=True, help="the project's folder (an existing directory)")
    parser.add_argument("--prefix", required=True, help="its ticket prefix, 3 to 5 uppercase letters")
    parser.add_argument(
        "--ref-file", default=None,
        help=f"its ref file's name (default {_DEFAULT_REF_FILE}; keeps existing {_LEGACY_REF_FILE})",
    )
    try:
        opts = parser.parse_args(args)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    _ensure_skills_path()
    import project_resolver
    name, given_path, prefix, ref = opts.name, opts.path, opts.prefix, opts.ref_file
    # A ~ path is kept as typed; any other path becomes absolute against the
    # current folder: the resolver reads projects.yaml from the brain folder,
    # where a relative path would name the brain's own files (SIMP-D1-139).
    if not given_path.startswith("~"):
        given_path = os.path.abspath(given_path)
    if ref is None:
        probe_folder = Path(given_path).expanduser()
        if (probe_folder.is_dir()
                and not (probe_folder / _DEFAULT_REF_FILE).exists()
                and (probe_folder / _LEGACY_REF_FILE).exists()):
            ref = _LEGACY_REF_FILE
        else:
            ref = _DEFAULT_REF_FILE
    yaml_path = project_resolver._PROJECTS_YAML
    errors = _add_refusals(project_resolver, name, given_path, prefix, ref)
    before = None
    if not yaml_path.is_file():
        errors.append(f"{yaml_path} is missing: initialize this checkout first (SETUP.md \"Initialize\")")
    else:
        before = yaml_path.read_bytes()
        y = project_resolver.yaml
        entry = [f"  {_yaml_scalar(name, y, key=True)}:",
                 f"    path: {_yaml_scalar(given_path, y)}",
                 f"    ref_file: {_yaml_scalar(ref, y)}",
                 f"    ticket_prefix: {_yaml_scalar(prefix, y)}"]
        try:
            new_text = _with_entry(before.decode("utf-8"), entry)
        except (ValueError, UnicodeDecodeError) as e:
            errors.append(f"projects.yaml cannot take the entry ({e})")
    if errors:
        for text in errors:
            print(f"ERROR {text}", file=sys.stderr)
        return 1

    folder = Path(given_path).expanduser()
    target = folder.resolve()
    names_before = set(project_resolver.load_projects())
    _write_atomic(yaml_path, new_text.encode("utf-8"))
    problem = _read_back(project_resolver, name, target, prefix, ref, names_before)
    if problem:
        _write_atomic(yaml_path, before)
        project_resolver.load_projects(refresh=True)
        print(f"ERROR projects.yaml did not read back as written ({problem}); its previous contents were "
              "put back", file=sys.stderr)
        return 1

    out = [f"OK wrote {yaml_path}: added {name} (path, ref_file, ticket_prefix; no branch)"]
    rev = _git(folder, "rev-parse", "--is-inside-work-tree")
    is_repo = bool(rev and rev.returncode == 0 and rev.stdout.strip() == "true")
    if is_repo:
        shown = _git(folder, "branch", "--show-current")
        branch = (shown.stdout.strip() if shown and shown.returncode == 0 else "") or "detached HEAD"
    else:
        branch = "not a git repo"
    created, wrote = [], []        # created: what to remove if a later step fails
    db = folder / "database" / "tickets.db"
    try:
        for file_name, template in ((ref, _REF_TEMPLATE), ("simplex-systems.md", _SYSTEMS_TEMPLATE)):
            path = folder / file_name
            if path.exists():
                out.append(f"OK kept {path}")
                continue
            path.write_text(template.format(name=name, path=given_path, prefix=prefix, branch=branch),
                            encoding="utf-8", newline="\n")
            created.append(path)
            wrote.append(file_name)
            out.append(f"OK wrote {path}")
        if db.exists():
            out.append(f"OK kept {db}")
        else:
            if not db.parent.exists():
                created.append(db.parent)
            created += [db, db.with_name(db.name + "-wal"), db.with_name(db.name + "-shm")]
            import ticket_db
            ticket_db.get_connection(db_path=db).close()
            out.append(f"OK wrote {db}")
    except Exception as e:
        for path in reversed(created):
            try:
                path.rmdir() if path.is_dir() else path.unlink(missing_ok=True)
            except OSError:
                pass
        _write_atomic(yaml_path, before)
        project_resolver.load_projects(refresh=True)
        print(f"ERROR could not create the project files in {folder} ({type(e).__name__}: {e}); "
              "projects.yaml and this run's files were put back", file=sys.stderr)
        return 1

    if not is_repo:
        out.append(f"WARN {given_path} is not a git repo")
    else:
        ignored = _git(folder, "check-ignore", "-q", "database/tickets.db")
        if not ignored or ignored.returncode != 0:
            out.append(f"WARN {given_path}'s git does not ignore database/tickets.db: add database/ to its "
                       ".gitignore")
        if wrote:
            where = shlex.quote(str(folder))
            out.append(f"git -C {where} add {' '.join(shlex.quote(f) for f in wrote)} && "
                       f"git -C {where} commit -m \"{_ADD_COMMIT_MESSAGE}\"")
    out.append(f"Next: simplex project use {name} (inside a session: ! simplex project use {name}, then /clear; "
               "or start a fresh session after it)")
    for line in out:
        print(line)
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
        if sub == "add":
            return _project_add(args[2:])
        if sub == "db":
            return _dispatch("project_db_git", args[2:], "project db")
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
