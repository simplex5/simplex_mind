"""Doctor's Hermes checks (SIMP-L3-002, SIMP-D1-198, SIMP-D1-246, SIMP-D1-319).

doctor.py keeps all existing checks intact and appends check_hermes at the end
of CHECKS. When Hermes is not wired in $HERMES_HOME, check_hermes returns a
single OK line ("not wired (optional)"). When any brain Hermes wiring exists
(or HERMES_HOME / config.yaml is invalid or unparseable), check_hermes returns
five lines: "hermes hooks", "hermes relay", "hermes settings", "hermes plugin",
and "hermes widget". Nothing here imports doctor: it reads doctor's names
through the module passed in (doctor runs as __main__, as `doctor` and as a
package member).

The hooks check compares the config's hooks: block with wiring.HOOKS by adapter
name (SIMP-D1-250): an entry whose command names a file in a hermes_bridge/
folder is the brain's. OK when every HOOKS entry is there with its matcher,
timeout and fail_closed (each read as Hermes reads it, agent/shell_hooks.py)
and its command runs this checkout's adapter with an interpreter that exists.
FAIL naming each brain entry whose adapter is not in this checkout or not in
the list for its event, each one listed twice, each HOOKS entry missing or
with another matcher (a half-wired block), a fail_closed entry that does not
fail closed (a guard Hermes kills, cannot start or that exits non-zero would
let the call through), and each command whose script or interpreter path is
not absolute (Hermes starts hooks with no cwd, in its own folder), whose
interpreter is not there, whose script is not there (the interpreter exits 2,
which Hermes reads on pre_tool_call as a block of every call the entry
matches), or whose script is another checkout's; one line per entry, the ones
that block first. WARN naming each other timeout or fail_closed with both
values, and when there is no brain entry at all. The order is not compared.
The relay check reads the project_relay_adapter.py entries the same way, by
presence, matcher and command: OK, FAIL naming each problem, WARN when none is
there. The settings line ("hermes settings"):
wiring.SETTINGS read as Hermes reads each key (plugins.disabled wins over
plugins.enabled, which counts only as a list); FAIL when the simplex plugin is
disabled, WARN naming each other key that is missing or holds another value.
All read Hermes's home through
hermes_home.hermes_home_status(); a HERMES_HOME that cannot be expanded or is
relative makes the line at least a WARN that says so.
The plugin line ("hermes plugin"): $HERMES_HOME/plugins/simplex resolves to
this checkout's hermes_bridge/delegation/ (OK), is missing or a copy (WARN),
or points elsewhere, to nothing or at another folder (FAIL).
The widget line ("hermes widget"): each wiring.WIDGETS file under
$HERMES_HOME/tui-widgets/ resolves to this checkout's hermes_bridge/tui_widgets/
(OK), is missing or a matching copy (WARN), or points elsewhere, to nothing, or
holds different content (FAIL).
The setup remedy names the venv interpreter that exists (the main checkout's
in a worktree, which has none) and scripts/hermes_setup.py --apply, both
absolute. An unparseable config is named by its path and line only: the
parser's message quotes the line, which may hold a key.
"""
import filecmp
import os
import re
import shlex
import shutil
import stat
import subprocess
from pathlib import Path

from . import wiring
from .hermes_home import hermes_home_status

ADAPTER_FOLDER = Path(__file__).resolve().parent    # the adapters of this checkout
REPO_ROOT = ADAPTER_FOLDER.parents[3]               # this checkout (the setup remedy's script)
_ADAPTER_RE = re.compile(r"hermes_bridge[\\/]+([^\\/\s\"']+\.py)")
_NOT_EVENTS = ("output_spill", "outbound")          # hooks: sub-sections Hermes reserves (agent/shell_hooks.py)
HERMES_DEFAULT_TIMEOUT, HERMES_MAX_TIMEOUT = 60, 300   # agent/shell_hooks.py DEFAULT_/MAX_TIMEOUT_SECONDS
RELAY_ADAPTER = "project_relay_adapter.py"
_TOOL_EVENTS = ("pre_tool_call", "post_tool_call")   # the events a matcher counts on (agent/shell_hooks.py)
_MISSING = object()


