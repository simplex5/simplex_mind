"""
Tool: Pip Guard (PreToolUse hook — SIMP-L3-062)
Purpose: Keep agent-run package installs out of the brain's venv. An agent that
         forgets which project it is in, or invents a dependency, runs
         `pip install <pkg>` from the brain folder and the package lands in the
         brain's venv, which drifts from requirements.txt without anyone seeing.
         The ruling (memory #262): installs never go into the brain's venv; a
         project's packages go into the project's own venv or `uv run --with`.

Fires on Bash/PowerShell/Monitor tool calls (settings.json matcher). A cheap
pre-filter (`pip` or `uv` somewhere in the text) runs before anything heavy is
imported; a command that passes it is split into segments with push_guard's
parser, and each segment whose head is `pip …`, `python … -m pip …`, `py -m pip …`
or `uv pip …` with the subcommand `install` or `uninstall` is decided, first rule
that holds:

1. Brain target -> DENY: an explicit interpreter/pip/uv path inside the brain
   folder (any depth, `.work/` sandboxes included; compared without following
   symlinks); a bare pip/python/py/uv while the brain's venv is in effect (an
   earlier segment activated it, else the hook's VIRTUAL_ENV); a bare one with no
   venv in effect and the segment's directory inside the brain; a bare
   pip/python/py with no venv in effect that PATH finds inside the brain folder
   (`brain-on-path`); `uv pip --python/-p <path inside the brain>`.
2. Brain setup -> allowed (`skipped`, `brain-setup`): a brain-target `pip install`
   whose every argument is one the setup documents run (`-r requirements.txt`,
   `-r requirements-dev.txt`, `-e .`, `--upgrade pip`, the optional `openai` and
   `rank_bm25`, `-q`/`--quiet`/`--no-input`/`--disable-pip-version-check`),
   naming at least one of them.
3. Not a venv -> DENY (user decision 2026-10-20, memory #265): `--user`,
   `--break-system-packages` or uv's `--system`; an explicit interpreter/pip path, or
   uv's `--python/-p`, with no `pyvenv.cfg` two folders up (or in the folder
   `--python` names; a bare name that is no existing path, `--python python3.12`,
   counts as no venv); a bare pip/python/py with no venv in effect outside the
   brain, unless PATH finds it in a venv (allowed). What counts as an environment
   (memory #268): a `conda-meta` folder in the place `pyvenv.cfg` is looked for, or
   in the interpreter's own folder (conda's `<env>\\python.exe` on Windows); a
   folder an earlier segment of the same command creates (`python… -m venv <dir>`,
   `py [-3.x] -m venv <dir>`, `virtualenv <dir>`, `uv venv [<dir>]`, no folder =
   `.venv`), since its `pyvenv.cfg` does not exist yet when the hook runs; and
   after an earlier `conda activate <x>` (or `mamba`/`micromamba activate`) a bare
   pip/python/py counts as running in an environment, as after an activated venv.
   `--target`/`-t <dir>` fills a folder rather than a Python and is allowed
   (`skipped`, `target-dir`); `--prefix` is refused. A plain `uv pip` with no venv
   in effect is left alone (uv refuses on its own).
4. Otherwise (an explicit or activated venv that is not the brain's) -> allowed
   (`skipped`, `other-venv`).
A deny on any segment denies the command; the first deny in command order is the
one reported.

Fail-open OUTER, as push_guard: a crashed decision prints a degraded marker and
exits 0 with no decision.

Accepted limitations (mistakes-not-adversaries — the actor guarded is a
forgetful agent, not an attacker):
- Variable indirection and command substitution evade the parser (`$PIP install`,
  `$(which pip) install`).
- Aliases, a script file that runs pip, and a pip run inside another program's
  arguments (`sh -c "pip install x"`, `xargs pip install`) are not seen.
- A brain WORKTREE at another path evades the path-prefix brain check.
- A comment line ending in a line-continuation character glues the next line onto
  the comment, so an install there is not seen.
- A conda base install (`conda-meta` present), and `conda activate base`, are
  treated as an environment and allowed.
- A venv-creating segment is taken at its word: a later install under its folder
  is allowed even if the creation fails (the install then fails on its own).

Markers: `[pip-guard: denied '<segment>' — installs never go into the brain's venv]`
         (a brain target, rule 1),
         `[pip-guard: denied '<segment>' — installs go in a venv, never a user site or
         system Python]` (rule 3),
         `[pip-guard degraded: <reason> — run doctor.py]` when the guard itself
         breaks (no decision emitted — harness default flow applies).
"""

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from ._common import REPO_ROOT as _REPO_ROOT
except ImportError:
    from _common import REPO_ROOT as _REPO_ROOT

