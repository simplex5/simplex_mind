"""Hermes pre_tool_call adapter for push_guard.py (SIMP-L3-002, SIMP-D1-198).

Maps Hermes `terminal` -> Claude `Bash`, judged in every folder the command may
run in (bridge.command_cwds). push_guard can DENY a push; under Hermes that
becomes a block response (Hermes-canonical shape). A marker that comes without
a deny is queued for the next prompt. With no folder known, only a command
holding a git push (push_guard's own parser) is refused.
All of it runs inside bridge.GUARD_BUDGET_S (SIMP-D1-247): out of time, that
same command is refused with a reason naming the timeout (fail closed).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import brain_module, guard_terminal, read_payload


def _could_push(command: str) -> bool:
    """push_guard's own pre-filter (push_guard.main): without "push" it skips
    the command in any folder, so one run is enough."""
    return "push" in command


def _parses_a_push(command: str) -> bool:
    """push_guard would judge the command: one of its segments is a git push by
    push_guard's own parser (True when push_guard cannot be imported or its
    parser fails)."""
    if not _could_push(command):
        return False
    pg = brain_module("push_guard")
    try:
        return any(pg.parse_push(seg) is not None for seg in pg.split_segments(command))
    except Exception:
        return True


def main() -> int:
    return guard_terminal(read_payload(), "push_guard.py", "Blocked by push_guard.", _could_push, _parses_a_push)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
