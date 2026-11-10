"""Review-round workflow for the brain (SIMP-D2-080): user-facing tickets need
a recorded checklist before pending_user_verification and the user's marks
before done; checklist_new scaffolds the file and records it; checklist_complete
writes the day summary and moves the pair into completed/; merge-master strips
testing/ from master; push_guard denies a master that still carries it; the
digest names the checklist next to an awaiting ticket; the auditor falls back
to the brain on develop."""
import sys
import json
import subprocess
from types import SimpleNamespace

import pytest

import checklist_complete
import checklist_new
import git_commit
import push_guard
from memory import hook_state
from tickets import ticket_db


@pytest.fixture(autouse=True)
def isolated_hooks_db(tmp_path, monkeypatch):
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")


def _checklist_file(root, day="2026-09-06", name="01-2026-09-06_thing-manual-tests.md", body="# t\n"):
    d = root / "testing" / day
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(body, encoding="utf-8")
    return p


# ── closure guard, rule 2 ────────────────────────────────────────────────────

def test_user_facing_flag_is_set_only(fake_projects):
    tid = ticket_db.create_ticket("feature", "New CLI flag", target="alpha", user_facing=True)["id"]
    assert ticket_db.get_ticket(tid)["ticket"]["user_facing"] == 1
    r = ticket_db.update_ticket(tid, user_facing=False)
    assert r["success"] is False and "set-only" in r["error"]
    tid2 = ticket_db.create_ticket("task", "Later flagged", target="alpha")["id"]
    assert ticket_db.update_ticket(tid2, user_facing=True)["success"]
    assert ticket_db.get_ticket(tid2)["ticket"]["user_facing"] == 1


def test_park_denied_without_checklist_then_allowed_with_it(fake_projects, monkeypatch):
    tid = ticket_db.create_ticket("improvement", "Digest line", target="alpha", user_facing=True)["id"]
    r = ticket_db.update_ticket(tid, status="pending_user_verification")
    assert r["success"] is False and "ships with a checkbox checklist" in r["error"]
    assert ticket_db.get_ticket(tid)["ticket"]["status"] == "open"
    # a path that does not exist / is not a checklist is refused
    r = ticket_db.update_ticket(tid, checklist="testing/2026-09-06/01-nope-manual-tests.md")
    assert r["success"] is False and "not found" in r["error"]
    p = _checklist_file(fake_projects["proj_dir"])
    rel = p.relative_to(fake_projects["proj_dir"]).as_posix()
    r = ticket_db.update_ticket(tid, checklist=rel, status="pending_user_verification")
    assert r["success"], r
    t = ticket_db.get_ticket(tid)["ticket"]
    assert t["status"] == "pending_user_verification" and t["checklist"] == rel


def test_close_denied_without_marks_allowed_with_them(fake_projects):
    tid = ticket_db.create_ticket("feature", "Scaffold tool", target="alpha", user_facing=True)["id"]
    p = _checklist_file(fake_projects["proj_dir"])
    rel = p.relative_to(fake_projects["proj_dir"]).as_posix()
    # done without a checklist at all
    r = ticket_db.update_ticket(tid, status="done", user_confirmed="looks good")
    assert r["success"] is False and "no checklist recorded" in r["error"]
    ticket_db.update_ticket(tid, checklist=rel)
    # done with checklist but no confirmation
    r = ticket_db.update_ticket(tid, status="done")
    assert r["success"] is False and "requires --user-confirmed" in r["error"]
    r = ticket_db.update_ticket(tid, status="wont_fix")
    assert r["success"] is False
    # done with both -> allowed and audited
    r = ticket_db.update_ticket(tid, status="done", user_confirmed="[x] A1 [x] A2 all pass")
    assert r["success"]
    t = ticket_db.get_ticket(tid)["ticket"]
    assert t["status"] == "done" and "CLOSURE CONFIRMED BY USER" in (t["notes"] or "")


def test_non_user_facing_tickets_are_untouched_by_rule_2(fake_projects):
    tid = ticket_db.create_ticket("task", "Internal refactor", target="alpha")["id"]
    assert ticket_db.update_ticket(tid, status="pending_user_verification")["success"]
    assert ticket_db.update_ticket(tid, status="done")["success"]


# ── checklist_new ────────────────────────────────────────────────────────────

