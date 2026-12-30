"""quick_loop_guard PreToolUse hook (SIMP-D2-304): Quick-mode same-check circuit
breaker. After N consecutive failures of the same (kind, command) in one user
turn (default 3, configurable), blocks code mutations and further test/lint/build
runs while keeping inspection and ticket/memory bookkeeping open, logs every
trigger to hooks.db, and resets on a pass of that check or the next real user
prompt (protocol_gate TURN_HOOK)."""
import contextlib
import io
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

import quick_loop_guard
from memory import hook_state, protocol_gate
from project_relay import generated


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    monkeypatch.setattr(quick_loop_guard, "_REPO_ROOT", tmp_path)
    monkeypatch.delenv(quick_loop_guard.ENV_THRESHOLD, raising=False)
    monkeypatch.setattr(generated, "watched_edit_tools", lambda proj=None: set())
    monkeypatch.setattr(generated, "watched_read_only_actions", lambda proj=None: {})

    def fail(cmd="pytest tests/test_a.py", kind="test", session_id="s1"):
        hook_state.log_evidence(session_id, kind, "Bash", 0, cmd)

    def ok(cmd="pytest tests/test_a.py", kind="test", session_id="s1"):
        hook_state.log_evidence(session_id, kind, "Bash", 1, cmd)

    def run(tool_name, tool_input, session_id="s1", **extra):
        payload = json.dumps({
            "session_id": session_id,
            "tool_name": tool_name,
            "tool_input": tool_input,
            **extra,
        }).encode("utf-8")
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = quick_loop_guard.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    def events(session_id="s1"):
        con = sqlite3.connect(tmp_path / "hooks.db")
        rows = con.execute(
            "SELECT check_name, outcome, reason FROM hook_events "
            "WHERE hook = 'quick_loop_guard' AND session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
        con.close()
        return rows

    return SimpleNamespace(run=run, fail=fail, ok=ok, events=events, tmp=tmp_path)


def test_below_threshold_allows_edits_and_checks(env):
    env.fail("pytest tests/test_a.py")
    env.fail("pytest tests/test_a.py")
    assert env.run("Edit", {"file_path": "a.py"}) == (0, None)
    assert env.run("Bash", {"command": "pytest tests/test_a.py"}) == (0, None)
    assert env.events() == []


def test_different_checks_do_not_combine_into_one_streak(env):
    env.fail("pytest tests/test_a.py")
    env.fail("pytest tests/test_a.py")
    env.fail("pytest tests/test_b.py")
    env.fail("pytest tests/test_b.py")
    env.fail("npm run build", kind="build")
    env.fail("npm run build", kind="build")
    assert env.run("Edit", {"file_path": "a.py"}) == (0, None)
    assert env.run("Bash", {"command": "pytest tests/test_a.py"}) == (0, None)


def test_three_same_check_failures_block_mutations_and_checks_and_log_trigger(env):
    for _ in range(3):
        env.fail("npm --prefix /tmp/app test")

    for tool, inp in [
        ("Edit", {"file_path": "src/a.js"}),
        ("Write", {"file_path": "src/b.js"}),
        ("MultiEdit", {"file_path": "src/c.js"}),
        ("NotebookEdit", {"notebook_path": "nb.ipynb"}),
        ("Bash", {"command": "npm --prefix /tmp/app test"}),
        ("Bash", {"command": "npm run build"}),
        ("Bash", {"command": "ruff check ."}),
    ]:
        rc, out = env.run(tool, inp)
        assert rc == 0 and out is not None
        assert "[quick-loop-guard: test failed 3x in one turn" in out["systemMessage"]
        hso = out["hookSpecificOutput"]
        assert hso["permissionDecision"] == "deny"
        reason = hso["permissionDecisionReason"]
        assert "`debug:`" in reason and "`careful:`" in reason
        assert "npm --prefix /tmp/app test" in reason

    ev = env.events()
    assert len(ev) == 7
    assert all(check == "streak" and outcome == "denied" for check, outcome, _ in ev)


def test_inspection_and_bookkeeping_stay_open_when_tripped(env):
    for _ in range(3):
        env.fail("pytest tests/test_x.py")

    for tool, inp in [
        ("Read", {"file_path": "src/a.py"}),
        ("Grep", {"pattern": "foo"}),
        ("Glob", {"pattern": "*.py"}),
        ("Bash", {"command": "git status"}),
        ("Bash", {"command": "git diff HEAD"}),
        ("Bash", {"command": 'git log --grep "pytest" -5'}),
        ("Bash", {"command": 'venv/Scripts/python.exe src/utils/agent_skills/tickets/ticket_update.py --id SIMP-D2-304 --note "pytest failed 3 times"'}),
        ("Bash", {"command": 'venv/Scripts/python.exe src/utils/agent_skills/memory/memory_write.py --content "npm test failed 3x" --type insight --importance 5 --path simplex_mind/modes'}),
        ("Bash", {"command": "simplex ticket list --status open"}),
        ("Bash", {"command": "cd H:/projects/simplex_mind && simplex memory read --id SIMP-M-D2-1"}),
    ]:
        assert env.run(tool, inp) == (0, None), f"should allow {tool}: {inp}"


def test_same_check_pass_resets_only_that_check(env):
    for _ in range(3):
        env.fail("pytest tests/test_a.py", kind="test")
    # Passing an unrelated build check must NOT clear the failing test streak.
    env.ok("npm run build", kind="build")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    # Passing an unrelated test command must NOT clear test_a's streak either.
    env.ok("pytest tests/test_other.py", kind="test")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    # Passing the SAME check clears it.
    env.ok("pytest tests/test_a.py", kind="test")
    assert env.run("Edit", {"file_path": "a.py"}) == (0, None)


def test_whitespace_normalization_groups_same_command(env):
    env.fail("pytest   tests/test_a.py")
    env.fail("  pytest tests/test_a.py  ")
    env.fail("pytest tests/test_a.py")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_non_quick_modes_and_subagents_are_not_blocked(env):
    for _ in range(4):
        env.fail("pytest tests/test_a.py")

    # Subagent call in Quick mode is allowed
    assert env.run("Edit", {"file_path": "a.py"}, agent_type="implementer-m") == (0, None)

    for mode in ("careful", "debug", "talk"):
        hook_state.set_state(hook_state.MODE_HOOK, "s1", {"mode": mode, "set_at": "2026-12-22 00:00:00"})
        assert env.run("Edit", {"file_path": "a.py"}) == (0, None)

    # Explicit quick mode still enforces the breaker
    hook_state.set_state(hook_state.MODE_HOOK, "s1", {"mode": "quick", "set_at": "2026-12-22 00:00:00"})
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_mcp_edit_blocked_but_mcp_read_only_allowed(env, monkeypatch):
    monkeypatch.setattr(generated, "watched_edit_tools", lambda proj=None: {"mcp__srv__asset"})
    monkeypatch.setattr(generated, "watched_read_only_actions", lambda proj=None: {"mcp__srv__asset": ("get",)})
    for _ in range(3):
        env.fail("pytest tests/test_a.py")

    assert env.run("mcp__srv__other", {"x": 1}) == (0, None)
    assert env.run("mcp__srv__asset", {"action": "get"}) == (0, None)
    _, out = env.run("mcp__srv__asset", {"action": "write"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_configurable_threshold_from_config_and_env(env, monkeypatch):
    cfg_dir = env.tmp / "database"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "config.json").write_text(json.dumps({"quick_failure_threshold": 2}), encoding="utf-8")

    env.fail("pytest tests/test_a.py")
    assert env.run("Edit", {"file_path": "a.py"}) == (0, None)
    env.fail("pytest tests/test_a.py")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    # Config 0 disables the breaker
    (cfg_dir / "config.json").write_text(json.dumps({"quick_failure_threshold": 0}), encoding="utf-8")
    assert env.run("Edit", {"file_path": "a.py"}) == (0, None)

    # Env var overrides config
    monkeypatch.setenv(quick_loop_guard.ENV_THRESHOLD, "2")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_real_user_prompt_via_protocol_gate_resets_breaker_but_notifications_do_not(env, monkeypatch):
    def run_gate(prompt: str):
        payload = json.dumps({"session_id": "s1", "prompt": prompt}).encode("utf-8")
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            protocol_gate.main()

    for _ in range(3):
        env.fail("pytest tests/test_a.py")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    # Task notification must NOT reset the breaker
    run_gate("<task-notification><task-id>t1</task-id><result>done</result></task-notification>")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    # Slash command must NOT reset the breaker
    run_gate("/status")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    # A real user prompt DOES reset the breaker
    run_gate("keep going in Quick, fix line 42")
    assert env.run("Edit", {"file_path": "a.py"}) == (0, None)

    # New failures in the new turn count fresh from 0
    env.fail("pytest tests/test_a.py")
    env.fail("pytest tests/test_a.py")
    assert env.run("Edit", {"file_path": "a.py"}) == (0, None)
    env.fail("pytest tests/test_a.py")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_malformed_stdin_and_internal_error_fail_open(env, monkeypatch):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(b"{broken")))
    assert quick_loop_guard.main() == 0

    def boom(*a, **k):
        raise RuntimeError("db exploded")

    monkeypatch.setattr(quick_loop_guard, "decide", boom)
    rc, out = env.run("Edit", {"file_path": "a.py"})
    assert rc == 0 and out is not None and "[quick-loop-guard degraded: RuntimeError" in out["systemMessage"]
    # Second failure in same session stays silent (once-per-session degraded marker)
    rc2, out2 = env.run("Edit", {"file_path": "a.py"})
    assert rc2 == 0 and out2 is None


