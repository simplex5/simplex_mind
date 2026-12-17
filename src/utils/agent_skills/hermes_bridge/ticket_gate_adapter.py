"""Hermes pre_tool_call adapter for pretooluse_gate.py (SIMP-L3-002, SIMP-D1-198).

Maps Hermes tool names to the Claude names the gate understands:
  write_file/patch/execute_code -> Write/Edit (gated file writes)
  mcp__* -> unchanged (the gate decides which MCP tools are edits)
read_file and every other tool are not gated.

Hermes discards context printed on pre_tool_call, so the gate's demand is a
block: the tool call is refused once with the demand as its message. The gate
warns once per session by its own state, so it blocks once. A relative path is
resolved in every folder the call may run in (bridge.command_cwds, without
the Hermes worktrees: a relative path in another tree of the same repo cannot
change the managed-root test), stopping at the first demand. A marker without the demand (`[ticket-gate degraded:
...]`) is queued for the next prompt. A path that starts with `~` is expanded
first. Every run fits one time budget (bridge.Budget, SIMP-D1-247); when it
runs out before every folder was judged the call is let through (fail open)
and OUT_OF_TIME is queued once per session.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (GUARD_RUN_S, TIMED_OUT, Budget, claude_result_parts, command_cwds, emit_block,
                    ensure_project_record, judged_in, queue_marker, queue_marker_once, read_payload, run_script, session_id,
                    tool_input)

TOOL_MAP = {
    "write_file": "Write",
    "patch": "Edit",
    "execute_code": "Write",
}
OUT_OF_TIME = ("[ticket-gate degraded: out of time (Hermes bridge budget), a file edit was let through "
               "without the ticket check - run doctor.py]")


def main() -> int:
    budget = Budget()
    data = read_payload()
    ensure_project_record(data)   # inside the budget (SIMP-D1-260)
    tool = data.get("tool_name") or ""
    mapped = tool if tool.startswith("mcp__") else TOOL_MAP.get(tool)
    if not mapped:
        return 0
    args = tool_input(data)
    # Hermes write_file/patch use "path"; the Claude gate reads file_path.
    if mapped != tool and "path" in args and "file_path" not in args:
        args["file_path"] = args["path"]
    if mapped != tool and isinstance(args.get("file_path"), str) and args["file_path"].startswith("~"):
        try:
            args["file_path"] = str(Path(args["file_path"]).expanduser())   # the gate takes ~/... for relative
        except RuntimeError:
            pass   # an unknown ~user: judged as it is
    sid = session_id(data)
    cwds = command_cwds(data, worktrees=False)
    target = str(args.get("file_path") or "")
    if mapped == tool or not target or Path(target).is_absolute():
        cwds = cwds[:1]   # the folder changes nothing: the gate resolves no relative path
    markers = []
    for cwd in cwds or [None]:   # no folder known: the gate runs as it would with none (warn-style)
        # A relative path resolves against the folder: the demand fires for the first
        # folder that puts it in a managed root. The gate then records its one warning
        # for the session, so the folders after it are not run.
        payload = {"session_id": sid, "tool_name": mapped, "tool_input": args}
        if cwd is not None:
            payload["cwd"] = cwd
        timeout = budget.timeout(GUARD_RUN_S)
        result = run_script("tickets/pretooluse_gate.py", payload, timeout=timeout) if timeout else {TIMED_OUT: True}
        if result.get(TIMED_OUT):   # fail open: an edit is not refused for the bridge's slowness
            markers.append(OUT_OF_TIME)
            break
        _, _, marker, ctx = claude_result_parts(result)
        if ctx:
            emit_block(judged_in(ctx, cwd) if len(cwds) > 1 else ctx, marker)
            return 0
        if marker and marker not in markers:
            markers.append(marker)
    for marker in markers:
        (queue_marker_once if marker == OUT_OF_TIME else queue_marker)(sid, marker)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