def test_checklist_new_scaffolds_and_records(fake_projects, on_branch, capsys):
    root = fake_projects["proj_dir"]
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    on_branch("alpha-branch")
    tid = ticket_db.create_ticket("feature", "Thing", target="alpha")["id"]
    rc = checklist_new.main(["--feature", "digest-count", "--ticket", tid, "--covers", "src/a.py"])
    assert rc == 1 and "not marked user-facing" in capsys.readouterr().out
    rc = checklist_new.main(["--feature", "digest-count", "--ticket", tid, "--covers", "src/a.py",
                             "--mark-user-facing"])
    out = capsys.readouterr().out
    assert rc == 0 and "created and recorded" in out
    assert "load the checklist-authoring skill" in out
    assert out.splitlines()[-1] == ("Then the agent pass: load the checklist-pass skill; results go to the runner "
                                    "with simplex checklist marks <results.json>, never into the file.")
    t = ticket_db.get_ticket(tid)["ticket"]
    assert t["user_facing"] == 1
    assert t["checklist"].startswith("testing/") and t["checklist"].endswith("_digest-count-manual-tests.md")
    text = (root / t["checklist"]).read_text(encoding="utf-8")
    assert "**Verified against:**" in text and "**Covers:** src/a.py" in text
    activate = "venv/Scripts/activate" if sys.platform.startswith("win") else "venv/bin/activate"
    assert "**Branch under test:**" in text and f"source {activate}" in text
    assert "- [ ] **A1." in text and "## Dev command appendix" in text
    # second scaffold the same day takes the next sequence number, and a
    # round already moved into completed/ still holds its number
    day = (root / t["checklist"]).parent
    (day / "completed").mkdir()
    (day / "completed" / "02-2026-01-01_done-manual-tests.md").write_text("# d", encoding="utf-8")
    rc = checklist_new.main(["--feature", "other", "--ticket", tid])
    assert rc == 0
    names = sorted(p.name for p in day.iterdir() if p.is_file())
    assert names[0].startswith("01-") and names[1].startswith("03-")


def test_checklist_new_rejects_bad_slug(fake_projects, on_branch, capsys):
    on_branch("alpha-branch")
    tid = ticket_db.create_ticket("feature", "Thing", target="alpha", user_facing=True)["id"]
    assert checklist_new.main(["--feature", "Bad Slug", "--ticket", tid]) == 1
    assert "lowercase slug" in capsys.readouterr().out


# ── checklist_complete ───────────────────────────────────────────────────────

def test_complete_requires_reviewed_twin_then_moves_and_summarises(fake_projects, capsys):
    root = fake_projects["proj_dir"]
    p = _checklist_file(root)
    res = checklist_complete.complete(p, "all pass", [])
    assert res["success"] is False and "no reviewed twin" in res["error"]
    p.with_name(p.name[:-3] + "_reviewed.md").write_text("# t\n- [x] ok\n", encoding="utf-8")
    tid = ticket_db.create_ticket("bug", "Found during review", target="alpha", origin="checklist_review")["id"]
    res = checklist_complete.complete(p, "A passed, B failed", [tid])
    assert res["success"], res
    day = root / "testing" / "2026-09-06"
    assert not p.exists()
    assert (day / "completed" / p.name).exists()
    assert (day / "completed" / p.name.replace(".md", "_reviewed.md")).exists()
    summary = (day / "00-REVIEW_SUMMARY.md").read_text(encoding="utf-8")
    assert "A passed, B failed" in summary and f"- {tid} — Found during review" in summary
    assert summary.startswith("# Review summary — 2026-09-06")
    # already completed -> refuse
    res = checklist_complete.complete(day / "completed" / p.name, "again", [])
    assert res["success"] is False and "already completed" in res["error"]


# ── git: merge-master strips testing/, push guard denies a dirty master ──────