# Every tool that carries a shell `command`; the settings.json matcher must name each.
GATED_TOOLS = {"Bash", "PowerShell", "Monitor"}

# Runs on every shell call before anything heavy is imported; a miss exits silently.
_PREFILTER_RE = re.compile(r"(?:\b|(?<=-m))pip(3(\.\d+)?)?(\.exe)?\b|\buv(\.exe)?\b", re.IGNORECASE)

_PIP_NAME_RE = re.compile(r"^pip(3(\.\d+)?)?$")
_PYTHON_NAME_RE = re.compile(r"^(python(3(\.\d+)?)?|py)$")

# Tokens that legitimately precede a command head (push_guard's set, plus the
# PowerShell call operator `&` and the launchers nohup, exec and command; `env` is
# also matched by its path, `/usr/bin/env`); `pip` after anything else (`echo pip …`)
# is data.
_CMD_PREFIX = {"{", "(", "if", "then", "else", "do", "sudo", "env", "!", "time", "&",
               "nohup", "exec", "command"}
_ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

# Git Bash on Windows writes a drive as `/c/…`; Windows reads that as `\c\…` on the
# current drive. The commands push_guard's effective_dirs follows as a cd.
_WINDOWS = os.name == "nt"
_GIT_BASH_DRIVE_RE = re.compile(r"^/([A-Za-z])(?:/|$)")
_CD_COMMANDS = ("cd", "set-location", "push-location", "sl", "pushd")
# A line continuation joins its lines: in bash a backslash that is not itself escaped
# (the last of an odd run), in PowerShell a backtick the same way. A bash backtick
# closes a command substitution and a PowerShell backslash is a plain character:
# neither is joined.
_BASH_CONTINUATION_RE = re.compile(r"(?<!\\)((?:\\\\)*)\\\r?\n")
_PS_CONTINUATION_RE = re.compile(r"(?<!`)((?:``)*)`\r?\n")

# python flags that consume the next token as their value
_PY_ARG_FLAGS = {"-X", "-W"}
# pip global options that consume the next token (before the subcommand)
_PIP_ARG_OPTS = {"--python", "--log", "--proxy", "--retries", "--timeout", "--exists-action",
                 "--trusted-host", "--cert", "--client-cert", "--cache-dir", "--keyring-provider"}
# uv global options that consume the next token (before `pip`)
_UV_ARG_OPTS = {"--directory", "--project", "--cache-dir", "--config-file", "--color"}

# Venv creators (rule 3, memory #268): options that consume the next token, so that
# their value is not read as the folder created
_VENV_VALUE_OPTS = {"--prompt"}
_VIRTUALENV_VALUE_OPTS = {"-p", "--python", "--prompt", "--creator", "--seeder", "--activators",
                          "--app-data", "--discovery", "--extra-search-dir", "--pip", "--setuptools",
                          "--wheel"}
_UV_VENV_VALUE_OPTS = {"-p", "--python", "--prompt", "-i", "--index-url", "--extra-index-url",
                       "--index", "--default-index", "-f", "--find-links", "--index-strategy",
                       "--keyring-provider", "--link-mode", "--exclude-newer"}
# The tools whose `activate <x>` makes a conda environment active
_CONDA_TOOLS = {"conda", "mamba", "micromamba"}
# Stands for a conda environment activated earlier in the command: an environment
# that is not the brain's venv (its folder is not known from a name)
CONDA_ACTIVATED = object()

# Brain setup (rule 2): what scripts/bootstrap.sh, SETUP.md, SETUP-WINDOWS.md,
# README.md and .github/workflows/ci.yml run.
_SETUP_REQUIREMENTS = {"requirements.txt", "requirements-dev.txt"}
_SETUP_FLAGS = {"-q", "--quiet", "--no-input", "--disable-pip-version-check"}
_SETUP_EXTRAS = {"openai", "rank-bm25"}
_REQ_NAME_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*([<>=!~]=?.*)?$")

