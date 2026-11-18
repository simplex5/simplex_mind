"""
Tool: Private Data Guard (PreToolUse hook — SIMP-D2-220)
Purpose: Refuse, before it runs, any agent tool call that names a private folder of a
         registered project. Whatever an agent reads or runs lands in the conversation
         transcript, which Anthropic and simplex_mind's conversation_history.db both
         keep; a folder of the user's own data (card records, say) must never get there
         by an agent's mistake.

Private folders come from projects.yaml: a project entry's `private_paths`, a YAML list
or a comma-separated string, each item relative to the project's `path` (an absolute
item is taken as is). With no entry listing any, every call passes at once: the hook
leaves before yaml is imported when projects.yaml is missing or does not hold the text
`private_paths`.

One normaliser serves both sides of every comparison: backslashes to `/`, a Git Bash
drive (`/h/x`, `/cygdrive/h/x`) to `h:/x`, a drive letter in lower case, `~`, `$HOME`
and `${HOME}` expanded, `.`/`..` collapsed on the string (never on the disk, so a
missing folder still matches), the trailing `/` stripped, and case folded on Windows
only. The drive forms are read on every OS, so a path means the same on all three.

Decisions (GATED_TOOLS; the settings.json matcher names the same set):
- File tools (Read, Grep, Glob, Edit, MultiEdit, Write, NotebookEdit): the fields
  `file_path`, `path`, `notebook_path`, resolved against the hook input's `cwd` when
  relative, are denied when they are the private folder or inside it. For Glob, also
  `path` (cwd when absent) joined with the literal head of `pattern` (before the first
  `*`, `?`, `[` or `{`); the same for Grep's `glob`. A search root that is only an
  ANCESTOR of a private folder passes (ripgrep skips a git-ignored folder).
- Shell tools (Bash, PowerShell, Monitor; `command`): denied when the normalised text
  holds a private folder's absolute path as a path (followed by the end, `/`,
  whitespace, a quote, `;`, `|`, `&`, `)` or `>`). Then the command is split into shell
  words (shlex, quoting honoured, a backslash no escape, no comments; an unbalanced
  quote falls back to a whitespace split with quotes stripped). The directories it runs in are
  the hook's `cwd` and the target word of every `cd`/`pushd`/`Set-Location`/`sl` word.
  A word is read as a path (also the value of its `NAME=value` form and its
  comma-separated parts) when it is the folder's name exactly, starts with `./`, `../`,
  `~`, `$HOME`, a drive or `/`, holds a slash, or is a glob with a literal head. It is
  resolved against each of those directories, `.`/`..` collapsed, and denied when it is
  the folder or inside it; a glob word by its literal head, also denied when the
  folder's path starts with that head (`data*`, `da*`).

Fail-open, as the brain's other guards: a crash inside the decision prints the degraded
marker and exits 0 with no decision. Logging is best-effort and decides nothing: only
`fired` and `degraded` are logged (this hook runs on nearly every tool call), and with
hooks.db unreachable the decision is still printed, with the degraded marker in its
systemMessage.

Accepted limitations (mistakes-not-adversaries — the actor guarded is a forgetful
agent, not an attacker; the project's own encryption covers the rest):
- A name built at run time (a variable, a command substitution, a glob with no literal
  head such as `*/x.csv`) is not seen.
- Any command whose text holds the folder's absolute path is refused, quoted or not (a
  commit message or a note naming it): rare in normal work, and it errs safe.
- A bare word equal to the folder's name is refused wherever it stands (`pytest -k data`
  in the project), and so is a path in a here-document's body (it errs safe); a quoted
  sentence is one word and passes (`git commit -m "encrypt data at rest"`).
- A comment is no exception: a `#` comment that names the folder by path is refused
  (it errs safe, as a here-document body does).
- A glob whose literal head is a prefix of the folder's path is refused even when it
  could not match inside it (`ls ./*.py`, `ls <project>/*`), and so is a glob word with
  an empty head read from the project root (`find . -path '*/tests/*'`, `ls */`).
- The comma split applies to every word, quoted text included: `git commit -m "fix
  cards,data"` from inside the project is refused.
- A search over an ancestor with a pattern that reaches the folder (`**/data/*`) passes,
  and so does a shell recursion over an ancestor (`grep -r x .`, `find .`, `ls -R`), which
  unlike ripgrep does not skip a git-ignored folder.
- Case is folded on Windows only: a differently cased spelling passes on macOS, whose
  volumes are case-insensitive by default.
- A command run from inside the private folder that does not name it is not seen.

Markers: `[private-data-guard: refused <Tool> - it names <folder>, a private folder of
         project <name> (projects.yaml private_paths). ...]` (deny reason and
         systemMessage), `[private-data-guard degraded: <reason> - run doctor.py]` when
         the guard itself breaks (no decision emitted — harness default flow applies).
"""

