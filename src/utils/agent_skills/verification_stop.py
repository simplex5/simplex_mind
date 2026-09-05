"""
Tool: Verification Stop Gate (Stop hook — SIMP-D2-042, warn-only v1)
Purpose: When a response ends after code was edited and no test or lint run
         has PASSED since, print a visible nag. The Hermes verification-stop
         pattern: evidence is recorded by evidence_capture.py (PostToolUse);
         this hook only reads it. "Claimed done without running the tests"
         is the failure class; a one-line marker at stop time is the smallest
         intervention that makes it visible.

Rule: count `edit` evidence rows for this session whose scope is not docs-only
and which are newer than the last PASSING test|lint row (all edits when no
pass exists). If > 0, nag — once per (session, last-pass) pair, so a session
that edits, passes, edits again is nagged again, but never twice for the same
gap. Docs-only turns are exempt.

v1 never blocks (`decision: block` is not emitted); every outcome is logged to
hooks.db, which is the evidence base for a future block mode. stop_hook_active
payloads (a re-entry caused by another Stop hook) exit silently.

Marker: `[verify-gate: N code edit(s) since last passing test run — run the
tests before reporting done]`; `[verify-gate degraded: …]` once per session.
"""

import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from .memory import hook_state
except ImportError:
    from memory import hook_state

PASS_KINDS = ("test", "lint")


def unverified_edits(session_id: str) -> tuple:
    """(count of non-doc edits after the last passing test/lint, last_pass_ts)."""
    con = hook_state.get_connection()
    try:
        row = con.execute(
            "SELECT MAX(created_at) FROM evidence WHERE session_id = ? AND passed = 1 "
            "AND kind IN (?, ?)", (session_id, *PASS_KINDS)).fetchone()
        last_pass = row[0] if row else None
        params = [session_id]
        sql = ("SELECT COUNT(*) FROM evidence WHERE session_id = ? AND kind = 'edit' "
               "AND (scope IS NULL OR scope NOT LIKE 'docs:%')")
        if last_pass:
            sql += " AND created_at > ?"
            params.append(last_pass)
        (n,) = con.execute(sql, params).fetchone()
        return n, last_pass
    finally:
        con.close()


def main() -> int:
    t0 = time.time()
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:
        return 0
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]

    def _done(outcome: str, reason: str = "") -> int:
        hook_state.log_event("verification_stop", session_id, "invocation", outcome,
                             reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    if data.get("stop_hook_active"):
        return _done("skipped", "stop-hook-active")

    state = hook_state.get_state("verification_stop", session_id) or {}
    try:
        n, last_pass = unverified_edits(session_id)
    except Exception as e:
        if not state.get("degraded_reported"):
            state["degraded_reported"] = True
            hook_state.set_state("verification_stop", session_id, state)
            print(json.dumps({"systemMessage":
                              f"[verify-gate degraded: {type(e).__name__} — run doctor.py]"}))
        return _done("degraded", type(e).__name__)

    if n == 0:
        return _done("skipped", "verified" if last_pass else "no-code-edits")
    key = last_pass or "never"
    if state.get("nagged_after") == key:
        return _done("skipped", "already-nagged")
    state["nagged_after"] = key
    hook_state.set_state("verification_stop", session_id, state)
    since = f"since the last passing test run ({last_pass} UTC)" if last_pass else "and no test run has passed this session"
    print(json.dumps({"systemMessage":
                      f"[verify-gate: {n} code edit(s) {since} — run the tests before reporting done]"}))
    return _done("fired", f"{n} unverified edits")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
