"""Doctor: onboarding classification (the config-untracking seam) and exit
codes (SIMP-D2-021)."""
import pytest

import doctor

_REAL_VERSION_PROBE = doctor._installed_claude_version


def _gh_answers(installed=True, logged_in=True, auth_status_rc=0):
    import subprocess
    import local_ci

    def fake(args):
        if not installed:
            raise local_ci.CIUnavailable("gh not found — install the GitHub CLI, then run: gh auth login")
        if args[:2] == ["auth", "status"]:
            return subprocess.CompletedProcess(args, auth_status_rc, "", "")
        if logged_in:
            return subprocess.CompletedProcess(args, 0, "someone\n", "")
        return subprocess.CompletedProcess(args, 1, "", "HTTP 401: Bad credentials (https://api.github.com/user)")
    return fake


@pytest.fixture(autouse=True)
def _no_machine_probes(monkeypatch):
    """Whole-doctor runs must not shell out to the installed `claude` nor scan the
    real ~/.claude/projects; the tests of those checks stub what they need."""
    from conversation import conversation_ingest
    import local_ci
    monkeypatch.setattr(doctor, "_installed_claude_version", lambda: None)
    monkeypatch.setattr(local_ci, "_gh", _gh_answers(installed=False))   # no real gh call
    monkeypatch.setattr(conversation_ingest, "brain_dir_unresolved", lambda: False)
    monkeypatch.setattr(conversation_ingest, "_default_source_dirs", lambda: [])


def test_bare_root_is_fresh_clone(fake_repo):
    root = fake_repo()
    assert doctor.classify_onboarding(root) == "fresh_clone"


def _add_row(path, table):
    import sqlite3
    con = sqlite3.connect(path)
    con.execute(f"CREATE TABLE IF NOT EXISTS {table} (id INTEGER PRIMARY KEY)")
    con.execute(f"INSERT INTO {table} DEFAULT VALUES")
    con.commit()
    con.close()


def test_recorded_memory_without_config_is_lost_config(fake_repo):
    root = fake_repo(dbs=["database/memory/memory.db"])
    _add_row(root / "database/memory/memory.db", "memory_entries")
    assert doctor.classify_onboarding(root) == "lost_config"


def test_recorded_tickets_without_config_is_lost_config(fake_repo):
    root = fake_repo(dbs=["database/tickets.db"])
    _add_row(root / "database/tickets.db", "tickets")
    assert doctor.classify_onboarding(root) == "lost_config"


def test_hook_created_empty_dbs_are_still_fresh_clone(fake_repo):
    """SIMP-L3-002: opening a fresh clone in Claude Code runs the session hooks,
    which create empty memory.db/tickets.db/hooks.db and (Stop hook) fill
    conversation_history.db — none of that is an established machine."""
    root = fake_repo(dbs=["database/memory/memory.db", "database/tickets.db",
                          "database/hooks.db", "database/conversation_history.db"])
    _add_row(root / "database/conversation_history.db", "messages")
    assert doctor.classify_onboarding(root) == "fresh_clone"


def test_projects_yaml_without_config_is_lost_config(fake_repo):
    root = fake_repo(projects_yaml=True)
    assert doctor.classify_onboarding(root) == "lost_config"


def test_config_true_is_onboarded(fake_repo):
    root = fake_repo(config={"onboarding_complete": True})
    assert doctor.classify_onboarding(root) == "onboarded"


def test_config_false_with_dbs_is_lost_config(fake_repo):
    # onboarding_complete: false + existing DBs = interrupted state, not fresh
    root = fake_repo(config={"onboarding_complete": False}, dbs=["database/tickets.db"])
    _add_row(root / "database/tickets.db", "tickets")
    assert doctor.classify_onboarding(root) == "lost_config"


def test_corrupt_config_without_state_is_fresh_clone(fake_repo):
    root = fake_repo()
    (root / "database" / "config.json").write_text("{not json", encoding="utf-8")
    assert doctor.classify_onboarding(root) == "fresh_clone"


def _run_main(monkeypatch, argv):
    import sys
    monkeypatch.setattr(sys, "argv", ["doctor.py"] + argv)
    return doctor.main()