# The one command that installs the brain's requirements (session_digest.venv_install_command, kept
# in step here: the hook must not import the digest). Forward slashes: Git Bash drops backslashes.
BRAIN_INSTALL = (("venv/Scripts/python.exe" if os.name == "nt" else "venv/bin/python")
                 + " -m pip install -r requirements.txt -r requirements-dev.txt -e .")

DENY_POLICY = (
    "Installs never go into the brain's venv. A project's packages go in the project's own "
    "venv (`<project>/.venv/bin/python -m pip install …`, or the manifest's `project-python`), "
    "or a one-off run takes them with `uv run --no-project --with <pkg>==<ver> …`. The brain's "
    f"own packages come only from requirements.txt and requirements-dev.txt (`{BRAIN_INSTALL}`), "
    "and `simplex doctor`'s venv line shows drift. If this install is "
    "really meant, the user can run it by hand in a terminal — the hook only governs "
    "agent-driven tool calls."
)
OUTSIDE_POLICY = (
    "Installs go in a venv, never a user site (--user) or a system Python. A project's "
    "packages go in the project's own venv (`<project>/.venv/bin/python -m pip install …`, or the manifest's "
    "`project-python`), a one-off run takes them with `uv run --no-project --with <pkg>==<ver> …`, and a "
    "command-line tool installs with `uv tool install <pkg>` or `pipx install <pkg>`. If this install is "
    "really meant, the user can run it by hand in a terminal — the hook only governs agent-driven tool calls."
)
# Rule 3's reasons: an install outside any venv, refused with OUTSIDE_POLICY
OUTSIDE_REASONS = {"user-or-system-flag", "not-a-venv", "no-venv"}


def _pg():
    """push_guard's parser, imported only once a command has passed the pre-filter."""
    try:
        from . import push_guard
    except ImportError:
        import push_guard
    return push_guard


def _path_token(tok: str) -> str:
    """A path as written, with Windows backslashes read as separators and, on
    Windows, a Git Bash drive path (`/c/Users/…`) read as `c:/Users/…`."""
    path = tok.replace("\\", "/")
    if _WINDOWS:
        path = _GIT_BASH_DRIVE_RE.sub(lambda m: m.group(1) + ":/", path)
    return path


def _drive_cd(segment: str) -> str:
    """On Windows, a cd to a Git Bash drive path rewritten as `cd "c:/…"`, so that
    push_guard's effective_dirs does not join `/c/…` onto the current drive."""
    if not _WINDOWS:
        return segment
    tokens = _pg()._tokenize(segment)
    if len(tokens) > 1 and tokens[0].lower() in _CD_COMMANDS \
            and _GIT_BASH_DRIVE_RE.match(tokens[1].replace("\\", "/")):
        return f'{tokens[0]} "{_path_token(tokens[1])}"'
    return segment


def _has_sep(tok: str) -> bool:
    return "/" in tok or "\\" in tok


def _base(tok: str) -> str:
    """Lower-cased last path component with a trailing `.exe` removed."""
    name = _path_token(tok).rstrip("/").rsplit("/", 1)[-1].lower()
    return name[:-4] if name.endswith(".exe") else name


def _abs(path: str, base_dir: str) -> str:
    """Absolute, normalised, NOT symlink-resolved (a venv's python links out of it)."""
    p = os.path.expanduser(_path_token(path))
    if not os.path.isabs(p):
        p = os.path.join(base_dir, p)
    return os.path.normpath(p)


def _fix_home(directory: str) -> str:
    """effective_dirs joins `cd ~/x` onto the current dir; read it from the `~` on."""
    parts = Path(directory).parts
    tildes = [i for i, part in enumerate(parts) if part.startswith("~")]
    if not tildes:
        return directory
    return os.path.normpath(os.path.expanduser(os.path.join(*parts[tildes[-1]:])))


def _inside(path: str, brain) -> bool:
    """Is `path` (absolute) inside the brain folder? Checked as written and with its
    parent folders resolved (macOS /tmp -> /private/tmp), never the file itself."""
    brains = {os.path.normcase(os.path.abspath(str(brain)))}
    try:
        brains.add(os.path.normcase(str(Path(brain).resolve())))
    except Exception:
        pass
    p = Path(path)
    candidates = {os.path.normcase(str(p))}
    try:
        candidates.add(os.path.normcase(str(p.parent.resolve() / p.name)))
    except Exception:
        pass
    for c in candidates:
        for b in brains:
            if c == b or c.startswith(b.rstrip(os.sep) + os.sep):
                return True
    return False


