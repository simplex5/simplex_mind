"""Hermes pre_llm_call adapter for memory_recall.py (SIMP-L3-002, SIMP-D1-198).

The recent turns come from extra.conversation_history, written as a
Claude-format transcript (bridge.write_transcript) and passed as
`transcript_path`, so recall weighs the last turns as it does under Claude.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import emit_context, hermes_prompt, read_payload, run_script, session_id, write_transcript


def main() -> int:
    data = read_payload()
    payload = {
        "session_id": session_id(data),
        "prompt": hermes_prompt(data),
    }
    transcript = write_transcript(data)
    if transcript:
        payload["transcript_path"] = transcript
    result = run_script("memory/memory_recall.py", payload, timeout=15)
    emit_context(result)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