def _hermes_config_status() -> tuple:
    """(Hermes's config.yaml, why HERMES_HOME was not followed or "")."""
    home, problem = hermes_home_status()
    return home / "config.yaml", problem


def _hermes_config_path() -> Path:
    """Hermes's config.yaml, in the home hermes_home finds (the path both lines read)."""
    return _hermes_config_status()[0]


def command_line(words, windows=None) -> str:
    """Words as Hermes's split_command_line reads them back: shlex on POSIX; on
    Windows a word with a space or a quote character in double quotes (one
    layer of them is stripped). The hook commands and the remedy lines use it."""
    windows = (os.name == "nt") if windows is None else windows
    words = [str(w) for w in words]
    if not windows:
        return shlex.join(words)
    return " ".join(f'"{w}"' if not w or any(c in w for c in " \t'\"") else w for w in words)


def setup_python(repo: Path = None):
    """The venv interpreter that runs the setup for the checkout at `repo`: its
    own venv's, else the main checkout's (a worktree has none), else its own
    path as the one to make (scripts/bootstrap.sh)."""
    from . import bridge                           # bridge._venv_py_path: the OS-aware venv path
    repo = REPO_ROOT if repo is None else Path(repo)
    main = main_checkout(repo)
    for root in [repo] + ([main] if main is not None else []):
        if bridge._venv_py_path(Path(root)).is_file():
            return bridge._venv_py_path(Path(root))
    return bridge._venv_py_path(repo)


def _setup_remedy() -> str:
    """The setup command, with absolute paths: the interpreter that exists and this checkout's script."""
    return command_line([setup_python(), REPO_ROOT / "scripts" / "hermes_setup.py"]) + " --apply"


def _label(adapter: str) -> str:
    """session_digest_adapter.py -> session-digest."""
    return adapter.removesuffix(".py").removesuffix("_adapter").replace("_", "-")


def _matcher(event: str, value):
    """A matcher as Hermes keeps it: a non-empty stripped string on a tool event, else None."""
    if event not in _TOOL_EVENTS or not isinstance(value, str):
        return None
    return value.strip() or None


def _argv(command: str) -> list:
    """A hook command as Hermes splits it (agent/shell_hooks.py _spawn: ~ expanded,
    then split_command_line: shlex on POSIX, posix=False with one quote layer
    stripped on Windows). Raises ValueError on unbalanced quotes."""
    line = os.path.expanduser(command)
    if os.name != "nt":
        return shlex.split(line)
    out = []
    for tok in shlex.split(line, posix=False):
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ("'", '"'):
            tok = tok[1:-1]
        out.append(tok)
    return out


def _runnable(program: str) -> bool:
    """The interpreter exists: a path that is a file, or a bare name on PATH."""
    if "/" in program or "\\" in program:
        return Path(program).is_file()
    return shutil.which(program) is not None


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


_NOT_ABSOLUTE = "is not absolute (Hermes starts hooks in its own working folder)"


def command_detail(event: str, adapter: str, entry: dict, adapter_folder: Path = ADAPTER_FOLDER) -> str:
    """Why the entry's command does not run this checkout's adapter, without the
    entry's name ("runs ..." or ": ..." follows the name), or "". Hermes starts a
    hook with no cwd, so a relative script or interpreter path is read in
    Hermes's own folder, whatever doctor finds from here."""
    try:
        argv = _argv(str(entry.get("command") or ""))
    except ValueError as e:
        return f": command cannot be split ({e})"
    tokens = [i for i, tok in enumerate(argv) if (m := _ADAPTER_RE.search(tok)) and m.group(1) == adapter]
    if not tokens:
        return ": no script path in its command"
    script = argv[tokens[0]]
    interpreter = argv[0] if tokens[0] > 0 else ""
    matcher = _matcher(event, entry.get("matcher"))
    scope = "every tool call" if matcher is None else f"every {matcher!r} call"
    cannot_start = "so Hermes cannot start it and " + (
        f"blocks {scope} (fail_closed)" if _fail_closed(event, entry) else "skips it without a word")
    if interpreter and ("/" in interpreter or "\\" in interpreter) and not Path(interpreter).is_absolute():
        return f": interpreter path {interpreter} {_NOT_ABSOLUTE}"
    if interpreter and not _runnable(interpreter):
        return f": interpreter {interpreter} not found, {cannot_start}"
    if not Path(script).is_absolute():
        return f": script path {script} {_NOT_ABSOLUTE}"
    expected = adapter_folder / adapter
    if not Path(script).is_file():
        if not interpreter:
            return f" runs {script}, which does not exist, {cannot_start}"
        if event == "pre_tool_call":
            return f" runs {script}, which does not exist: the interpreter exits 2, so Hermes blocks {scope}"
        return f" runs {script}, which does not exist: the interpreter exits 2 and the hook does nothing"
    if not _same_file(Path(script), expected):
        return f" runs {script}, not this checkout's {expected}"
    return ""