def _key(path: str) -> str:
    """A folder as compared against the venvs created earlier in the command."""
    return os.path.normcase(os.path.normpath(path))


def _is_env(folder: str, created=frozenset()) -> bool:
    """Is `folder` an environment: a venv (`pyvenv.cfg`), a conda environment (a
    `conda-meta` folder), or a venv an earlier segment creates (memory #268)?"""
    return (os.path.isfile(os.path.join(folder, "pyvenv.cfg"))
            or os.path.isdir(os.path.join(folder, "conda-meta"))
            or _key(folder) in created)


def _in_env(interpreter: str, created=frozenset()) -> bool:
    """Is this interpreter/pip inside an environment: two folders up (`<env>/bin/python`,
    `<env>\\Scripts\\pip.exe`), or a `conda-meta` folder beside it (conda's
    `<env>\\python.exe` on Windows)?"""
    return (_is_env(os.path.dirname(os.path.dirname(interpreter)), created)
            or os.path.isdir(os.path.join(os.path.dirname(interpreter), "conda-meta")))


def _same_file(path: str, target: Path) -> bool:
    try:
        if os.path.normcase(path) == os.path.normcase(str(target)):
            return True
        return os.path.normcase(str(Path(path).resolve())) == os.path.normcase(str(target.resolve()))
    except Exception:
        return False


def _command_heads(tokens: list):
    """Indexes of the tokens in command position: the segment's head after its
    prefixes (sudo, env and their flags, VAR=value, time, nohup, exec, command, &, (, { …), and any token
    after a later prefix (`if ($?) { pip install x }`). `pip` after anything else
    (`echo pip install`) is data."""
    def runner(tok):
        return tok == "sudo" or _base(tok) == "env"

    in_cmd_pos, after_runner = True, False
    for i, tok in enumerate(tokens):
        if in_cmd_pos:
            if after_runner and tok.startswith("-"):
                continue
            if tok in _CMD_PREFIX or runner(tok) or _ASSIGNMENT_RE.match(tok):
                after_runner = runner(tok)
                continue
            yield i
            in_cmd_pos = False
        elif tok in _CMD_PREFIX or runner(tok):
            in_cmd_pos, after_runner = True, runner(tok)


def _clean_args(tokens: list) -> list:
    """Arguments up to a closing brace or a comment, with redirections and a
    line-continuation backslash dropped."""
    pg = _pg()
    out, i = [], 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("}", ")") or tok.startswith("#"):
            break
        if tok == "\\":
            i += 1
            continue
        if pg._REDIRECT_BARE_RE.match(tok):
            i += 2
            continue
        if pg._REDIRECT_SELF_RE.match(tok):
            i += 1
            continue
        out.append(tok)
        i += 1
    return out


def parse_install(segment: str):
    """Return a dict describing a pip/uv install or uninstall in this segment, else None.
    Keys: tool ('pip'|'uv'), explicit (the interpreter/pip/uv path as written, or None),
    sub ('install'|'uninstall'), args (after the subcommand), uv_python (uv's --python),
    uv_system (uv's --system), head (the command head as written)."""
    tokens = _pg()._tokenize(segment)
    for head in _command_heads(tokens):
        info = _parse_at(tokens, head)
        if info is not None:
            return info
    return None


