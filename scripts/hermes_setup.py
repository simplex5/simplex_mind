"""
Wire the brain into Hermes in one command (SIMP-D1-250, SIMP-D1-319).

What hermes_bridge/wiring.py lists, made true on this computer:
- Hermes's config.yaml: the hooks: block (every brain entry, one whose command
  names hermes_bridge, replaced by wiring.HOOKS in its order; each event's own
  entries of the user's stay first, in their order) and wiring.SETTINGS, each by
  its merge rule (a list gains the item and keeps the user's; `simplex` is taken
  out of plugins.disabled). Only the keys it owns are changed or printed.
- the delegation plugin: $HERMES_HOME/plugins/simplex links to this checkout's
  hermes_bridge/delegation/ (a symlink; a directory junction on Windows; a copy,
  said so, where neither can be made).
- the TUI statusline widget (SIMP-D1-305): each wiring.WIDGETS file links from
  $HERMES_HOME/tui-widgets/ to this checkout's hermes_bridge/tui_widgets/ (a
  copy, said so, where no file link can be made). A file there with the same
  text becomes the link; one with other text is left as it is, and --force
  moves it to <home>/simplex-backups/ first.

Hook commands are absolute (Hermes splits them without a shell and starts them
with no cwd): the venv Python of --repo (falling back to the main checkout's
venv if --repo is a linked worktree without its own venv), and --repo's adapter,
quoted as Hermes's split_command_line reads them.

The config is written through `hermes config set` / `hermes config unset` when
the hermes command is on PATH (they keep comments, key order and quoting), else
with PyYAML (comments are not kept; the backup keeps them). Before any write the
file is copied to <home>/simplex-backups/config.yaml.<UTC yyyymmddThhmmssZ> (not
beside it: Hermes moves config.yaml.bak.* away), and any failure half-way puts
the whole file back from it. --apply makes the links first and writes the config
last, so no hook points at missing plugin/widget links; --remove writes the
config first and takes the links out after, so a config put back keeps them. A
planned step that cannot be made safely is an ERROR, and then nothing is changed.

Usage (brain venv):
    venv/bin/python scripts/hermes_setup.py              # dry run: every change it would make
    venv/bin/python scripts/hermes_setup.py --apply      # make them (backup first)
    venv/bin/python scripts/hermes_setup.py --remove     # take the brain's part back out (backup first)
Options: --repo <checkout> (default this one), --hermes-home <folder> (default
Hermes's own), --force (replace a plugin or widget link/file that points
elsewhere or differs; a plugin folder or widget file is moved aside, never
deleted). Exit 0 on success or a dry run, 1 on any ERROR.
"""

import argparse
import copy
import filecmp
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src" / "utils" / "agent_skills"))
from hermes_bridge import bridge, doctor_checks, wiring  # noqa: E402
from hermes_bridge.hermes_home import hermes_home_status  # noqa: E402

UNSET = object()          # a key the change takes out
_NOT_EVENTS = doctor_checks._NOT_EVENTS
HERMES_TIMEOUT_S = 120    # one `hermes config set`; the first run on a new data root prepares its runtime


class SetupError(Exception):
    pass


class Plan:
    """What a run would do: lines to print, errors that stop it, and the actions."""

    def __init__(self):
        self.lines = []       # (changes: bool, where, what)
        self.warns = []
        self.errors = []
        self.actions = []     # callables, run in order by --apply / --remove

    def change(self, where, what, action=None):
        self.lines.append((True, where, what))
        if action is not None:
            self.actions.append(action)

    def ok(self, where, what):
        self.lines.append((False, where, what))


# ── hook commands ────────────────────────────────────────────────────────────

def venv_python(root, windows=None):
    """The venv interpreter under `root` (bridge._venv_py_path on this OS; a
    Windows path when `windows` asks for one on another OS)."""
    if windows is None or windows == (os.name == "nt"):
        return bridge._venv_py_path(Path(root))
    if windows:
        return PureWindowsPath(str(root)) / "venv" / "Scripts" / "python.exe"
    return Path(str(root)) / "venv" / "bin" / "python"


def hook_command(interpreter, script, windows=None) -> str:
    """`interpreter script` as Hermes splits it back into those two words: shlex
    on POSIX; on Windows a word with a space or a quote character is put in
    double quotes (split_command_line strips one layer of them)."""
    return doctor_checks.command_line([interpreter, script], windows)


