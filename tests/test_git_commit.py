"""git_commit.py staging contract (SIMP-D2-050): .claude/agents and
.claude/skills are framework content and get staged; anything untracked that
is NOT staged is listed BEFORE the commit so a commit message can never claim
content the commit lacks."""
import json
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
    # this repo has no roots, so the file gate would refuse every new file; its own
    # tests (test_git_commit.py, "file gate") build a repo where it runs
    monkeypatch.setattr(git_commit, "_file_gate", lambda added: [])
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


def test_git_add_takes_a_bracketed_name_literally(repo):
    """Final review (older): `--paths "notes[1].md"` stages that file only, never
    a sibling the bracket would match as a glob."""
    (repo / "notes[1].md").write_text("one\n", encoding="utf-8")
    (repo / "notes1.md").write_text("sibling\n", encoding="utf-8")
    git_commit._git_add(["notes[1].md"])
    staged = subprocess.run(["git", "diff", "--cached", "--name-only", "-z"], cwd=repo,
                            capture_output=True, text=True).stdout.split("\0")
    assert [p for p in staged if p] == ["notes[1].md"]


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


@pytest.mark.parametrize("probe", [["-n", "auto"], []])
def test_merge_master_pytest_runs_the_venv_without_q_and_in_parallel_per_the_probe(repo, monkeypatch, probe):
    # merge-master's pytest call (SIMP-D1-135): never -q (pyproject's addopts carries it), -n auto
    # only when pytest-xdist imports under the interpreter that will run the suite.
    bindir = repo / "venv" / ("Scripts" if git_commit.sys.platform.startswith("win") else "bin")
    bindir.mkdir(parents=True)
    (bindir / "python").write_text("", encoding="utf-8")
    probed = []
    monkeypatch.setattr(git_commit.local_ci, "pytest_parallel_args", lambda python: probed.append(python) or probe)
    cmd = git_commit._merge_master_pytest_cmd()
    assert cmd == [str(bindir / "python"), "-m", "pytest"] + probe
    assert "-q" not in cmd
    assert probed == [str(bindir / "python")]


def test_merge_master_pytest_falls_back_to_the_running_python(repo, monkeypatch):
    monkeypatch.setattr(git_commit.local_ci, "pytest_parallel_args", lambda python: [])
    assert git_commit._merge_master_pytest_cmd() == [git_commit.sys.executable, "-m", "pytest"]


def test_merge_master_runs_the_command_it_builds(repo, monkeypatch, capsys):
    # Driven to its pytest call: a red run stops the merge before master is touched.
    for args in (["add", "."], ["commit", "-q", "-m", "base"], ["checkout", "-q", "-b", "develop"]):
        subprocess.run(["git", *args], cwd=repo, check=True)
    green = {ctx: "success" for ctx in git_commit.local_ci.REQUIRED_CONTEXTS}
    monkeypatch.setattr(git_commit.local_ci, "ci_states", lambda sha, repo_root=None: dict(green))
    monkeypatch.setattr(git_commit.local_ci, "pytest_parallel_args", lambda python: ["-n", "auto"])
    real_run, ran = subprocess.run, []

    def fake_run(cmd, *a, **kw):
        if cmd[1:3] == ["-m", "pytest"]:
            ran.append(cmd)
            return subprocess.CompletedProcess(cmd, 1, "1 failed in 0.10s\n", "")
        return real_run(cmd, *a, **kw)
    monkeypatch.setattr(git_commit.subprocess, "run", fake_run)
    with pytest.raises(SystemExit) as exc:
        git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=False))
    assert exc.value.code == 1
    assert ran == [[git_commit.sys.executable, "-m", "pytest", "-n", "auto"]]
    assert "pytest failed" in capsys.readouterr().err


# ── SIMP-D1-347 (F5): merge-master modify/delete conflicts inside testing/ ──

