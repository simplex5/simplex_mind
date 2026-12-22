"""evidence_capture PostToolUse hook (SIMP-D2-042): edits become 'edit' rows
scoped by suffix (docs flagged), classified shell commands become
test/lint/build rows with pass/fail taken from the tool response — unknown
stays NULL. A commit becomes a 'commit' row beside them (SIMP-D1-079).
Always exit 0, never a decision."""
import io
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import evidence_capture
from memory import hook_state


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")

    def run(tool_name, tool_input, tool_response=None, session_id="s1", **extra):
        payload = json.dumps({"session_id": session_id, "tool_name": tool_name,
                              "tool_input": tool_input, "tool_response": tool_response,
                              "cwd": str(tmp_path), **extra}).encode()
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
    ("npm run test", "test"),
    ("npm --prefix /tmp/app test", "test"),
    ("npm --prefix /tmp/app run test", "test"),
    ("npm --prefix=/tmp/app test", "test"),
    ("npm -C /tmp/app test", "test"),
    ('npm --prefix "C:/work tree/app" test', "test"),
    ('npm -C "C:/work tree/app" run test', "test"),
    ("npm --prefix ./build test", "test"),
    ("npm --prefix ./contest test", "test"),
    ("node --test", "test"),
    ("node --test tests/a.test.js tests/b.test.js", "test"),
    ("node.exe --test tests/a.test.js", "test"),
    ("dotnet test Foo.csproj", "test"),
    ("unity command run_tests --mode EditMode", "test"),
    ("make test", "test"),
    ("venv/Scripts/ruff.exe check .", "lint"),
    ("ruff check src", "lint"),
    ("eslint .", "lint"),
    ("simplex doctor", "build"),
    ("py src/utils/agent_skills/doctor.py", "build"),
    ("npm run build", "build"),
    ("npm --prefix /tmp/app run build", "build"),
    ("npm --prefix=/tmp/app run build", "build"),
    ("npm -C /tmp/app run build", "build"),
    ('npm -C "C:/work tree/app" run build', "build"),
    ('npm --prefix "C:/work tree/app" run build', "build"),
    ("npm --prefix ./test run build", "build"),
    ("npm --prefix ./build run build", "build"),
    ("node app.js", None),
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
    assert evidence_capture.passed_from_response("test", {"stdout": "this pass through prose is not a runner summary"}) is None
    assert evidence_capture.passed_from_response("test", {"stdout": "ℹ tests 3\nℹ pass 3\nℹ fail 0"}) == 1
    assert evidence_capture.passed_from_response("test", {"stdout": "ℹ tests 3\nℹ pass 2\nℹ fail 1"}) == 0
    assert evidence_capture.passed_from_response("test", {"stdout": "# tests 4\n# pass 4\n# fail 0"}) == 1
    assert evidence_capture.passed_from_response("test", {"stdout": "# tests 4\n# pass 3\n# fail 1"}) == 0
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


# ── SIMP-D2-176: a whole Read of the oversized ref file is recorded ──────────

def _ref_owed(env, session_id="s1"):
    ref = env.tmp / "proj" / "CLAUDE.md.ref"
    ref.parent.mkdir(exist_ok=True)
    ref.write_text("rules\n", encoding="utf-8")
    hook_state.set_state(hook_state.REF_FILE_HOOK, session_id,
                         {"mode": "read", "path": ref.as_posix(), "lines": 1, "read_at": None})
    return ref


def _read_at(session_id="s1"):
    return hook_state.get_state(hook_state.REF_FILE_HOOK, session_id)["read_at"]


def _db_rows(env):
    con = hook_state.get_connection()
    n = sum(con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("hook_events", "hook_session_state", "evidence"))
    con.close()
    return n


@pytest.mark.parametrize("style", ["native", "posix"])
def test_a_whole_read_of_the_ref_file_is_recorded(env, style):
    ref = _ref_owed(env)
    path = str(ref) if style == "native" else ref.as_posix()     # H:\a\b and H:/a/b on Windows
    rc, out = env.run("Read", {"file_path": path})
    assert rc == 0 and out is None
    assert _read_at() and len(_read_at()) == 19
    assert env.rows() == []                                       # no evidence row for a Read


def test_a_read_from_the_top_with_offset_one_counts(env):
    ref = _ref_owed(env)
    env.run("Read", {"file_path": str(ref), "offset": 1})
    assert _read_at()


