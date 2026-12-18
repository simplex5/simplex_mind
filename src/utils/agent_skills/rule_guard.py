"""
Tool: Rule Guard (PreToolUse hook — SIMP-D2-223)
Purpose: Refuse a main-session call that a rule file under docs/rules/ governs until
         the session has read that file. CLAUDE.md keeps only what applies to every
         reply and sends the rest to rule files through its Rule index; the index is
         an instruction, and nothing else notices a command run without its file.

Fires on Bash/PowerShell/Monitor (the `command` text), Agent (`subagent_type`) and
Write/Edit/MultiEdit (`file_path`); the settings.json matcher names the same set
(GATED_TOOLS). RULES is the only place triggers live. Decision, per call:

- A subagent's call (the payload has `agent_type`) is never refused and is logged
  `skipped`, `subagent`.
- A call that matches no trigger exits silently, logs nothing and opens no database
  (it runs on every shell call).
- Every matched rule file that is not on disk (a branch without docs/rules/) is
  skipped; all of them missing logs `skipped`, `rule-file-missing`.
- A matched file counts as read when evidence_capture recorded a whole Read of it this
  session (hook_state RULE_READ_HOOK + ":" + the rule id, one row per file) at or after the session's latest SessionStart:
  the newest hooks.db `session_digest`/`session_start`/`recorded` row of the session
  that is no resume (a compaction drops the file's text from context; a resume
  reloads it), else the SessionStart stamp, else any recorded read counts. Every file
  read -> allowed, silent, `allowed`/`read`.
- Otherwise the call is DENIED, naming every unread file, every time (RULING
  2026-11-29: refused until read, no second-try pass); logged `denied`, reason the
  rule ids. The way out is always one whole Read of the named file.

Command triggers are matched on the command with heredoc bodies, PowerShell
here-strings and quoted strings removed, so a trigger in a commit message, a
`--note "..."` or a heredoc body does not fire (the approach of evidence_capture's
is_commit). A quoted string that is a script, simplex or Python path is kept as one
word (`"C:/my brain/venv/Scripts/python.exe" "C:/my brain/.../ticket_merge.py"`). A
script trigger fires only on a run of the script (fix round 1): its whole file name is
the first argument of a Python interpreter word (python, python3, py, or a path ending
in one) or of a shell variable run as the command (`$P`, `"$P"`, `${P}`), or a simple
command's first word; leading wrappers are looked through (fix round 2): `timeout
[options] <duration>`, `uv run [options]`, `env [options] [VAR=value]`, bare VAR=value
words, `nice`, `time`, `winpty`. `git add`, `grep`, `ruff`, `echo` or a pytest path
naming it is no run. `python -m simplex_cli[.<x>]` counts as the `simplex` command for
the simplex triggers. The decision itself is `decide()`, which agent_guard also asks
(`unread_rule_files`) before it logs a launch this hook will refuse (fix round 2). The
brain-push trigger uses push_guard's
parser on the command with heredocs removed (its tokenizer honours quotes itself).

Fail-open: any crash prints `[rule-guard degraded: <ExceptionType>]`, logs
`degraded` and exits 0 with no decision.

Accepted limitations (mistakes-not-adversaries):
- A guarded script run as a module (`python -m memory.memory_sweep`), through a
  wrapper not listed above (`xargs`, `sh -c "..."`, `nohup`'s own options), through
  another script, or under an alias is not seen.
- `python -m simplex_cli` is read as `simplex` only when its flags before `-m` take
  no value (`python -X utf8 -m simplex_cli ...` is not).
- A read made in the same second as a later compaction still counts.

Markers: `[rule-guard: read <rule file>[, <rule file>...] first]` (deny),
         `[rule-guard degraded: <ExceptionType>]` when the guard itself breaks.
"""

import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from ._common import REPO_ROOT as _REPO_ROOT, connect_db
except ImportError:
    from _common import REPO_ROOT as _REPO_ROOT, connect_db

