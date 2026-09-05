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
