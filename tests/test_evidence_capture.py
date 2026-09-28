"""evidence_capture PostToolUse hook (SIMP-D2-042): edits become 'edit' rows
scoped by suffix (docs flagged), classified shell commands become
test/lint/build rows with pass/fail taken from the tool response — unknown
stays NULL. Always exit 0, never a decision."""
import io
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

import evidence_capture
from memory import hook_state


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")

    def run(tool_name, tool_input, tool_response=None, session_id="s1"):
        payload = json.dumps({"session_id": session_id, "tool_name": tool_name,
                              "tool_input": tool_input, "tool_response": tool_response,
                              "cwd": str(tmp_path)}).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = evidence_capture.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    def rows():
        con = sqlite3.connect(tmp_path / "hooks.db")
        r = con.execute("SELECT kind, tool, passed, scope FROM evidence ORDER BY id").fetchall()
        con.close()
        return r

    return SimpleNamespace(run=run, rows=rows, tmp=tmp_path)


@pytest.mark.parametrize("cmd,kind", [
    ("venv/Scripts/python.exe -m pytest -q tests/", "test"),
    ("pytest", "test"),
    ("npm test", "test"),
    ("dotnet test Foo.csproj", "test"),
    ("unity command run_tests --mode EditMode", "test"),
    ("make test", "test"),
    ("venv/Scripts/ruff.exe check .", "lint"),
    ("ruff check src", "lint"),
    ("eslint .", "lint"),
    ("simplex doctor", "build"),
    ("py src/utils/agent_skills/doctor.py", "build"),
    ("npm run build", "build"),
    ("git status", None),
    ("ls -la", None),
    ("echo pytest is great", "test"),  # accepted false positive: word-level classifier
])
def test_classifier_table(cmd, kind):
    assert evidence_capture.classify(cmd) == kind


def test_passed_from_exit_status_keys_and_text():
    assert evidence_capture.passed_from_response("test", {"exit_code": 0, "stdout": "boom failed"}) == 1
    assert evidence_capture.passed_from_response("test", {"exit_code": 1, "stdout": "5 passed"}) == 0
    assert evidence_capture.passed_from_response("test", {"interrupted": True}) == 0
    assert evidence_capture.passed_from_response("test", {"stdout": "...\nExit code: 2"}) == 0
    assert evidence_capture.passed_from_response("test", {"stdout": "12 passed in 0.3s"}) == 1
    assert evidence_capture.passed_from_response("test", {"stdout": "1 failed, 11 passed"}) == 0
    assert evidence_capture.passed_from_response("lint", "All checks passed!") == 1
    assert evidence_capture.passed_from_response("lint", "Found 3 errors.") == 0
    assert evidence_capture.passed_from_response("build", {"stdout": "doctor: HEALTHY"}) == 1
    assert evidence_capture.passed_from_response("test", {"stdout": "nothing conclusive"}) is None
    # measured harness shape: no exit code, pytest -q leaves only the progress line
    assert evidence_capture.passed_from_response(
        "test", {"interrupted": False, "isImage": False, "noOutputExpected": False,
                 "stderr": "", "stdout": "......... [100%]"}) == 1
    assert evidence_capture.passed_from_response(
        "test", {"stdout": "FAILED tests/test_x.py::test_y - assert 1 == 2\n1 failed, 3 passed"}) == 0


def test_edits_and_docs_scope(env):
    rc, out = env.run("Edit", {"file_path": str(env.tmp / "src" / "tool.py")})
    assert rc == 0 and out is None
    env.run("Write", {"file_path": str(env.tmp / "README.md")})
    assert env.rows() == [("edit", "Edit", None, ".py"), ("edit", "Write", None, "docs:.md")]


def test_shell_runs_recorded_with_verdict(env):
    env.run("Bash", {"command": "pytest -q"}, {"stdout": "3 passed in 0.1s", "stderr": "", "interrupted": False})
    env.run("Bash", {"command": "ruff check ."}, {"stdout": "Found 2 errors.", "stderr": "", "interrupted": False})
    env.run("PowerShell", {"command": "git status"}, {"stdout": "clean"})
    rows = env.rows()
    assert rows[0][:3] == ("test", "Bash", 1) and rows[0][3].startswith("pytest")
    assert rows[1][:3] == ("lint", "Bash", 0)
    assert len(rows) == 2  # git status is unclassified, not evidence


def test_raw_response_keys_are_logged_for_parser_audit(env):
    env.run("Bash", {"command": "pytest"}, {"stdout": "1 passed", "stderr": "", "interrupted": False})
    con = sqlite3.connect(env.tmp / "hooks.db")
    (reason,) = con.execute("SELECT reason FROM hook_events WHERE hook='evidence_capture' ORDER BY id DESC LIMIT 1").fetchone()
    con.close()
    assert "keys=['interrupted', 'stderr', 'stdout']" in reason and "passed=1" in reason


def test_malformed_stdin_fails_open(monkeypatch, env):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(b"{not json")))
    assert evidence_capture.main() == 0
