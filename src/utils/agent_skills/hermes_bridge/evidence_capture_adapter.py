"""Hermes post_tool_call adapter for evidence_capture.py (SIMP-L3-002, SIMP-D1-198).

Maps Hermes tool names to the Claude names evidence_capture classifies:
  write_file/patch/execute_code -> Write/Edit (edit evidence)
  terminal -> Bash (test/lint/build classification)
  read_file -> Read (the ref-file read, SIMP-D2-176)
  mcp__* -> unchanged (evidence_capture decides which MCP tools are edits)

The tool's result is extra.result; a terminal result is a JSON string
{"output", "exit_code", "error"}, parsed to a dict so the exit code decides
pass/fail, and a `cwd` in it is kept as the session's folder for the guards
(bridge.remember_cwd). A marker the script prints (degraded) is queued for the
next prompt. A read_file's offset and limit are passed as its result shows
what it covered (whole_read_args, SIMP-D1-247 F12): a range that held the
whole file is a whole read for evidence_capture, a partial one is not, until
the session's ranges of that file together cover every line (READS_HOOK). A
relative read_file path is resolved first (read_path, SIMP-D1-271):
evidence_capture takes it for a path in the hook process's own folder.
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (_state_session, claude_result_parts, command_cwds, ensure_project_record, hook_state, queue_marker,
                    read_payload, remember_cwd, run_script, session_id, tool_input, tool_result)

TOOL_MAP = {
    "write_file": "Write",
    "patch": "Edit",
    "execute_code": "Write",
    "terminal": "Bash",
    "read_file": "Read",
}
HERMES_READ_LIMIT = 2000   # read_file's default and largest `limit` (tools/file_tools.py)
READS_HOOK = "hermes_bridge_reads"   # hooks.db state key: the session's partial read_file ranges per file
READS_MAX_FILES = 20                 # files whose ranges are kept per session, the newest


_GUTTER_RE = re.compile(r"^(\d+)\|")


def _read_range(offset: int, args: dict, result: dict):
    """(first, last) line a read held, from what the result says, never from
    the requested limit (Hermes clamps it to tool_output.max_lines): to the end
    when not truncated; else to next_offset - 1 when the result gives it (the
    char budget), else to the last `N|` gutter number of the returned content.
    None when none of these says (nothing is counted)."""
    total = result["total_lines"]
    first = max(offset, 1)
    last = total
    if result["truncated"]:
        nxt = result.get("next_offset")
        content = result.get("content")
        lines = content.rstrip("\n").rsplit("\n", 1) if isinstance(content, str) else []
        gutter = _GUTTER_RE.match(lines[-1]) if lines else None
        if isinstance(nxt, int) and not isinstance(nxt, bool):
            last = nxt - 1
        elif gutter:
            last = int(gutter.group(1))
        else:
            return None
    last = min(last, total)
    return (first, last) if last >= first else None


def _covers(ranges, total: int) -> bool:
    """The ranges together hold lines 1..total."""
    upto = 0
    for first, last in sorted(ranges):
        if first > upto + 1:
            return False
        upto = max(upto, last)
    return upto >= total


def _reads_cover(sid: str, path, line_range, total: int) -> bool:
    """Record a partial read of `path` for the session and say whether the
    session's reads of it, at this length, now hold every line. A file whose
    total_lines changed starts over. Fail-open: False when hooks.db fails."""
    try:
        key = os.path.normcase(str(Path(str(path)).expanduser().resolve()))
        sess = _state_session(sid)
        state = hook_state.get_state(READS_HOOK, sess)
        state = state if isinstance(state, dict) else {}
        entry = state.pop(key, None)
        if not isinstance(entry, dict) or entry.get("total") != total:
            entry = {"total": total, "ranges": []}
        entry["ranges"] = [list(r) for r in entry["ranges"]] + [list(line_range)]
        state[key] = entry
        while len(state) > READS_MAX_FILES:
            state.pop(next(iter(state)))
        hook_state.set_state(READS_HOOK, sess, state)
        return _covers([tuple(r) for r in entry["ranges"]], total)
    except Exception:
        return False


def read_path(data: dict, path):
    """A relative read_file path as the file it read: in the most likely folder of the
    session (bridge.command_cwds order) that holds it. Any other path, a read that
    failed and a path no folder holds are left as they are."""
    result = tool_result(data)
    if not isinstance(path, str) or not path.strip() or not isinstance(result, dict) or result.get("error"):
        return path
    try:
        if Path(path).expanduser().is_absolute():
            return path
        for cwd in command_cwds(data, worktrees=False):
            candidate = Path(cwd).expanduser() / path
            if candidate.is_file():
                return str(candidate)
    except (OSError, RuntimeError, ValueError):
        pass
    return path


def whole_read_args(args: dict, result, sid: str = None) -> dict:
    """A Hermes read_file's arguments as evidence_capture judges a whole read
    (no limit, offset at most 1). The read's result says what it covered: a
    text result with an int `total_lines` and `truncated` false, read from line
    1, held the whole file, so offset and limit are left out; one that was
    truncated or started further down held part of it, so a limit is given
    (the call's own, else HERMES_READ_LIMIT), unless, with `sid`, the session's
    ranges of the file now cover every line (_reads_cover: consecutive reads,
    in any order, count as a whole read). Any other result (an error, a dedup
    stub, not JSON) leaves `args` unchanged."""
    if not isinstance(result, dict) or result.get("error") \
            or not isinstance(result.get("total_lines"), int) or not isinstance(result.get("truncated"), bool):
        return args
    try:
        offset = int(args.get("offset") if args.get("offset") is not None else 1)
    except (TypeError, ValueError):
        return args
    whole = offset <= 1 and not result["truncated"]
    if not whole and sid is not None and args.get("file_path"):
        line_range = _read_range(offset, args, result)
        whole = line_range is not None and _reads_cover(sid, args["file_path"], line_range, result["total_lines"])
    if whole:
        return {k: v for k, v in args.items() if k not in ("offset", "limit")}
    return {**args, "limit": args.get("limit") if args.get("limit") is not None else HERMES_READ_LIMIT}


def main() -> int:
    data = read_payload()
    ensure_project_record(data)   # SIMP-D1-260: a session Hermes switched to a new id mid-turn
    remember_cwd(data)
    tool = data.get("tool_name") or ""
    mapped = tool if tool.startswith("mcp__") else TOOL_MAP.get(tool)
    if not mapped:
        return 0
    args = tool_input(data)
    if mapped != tool and "path" in args and "file_path" not in args:
        args["file_path"] = args["path"]
    if tool == "read_file":
        args["file_path"] = read_path(data, args.get("file_path"))
        args = whole_read_args(args, tool_result(data), session_id(data))
    payload = {
        "session_id": session_id(data),
        "tool_name": mapped,
        "tool_input": args,
        "tool_response": tool_result(data),
    }
    # Observer: evidence lands in hooks.db; only a marker is passed on.
    _, _, marker, _ = claude_result_parts(run_script("evidence_capture.py", payload, timeout=15))
    if marker:
        queue_marker(payload["session_id"], marker)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