def command_problem(event: str, adapter: str, entry: dict, adapter_folder: Path = ADAPTER_FOLDER) -> str:
    """The entry's command problem with its name ("<adapter> on <event> ..."), or ""."""
    detail = command_detail(event, adapter, entry, adapter_folder)
    return f"{adapter} on {event}{detail}" if detail else ""


def _timeout(entry: dict) -> int:
    """An entry's timeout as Hermes reads it (_parse_single_entry): an int, the
    default when absent, not a number or below 1, clamped to the maximum."""
    try:
        value = int(entry.get("timeout", HERMES_DEFAULT_TIMEOUT))
    except (TypeError, ValueError):
        return HERMES_DEFAULT_TIMEOUT
    return HERMES_DEFAULT_TIMEOUT if value < 1 else min(value, HERMES_MAX_TIMEOUT)


def _fail_closed(event: str, entry: dict) -> bool:
    """An entry's fail_closed as Hermes reads it: fail_closed, else failClosed;
    a non-boolean is false, and it counts only on pre_tool_call."""
    value = entry.get("fail_closed", entry.get("failClosed", False))
    return value is True and event == "pre_tool_call"


def brain_entries(hooks: dict) -> list:
    """[(event, adapter file name, entry)] for each hooks: entry whose command names
    a file in a hermes_bridge/ folder, in config order. Anything malformed (an
    event that is not a list, an entry that is not a mapping) is not one."""
    found = []
    for event, entries in hooks.items():
        if event in _NOT_EVENTS or not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            match = _ADAPTER_RE.search(str(entry.get("command") or ""))
            if match:
                found.append((str(event), match.group(1), entry))
    return found


def hooks_problems(hooks: dict, adapter_folder: Path = ADAPTER_FOLDER, only: str = "") -> tuple:
    """(number of brain entries, [failure, ...], [warning, ...]) of a hooks: mapping
    against wiring.HOOKS. With `only` (an adapter file name): that adapter's
    entries alone, by presence and matcher."""
    found = [f for f in brain_entries(hooks) if not only or f[1] == only]
    wanted = {(h.event, h.adapter): h for h in wiring.HOOKS}
    fails, warns, seen = [], [], {}
    for event, adapter, entry in found:
        why = []
        if not (adapter_folder / adapter).is_file():
            why.append("no such adapter in this checkout")
        if (event, adapter) not in wanted:
            why.append("not in wiring.py")
        if (event, adapter) in seen:
            why.append("listed twice")
        seen.setdefault((event, adapter), entry)
        detail = command_detail(event, adapter, entry, adapter_folder)
        if why or detail:                       # one line per entry
            fails.append(f"{adapter} on {event}" + (f" ({', '.join(why)})" if why else "") + detail)
    for hook in wiring.HOOKS:
        if only and hook.adapter != only:
            continue
        entry = seen.get((hook.event, hook.adapter))
        name = f"{hook.adapter} on {hook.event}"
        if entry is None:
            fails.append(f"{name} missing")
            continue
        matcher = _matcher(hook.event, entry.get("matcher"))
        if matcher != hook.matcher:
            fails.append(f"{name} has matcher {matcher!r}, wiring.py says {hook.matcher!r}")
        if only:
            continue
        if _timeout(entry) != hook.timeout:
            warns.append(f"{name} has timeout {_timeout(entry)}, wiring.py says {hook.timeout}")
        closed = _fail_closed(hook.event, entry)
        if closed != hook.fail_closed:
            (fails if hook.fail_closed else warns).append(
                f"{name} has fail_closed {closed}, wiring.py says {hook.fail_closed}")
    blocking = [f for f in fails if " blocks every " in f]   # what stops the user's work, first
    return len(found), blocking + [f for f in fails if f not in blocking], warns


