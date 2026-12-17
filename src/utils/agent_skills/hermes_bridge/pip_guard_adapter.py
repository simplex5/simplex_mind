"""Hermes pre_tool_call adapter for pip_guard.py (SIMP-D1-198).

Maps Hermes `terminal` -> Claude `Bash`, judged in every folder the command may
run in (bridge.command_cwds). pip_guard can DENY
a package install into the brain's venv or a system Python; under Hermes that
becomes a block response. A marker that comes without a deny is queued for
the next prompt. With no folder known, only a command holding a pip or uv
install or uninstall (pip_guard's own parser) is refused.
All of it runs inside bridge.GUARD_BUDGET_S (SIMP-D1-247): out of time, that
same command is refused with a reason naming the timeout (fail closed).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import brain_module, guard_terminal, read_payload


def _parses_an_install(command: str) -> bool:
    """pip_guard would judge the command: it passes pip_guard's pre-filter and one
    of its segments is an install or uninstall by pip_guard's own parser (True
    when pip_guard cannot be imported or its parser fails)."""
    pg = brain_module("pip_guard")
    try:
        if not pg._PREFILTER_RE.search(command):
            return False
        command = pg._BASH_CONTINUATION_RE.sub(r"\1 ", command)
        return any(pg.parse_install(seg) is not None for seg in pg._pg().split_segments(command))
    except Exception:
        return True


def main() -> int:
    return guard_terminal(read_payload(), "pip_guard.py", "Blocked by pip_guard.", in_scope=_parses_an_install)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
