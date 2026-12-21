"""
Tool: Rm Guard (PreToolUse + PermissionRequest hook — SIMP-D1-206)
Purpose: Refuse at once a delete Claude Code would stop to ask the user about.
         Claude Code's built-in delete check asks about some `rm` commands in every
         permission mode, bypass included; a background agent then waits unseen until
         the user answers (5.1 hours on 2026-11-05, SIMP-D1-205). A deny comes back in
         under a second, so the agent rewrites the command and carries on.

One entry point reads the hook JSON on stdin and branches on `hook_event_name`.

PreToolUse (Bash and Monitor; Monitor's `command` is read as Bash's). A cheap
pre-filter (`rm`/`rmdir` as a word somewhere in the text) runs before anything
heavy is imported. Line continuations are joined, the command is split on `;`,
`&&`, `||`, `|`, `&` and newlines (outside quotes, `$( )`, backticks and `( )`),
and a command is denied, in every permission mode, when an `rm` or `rmdir` command
word (also after `sudo`, `env`, `command`, `nohup`, `time`, `exec`, and as the
command of `xargs` or `find -exec`) has:
- `variable-glob`: a target with `*`, `?` or `[`, or a trailing `/`, anywhere after
  a shell variable or a command substitution (`$D/*.tsx`, `${D}/`, `"$D"/*`);
- `protected-target`: a target `/`, `/*`, `~`, `~/`, `$HOME`, `${HOME}`, `.`, `./`,
  `..`, `../`, `*` or `.*`;
- `working-folder`: a literal target (after `~`/`$HOME` expansion) that is the
  hook input's `cwd`, the folder a `cd` in the command moved to, or a parent of either;
- `mount-root`: a literal target that is a mount root or one of Claude Code's
  mounted-drive paths (memory SIMP-M-D1-257): `/mnt/<name>`, `/mnt/<letter>/<name>`;
  `/media` and `/run/media` down to `<user>/<drive>/<name>`; `/Volumes/<drive>/<name>`;
  `/System/Volumes/<volume>/<name>`; each placeholder one path segment, deeper passes;
- a target `<folder>/*` or `<folder>/.*` is read as removing `<folder>`: the folder
  goes through the protected, working-folder and mount checks;
- `rm-in-subshell`: an `rm` inside `$( )`, backticks or `( )`;
- `rm-in-shell-string`: an `rm` inside a `bash -c`/`sh -c` string or `eval`;
- `several-cd`: an `rm` in a command that runs `cd` more than once.
Everything else passes (`skipped`), including any command with no `rm`/`rmdir`
command word (`grep rm`, `git rm --cached x`, `npm run rm`, `cat rm.txt`).

PermissionRequest (Bash and Monitor). Runs when Claude Code is about to ask the
user. With `permission_mode` `bypassPermissions` the prompt is answered with a deny
(nobody may be watching a bypass session, and a background agent would wait); in
every other mode, or with no mode, it prints nothing and the user is asked as
before. Every PermissionRequest is logged with its mode and tool.

Fail-open OUTER, as pip_guard: a crashed decision prints a degraded marker and
exits 0 with no decision. Logging is best-effort and decides nothing: when hook_state
cannot be imported the decision is still made and printed, with the degraded marker
in its systemMessage.

Accepted limitations (mistakes-not-adversaries — the actor guarded is a
forgetful agent, not an attacker):
- Aliases, functions and scripts that delete are not seen.
- A glob inside a literal folder is allowed (`rm -f build/*.o`, `rm -rf build/*` for a
  `build` that is no protected, working or mount folder).
- The parser is a shell approximation: `case` arms and arithmetic are not modelled;
  a here-document's body is skipped as data (one inside `$( )` is not).

Markers: `[rm-guard: denied '<segment>' — <why>]` (PreToolUse deny reason),
         `[rm-guard: refused the prompt for '<command>' — …]` (PermissionRequest deny),
         `[rm-guard degraded: <reason> — run doctor.py]` when the guard itself
         breaks (no decision emitted — harness default flow applies).
"""