def _parse_at(tokens: list, head: int):
    """parse_install for the command whose head is tokens[head]."""
    tok = tokens[head]
    name = _base(tok)
    explicit = tok if _has_sep(tok) else None
    rest = tokens[head + 1:]
    uv_python, uv_system = None, False

    if _PIP_NAME_RE.match(name):
        tool, i = "pip", 0
    elif _PYTHON_NAME_RE.match(name):
        i = 0
        while i < len(rest):
            t = rest[i]
            if t == "-m":
                if i + 1 < len(rest) and rest[i + 1] == "pip":
                    i += 2
                    break
                return None
            if t == "-mpip":
                i += 1
                break
            if t in _PY_ARG_FLAGS:
                i += 2
                continue
            if t.startswith("-") and t != "-c":
                i += 1
                continue
            return None  # a script, -c, or anything else: not pip
        else:
            return None
        tool = "pip"
    elif name == "uv":
        i = 0
        while i < len(rest) and rest[i].startswith("-"):
            i += 2 if rest[i] in _UV_ARG_OPTS else 1
        if i >= len(rest) or rest[i] != "pip":
            return None  # uv run / tool / add / sync: not an install for this guard
        tool, i = "uv", i + 1
    else:
        return None

    # global options before the subcommand
    while i < len(rest) and rest[i].startswith("-"):
        t = rest[i]
        if tool == "uv" and t in ("--python", "-p") and i + 1 < len(rest):
            uv_python = rest[i + 1]
        elif tool == "uv" and t.startswith("--python="):
            uv_python = t.split("=", 1)[1]
        elif tool == "uv" and t == "--system":
            uv_system = True
        i += 2 if t in _PIP_ARG_OPTS or (tool == "uv" and t == "-p") else 1
    if i >= len(rest) or rest[i] not in ("install", "uninstall"):
        return None
    sub = rest[i]
    args = _clean_args(rest[i + 1:])
    if tool == "uv":
        for j, a in enumerate(args):
            if a in ("--python", "-p") and j + 1 < len(args):
                uv_python = args[j + 1]
            elif a.startswith("--python="):
                uv_python = a.split("=", 1)[1]
            elif a == "--system":
                uv_system = True
    return {"tool": tool, "explicit": explicit, "sub": sub, "args": args, "uv_python": uv_python,
            "uv_system": uv_system, "head": tok}


def activated_venv(segment: str, eff_dir: str):
    """The venv folder this segment activates (`source x/bin/activate`, `. x/bin/activate`,
    `x\\Scripts\\activate`, `& x/Scripts/Activate.ps1`), CONDA_ACTIVATED for
    `conda|mamba|micromamba activate [<x>]` (memory #268), else None."""
    tokens = _pg()._tokenize(segment)
    for head in _command_heads(tokens):
        script = None
        if tokens[head] in ("source", ".") and head + 1 < len(tokens):
            script = tokens[head + 1]
        elif _base(tokens[head]) in _CONDA_TOOLS:
            if head + 1 < len(tokens) and tokens[head + 1] == "activate":
                return CONDA_ACTIVATED
            continue
        elif _has_sep(tokens[head]):
            script = tokens[head]
        if script and _base(script).startswith("activate"):
            return os.path.dirname(os.path.dirname(_abs(script, eff_dir)))
    return None


def _after_module(rest: list, module: str):
    """The index in a python's arguments just after `-m <module>` (or `-m<module>`),
    else None (a script, -c, another module)."""
    i = 0
    while i < len(rest):
        t = rest[i]
        if t == "-m":
            return i + 2 if i + 1 < len(rest) and rest[i + 1] == module else None
        if t == "-m" + module:
            return i + 1
        if t in _PY_ARG_FLAGS:
            i += 2
        elif t.startswith("-") and t != "-c":
            i += 1
        else:
            return None
    return None


def created_venvs(segment: str, eff_dir: str) -> list:
    """The folders this segment creates as a venv (memory #268), absolute: `python… -m venv
    <dir>…` (any interpreter, an explicit path included), `py [-3.x] -m venv <dir>`,
    `virtualenv <dir>`, `uv venv [<dir>]` (no folder = `.venv`). Empty when it creates none."""
    tokens = _pg()._tokenize(segment)
    for head in _command_heads(tokens):
        name, rest = _base(tokens[head]), tokens[head + 1:]
        if _PYTHON_NAME_RE.match(name):
            i = _after_module(rest, "venv")
            if i is None:
                continue
            value_opts, default = _VENV_VALUE_OPTS, None
        elif name == "virtualenv":
            i, value_opts, default = 0, _VIRTUALENV_VALUE_OPTS, None
        elif name == "uv":
            i = 0
            while i < len(rest) and rest[i].startswith("-"):
                i += 2 if rest[i] in _UV_ARG_OPTS else 1
            if i >= len(rest) or rest[i] != "venv":
                continue
            i, value_opts, default = i + 1, _UV_VENV_VALUE_OPTS, ".venv"
        else:
            continue
        args, folders, j = _clean_args(rest[i:]), [], 0
        while j < len(args):
            a = args[j]
            if a in value_opts:
                j += 2
                continue
            if not a.startswith("-"):
                folders.append(a)
            j += 1
        if not folders and default:
            folders = [default]
        return [_abs(f, eff_dir) for f in folders]
    return []