HOOK = "rule_guard"
SHELL_TOOLS = {"Bash", "PowerShell", "Monitor"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit"}
# Every tool a trigger reads; the settings.json matcher must name each.
GATED_TOOLS = SHELL_TOOLS | WRITE_TOOLS | {"Agent"}


# ------------------------------------------------------------------ triggers

def _simplex(subcommand: str):
    """`simplex <subcommand words>`, with an optional path and `.exe` before simplex."""
    words = r"\s+".join(re.escape(w) for w in subcommand.split())
    return re.compile(r"(?:^|(?<=[\s;&|(]))(?:[^\s;&|()'\"]*[/\\])?simplex(?:\.exe)?\s+" + words
                      + r"(?![\w-])", re.I)


# A simple command ends at these (the text has its quoted strings removed already).
_SIMPLE_SPLIT_RE = re.compile(r"&&|\|\||[;|\n&(){}]")
# Words that may stand before a command's head
_HEAD_PREFIXES = {"!", "if", "then", "else", "elif", "do", "while", "until", "time", "sudo", "env",
                  "nohup", "exec", "command"}
_ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_PYTHON_RE = re.compile(r"^(?:python[\d.]*|py)(?:\.exe)?$", re.I)
# python flags that take the next word as their value
_PY_VALUE_FLAGS = {"-X", "-W"}
# Wrappers that run the rest of the simple command (fix round 2): their options that
# take the next word as their value
_WRAPPER_VALUE_OPTS = {
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "nice": {"-n", "--adjustment"},
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"},
    "winpty": set(),
    "time": {"-f", "--format", "-o", "--output"},
}
_UV_RUN_VALUE_OPTS = {"--with", "--with-editable", "--with-requirements", "--python", "-p", "--project",
                      "--directory", "--env-file", "--extra", "--group", "--only-group", "--index",
                      "--index-url", "--extra-index-url", "--default-index", "-i", "-f", "--find-links",
                      "--package", "--script", "--cache-dir", "--config-file"}
# A shell variable expanded as the command (`$P`, `${P}`; a quoted one is kept by _keep_path)
_VARIABLE_RE = re.compile(r"^\$(?:[A-Za-z_]\w*|\{[A-Za-z_]\w*\})$")


def _file_name(word: str) -> str:
    return re.split(r"[/\\]", word)[-1]


def _skip_options(words: list, i: int, value_opts: set) -> int:
    """The index after the options starting at words[i] (a `--` ends them)."""
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "--":
            return i + 1
        i += 2 if words[i] in value_opts else 1
    return i


def _command_head(words: list) -> int:
    """The index of a simple command's head: after the prefixes (`if`, `!`, `sudo`, ...),
    bare VAR=value words and the wrappers that run the rest of the command (fix round
    2): `timeout [options] <duration>`, `uv run [options]`, `env [options] [VAR=value]`,
    `nice [options]`, `time`, `winpty`."""
    i = 0
    while i < len(words):
        word = words[i]
        name = _file_name(word).lower()
        name = name[:-4] if name.endswith(".exe") else name
        if word in _HEAD_PREFIXES - {"time", "env"} or _ASSIGNMENT_RE.match(word):
            i += 1
        elif name in _WRAPPER_VALUE_OPTS:
            i = _skip_options(words, i + 1, _WRAPPER_VALUE_OPTS[name])
            if name == "timeout" and i < len(words):
                i += 1                                 # the duration
        elif name == "uv" and i + 1 < len(words) and words[i + 1] == "run":
            i = _skip_options(words, i + 2, _UV_RUN_VALUE_OPTS)
        else:
            return i
    return i


def _run_scripts(live: str):
    """The file name of each script the live text runs: the first argument of a Python
    interpreter word (python, python3, py, or a path ending in one, `.exe` or not) or of
    a shell variable expanded as the command (`$P x.py`), or a script that is itself a
    simple command's first word; each after any wrapper (_command_head)."""
    for simple in _SIMPLE_SPLIT_RE.split(live):
        words = simple.split()
        i = _command_head(words)
        if i >= len(words):
            continue
        if _VARIABLE_RE.match(words[i]):
            if i + 1 < len(words):
                yield _file_name(words[i + 1])
            continue
        if not _PYTHON_RE.match(_file_name(words[i])):
            yield _file_name(words[i])
            continue
        i += 1
        while i < len(words) and words[i].startswith("-"):
            if words[i] in ("-m", "-c"):
                break                                  # a module or a code string: no script
            i += 2 if words[i] in _PY_VALUE_FLAGS else 1
        else:
            if i < len(words):
                yield _file_name(words[i])


class _Script:
    """A run of a script file named `name` (a regex, without `.py`): the whole file name,
    so test_memory_sweep.py is not memory_sweep.py. A mention (git add, grep, ruff, a
    pytest path) is no run (fix round 1, SIMP-D2-223)."""

    def __init__(self, name: str):
        self.name_re = re.compile(name + r"\.py", re.I)

    def search(self, live: str) -> bool:
        return any(self.name_re.fullmatch(name) for name in _run_scripts(live))


def _script(name: str):
    return _Script(name)


def _word(word: str):
    return re.compile(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])")


