"""Hermes pre_tool_call adapter enforcing agent_guard's Write boundary (SIMP-D1-344).

Enforces scratch-only (`.work/`) `write_file` and `patch` calls for delegated
Hermes subagents running read-only report roles (brain or generated
`<project>--<role>` whose canonical `.claude/agents/<role>.md` definition lists
`Write` without `Edit`). Uses `agent_guard.decide_write(...)` and
`review_package.work_roots()` as the single source of truth.

Main sessions return 0 immediately before importing `agent_guard` or
`review_package`. Unroled `default` children and write-enabled roles are
allowed. Child role identity comes from `bridge.child_role(data)` (explicit
`agent_type`, write-once `CHILD_ROLE_HOOK` captured on `pre_llm_call`, or
read-only `state.db` `messages` fallback).

Fails open: an unexpected error queues a degraded marker once per session and
exits 0; when less than LOG_MIN_S remains in the budget, hook-event logging is
skipped so the emitted decision is never lost to Hermes's hook timeout.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (Budget, _state_session, brain_module, child_role, command_cwds, emit_block,
                    ensure_project_record, hook_state, queue_marker_once, read_payload, session_id, tool_input)
from guard_calls import child_type, patch_paths

TOOLS = ("write_file", "patch")
GUARD_HEAD = "Agent guard (SIMP-D1-079): "
DEGRADED = "[agent-guard degraded: {name}: run doctor.py]"
LOG_MIN_S = 5


def _target_paths(tool: str, args: dict) -> list:
    """Target path(s) checked against scratch roots. Empty/missing path stays `[""]`
    so a read-only role cannot bypass the check with a malformed call."""
    if tool == "write_file":
        raw = args.get("path")
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            raw = args.get("file_path")
        return [raw] if isinstance(raw, str) and raw.strip() else [""]
    paths = patch_paths(args)
    return paths if paths else [""]


def _active_project_dir(guard, sid: str):
    """Optional active project checkout path for `guard.definition_dirs(...)`."""
    try:
        proj_name = guard.session_project(sid)
        if not proj_name:
            return None
        resolver = brain_module("project_resolver")
        entry = resolver.get_project(proj_name) if resolver else None
        path = entry.get("path") if isinstance(entry, dict) else None
        return path or None
    except Exception:
        return None


def guard_call(data: dict, budget: Budget) -> int:
    tool = data.get("tool_name") or ""
    if tool not in TOOLS or not data.get("session_id"):
        return 0
    if child_type(data) is None:
        return 0   # fast path: main session never loads agent_guard or review_package
    role = child_role(data)
    if not role:
        return 0   # unroled default subagent
    guard = brain_module("agent_guard")
    review_package = brain_module("review_package")
    if guard is None:
        raise ImportError("agent_guard")
    if review_package is None:
        raise ImportError("review_package")
    sid = session_id(data)
    key = _state_session(sid)
    project_dir = _active_project_dir(guard, sid)
    defs = guard.load_definitions(guard.definition_dirs(project_dir))
    definition = defs.get(role)
    if (
        not definition
        or definition.get("source", "project") != "project"
        or "Write" not in definition["tools"]
        or "Edit" in definition["tools"]
    ):
        return 0
    roots = review_package.work_roots()
    cwds = command_cwds(data, worktrees=False, include_workdir=False)
    cwd = cwds[0] if cwds else "."
    for target in _target_paths(tool, tool_input(data)):
        decision = guard.decide_write(role, target, defs, roots, cwd=cwd)
        if decision["kind"] == "deny":
            if budget.timeout(LOG_MIN_S) is not None:
                hook_state.log_event(guard.HOOK, key, "write", "denied", reason=f"{role}:{decision['reason']}")
            emit_block(
                f"{GUARD_HEAD}{decision['message']}",
                f"[agent-guard: refused {tool} of '{role}': {decision['reason']}]",
            )
            return 0
    if budget.timeout(LOG_MIN_S) is not None:
        hook_state.log_event(guard.HOOK, key, "write", "allowed", reason=f"{role}:report-file")
    return 0


def main() -> int:
    budget = Budget()
    data = read_payload()
    try:
        ensure_project_record(data)
        return guard_call(data, budget)
    except Exception as e:
        queue_marker_once(session_id(data), DEGRADED.format(name=type(e).__name__))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
