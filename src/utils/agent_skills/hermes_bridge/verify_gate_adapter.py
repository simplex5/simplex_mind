"""Hermes pre_verify adapter for verification_stop.py (SIMP-L3-002, SIMP-D1-198).

pre_verify fires when the agent is about to finish. The Claude Stop-hook
script prints a `[verify-gate: ...]` nag when code edits outlive the last
passing test run; under Hermes the nag becomes a continue (the agent is told
to keep working). The script nags once per last passing run by its own state.
A `[verify-gate degraded ...]` marker is queued for the next prompt instead.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (claude_result_parts, emit_continue, queue_marker, read_payload,
                    run_script, session_id)

NAG_PREFIX = "[verify-gate:"
NAG_ASK = " Run the tests, or say why they cannot run."


def main() -> int:
    data = read_payload()
    sid = session_id(data)
    _, _, marker, _ = claude_result_parts(run_script("verification_stop.py", {"session_id": sid}, timeout=15))
    if marker.startswith(NAG_PREFIX):
        emit_continue(marker + NAG_ASK)
    elif marker:
        queue_marker(sid, marker)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