@pytest.mark.parametrize("extra", [{"offset": 50}, {"limit": 100}, {"offset": 1, "limit": 2000}])
def test_a_partial_read_records_nothing(env, extra):
    ref = _ref_owed(env)
    rc, out = env.run("Read", {"file_path": str(ref), **extra})
    assert rc == 0 and out is None and _read_at() is None


def test_a_read_of_another_file_records_nothing(env):
    _ref_owed(env)
    other = env.tmp / "proj" / "README.md"
    other.write_text("x\n", encoding="utf-8")
    rc, out = env.run("Read", {"file_path": str(other)})
    assert rc == 0 and out is None and _read_at() is None


def test_a_subagents_read_records_nothing(env):
    """A subagent's call carries the parent's session id; agent_type tells it apart.
    Its Read put the file in the subagent's context, not the main agent's."""
    ref = _ref_owed(env)
    before = _db_rows(env)
    rc, out = env.run("Read", {"file_path": str(ref)}, agent_type="scribe")
    assert rc == 0 and out is None and _read_at() is None and _db_rows(env) == before
    env.run("Read", {"file_path": str(ref)})                      # the main agent's own Read
    assert _read_at()


def test_a_read_in_another_session_records_nothing(env):
    ref = _ref_owed(env, "s1")
    env.run("Read", {"file_path": str(ref)}, session_id="s2")
    assert _read_at("s1") is None


@pytest.mark.parametrize("state", [None, {"mode": "inline"},
                                   {"mode": "read", "path": "/x", "lines": 1, "read_at": "2026-10-20 10:00:00"}])
def test_a_read_with_nothing_owed_writes_nothing(env, state):
    if state is not None:
        hook_state.set_state(hook_state.REF_FILE_HOOK, "s1", state)
    before = _db_rows(env)
    rc, out = env.run("Read", {"file_path": str(env.tmp / "any.py")})
    assert rc == 0 and out is None and _db_rows(env) == before


def test_a_broken_state_store_never_prints_on_a_read(env, monkeypatch):
    ref = _ref_owed(env)

    def boom(*a, **kw):
        raise RuntimeError("hooks.db exploded")
    monkeypatch.setattr(hook_state, "get_state", boom)
    rc, out = env.run("Read", {"file_path": str(ref)})
    assert rc == 0 and out is None
    con = sqlite3.connect(env.tmp / "hooks.db")
    (outcome,) = con.execute("SELECT outcome FROM hook_events WHERE hook='evidence_capture' "
                             "ORDER BY id DESC LIMIT 1").fetchone()
    con.close()
    assert outcome == "degraded"


# ── SIMP-D2-177: MCP edit tools from the generation record (spec 5.1) ─────────

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def record(env, monkeypatch):
    """A temp generation record listing mcp__Foo__write_thing as alpha's edit tool."""
    path = env.tmp / "brain-database" / "generated.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"version": 1, "projects": {"alpha": {"edit_tools": ["mcp__Foo__write_thing"]}}}),
                    encoding="utf-8")
    monkeypatch.setattr(evidence_capture.generated, "GENERATED_JSON", path)
    return path


def _events(env):
    con = sqlite3.connect(env.tmp / "hooks.db")
    n = con.execute("SELECT COUNT(*) FROM hook_events WHERE hook='evidence_capture'").fetchone()[0]
    con.close()
    return n


def test_settings_runs_evidence_capture_on_the_exact_tools_and_every_mcp_tool():
    """SIMP-D2-177 review I1: one pure alternation (exact names) and a separate
    group anchored with ^ for the MCP tools (the gate's settings test says why)."""
    import re
    text = (ROOT / ".claude" / "settings.json").read_text(encoding="utf-8")
    groups = [(g.get("matcher", ""), g["hooks"]) for g in json.loads(text)["hooks"]["PostToolUse"]
              if any("evidence_capture.py" in h["command"] for h in g["hooks"])]
    (plain_matcher, plain_hooks), (mcp_matcher, mcp_hooks) = groups
    assert plain_matcher == "Bash|PowerShell|Edit|Write|NotebookEdit|MultiEdit|Read"
    assert re.fullmatch(r"[A-Za-z0-9_|]+", plain_matcher)
    assert mcp_matcher == "^mcp__" and plain_hooks == mcp_hooks      # same command, shell, timeout
    assert "mcp__UnityMCP__" not in text