import json
import os
import re
import sys
import time
from pathlib import Path

# The tools whose `command` is a Bash command; the settings.json matchers name the same set.
GATED_TOOLS = {"Bash", "Monitor"}

# Runs on every shell call before anything heavy is imported; a miss exits silently.
_PREFILTER_RE = re.compile(r"\brm(?:dir)?\b")

# An unescaped backslash at a line end joins its lines (the last of an odd run).
_CONTINUATION_RE = re.compile(r"(?<!\\)((?:\\\\)*)\\\r?\n")

_RM_NAMES = {"rm", "rmdir"}
_SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
# Tokens that may precede a command head; the launchers among them take flags.
_CMD_PREFIX = {"{", "!", "if", "then", "else", "elif", "do", "while", "until"}
_LAUNCHERS = {"sudo", "env", "command", "nohup", "time", "exec"}
# Launcher flags that consume the next token as their value
_LAUNCHER_ARG_OPTS = {
    "sudo": {"-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U", "-T"},
    "env": {"-u", "-C", "-S", "--unset", "--chdir", "--split-string"},
    "exec": {"-a"},
}
_XARGS_ARG_OPTS = {"-I", "-n", "-P", "-d", "-L", "-E", "-s", "-a", "--max-args", "--max-procs",
                   "--delimiter", "--max-lines", "--eof", "--max-chars", "--arg-file"}
_FIND_EXEC = {"-exec", "-execdir", "-ok", "-okdir"}
_ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# Redirections: an operator alone consumes the next token; one with its target consumes nothing more.
_REDIRECT_BARE_RE = re.compile(r"^([0-9]*>>?|[0-9]*<|&>>?|>\|)$")
_REDIRECT_SELF_RE = re.compile(r"^([0-9]*>>?&[0-9-]+|[0-9]*>>?[^&>\s]\S*|[0-9]*<\S+|&>>?\S+)$")

_GLOB_CHARS = "*?["
_PROTECTED = {"/", "/*", "~", "~/", "$HOME", "${HOME}", ".", "./", "..", "../", "*", ".*"}
_HOME_PREFIXES = ("${HOME}", "$HOME", "~")
# Claude Code's mounted-drive paths (memory SIMP-M-D1-257): each root and up to this many
# path segments below it (`/media/<user>/<drive>/<name>`); deeper paths pass. Under a
# one-letter `/mnt/<letter>` one more segment counts (`/mnt/c/<name>`).
_MOUNT_DEPTHS = {("mnt",): 1, ("media",): 3, ("run", "media"): 3, ("Volumes",): 2,
                 ("System", "Volumes"): 2}
# A trailing `/*` or `/.*` empties the folder before it, which Claude Code reads as removing it.
_FOLDER_GLOBS = ("/*", "/.*")

WHY = {
    "variable-glob": "a wildcard or trailing slash after a variable",
    "protected-target": "a delete of the root, the home or the working folder",
    "working-folder": "a delete of the working folder or a folder above it",
    "mount-root": "a delete of a drive or its mount folder",
    "rm-in-subshell": "a delete inside a subshell",
    "rm-in-shell-string": "a delete inside a bash -c, sh -c or eval string",
    "several-cd": "a delete in a command that runs cd more than once",
}
# The two lines of advice both events give.
ADVICE = (
    "Claude Code would stop to ask the user about this delete, even in bypass mode. Delete only files you "
    "name in full (`rm -f dir/a.tsx dir/b.tsx`): never a wildcard or trailing slash after a variable, never "
    "the working folder or above, one `cd` per command, no subshell around a delete.\n"
    "Or leave scratch files where they are."
)


# ------------------------------------------------------------------ parsing

def _balanced(text: str, i: int):
    """The body of a `(` whose inside starts at i, and the index after its `)`."""
    depth, j, n = 1, i, len(text)
    while j < n:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "'":
            k = text.find("'", j + 1)
            j = n if k < 0 else k + 1
            continue
        if ch == '"':
            j += 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            j += 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[i:j], j + 1
        j += 1
    return text[i:], n