def _mm_repo(tmp_path, monkeypatch):
    root = tmp_path / "mm_brain"
    root.mkdir()
    for args in (
        ["init", "-q", "-b", "master"],
        ["config", "user.email", "t@example.com"],
        ["config", "user.name", "t"],
        ["config", "core.autocrlf", "false"],
    ):
        subprocess.run(["git", *args], cwd=root, check=True)
    _write(root, "src/a.py", "x = 1\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)
    _checkout(root, "develop")
    _write(root, "src/a.py", "x = 2\n")
    _write(root, "testing/2026-01-01/check.md", "- [ ] first\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "add code and checklist"], cwd=root, check=True)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    green = {ctx: "success" for ctx in git_commit.local_ci.REQUIRED_CONTEXTS}
    monkeypatch.setattr(git_commit.local_ci, "ci_states", lambda sha, repo_root=None: dict(green))
    return root


def _mm_git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout.strip()


def test_merge_master_resolves_modify_delete_conflicts_inside_testing(tmp_path, monkeypatch):
    root = _mm_repo(tmp_path, monkeypatch)
    # First merge strips testing/ from master.
    git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    assert _mm_git(root, "ls-tree", "-r", "--name-only", "master", "--", "testing") == ""

    # Second merge modifies BOTH testing/ (already deleted on master) and src/a.py.
    _write(root, "testing/2026-01-01/check.md", "- [ ] updated\n")
    _write(root, "src/a.py", "x = 3\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "update code and checklist"], cwd=root, check=True)

    git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))

    assert _mm_git(root, "branch", "--show-current") == "develop"
    assert _mm_git(root, "show", "master:src/a.py") == "x = 3"
    assert _mm_git(root, "ls-tree", "-r", "--name-only", "master", "--", "testing") == ""
    assert "(testing/ stripped — develop-only)" in _mm_git(root, "log", "-1", "--format=%s", "master")
    assert not (root / ".git" / "MERGE_HEAD").exists()


def test_merge_master_still_aborts_on_conflict_outside_testing(tmp_path, monkeypatch, capsys):
    root = _mm_repo(tmp_path, monkeypatch)
    git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))

    # Create conflicting edit on master for src/a.py.
    _checkout(root, "master", new=False)
    _write(root, "src/a.py", "x = 'master'\n")
    subprocess.run(["git", "add", "src/a.py"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "master change"], cwd=root, check=True)
    master_sha = _mm_git(root, "rev-parse", "master")

    # Modify both testing/ and src/a.py on develop.
    _checkout(root, "develop", new=False)
    _write(root, "testing/2026-01-01/check.md", "- [ ] updated\n")
    _write(root, "src/a.py", "x = 'develop'\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "develop conflicting change"], cwd=root, check=True)

    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    assert exc.value.code == 1
    assert "merge conflict — aborted" in capsys.readouterr().err
    assert not (root / ".git" / "MERGE_HEAD").exists()
    assert _mm_git(root, "branch", "--show-current") == "develop"
    assert _mm_git(root, "rev-parse", "master") == master_sha


def test_merge_master_aborts_on_non_conflict_merge_error(tmp_path, monkeypatch, capsys):
    root = _mm_repo(tmp_path, monkeypatch)
    master_sha = _mm_git(root, "rev-parse", "master")
    real_git = git_commit._git

    def fake_git(*args, check=True):
        if args[:2] == ("merge", "--no-ff"):
            return subprocess.CompletedProcess(list(args), 128, "", "fatal: simulated merge failure\n")
        return real_git(*args, check=check)

    monkeypatch.setattr(git_commit, "_git", fake_git)
    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    assert exc.value.code == 1
    assert "merge conflict — aborted" in capsys.readouterr().err
    assert _mm_git(root, "branch", "--show-current") == "develop"
    assert _mm_git(root, "rev-parse", "master") == master_sha


def test_merge_master_aborts_if_unmerged_paths_remain_after_strip(tmp_path, monkeypatch, capsys):
    root = _mm_repo(tmp_path, monkeypatch)
    git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    master_sha = _mm_git(root, "rev-parse", "master")

    _write(root, "testing/2026-01-01/check.md", "- [ ] updated\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "update checklist"], cwd=root, check=True)

    # Simulate an unmerged entry surviving the DEVELOP_ONLY_DIRS strip loop.
    monkeypatch.setattr(git_commit, "_unmerged_paths", lambda: ["testing/2026-01-01/check.md"])
    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "testing/2026-01-01/check.md" in err
    assert not (root / ".git" / "MERGE_HEAD").exists()
    assert _mm_git(root, "branch", "--show-current") == "develop"
    assert _mm_git(root, "rev-parse", "master") == master_sha


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("testing", True),
        ("testing/2026-01-01/check.md", True),
        ("././testing/check.md", True),
        ("testing\\2026-01-01\\check.md", True),
        ("testing_other/check.md", False),
        (".testing/check.md", False),
        ("src/testing/check.md", False),
        ("", False),
    ],
)
def test_in_develop_only_normalizes_and_checks_boundaries(path, expected):
    assert git_commit._in_develop_only(path) is expected