def test_long_distinct_commands_via_evidence_capture_do_not_collapse(env, monkeypatch):
    """SIMP-D4-013: three different failing test files under a >120-char (and >512-char)
    prefix must not trip the breaker; three failures of the SAME long command still do."""
    import evidence_capture

    def capture_fail(cmd):
        payload = json.dumps({
            "session_id": "s1",
            "tool_name": "Bash",
            "tool_input": {"command": cmd},
            "tool_response": {"exit_code": 1},
        }).encode("utf-8")
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        assert evidence_capture.main() == 0

    prefix = "cd /home/developer/projects/very-long-repo-folder-name/sub/nested/workspace/dir && venv/bin/python -m pytest tests/integration/long_suite/"
    assert len(prefix) > 120
    capture_fail(prefix + "test_one.py")
    capture_fail(prefix + "test_two.py")
    capture_fail(prefix + "test_three.py")
    assert env.run("Edit", {"file_path": "a.py"}) == (0, None)

    huge_prefix = "pytest " + ("--ignore=very/long/ignored/directory/path/segment " * 15)
    assert len(huge_prefix) > evidence_capture.SHELL_SCOPE_MAX_CHARS
    capture_fail(huge_prefix + "tests/test_a.py")
    capture_fail(huge_prefix + "tests/test_b.py")
    capture_fail(huge_prefix + "tests/test_c.py")
    assert env.run("Edit", {"file_path": "a.py"}) == (0, None)

    # Repeating the exact same huge failing command 3x trips the breaker.
    capture_fail(huge_prefix + "tests/test_a.py")
    capture_fail(huge_prefix + "tests/test_a.py")
    _, out = env.run("Edit", {"file_path": "a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_doc_and_work_scratch_edits_stay_open_when_tripped(env):
    """SIMP-D4-013: doc/note files and .work/ scratch writes remain allowed while tripped."""
    for _ in range(3):
        env.fail("pytest tests/test_x.py")

    for tool, inp in [
        ("Edit", {"file_path": "docs/notes.md"}),
        ("Write", {"file_path": "notes.txt"}),
        ("Edit", {"file_path": ".work/SIMP-D4-013/handover.md"}),
        ("Write", {"file_path": "/repo/.work/SIMP-D4-013/scratch.py"}),
        ("Write", {"file_path": r"C:\repo\.work\SIMP-D4-013\out-report.md"}),
        ("Write", {"file_path": ".work/../README.md"}),
    ]:
        assert env.run(tool, inp) == (0, None), f"should allow {tool}: {inp}"

    _, out = env.run("Edit", {"file_path": "src/app.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"
    reason = out["hookSpecificOutput"]["permissionDecisionReason"]
    assert "resets on the user's next real prompt" in reason
    assert "or a passing run of this check) resets" not in reason


def test_work_parent_traversal_is_blocked_when_tripped(env):
    """SIMP-D1-347 (F2): '..' segments escaping .work/ must not bypass the tripped breaker."""
    for _ in range(3):
        env.fail("pytest tests/test_x.py")

    for tool, inp in [
        ("Edit", {"file_path": ".work/../src/foo.py"}),
        ("Write", {"file_path": "/repo/.work/sub/../../src/foo.py"}),
        ("Write", {"file_path": r"C:\repo\.work\..\src\foo.py"}),
    ]:
        rc, out = env.run(tool, inp)
        assert rc == 0 and out is not None, f"should block {tool}: {inp}"
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny"

    for tool, inp in [
        ("Edit", {"file_path": ".work/SIMP-D1-1/notes.txt"}),
        ("Write", {"file_path": ".work/SIMP-D1-1/brief.py"}),
        ("Edit", {"file_path": ".work/../README.md"}),
    ]:
        assert env.run(tool, inp) == (0, None), f"should allow {tool}: {inp}"


def test_agent_raised_careful_sized_ticket_is_not_blocked_unless_user_typed_quick(env):
    """SIMP-D4-013: when MODE_HOOK is absent, a sized active ticket touched this session
    means the agent raised the task to Careful; switching to a newer unsized ticket returns
    to Quick, and user-typed `quick:` always overrules."""
    db_dir = env.tmp / "database"
    db_dir.mkdir(parents=True, exist_ok=True)
    db_path = db_dir / "tickets.db"
    con = sqlite3.connect(db_path)
    con.execute(
        "CREATE TABLE tickets (id TEXT PRIMARY KEY, status TEXT, size TEXT, "
        "created_at TEXT, updated_at TEXT)"
    )
    con.execute(
        "INSERT INTO tickets VALUES ('SIMP-T9-001', 'in_progress', 'M', "
        "'2026-12-22 10:05:00', '2026-12-22 10:05:00')"
    )
    con.commit()
    con.close()

    hook_state.set_state(hook_state.SESSION_HOOK, "s1", {"session_start": "2026-12-22 10:00:00"})
    for _ in range(3):
        env.fail("pytest tests/test_a.py")

    # Agent-raised Careful (no MODE_HOOK, newest active ticket is sized 'M') -> allowed
    assert env.run("Edit", {"file_path": "src/a.py"}) == (0, None)

    # User explicitly typed `quick:` -> overrules agent-raised Careful -> denied
    hook_state.set_state(hook_state.MODE_HOOK, "s1", {"mode": "quick", "set_at": "2026-12-22 10:06:00"})
    _, out = env.run("Edit", {"file_path": "src/a.py"})
    assert out is not None and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    # Clear MODE_HOOK, touch a newer unsized Quick ticket -> back to Quick -> denied
    hook_state.set_state(hook_state.MODE_HOOK, "s1", {})
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO tickets VALUES ('SIMP-T9-002', 'in_progress', NULL, "
        "'2026-12-22 10:10:00', '2026-12-22 10:10:00')"
    )
    con.commit()
    con.close()
    _, out2 = env.run("Edit", {"file_path": "src/a.py"})
    assert out2 is not None and out2["hookSpecificOutput"]["permissionDecision"] == "deny"