# --- DB integrity checks (SIMP-D2-040) ---

def test_db_integrity_fails_on_fk_violation(fake_repo):
    import sqlite3
    root = fake_repo(dbs=["database/memory/memory.db"])
    con = sqlite3.connect(root / "database" / "memory" / "memory.db")
    con.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
    con.execute("CREATE TABLE child (id INTEGER PRIMARY KEY, "
                "parent_id INTEGER REFERENCES parent(id))")
    con.execute("INSERT INTO child (id, parent_id) VALUES (1, 999)")  # orphan
    con.commit()
    con.close()
    r = doctor.check_db_integrity(root)
    assert r["level"] == doctor.FAIL
    assert "foreign-key violation" in r["detail"]


def test_db_integrity_ok_on_healthy_dbs(fake_repo):
    import sqlite3
    root = fake_repo(dbs=["database/memory/memory.db", "database/tickets.db"])
    for db in ("database/memory/memory.db", "database/tickets.db"):
        con = sqlite3.connect(root / db)
        con.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
        con.commit()
        con.close()
    r = doctor.check_db_integrity(root)
    assert r["level"] == doctor.OK
    assert "2 database(s)" in r["detail"]


def test_db_integrity_skips_missing_dbs(fake_repo):
    r = doctor.check_db_integrity(fake_repo())
    assert r["level"] == doctor.OK  # presence is other checks' business


def test_doctor_exits_1_on_fresh_clone(fake_repo, monkeypatch, capsys):
    root = fake_repo()
    rc = _run_main(monkeypatch, ["--root", str(root)])
    out = capsys.readouterr().out
    assert rc == 1
    assert "fresh clone" in out
    assert "DEGRADED" in out


def test_doctor_reports_lost_config_remedy(fake_repo, monkeypatch, capsys):
    root = fake_repo(dbs=["database/memory/memory.db"])
    _add_row(root / "database/memory/memory.db", "memory_entries")
    rc = _run_main(monkeypatch, ["--root", str(root)])
    out = capsys.readouterr().out
    assert rc == 1
    assert "--mark-onboarded" in out
    assert "do NOT re-run onboarding" in out


