"""git_commit.py staging contract (SIMP-D2-050): .claude/agents and
.claude/skills are framework content and get staged; anything untracked that
is NOT staged is listed BEFORE the commit so a commit message can never claim
content the commit lacks."""
import subprocess
from types import SimpleNamespace

import pytest

import git_commit


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "brain"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=root, check=True)
    (root / "src").mkdir()
    (root / "src" / "tool.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    return root


def _commit(msg="m", paths=None):
    git_commit.cmd_commit(SimpleNamespace(message=msg, paths=paths))


def _tracked(root):
    out = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True)
    return set(out.stdout.split())


def test_claude_agents_and_skills_are_staged(repo):
    (repo / ".claude" / "agents").mkdir(parents=True)
    (repo / ".claude" / "agents" / "scribe.md").write_text("# scribe\n", encoding="utf-8")
    (repo / ".claude" / "skills" / "x").mkdir(parents=True)
    (repo / ".claude" / "skills" / "x" / "SKILL.md").write_text("# s\n", encoding="utf-8")
    _commit("add agents")
    tracked = _tracked(repo)
    assert ".claude/agents/scribe.md" in tracked
    assert ".claude/skills/x/SKILL.md" in tracked


def test_local_claude_state_is_not_staged(repo):
    (repo / ".claude").mkdir()
    (repo / ".claude" / "settings.local.json").write_text("{}", encoding="utf-8")
    (repo / ".claude" / "scheduled_tasks.lock").write_text("", encoding="utf-8")
    _commit("framework only")
    tracked = _tracked(repo)
    assert "src/tool.py" in tracked
    assert not any(p.startswith(".claude/") for p in tracked)


def test_untracked_files_are_listed_before_commit(repo, capsys):
    (repo / "notes.txt").write_text("scratch\n", encoding="utf-8")
    _commit("framework only")
    out = capsys.readouterr().out
    assert "NOT staged (untracked" in out
    assert "notes.txt" in out
    # and the listing precedes the commit line
    assert out.index("notes.txt") < out.index("[git_commit] Committed")
    assert "notes.txt" not in _tracked(repo)


# ── SIMP-D2-088: git add fails cleanly, retries once on a held index.lock ────

def _fake_git(results):
    """Return a _git replacement that serves the queued (returncode, stderr) for
    'add' calls and passes everything else through to the real helper."""
    real = git_commit._git
    calls = []

    def fake(*args, check=True):
        if args and args[0] == "add":
            calls.append(args)
            rc, err = results.pop(0)
            return subprocess.CompletedProcess(list(args), rc, stdout="", stderr=err)
        return real(*args, check=check)

    return fake, calls


def test_git_add_retries_once_on_index_lock(repo, monkeypatch):
    monkeypatch.setattr(git_commit, "ADD_RETRY_DELAY", 0)
    fake, calls = _fake_git([(128, "fatal: Unable to create '.git/index.lock': File exists."), (0, "")])
    monkeypatch.setattr(git_commit, "_git", fake)
    git_commit._git_add(["src/"])  # no exception, no exit
    assert len(calls) == 2


def test_git_add_other_failure_exits_cleanly(repo, monkeypatch, capsys):
    fake, calls = _fake_git([(128, "fatal: pathspec 'nope' did not match any files")])
    monkeypatch.setattr(git_commit, "_git", fake)
    with pytest.raises(SystemExit) as exc:
        git_commit._git_add(["nope"])
    assert exc.value.code == 1 and len(calls) == 1
    err = capsys.readouterr().err
    assert "[git_commit] git add failed (exit 128): fatal: pathspec 'nope'" in err


def test_git_add_lock_persisting_exits_cleanly(repo, monkeypatch, capsys):
    monkeypatch.setattr(git_commit, "ADD_RETRY_DELAY", 0)
    lock = "fatal: Unable to create '.git/index.lock': File exists."
    fake, calls = _fake_git([(128, lock), (128, lock)])
    monkeypatch.setattr(git_commit, "_git", fake)
    with pytest.raises(SystemExit):
        git_commit._git_add(["src/"])
    assert len(calls) == 2 and "index.lock" in capsys.readouterr().err


def _checkout(root, branch, new=True):
    args = ["git", "checkout", "-q"] + (["-b"] if new else []) + [branch]
    subprocess.run(args, cwd=root, check=True)


def test_testing_dir_is_staged_on_develop_only(repo, capsys):
    """SIMP-D2-123: the brain testing/ tree is develop-only; a blanket commit on
    any other branch must leave it untracked and say so."""
    _commit("base")
    (repo / "testing" / "2026-09-07").mkdir(parents=True)
    (repo / "testing" / "2026-09-07" / "01-x-manual-tests.md").write_text("- [ ] a\n", encoding="utf-8")
    _checkout(repo, "some-project")
    (repo / "src" / "tool.py").write_text("x = 2" + chr(10), encoding="utf-8")
    _commit("project branch commit")
    out = capsys.readouterr().out
    assert "testing/2026-09-07/01-x-manual-tests.md" not in _tracked(repo)
    assert "Skipping testing/ on branch 'some-project'" in out
    _checkout(repo, "develop")
    (repo / "src" / "tool.py").write_text("x = 3" + chr(10), encoding="utf-8")
    _commit("develop commit")
    assert "testing/2026-09-07/01-x-manual-tests.md" in _tracked(repo)


def test_explicit_paths_stage_testing_anywhere(repo):
    _commit("base")
    _checkout(repo, "other")
    (repo / "testing").mkdir()
    (repo / "testing" / "t.md").write_text("- [ ] a\n", encoding="utf-8")
    _commit("forced", paths=["testing/t.md"])
    assert "testing/t.md" in _tracked(repo)