def _get(config: dict, key: str):
    """The value at a dotted key path, or _MISSING."""
    value = config
    for part in key.split("."):
        if not isinstance(value, dict) or part not in value:
            return _MISSING
        value = value[part]
    return value


def _same_folder(entry, root: Path) -> bool:
    """A trusted_project_dirs entry names `root`, expanded and resolved as Hermes does."""
    try:
        return Path(os.path.expanduser(os.path.expandvars(str(entry).strip()))).resolve() == root.resolve()
    except (OSError, RuntimeError, ValueError):
        return False


_PLUGIN_NOT_LOADED = "Hermes does not load it"


def settings_problems(config: dict, root: Path) -> tuple:
    """([failure, ...], [warning, ...]): each wiring.SETTINGS key read as Hermes
    reads it. A plugin name in plugins.disabled is a failure (the deny-list wins,
    hermes_cli/plugins_discovery.py gate_manifest); a key missing or not as its
    setting asks is a warning."""
    fails, warns = [], []
    for setting in wiring.settings(root):
        have = _get(config, setting.key)
        plugin = setting.key.startswith("plugins.")
        if setting.merge == "lacks":
            if isinstance(have, list) and setting.value in have:
                fails.append(f"{setting.key} holds {setting.value!r}"
                             + (f": {_PLUGIN_NOT_LOADED}" if plugin else ""))
        elif have is _MISSING:
            warns.append(f"{setting.key} missing")
        elif setting.merge == "contains":
            if not isinstance(have, list) or setting.value not in have:
                warns.append(f"{setting.key} is not a list holding {setting.value!r}"
                             + (f": {_PLUGIN_NOT_LOADED}" if plugin else ""))
        elif setting.merge == "contains_path":
            items = [have] if isinstance(have, str) else have if isinstance(have, list) else []
            if not any(_same_folder(i, Path(setting.value)) for i in items):
                warns.append(f"{setting.key} does not hold {setting.value!r}")
        elif setting.merge == "at_least":
            if isinstance(have, bool) or not isinstance(have, (int, float)) or have < setting.value:
                warns.append(f"{setting.key} is {have!r}, wiring.py asks at least {setting.value!r}")
        elif have != setting.value or type(have) is not type(setting.value):
            warns.append(f"{setting.key} is {have!r}, wiring.py says {setting.value!r}")
    return fails, warns


def _settings_remedy(problems: list) -> str:
    """The setup script; for a plugin problem Hermes's own command after it (it
    asks for consent on screen, hermes_cli/plugins_cmd.py _enable_consent)."""
    plugins = sorted({s.value for s in wiring.SETTINGS if s.key.startswith("plugins.")
                      and any(p.startswith(s.key + " ") for p in problems)})
    own = "; ".join(f"hermes plugins enable {name}" for name in plugins)
    return f"{_setup_remedy()} (or {own})" if own else _setup_remedy()