def _repo_with_develop_and_master(tmp_path):
    root = tmp_path / "brain"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=root, check=True)
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "develop"], cwd=root, check=True)
    (root / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
    (root / "testing" / "2026-09-06").mkdir(parents=True)
    (root / "testing" / "2026-09-06" / "01-2026-09-06_t-manual-tests.md").write_text("# t\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "develop work + checklist"], cwd=root, check=True)
    return root


def _git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()


_GREEN = {"local-ci/macos": "success", "local-ci/linux": "success", "local-ci/windows": "success"}


def _ci_states(monkeypatch, states=None, raises=None):
    """Stand in for local_ci.ci_states (never a real gh call); records the shas asked for."""
    asked = []

    def fake(sha, repo_root=None):
        asked.append(sha)
        if raises is not None:
            raise raises
        return dict(states if states is not None else _GREEN)
    monkeypatch.setattr(git_commit.local_ci, "ci_states", fake)
    return asked


def test_merge_master_strips_testing_and_returns_to_develop(tmp_path, monkeypatch, capsys):
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    _ci_states(monkeypatch)
    git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    out = capsys.readouterr().out
    assert "testing/ stripped" in out and "back on develop" in out
    assert _git(root, "branch", "--show-current") == "develop"
    assert _git(root, "ls-tree", "-d", "master", "testing") == ""          # master clean
    assert "x = 2" in _git(root, "show", "master:src/a.py")                  # code merged
    assert _git(root, "ls-files", "testing") != ""                          # develop keeps it
    assert (root / "testing" / "2026-09-06" / "01-2026-09-06_t-manual-tests.md").exists()


def test_merge_master_refuses_off_develop_or_dirty(tmp_path, monkeypatch):
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    (root / "src" / "a.py").write_text("x = 3\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    subprocess.run(["git", "checkout", "-q", "--", "."], cwd=root, check=True)
    subprocess.run(["git", "checkout", "-q", "master"], cwd=root, check=True)
    with pytest.raises(SystemExit):
        git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))


def test_push_guard_denies_master_that_carries_testing(tmp_path):
    parsed = push_guard.parse_push("git push origin master")
    dirty = lambda d: ["testing"]  # noqa: E731
    clean = lambda d: []  # noqa: E731
    kind, reason, subject = push_guard.decide(parsed, str(tmp_path), tmp_path, lambda d: "develop", probe_fn=dirty)
    assert (kind, reason) == ("deny", "master-carries-develop-only") and "merge-master" in subject
    assert push_guard.decide(parsed, str(tmp_path), tmp_path, lambda d: "develop", probe_fn=clean)[0] == "allow"
    # develop pushes never probe master
    parsed = push_guard.parse_push("git push origin develop")
    assert push_guard.decide(parsed, str(tmp_path), tmp_path, lambda d: "develop", probe_fn=dirty)[0] == "allow"
    # bare push while on master probes too
    parsed = push_guard.parse_push("git push")
    assert push_guard.decide(parsed, str(tmp_path), tmp_path, lambda d: "master", probe_fn=dirty)[0] == "deny"


def test_real_probe_reads_master_tree(tmp_path):
    root = _repo_with_develop_and_master(tmp_path)
    assert push_guard._master_carries_develop_only(root) == []          # master has no testing/
    subprocess.run(["git", "checkout", "-q", "master"], cwd=root, check=True)
    subprocess.run(["git", "merge", "-q", "develop"], cwd=root, check=True)  # hand merge: dirty master
    assert push_guard._master_carries_develop_only(root) == ["testing"]


# ── digest + audit fallback ──────────────────────────────────────────────────

def test_digest_names_the_checklist_next_to_awaiting_ticket(monkeypatch, fake_repo):
    from memory import session_digest
    root = fake_repo(config={"onboarding_complete": True})
    monkeypatch.setattr(session_digest, "PROJECT_ROOT", root)
    monkeypatch.setattr(session_digest, "_get_active", None)
    monkeypatch.setattr(session_digest, "list_entries", lambda **kw: {"success": True, "entries": []})
    monkeypatch.setattr(session_digest, "get_recent", lambda **kw: {"success": True, "entries": []})
    monkeypatch.setattr(session_digest, "_ticket_list", lambda **kw: {
        "success": True, "total": 0,
        "tickets": [{"id": "SIMP-T9-001", "title": "Digest thing",
                     "checklist": "testing/2026-09-06/01-2026-09-06_x-manual-tests.md"}]
        if kw.get("status") == "pending_user_verification" else []})
    out = session_digest.generate_digest()
    assert "SIMP-T9-001 — Digest thing — checklist: testing/2026-09-06/01-2026-09-06_x-manual-tests.md" in out


def test_audit_falls_back_to_the_brain_on_develop(fake_projects, on_branch, monkeypatch, capsys):
    import checklist_audit
    import project_resolver
    on_branch("develop")
    brain = fake_projects["root"] / "brain"
    brain.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=brain, check=True)
    monkeypatch.setattr(project_resolver, "_SIMPLEX_MIND_ENTRY",
                        dict(project_resolver._SIMPLEX_MIND_ENTRY, path=str(brain)))
    _checklist_file(brain, body="# t\n\n**Verified against:** deadbeef\n\n**Covers:** x.py\n")
    assert checklist_audit.main([]) == 0
    out = capsys.readouterr().out
    assert "Checklist audit — simplex_mind" in out and "pending: 1" in out


