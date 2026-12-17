"""git_commit.py multi-CLI staging and generated-path rules (SIMP-D1-198, SIMP-D1-319):
.claude/, .agents/, .hermes/skills/, .hermes/agents/, and .hermes/model_map.json are
framework content and staged; generated .hermes/*--* and .hermes/model_map.local.json
paths, along with .hermes/config.yaml and .hermes/plans/, are never staged."""
import subprocess
from types import SimpleNamespace

import pytest

import git_commit
import test_git_commit

repo = test_git_commit.repo          # temp brain repo with src/tool.py
_commit = test_git_commit._commit
_tracked = test_git_commit._tracked


def test_claude_agents_hermes_are_all_staged(repo):
    (repo / ".claude" / "agents").mkdir(parents=True)
    (repo / ".claude" / "agents" / "scribe.md").write_text("# scribe\n", encoding="utf-8")
    (repo / ".claude" / "skills" / "x").mkdir(parents=True)
    (repo / ".claude" / "skills" / "x" / "SKILL.md").write_text("# s\n", encoding="utf-8")
    (repo / ".claude" / "settings.json").write_text("{}", encoding="utf-8")

    (repo / ".agents" / "agents").mkdir(parents=True)
    (repo / ".agents" / "agents" / "scribe.md").write_text("# agy scribe\n", encoding="utf-8")
    (repo / ".agents" / "model_map.json").write_text("{}", encoding="utf-8")

    (repo / ".hermes" / "skills" / "x").mkdir(parents=True)
    (repo / ".hermes" / "skills" / "x" / "SKILL.md").write_text("# hs\n", encoding="utf-8")
    (repo / ".hermes" / "agents").mkdir(parents=True)
    (repo / ".hermes" / "agents" / "scribe.md").write_text("# h scribe\n", encoding="utf-8")
    (repo / ".hermes" / "model_map.json").write_text("{}", encoding="utf-8")

    _commit("framework only")
    tracked = _tracked(repo)
    assert {
        "src/tool.py",
        ".claude/agents/scribe.md",
        ".claude/skills/x/SKILL.md",
        ".claude/settings.json",
        ".agents/agents/scribe.md",
        ".agents/model_map.json",
        ".hermes/skills/x/SKILL.md",
        ".hermes/agents/scribe.md",
        ".hermes/model_map.json",
    } <= tracked


def test_hermes_runtime_and_generated_paths_are_not_staged(repo):
    """A blanket commit stages .hermes/skills/, .hermes/agents/, and .hermes/model_map.json,
    never config.yaml, plans/, generated *--* roles/skills, or model_map.local.json."""
    (repo / ".hermes" / "skills" / "x").mkdir(parents=True)
    (repo / ".hermes" / "skills" / "x" / "SKILL.md").write_text("# s\n", encoding="utf-8")
    (repo / ".hermes" / "skills" / "alpha--proc").mkdir(parents=True)
    (repo / ".hermes" / "skills" / "alpha--proc" / "SKILL.md").write_text("# gen\n", encoding="utf-8")
    (repo / ".hermes" / "agents").mkdir(parents=True)
    (repo / ".hermes" / "agents" / "scribe.md").write_text("# scribe\n", encoding="utf-8")
    (repo / ".hermes" / "agents" / "alpha--builder.md").write_text("# gen\n", encoding="utf-8")
    (repo / ".hermes" / "model_map.json").write_text("{}", encoding="utf-8")
    (repo / ".hermes" / "model_map.local.json").write_text("{}", encoding="utf-8")
    (repo / ".hermes" / "config.yaml").write_text("hooks: {}\n", encoding="utf-8")
    (repo / ".hermes" / "plans").mkdir()
    (repo / ".hermes" / "plans" / "p.md").write_text("# p\n", encoding="utf-8")
    _commit("framework only")
    tracked = _tracked(repo)
    assert {p for p in tracked if p.startswith(".hermes/")} == {
        ".hermes/skills/x/SKILL.md",
        ".hermes/agents/scribe.md",
        ".hermes/model_map.json",
    }


@pytest.mark.parametrize("path,expected", [
    (".hermes/agents/a--b.md", True),
    (".HERMES/Agents/a--b.md", True),
    (".hermes/skills/a--b/", True),
    (".hermes/skills/a--b/SKILL.md", True),
    (".hermes/model_map.local.json", True),
    (".hermes/agents/scribe.md", False),
    (".hermes/agents/sub/a--b.md", False),
    (".hermes/skills/delegated-work/SKILL.md", False),
    (".hermes/model_map.json", False),
])
def test_hermes_is_generated(path, expected):
    assert git_commit._is_generated(path) is expected


@pytest.mark.parametrize("rel", [
    ".hermes/agents/alpha--builder.md",
    ".hermes/skills/alpha--proc/SKILL.md",
    ".hermes/model_map.local.json",
])
def test_force_staged_hermes_generated_path_is_refused(repo, capsys, rel):
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "-f", rel], cwd=repo, check=True)
    with pytest.raises(SystemExit) as exc:
        git_commit.cmd_commit(SimpleNamespace(message="m", paths=["src/tool.py"]))
    assert exc.value.code == 1
    assert f"REFUSED generated path: {rel}" in capsys.readouterr().err