def _backtick(text: str, i: int):
    """The body of a backtick substitution whose inside starts at i, and the index after it."""
    j, n = i, len(text)
    while j < n:
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == "`":
            return text[i:j], j + 1
        j += 1
    return text[i:], n


def _heredoc_start(text: str, i: int):
    """A here-document operator at i (`<<WORD`, `<<-'WORD'`): the index after its
    delimiter word, the delimiter with its quotes removed, and whether tabs are stripped."""
    j, n = i + 2, len(text)
    strip_tabs = j < n and text[j] == "-"
    j += 1 if strip_tabs else 0
    while j < n and text[j] in " \t":
        j += 1
    k = j
    while k < n and not text[k].isspace() and text[k] not in ";|&<>()":
        k += 1
    return k, _value(text[j:k]), strip_tabs


def _skip_heredocs(text: str, pos: int, heredocs: list) -> int:
    """The index after the bodies of the pending here-documents, which start at pos."""
    n = len(text)
    for delimiter, strip_tabs in heredocs:
        while pos < n:
            end = text.find("\n", pos)
            end = n if end < 0 else end
            line = text[pos:end].rstrip("\r")
            pos = end + 1
            if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                break
    return min(pos, n)


def _lex(text: str):
    """Split a command into segments. Returns (segments, nested): each segment is
    (raw text, [raw words]) with quotes kept in the words; nested holds
    (segment index, body) for every `$( )`, backtick and `( )` body at this level.
    A here-document's body is data: it is skipped, not split."""
    segments, words, cur, nested, heredocs = [], [], [], [], []
    start, i, n = 0, 0, len(text)

    def end_word():
        if cur:
            words.append("".join(cur))
            cur.clear()

    def end_seg(stop):
        end_word()
        if words:
            segments.append((text[start:stop].strip(), list(words)))
            words.clear()

    while i < n:
        ch = text[i]
        if ch == "\\":
            cur.append(text[i:i + 2])
            i += 2
        elif ch == "'":
            k = text.find("'", i + 1)
            k = n if k < 0 else k + 1
            cur.append(text[i:k])
            i = k
        elif ch == '"':
            j, buf = i + 1, ['"']
            while j < n and text[j] != '"':
                if text[j] == "\\":
                    buf.append(text[j:j + 2])
                    j += 2
                elif text.startswith("$(", j):
                    body, k = _balanced(text, j + 2)
                    nested.append((len(segments), body))
                    buf.append(text[j:k])
                    j = k
                elif text[j] == "`":
                    body, k = _backtick(text, j + 1)
                    nested.append((len(segments), body))
                    buf.append(text[j:k])
                    j = k
                else:
                    buf.append(text[j])
                    j += 1
            buf.append('"')
            cur.append("".join(buf))
            i = j + 1
        elif text.startswith("$(", i) or ch == "(":
            body, k = _balanced(text, i + (2 if ch == "$" else 1))
            nested.append((len(segments), body))
            cur.append(text[i:k])
            i = k
        elif text.startswith("${", i):
            k = text.find("}", i)
            k = n if k < 0 else k + 1
            cur.append(text[i:k])
            i = k
        elif ch == "`":
            body, k = _backtick(text, i + 1)
            nested.append((len(segments), body))
            cur.append(text[i:k])
            i = k
        elif ch == "#" and not cur:
            k = text.find("\n", i)
            i = n if k < 0 else k
        elif text.startswith("<<", i) and not text.startswith("<<<", i):
            end_word()
            k, delimiter, strip_tabs = _heredoc_start(text, i)
            if delimiter:
                heredocs.append((delimiter, strip_tabs))
            i = k
        elif ch == "\n" and heredocs:
            end_seg(i)
            i = _skip_heredocs(text, i + 1, heredocs)
            heredocs.clear()
            start = i
        elif text.startswith("&&", i) or text.startswith("||", i):
            end_seg(i)
            i += 2
            start = i
        elif ch in ";|\n" or (ch == "&" and not (cur and cur[-1][-1:] in "<>")
                                and not text.startswith(">", i + 1)):
            end_seg(i)
            i += 1
            start = i
        elif ch.isspace():
            end_word()
            i += 1
        else:
            cur.append(ch)
            i += 1
    end_seg(n)
    return segments, nested


