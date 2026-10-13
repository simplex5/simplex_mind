"""evidence_capture PostToolUse hook (SIMP-D2-042): edits become 'edit' rows
scoped by suffix (docs flagged), classified shell commands become
test/lint/build rows with pass/fail taken from the tool response — unknown
stays NULL. A commit becomes a 'commit' row beside them (SIMP-D1-079).
Always exit 0, never a decision."""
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


# ── SIMP-D1-079: a commit is evidence that a piece of work was completed ─────

@pytest.mark.parametrize("cmd,expected", [
    ('git commit -m "feat: x"', True),
    ("git add a.py && git commit -m x", True),
    ("git -C /repo commit -m x", True),
    ("git -c user.name=simplex5 commit --amend --no-edit", True),
    ('venv/bin/python src/utils/agent_skills/git_commit.py commit -m "task: y"', True),
    ('py "src/utils/agent_skills/git_commit.py" commit -m "task: y"', True),
    ('git -C "/c/Users/First Last/proj" commit -m "x"', True),      # a quoted path with a space
    ("git --no-pager commit -m x", True),
    ('git commit -m "$(cat <<\'EOF\'\nfix: it\'s done\nEOF\n)"', True),
    ('grep -rn "git commit" src', False),                           # a quoted mention is not a commit
    ("ticket_update.py --id X-1 --note 'next: git commit the fix'", False),
    # the brain's own commit command, only mentioned
    ('ticket_update.py --id X-1 --note "ran: git_commit.py commit -m x. Committed: [develop 5d16e82] feat"', False),
    ('grep -rn "git_commit.py commit" src', False),
    ("cat > probe.py <<'EOF'\nrun('git commit -m x')\nprint(\"git_commit.py commit\")\nEOF\npython probe.py", False),
    ("cat <<EOF > notes.txt\nnext: git commit the fix, it's ready\nEOF", False),
    ("cat > m.txt <<'END-MSG'\nthen git commit it\nEND-MSG", False),         # a delimiter with a hyphen
    ("cat > m.txt <<\\EOF\nthen git commit it\nEOF", False),                # a backslash-quoted delimiter
    ("cat <<EOF | git commit -F -\nfeat: x\nEOF", True),                     # a commit on the opening line
    ("python - <<'EOF' && git commit -m x\nprint(1)\nEOF", True),
    ('py "/c/my brain/src/utils/agent_skills/git_commit.py" commit -m "task: y"', True),  # the script's quoted path
    ("git log --grep commit", False),
    ("git commit-tree abc123", False),
    ("git status", False),
    ("git log --oneline -5", False),
    ("venv/bin/python src/utils/agent_skills/git_commit.py status", False),
    ("venv/bin/python src/utils/agent_skills/git_commit.py merge-master", False),
])
def test_commit_commands_are_recognised(cmd, expected):
    assert evidence_capture.is_commit(cmd) is expected


def test_a_commit_counts_only_on_its_own_output_line():
    made = evidence_capture.passed_from_response
    assert made("commit", {"stdout": "[develop 51c8349] feat: agent guard\n 3 files changed"}) == 1
    assert made("commit", {"stdout": "[master (root-commit) abc1234] init"}) == 1
    assert made("commit", {"stdout": "[git_commit] Staging:\n  M a.py\n"
                                     "[git_commit] Committed: [develop 51c8349] feat: agent guard"}) == 1
    assert made("commit", {"stdout": "[git_commit] Nothing to commit — working tree clean"}) == 0
    assert made("commit", {"stdout": "", "stderr": "[git_commit] Commit failed: hook declined"}) == 0
    assert made("commit", {"stdout": "", "stderr": "fatal: not a git repository"}) == 0
    assert made("commit", {"stdout": "[develop 51c8349] x", "interrupted": True}) == 0
    # an exit status says the command ran, not that a commit was made
    assert made("commit", {"exit_code": 0, "stdout": "ok"}) is None
    assert made("commit", {"stdout": "[git_commit] Staging:"}) is None


def test_a_test_run_and_a_commit_in_one_command_are_two_rows(env):
    env.run("Bash", {"command": 'pytest && git commit -m "feat: x"'},
            {"stdout": "3 passed in 0.1s\n[develop abc1234] feat: x\n 1 file changed", "stderr": "",
             "interrupted": False})
    rows = env.rows()
    assert [r[:3] for r in rows] == [("test", "Bash", 1), ("commit", "Bash", 1)]
    assert rows[1][3].startswith("pytest && git commit")


def test_a_commit_alone_is_one_commit_row(env):
    env.run("Bash", {"command": 'venv/bin/python src/utils/agent_skills/git_commit.py commit -m "task: y"'},
            {"stdout": "[git_commit] Committed: [develop abc1234] task: y", "stderr": "", "interrupted": False})
    assert [r[:3] for r in env.rows()] == [("commit", "Bash", 1)]


def test_a_quoted_mention_of_a_commit_leaves_no_commit_row(env):
    """`[INFO 20261013]` has the shape of git's `[branch sha]` line; the command decides."""
    env.run("Bash", {"command": 'grep -rn "git commit" logs/'},
            {"stdout": "[INFO 20261013] starting\nlogs/a.log:3: git commit", "stderr": "", "interrupted": False})
    env.run("Bash", {"command": 'ticket_update.py --id X-1 --note "next: git commit the fix"'},
            {"stdout": '{"success": true}', "stderr": "", "interrupted": False})
    # a note that quotes the commit command and its output, echoed back by the ticket tool
    env.run("Bash", {"command": 'ticket_update.py --id X-1 --note "ran git_commit.py commit -m x; '
                                'output: [git_commit] Committed: [develop 5d16e82] feat"'},
            {"stdout": '{"notes": "[git_commit] Committed: [develop 5d16e82] feat"}', "stderr": "",
             "interrupted": False})
    env.run("Bash", {"command": "cat > p.py <<'EOF'\nprint(\"run git_commit.py commit -m x\")\nEOF\ntail -1 run.log"},
            {"stdout": "[INFO 20261013] starting", "stderr": "", "interrupted": False})
    assert env.rows() == []