# ── SIMP-D2-233: the file gate, and commits of paths the archive mover removed ──

KEEP_REL = "database/file_keep.json"


def _keep(root, keep=()):
    data = {"version": 1, "folders": [{"path": "tests/", "reason": "run by pytest"}],
            "runtime": ["database/"], "keep": list(keep)}
    (root / KEEP_REL).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


@pytest.fixture
def brain(tmp_path, monkeypatch):
    """A committed repo with the doc roots and a keep file; the gate runs live."""
    root = tmp_path / "brain"
    (root / "database").mkdir(parents=True)
    for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"],
                 ["config", "core.autocrlf", "false"]):
        subprocess.run(["git", *args], cwd=root, check=True)
    for name in ("README.md", "CLAUDE.md", "AGENTS.md"):
        (root / name).write_text("# doc\n", encoding="utf-8")
    (root / ".gitignore").write_text("database/*\n!database/file_keep.json\n", encoding="utf-8")
    _keep(root)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    return root


def _head(root):
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()


def _write(root, rel, text="x\n"):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_file_gate_refuses_a_new_file_nothing_uses_and_names_both_exits(brain, capsys):
    _write(brain, "src/utils/agent_skills/orphan.py")
    _write(brain, "scratch_unused.txt")                       # untracked, never named by the gate
    before = _head(brain)
    with pytest.raises(SystemExit) as exc:
        _commit("add orphan", paths=["src/utils/agent_skills/orphan.py"])
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert ("[git_commit] REFUSED src/utils/agent_skills/orphan.py: unreached - "
            "no root, import or path string reaches it") in err
    assert "simplex files resolve" in err and KEEP_REL in err                       # way out 1: a keep entry
    assert "link it from a live doc, import it, or name it from a hook" in err       # way out 2: a user
    assert "scratch_unused" not in err
    assert _head(brain) == before
    assert "src/utils/agent_skills/orphan.py" in subprocess.run(
        ["git", "diff", "--cached", "--name-only"], cwd=brain, capture_output=True, text=True).stdout


def test_file_gate_passes_a_new_doc_a_live_doc_links(brain):
    _write(brain, "docs/guide.md", "# guide\n")
    _write(brain, "README.md", "# doc\n\nSee [the guide](docs/guide.md).\n")
    _commit("add guide", paths=["docs/guide.md", "README.md"])
    assert "docs/guide.md" in _tracked(brain)


def test_file_gate_passes_a_kept_file_and_an_expired_keep_is_no_refusal(brain):
    _keep(brain, [{"path": "notes/kept.txt", "reason": "r", "review_by": "2999-01-01"},
                  {"path": "notes/old.txt", "reason": "r", "review_by": "2000-01-01"}])
    _write(brain, "notes/kept.txt")
    _commit("add kept", paths=["notes/kept.txt", KEEP_REL])
    _write(brain, "notes/old.txt")
    _commit("add expired-kept", paths=["notes/old.txt"])
    assert {"notes/kept.txt", "notes/old.txt"} <= _tracked(brain)