def _value(raw: str) -> str:
    """A word as the command receives it: quotes removed, backslash escapes undone
    (variables and substitutions are left as written)."""
    out, quote, i, n = [], None, 0, len(raw)
    while i < n:
        ch = raw[i]
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                out.append(ch)
        elif ch == "\\" and i + 1 < n and (quote is None or raw[i + 1] in '"\\$`'):
            out.append(raw[i + 1])
            i += 1
        elif ch in "'\"" and quote is None:
            quote = ch
        elif ch == '"' and quote == '"':
            quote = None
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _base(word: str) -> str:
    """Lower-cased last path component with a trailing `.exe` removed."""
    name = word.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
    return name[:-4] if name.endswith(".exe") else name


def _commands(words: list):
    """Yield (name, raw args) for each command a segment runs: its head after the
    prefixes and launchers, and the command `xargs` or `find -exec` runs."""
    vals = [_value(w) for w in words]
    i, n = 0, len(words)
    while i < n:
        v = vals[i]
        if v in _CMD_PREFIX or _ASSIGNMENT_RE.match(v):
            i += 1
            continue
        if v in _LAUNCHERS or _base(v) == "env":
            name = "env" if _base(v) == "env" else v
            i += 1
            if name == "command" and i < n and vals[i] in ("-v", "-V"):
                return  # a lookup, not a run
            opts = _LAUNCHER_ARG_OPTS.get(name, set())
            while i < n and vals[i].startswith("-") and vals[i] != "-":
                i += 2 if vals[i] in opts else 1
            continue
        break
    if i >= n:
        return
    name = _base(vals[i])
    yield name, words[i + 1:]
    if name == "xargs":
        j = i + 1
        while j < n and vals[j].startswith("-"):
            j += 2 if vals[j] in _XARGS_ARG_OPTS else 1
        yield from _commands(words[j:])
    elif name == "find":
        j = i + 1
        while j < n:
            if vals[j] in _FIND_EXEC:
                k = j + 1
                while k < n and vals[k] not in (";", "+"):
                    k += 1
                yield from _commands(words[j + 1:k])
                j = k
            j += 1


def _shell_string(name: str, args: list):
    """The code a `bash -c`/`sh -c` string or an `eval` runs, else None."""
    vals = [_value(a) for a in args]
    if name == "eval":
        return " ".join(vals)
    if name in _SHELLS:
        for j, v in enumerate(vals):
            if v.startswith("--"):
                continue  # --login, --norc …
            if not v.startswith("-"):
                return None  # a script file
            if "c" in v[1:]:
                return vals[j + 1] if j + 1 < len(vals) else None
    return None


def _runs_rm(text: str, depth: int = 0) -> bool:
    """Does this code run `rm`/`rmdir` anywhere: a command word, a nested body or a shell string?"""
    if depth > 10 or not _PREFILTER_RE.search(text):
        return False
    segments, nested = _lex(text)
    for _, words in segments:
        for name, args in _commands(words):
            if name in _RM_NAMES:
                return True
            code = _shell_string(name, args)
            if code is not None and _runs_rm(code, depth + 1):
                return True
    return any(_runs_rm(body, depth + 1) for _, body in nested)


# ------------------------------------------------------------------ targets

def _home() -> str:
    return str(Path.home())


def _expand_home(path: str) -> str:
    for prefix in _HOME_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return _home() + path[len(prefix):]
    return path


def _key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def _is_dynamic(text: str) -> bool:
    return "$" in text or "`" in text


