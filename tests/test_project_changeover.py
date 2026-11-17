"""The changeover refusals of `simplex project use` (SIMP-D2-179, project layer spec 6
item 2, ruling 1 of memory #576): a project whose old brain branch still carries more
than its systems.md section, or shares no history with develop, is refused until its
manifest exists or the branch is archived. Hermetic: a temp git repo per case."""
import subprocess

import pytest

from project_relay import changeover


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "core.fsmonitor=false", *args],
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout


def _commit(repo, files, message):
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        _git(repo, "add", rel)
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def brain(tmp_path):
    """A brain repo on develop with one commit; branch(name, files) makes a
    branch off it carrying `files` and returns to develop."""
    repo = tmp_path / "brain"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "develop")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "core.fsmonitor", "false")
    _commit(repo, {"README": "x\n", "database/memory/systems.md": "# Systems\n"}, "base")

    def branch(name, files):
        _git(repo, "branch", name)
        _git(repo, "symbolic-ref", "HEAD", f"refs/heads/{name}")   # no checkout: the index follows
        _git(repo, "reset", "-q", "--hard")
        _commit(repo, files, "branch work")
        _git(repo, "symbolic-ref", "HEAD", "refs/heads/develop")
        _git(repo, "reset", "-q", "--hard")
    return repo, branch


def _project(tmp_path, branch="alpha-branch", **extra):
    path = tmp_path / "proj_alpha"
    path.mkdir(exist_ok=True)
    return {"name": "alpha", "path": str(path), "branch": branch, **extra}


def test_no_branch_key_goes_on(brain, tmp_path):
    repo, _ = brain
    assert changeover.refusal(_project(tmp_path, branch=None), repo) is None


def test_a_branch_that_does_not_exist_goes_on(brain, tmp_path):
    repo, _ = brain
    assert changeover.refusal(_project(tmp_path, branch="archived-long-ago"), repo) is None


def test_only_systems_md_and_testing_go_on(brain, tmp_path):
    repo, branch = brain
    branch("alpha-branch", {"database/memory/systems.md": "# Systems\n### Alpha\n",
                            "testing/2026-10-20/01-x-manual-tests.md": "- [ ] x\n"})
    assert changeover.refusal(_project(tmp_path), repo) is None


def test_an_empty_branch_goes_on(brain, tmp_path):
    repo, _ = brain
    _git(repo, "branch", "alpha-branch")
    assert changeover.refusal(_project(tmp_path), repo) is None


CARRIED = {
    ".claude/agents/a1.md": "a", ".claude/agents/a2.md": "a", ".claude/agents/a3.md": "a",
    ".claude/agents/a4.md": "a", ".claude/agents/a5.md": "a", ".claude/agents/a6.md": "a",
    ".claude/skills/deploy/SKILL.md": "s",
    ".claude/settings.json": "{}",
    "src/utils/agent_skills/tool.py": "x = 1\n",
    "tests/test_tool.py": "x = 1\n",
    "database/memory/MEMORY.md": "m\n",
    "database/memory/systems.md": "# Systems\n### Alpha\n",
}


def test_a_branch_carrying_more_is_refused_naming_each_group(brain, tmp_path):
    repo, branch = brain
    branch("alpha-branch", CARRIED)
    message = changeover.refusal(_project(tmp_path), repo)
    assert message == (
        "project alpha cannot be switched on yet: its brain branch alpha-branch carries more than its "
        "systems.md section - agents: .claude/agents/a1.md, .claude/agents/a2.md, .claude/agents/a3.md, "
        ".claude/agents/a4.md +2 more; skills: .claude/skills/deploy/SKILL.md; settings: "
        ".claude/settings.json; brain code: src/utils/agent_skills/tool.py, tests/test_tool.py; "
        "other: database/memory/MEMORY.md. Write the project's manifest (docs/project-layer-spec.md "
        "section 3) first, or wait for its migration (plan step C13); nothing was changed. Branch mode "
        "still works: simplex project use --clear, then on your word simplex project clean --all, then git checkout "
        "alpha-branch")