def test_file_gate_refuses_only_unused_files(brain, monkeypatch):
    """Final review important 1 (ruling): the gate refuses unreached, doc-only and
    test-only; a sweep-only rule (copy-of-rules, registry-names-missing,
    keep-expired) is never a commit failure."""
    import file_sweep
    rows = [file_sweep.Candidate(f"f_{rule}.md", rule, "why", True) for rule in file_sweep.RULES]
    monkeypatch.setattr(file_sweep, "unreached_among", lambda root, paths: rows)
    refused = git_commit._file_gate(["anything.md"])
    assert [line.split(":")[0] for line in refused] == [
        "REFUSED f_unreached.md", "REFUSED f_doc-only.md", "REFUSED f_test-only.md"]


def test_file_gate_ignores_a_machine_local_keep(brain, capsys):
    """Only the committed keep file lets a new file through: a local keep in this
    machine's state file would pass here and fail the repo-wide test elsewhere."""
    (brain / "database" / "file_sweep_state.json").write_text(json.dumps({"local_keep": [
        {"path": "notes/local.txt", "reason": "mine", "review_by": "2999-01-01"}]}), encoding="utf-8")
    _write(brain, "notes/local.txt")
    with pytest.raises(SystemExit):
        _commit("add it", paths=["notes/local.txt"])
    assert "REFUSED notes/local.txt: unreached" in capsys.readouterr().err


def test_file_gate_asks_about_the_new_path_of_a_moved_file(brain, capsys):
    _keep(brain, [{"path": "notes/kept.txt", "reason": "r", "review_by": "2999-01-01"}])
    _write(brain, "notes/kept.txt")
    _commit("add kept", paths=["notes/kept.txt", KEEP_REL])
    subprocess.run(["git", "mv", "notes/kept.txt", "notes/moved.txt"], cwd=brain, check=True)
    with pytest.raises(SystemExit):
        _commit("move it", paths=["notes/moved.txt"])
    assert "REFUSED notes/moved.txt: unreached" in capsys.readouterr().err


def test_file_gate_degraded_when_the_scan_fails_and_the_commit_goes_on(brain, capsys):
    (brain / KEEP_REL).write_text("{not json", encoding="utf-8")       # the scan cannot load its keep file
    _write(brain, "src/utils/agent_skills/orphan.py")
    _commit("add orphan", paths=["src/utils/agent_skills/orphan.py"])
    out = capsys.readouterr().out
    assert "[file-gate degraded: JSONDecodeError: " in out
    assert "src/utils/agent_skills/orphan.py" in _tracked(brain)


def test_a_removal_only_commit_is_not_scanned_and_takes_a_git_rm_path(brain, monkeypatch, capsys):
    import file_sweep
    asked = []
    monkeypatch.setattr(file_sweep, "unreached_among", lambda root, paths: asked.append(paths) or [])
    subprocess.run(["git", "rm", "-q", "--", "AGENTS.md"], cwd=brain, check=True)   # as the archive mover does
    _commit("archive AGENTS.md", paths=["AGENTS.md"])
    assert "AGENTS.md" not in _tracked(brain) and asked == []
    assert "[git_commit] AGENTS.md: removal already staged" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:                     # a path that never existed still fails
        _commit("nothing", paths=["never-was.md"])
    assert exc.value.code == 1


def test_a_plain_commit_stages_the_keep_file(brain):
    _keep(brain, [{"path": "x.txt", "reason": "r", "review_by": "2999-01-01"}])
    _commit("keep x")
    shown = subprocess.run(["git", "show", f"HEAD:{KEEP_REL}"], cwd=brain, capture_output=True, text=True).stdout
    assert '"x.txt"' in shown


# ── SIMP-D1-326: file_index tag-audit warnings and post-commit refresh ──────

def _write_consistency_yaml(root, critical_terms=None):
    import yaml

    (root / "docs").mkdir(exist_ok=True)
    cfg = {
        "version": 1,
        "roles": [
            {"name": "docs", "audience": "user-facing", "patterns": ["docs/**", "*.md"]},
            {"name": "code", "audience": "internal", "patterns": ["src/**"]},
        ],
        "rules": [],
        "chains": [],
        "critical_terms": critical_terms if critical_terms is not None else [
            {"tag": "claude-ref", "pattern": r"CLAUDE\.md\.ref", "ignore_case": True, "match_path": True},
            {"tag": "statusline", "pattern": "statusline", "ignore_case": True, "match_path": True},
        ],
    }
    (root / "docs" / "repo_consistency.yaml").write_text(
        yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8"
    )