def commands(repo: Path, python) -> dict:
    """{adapter file name: command line} for every wiring.HOOKS adapter."""
    return {h.adapter: hook_command(python, wiring.adapter_path(repo, h.adapter)) for h in wiring.HOOKS}


def is_brain_entry(entry) -> bool:
    """A hook entry whose command names hermes_bridge (everything doctor counts, and stale ones)."""
    return isinstance(entry, dict) and "hermes_bridge" in str(entry.get("command") or "")


# ── the config ───────────────────────────────────────────────────────────────

def read_config(cfg: Path) -> dict:
    """The config mapping; SetupError naming only the place of a parse error
    (PyYAML's own message quotes the line, which may hold a key)."""
    try:
        text = cfg.read_text(encoding="utf-8-sig")
    except OSError as e:
        raise SetupError(f"{cfg} cannot be read ({type(e).__name__})")
    try:
        config = yaml.safe_load(text)
    except yaml.YAMLError as e:   # the path and the line only: the parser's words quote the file (a tag, an alias)
        mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
        where = f" at line {mark.line + 1}" if mark is not None else ""
        raise SetupError(f"{cfg} is not valid YAML{where}; nothing is changed")
    config = {} if config is None else config
    if not isinstance(config, dict):
        raise SetupError(f"{cfg} does not hold a mapping; nothing is changed")
    return config


def _get(config: dict, key: str):
    return doctor_checks._get(config, key)


def _parent(config: dict, key: str, create: bool):
    """The mapping that holds the last part of `key` (made when `create`), or
    None when a part is missing; SetupError when a part is not a mapping."""
    node = config
    parts = key.split(".")
    for i, part in enumerate(parts[:-1]):
        if part not in node or node[part] is None:
            if not create:
                return None
            node[part] = {}
        node = node[part]
        if not isinstance(node, dict):
            raise SetupError(f"{'.'.join(parts[:i + 1])} is not a mapping, so {key} cannot be set; fix it by hand")
    return node


def _put(config: dict, key: str, value):
    _parent(config, key, create=True)[key.rsplit(".", 1)[-1]] = value


def _drop(config: dict, key: str):
    """Take `key` out, and each mapping above it that this leaves empty."""
    parts = key.split(".")
    for depth in range(len(parts), 0, -1):
        node = _parent(config, ".".join(parts[:depth]), create=False)
        if node is None:
            return
        last = parts[depth - 1]
        if depth < len(parts) and node.get(last) != {}:
            return
        node.pop(last, None)


def _take_from_list(config: dict, key: str, keep: list):
    """`key` set to `keep`, or taken out (with the mappings it empties) when nothing is kept."""
    if keep:
        _put(config, key, keep)
    else:
        _drop(config, key)


def planned_hooks(hooks: dict, cmds: dict, remove: bool) -> dict:
    """The hooks: mapping with every brain entry taken out and, unless `remove`,
    wiring.HOOKS put in: under each event the user's own entries first, then the
    brain's in wiring's order. An event its brain entries leave empty is taken
    out; the output_spill and outbound sub-sections are kept as they are."""
    brain = {}
    if not remove:
        for hook in wiring.HOOKS:
            brain.setdefault(hook.event, []).append(wiring.hook_entry(hook, cmds[hook.adapter]))
    out = {}
    for event, entries in hooks.items():
        if event in _NOT_EVENTS:
            out[event] = entries
            continue
        if entries is None:
            entries = []
        if not isinstance(entries, list):
            raise SetupError(f"hooks.{event} is not a list; fix it by hand")
        own = [e for e in entries if not is_brain_entry(e)]
        mine = brain.pop(event, [])
        if own or mine or not entries:
            out[event] = own + mine
    out.update(brain)
    return out


def _block_text(hooks: dict) -> list:
    """The brain's entries of a hooks: mapping in full, the user's by number only."""
    text = []
    for event, entries in hooks.items():
        if event in _NOT_EVENTS or not isinstance(entries, list):
            continue
        mine = [e for e in entries if is_brain_entry(e)]
        if not mine:
            continue
        own = len(entries) - len(mine)
        text.append(f"      {event}:" + (f"  ({own} entr{'y' if own == 1 else 'ies'} of your own first)"
                                            if own else ""))
        dumped = yaml.safe_dump(mine, sort_keys=False, default_flow_style=False, width=1000)
        text.extend("        " + line for line in dumped.splitlines())
    return text


