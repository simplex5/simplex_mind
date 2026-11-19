"""
Tool: Doctor Stop (Stop hook — SIMP-D2-207)
Purpose: In Quick mode brain work ships with no checklist, so a broken brain
         tool would show no symptom. After every reply in a brain session (no
         active project, or the brain itself registered as the active project),
         and after a reply during which a brain file was edited in a project
         session, run doctor's checks and print the result as one line:

             [doctor: healthy, 3 warnings]
             [doctor: DEGRADED - hooks, memory db; run simplex doctor]

The brain-edit flag is hooks.db's BRAIN_EDIT_HOOK row, set by the ticket gate
(tickets/pretooluse_gate.py) on an edit inside the brain root and cleared here
once the checks have run (a run that raises keeps it). check_local_ci is left out: it is the only check that
calls the network; `simplex doctor` typed by hand still runs every check.

A DEGRADED doctor result is logged `fired`, never `degraded`: doctor's
check_hook_events warns on every `degraded` row for 7 days, and this hook would
feed its own result back into doctor. `degraded` is logged only when the checks
could not run at all (the hook itself is broken), with a
`[doctor: could not run (<ErrorType>) - run simplex doctor]` marker once per
session.

Guarantees: always exits 0, never blocks, prints at most one JSON object
(doctor's own output is captured while it runs), writes only to hooks.db.
"""

import contextlib
import io
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from .memory import hook_state
    from ._common import REPO_ROOT
except ImportError:
    from memory import hook_state
    from _common import REPO_ROOT

HOOK = "doctor_stop"
NAMED = 3   # failing checks named in the DEGRADED marker; the rest are counted


def _doctor():
    """doctor.py, imported when the checks run, inside their try: an import
    error is the hook being broken, reported like any other failure to run."""
    try:
        from . import doctor
    except ImportError:
        import doctor
    return doctor


def is_brain_session(session_id: str) -> bool:
    """True when no project is active, or the active project is the brain
    itself. A resolver that raises counts as a brain session: the health line
    is shown rather than lost."""
    try:
        try:
            from . import project_resolver
        except ImportError:
            import project_resolver
        project_resolver.use_session(session_id)
        active = project_resolver.get_active_project()
        if not active:
            return True
        return Path(active["path"]).expanduser().resolve() == Path(REPO_ROOT).resolve()
    except Exception:
        return True


def _warnings(n: int) -> str:
    return f"{n} warning" if n == 1 else f"{n} warnings"


def summarize(results: list, doctor) -> tuple:
    """(marker, reason) for doctor's results: FAIL and WARN are counted, INFO
    and OK count for nothing."""
    fails = [r for r in results if r.get("level") == doctor.FAIL]
    warns = [r for r in results if r.get("level") == doctor.WARN]
    if not fails:
        text = f"healthy, {_warnings(len(warns))}"
        return f"[doctor: {text}]", text
    names = ", ".join(str(r.get("name")) for r in fails[:NAMED])
    if len(fails) > NAMED:
        names += f" +{len(fails) - NAMED} more"
    return f"[doctor: DEGRADED - {names}; run simplex doctor]", f"DEGRADED: {names}"


def main() -> int:
    t0 = time.time()
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:
        return 0
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]

    def _done(outcome: str, reason: str = "") -> int:
        hook_state.log_event(HOOK, session_id, "invocation", outcome,
                             reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    if data.get("stop_hook_active"):
        return _done("skipped", "stop-hook-active")

    brain = is_brain_session(session_id)
    flag = hook_state.get_state(hook_state.BRAIN_EDIT_HOOK, session_id)
    edited = isinstance(flag, dict) and bool(flag.get("edited_at"))
    if not brain and not edited:
        return _done("skipped", "no-brain-edit")

    try:
        doctor = _doctor()
        sink = io.StringIO()
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            results = doctor.run_checks(REPO_ROOT, skip=(doctor.check_local_ci,))
        marker, reason = summarize(results, doctor)
    except Exception as e:
        state = hook_state.get_state(HOOK, session_id) or {}
        if not state.get("degraded_reported"):
            state["degraded_reported"] = True
            hook_state.set_state(HOOK, session_id, state)
            print(json.dumps({"systemMessage":
                              f"[doctor: could not run ({type(e).__name__}) - run simplex doctor]"}))
        return _done("degraded", type(e).__name__)

    if edited:
        # Cleared only once doctor has run: a run that raised keeps the record
        # of the brain edit, so the next Stop runs again.
        hook_state.set_state(hook_state.BRAIN_EDIT_HOOK, session_id, {})
    print(json.dumps({"systemMessage": marker}))
    return _done("fired", reason)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
