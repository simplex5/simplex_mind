"""Hermes pre_tool_call adapter for rule_guard.py (SIMP-D1-271).

Maps Hermes tool names to the Claude names the guard judges:
  terminal -> Bash, write_file -> Write, patch -> Edit (each path it names)
A `delegate_task` launch is judged by delegate_adapter.py. The guard's own
matched_rules (imported, never copied) sorts out the calls no rule file covers,
nearly all of them; a covered call runs the script, which decides and logs. Its
deny becomes a block that names read_file and each rule file by its absolute path
in this checkout, so a session in any folder can read it; evidence_capture_adapter
records that read.

The folder matters for a git push only: a command holding "push" is matched in
every folder of command_cwds, the Hermes worktrees last, and run once per new set
of matched rules; any other call is judged once. With no folder known it is judged
in "/". A delegated child's call carries agent_type, so the guard never refuses it.
A call with no session id (Hermes sends none for the tools an execute_code script
calls) is let through: a child's cannot be told from the main session's, and no
read could ever end its block.

Fails open, as rule_guard does: an error, or a budget spent (bridge.Budget) before
everything was judged, lets the call through and queues a degraded marker once per
session. A marker the script prints without a deny is queued too. A script with no
answer (bridge.run_script answers {} for a silent pass and for a dead script alike) is
checked against the guard's own decision in this process: unread, or the question
cannot be asked, is the marker. A deny while hooks.db cannot be read is let through:
the guard takes "cannot be read" for "unread", and no read could end that block.
"""
import contextlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (GUARD_LIST_S, GUARD_RUN_S, TIMED_OUT, Budget, OutOfTime, _process_cwd, brain_module, claude_result_parts,
                    command_cwds, emit_block, ensure_project_record, hermes_worktrees, queue_marker_once, read_payload,
                    run_script, session_id, tool_input)
from guard_calls import RULE_DEGRADED as DEGRADED
from guard_calls import RULE_OUT_OF_TIME as OUT_OF_TIME
from guard_calls import ASK_MIN_S, UNREADABLE_NAME, child_type, patch_paths, read_first, record_unreadable

TOOL_MAP = {"terminal": "Bash", "write_file": "Write", "patch": "Edit"}
NO_ANSWER = "no answer from rule_guard.py"


def inputs(tool: str, args: dict) -> list:
    """The Claude tool inputs one Hermes call is judged as."""
    if tool == "patch":
        return [{"file_path": p} for p in patch_paths(args)]
    if tool == "write_file":
        return [{"file_path": args.get("path")}]
    return [args]


def folders(data: dict, args: dict, budget: Budget):
    """The folders a call is judged in, one by one (the worktrees are listed only when reached)."""
    if "push" not in str(args.get("command") or ""):
        yield _process_cwd() or "/"
        return
    cwds = command_cwds(data, worktrees=False)
    yield from cwds or ["/"]
    yield from hermes_worktrees(cwds, budget)


def really_passed(guard, payload: dict, budget: Budget) -> bool:
    """A script with no answer let the call through: the guard's own decision says so too.
    False when it would refuse or cannot be asked."""
    if (budget.timeout(ASK_MIN_S) or 0) < ASK_MIN_S:
        return False
    try:
        with contextlib.redirect_stdout(sys.stderr):   # stdout is the hook's answer
            return guard.decide(payload["session_id"], payload["tool_name"], payload["tool_input"],
                                payload.get("agent_type"), payload["cwd"])[0] != "denied"
    except Exception:
        return False


def guard_call(data: dict, budget: Budget) -> int:
    tool = data.get("tool_name") or ""
    mapped = TOOL_MAP.get(tool)
    if not mapped or not data.get("session_id"):
        return 0
    guard = brain_module("rule_guard")
    if guard is None:
        raise ImportError("rule_guard")
    root = Path(guard._REPO_ROOT)
    sid = session_id(data)
    args = tool_input(data)
    agent_type = ...        # asked once, for a covered call only
    passed = set()          # the rule ids already judged and let through
    for claude_input in inputs(tool, args):
        for cwd in folders(data, args, budget):
            ids = {r["id"] for r in guard.matched_rules(mapped, claude_input, cwd, root)}
            if ids <= passed:
                continue
            if agent_type is ...:
                agent_type = child_type(data)
            payload = {"session_id": sid, "tool_name": mapped, "tool_input": claude_input, "cwd": cwd}
            if agent_type:
                payload["agent_type"] = agent_type
            timeout = budget.timeout(GUARD_RUN_S)
            result = run_script("rule_guard.py", payload, timeout=timeout) if timeout else {TIMED_OUT: True}
            if result.get(TIMED_OUT):
                raise OutOfTime(cwd)
            decision, reason, marker, _ = claude_result_parts(result)
            if decision == "deny":
                unread = [r for r in guard.RULES if r["file"] in reason]
                if budget.timeout(GUARD_LIST_S) is None:
                    raise OutOfTime(cwd)
                if record_unreadable(guard, sid, unread):
                    queue_marker_once(sid, DEGRADED.format(name=UNREADABLE_NAME))
                    return 0
                files = [r["file"] for r in unread]
                names = ", ".join(str(root / f) for f in files)
                if files:
                    emit_block(f"Rule guard (SIMP-D2-223): {read_first(files, root)}", f"[rule-guard: read {names} first]")
                else:
                    emit_block(reason, marker)
                return 0
            if marker or not really_passed(guard, payload, budget):
                queue_marker_once(sid, marker or DEGRADED.format(name=NO_ANSWER))
                continue
            passed |= ids
    return 0


def main() -> int:
    budget = Budget()
    data = read_payload()
    try:
        ensure_project_record(data)   # inside the budget (SIMP-D1-260)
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