def test_cli_rows_exist():
    from simplex_cli import cli
    assert cli.COMMANDS[("checklist", "new")] == ("checklist_new", [])
    assert cli.COMMANDS[("checklist", "complete")] == ("checklist_complete", [])
    assert json.dumps(sorted(k for k in cli.COMMANDS if k[0] == "checklist"))


def test_checklist_new_compiles_without_warnings():
    r"""A fresh compile (bare clone, CI) warned: invalid escape sequence '\(' in the
    TEMPLATE's sed example (SIMP-D2-114). Newer Pythons make it an error."""
    import warnings
    from pathlib import Path
    src = Path(checklist_new.__file__).read_text(encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        compile(src, checklist_new.__file__, "exec")
    assert [str(w.message) for w in caught] == []
    # ...and the sed example in the author note renders as typed: its \1 had become chr(1)
    assert chr(1) not in checklist_new.TEMPLATE
    assert r"ID \([A-Z0-9-]*\).*/\1/p'" in checklist_new.TEMPLATE


def test_the_documented_capture_takes_a_text_memory_id(mem_db, monkeypatch, capsys):
    """SIMP-D1-180: the author note's sed capture, run on what memory_write
    prints, captures the text id (the old [0-9]* captured nothing)."""
    import re
    from memory import memory_write
    sed = re.search(r"sed -n 's/(.*?)/\\1/p'", checklist_new.TEMPLATE).group(1)
    pattern = re.compile(sed.replace(r"\(", "(").replace(r"\)", ")"))
    first = mem_db.add_entry("The bench clamp has soft jaws.", scope="simplex_mind")["entry"]["id"]
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "simplex_mind", "--content",
                                     "The bench clamp has soft jaws of cork.", "--supersedes", first])
    memory_write.main()
    line = capsys.readouterr().out.splitlines()[0]
    assert pattern.match(line).group(1) == mem_db.entry_chain(first)["entry"]["superseded_by"]



def test_checklist_prereqs_follow_platform(tmp_path):
    """SIMP-L3-004: the scaffold told macOS/Linux users to source venv/Scripts/activate."""
    import checklist_new
    project = {"path": str(tmp_path), "name": "brain"}
    _, _, posix = checklist_new.build(project, "x", "SIMP-L3-004", [], platform="darwin")
    _, _, win = checklist_new.build(project, "x", "SIMP-L3-004", [], platform="win32")
    assert "source venv/bin/activate" in posix and "venv/Scripts" not in posix
    assert "! venv/bin/simplex" in posix
    assert "source venv/Scripts/activate" in win and "Activate.ps1" in win
    assert "venv/bin/" not in win


def _a1_first_line(text):
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("- [ ] **A1."))
    return lines[start + 2].strip()


def test_checklist_steps_set_their_own_setup(tmp_path):
    """SIMP-D1-164 (rule 14): D and S set once above the steps were empty in the user's
    fresh terminal, so the scaffold's step opens with cd, venv and D on its own first line."""
    import checklist_new
    project = {"path": str(tmp_path), "name": "brain"}
    _, _, posix = checklist_new.build(project, "x", "SIMP-D1-164", [], platform="linux")
    assert _a1_first_line(posix) == (f"cd {tmp_path.as_posix()} && source venv/bin/activate"
                                     " && D=.work/SIMP-D1-164/check")
    # Windows runs the steps in Git Bash: the drive path the prerequisites cd into
    win_project = {"path": "C:/Users/tester/brain", "name": "brain"}
    _, _, win = checklist_new.build(win_project, "x", "SIMP-D1-164", [], platform="win32")
    assert "cd /c/Users/tester/brain\n" in win
    assert _a1_first_line(win) == ("cd /c/Users/tester/brain && source venv/Scripts/activate"
                                   " && D=.work/SIMP-D1-164/check")
    # the comment's braces survived str.format, and the old shell-variable hand-over is gone
    for text in (posix, win):
        assert 'rm -rf "${D:?}"' in text
        assert 'echo "$N" > "$D/N"' in text and 'N=$(cat "$D/N")' in text
        assert "use $N in later commands" not in text


