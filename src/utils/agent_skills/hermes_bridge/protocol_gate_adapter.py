"""Hermes pre_llm_call adapter for protocol_gate.py (SIMP-L3-002, SIMP-D1-198).

Also the one adapter that drains the marker queue: markers other events could
not show (bridge.queue_marker) are prepended to this prompt's context. The
recent turns go to the gate as a transcript (bridge.write_transcript); it holds
no `usage` records, so the gate's clear-context check stays silent under Hermes.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (drain_markers, emit_context, hermes_prompt, read_payload, run_script, session_id,
                    write_transcript)


def main() -> int:
    data = read_payload()
    payload = {
        "session_id": session_id(data),
        "prompt": hermes_prompt(data),
    }
    transcript = write_transcript(data)
    if transcript:
        payload["transcript_path"] = transcript
    result = run_script("memory/protocol_gate.py", payload, timeout=15)
    try:
        markers = drain_markers(payload["session_id"])
    except Exception:
        markers = []
    emit_context(result, markers)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