def _same_folder(item, root: Path) -> bool:
    return doctor_checks._same_folder(item, root)


def plan_settings(config: dict, repo: Path, plan: Plan, remove: bool):
    """Edit `config` (a copy) by each wiring.SETTINGS merge rule; one plan line per key it changes."""
    where = "config.yaml"
    if remove:
        enabled = _get(config, "plugins.enabled")
        if isinstance(enabled, list) and wiring.PLUGIN_NAME in enabled:
            _take_from_list(config, "plugins.enabled", [p for p in enabled if p != wiring.PLUGIN_NAME])
            plan.change(where, f"plugins.enabled: take out {wiring.PLUGIN_NAME!r}")
        trusted = _get(config, "skills.trusted_project_dirs")
        if isinstance(trusted, str) and _same_folder(trusted, repo):
            _drop(config, "skills.trusted_project_dirs")
            plan.change(where, f"skills.trusted_project_dirs: take out {repo}")
        elif isinstance(trusted, list) and any(_same_folder(t, repo) for t in trusted):
            _take_from_list(config, "skills.trusted_project_dirs",
                            [t for t in trusted if not _same_folder(t, repo)])
            plan.change(where, f"skills.trusted_project_dirs: take out {repo}")
        if _get(config, "delegation.backend") == wiring.PLUGIN_NAME:
            _drop(config, "delegation.backend")
            plan.change(where, f"delegation.backend: take out {wiring.PLUGIN_NAME!r} (Hermes's own default again)")
        plan.ok(where, "hooks_auto_accept, skills.project_discovery, context_file_max_chars and "
                       "hooks.output_spill.max_chars are left as they are")
        return
    for setting in wiring.settings(repo):
        key, value, merge = setting
        have = _get(config, key)
        missing = have is doctor_checks._MISSING
        if merge == "lacks":
            if isinstance(have, list) and value in have:
                _put(config, key, [p for p in have if p != value])
                plan.change(where, f"{key}: take out {value!r}")
                plan.warns.append(f"{value!r} was in {key}, so Hermes did not load the plugin; it is taken out")
            continue
        _parent(config, key, create=False)          # a part that is not a mapping stops the run here
        if merge == "contains":
            if missing:
                _put(config, key, [value])
            elif not isinstance(have, list):
                raise SetupError(f"{key} is not a list (Hermes enables nothing from it); make it a list by hand")
            elif value in have:
                continue
            else:
                _put(config, key, have + [value])
            plan.change(where, f"{key}: add {value!r}")
        elif merge == "contains_path":
            if missing or have is None:
                _put(config, key, [value])
            elif isinstance(have, str):
                if _same_folder(have, Path(value)):
                    continue
                _put(config, key, [have, value])
            elif isinstance(have, list):
                if any(_same_folder(i, Path(value)) for i in have):
                    continue
                _put(config, key, have + [value])
            else:
                raise SetupError(f"{key} is neither a list nor a folder name; fix it by hand")
            plan.change(where, f"{key}: add {value}")
        elif merge == "at_least":
            number = not isinstance(have, bool) and isinstance(have, (int, float))
            if number and have >= value:
                continue
            _put(config, key, value)
            plan.change(where, f"{key}: {'set to' if missing else f'{have!r} ->'} {value!r}")
        else:
            if not missing and have == value and type(have) is type(value):
                continue
            if isinstance(have, (dict, list)):
                raise SetupError(f"{key} holds a {type(have).__name__}, not a value; fix it by hand")
            _put(config, key, value)
            plan.change(where, f"{key}: {'set to' if missing else f'{have!r} ->'} {value!r}")


def changed_keys(before: dict, after: dict) -> list:
    """[(dotted key, new value or UNSET)]: each hooks.<event> that differs, and
    every other leaf (a value that is not a mapping) that differs."""
    out = []

    def walk(a, b, prefix):
        for key in list(b) + [k for k in a if k not in b]:
            path = f"{prefix}{key}"
            old, new = a.get(key, UNSET), b.get(key, UNSET)
            if path == "hooks" and isinstance(old, dict) and isinstance(new, dict):
                for event in list(new) + [e for e in old if e not in new]:
                    o, n = old.get(event, UNSET), new.get(event, UNSET)
                    if event in _NOT_EVENTS and isinstance(o, dict) and isinstance(n, dict):
                        walk(o, n, f"hooks.{event}.")
                    elif not _equal(o, n):
                        out.append((f"hooks.{event}", n))
            elif isinstance(old, dict) and isinstance(new, dict):
                walk(old, new, path + ".")
            elif not _equal(old, new):
                out.append((path, new))

    walk(before, after, "")
    return out