_MEMORY_WRITE = (_script("memory_write"), _simplex("memory write"))
_TICKET_UPDATE = (_script("ticket_update"), _simplex("ticket update"))

# One entry per rule file: id, path from the repo root, and its triggers. `commands`
# holds (pattern, requires): the pattern fires when any of `requires` (patterns) also
# matches, or always when requires is empty. `git_push`: a git push into the brain.
# `writes`: a Write/Edit/MultiEdit of a file whose name ends with one of these.
# `agent`: an Agent launch whose subagent_type matches (see _agent_matches).
RULES = (
    {"id": "220", "file": "docs/rules/220-ticket-closing.md", "commands": (
        (_script("ticket_merge"), ()), (_simplex("ticket merge"), ()),
        (_word("--resolve-finding"), _TICKET_UPDATE), (_word("--promote-finding"), _TICKET_UPDATE))},
    {"id": "310", "file": "docs/rules/310-memory-tools.md", "commands": (
        (_simplex("memory retire"), ()), (_simplex("memory restore"), ()),
        (_script("memory_retire"), ()), (_script("memory_restore"), ()),
        (_word("--supersedes"), _MEMORY_WRITE), (_simplex("memory tree"), ()),
        (_script(r"memory_tree\w*"), ()))},
    {"id": "320", "file": "docs/rules/320-memory-upkeep.md", "commands": (
        (_simplex("memory sweep"), ()), (_script("memory_sweep"), ()),
        (_simplex("distill"), ()), (_script("distiller"), ()),
        (_simplex("bench"), ()), (_script("agent_bench"), ()),
        (_simplex("memory eval"), ()), (_script("recall_eval"), ()),
        (_simplex("project db"), ()),
        (_simplex("files summarize"), ()),
        (_script("file_index"), (_word("summarize"),)))},
    {"id": "120", "file": "docs/rules/120-projects.md", "commands": (
        (_simplex("project use"), ()), (_simplex("project add"), ()), (_simplex("project clean"), ()))},
    {"id": "410", "file": "docs/rules/410-checklists.md", "commands": (
        (_simplex("checklist new"), ()), (_simplex("checklist complete"), ()),
        (_simplex("checklist marks"), ())), "writes": ("-manual-tests.md",)},
    {"id": "420", "file": "docs/rules/420-delegated-work.md", "agent": True},
    {"id": "510", "file": "docs/rules/510-conversation-history.md", "commands": (
        (_script("conversation_purge"), ()), (_simplex("history purge"), ()))},
    {"id": "630", "file": "docs/rules/630-git.md", "commands": ((_word("merge-master"), ()),),
     "git_push": True},
    {"id": "640", "file": "docs/rules/640-file-sweep.md", "commands": (
        (_simplex("files resolve"), ()), (_simplex("files archive"), ()),
        (_script("file_sweep"), (_word("resolve"), _word("archive"))))},
)

_AGENT_NAMES = {"rechecker", "prototyper", "project-prototyper"}
_AGENT_PREFIXES = ("implementer-", "project-implementer-", "code-reviewer-")
_AGENT_SUFFIXES = ("-s", "-m", "-l")


def _agent_matches(subagent_type) -> bool:
    """An implementer, reviewer, rechecker or prototyper launch, `<project>--` dropped."""
    name = str(subagent_type or "").strip()
    name = name.split("--", 1)[1] if "--" in name else name
    return bool(name) and (name in _AGENT_NAMES or name.startswith(_AGENT_PREFIXES)
                           or name.endswith(_AGENT_SUFFIXES))


# ------------------------------------------------------------------ live shell text

# evidence_capture.py's is_commit approach: heredoc bodies cut out first (the rest of
# the opening line stays), then every quoted string emptied. PowerShell here-strings
# (@'...'@, @"..."@, the closing mark at the start of a line) go before both.
_HERE_STRING_RE = re.compile(r"@(['\"])[ \t]*\r?\n.*?\r?\n\1@", re.S)
_HEREDOC_RE = re.compile(
    r"<<-?[ \t]*\\?(['\"]?)([\w.-]+)\1([^\n]*)\n.*?^[ \t]*\2[ \t]*$", re.S | re.M)
_QUOTED_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'[^\']*\'', re.S)
_KEPT_PATH_RE = re.compile(r"(?:\.py|simplex(?:\.exe)?|(?:^|[/\\])(?:python[\d.]*|py)(?:\.exe)?)$", re.I)
# A path with a space in it starts like one: a drive, /, \, ~, $ or .
_PATH_START_RE = re.compile(r"^(?:[A-Za-z]:[/\\]|[/\\~$.])")