def test_merge_master_note_stays_on_subject_line(tmp_path, monkeypatch, capsys):
    """A multi-line message keeps its trailer intact; the strip note joins line 1."""
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    _ci_states(monkeypatch)
    msg = "merge: develop into master (X-1)\n\nCo-Authored-By: Bot <bot@example.com>"
    git_commit.cmd_merge_master(SimpleNamespace(message=msg, skip_tests=True))
    log = _git(root, "log", "-1", "--format=%B", "master").splitlines()
    assert log[0].endswith("(testing/ stripped — develop-only)")
    assert log[-1] == "Co-Authored-By: Bot <bot@example.com>"
    assert not any("Local CI check skipped" in line for line in log)   # green: nothing recorded


# ── merge-master: local CI must be green on all three OSes (SIMP-L3-059) ──────

def test_merge_master_merges_when_local_ci_green(tmp_path, monkeypatch, capsys):
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    asked = _ci_states(monkeypatch)
    develop_sha = _git(root, "rev-parse", "develop")
    git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    out = capsys.readouterr().out
    assert asked == [develop_sha]                                         # develop's exact commit
    assert f"[git_commit] local CI green on macos, linux, windows ({develop_sha[:7]})" in out
    assert "x = 2" in _git(root, "show", "master:src/a.py")
    assert _git(root, "branch", "--show-current") == "develop"


def test_merge_master_refuses_when_local_ci_not_green(tmp_path, monkeypatch, capsys):
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    _ci_states(monkeypatch, {"local-ci/macos": "success", "local-ci/linux": None, "local-ci/windows": "failure"})
    master_before = _git(root, "rev-parse", "master")
    with pytest.raises(SystemExit) as exc:
        git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "not merging: linux not reported, windows failure." in err
    assert "macos" not in err.split("not merging:")[1].split(".")[0]      # the green OS is not named
    assert "--skip-ci-check" in err and "simplex ci status" in err
    assert _git(root, "rev-parse", "master") == master_before            # nothing merged
    assert _git(root, "branch", "--show-current") == "develop"
    assert _git(root, "status", "--porcelain") == ""


def test_merge_master_refuses_when_local_ci_unavailable(tmp_path, monkeypatch, capsys):
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    _ci_states(monkeypatch, raises=git_commit.local_ci.CIUnavailable("gh is not logged in — run: gh auth login"))
    master_before = _git(root, "rev-parse", "master")
    with pytest.raises(SystemExit) as exc:
        git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "not merging" in err and "gh is not logged in — run: gh auth login" in err
    assert "--skip-ci-check" in err
    assert _git(root, "rev-parse", "master") == master_before
    assert _git(root, "branch", "--show-current") == "develop"


def test_merge_master_skip_ci_check_records_the_reason(tmp_path, monkeypatch, capsys):
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    _ci_states(monkeypatch, {"local-ci/macos": "success", "local-ci/linux": None, "local-ci/windows": "failure"})
    msg = "merge: develop into master (X-2)\n\nCo-Authored-By: Bot <bot@example.com>"
    git_commit.cmd_merge_master(SimpleNamespace(message=msg, skip_tests=True, skip_ci_check=True))
    err = capsys.readouterr().err
    assert ("[git_commit] WARNING --skip-ci-check: merging without the local CI check "
            "(linux not reported, windows failure)") in err
    assert "x = 2" in _git(root, "show", "master:src/a.py")
    body = _git(root, "log", "-1", "--format=%B", "master").splitlines()
    assert body[0].endswith("(testing/ stripped — develop-only)")
    assert body[1] == ""
    assert body[2] == "Local CI check skipped (--skip-ci-check): linux not reported, windows failure"
    assert _git(root, "log", "-1", "--format=%(trailers)", "master") == "Co-Authored-By: Bot <bot@example.com>"