def hermes_lines(doctor, root: Path, adapter_folder: Path = ADAPTER_FOLDER) -> list:
    """[the "hermes hooks" result, the "hermes settings" result] for Hermes's config.yaml."""
    _result, OK, WARN, FAIL = doctor._result, doctor.OK, doctor.WARN, doctor.FAIL
    cfg, home_problem = _hermes_config_status()
    remedy = _setup_remedy()
    if not cfg.exists() and not is_link(cfg):
        # SIMP-L3-009: no config = hooks not wired on this machine yet (setup
        # state, WARN) — a bare checkout/CI runner must not report DEGRADED.
        hooks = _result("hermes hooks", WARN, f"{cfg} missing — hooks not wired", remedy)
        settings = _result("hermes settings", WARN, f"{cfg} missing — settings not made", remedy)
        return [_with_home(doctor, hooks, home_problem), settings]
    config, error = _read_config(cfg)
    if config is None:
        return [_with_home(doctor, _result("hermes hooks", FAIL, f"config.yaml unparseable ({error})", "fix " + str(cfg)),
                           home_problem),
                _result("hermes settings", WARN, "not checked: config.yaml unparseable", "fix " + str(cfg))]
    hooks = config.get("hooks")
    hooks = {} if hooks is None else hooks
    if not isinstance(hooks, dict):
        line = _result("hermes hooks", FAIL, f"hooks: in {cfg} is not a mapping", remedy)
    else:
        count, fails, warns = hooks_problems(hooks, adapter_folder)
        if not count:
            line = _result("hermes hooks", WARN, f"no brain hook entries in {cfg} — hooks not wired", remedy)
        elif fails or warns:
            line = _result("hermes hooks", FAIL if fails else WARN,
                           f"not as wiring.py lists them: {'; '.join(fails + warns)}", remedy)
        else:
            labels = ", ".join(dict.fromkeys(_label(h.adapter) for h in wiring.HOOKS))
            line = _result("hermes hooks", OK, f"{len(wiring.HOOKS)} entries as wiring.py lists them: {labels} "
                                               "(hermes shell hooks)")
    fails, warns = settings_problems(config, root)
    if fails or warns:
        settings = _result("hermes settings", FAIL if fails else WARN, "; ".join(fails + warns),
                           _settings_remedy(fails + warns))
    else:
        settings = _result("hermes settings", OK, f"{', '.join(s.key for s in wiring.SETTINGS)} as wiring.py "
                                                  "lists them")
    return [_with_home(doctor, line, home_problem), settings]


def _read_config(cfg: Path):
    """(config mapping, None), or (None, where it cannot be read: the path and
    the line, never the parser's message, which quotes the line and so can show
    a key). Raises nothing."""
    try:
        import yaml
        config = yaml.safe_load(cfg.read_text(encoding="utf-8"))
        config = {} if config is None else config
        if not isinstance(config, dict):
            return None, f"{cfg}: not a mapping"
        return config, None
    except Exception as e:
        mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
        return None, f"{cfg}, line {mark.line + 1}" if mark is not None else f"{cfg}: {type(e).__name__}"


def relay_line(doctor, adapter_folder: Path = ADAPTER_FOLDER) -> dict:
    """The "hermes relay" result: wiring.HOOKS's project_relay_adapter.py entries in the
    config's hooks: block, by presence and matcher."""
    _result, OK, WARN, FAIL = doctor._result, doctor.OK, doctor.WARN, doctor.FAIL
    cfg, home_problem = _hermes_config_status()
    remedy = _setup_remedy()
    if not cfg.exists() and not is_link(cfg):
        return _with_home(doctor, _result("hermes relay", WARN, f"{cfg} missing — relay not wired", remedy),
                          home_problem)
    config, error = _read_config(cfg)
    hooks = (config or {}).get("hooks")
    hooks = {} if hooks is None else hooks
    if config is None:
        line = _result("hermes relay", FAIL, f"config.yaml unparseable ({error})", "fix " + str(cfg))
    elif not isinstance(hooks, dict):
        line = _result("hermes relay", FAIL, f"hooks: in {cfg} is not a mapping", remedy)
    else:
        count, fails, _ = hooks_problems(hooks, adapter_folder, only=RELAY_ADAPTER)
        events = [h.event for h in wiring.HOOKS if h.adapter == RELAY_ADAPTER]
        if not count:
            line = _result("hermes relay", WARN, f"no brain hook entries for {RELAY_ADAPTER} in {cfg} — "
                                                 "relay not wired", remedy)
        elif fails:
            line = _result("hermes relay", FAIL, f"not as wiring.py lists them: {'; '.join(fails)}", remedy)
        else:
            line = _result("hermes relay", OK, f"{RELAY_ADAPTER} registered on {', '.join(events)} "
                                               "(hermes shell hooks)")
    return _with_home(doctor, line, home_problem)


# ── checkout / link helpers ───────────────────────────────────────────────────