def _keep_path(match) -> str:
    """A quoted string emptied, unless it is a script, simplex or Python path
    (`"C:/a b/python.exe" "C:/a b/x.py"`): it ends with `.py`, `simplex[.exe]` or a
    python/py file name and has no space, or starts like a path. A kept path's spaces
    become `_`, so it stays one word."""
    inner = match.group(0)[1:-1]
    if match.group(0).startswith('"') and _VARIABLE_RE.match(inner):
        return f" {inner} "                            # "$P": a shell variable run as the command
    if "\n" not in inner and _KEPT_PATH_RE.search(inner) \
            and (not re.search(r"\s", inner) or _PATH_START_RE.match(inner)):
        return " " + re.sub(r"\s", "_", inner) + " "
    return '""'


def without_bodies(command: str) -> str:
    """The command with heredoc bodies and PowerShell here-strings removed."""
    return _HEREDOC_RE.sub(r"\3", _HERE_STRING_RE.sub('""', command or ""))


# `python [flags] -m simplex_cli[.<x>]` is the simplex command (fix round 2)
_SIMPLEX_MODULE_RE = re.compile(
    r"(?:^|(?<=[\s;&|(]))(?:[^\s;&|()'\"]*[/\\])?(?:python[\d.]*|py)(?:\.exe)?"
    r"(?:\s+-(?!m(?:\s|$))\S+)*\s+-m\s*simplex_cli(?:\.[\w.]+)?(?=\s|$)", re.I)


def live_text(command: str) -> str:
    """The command's live shell words: no heredoc body, here-string or quoted string, and
    `python -m simplex_cli` read as `simplex`."""
    return _SIMPLEX_MODULE_RE.sub("simplex", _QUOTED_RE.sub(_keep_path, without_bodies(command)))


def _pg():
    """push_guard's parser, imported only when the command mentions a push."""
    try:
        from . import push_guard
    except ImportError:
        import push_guard
    return push_guard


def brain_push(command: str, cwd: str, root) -> bool:
    """True when the command runs `git ... push` whose repo is the brain checkout: no
    -C and no cd away from a cwd inside it, or a -C / cd naming it (push_guard's
    resolution of the push target)."""
    if not re.search(r"\bpush\b", command or ""):
        return False
    pg = _pg()
    text = without_bodies(command)
    for segment, eff_dir in pg.effective_dirs(pg.split_segments(text), cwd):
        parsed = pg.parse_push(segment)
        if parsed is None:
            continue
        c_path = pg._shell_path(parsed.c_path)
        target = Path(c_path) if c_path and os.path.isabs(c_path) else Path(eff_dir) / (c_path or "")
        try:
            if target.resolve().is_relative_to(Path(root).resolve()):
                return True
        except (OSError, ValueError, RuntimeError):
            continue
    return False


def matched_rules(tool: str, tool_input: dict, cwd: str, root) -> list:
    """The RULES entries this call matches, in table order."""
    found = []
    if tool in SHELL_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str) or not command:
            return []
        live = live_text(command)
        for rule in RULES:
            hit = any(p.search(live) and (not req or any(r.search(live) for r in req))
                      for p, req in rule.get("commands", ()))
            if not hit and rule.get("git_push"):
                hit = brain_push(command, cwd, root)
            if hit:
                found.append(rule)
    elif tool in WRITE_TOOLS:
        name = Path(str(tool_input.get("file_path") or "")).name.lower()
        found = [r for r in RULES if name and any(name.endswith(s) for s in r.get("writes", ()))]
    elif tool == "Agent":
        if _agent_matches(tool_input.get("subagent_type")):
            found = [r for r in RULES if r.get("agent")]
    return found


# ------------------------------------------------------------------ reads

def _latest_session_start(hook_state, session_id: str):
    """The time of this session's latest SessionStart that was no resume: the newest
    session_digest/session_start/recorded row in hooks.db (read-only), else the
    SessionStart stamp, else None (any recorded read counts)."""
    try:
        con = connect_db(f"file:{Path(hook_state.DB_PATH).as_posix()}?mode=ro", uri=True)
        try:
            row = con.execute(
                "SELECT created_at FROM hook_events WHERE session_id = ? AND hook = 'session_digest' "
                "AND check_name = 'session_start' AND outcome = 'recorded' "
                "AND (reason IS NULL OR reason NOT LIKE '%source=resume%') ORDER BY id DESC LIMIT 1",
                (session_id,)).fetchone()
        finally:
            con.close()
        if row and row[0]:
            return str(row[0])
    except sqlite3.Error:
        pass
    return hook_state.get_session_start(session_id)