def test_a_listed_mcp_tool_in_a_stamped_session_is_an_edit(env, record):
    hook_state.stamp_session_start("s1", project="alpha")
    rc, out = env.run("mcp__Foo__write_thing", {"path": "Assets/Scripts/A.cs"}, {})
    assert rc == 0 and out is None
    assert env.rows() == [("edit", "mcp__Foo__write_thing", None, ".cs")]
    env.run("mcp__Foo__write_thing", {"code": "x"}, {})                    # no path: the tool name
    env.run("mcp__Foo__write_thing", {"uri": "file:///notes/plan.md"}, {}, agent_type="scribe")
    assert env.rows()[1:] == [("edit", "mcp__Foo__write_thing", None, "mcp__Foo__write_thing"),
                              ("edit", "mcp__Foo__write_thing", None, "docs:.md")]


@pytest.mark.parametrize("tool,project", [("mcp__Foo__read_thing", "alpha"),
                                          ("mcp__Foo__write_thing", None)])
def test_an_unlisted_tool_or_a_listed_but_not_generated_projects_tool_writes_nothing(env, record, tool, project):
    """An MCP tool alpha's list does not name, in alpha's session; and alpha's
    listed tool in a session that is not alpha's (branch mode), where the record
    generates no project. A generated project's tools are edits in branch mode
    too (C12a design item 4: test_another_generated_projects_edit_tool_is_an_edit)."""
    hook_state.stamp_session_start("s1", project=project)
    rc, out = env.run(tool, {"path": "Assets/Scripts/A.cs"}, {})
    assert rc == 0 and out is None
    assert env.rows() == [] and _events(env) == 0


# ── C12a design item 4: every session watches every generated project's edit tools ──

SIDE_BY_SIDE = {"version": 2,
                "projects": {"alpha": {"edit_tools": ["mcp__Foo__write_thing"]},
                             "beta": {"edit_tools": ["mcp__Bar__write_other"]}},
                "generated": {"beta": {}}, "shared": {}}


@pytest.fixture
def side_by_side(env, monkeypatch):
    """A version-2 record: beta generated, alpha listed but not generated."""
    path = env.tmp / "brain-database" / "generated.json"
    path.parent.mkdir()
    path.write_text(json.dumps(SIDE_BY_SIDE), encoding="utf-8")
    monkeypatch.setattr(evidence_capture.generated, "GENERATED_JSON", path)
    return path


@pytest.mark.parametrize("project", ["alpha", None])           # a session of another project; branch mode
def test_another_generated_projects_edit_tool_is_an_edit(env, side_by_side, project):
    hook_state.stamp_session_start("s1", project=project)
    rc, out = env.run("mcp__Bar__write_other", {"path": "Assets/Scripts/B.cs"}, {})
    assert rc == 0 and out is None
    assert env.rows() == [("edit", "mcp__Bar__write_other", None, ".cs")]


def test_the_sessions_own_list_is_an_edit_when_its_project_is_not_generated(env, side_by_side):
    hook_state.stamp_session_start("s1", project="alpha")
    env.run("mcp__Foo__write_thing", {"path": "Assets/Scripts/A.cs"}, {})
    assert env.rows() == [("edit", "mcp__Foo__write_thing", None, ".cs")]


def test_a_listed_read_action_is_no_edit_and_its_edit_action_is(env, monkeypatch):
    """Plan step C13b: a call whose `action` the record lists as read-only for
    that tool leaves no row (logged as skipped); its other actions are edits.
    Two generated projects' lists are a union; a record from before C13b
    (no read_only_actions) makes every action an edit."""
    path = env.tmp / "brain-database" / "generated.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"version": 2, "projects": {
        "alpha": {"edit_tools": ["mcp__Foo__do"], "read_only_actions": {"mcp__Foo__do": ["list"]}},
        "beta": {"edit_tools": ["mcp__Foo__do"], "read_only_actions": {"mcp__Foo__do": ["get"]}},
        "gamma": {"edit_tools": ["mcp__Old__do"]}},
        "generated": {"alpha": {}, "beta": {}, "gamma": {}}, "shared": {}}), encoding="utf-8")
    monkeypatch.setattr(evidence_capture.generated, "GENERATED_JSON", path)
    for action in ("list", "get"):
        rc, out = env.run("mcp__Foo__do", {"action": action, "path": "Assets/A.cs"}, {})
        assert rc == 0 and out is None
    assert env.rows() == [] and _events(env) == 2
    env.run("mcp__Foo__do", {"action": "write", "path": "Assets/A.cs"}, {})
    env.run("mcp__Old__do", {"action": "list", "path": "Assets/B.cs"}, {})
    assert env.rows() == [("edit", "mcp__Foo__do", None, ".cs"), ("edit", "mcp__Old__do", None, ".cs")]
    con = sqlite3.connect(env.tmp / "hooks.db")
    reasons = [r[0] for r in con.execute("SELECT reason FROM hook_events WHERE hook='evidence_capture' "
                                         "ORDER BY id")]
    con.close()
    assert reasons[:2] == ["read-only-action", "read-only-action"]