import json
import os
import posixpath
import re
import shlex
import sys
import time
from pathlib import Path

# The tools that can name a path; the settings.json matcher names the same set.
GATED_TOOLS = {"Read", "Grep", "Glob", "Edit", "MultiEdit", "Write", "NotebookEdit", "Bash", "PowerShell",
               "Monitor"}
SHELL_TOOLS = {"Bash", "PowerShell", "Monitor"}
_PATH_FIELDS = ("file_path", "path", "notebook_path")

_PROJECTS_YAML = Path(__file__).resolve().parents[3] / "projects.yaml"
_WINDOWS = os.name == "nt"

_GLOB_START_RE = re.compile(r"[*?\[{]")
# A path as a whole: a Git Bash drive at its head, a drive letter, a home form.
_GIT_BASH_DRIVE_RE = re.compile(r"^/(?:cygdrive/)?([A-Za-z])(?=/|$)")
_DRIVE_RE = re.compile(r"^([A-Za-z]):(?=/|$)")
_HOME_PREFIXES = ("${HOME}", "$HOME", "~")
# The same forms inside a command's text, each at a token boundary.
_BOUNDARY = r"""(?:^|(?<=[\s'"=(;|&<>]))"""
_TEXT_GIT_BASH_DRIVE_RE = re.compile(_BOUNDARY + r"/(?:cygdrive/)?([A-Za-z])(?=/|$|[\s'\";|&)>])")
# `x:` and every slash after it (a doubled backslash in a string literal is `x://`)
_TEXT_DRIVE_RE = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z]):/+")
_TEXT_HOME_RE = re.compile(_BOUNDARY + r"(?:\$\{HOME\}|\$HOME|~)(?=/|$|[\s'\";|&)>])")
# The folder as a path in a command: what may follow it.
_ABS_TAIL = r"""(?=$|[/\s'";|&)>])"""
# The shell words that change the directory, and the words that are punctuation.
_CD_WORDS = {"cd", "chdir", "pushd", "set-location", "push-location", "sl"}
_PUNCTUATION = set(";|&()<>")


# ------------------------------------------------------------------ paths

def _home() -> str:
    return str(Path.home()).replace("\\", "/")


def _is_abs(path: str) -> bool:
    """Absolute for this guard on every OS: `/x` or `x:/...` (after normalising)."""
    return path.startswith("/") or bool(_DRIVE_RE.match(path))


def _fold(text: str) -> str:
    return text.casefold() if _WINDOWS else text


def normalize(path: str) -> str:
    """The comparison form of a path (module docstring): one function for both sides."""
    p = str(path).strip().replace("\\", "/")
    for prefix in _HOME_PREFIXES:
        if p == prefix or p.startswith(prefix + "/"):
            p = _home() + p[len(prefix):]
            break
    p = _GIT_BASH_DRIVE_RE.sub(lambda m: m.group(1) + ":", p, count=1)
    p = _DRIVE_RE.sub(lambda m: m.group(1).lower() + ":", p, count=1)
    drive = ""
    if _DRIVE_RE.match(p):
        drive, p = p[:2], p[2:] or "/"
    p = posixpath.normpath(p) if p else p
    if p.startswith("//"):  # posixpath keeps a leading `//`; one is enough here
        p = "/" + p.lstrip("/")
    p = (drive + p).rstrip("/") or "/"
    return _fold(p)


def _join(base: str, path: str) -> str:
    """`path` resolved against `base`, both raw; normalised. An empty `path` is `base`."""
    if not str(path).strip():
        return normalize(base)
    p = normalize(path)
    if _is_abs(p):
        return p
    return normalize(normalize(base) + "/" + str(path).replace("\\", "/"))


def _inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder.rstrip("/") + "/")


