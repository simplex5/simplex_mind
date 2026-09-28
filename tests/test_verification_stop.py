"""verification_stop Stop hook (SIMP-D2-042, warn-only): nags once when code
edits exist with no passing test/lint since; quiet when tests passed after
the last edit, when only docs were edited, or on stop_hook_active re-entry."""
import io
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

import verification_stop
from memory import hook_state


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    clock = {"t": 0}

    def evidence(kind, passed=None, scope=None, session_id="s1"):
        # explicit, strictly increasing timestamps so ordering is deterministic
        clock["t"] += 1
        con = hook_state.get_connection()
        con.execute("INSERT INTO evidence (session_id, kind, tool, passed, scope, created_at) "
                    "VALUES (?, ?, 'x', ?, ?, ?)",
                    (session_id, kind, passed, scope, f"2026-09-05 10:00:{clock['t']:02d}"))
        con.commit()
        con.close()

    def run(session_id="s1", stop_hook_active=False):
        payload = json.dumps({"session_id": session_id, "stop_hook_active": stop_hook_active}).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = verification_stop.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    def outcomes():
        con = sqlite3.connect(tmp_path / "hooks.db")
        r = [tuple(x) for x in con.execute(
            "SELECT outcome, reason FROM hook_events WHERE hook='verification_stop' ORDER BY id")]
        con.close()
        return r

    return SimpleNamespace(evidence=evidence, run=run, outcomes=outcomes)


def test_nags_once_for_unverified_code_edits(env):
    env.evidence("edit", scope=".py")
    env.evidence("edit", scope=".py")
    rc, out = env.run()
    assert rc == 0
    assert out["systemMessage"].startswith("[verify-gate: 2 code edit(s)")
    assert "decision" not in json.dumps(out)  # warn-only v1
    rc, out = env.run()
    assert out is None
    assert env.outcomes()[-2:] == [("fired", "2 unverified edits"), ("skipped", "already-nagged")]


def test_quiet_when_tests_passed_after_last_edit(env):
    env.evidence("edit", scope=".py")
    env.evidence("test", passed=1)
    rc, out = env.run()
    assert out is None and env.outcomes()[-1] == ("skipped", "verified")


def test_failed_run_does_not_count_as_verification(env):
    env.evidence("edit", scope=".py")
    env.evidence("test", passed=0)
    rc, out = env.run()
    assert out and "1 code edit(s)" in out["systemMessage"]


def test_edits_after_a_pass_nag_again(env):
    env.evidence("edit", scope=".py")
    env.evidence("test", passed=1)
    assert env.run()[1] is None
    env.evidence("edit", scope=".cs")
    out = env.run()[1]
    assert out and "1 code edit(s) since the last passing test run" in out["systemMessage"]


def test_docs_only_edits_are_exempt(env):
    env.evidence("edit", scope="docs:.md")
    env.evidence("edit", scope="docs:.txt")
    assert env.run()[1] is None and env.outcomes()[-1] == ("skipped", "no-code-edits")


def test_stop_hook_active_reentry_is_silent(env):
    env.evidence("edit", scope=".py")
    assert env.run(stop_hook_active=True)[1] is None
    assert env.outcomes()[-1] == ("skipped", "stop-hook-active")


def test_sessions_do_not_share_evidence(env):
    env.evidence("edit", scope=".py", session_id="other")
    assert env.run("s1")[1] is None


def test_doctor_requires_both_hooks(tmp_path):
    import doctor
    root = tmp_path / "brain"
    (root / ".claude").mkdir(parents=True)
    (root / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"command": "session_digest.py subconscious_recall.py protocol_gate.py conversation_ingest.py "
                    "pretooluse_gate.py push_guard.py memory_recall.py"}]}]}}), encoding="utf-8")
    res = doctor.check_hooks(root)
    assert res["level"] == doctor.FAIL
    assert "evidence_capture.py" in res["detail"] and "verification_stop.py" in res["detail"]