def _is_setup(info: dict, eff_dir: str, brain) -> bool:
    """Rule 2: a brain `pip install` whose every argument is one the setup documents run,
    naming at least one of them (`pip install` with nothing named is not setup)."""
    if info["tool"] != "pip" or info["sub"] != "install":
        return False
    brain = Path(brain)
    args, packages, upgrade, named, i = info["args"], [], False, 0, 0

    def req_ok(path):
        return (_base(path) in _SETUP_REQUIREMENTS
                and _same_file(_abs(path, eff_dir), brain / _base(path)))

    while i < len(args):
        a = args[i]
        if a in ("-r", "--requirement"):
            if i + 1 >= len(args) or not req_ok(args[i + 1]):
                return False
            named += 1
            i += 2
            continue
        if a.startswith("--requirement="):
            if not req_ok(a.split("=", 1)[1]):
                return False
            named += 1
        elif a in ("-e", "--editable"):
            if i + 1 >= len(args) or args[i + 1] != "." or not _same_file(_abs(".", eff_dir), brain):
                return False
            named += 1
            i += 2
            continue
        elif a.startswith("--editable="):
            if a.split("=", 1)[1] != "." or not _same_file(_abs(".", eff_dir), brain):
                return False
            named += 1
        elif a in ("--upgrade", "-U"):
            upgrade = True
        elif a in _SETUP_FLAGS:
            pass
        elif a.startswith("-"):
            return False
        else:
            m = _REQ_NAME_RE.match(a)
            if not m:
                return False
            packages.append(re.sub(r"[-_.]+", "-", m.group(1)).lower())
            named += 1
        i += 1
    if not named:
        return False
    if upgrade:
        return packages == ["pip"]
    return all(p in _SETUP_EXTRAS for p in packages)


def decide(info: dict, eff_dir: str, venv, brain, created=frozenset()):
    """Decide one install segment. `venv` is the venv in effect for a bare command
    (activated earlier in the command, else VIRTUAL_ENV), CONDA_ACTIVATED after a
    `conda activate`, or None. `created` holds the venv folders earlier segments create
    (`_key` form). Returns (kind, reason) with kind 'deny' | 'skip'."""
    explicit = _abs(info["explicit"], eff_dir) if info["explicit"] else None
    raw_uv_python = info["uv_python"]
    # uv reads --python as a path when it has a separator or exists (`--python venv`,
    # or a venv the command creates first); a bare name that is no path (`python3.12`)
    # is looked up on PATH: not a venv
    uv_python = None
    if raw_uv_python:
        candidate = _abs(raw_uv_python, eff_dir)
        if _has_sep(raw_uv_python) or os.path.exists(candidate) or _key(candidate) in created:
            uv_python = candidate
    is_uv = info["tool"] == "uv"
    uv_system = is_uv and info["uv_system"]

    # 1. brain target
    reason = None
    if explicit and _inside(explicit, brain):
        reason = "brain-path"
    elif is_uv and uv_python and _inside(uv_python, brain):
        reason = "brain-uv-python"
    elif not raw_uv_python and not uv_system and (is_uv or not explicit):
        # a bare command, or uv (whose own path is the tool, not the target)
        if venv and venv is not CONDA_ACTIVATED and _inside(_abs(venv, eff_dir), brain):
            reason = "brain-venv"
        elif not venv and _inside(_abs(eff_dir, eff_dir), brain):
            reason = "brain-dir"
    # a bare pip/python/py with no venv in effect outside the brain runs whatever PATH
    # finds first: that file, as written on PATH (never symlink-resolved), is its target
    on_path = None
    if not reason and not is_uv and not explicit and not venv:
        on_path = shutil.which(info["head"], path=os.environ.get("PATH"))
        if on_path and _inside(os.path.abspath(on_path), brain):
            reason = "brain-on-path"
    if reason:
        # 2. brain setup
        if _is_setup(info, eff_dir, brain):
            return ("skip", "brain-setup")
        return ("deny", reason)

    # 3. not a venv (a conda environment, or a venv the command creates first, counts as one)
    args = info["args"]
    if any(a in ("--target", "-t") or a.startswith("--target=") for a in args):
        return ("skip", "target-dir")  # fills a folder, not a Python
    if uv_system or any(a in ("--user", "--break-system-packages") for a in args):
        return ("deny", "user-or-system-flag")
    if is_uv and raw_uv_python:
        # a venv folder carries pyvenv.cfg itself; an interpreter sits inside one
        if not uv_python:
            return ("deny", "not-a-venv")
        if os.path.isdir(uv_python) or _key(uv_python) in created:
            if not _is_env(uv_python, created):
                return ("deny", "not-a-venv")
        elif not _in_env(uv_python, created):
            return ("deny", "not-a-venv")
    if not is_uv:
        if explicit:
            if not _in_env(explicit, created):
                return ("deny", "not-a-venv")
        elif not venv:
            if not on_path or not _in_env(os.path.abspath(on_path), created):
                return ("deny", "no-venv")

    # 4. an explicit or activated venv that is not the brain's (or uv with no venv: it refuses)
    return ("skip", "other-venv")