# ------------------------------------------------------------------ private folders

def _registered_projects():
    """projects.yaml's projects (project_resolver.load_projects); injectable for tests.
    Empty, before yaml is imported, when the file is missing or never says private_paths."""
    try:
        text = _PROJECTS_YAML.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    if "private_paths" not in text:
        return []
    try:
        from . import project_resolver
    except ImportError:
        import project_resolver
    return list(project_resolver.load_projects().values())


def _items(value) -> list:
    """`private_paths` as a list of non-empty strings: a YAML list or a comma string."""
    if isinstance(value, str):
        raw = value.split(",")
    elif isinstance(value, (list, tuple)):
        raw = [v for v in value if isinstance(v, str)]
    else:
        return []
    return [v.strip() for v in raw if v.strip()]


def private_folders(projects) -> list:
    """One dict per private folder: name, display, folder (normalised absolute), root
    (normalised project path), rel (the folder relative to root, None when outside)."""
    found = []
    for project in projects:
        root_raw = str(project.get("path") or "")
        items = _items(project.get("private_paths"))
        if not root_raw or not items:
            continue
        root = normalize(root_raw)
        for item in items:
            folder = _join(root_raw, item)
            if folder == root:
                continue  # `.` would make the whole project private: not what a list of folders means
            absolute = _is_abs(normalize(item))
            display = item if absolute else str(Path(root_raw) / item)
            rel = folder[len(root.rstrip("/")) + 1:] if _inside(folder, root) else None
            found.append({"name": project.get("name") or "?", "display": display, "folder": folder,
                          "root": root, "rel": rel})
    return found


# ------------------------------------------------------------------ decisions

def _literal_head(pattern: str) -> str:
    m = _GLOB_START_RE.search(pattern)
    return pattern[:m.start()] if m else pattern


def _file_targets(tool: str, tool_input: dict, cwd: str) -> list:
    """Every normalised path a file tool names."""
    targets = []
    for field in _PATH_FIELDS:
        value = tool_input.get(field)
        if isinstance(value, str) and value.strip():
            targets.append(_join(cwd, value))
    pattern_field = {"Glob": "pattern", "Grep": "glob"}.get(tool)
    pattern = tool_input.get(pattern_field) if pattern_field else None
    if isinstance(pattern, str) and pattern.strip():
        base = tool_input.get("path")
        base = base if isinstance(base, str) and base.strip() else cwd
        # an absolute head stands alone; a relative one goes under the search root (an empty
        # head is the root itself: a search run inside the folder)
        targets.append(_join(_join(cwd, base), _literal_head(pattern)))
    return targets


def normalize_command(command: str) -> str:
    """A command's text in comparison form, at text level (no normpath over a command)."""
    text = command.replace("\\", "/")
    text = _TEXT_HOME_RE.sub(lambda m: _home(), text)
    text = _TEXT_GIT_BASH_DRIVE_RE.sub(lambda m: m.group(1).lower() + ":", text)
    text = _TEXT_DRIVE_RE.sub(lambda m: m.group(1).lower() + ":/", text)
    text = re.sub(r"(?<!:)/{2,}", "/", text)
    return _fold(text)