def read_hook(hook_state, rule: dict) -> str:
    """The hook_session_state name of one rule file's read record: one row per rule file,
    its state the UTC time of the latest whole read, so a write never reads first and two
    reads recorded at once both stand (fix round 1, SIMP-D2-223)."""
    return f"{hook_state.RULE_READ_HOOK}:{rule['id']}"


def unread_rules(hook_state, session_id: str, rules: list) -> list:
    """The rules among `rules` with no whole read of their file recorded since the latest
    SessionStart."""
    since = _latest_session_start(hook_state, session_id)
    unread = []
    for rule in rules:
        at = hook_state.get_state(read_hook(hook_state, rule), session_id)
        if not (isinstance(at, str) and (since is None or at >= str(since))):
            unread.append(rule)
    return unread


def deny_reason(files: list) -> str:
    if len(files) == 1:
        return (f"Rule guard (SIMP-D2-223): this call is covered by {files[0]}, which has not been read "
                f"this session. Read that file whole (the Read tool, no offset or limit), then run the "
                f"call again.")
    return (f"Rule guard (SIMP-D2-223): this call is covered by {', '.join(files)}, which have not been "
            f"read this session. Read those files whole (the Read tool, no offset or limit), then run "
            f"the call again.")


# ------------------------------------------------------------------ the decision

def _hook_state():
    try:
        from .memory import hook_state
    except ImportError:
        from memory import hook_state
    return hook_state


def decide(session_id, tool, tool_input, agent_type=None, cwd=None):
    """The one decision for a call, made here for this hook's main and for agent_guard
    (fix round 2): (kind, reason, unread rules). kind is None when no trigger matches
    (no database is opened), 'skipped' (a subagent, every matched file missing),
    'allowed' (every matched file read) or 'denied' (reason: the unread rule ids).
    Prints and logs nothing; raises on a broken store (the callers fail open)."""
    if tool not in GATED_TOOLS or not isinstance(tool_input, dict):
        return None, "", []
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(session_id or "unknown"))[:64]
    root = Path(_REPO_ROOT)
    rules = matched_rules(tool, tool_input, str(cwd or os.getcwd()), root)
    if not rules:
        return None, "", []
    if agent_type:
        return "skipped", "subagent", []
    present = [r for r in rules if (root / r["file"]).is_file()]
    if not present:
        return "skipped", "rule-file-missing", []
    unread = unread_rules(_hook_state(), session_id, present)
    if not unread:
        return "allowed", "read", []
    return "denied", ",".join(r["id"] for r in unread), unread


def unread_rule_files(session_id, tool, tool_input, agent_type=None, cwd=None) -> list:
    """The rule files this hook will refuse this call for (empty: it passes). agent_guard
    asks this before it logs a launch as `launched` (fix round 2)."""
    return [r["file"] for r in decide(session_id, tool, tool_input, agent_type, cwd)[2]]


def rule_ids(files: list) -> list:
    """The RULES ids of these rule files, in the files' order."""
    by_file = {r["file"]: r["id"] for r in RULES}
    return [by_file.get(f, f) for f in files]


# ------------------------------------------------------------------ hook


def main() -> int:
    t0 = time.time()
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:
        return 0  # unparseable hook payload: nothing sane to do, fail open
    if not isinstance(data, dict) or data.get("tool_name") not in GATED_TOOLS:
        return 0
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]

    def _done(outcome: str, reason: str = "") -> int:
        try:
            _hook_state().log_event(HOOK, session_id, "invocation", outcome, reason=reason,
                                                    duration_ms=int((time.time() - t0) * 1000))
        except Exception:
            pass
        return 0

    try:
        kind, reason, unread_rule = decide(session_id, data["tool_name"], data.get("tool_input"),
                                           data.get("agent_type"), data.get("cwd"))
        if kind is None:
            return 0  # nearly every call ends here: not logged, no database opened
        if kind != "denied":
            return _done(kind, reason)
        unread = [r["file"] for r in unread_rule]
        print(json.dumps({
            "systemMessage": f"[rule-guard: read {', '.join(unread)} first]",
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": deny_reason(unread),
            },
        }))
        return _done("denied", reason)
    except Exception as e:
        print(json.dumps({"systemMessage": f"[rule-guard degraded: {type(e).__name__}]"}))
        return _done("degraded", type(e).__name__)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
