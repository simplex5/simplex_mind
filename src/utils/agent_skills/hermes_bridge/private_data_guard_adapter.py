"""Hermes pre_tool_call adapter for private_data_guard.py (SIMP-D1-271); the first
pre_tool_call entry. Hermes still runs the other entries on a
call this one refuses and shows the first block only (effects: docs/HERMES-GAPS.md).

Every Hermes tool that can name a local path is judged as the Claude tool the guard
knows (claude_calls; Hermes v0.22.7, tools/): its path as a Read or Write, its command
or code as a Bash command, a search as Grep or Glob. The string literals of code are
judged as Reads too (code_reads): an odd apostrophe in a comment hides words from the
shell reading. wiring.PRIVATE_TOOLS names the
same set. docs/HERMES-GAPS.md lists the tools left out.

With no `private_paths` text in projects.yaml every call passes before anything else is
done. Otherwise the guard's own evaluate (imported, never copied) judges the call in this
process; a call it would refuse runs the script, which decides and logs, and its deny
becomes a block. So a subprocess starts only for a call that names a private folder.

A relative path is judged in every folder the call may run in (bridge.command_cwds,
without the Hermes worktrees, as the ticket gate does), a terminal command with an
absolute `workdir` in that folder only, and the workdir itself as a path. With no folder
known the call is judged in "/", so an absolute path is still seen.

Fails open: an error, a script that gives no answer, or a spent bridge.Budget lets the
call through and queues a degraded marker once per session.
"""
import contextlib
import ast
import io
import json
import keyword
import re
import sys
import tokenize
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (GUARD_RUN_S, TIMED_OUT, Budget, OutOfTime, brain_module, claude_result_parts, command_cwds,
                    emit_block, judged_in, queue_marker_once, read_payload, run_script, session_id, tool_input)
from delegate_adapter import read_tasks
from guard_calls import patch_paths

DEGRADED = "[private-data-guard degraded: {name} - run doctor.py]"
OUT_OF_TIME = ("[private-data-guard degraded: out of time (Hermes bridge budget), a call was let through "
               "without the private folder check - run doctor.py]")
NO_ANSWER = "no answer from private_data_guard.py"


# ------------------------------------------------------------------ the tools