def test_merge_master_skip_ci_check_on_all_green_is_a_normal_merge(tmp_path, monkeypatch, capsys):
    """Nothing was skipped: no WARNING and no 'Local CI check skipped' line in master's history."""
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    _ci_states(monkeypatch)
    develop_sha = _git(root, "rev-parse", "develop")
    git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True, skip_ci_check=True))
    captured = capsys.readouterr()
    assert f"[git_commit] local CI green on macos, linux, windows ({develop_sha[:7]})" in captured.out
    assert "WARNING" not in captured.err
    assert "Local CI check skipped" not in _git(root, "log", "-1", "--format=%B", "master")
    assert "x = 2" in _git(root, "show", "master:src/a.py")


def test_merge_master_skip_ci_check_merges_when_ci_unavailable(tmp_path, monkeypatch, capsys):
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    _ci_states(monkeypatch, raises=git_commit.local_ci.CIUnavailable("gh not found"))
    git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True, skip_ci_check=True))
    assert "WARNING --skip-ci-check" in capsys.readouterr().err
    body = _git(root, "log", "-1", "--format=%B", "master").splitlines()
    assert body[2] == "Local CI check skipped (--skip-ci-check): not checked (gh not found)"
    assert "x = 2" in _git(root, "show", "master:src/a.py")


def _commit_on_develop(root, rel, text, message):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "add", rel], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=root, check=True)
    return _git(root, "rev-parse", "HEAD")


def _ci_states_by_sha(monkeypatch, table):
    """Stand in for local_ci.ci_states per sha (nothing reported for any other sha)."""
    asked = []

    def fake(sha, repo_root=None):
        asked.append(sha)
        return dict(table.get(sha, {ctx: None for ctx in git_commit.local_ci.REQUIRED_CONTEXTS}))
    monkeypatch.setattr(git_commit.local_ci, "ci_states", fake)
    return asked


def test_merge_master_merges_on_marks_inherited_by_a_docs_only_commit(tmp_path, monkeypatch, capsys):
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    green_sha = _git(root, "rev-parse", "develop")
    head = _commit_on_develop(root, "docs/notes.md", "hand-over\n", "docs only")
    _ci_states_by_sha(monkeypatch, {green_sha: _GREEN})
    git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    out = capsys.readouterr().out
    assert (f"[git_commit] local CI green on macos, linux, windows ({head[:7]}; marks from {green_sha[:7]}, "
            "later commits change only docs/checklists)") in out
    assert _git(root, "show", "master:docs/notes.md") == "hand-over"
    assert _git(root, "branch", "--show-current") == "develop"


def test_merge_master_refuses_when_a_code_commit_follows_the_green_one(tmp_path, monkeypatch, capsys):
    root = _repo_with_develop_and_master(tmp_path)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    green_sha = _git(root, "rev-parse", "develop")
    _commit_on_develop(root, "src/a.py", "x = 3\n", "code")
    head = _commit_on_develop(root, "docs/notes.md", "hand-over\n", "docs only")
    _ci_states_by_sha(monkeypatch, {green_sha: _GREEN,
                                    head: {"local-ci/macos": "success", "local-ci/linux": None,
                                           "local-ci/windows": None}})
    master_before = _git(root, "rev-parse", "master")
    with pytest.raises(SystemExit) as exc:
        git_commit.cmd_merge_master(SimpleNamespace(message=None, skip_tests=True))
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert (f"[git_commit] local CI not green on develop {head[:7]} — not merging: "
            "linux not reported, windows not reported.") in err                # HEAD's own states
    assert _git(root, "rev-parse", "master") == master_before
    assert _git(root, "branch", "--show-current") == "develop"


def test_subprocess_text_calls_name_their_encoding():
    """SIMP-D2-156: text=True alone decodes with the machine's code page. On the
    Windows CI runners (cp1252) git's UTF-8 output came back with the em dash of
    the merge note as three wrong characters, and one test failed on every push
    for nine days while every UTF-8 machine stayed green."""
    import re
    from pathlib import Path
    src = Path(git_commit.__file__).resolve().parent
    missing = []
    for path in sorted(src.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"subprocess\.run\(", text):
            depth, i = 1, m.end()
            while depth and i < len(text):
                depth += {"(": 1, ")": -1}.get(text[i], 0)
                i += 1
            call = text[m.start():i]
            if "text=True" in call and "encoding=" not in call:
                missing.append(f"{path.relative_to(src)}:{text.count(chr(10), 0, m.start()) + 1}")
    assert missing == []