def _equal(a, b) -> bool:
    """Equal with bool and int told apart (YAML readers do)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    return a is b or (type(a) is type(b) and a == b)


def _owned(config: dict) -> dict:
    """The keys this script owns: hooks: and every wiring.SETTINGS key."""
    view = {"hooks": config.get("hooks", UNSET)}
    for setting in wiring.SETTINGS:
        view[setting.key] = _get(config, setting.key)
    return view


# ── writing the config ───────────────────────────────────────────────────────

def hermes_cli():
    """The hermes command on PATH, or None."""
    return shutil.which("hermes")


def _cli_value(value) -> str:
    """A value as `hermes config set` reads it back (its _coerce_config_set_value):
    a string as it is, everything else as JSON."""
    return value if isinstance(value, str) else json.dumps(value)


BACKUP_DIR = "simplex-backups"   # in the Hermes home: Hermes's own sweep moves config.yaml.bak.* beside config.yaml


def backup(cfg: Path) -> Path:
    """config.yaml copied to <home>/simplex-backups/config.yaml.<UTC stamp> (its mode kept).
    Not beside it: the first `hermes config set` moves every config.yaml.bak.[0-9]* there into
    backups/config/ (hermes_cli/config_backups.py _sweep_legacy_siblings)."""
    folder = cfg.parent / BACKUP_DIR
    folder.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = folder / f"{cfg.name}.{stamp}"
    n = 1
    while target.exists():
        target = folder / f"{cfg.name}.{stamp}.{n}"
        n += 1
    shutil.copy2(cfg, target)
    return target


def write_yaml(cfg: Path, config: dict):
    """The whole config written with PyYAML: a temp file beside the real file
    (never wider than the original's mode), then os.replace."""
    real = cfg.resolve()
    mode = real.stat().st_mode & 0o777
    fd, tmp = tempfile.mkstemp(dir=str(real.parent), prefix=f".{real.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            yaml.safe_dump(config, f, sort_keys=False, allow_unicode=True, default_flow_style=False, width=1000)
        os.chmod(tmp, mode)
        os.replace(tmp, real)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_with_hermes(hermes: str, home: Path, cfg: Path, changes: list):
    """Each change through `hermes config set` / `unset`, stdin closed, against `home`."""
    env = dict(os.environ, HERMES_HOME=str(home))
    for key, value in changes:
        argv = [hermes, "config", "unset", key] if value is UNSET else \
            [hermes, "config", "set", key, _cli_value(value)]
        try:
            done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", env=env, timeout=HERMES_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise SetupError(f"hermes config {argv[2]} {key} did not run ({type(e).__name__})")
        if done.returncode != 0:   # what hermes said may quote the value, which can hold the user's own entries
            raise SetupError(f"hermes config {argv[2]} {key} exited {done.returncode}")


def _read_back_ok(now: dict, after: dict) -> bool:
    """Every owned key in `now` matches `after`, allowing Hermes's own config
    migrations (e.g. bundled `'google'` on `_config_version: 52 -> 59`) to add
    unrelated entries to `plugins.enabled` as long as `wiring.PLUGIN_NAME` has
    its planned membership and every planned entry in `plugins.enabled` stays."""
    owned_now, owned_after = _owned(now), _owned(after)
    for key, want in owned_after.items():
        have = owned_now.get(key, UNSET)
        if key == "plugins.enabled" and isinstance(have, list) and isinstance(want, list):
            if (wiring.PLUGIN_NAME in have) != (wiring.PLUGIN_NAME in want):
                return False
            if not set(want) <= set(have):
                return False
            continue
        if not _equal(have, want):
            return False
    return True


def write_config(cfg: Path, home: Path, before: dict, after: dict):
    """Back up, write `after`, read it back: the owned keys must be as planned
    (else the backup is put back); another key Hermes changed is a WARN."""
    saved = backup(cfg)
    print(f"OK backup {saved}")
    hermes = hermes_cli()
    try:
        if hermes:
            write_with_hermes(hermes, home, cfg, changed_keys(before, after))
        else:
            write_yaml(cfg, after)
        now = read_config(cfg)
        if not _read_back_ok(now, after):
            raise SetupError("config.yaml did not read back as planned")
    except BaseException as e:            # any failure half-way: the whole file back from the backup
        try:
            shutil.copy2(saved, cfg)
        except OSError as again:
            raise SetupError(f"{e}; putting config.yaml back failed too ({type(again).__name__}): copy {saved} "
                             f"over {cfg} by hand")
        if not isinstance(e, Exception):
            raise
        raise SetupError(f"{e}; config.yaml is put back from {saved}")
    other = [k for k, _ in changed_keys(after, now)]
    if other:
        print(f"WARN hermes changed other keys itself while writing: {', '.join(other)}")


# ── links ────────────────────────────────────────────────────────────────────

def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def make_dir_link(link: Path, target: Path, copy_ok: bool) -> str:
    """A folder link: a symlink, else (Windows) a directory junction, else a copy
    when `copy_ok`. Returns what was made."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return "symlink"
    except OSError as first:
        if os.name == "nt":
            try:
                import _winapi
                _winapi.CreateJunction(str(target), str(link))
                return "junction"
            except Exception:
                pass
        if not copy_ok:
            raise SetupError(f"no link could be made at {link} ({first})")
        shutil.copytree(target, link, ignore=shutil.ignore_patterns("__pycache__"))
        return "copy"


def remove_link(path: Path):
    """Take out a link (never what it points at): rmdir for a folder link on Windows."""
    if os.name == "nt" and path.is_dir():
        os.rmdir(path)
    else:
        os.unlink(path)


def plan_plugin(home: Path, repo: Path, plan: Plan, remove: bool, force: bool):
    link = home / "plugins" / wiring.PLUGIN_NAME
    target = repo / wiring.PLUGIN_DIR
    where = "plugin"
    linked = doctor_checks.is_link(link)
    if remove:
        if linked and link.exists() and doctor_checks._same_file(link, target):
            plan.change(where, f"take out the link {link}", lambda: remove_link(link))
        elif linked or link.exists():
            plan.warns.append(f"{link} is not a link to {target}; left as it is")
        else:
            plan.ok(where, f"no {link}")
        return
    if not (target / "plugin.yaml").is_file():
        plan.errors.append(f"{target / 'plugin.yaml'} missing: --repo is not a brain checkout of this branch")
        return

    def make():
        link.parent.mkdir(parents=True, exist_ok=True)
        made = make_dir_link(link, target, copy_ok=True)
        if made == "copy":
            print(f"NOTE {link} is a copy of {target}: no link could be made here; run this again after "
                  f"the plugin changes")

    if linked:
        if link.exists() and doctor_checks._same_file(link, target):
            plan.ok(where, f"{link} -> {target}")
        elif force:
            plan.change(where, f"replace the link {link} ({doctor_checks.link_target(link)}) with one to {target}",
                        lambda: (remove_link(link), make()))
        else:
            plan.warns.append(f"{link} links to {doctor_checks.link_target(link)}, not {target}; left as it is "
                              f"(--force replaces the link)")
    elif link.exists():
        if link.is_dir() and doctor_checks.same_tree(link, target):
            plan.ok(where, f"{link} is a copy of {target}")
        elif force:
            aside = home / f"{wiring.PLUGIN_NAME}-plugin.bak.{_stamp()}"
            plan.change(where, f"move {link} to {aside}, then link it to {target}",
                        lambda: (shutil.move(str(link), str(aside)), make()))
        else:
            plan.warns.append(f"{link} is a folder, not a link to {target}; left as it is "
                              f"(--force moves it to {home}/{wiring.PLUGIN_NAME}-plugin.bak.<stamp> and links it)")
    else:
        plan.change(where, f"link {link} -> {target}", make)


def _same_text(a: Path, b: Path) -> bool:
    try:
        return filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


def plan_widgets(home: Path, repo: Path, plan: Plan, remove: bool, force: bool):
    """One plan line per wiring.WIDGETS file: $HERMES_HOME/tui-widgets/<name>
    links to this checkout's file (a copy, said so, where no file link can be
    made). A real file with the same text (the widget as it was installed by
    hand before SIMP-D1-305) becomes the link; one with other text is left,
    and moved to <home>/simplex-backups/ by --force."""
    where = "widget"
    for name in wiring.WIDGETS:
        link = home / wiring.WIDGET_HOME / name
        target = repo / wiring.WIDGET_DIR / name
        linked = doctor_checks.is_link(link)
        if remove:
            if linked and link.exists() and doctor_checks._same_file(link, target):
                plan.change(where, f"take out the link {link}", lambda p=link: remove_link(p))
            elif linked or link.exists():
                plan.warns.append(f"{link} is not a link to {target}; left as it is")
            else:
                plan.ok(where, f"no {link}")
            continue
        if not target.is_file():
            plan.errors.append(f"{target} missing: --repo is not a brain checkout of this branch")
            continue

        def make(p=link, t=target):
            p.parent.mkdir(parents=True, exist_ok=True)
            fresh = p.with_name(f".{p.name}.new")      # no *.mjs name: the TUI never loads the half-made one
            if fresh.is_symlink() or fresh.exists():
                os.unlink(fresh)
            try:
                os.symlink(t, fresh)
            except OSError:
                shutil.copyfile(t, fresh)
                print(f"NOTE {p} is a copy of {t}: no link could be made here; run this again after "
                      f"the widget changes")
            os.replace(fresh, p)                       # in one step: the folder never lacks the widget

        def aside_then_make(p=link, go=make):
            folder = home / "simplex-backups"
            folder.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(folder / f"{p.name}.{_stamp()}"))
            go()

        if linked:
            if link.exists() and doctor_checks._same_file(link, target):
                plan.ok(where, f"{link} -> {target}")
            elif force:
                plan.change(where, f"replace the link {link} ({doctor_checks.link_target(link)}) with one to "
                                   f"{target}", make)
            else:
                plan.warns.append(f"{link} links to {doctor_checks.link_target(link)}, not {target}; left as it "
                                  f"is (--force replaces the link)")
        elif link.is_file():
            if _same_text(link, target):
                if _symlinks_work():
                    plan.change(where, f"replace the file {link} (the same text) with a link to {target}", make)
                else:
                    plan.ok(where, f"{link} is a copy of {target}")
            elif force:
                plan.change(where, f"move {link} to {home / 'simplex-backups'}, then link it to {target}",
                            aside_then_make)
            else:
                plan.warns.append(f"{link} holds other text than {target}; left as it is (--force moves it to "
                                  f"{home / 'simplex-backups'}/{name}.<stamp> and links it)")
        elif link.exists():
            plan.warns.append(f"{link} is not a file; left as it is")
        else:
            plan.change(where, f"link {link} -> {target}", make)


def _symlinks_work() -> bool:
    """A file symlink can be made (Windows needs Developer Mode or an admin)."""
    try:
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe"
            os.symlink(Path(tmp) / "absent", probe)
            return True
    except OSError:
        return False


# ── the run ──────────────────────────────────────────────────────────────────

def build_plan(repo: Path, home: Path, remove: bool, force: bool):
    """(plan, config before, config after, config path)."""
    plan = Plan()
    cfg = home / "config.yaml"
    before = after = None
    if not (repo / wiring.ADAPTER_DIR).is_dir():
        plan.errors.append(f"{repo / wiring.ADAPTER_DIR} missing: --repo is not a brain checkout")
        return plan, before, after, cfg
    if not cfg.is_file():
        if remove:
            plan.ok("config.yaml", f"no {cfg}: nothing to take out of it")
        else:
            plan.errors.append(f"no {cfg}: start hermes once (it writes its config.yaml), then run this again")
    else:
        try:
            before = read_config(cfg)
            after = copy.deepcopy(before)
            hooks = after.get("hooks")
            hooks = {} if hooks is None else hooks
            if not isinstance(hooks, dict):
                raise SetupError("hooks: in config.yaml is not a mapping; fix it by hand")
            python = None
            if not remove:
                python = doctor_checks.setup_python(repo)
                if not python.is_file():
                    main = doctor_checks.main_checkout(repo)
                    where = f"{repo / 'venv'}"
                    if main and not doctor_checks._same_file(repo, main):
                        where += f" or {main / 'venv'}"
                    raise SetupError(f"no venv Python in {where}: scripts/bootstrap.sh makes it")
            new_hooks = planned_hooks(hooks, commands(repo, python) if python else {}, remove)
            if not _equal(new_hooks, hooks):
                after["hooks"] = new_hooks
            if _equal(after.get("hooks"), before.get("hooks")):
                plan.ok("config.yaml", "hooks: no brain entry" if remove else
                        f"hooks: the brain's {len(wiring.HOOKS)} entries as wiring.py lists them")
            elif remove:
                plan.change("config.yaml", "hooks: take out every brain entry (your own entries stay)")
            else:
                plan.change("config.yaml", f"hooks: the brain's {len(wiring.HOOKS)} entries, as wiring.py lists "
                                           "them (every older brain entry replaced):")
                plan.lines.extend((None, "", line) for line in _block_text(new_hooks))
            plan_settings(after, repo, plan, remove)
        except SetupError as e:
            plan.errors.append(str(e))
    plan_plugin(home, repo, plan, remove, force)
    plan_widgets(home, repo, plan, remove, force)
    return plan, before, after, cfg


def run(repo: Path, home: Path, apply: bool, remove: bool, force: bool) -> int:
    plan, before, after, cfg = build_plan(repo, home, remove, force)
    acting = apply or remove
    if plan.errors:
        for why in plan.errors:
            print(f"ERROR {why}")
        print("ERROR nothing was changed")
        return 1
    config_change = before is not None and not _equal(before, after)
    changes = bool(config_change or plan.actions)
    what = "remove" if remove else "apply" if apply else "dry run"
    print(f"hermes setup {what}: {repo} -> {home}")
    if changes and acting:
        # apply: the links first, the config last, so no hook points at missing plugin/widget links;
        # remove: the config first, the links after, so a config put back still finds its links
        steps = [("links", plan.actions), ("config", [lambda: write_config(cfg, home, before, after)]
                                           if config_change else [])]
        for name, acts in (reversed(steps) if remove else steps):
            try:
                for act in acts:
                    act()
            except (SetupError, OSError) as e:
                done = "the links are as they were" if remove else "config.yaml is not changed"
                if name == "config":
                    done = "the links are left in place" if remove else "the links are made"
                print(f"ERROR {e}; {done}; run this again")
                return 1
    for change, where, text in plan.lines:
        if change is None:
            print(text)
        else:
            mark = ("DONE" if acting else "WOULD") if change else "OK"
            print(f"  {mark} {where}: {text}")
    for text in plan.warns:
        print(f"WARN {text}")
    if not changes:
        print("OK nothing to change")
        return 0
    if config_change:
        writer = "hermes config set (comments kept)" if hermes_cli() else \
            "PyYAML: hermes is not on PATH, so comments in config.yaml are not kept (the backup keeps them)"
        print(f"{'OK' if acting else 'NOTE'} config.yaml {'was' if acting else 'is'} written with {writer}")
    if not acting:
        print("OK dry run: nothing is changed (--apply makes the changes marked WOULD)")
        return 0
    if not remove and doctor_checks.is_link(home / "plugins" / wiring.PLUGIN_NAME):
        print("NOTE a running Hermes session takes up the simplex backend only after /delegation simplex --now "
              "or /new")
    print("OK done")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Wire the brain into Hermes (dry run unless --apply or --remove).")
    ap.add_argument("--repo", default=str(REPO_ROOT), help="the brain checkout to wire (default: this one)")
    ap.add_argument("--hermes-home", help="Hermes's home folder (default: the one Hermes uses)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="make the changes (backup of config.yaml first)")
    mode.add_argument("--remove", action="store_true", help="take the brain's part back out (backup first)")
    ap.add_argument("--force", action="store_true",
                    help="replace a plugin or widget link/file that points elsewhere or differs; "
                         "moved aside, never deleted")
    args = ap.parse_args(argv)
    repo = Path(args.repo).expanduser().resolve()
    if args.hermes_home:
        home = Path(args.hermes_home).expanduser().absolute()
    else:
        home, problem = hermes_home_status()
        if problem:
            print(f"ERROR {problem}; pass --hermes-home <folder>")
            return 1
    return run(repo, home, args.apply, args.remove, args.force)


if __name__ == "__main__":
    sys.exit(main())