def _absolute(path: str) -> bool:
    """A path the shell reads from the root: also `/mnt` on Windows, where Python 3.13
    no longer calls a path without a drive absolute."""
    return os.path.isabs(path) or path.startswith(("/", "\\"))


def _targets(args: list):
    """(raw, value) of each target: arguments after the options, with redirections
    and anything after a closing brace or a comment dropped."""
    out, i, options = [], 0, True
    while i < len(args):
        raw = args[i]
        if raw in ("}", ")") or raw.startswith("#"):
            break
        if _REDIRECT_BARE_RE.match(raw):
            i += 2
            continue
        if _REDIRECT_SELF_RE.match(raw):
            i += 1
            continue
        value = _value(raw)
        if options and value == "--":
            options = False
        elif options and value.startswith("-") and value != "-":
            pass
        else:
            out.append((raw, value))
        i += 1
    return out


def _is_mount_path(path: str) -> bool:
    """Is this absolute path a mount root or one of Claude Code's mounted-drive paths?"""
    parts = [os.path.normcase(part) for part in path.replace("\\", "/").split("/") if part]
    for root, depth in _MOUNT_DEPTHS.items():
        root = tuple(os.path.normcase(part) for part in root)
        if tuple(parts[:len(root)]) != root:
            continue
        if root == (os.path.normcase("mnt"),) and len(parts) > 1 and len(parts[1]) == 1:
            depth += 1
        if len(parts) - len(root) <= depth:
            return True
    return False


def _literal_reason(path: str, folders: list):
    """Why Claude Code would ask about this literal path (home already expanded), else None."""
    if not _absolute(path):
        if not folders or folders[-1] is None:
            return None
        path = os.path.join(folders[-1], path)
    target = _key(path)
    for folder in folders:
        if folder is None:
            continue
        here = _key(folder)
        if here == target or here.startswith(target.rstrip(os.sep) + os.sep):
            return "working-folder"
    if _is_mount_path(os.path.normpath(path)):
        return "mount-root"
    return None


def _target_reason(raw: str, value: str, folders: list):
    """Why Claude Code would ask about this target, else None. folders: the hook's
    cwd and the folder a cd moved to (absolute, when known)."""
    if value in _PROTECTED:
        return "protected-target"
    first = min((k for k in (raw.find("$"), raw.find("`")) if k >= 0), default=-1)
    if first >= 0 and (any(c in raw[first:] for c in _GLOB_CHARS) or value.endswith("/")):
        return "variable-glob"
    if _is_dynamic(_expand_home(value)):
        return None  # a variable with a literal tail ($HOME/x is read as the home path)
    if any(c in value for c in _GLOB_CHARS):
        tail = next((t for t in _FOLDER_GLOBS if value.endswith(t)), None)
        folder = value[:-len(tail)] or "/" if tail else None
        if folder is None or any(c in folder for c in _GLOB_CHARS):
            return None  # a glob inside a literal folder (`build/*.o`)
        if folder in _PROTECTED:
            return "protected-target"
        return _literal_reason(_expand_home(folder), folders)
    return _literal_reason(_expand_home(value), folders)


def _cd_dir(args: list, current):
    """The folder a `cd` moves to, or None when it is not a literal path."""
    vals = [_value(a) for a in args if not _value(a).startswith("-")]
    if not vals:
        return _home()
    path = _expand_home(vals[0])
    if _is_dynamic(path) or current is None and not _absolute(path):
        return None
    return os.path.normpath(path if _absolute(path) else os.path.join(current, path))