def test_commit_creates_and_refreshes_file_index_db(repo):
    import file_index

    _write_consistency_yaml(repo)
    _write(repo, "src/peer.py", "'''Mentions statusline.'''\n")
    _commit("initial with consistency config")

    db_path = repo / "database" / "file_index.db"
    assert db_path.is_file()
    health = file_index.index_health(repo)
    assert health["status"] == "ok"
    assert health["indexed_count"] == len(_tracked(repo))


def test_commit_prints_non_blocking_tag_audit_warning(repo, capsys):
    _write_consistency_yaml(repo)
    _write(repo, "docs/guide.md", "# Guide mentioning CLAUDE.md.ref\n")
    _write(repo, "src/handler.py", "'''Uses CLAUDE.md.ref.'''\n")
    _commit("seed shared tag", paths=["docs/repo_consistency.yaml", "docs/guide.md", "src/handler.py"])
    capsys.readouterr()

    # Edit src/handler.py -> shares claude-ref with docs/guide.md
    _write(repo, "src/handler.py", "'''Uses CLAUDE.md.ref (v2).'''\n")
    _commit("update handler", paths=["src/handler.py"])
    out = capsys.readouterr().out
    assert (
        "[git_commit] WARN tag-audit (claude-ref): 1 related file(s) (e.g. docs/guide.md) "
        "— inspect: simplex files query --tag claude-ref"
    ) in out
    assert "[git_commit] Committed:" in out


def test_file_index_warnings_caps_at_five_tags_and_formats_15_plus(repo, monkeypatch):
    import file_index

    _write_consistency_yaml(repo)
    shared = {
        "broad": [f"f{i}.py" for i in range(15)],
        "t1": ["a.py"],
        "t2": ["b.py", "c.py"],
        "t3": ["d.py", "e.py"],
        "t4": ["f.py", "g.py", "h.py"],
        "t5": ["i.py", "j.py", "k.py", "l.py"],
        "t6": ["m.py", "n.py", "o.py", "p.py", "q.py"],
    }
    monkeypatch.setattr(
        file_index,
        "related_files_for_paths",
        lambda root, paths, max_per_tag=15: {"shared_by_tag": shared},
    )
    lines = git_commit._file_index_warnings(["src/tool.py"])
    assert len(lines) == 6
    assert lines[0].startswith("WARN tag-audit (t1): 1 related file(s) (e.g. a.py)")
    assert lines[-1] == "WARN tag-audit: +2 more shared tag(s): t6, broad"

    # Verify 15+ formatting when a 15-peer tag is within the top 5
    monkeypatch.setattr(
        file_index,
        "related_files_for_paths",
        lambda root, paths, max_per_tag=15: {"shared_by_tag": {"broad": [f"f{i}.py" for i in range(15)]}},
    )
    lines_cap = git_commit._file_index_warnings(["src/tool.py"])
    assert len(lines_cap) == 1
    assert "WARN tag-audit (broad): 15+ related file(s) (e.g. f0.py, f1.py, f2.py)" in lines_cap[0]


def test_commit_fails_open_when_file_index_warn_or_sync_raises(repo, monkeypatch, capsys):
    import file_index

    _write_consistency_yaml(repo)
    _commit("base", paths=["docs/repo_consistency.yaml", "src/tool.py"])
    capsys.readouterr()

    def boom_related(*a, **k):
        raise RuntimeError("related failed")

    def boom_sync(*a, **k):
        raise OSError("sync failed")

    monkeypatch.setattr(file_index, "related_files_for_paths", boom_related)
    monkeypatch.setattr(file_index, "sync_index", boom_sync)

    _write(repo, "src/tool.py", "x = 99\n")
    _commit("still commits despite file_index errors", paths=["src/tool.py"])
    out = capsys.readouterr().out
    assert "[git_commit] [file-index-warn degraded: RuntimeError: related failed]" in out
    assert "[git_commit] Committed:" in out
    assert "[git_commit] [file-index-sync degraded: OSError: sync failed]" in out
