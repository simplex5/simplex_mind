"""Hermes pre_tool_call adapter for quick_loop_guard.py (SIMP-D2-304).

Maps Hermes tool names to the Claude names the guard judges:
  terminal -> Bash, write_file -> Write, patch -> Edit, execute_code -> Write
  mcp__* -> unchanged (the guard decides which MCP tools are edits)
read_file, search_files and every other inspection tool are never blocked.

A delegated child's call carries agent_type (from guard_calls.child_type), so
the guard never blocks subagents. Runs inside bridge.Budget() and fails open,
queuing a degraded marker once per session on timeout or error.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (GUARD_RUN_S, TIMED_OUT, Budget, OutOfTime, claude_result_parts, emit_block,
                    ensure_project_record, queue_marker_once, read_payload, run_script, session_id, tool_input)
from guard_calls import child_type

TOOL_MAP = {
    "terminal": "Bash",
    "write_file": "Write",
    "patch": "Edit",
    "execute_code": "Write",
}
DEGRADED = "[quick-loop-guard degraded: {name} - run doctor.py]"
OUT_OF_TIME = ("[quick-loop-guard degraded: out of time (Hermes bridge budget), a call was let "
               "through without the Quick loop check - run doctor.py]")


def guard_call(data: dict, budget: Budget) -> int:
    tool = data.get("tool_name") or ""
    mapped = tool if tool.startswith("mcp__") else TOOL_MAP.get(tool)
    if not mapped or not data.get("session_id"):
        return 0
    sid = session_id(data)
    args = tool_input(data)
    if mapped != tool and "path" in args and "file_path" not in args:
        args = {**args, "file_path": args["path"]}
    payload = {"session_id": sid, "tool_name": mapped, "tool_input": args}
    agent_type = child_type(data)
    if agent_type:
        payload["agent_type"] = agent_type
    timeout = budget.timeout(GUARD_RUN_S)
    result = run_script("quick_loop_guard.py", payload, timeout=timeout) if timeout else {TIMED_OUT: True}
    if result.get(TIMED_OUT):
        raise OutOfTime("quick_loop_guard.py")
    decision, reason, marker, _ = claude_result_parts(result)
    if decision == "deny":
        emit_block(reason, marker)
        return 0
    if marker:
        queue_marker_once(sid, marker)
    return 0


def main() -> int:
    budget = Budget()
    data = read_payload()
    try:
        ensure_project_record(data)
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