def main_checkout(repo: Path):
    """The main checkout (the first `git worktree list --porcelain` entry) of the
    repository whose checkout root `repo` is, or None when `repo` is not a
    checkout root, git is missing or slow. Never raises."""
    try:
        def git(*args):
            return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=10)
        top = git("rev-parse", "--show-toplevel")
        if top.returncode != 0 or not _same_file(Path(top.stdout.strip()), Path(repo)):
            return None
        listed = git("worktree", "list", "--porcelain")
        for line in listed.stdout.splitlines() if listed.returncode == 0 else ():
            if line.startswith("worktree "):
                return Path(line[len("worktree "):])
    except Exception:
        pass
    return None


# A directory junction's reparse tag (Windows): os.path.isjunction tells one only from Python 3.12.
JUNCTION_TAG = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003)


def is_link(path: Path) -> bool:
    """A symlink, or a directory junction on Windows: os.path.isjunction where
    Python has it (3.12), else the junction's reparse tag (SIMP-D2-236). False
    for a missing path."""
    try:
        if path.is_symlink():
            return True
        isjunction = getattr(os.path, "isjunction", None)
        if isjunction is not None:
            return bool(isjunction(path))
        return getattr(os.lstat(path), "st_reparse_tag", 0) == JUNCTION_TAG
    except OSError:
        return False


def link_target(path: Path):
    """Where the link at `path` points, made absolute against its folder, or None."""
    try:
        raw = os.readlink(path)
    except (OSError, ValueError):
        return None
    if raw.startswith("\\\\?\\"):           # Windows long-path prefix on a junction or symlink
        raw = raw[4:]
    target = Path(raw)
    return target if target.is_absolute() else path.parent / target


def same_tree(a: Path, b: Path) -> bool:
    """Two folders with the same files (names and contents), __pycache__ left out."""
    cmp = filecmp.dircmp(a, b, ignore=["__pycache__"])
    if cmp.left_only or cmp.right_only or cmp.funny_files:
        return False
    if filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)[1:] != ([], []):
        return False
    return all(same_tree(Path(a) / d, Path(b) / d) for d in cmp.common_dirs)


def plugin_line(doctor, adapter_folder: Path = ADAPTER_FOLDER) -> dict:
    """The "hermes plugin" result: $HERMES_HOME/plugins/simplex resolves to this
    checkout's hermes_bridge/delegation/ (OK); missing (WARN, the setup remedy);
    a copy of it, made where no link could be (WARN: stale after a change); a
    link elsewhere or to nothing, or another folder (FAIL: Hermes loads another
    plugin under the name, or none)."""
    _result, OK, WARN, FAIL = doctor._result, doctor.OK, doctor.WARN, doctor.FAIL
    home, home_problem = hermes_home_status()
    link, target = home / "plugins" / wiring.PLUGIN_NAME, adapter_folder / "delegation"
    remedy = _setup_remedy()
    if is_link(link):
        if not link.exists():
            line = _result("hermes plugin", FAIL, f"{link} links to {link_target(link)}, which does not exist",
                           f"{remedy} --force")
        elif _same_file(link, target):
            line = _result("hermes plugin", OK, f"{link} -> {target}")
        else:
            line = _result("hermes plugin", FAIL, f"{link} links to {link_target(link)}, not {target}",
                           f"{remedy} --force")
    elif not link.exists():
        line = _result("hermes plugin", WARN, f"{link} missing — the simplex delegation plugin is not installed",
                       remedy)
    elif link.is_dir() and target.is_dir() and same_tree(link, target):
        line = _result("hermes plugin", WARN, f"{link} is a copy of {target}, not a link: a change to the plugin "
                                              "reaches Hermes only when the setup runs again", remedy)
    else:
        line = _result("hermes plugin", FAIL, f"{link} is not this checkout's plugin ({target})",
                       f"{remedy} --force (moves it aside)")
    return _with_home(doctor, line, home_problem)


def _same_text(a: Path, b: Path) -> bool:
    try:
        return filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