def _local(value):
    """A media or preview source as a local path; None for a URL of another scheme."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.lower().startswith("file://"):
        path = unquote(urlsplit(text).path)
        return path[1:] if re.match(r"/[A-Za-z]:", path) else path   # file:///C:/x
    return None if "://" in text or text.startswith("data:") else text


def _reads(*values) -> list:
    return [("Read", {"file_path": p}) for p in map(_local, values) if p]


def _path(claude: str, field: str):
    return lambda args: [(claude, {"file_path": args.get(field)})]


def _code(field: str):
    return lambda args: [("Bash", {"command": args.get(field)})]


def _items(value) -> list:
    return value if isinstance(value, list) else [value]


def _media(*fields):
    return lambda args: _reads(*[v for f in fields for v in _items(args.get(f))])


def _search(args: dict) -> list:
    """search_files: a content search is Grep (its regex names no path), a file search Glob;
    a blank path is "." (tools/file_tools.py _handle_search_files). A path Hermes does not
    find is searched as several, split at commas, else at whitespace
    (tools/file_operations_search.py _try_multi_path_search): each part is judged too."""
    path = args.get("path")
    path = path if isinstance(path, str) and path.strip() else "."
    parts = [p.strip() for p in path.split(",") if p.strip()] if "," in path else path.split()
    paths = [path, *(parts if len(parts) > 1 else [])]
    if args.get("target") in ("files", "find"):
        return [("Glob", {"path": p, "pattern": args.get("pattern")}) for p in paths]
    return [("Grep", {"path": p, "glob": args.get("file_glob")}) for p in paths]


def _delegate(args: dict) -> list:
    """delegate_task: the images a child is shown, top-level and per task."""
    tasks = [t for t in (read_tasks(args)[1] or []) if isinstance(t, dict)]
    return _reads(*[v for holder in (args, *tasks) for v in _items(holder.get("images"))])


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for item in (value.values() if isinstance(value, dict) else value):
            yield from _strings(item)


def _cdp(args: dict) -> list:
    """browser_cdp: the file URLs and absolute paths among its params."""
    params = args.get("params")
    if isinstance(params, str):
        with contextlib.suppress(ValueError):
            params = json.loads(params)
    return _reads(*[s for s in _strings(params) if s.lower().startswith(("file://", "/", "~"))])


def _terminal(args: dict) -> list:
    return [("Bash", {"command": args.get("command")}), ("Read", {"file_path": args.get("workdir")})]


CLAUDE_CALLS = {
    "terminal": _terminal,
    "process_manage": _code("data"),             # text typed into a running process
    "execute_code": _code("code"),
    "browser_exec": _code("code"),
    "browser_cdp": _cdp,
    "read_file": _path("Read", "path"),
    "write_file": _path("Write", "path"),
    "patch": lambda args: [("Edit", {"file_path": p}) for p in patch_paths(args)],
    "search_files": _search,
    "vision_analyze": _media("image_url"),
    "video_analyze": _media("video_url"),
    "image_generate": _media("image_url", "reference_image_urls"),
    "video_generate": _media("image_url", "reference_image_urls"),
    "delegate_task": _delegate,
    "text_to_speech": _path("Write", "output_path"),
    "cronjob_manage": _path("Read", "workdir"),
    "desktop_project": _path("Read", "path"),
    "desktop_preview": _media("url"),
}


CODE_TOOLS = ("execute_code", "browser_exec")
# Quoted strings in code Python cannot tokenize: triple-quoted first, then within one line,
# so a lone apostrophe hides no later line.
_QUOTED_RE = re.compile(r"""('''|\"\"\")(?P<long>.*?)\1|(["'])(?P<short>(?:\\.|(?!\3)[^\\\n])*)\3""", re.S)


def _literal_texts(token: str) -> list:
    """The text of one STRING token (an f-string's constant parts, before Python 3.12)."""
    try:
        values = [n.value for n in ast.walk(ast.parse(token, mode="eval")) if isinstance(n, ast.Constant)]
    except (SyntaxError, ValueError):
        return [token.strip("rRbBfFuU").strip("\"'")]
    return [v.decode("utf-8", "replace") if isinstance(v, bytes) else v
            for v in values if isinstance(v, (str, bytes))]


def string_literals(code: str) -> list:
    """(text, is a key) of each string literal in Python code; a key is the one literal of
    a subscript or stands before a `:` (a dict key), where a bare word names no path. Code
    that does not tokenize is read by its quotes instead, no literal a key."""
    tokens, whole = [], True
    skip = (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
    middle = getattr(tokenize, "FSTRING_MIDDLE", None)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(code).readline):
            whole = whole and not (tok.type == tokenize.ERRORTOKEN and tok.string.strip())
            if tok.type not in skip:
                tokens.append(tok)
    except (tokenize.TokenError, SyntaxError):
        whole = False
    found = []
    for i, tok in enumerate(tokens):
        if tok.type == middle:
            found.append((tok.string, False))
        elif tok.type == tokenize.STRING:
            before, after = ([""] * 2 + [t.string for t in tokens[max(0, i - 2):i]])[-2:], tokens[i + 1:i + 2]
            follow = after[0].string if after else ""
            subscript = (follow == "]" and before[1] == "["
                         and (before[0] in (")", "]")
                              or (before[0].isidentifier() and not keyword.iskeyword(before[0]))))
            found += [(text, subscript or follow == ":") for text in _literal_texts(tok.string)]
    if not whole:
        found += [(m.group("long") or m.group("short") or "", False) for m in _QUOTED_RE.finditer(code)]
    return list(dict.fromkeys(found))


def code_reads(guard, code, private: list) -> list:
    """The string literals of code that the guard reads as a path (its own word test: the
    folder's name exactly, a slash, `~`, a drive), as Reads."""
    if not isinstance(code, str):
        return []
    names = {f["rel"] for f in private if f["rel"]}
    return [("Read", {"file_path": text}) for text, key in string_literals(code)
            if text in guard._candidates([text], names)
            and not (key and "/" not in text and guard._fold(text) in names)]


# ------------------------------------------------------------------ the decision

def run_folders(guard, claude: str, claude_input: dict, args: dict, cwds: list) -> list:
    """The folders one mapped call is judged in: the folders given (one alone when the call
    names an absolute path), a command's own `workdir` in their place."""
    if claude == "Bash":
        workdir = args.get("workdir")
        if not isinstance(workdir, str) or not workdir.strip():
            return cwds
        return list(dict.fromkeys(guard._join(c, workdir) for c in cwds))
    named = claude_input.get("file_path") or claude_input.get("path") or ""
    return cwds[:1] if guard._is_abs(guard.normalize(named)) else cwds


def _says_private(guard) -> bool:
    """projects.yaml holds the text `private_paths`. A file that cannot be read is the
    guard's to judge (it degrades)."""
    try:
        return "private_paths" in guard._PROJECTS_YAML.read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    except (OSError, UnicodeError):
        return True


def guard_call(data: dict, budget: Budget) -> int:
    tool = data.get("tool_name") or ""
    mapping = CLAUDE_CALLS.get(tool)
    if mapping is None:
        return 0
    guard = brain_module("private_data_guard")
    if guard is None:
        raise ImportError("private_data_guard")
    if not _says_private(guard):
        return 0
    with contextlib.redirect_stdout(sys.stderr):   # stdout is the hook's answer
        private = guard.private_folders(guard._registered_projects())
    if not private:
        return 0
    sid = session_id(data)
    args = tool_input(data)
    cwds = command_cwds({**data, "tool_input": {k: v for k, v in args.items() if k != "workdir"}, "extra": {}},
                        worktrees=False) or ["/"]
    calls = mapping(args) + (code_reads(guard, args.get("code"), private) if tool in CODE_TOOLS else [])
    for claude, claude_input in calls:
        claude_input = {k: v for k, v in claude_input.items() if isinstance(v, str) and v.strip()}
        if not claude_input:
            continue
        judged = run_folders(guard, claude, claude_input, args, cwds)
        for cwd in judged:
            if guard.evaluate(claude, claude_input, cwd, private) is None:
                continue
            payload = {"session_id": sid, "hook_event_name": "PreToolUse", "tool_name": claude,
                       "tool_input": claude_input, "cwd": cwd}
            timeout = budget.timeout(GUARD_RUN_S)
            result = run_script("private_data_guard.py", payload, timeout=timeout) if timeout else {TIMED_OUT: True}
            if result.get(TIMED_OUT):
                raise OutOfTime(cwd)
            decision, reason, marker, _ = claude_result_parts(result)
            if decision == "deny":   # the marker is the reason, with a degraded note when the log failed
                message = (marker or reason).replace(f"refused {claude} ", f"refused {tool} ", 1)
                emit_block(judged_in(message, cwd) if len(judged) > 1 else message)
                return 0
            queue_marker_once(sid, marker or DEGRADED.format(name=NO_ANSWER))
            return 0
    return 0


def main() -> int:
    budget = Budget()
    data = read_payload()
    try:
        return guard_call(data, budget)
    except OutOfTime:
        queue_marker_once(session_id(data), OUT_OF_TIME)
    except Exception as e:
        queue_marker_once(session_id(data), DEGRADED.format(name=type(e).__name__))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