def test_only_the_non_empty_groups_are_named(brain, tmp_path):
    repo, branch = brain
    branch("alpha-branch", {"scripts/run.sh": "echo\n"})
    message = changeover.refusal(_project(tmp_path), repo)
    assert "section - brain code: scripts/run.sh. Write" in message
    assert "agents:" not in message and "other:" not in message


def test_a_manifest_waives_the_refusal(brain, tmp_path):
    repo, branch = brain
    branch("alpha-branch", CARRIED)
    project = _project(tmp_path)
    assert changeover.refusal(project, repo) is not None
    (tmp_path / "proj_alpha" / "simplex.yaml").write_text("version: 1\n", encoding="utf-8")
    assert changeover.refusal(project, repo) is None


def test_a_named_manifest_that_is_missing_does_not_waive(brain, tmp_path):
    repo, branch = brain
    branch("alpha-branch", CARRIED)
    assert changeover.refusal(_project(tmp_path, manifest="simplex/project.yaml"), repo).startswith(
        "project alpha cannot be switched on yet: its brain branch alpha-branch carries more")


def test_a_branch_with_no_common_history_is_refused(brain, tmp_path):
    repo, _ = brain
    _git(repo, "checkout", "-q", "--orphan", "alpha-branch")     # the temp repo only
    _git(repo, "rm", "-rq", "--cached", ".")
    _commit(repo, {"other.txt": "old\n"}, "old history")
    _git(repo, "checkout", "-q", "-f", "develop")
    assert changeover.refusal(_project(tmp_path), repo) == (
        "project alpha cannot be switched on yet: its brain branch alpha-branch shares no history with "
        "develop (old history). It is migrated by hand (plan step C13); nothing was changed. Branch mode "
        "still works: simplex project use --clear, then on your word simplex project clean --all, then git checkout "
        "alpha-branch")


def test_a_branch_name_starting_with_a_dash_is_refused(brain, tmp_path):
    repo, _ = brain
    assert changeover.refusal(_project(tmp_path, branch="--output=x"), repo) == (
        "project alpha: cannot check its brain branch --output=x (a branch name cannot start with -); "
        "nothing was changed")


def test_any_other_git_failure_is_refused(brain, tmp_path):
    repo, _ = brain
    _git(repo, "branch", "alpha-branch")
    _git(repo, "branch", "-m", "develop", "main")          # no develop: merge-base fails with 128
    message = changeover.refusal(_project(tmp_path), repo)
    assert message.startswith("project alpha: cannot check its brain branch alpha-branch (")
    assert message.endswith("); nothing was changed")


def test_outside_a_git_repo_is_refused(tmp_path):
    folder = tmp_path / "not-a-repo"
    folder.mkdir()
    message = changeover.refusal(_project(tmp_path), folder)
    assert message.startswith("project alpha: cannot check its brain branch alpha-branch (")


def test_git_missing_is_refused(brain, tmp_path, monkeypatch):
    repo, _ = brain

    def missing(*a, **kw):
        raise FileNotFoundError("git")
    monkeypatch.setattr(changeover.subprocess, "run", missing)
    assert changeover.refusal(_project(tmp_path), repo) == (
        "project alpha: cannot check its brain branch alpha-branch (git not found); nothing was changed")


def test_git_never_checks_out(brain, tmp_path, monkeypatch):
    repo, branch = brain
    branch("alpha-branch", CARRIED)
    seen = []
    real = subprocess.run

    def spy(cmd, *a, **kw):
        seen.append(cmd)
        return real(cmd, *a, **kw)
    monkeypatch.setattr(changeover.subprocess, "run", spy)
    changeover.refusal(_project(tmp_path), repo)
    assert seen and all("checkout" not in cmd and "core.fsmonitor=false" in cmd for cmd in seen)
    assert seen[-1][-1] == "--"
