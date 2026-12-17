"""Hermes on_session_end adapter for doctor_stop.py (SIMP-D1-256).

Under Claude Code the Stop hook doctor_stop.py prints `[doctor: ...]` after a
reply of a brain session, and after a reply that edited a brain file in a
project session (SIMP-D2-207). Hermes fires on_session_end at the end of every
turn (agent/turn_finalizer.py) and ignores its answer, so the script's line is
queued here and protocol_gate_adapter shows it at the start of the next
prompt: one message later than under Claude Code. Nothing is printed.

The session id goes to the script as Hermes gives it, the same key
ticket_gate_adapter hands pretooluse_gate.py, so the brain-edit flag the gate
set for the session is the one doctor_stop reads and clears.

A delegated child's turn (payload platform "subagent": Hermes builds every
delegated AIAgent with it, tools/delegate_tool.py) is skipped: its session has
no stamp, so in a brain session doctor would run once per child and queue a
line under the child's id that no prompt ever drains; the parent's own turn
end runs doctor. Hermes's session chain is not the test: a compaction, /branch
or reset gives the user's own session a new id whose state.db row has a parent.

Known limits (SIMP-D1-256): a brain file edited only by a delegated child in a
project session brings no line (its gate flag is keyed by the child's id).
Hermes also fires on_session_end when a session closes, so doctor runs once
more and its line waits for that session to be resumed. In a project session,
a brain edit followed by a compaction in the same turn (a new session id) brings
no line, and the old id's flag stays.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import CHILD_PLATFORM, claude_result_parts, extra, queue_marker, read_payload, run_script, session_id

# doctor_stop took 0.75 s on 2026-11-17; 20 s leaves room for a cold interpreter
# start and a slow disk under the hook's 27 s entry (wiring.py).
DOCTOR_TIMEOUT = 20   # seconds


def main() -> int:
    data = read_payload()
    sid = session_id(data)
    if (data.get("platform") or extra(data).get("platform")) == CHILD_PLATFORM:
        return 0
    _, _, marker, _ = claude_result_parts(run_script("doctor_stop.py", {"session_id": sid}, timeout=DOCTOR_TIMEOUT))
    if marker:
        queue_marker(sid, marker)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