@pytest.mark.parametrize("tool,project", [("mcp__Bar__read_other", "alpha"),
                                          ("mcp__Foo__write_thing", "beta"),
                                          ("mcp__Foo__write_thing", None)])
def test_a_tool_no_generated_project_marks_as_an_edit_writes_nothing(env, side_by_side, tool, project):
    hook_state.stamp_session_start("s1", project=project)
    rc, out = env.run(tool, {"path": "Assets/Scripts/A.cs"}, {})
    assert rc == 0 and out is None
    assert env.rows() == [] and _events(env) == 0


@pytest.mark.parametrize("tool,stamp,skipped", [("mcp__Bar__write_other", "alpha", False),
                                                ("mcp__Bar__write_other", "", False),
                                                ("mcp__Bar__read_other", "", True)])
def test_evidence_captures_fast_filter_lets_every_generated_projects_edit_tool_through(
        tmp_path, monkeypatch, tool, stamp, skipped):
    record = tmp_path / "generated.json"
    record.write_text(json.dumps(SIDE_BY_SIDE), encoding="utf-8")
    monkeypatch.setattr(evidence_capture.generated, "GENERATED_JSON", record)
    monkeypatch.setattr(evidence_capture.fastcheck, "HOOKS_DB", str(hook_state.DB_PATH))
    hook_state.stamp_session_start("f1", project=stamp or None)
    payload = json.dumps({"session_id": "f1", "tool_name": tool, "tool_input": {}}).encode()
    assert evidence_capture.fast_not_an_edit(payload) is skipped


def test_the_hook_goes_on_for_another_generated_projects_edit_tool(fast_probe):
    got = fast_probe(EVIDENCE_FILE, "mcp__Bar__write_other", "", SIDE_BY_SIDE)
    assert got["rc"] == "blocked" and got["tried"][:1] == ["memory"], got
    got = fast_probe(EVIDENCE_FILE, "mcp__Bar__read_other", "", SIDE_BY_SIDE)
    assert got == {"rc": 0, "loaded": [], "tried": []}


# ── memory #575: an MCP call that is no edit never loads the memory package ───

EVIDENCE_FILE = ROOT / "src" / "utils" / "agent_skills" / "evidence_capture.py"


@pytest.mark.parametrize("tool,stamp", [("mcp__Foo__read_thing", "alpha"),     # not listed
                                        ("mcp__Foo__write_thing", ""),         # branch-mode stamp
                                        ("mcp__Foo__write_thing", None)])      # no hooks.db
def test_an_mcp_call_that_is_no_edit_exits_before_the_memory_package(fast_probe, tool, stamp):
    got = fast_probe(EVIDENCE_FILE, tool, stamp)
    assert got == {"rc": 0, "loaded": [], "tried": []}


@pytest.mark.parametrize("tool,stamp", [("mcp__Foo__write_thing", "alpha"), ("Edit", None),
                                        ("Bash", None), ("Read", None)])
def test_an_edit_shell_or_read_call_goes_on_to_the_full_path(fast_probe, tool, stamp):
    """Positive control: the same probe sees the memory package import being tried."""
    got = fast_probe(EVIDENCE_FILE, tool, stamp)
    assert got["rc"] == "blocked" and got["tried"][:1] == ["memory"], got