def evaluate(command: str, cwd: str, brain, virtual_env, tool: str = "Bash"):
    """Decide a whole command. Returns (kind, reason, segment) for the decisive
    segment: the first deny in command order, else ('skip', reason, '').
    `tool` picks the shell's line-continuation rule (PowerShell or not)."""
    pg = _pg()
    joiner = _PS_CONTINUATION_RE if tool == "PowerShell" else _BASH_CONTINUATION_RE
    command = joiner.sub(r"\1 ", command)
    venv = virtual_env or None
    skips, created = [], set()
    segments = pg.split_segments(command)
    dirs = [d for _, d in pg.effective_dirs([_drive_cd(seg) for seg in segments], cwd)]
    for segment, eff_dir in zip(segments, dirs):
        eff_dir = _fix_home(eff_dir)
        made = created_venvs(segment, eff_dir)
        if made:
            created.update(_key(folder) for folder in made)
            continue
        activated = activated_venv(segment, eff_dir)
        if activated:
            venv = activated
            continue
        info = parse_install(segment)
        if info is None:
            continue
        kind, reason = decide(info, eff_dir, venv, brain, created)
        if kind == "deny":
            return ("deny", reason, segment)
        skips.append(reason)
    if not skips:
        return ("skip", "not-an-install", "")
    return ("skip", "other-venv" if "other-venv" in skips else skips[0], "")


def main() -> int:
    t0 = time.time()
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:
        return 0  # unparseable hook payload — nothing sane to do, fail open
    if data.get("tool_name") not in GATED_TOOLS:
        return 0
    command = (data.get("tool_input") or {}).get("command") or ""
    if not _PREFILTER_RE.search(command):
        return 0  # every shell call passes here; not logged
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]
    cwd = data.get("cwd") or "."

    try:
        try:
            from .memory import hook_state
        except ImportError:
            from memory import hook_state
    except Exception as e:
        print(json.dumps({"systemMessage": f"[pip-guard degraded: {type(e).__name__} — run doctor.py]"}))
        return 0

    def _done(outcome: str, reason: str = "") -> int:
        hook_state.log_event("pip_guard", session_id, "invocation", outcome,
                             reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    try:
        kind, reason, segment = evaluate(command, cwd, _REPO_ROOT, os.environ.get("VIRTUAL_ENV"),
                                         data.get("tool_name"))
    except Exception as e:
        print(json.dumps({"systemMessage": f"[pip-guard degraded: {type(e).__name__} — run doctor.py]"}))
        return _done("degraded", type(e).__name__)

    shown = segment[:80]
    if kind == "deny":
        if reason in OUTSIDE_REASONS:
            message = f"[pip-guard: denied '{shown}' — installs go in a venv, never a user site or system Python]"
            policy = OUTSIDE_POLICY
        else:
            message = f"[pip-guard: denied '{shown}' — installs never go into the brain's venv]"
            policy = DENY_POLICY
        print(json.dumps({
            "systemMessage": message,
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": f"Pip guard (SIMP-L3-062): {reason} ('{shown}'). {policy}",
            },
        }))
        return _done("fired", reason)
    return _done("skipped", reason)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