def shell_words(command: str) -> list:
    """The command's shell words, quoting honoured (a quoted string is one word), with
    `;|&()<>` as their own words. A backslash is no escape (a Windows path keeps it).
    Nothing is a comment: a comment's words are checked too (fix round 2, it errs safe).
    An unbalanced quote falls back to a whitespace split, each word's quote and backtick
    characters stripped from its ends."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";|&()<>")
    lexer.whitespace_split = True
    lexer.escape = ""
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return [w.strip("\"'`") for w in command.split()]


def _command_dirs(words: list, cwd: str) -> list:
    """The hook's cwd and the target word of each cd/pushd/Set-Location word, in order,
    each resolved against the one before."""
    current = normalize(cwd)
    dirs = [current]
    for i, word in enumerate(words):
        if word.lower() not in _CD_WORDS:
            continue
        rest = words[i + 1:]
        if rest and rest[0].lower() in ("-path", "-literalpath"):
            rest = rest[1:]
        if rest and rest[0] and not rest[0].startswith("-") and rest[0] not in _PUNCTUATION:
            current = _join(current, rest[0])
            dirs.append(current)
    return dirs


def _candidates(words: list, names: set) -> list:
    """The words read as paths: each word, the value of its `NAME=value` form and its
    comma-separated parts (PowerShell lists), when it is a private folder's name exactly,
    starts with `./`, `../`, `~`, `$HOME`, a drive or `/`, holds a slash, or is a glob
    with a literal head (`da*`; a bare `*.py` is not read)."""
    found = []
    for word in words:
        parts = [word]
        if "=" in word:
            parts.append(word.split("=", 1)[1])
        for part in list(parts):
            if "," in part:
                parts.extend(part.split(","))
        for part in parts:
            if not part or part in _PUNCTUATION:
                continue
            flat = part.replace("\\", "/")
            glob = _GLOB_START_RE.search(flat)
            if (_fold(flat.rstrip("/")) in names or "/" in flat or flat.startswith(("~", "$HOME", "${HOME}"))
                    or _DRIVE_RE.match(flat) or (glob and glob.start() > 0)):
                found.append(part)
    return found


def _word_hit(word: str, dirs: list, f: dict) -> bool:
    """True when the word, resolved against any of the directories, is the folder or
    inside it; a word with a glob character by its literal head, which also hits when
    the folder's path starts with it (`data*`, `da*`)."""
    m = _GLOB_START_RE.search(word)
    for d in dirs:
        if m is None:
            if _inside(_join(d, word), f["folder"]):
                return True
            continue
        head = _join(d, word[:m.start()])
        if _inside(head, f["folder"]) or f["folder"].startswith(head):
            return True
    return False


def _shell_hit(command: str, cwd: str, folders: list):
    text = normalize_command(command)
    for f in folders:
        if re.search(re.escape(f["folder"]) + _ABS_TAIL, text):
            return f
    words = shell_words(command)
    dirs = _command_dirs(words, cwd)
    names = {f["rel"] for f in folders if f["rel"]}
    for word in _candidates(words, names):
        for f in folders:
            if _word_hit(word, dirs, f):
                return f
    return None


def evaluate(tool: str, tool_input: dict, cwd: str, folders: list):
    """The private folder the call names, or None."""
    if not folders:
        return None
    if tool in SHELL_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str) or not command:
            return None
        return _shell_hit(command, cwd, folders)
    for target in _file_targets(tool, tool_input, cwd):
        for f in folders:
            if _inside(target, f["folder"]):
                return f
    return None


def _marker(tool: str, f: dict) -> str:
    return (f"[private-data-guard: refused {tool} - it names {f['display']}, a private folder of project "
            f"{f['name']} (projects.yaml private_paths). Work on fake data instead; the user's data never "
            f"enters the conversation.]")


# ------------------------------------------------------------------ hook

def _degraded_text(e: Exception) -> str:
    return f"[private-data-guard degraded: {type(e).__name__} - run doctor.py]"


def _hook_state():
    try:
        from .memory import hook_state
    except ImportError:
        from memory import hook_state
    return hook_state


def _log(session_id: str, outcome: str, reason: str, t0: float):
    """Best-effort: the import error, or None. Logging never decides anything."""
    try:
        _hook_state().log_event("private_data_guard", session_id, "invocation", outcome,
                                reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return None
    except Exception as e:
        return e


def main() -> int:
    t0 = time.time()
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:
        return 0  # unparseable hook payload — nothing sane to do, fail open
    if not isinstance(data, dict):
        return 0
    tool = data.get("tool_name")
    if tool not in GATED_TOOLS or data.get("hook_event_name") not in ("PreToolUse", None):
        return 0
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]
    try:
        tool_input = data.get("tool_input") or {}
        if not isinstance(tool_input, dict):
            return 0
        folders = private_folders(_registered_projects())
        hit = evaluate(tool, tool_input, str(data.get("cwd") or os.getcwd()), folders) if folders else None
    except Exception as e:
        _log(session_id, "degraded", type(e).__name__, t0)
        print(json.dumps({"systemMessage": _degraded_text(e)}))
        return 0
    if hit is None:
        return 0  # nearly every tool call ends here; not logged
    marker = _marker(tool, hit)
    log_error = _log(session_id, "fired", tool, t0)
    print(json.dumps({
        "systemMessage": marker if log_error is None else f"{marker} {_degraded_text(log_error)}",
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": marker,
        },
    }))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
