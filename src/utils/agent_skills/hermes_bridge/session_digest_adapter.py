"""Hermes session-start digest adapter (SIMP-L3-002, SIMP-D1-198, SIMP-D1-247, SIMP-D1-308).

Runs session_digest.py --hook on the first pre_llm_call of a session for its
current project (both session start and after a mid-session `simplex project use`
or `--clear` switch), and translates its Claude-shaped response into Hermes's
{"context": ...} injection (bridge.digest_context: the greeting once, under
Hermes's spill limit). Hermes discards on_session_start's answer, so
pre_llm_call is the only event that reaches the model. extra.is_first_turn is
false on a resumed session (Hermes sets it from the prior history) and after a
mid-session switch, so the record in hooks.db (DIGEST_HOOK, storing `project`
alongside `served_at` and `attempts`) decides, written before the digest is
shown; a session with no id, or a record that cannot be written, falls back to
is_first_turn alone, so the digest is never shown twice. A record or
hermes_project answer that cannot be read shows nothing (never twice wins over
a missed digest). A run that gives nothing (a crash, the timeout) is recorded
as an attempt: a session runs the digest at most DIGEST_ATTEMPTS times per
project. When re-running after a mid-session switch, an existing REF_FILE_HOOK
row with reason="switch" for the same ref-file path keeps its `read_at` (if
already read whole) or its switch metadata (`reason`, `switched_at`, `project`).
Before reading the session's project and running the digest,
bridge.ensure_project_record writes the session's first hermes_project record
when it has none (SIMP-D1-260): a delegated child follows its parent, a
compacted / branched / reset session inherits its parent's current project; a
session with no parent is left to the digest's start record.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (UNREADABLE, _state_session, digest_context, ensure_project_record, extra, hook_state,
                    read_payload, read_state, record_child_role, run_script, session_id)

DIGEST_HOOK = "hermes_bridge_digest"   # hooks.db state key: the session has had the digest
DIGEST_TIMEOUT_S = 25                  # below Hermes's 30 s hook cap
DIGEST_ATTEMPTS = 2                    # runs per session that gave nothing, at most


def main() -> int:
    data = read_payload()
    if (data.get("hook_event_name") or "") != "pre_llm_call":
        return 0
    first = bool(extra(data).get("is_first_turn"))
    sid = session_id(data)
    key = _state_session(sid)
    known = sid != "unknown"
    attempts = 0
    current_project = ""
    ref_before = None
    if known:
        record = read_state(DIGEST_HOOK, key)   # UNREADABLE when hooks.db cannot be read
        if record is UNREADABLE or (record is not None and not isinstance(record, dict)):
            return 0
        ensure_project_record(data)   # before reading/stamping the project (SIMP-D1-260)
        record_child_role(data)       # capture [role: <name>] write-once before any tool call (SIMP-D1-344)
        status, current_project = hook_state.read_hermes_answer(key)
        if status == "unreadable":
            return 0
        same_project = bool(record) and record.get("project", "") == current_project
        if same_project:
            attempts = int(record.get("attempts") or 0)
            if record.get("served_at") or attempts >= DIGEST_ATTEMPTS:
                return 0
        ref_before = read_state(hook_state.REF_FILE_HOOK, key)
    elif not first:
        return 0
    result = run_script("memory/session_digest.py", data, timeout=DIGEST_TIMEOUT_S, args=("--hook",))
    if known and isinstance(ref_before, dict) and ref_before.get("reason") == "switch" and ref_before.get("path"):
        ref_after = read_state(hook_state.REF_FILE_HOOK, key)
        if isinstance(ref_after, dict):
            same_path = ref_after.get("path") == ref_before.get("path")
            inline_same_project = ref_after.get("mode") == "inline" and ref_before.get("project") == current_project
            if same_path and ref_before.get("read_at"):
                hook_state.set_state(hook_state.REF_FILE_HOOK, key, ref_before)
            elif same_path or inline_same_project:
                ref_after["reason"] = "switch"
                if "switched_at" in ref_before:
                    ref_after["switched_at"] = ref_before["switched_at"]
                if "project" in ref_before:
                    ref_after["project"] = ref_before["project"]
                hook_state.set_state(hook_state.REF_FILE_HOOK, key, ref_after)
    text = digest_context(result)
    if not text:
        if known:
            hook_state.set_state(DIGEST_HOOK, key, {"attempts": attempts + 1, "project": current_project})
        return 0
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    recorded = known and hook_state.set_state(
        DIGEST_HOOK, key, {"served_at": stamp, "attempts": attempts + 1, "project": current_project})
    if recorded or first:
        print(json.dumps({"context": text}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