def widget_line(doctor, adapter_folder: Path = ADAPTER_FOLDER) -> dict:
    """The "hermes widget" result: each wiring.WIDGETS file under $HERMES_HOME/tui-widgets/
    links to this checkout's hermes_bridge/tui_widgets/<name> (OK); missing or a copy with
    matching text (WARN); broken link, link elsewhere, or other file/folder (FAIL)."""
    _result, OK, WARN, FAIL = doctor._result, doctor.OK, doctor.WARN, doctor.FAIL
    home, home_problem = hermes_home_status()
    remedy = _setup_remedy()
    fails, warns, oks = [], [], []
    force_remedy = f"{remedy} --force"
    aside_remedy = f"{remedy} --force (moves it aside)"
    chosen_remedy = remedy
    for name in wiring.WIDGETS:
        link = home / wiring.WIDGET_HOME / name
        target = adapter_folder / "tui_widgets" / name
        if is_link(link):
            if not link.exists():
                fails.append(f"{link} links to {link_target(link)}, which does not exist")
                chosen_remedy = force_remedy
            elif _same_file(link, target):
                oks.append(f"{link} -> {target}")
            else:
                fails.append(f"{link} links to {link_target(link)}, not {target}")
                chosen_remedy = force_remedy
        elif not link.exists():
            warns.append(f"{link} missing — the simplex TUI widget is not installed")
        elif link.is_file() and target.is_file() and _same_text(link, target):
            warns.append(f"{link} is a copy of {target}, not a link: a change to the widget "
                         "reaches Hermes only when the setup runs again")
        else:
            fails.append(f"{link} is not this checkout's widget ({target})")
            chosen_remedy = aside_remedy
    if fails:
        line = _result("hermes widget", FAIL, "; ".join(fails + warns), chosen_remedy)
    elif warns:
        line = _result("hermes widget", WARN, "; ".join(warns), remedy)
    else:
        line = _result("hermes widget", OK, "; ".join(oks) if oks else "no widgets configured")
    return _with_home(doctor, line, home_problem)


def _has_hermes_wiring() -> bool:
    """True when any brain Hermes wiring exists in $HERMES_HOME, or HERMES_HOME /
    config.yaml is invalid or unparseable."""
    home, home_problem = hermes_home_status()
    if home_problem:
        return True
    plugin = home / "plugins" / wiring.PLUGIN_NAME
    if is_link(plugin) or plugin.exists():
        return True
    for name in wiring.WIDGETS:
        widget = home / wiring.WIDGET_HOME / name
        if is_link(widget) or widget.exists():
            return True
    cfg = home / "config.yaml"
    if is_link(cfg) or cfg.exists():
        config, _ = _read_config(cfg)
        if config is None:
            return True
        hooks = config.get("hooks")
        hooks = {} if hooks is None else hooks
        if not isinstance(hooks, dict):
            return True
        if brain_entries(hooks):
            return True
        for event, entries in hooks.items():
            if event not in _NOT_EVENTS and isinstance(entries, list):
                if any(isinstance(e, dict) and "hermes_bridge" in str(e.get("command") or "") for e in entries):
                    return True
    return False


def check_hermes(doctor, root: Path, adapter_folder: Path = ADAPTER_FOLDER) -> list:
    """Optional Hermes CLI check: OK ("not wired (optional)") when no brain
    Hermes wiring is present, else hermes hooks, hermes relay, hermes settings,
    hermes plugin, and hermes widget."""
    if not _has_hermes_wiring():
        return [doctor._result("hermes", doctor.OK, "not wired (optional)")]
    hooks_line, settings_line = hermes_lines(doctor, root, adapter_folder)
    return [
        hooks_line,
        relay_line(doctor, adapter_folder),
        settings_line,
        plugin_line(doctor, adapter_folder),
        widget_line(doctor, adapter_folder),
    ]


def _with_home(doctor, result: dict, home_problem: str) -> dict:
    """`result` with a HERMES_HOME problem in front of its detail, at least a WARN."""
    if not home_problem:
        return result
    level = doctor.WARN if result["level"] == doctor.OK else result["level"]
    remedy = "set HERMES_HOME to an absolute folder, or unset it"
    return doctor._result(result["name"], level, f"{home_problem}; {result['detail']}",
                          f"{remedy}; then {result['remedy']}" if result["remedy"] else remedy)