def test_the_fast_check_finds_the_stamp_hook_state_writes(env, record, monkeypatch):
    """SIMP-D2-177 review I2: the stamp is written the real way, through
    hook_state, and evidence capture's fast check reads that project back: the
    listed tool is not skipped, an unlisted one is."""
    monkeypatch.setattr(evidence_capture.fastcheck, "HOOKS_DB", str(hook_state.DB_PATH))
    hook_state.stamp_session_start("tie-1", project="alpha")
    assert evidence_capture.fastcheck.stamped_project("tie-1") == "alpha"

    def payload(tool):
        return json.dumps({"session_id": "tie-1", "tool_name": tool, "tool_input": {}}).encode()
    assert evidence_capture.fast_not_an_edit(payload("mcp__Foo__write_thing")) is False
    assert evidence_capture.fast_not_an_edit(payload("mcp__Foo__read_thing")) is True


# ── SIMP-D2-223: a whole Read of a rule file is recorded for rule_guard ───────

@pytest.fixture
def rules_root(env, monkeypatch):
    import rule_guard
    root = env.tmp / "brain"
    rel = rule_guard.RULES[0]["file"]
    (root / rel).parent.mkdir(parents=True)
    (root / rel).write_text("rules\n", encoding="utf-8")
    monkeypatch.setattr(rule_guard, "_REPO_ROOT", root)
    return SimpleNamespace(root=root, rel=rel, path=root / rel)


def _rule_reads(session_id="s1"):
    """{rule file: read time} from the one-row-per-rule-file records."""
    import rule_guard
    found = {}
    for rule in rule_guard.RULES:
        at = hook_state.get_state(rule_guard.read_hook(hook_state, rule), session_id)
        if at is not None:
            found[rule["file"]] = at
    return found


@pytest.mark.parametrize("style", ["native", "posix"])
def test_a_whole_read_of_a_rule_file_is_recorded(env, rules_root, style):
    path = str(rules_root.path) if style == "native" else rules_root.path.as_posix()
    rc, out = env.run("Read", {"file_path": path})
    assert rc == 0 and out is None
    assert list(_rule_reads()) == [rules_root.rel] and len(_rule_reads()[rules_root.rel]) == 19
    assert env.rows() == []


@pytest.mark.parametrize("extra", [{"limit": 100}, {"offset": 20}])
def test_a_partial_read_of_a_rule_file_records_nothing(env, rules_root, extra):
    env.run("Read", {"file_path": str(rules_root.path), **extra})
    assert _rule_reads() == {}


def test_a_subagents_read_of_a_rule_file_records_nothing(env, rules_root):
    env.run("Read", {"file_path": str(rules_root.path)}, agent_type="scribe")
    assert _rule_reads() == {}


def test_a_rule_file_read_leaves_the_ref_file_owed(env, rules_root):
    """The rule-file record comes first and does not touch the ref-file state."""
    _ref_owed(env)
    env.run("Read", {"file_path": str(rules_root.path)})
    assert list(_rule_reads()) == [rules_root.rel] and _read_at() is None


def test_long_shell_commands_do_not_collide_at_120_or_512_chars(env):
    """SIMP-D4-013: commands sharing a long prefix must keep distinct scopes."""
    prefix_140 = "cd /home/developer/projects/some-very-long-workspace-folder-name/sub/dir && venv/bin/python -m pytest tests/integration/suite_long_name/"
    assert len(prefix_140) > 120
    for tail in ("test_alpha.py", "test_beta.py"):
        env.run("Bash", {"command": prefix_140 + tail}, {"exit_code": 1})

    huge_prefix = "pytest " + ("--ignore=very/long/ignored/directory/path/segment " * 15)
    assert len(huge_prefix) > evidence_capture.SHELL_SCOPE_MAX_CHARS
    for tail in ("tests/test_one.py", "tests/test_two.py"):
        env.run("Bash", {"command": huge_prefix + tail}, {"exit_code": 1})

    scopes = [r[3] for r in env.rows()]
    assert len(scopes) == 4
    assert scopes[0].endswith("test_alpha.py") and scopes[1].endswith("test_beta.py")
    assert scopes[0] != scopes[1]
    assert len(scopes[2]) <= evidence_capture.SHELL_SCOPE_MAX_CHARS
    assert len(scopes[3]) <= evidence_capture.SHELL_SCOPE_MAX_CHARS
    assert scopes[2] != scopes[3] and "[#" in scopes[2] and "[#" in scopes[3]