def evaluate(command: str, cwd: str):
    """Decide a whole command. Returns (reason, segment) for the first delete
    Claude Code would ask about, else None."""
    command = _CONTINUATION_RE.sub(r"\1 ", command)
    segments, nested = _lex(command)
    cwd = os.path.abspath(cwd)

    for index, body in nested:
        if _runs_rm(body):
            return "rm-in-subshell", segments[index][0] if index < len(segments) else body

    current, cds, first_rm = cwd, 0, None
    for raw_segment, words in segments:
        for name, args in _commands(words):
            if name == "cd":
                cds += 1
                current = _cd_dir(args, current)
                continue
            code = _shell_string(name, args)
            if code is not None and _runs_rm(code):
                return "rm-in-shell-string", raw_segment
            if name not in _RM_NAMES:
                continue
            if first_rm is None:
                first_rm = raw_segment
            folders = [cwd] if current == cwd else [cwd, current]
            for raw, value in _targets(args):
                reason = _target_reason(raw, value, folders)
                if reason:
                    return reason, raw_segment
    if first_rm is not None and cds > 1:
        return "several-cd", first_rm
    return None


# ------------------------------------------------------------------ hook

def _degraded(e: Exception) -> None:
    print(json.dumps({"systemMessage": _degraded_text(e)}))


def _hook_state():
    try:
        from .memory import hook_state
    except ImportError:
        from memory import hook_state
    return hook_state


def _logger():
    """(hook_state, None), or (None, the import error): logging never decides anything."""
    try:
        return _hook_state(), None
    except Exception as e:
        return None, e


def _degraded_text(e: Exception) -> str:
    return f"[rm-guard degraded: {type(e).__name__} — run doctor.py]"


def _pre_tool_use(data: dict, session_id: str, t0: float) -> int:
    if data.get("tool_name") not in GATED_TOOLS:
        return 0
    command = (data.get("tool_input") or {}).get("command") or ""
    if not _PREFILTER_RE.search(command):
        return 0  # every shell call passes here; not logged
    hook_state, log_error = _logger()

    def _done(outcome: str, reason: str = "") -> int:
        if hook_state is not None:
            hook_state.log_event("rm_guard", session_id, "invocation", outcome,
                                 reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    try:
        decision = evaluate(command, data.get("cwd") or ".")
    except Exception as e:
        _degraded(e)
        return _done("degraded", type(e).__name__)
    if decision is None:
        if log_error is not None:
            _degraded(log_error)
        return _done("skipped", "allowed")
    reason, segment = decision
    marker = f"[rm-guard: denied '{segment[:80]}' — {WHY[reason]}]"
    print(json.dumps({
        "systemMessage": marker if log_error is None else f"{marker} {_degraded_text(log_error)}",
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"{marker} {ADVICE}",
        },
    }))
    return _done("fired", reason)


def _permission_request(data: dict, session_id: str, t0: float) -> int:
    tool = data.get("tool_name") or ""
    mode = data.get("permission_mode") or ""
    hook_state, log_error = _logger()
    logged = f"{mode or 'no-mode'}:{tool or 'no-tool'}"

    def _done(outcome: str) -> int:
        if hook_state is not None:
            hook_state.log_event("rm_guard", session_id, "permission_request", outcome,
                                 reason=logged, duration_ms=int((time.time() - t0) * 1000))
        return 0

    if tool not in GATED_TOOLS or mode != "bypassPermissions":
        if log_error is not None:
            _degraded(log_error)
        return _done("skipped")
    try:
        command = str((data.get("tool_input") or {}).get("command") or "")[:200]
        message = (f"[rm-guard: refused the prompt for '{command}' — in bypass mode nobody may be "
                   f"there to answer] {ADVICE}")
    except Exception as e:
        _degraded(e)
        return _done("degraded")
    out = {"hookSpecificOutput": {
        "hookEventName": "PermissionRequest",
        "decision": {"behavior": "deny", "message": message},
    }}
    if log_error is not None:
        out["systemMessage"] = _degraded_text(log_error)
    print(json.dumps(out))
    return _done("fired")


def main() -> int:
    t0 = time.time()
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:
        return 0  # unparseable hook payload — nothing sane to do, fail open
    if not isinstance(data, dict):
        return 0
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]
    event = data.get("hook_event_name")
    if event == "PermissionRequest":
        return _permission_request(data, session_id, t0)
    if event in ("PreToolUse", None):
        return _pre_tool_use(data, session_id, t0)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