def test_status_always_exits_0(fake_repo, monkeypatch, capsys):
    root = fake_repo()  # maximally degraded root
    rc = _run_main(monkeypatch, ["--root", str(root), "--status"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "failed" in out


def test_no_check_crash_goes_silent(fake_repo, monkeypatch):
    # A crashing check must surface as a FAIL result, never vanish
    def boom(root):
        raise RuntimeError("kaput")
    monkeypatch.setattr(doctor, "CHECKS", [boom])
    results = doctor.run_checks(fake_repo())
    assert len(results) == 1
    assert results[0]["level"] == "fail"
    assert "kaput" in results[0]["detail"]


# ── SIMP-D2-062: ref_file existence ──────────────────────────────────────────

def test_projects_yaml_warns_on_missing_ref_file(fake_repo):
    import doctor
    root = fake_repo(config={"onboarding_complete": True})
    proj = root / "proj"
    proj.mkdir()
    (root / "projects.yaml").write_text(
        f"machine: T9\nprojects:\n  p:\n    path: {proj}\n    ref_file: CLAUDE.md.ref\n"
        f"    ticket_prefix: P\n    branch: p\n", encoding="utf-8")
    res = doctor.check_projects_yaml(root)
    assert res["level"] == doctor.WARN and "ref_file missing" in res["detail"]
    (proj / "CLAUDE.md.ref").write_text("rules\n", encoding="utf-8")
    assert doctor.check_projects_yaml(root)["level"] == doctor.OK


# ── SIMP-D2-102 weekly retire sweep ──────────────────────────────────────────

def test_memory_sweep_check_states(fake_repo):
    import json
    root = fake_repo(config={"onboarding_complete": True})
    state = root / "database" / "memory" / "memory_sweep_state.json"
    assert doctor.check_memory_sweep(root)["level"] == doctor.WARN          # never run
    state.write_text(json.dumps({"last_run": "2026-09-13T04:30:00", "pending": [{"id": 1}]}), encoding="utf-8")
    ok = doctor.check_memory_sweep(root)
    assert ok["level"] == doctor.OK and "1 retire candidates pending" in ok["detail"]
    state.write_text(json.dumps({"last_run_error": {"error": "boom"}}), encoding="utf-8")
    assert doctor.check_memory_sweep(root)["level"] == doctor.FAIL
    state.write_text("{nope", encoding="utf-8")
    assert doctor.check_memory_sweep(root)["level"] == doctor.FAIL


# ── SIMP-D2-148: Claude Code version stamp ───────────────────────────────────

def test_versions_compare_as_numbers_not_strings():
    assert doctor._version_tuple("2.1.291 (Claude Code)") == (2, 1, 291)
    assert doctor._version_tuple("2.1.291") < doctor._version_tuple("2.1.1000")   # "2.1.291" > "2.1.1000" as text
    assert doctor._version_tuple("2.1.291") < doctor._version_tuple("2.2")
    assert doctor._version_tuple("2.1") < doctor._version_tuple("2.1.291")
    assert doctor._version_tuple("no version here") is None and doctor._version_tuple("") is None


def _claude_says(monkeypatch, text):
    monkeypatch.setattr(doctor, "_installed_claude_version", lambda: text)
    return doctor.check_claude_code_version(None)


def test_claude_version_older_or_equal_is_ok(monkeypatch):
    monkeypatch.setattr(doctor, "CLAUDE_CODE_VERIFIED_VERSION", "2.1.291")
    same = _claude_says(monkeypatch, "2.1.291 (Claude Code)")
    assert same["level"] == doctor.OK and same["detail"] == "verified against 2.1.291, installed 2.1.291"
    older = _claude_says(monkeypatch, "2.1.99 (Claude Code)")     # 99 < 291 only as a number
    assert older["level"] == doctor.OK and "installed 2.1.99" in older["detail"]


def test_claude_version_newer_warns_and_says_what_to_do(monkeypatch):
    monkeypatch.setattr(doctor, "CLAUDE_CODE_VERIFIED_VERSION", "2.1.291")
    newer = _claude_says(monkeypatch, "2.1.1000 (Claude Code)")
    assert newer["level"] == doctor.WARN
    assert "verified against 2.1.291" in newer["detail"] and "installed 2.1.1000" in newer["detail"]
    assert "re-run the compatibility audit" in newer["remedy"] and "SIMP-D2-148" in newer["remedy"]
    assert "CLAUDE_CODE_VERIFIED_VERSION" in newer["remedy"]


def test_claude_cli_missing_is_information_not_a_failure(monkeypatch):
    missing = _claude_says(monkeypatch, None)
    assert missing["level"] == doctor.OK
    assert "verified against" in missing["detail"] and "installed: claude CLI not on PATH" in missing["detail"]
    silent = _claude_says(monkeypatch, "")       # on PATH, but timed out or printed nothing
    assert silent["level"] == doctor.OK and "installed: unknown" in silent["detail"]


def test_installed_version_probe_never_raises(monkeypatch):
    monkeypatch.setattr(doctor, "_installed_claude_version", _REAL_VERSION_PROBE)   # the probe itself
    calls = []

    def fake_run(cmd, **kw):
        calls.append((cmd, kw.get("timeout")))
        raise doctor.subprocess.TimeoutExpired(cmd, kw.get("timeout"))
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    monkeypatch.setattr(doctor.subprocess, "run", fake_run)
    assert doctor._installed_claude_version() is None and calls == []      # absent: nothing is run
    monkeypatch.setattr(doctor.shutil, "which", lambda name: "/opt/bin/claude")
    assert doctor._installed_claude_version() == ""
    assert calls == [(["/opt/bin/claude", "--version"], 10)]
    monkeypatch.setattr(doctor.subprocess, "run",
                        lambda cmd, **kw: doctor.subprocess.CompletedProcess(cmd, 0, "2.1.291 (Claude Code)\n", ""))
    assert doctor._installed_claude_version() == "2.1.291 (Claude Code)"


def test_verified_version_is_stamped_in_common():
    import _common
    assert doctor._version_tuple(_common.CLAUDE_CODE_VERIFIED_VERSION) == (2, 1, 293)
    assert doctor.check_claude_code_version in doctor.CHECKS


def test_a_newer_claude_is_a_warning_and_never_changes_the_exit_code(fake_repo, monkeypatch, capsys):
    monkeypatch.setattr(doctor, "_installed_claude_version", lambda: "9.0.0 (Claude Code)")
    monkeypatch.setattr(doctor, "CHECKS", [doctor.check_claude_code_version])
    rc = _run_main(monkeypatch, ["--root", str(fake_repo())])
    out = capsys.readouterr().out
    assert rc == 0
    assert "[WARN] claude code: verified against" in out and "RESULT: HEALTHY with 1 warning(s)" in out


# ── SIMP-L3-059: local ci can report ──────────────────────────────────────────

def test_local_ci_ok_when_gh_is_logged_in(fake_repo, monkeypatch, capsys):
    import local_ci
    assert doctor.check_local_ci in doctor.CHECKS
    monkeypatch.setattr(local_ci, "_gh", _gh_answers())
    monkeypatch.setattr(local_ci.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(doctor, "CHECKS", [doctor.check_local_ci])
    assert _run_main(monkeypatch, ["--root", str(fake_repo())]) == 0
    assert "[ OK ] local ci: gh logged in (reports as local-ci/macos)" in capsys.readouterr().out


def test_local_ci_ok_when_gh_auth_status_fails_but_the_api_works(fake_repo, monkeypatch, capsys):
    """gh auth status exits 1 for a problem on any other account or host; doctor judges by the API."""
    import local_ci
    monkeypatch.setattr(local_ci, "_gh", _gh_answers(auth_status_rc=1))
    monkeypatch.setattr(doctor, "CHECKS", [doctor.check_local_ci])
    assert _run_main(monkeypatch, ["--root", str(fake_repo())]) == 0
    assert "[ OK ] local ci: gh logged in" in capsys.readouterr().out


def test_local_ci_warn_names_ghs_own_error(fake_repo, monkeypatch, capsys):
    import local_ci
    monkeypatch.setattr(local_ci, "_gh", _gh_answers(logged_in=False))
    monkeypatch.setattr(doctor, "CHECKS", [doctor.check_local_ci])
    _run_main(monkeypatch, ["--root", str(fake_repo())])
    assert "-> gh api user failed: HTTP 401: Bad credentials" in capsys.readouterr().out


@pytest.mark.parametrize("installed,logged_in", [(False, False), (True, False)])
def test_local_ci_warns_and_never_fails_without_gh(fake_repo, monkeypatch, capsys, installed, logged_in):
    import local_ci
    monkeypatch.setattr(local_ci, "_gh", _gh_answers(installed, logged_in))
    monkeypatch.setattr(doctor, "CHECKS", [doctor.check_local_ci])
    assert _run_main(monkeypatch, ["--root", str(fake_repo())]) == 0
    out = capsys.readouterr().out
    assert ("[WARN] local ci: gh not found / not logged in — simplex ci cannot report; run: gh auth login"
            in out) and "RESULT: HEALTHY with 1 warning(s)" in out


# ── SIMP-D2-147: ingest staleness and discovery ──────────────────────────────

def _health(monkeypatch, **report):
    from conversation import conversation_ingest
    base = {"db": True, "ingested": True, "dirs": [], "unresolved": False, "stale": []}
    monkeypatch.setattr(conversation_ingest, "ingest_health", lambda db, **kw: {**base, **report})
    return conversation_ingest


def test_ingest_freshness_warns_and_names_the_directory(fake_repo, monkeypatch):
    from pathlib import Path
    d = Path("/home/sam/.claude/projects/-home-sam-brain")
    _health(monkeypatch, dirs=[d], stale=[{"dir": d, "file": "s1.jsonl", "behind_seconds": 13 * 3600}])
    res = doctor.check_ingest_freshness(fake_repo())
    assert res["level"] == doctor.WARN
    assert "13 h behind" in res["detail"] and str(d) in res["detail"] and "s1.jsonl" in res["detail"]
    assert "conversation_ingest.py" in res["remedy"]


def test_ingest_freshness_ok_when_fresh_or_no_db(fake_repo, monkeypatch):
    from pathlib import Path
    _health(monkeypatch, dirs=[Path("a"), Path("b")])
    fresh = doctor.check_ingest_freshness(fake_repo())
    assert fresh["level"] == doctor.OK and "2 transcript dir(s) within 15 min" in fresh["detail"]
    _health(monkeypatch, db=False)
    assert doctor.check_ingest_freshness(fake_repo())["level"] == doctor.OK


def test_ingest_freshness_reads_this_roots_db_and_survives_a_broken_one(fake_repo, monkeypatch):
    import sqlite3
    from conversation import conversation_ingest
    root = fake_repo(dbs=["database/conversation_history.db"])
    seen = []

    def boom(db, **kw):
        seen.append(db)
        raise sqlite3.OperationalError("no such table: ingest_state")
    monkeypatch.setattr(conversation_ingest, "ingest_health", boom)
    res = doctor.check_ingest_freshness(root)
    assert seen == [root / "database" / "conversation_history.db"]
    assert res["level"] == doctor.WARN and "cannot measure" in res["detail"]


def test_ingest_discovery_warns_when_the_brain_resolves_to_nothing(fake_repo, monkeypatch, tmp_path):
    from conversation import conversation_ingest
    monkeypatch.setattr(conversation_ingest, "_REPO_ROOT", tmp_path / "brain")
    monkeypatch.setattr(conversation_ingest, "brain_dir_unresolved", lambda: True)
    monkeypatch.setattr(conversation_ingest, "_default_source_dirs", lambda: [])
    res = doctor.check_ingest_discovery(fake_repo())
    assert res["level"] == doctor.WARN
    assert "folder discovery" in res["detail"] and str(tmp_path / "brain") in res["detail"]
    monkeypatch.setattr(conversation_ingest, "brain_dir_unresolved", lambda: False)
    monkeypatch.setattr(conversation_ingest, "_default_source_dirs", lambda: [tmp_path])
    ok = doctor.check_ingest_discovery(fake_repo())
    assert ok["level"] == doctor.OK and ok["detail"] == "1 transcript dir(s) resolved"


def test_doctor_and_digest_share_one_staleness_measure(fake_repo, tmp_path, monkeypatch):
    """A real stale transcript, a real temp DB: both surfaces report the same directory."""
    import json
    import time
    import conversation_db as bare_db
    from conversation import conversation_db, conversation_ingest
    from memory import session_digest
    root = fake_repo(config={"onboarding_complete": True})
    db = root / "database" / "conversation_history.db"
    monkeypatch.setattr(conversation_db, "DB_PATH", db)
    monkeypatch.setattr(bare_db, "DB_PATH", db)
    conversation_db.get_connection().close()                    # schema only: nothing ingested yet
    src = tmp_path / "transcripts"
    src.mkdir()
    old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3 * 3600))
    (src / "s1.jsonl").write_text(json.dumps({
        "type": "user", "uuid": "u1", "sessionId": "S1", "timestamp": old,
        "message": {"role": "user", "content": "a prompt the ingest never picked up"}}) + "\n", encoding="utf-8")
    monkeypatch.setattr(conversation_ingest, "_default_source_dirs", lambda: [src])
    monkeypatch.setattr(session_digest, "PROJECT_ROOT", root)

    res = doctor.check_ingest_freshness(root)
    assert res["level"] == doctor.WARN and str(src) in res["detail"] and "behind" in res["detail"]
    (line,) = session_digest._get_ingest_status()
    assert line.startswith("INGEST STALE: conversation history is ") and src.as_posix() in line

    conn = conversation_db.get_connection()                     # the ingest catches up
    conversation_ingest.ingest_file(conn, str(src / "s1.jsonl"))
    conn.commit()
    conn.close()
    assert doctor.check_ingest_freshness(root)["level"] == doctor.OK
    assert session_digest._get_ingest_status() == []


# ── SIMP-D1-121: the active-project setting and branches tracking config.json ──

def _git(root, *args):
    import subprocess
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def _brain_repo(fake_repo, branch="develop", config=None):
    """A git brain root on `branch`, one commit, one registered project `alpha`."""
    root = fake_repo(config=config)
    (root / "projects.yaml").write_text(
        "machine: T9\nprojects:\n  alpha:\n    path: /nowhere\n    ticket_prefix: ALPH\n"
        "    branch: alpha-branch\n  bad+name:\n    path: /nowhere\n    branch: bad-branch\n",
        encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    (root / "README").write_text("x\n", encoding="utf-8")
    _git(root, "add", "README")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "branch", "-M", branch)
    return root


def test_active_project_none_is_branch_mode(fake_repo):
    root = _brain_repo(fake_repo, config={"onboarding_complete": True})
    res = doctor.check_active_project(root)
    assert (res["name"], res["level"], res["detail"]) == ("active project", doctor.OK, "none — branch mode")


def test_active_project_valid_on_develop_is_ok(fake_repo):
    root = _brain_repo(fake_repo, config={"active_project": "alpha"})
    res = doctor.check_active_project(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "alpha (from database/config.json)")


@pytest.mark.parametrize("name", ["nope", "bad+name", "simplex_mind"])
def test_active_project_invalid_warns(fake_repo, name):
    root = _brain_repo(fake_repo, config={"active_project": name})
    res = doctor.check_active_project(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == (f"{name} is not a registered project (or not a slug); sessions ignore it "
                             "and fall back to the branch")
    assert res["remedy"] == (f"simplex project use {name} with a registered name, "
                             "or simplex project use --clear")


def test_active_project_off_develop_warns(fake_repo):
    root = _brain_repo(fake_repo, branch="alpha-branch", config={"active_project": "alpha"})
    res = doctor.check_active_project(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == "alpha is set while the brain is on alpha-branch; the setting overrides the branch"
    assert res["remedy"] == "git checkout develop"


def test_config_branches_none(fake_repo):
    root = _brain_repo(fake_repo)
    _git(root, "branch", "plain")
    res = doctor.check_config_branches(root)
    assert (res["name"], res["level"], res["detail"]) == ("config.json branches", doctor.OK, "none")


def _branch_tracking_config(root, name):
    _git(root, "checkout", "-q", "-b", name)
    (root / "database" / "config.json").write_text("{}", encoding="utf-8")
    _git(root, "add", "-f", "database/config.json")
    _git(root, "commit", "-q", "-m", "tracks config")
    _git(root, "checkout", "-q", "develop")


def test_config_branches_counts_archived_and_warns_on_the_rest(fake_repo):
    root = _brain_repo(fake_repo)
    _git(root, "branch", "plain")                 # does not track it
    _branch_tracking_config(root, "archive/old")
    res = doctor.check_config_branches(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "none (1 archived branches carry it; never check them out)")
    _branch_tracking_config(root, "old-project")
    res = doctor.check_config_branches(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == "1 branch(es) track database/config.json: old-project"
    assert res["remedy"] == ("never check them out (git erases the local config.json); "
                             "archive: git branch -m <name> archive/<name>")


def test_config_branches_outside_git_warns(fake_repo):
    res = doctor.check_config_branches(fake_repo())
    assert res["level"] == doctor.WARN


def test_branch_mapping_names_a_valid_setting(fake_repo):
    root = _brain_repo(fake_repo, config={"active_project": "alpha"})
    res = doctor.check_branch_mapping(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "develop — active project from setting: alpha")


@pytest.mark.parametrize("branch,detail", [
    ("develop", "develop — no active project (brain/SIMP mode)"),
    ("alpha-branch", "alpha-branch — active project: alpha"),
])
def test_branch_mapping_without_a_valid_setting_is_unchanged(fake_repo, branch, detail):
    import json
    root = _brain_repo(fake_repo, branch=branch)
    config = root / "database" / "config.json"
    for content in (None, {"onboarding_complete": True}, {"active_project": "nope"}):
        if content is not None:
            config.write_text(json.dumps(content), encoding="utf-8")
        res = doctor.check_branch_mapping(root)
        assert (res["name"], res["level"], res["detail"], res["remedy"]) == ("branch", doctor.OK, detail, "")


def test_new_checks_run_beside_branch_mapping():
    names = [c.__name__ for c in doctor.CHECKS]
    i = names.index("check_branch_mapping")
    assert names[i + 1:i + 3] == ["check_active_project", "check_config_branches"]


def test_branch_mapping_unmapped_branch_remedy_names_both_ways(fake_repo):
    """R14: the remedy no longer says project use checks out a branch."""
    root = _brain_repo(fake_repo, branch="stray")
    res = doctor.check_branch_mapping(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, "stray is not mapped to any project in projects.yaml")
    assert res["remedy"] == ("add a projects.yaml entry, checkout a mapped branch (git checkout <branch>) "
                             "or set a project (simplex project use <name>)")


# ── SIMP-D2-179: the generation record ───────────────────────────────────────

def _record_root(fake_repo, fake_projects, setting=None):
    """A brain root whose projects.yaml registers alpha (the fake project), with
    alpha's manifest of one role; `setting` goes into its config.json."""
    root = fake_repo(config={"active_project": setting} if setting else {"onboarding_complete": True})
    (root / "projects.yaml").write_text(fake_projects["yaml"].read_text(encoding="utf-8"), encoding="utf-8")
    proj = fake_projects["proj_dir"]
    (proj / "roles").mkdir()
    (proj / "roles" / "builder.md").write_text("---\nname: builder\ndescription: Builds.\n---\nBuild.\n",
                                               encoding="utf-8")
    (proj / "simplex.yaml").write_text("version: 1\nroles: [roles/builder.md]\n", encoding="utf-8")
    return root


def _generate_alpha():
    import project_resolver
    from project_relay import generator
    generator.use(project_resolver.get_project("alpha"), lambda: None)
    return generator.BRAIN_ROOT / ".claude" / "agents" / "alpha--builder.md"


def test_generation_record_none(fake_repo, fake_projects):
    res = doctor.check_generation_record(_record_root(fake_repo, fake_projects))
    assert (res["name"], res["level"], res["detail"]) == ("generation record", doctor.OK, "none (nothing generated)")


def test_generation_record_damaged(fake_repo, fake_projects):
    from project_relay import generated
    root = _record_root(fake_repo, fake_projects, setting="alpha")
    generated.GENERATED_JSON.write_text("[]", encoding="utf-8")
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, "database/generated.json is damaged (not a JSON object)")
    assert res["remedy"] == ("move it aside and run simplex project use alpha again "
                             "(the ticket gate reads MCP edit tools from it)")


def test_generation_record_matches_then_drifts(fake_repo, fake_projects):
    root = _record_root(fake_repo, fake_projects, setting="alpha")
    agent = _generate_alpha()
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "alpha - 1 file(s), 0 key(s) match")
    agent.unlink()
    (fake_projects["proj_dir"] / "simplex.yaml").write_text("version: 1\nroles: []\n", encoding="utf-8")
    res = doctor.check_generation_record(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == ("alpha - manifest or its files changed since simplex project use alpha; "
                             "run it again (+1 more)")
    assert res["remedy"] == "simplex project use alpha"


def test_generation_record_and_setting_disagree(fake_repo, fake_projects):
    root = _record_root(fake_repo, fake_projects, setting="alpha")
    res = doctor.check_generation_record(root)             # a setting, no record yet
    assert (res["level"], res["detail"]) == (doctor.WARN, "no record, while the active_project setting is alpha")
    assert res["remedy"] == "simplex project use alpha (or simplex project use --clear)"
    _generate_alpha()
    (root / "database" / "config.json").write_text('{"onboarding_complete": true}', encoding="utf-8")
    res = doctor.check_generation_record(root)             # a record, the setting removed by hand
    assert (res["level"], res["detail"]) == (
        doctor.WARN, "the record names alpha, the active_project setting is not set")
    assert res["remedy"] == "simplex project use --clear (or simplex project use alpha)"


def test_generation_record_setting_without_manifest_or_record_is_ok(fake_repo, fake_projects):
    """F9: nothing is generated for a project with no manifest, so a setting
    from before plan step C8 with no record is not a difference."""
    root = _record_root(fake_repo, fake_projects, setting="alpha")
    (fake_projects["proj_dir"] / "simplex.yaml").unlink()
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "none (alpha has no manifest: nothing to generate)")


def test_generation_record_check_runs_after_config_branches():
    names = [c.__name__ for c in doctor.CHECKS]
    assert names[names.index("check_config_branches") + 1] == "check_generation_record"
