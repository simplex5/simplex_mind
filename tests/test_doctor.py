"""Doctor: onboarding classification (the config-untracking seam) and exit
codes (SIMP-D2-021)."""
from pathlib import Path

import pytest

import doctor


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
    """Whole-doctor runs must not probe external CLIs (`gh`, pixelbrowse) nor scan the
    real ~/.claude/projects; the tests of those checks stub what they need."""
    from conversation import conversation_ingest
    import local_ci
    monkeypatch.setattr(local_ci, "_gh", _gh_answers(installed=False))   # no real gh call
    monkeypatch.setattr(conversation_ingest, "brain_dir_unresolved", lambda: False)
    monkeypatch.setattr(conversation_ingest, "_default_source_dirs", lambda: [])
    import pixelbrowse
    monkeypatch.setattr(pixelbrowse, "status", lambda: (False, "stubbed"))   # no real PATH or browser scan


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


# ── SIMP-D1-242: a project's ref file is its only instruction file ───────────

def _instruction_repo(fake_repo, ref_text="rules\n"):
    root = fake_repo(config={"onboarding_complete": True})
    proj = root / "proj"
    proj.mkdir()
    (proj / "CLAUDE.md.ref").write_text(ref_text, encoding="utf-8")
    (root / "projects.yaml").write_text(
        f"machine: T9\nprojects:\n  p:\n    path: {proj.as_posix()}\n    ref_file: CLAUDE.md.ref\n"
        f"    ticket_prefix: P\n", encoding="utf-8")
    return root, proj


def test_instruction_files_ok_with_only_the_ref_file(fake_repo):
    import doctor
    root, _ = _instruction_repo(fake_repo)
    res = doctor.check_instruction_files(root)
    assert res["level"] == doctor.OK and res["detail"] == "1 project(s), ref file only"


def test_instruction_files_ok_without_projects_yaml(fake_repo):
    import doctor
    root = fake_repo(config={"onboarding_complete": True})
    assert doctor.check_instruction_files(root) == {
        "name": "instruction files", "level": doctor.OK, "detail": "no projects", "remedy": ""}


def test_instruction_files_warns_on_a_pointer_claude_md(fake_repo):
    import doctor
    root, proj = _instruction_repo(fake_repo)
    (proj / "CLAUDE.md").write_text("see CLAUDE.md.ref\n", encoding="utf-8")
    res = doctor.check_instruction_files(root)
    assert res["level"] == doctor.WARN and "p: CLAUDE.md" in res["detail"]


def test_instruction_files_lists_each_extra_by_project_name(fake_repo):
    import doctor
    root, proj = _instruction_repo(fake_repo)
    other = root / "other"
    other.mkdir()
    (other / "CLAUDE.md.ref").write_text("rules\n", encoding="utf-8")
    (other / "AGENTS.md").write_text("pointer\n", encoding="utf-8")
    (root / "projects.yaml").write_text(
        f"machine: T9\nprojects:\n  p:\n    path: {proj.as_posix()}\n    ref_file: CLAUDE.md.ref\n"
        f"    ticket_prefix: P\n  a:\n    path: {other.as_posix()}\n    ref_file: CLAUDE.md.ref\n"
        f"    ticket_prefix: A\n", encoding="utf-8")
    (proj / "AGENTS.md").write_text("pointer\n", encoding="utf-8")
    res = doctor.check_instruction_files(root)
    assert res["level"] == doctor.WARN and res["detail"] == "a: AGENTS.md; p: AGENTS.md"


def test_instruction_files_accepts_an_upstream_agents_md_named_by_the_marker_line(fake_repo):
    import doctor
    root, proj = _instruction_repo(
        fake_repo, ref_text="- Upstream file kept: `AGENTS.md` (his instructions, never edited here)\n")
    (proj / "AGENTS.md").write_text("upstream's file\n", encoding="utf-8")
    assert doctor.check_instruction_files(root)["level"] == doctor.OK


def test_instruction_files_warns_on_an_agents_md_the_ref_file_does_not_name_as_upstream(fake_repo):
    import doctor
    root, proj = _instruction_repo(fake_repo, ref_text="Rules only.\n")
    (proj / "AGENTS.md").write_text("upstream's file\n", encoding="utf-8")
    res = doctor.check_instruction_files(root)
    assert res["level"] == doctor.WARN and "p: AGENTS.md" in res["detail"]


def test_instruction_files_prose_naming_upstream_does_not_exempt_the_file(fake_repo):
    import doctor
    root, proj = _instruction_repo(
        fake_repo, ref_text="Never edit `AGENTS.md` here: it is upstream's\n")
    (proj / "AGENTS.md").write_text("upstream's file\n", encoding="utf-8")
    res = doctor.check_instruction_files(root)
    assert res["level"] == doctor.WARN and "p: AGENTS.md" in res["detail"]


def test_instruction_files_deleted_upstream_claude_md_line_does_not_exempt_it(fake_repo):
    import doctor
    root, proj = _instruction_repo(
        fake_repo, ref_text="- Upstream's `CLAUDE.md` is deleted here on purpose.\n")
    (proj / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
    res = doctor.check_instruction_files(root)
    assert res["level"] == doctor.WARN and res["detail"] == "p: CLAUDE.md"


def test_instruction_files_check_runs_right_after_projects_yaml():
    import doctor
    names = [c.__name__ for c in doctor.CHECKS]
    assert names[names.index("check_projects_yaml") + 1] == "check_instruction_files"


# ── SIMP-D1-343: ref file size ceiling (46,080 B / 800 lines) ───────────────

def test_ref_file_size_check_runs_right_after_instruction_files():
    import doctor
    names = [c.__name__ for c in doctor.CHECKS]
    assert names[names.index("check_instruction_files") + 1] == "check_ref_file_size"


def test_ref_file_size_no_projects_and_missing_ref_file(fake_repo):
    import doctor
    root = fake_repo(config={"onboarding_complete": True})
    assert doctor.check_ref_file_size(root)["level"] == doctor.OK

    missing_proj = root / "missing_proj"
    missing_proj.mkdir()
    (root / "projects.yaml").write_text(
        f"machine: T9\nprojects:\n  p:\n    path: {missing_proj.as_posix()}\n"
        "    ref_file: AGENTS.md.ref\n    ticket_prefix: P\n",
        encoding="utf-8",
    )
    res = doctor.check_ref_file_size(root)
    assert res["level"] == doctor.OK
    assert "0 project(s)" in res["detail"]


def test_ref_file_size_exact_boundaries_pass(fake_repo):
    import doctor
    root = fake_repo(config={"onboarding_complete": True})
    p_bytes = root / "p_bytes"
    p_lines = root / "p_lines"
    p_bytes.mkdir()
    p_lines.mkdir()
    (p_bytes / "AGENTS.md.ref").write_bytes(b"a" * doctor.REF_FILE_MAX_BYTES)
    (p_lines / "AGENTS.md.ref").write_text("x\n" * doctor.REF_FILE_MAX_LINES, encoding="utf-8")
    (root / "projects.yaml").write_text(
        f"machine: T9\nprojects:\n"
        f"  b:\n    path: {p_bytes.as_posix()}\n    ref_file: AGENTS.md.ref\n    ticket_prefix: B\n"
        f"  l:\n    path: {p_lines.as_posix()}\n    ref_file: AGENTS.md.ref\n    ticket_prefix: L\n",
        encoding="utf-8",
    )
    res = doctor.check_ref_file_size(root)
    assert res["level"] == doctor.OK
    assert "2 project(s)" in res["detail"]


def test_ref_file_size_warns_only_for_oversized_bytes_or_lines(fake_repo):
    import doctor
    root = fake_repo(config={"onboarding_complete": True})
    ok_proj = root / "ok_proj"
    big_bytes = root / "big_bytes"
    big_lines = root / "big_lines"
    for d in (ok_proj, big_bytes, big_lines):
        d.mkdir()
    (ok_proj / "AGENTS.md.ref").write_text("small\n", encoding="utf-8")
    (big_bytes / "AGENTS.md.ref").write_bytes(b"a" * (doctor.REF_FILE_MAX_BYTES + 1))
    (big_lines / "CLAUDE.md.ref").write_text("x\n" * (doctor.REF_FILE_MAX_LINES + 1), encoding="utf-8")
    (root / "projects.yaml").write_text(
        f"machine: T9\nprojects:\n"
        f"  okp:\n    path: {ok_proj.as_posix()}\n    ref_file: AGENTS.md.ref\n    ticket_prefix: OKP\n"
        f"  overb:\n    path: {big_bytes.as_posix()}\n    ref_file: AGENTS.md.ref\n    ticket_prefix: OVB\n"
        f"  overl:\n    path: {big_lines.as_posix()}\n    ref_file: CLAUDE.md.ref\n    ticket_prefix: OVL\n",
        encoding="utf-8",
    )
    res = doctor.check_ref_file_size(root)
    assert res["level"] == doctor.WARN
    assert "okp" not in res["detail"]
    assert "overb (AGENTS.md.ref: 46,081 B / 1 lines)" in res["detail"]
    assert "overl (CLAUDE.md.ref: 1,602 B / 801 lines)" in res["detail"]
    assert "docs/code-map.md" in res["remedy"]


# ── SIMP-D1-139: an entry with no branch: is normal (project layer) ──────────

def test_projects_yaml_accepts_a_branchless_entry_and_still_warns_on_a_missing_path(fake_repo):
    import doctor
    root = fake_repo(config={"onboarding_complete": True})
    proj = root / "proj"
    proj.mkdir()
    (proj / "CLAUDE.md.ref").write_text("rules\n", encoding="utf-8")
    entry = "  p:\n    path: {}\n    ref_file: CLAUDE.md.ref\n    ticket_prefix: PRJ\n"
    (root / "projects.yaml").write_text(f"machine: T9\nprojects:\n{entry.format(proj)}", encoding="utf-8")
    assert doctor.check_projects_yaml(root) == doctor._result("projects.yaml", doctor.OK, "1 project(s), machine T9")
    (root / "projects.yaml").write_text(f"machine: T9\nprojects:\n{entry.format(root / 'gone')}", encoding="utf-8")
    res = doctor.check_projects_yaml(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == f"project 'p' path does not exist: {root / 'gone'}"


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


# ── SIMP-D2-233 weekly file sweep ────────────────────────────────────────────

def test_file_sweep_check_states(fake_repo):
    import json
    import file_sweep
    root = fake_repo(config={"onboarding_complete": True})
    assert doctor.FILE_SWEEP_STATE_REL == file_sweep.STATE_REL                  # the same file the sweep writes
    state = root / doctor.FILE_SWEEP_STATE_REL
    memory = root / "database" / "memory" / "memory_sweep_state.json"
    # a fresh machine: neither sweep has run, the memory sweep's WARN is the one warning
    assert not memory.exists()
    assert doctor.check_file_sweep(root) == doctor._result(
        "file sweep", doctor.OK, "not run yet: waits for the first weekly sweep")
    memory.write_text(json.dumps({"pending": []}), encoding="utf-8")                  # no last_run yet
    assert doctor.check_file_sweep(root)["level"] == doctor.OK
    # the memory sweep ran but the file sweep never did: the chain is broken
    memory.write_text(json.dumps({"last_run": "2026-11-29T04:30:00+00:00", "pending": []}), encoding="utf-8")
    assert doctor.check_file_sweep(root) == doctor._result(
        "file sweep", doctor.WARN, "never ran (the weekly memory sweep runs it; simplex files sweep runs it now)")
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    recent, old = now - timedelta(days=13, hours=23), now - timedelta(days=14, hours=1)
    summary = "scanned: 2 candidate(s), 2 queued, 0 dropped, 2 pending"
    state.write_text(json.dumps({"last_run": recent.isoformat(), "last_run_error": None,
                                 "last_run_summary": summary, "pending": [{"id": "F1"}, {"id": "F2"}]}),
                     encoding="utf-8")
    assert doctor.check_file_sweep(root) == doctor._result(
        "file sweep", doctor.OK, f"last run {recent.isoformat()[:10]}: {summary}")
    # live pending count overrides stale last_run_summary suffix after resolve
    state.write_text(json.dumps({"last_run": recent.isoformat(), "last_run_error": None,
                                 "last_run_summary": summary, "pending": []}),
                     encoding="utf-8")
    assert doctor.check_file_sweep(root) == doctor._result(
        "file sweep", doctor.OK,
        f"last run {recent.isoformat()[:10]}: scanned: 2 candidate(s), 2 queued, 0 dropped, 0 pending")
    state.write_text(json.dumps({"last_run": recent.isoformat(), "last_run_error": None,
                                 "last_run_summary": summary, "pending": [{"id": "F2"}]}),
                     encoding="utf-8")
    assert doctor.check_file_sweep(root)["detail"].endswith(", 1 pending")
    state.write_text(json.dumps({"last_run": recent.isoformat(), "last_run_error": None,
                                 "last_run_summary": "scanned: 0 candidate(s)", "pending": []}),
                     encoding="utf-8")
    assert doctor.check_file_sweep(root) == doctor._result(
        "file sweep", doctor.OK, f"last run {recent.isoformat()[:10]}: scanned: 0 candidate(s), 0 pending")
    state.write_text(json.dumps({"last_run": recent.isoformat(), "last_run_error": None,
                                 "last_run_summary": "", "pending": []}),
                     encoding="utf-8")
    assert doctor.check_file_sweep(root) == doctor._result(
        "file sweep", doctor.OK, f"last run {recent.isoformat()[:10]}: 0 pending")
    state.write_text(json.dumps({"last_run": old.isoformat(), "last_run_error": None,
                                 "last_run_summary": summary}), encoding="utf-8")
    assert doctor.check_file_sweep(root) == doctor._result(
        "file sweep", doctor.WARN, f"last run {old.isoformat()[:10]}, over 14 days ago: the weekly sweep has "
                                   f"not run it; simplex files sweep runs it now")
    state.write_text(json.dumps({"last_run": old.replace(tzinfo=None).isoformat()}), encoding="utf-8")
    assert doctor.check_file_sweep(root)["level"] == doctor.WARN          # a naive time reads as UTC
    state.write_text(json.dumps({"last_run": "2026-11-29T04:30:00+00:00",
                                 "last_run_error": {"at": "2026-11-30", "error": "RuntimeError: git ls-files failed"}}),
                     encoding="utf-8")
    res = doctor.check_file_sweep(root)
    assert res["level"] == doctor.FAIL and res["detail"] == "last run failed: RuntimeError: git ls-files failed"
    assert "simplex files sweep" in res["remedy"]
    state.write_text("{nope", encoding="utf-8")
    res = doctor.check_file_sweep(root)
    assert res["level"] == doctor.FAIL and "simplex files sweep" in res["remedy"]
    state.write_text("[]", encoding="utf-8")
    assert doctor.check_file_sweep(root)["level"] == doctor.FAIL
    assert doctor.check_file_sweep in doctor.CHECKS


# ── version tuple helper & SIMP-D1-320 removal ───────────────────────────────

def test_versions_compare_as_numbers_not_strings():
    assert doctor._version_tuple("2.1.291 (Claude Code)") == (2, 1, 291)
    assert doctor._version_tuple("2.1.291") < doctor._version_tuple("2.1.1000")   # "2.1.291" > "2.1.1000" as text
    assert doctor._version_tuple("2.1.291") < doctor._version_tuple("2.2")
    assert doctor._version_tuple("2.1") < doctor._version_tuple("2.1.291")
    assert doctor._version_tuple("no version here") is None and doctor._version_tuple("") is None


def test_claude_code_version_check_removed():
    import _common
    assert not hasattr(doctor, "check_claude_code_version")
    assert not hasattr(doctor, "_installed_claude_version")
    assert not hasattr(_common, "CLAUDE_CODE_VERIFIED_VERSION")
    assert all(c.__name__ != "check_claude_code_version" for c in doctor.CHECKS)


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
    assert (res["level"], res["detail"]) == (
        doctor.OK, "1 project(s) generated (alpha) - every file and key matches")
    agent.unlink()
    (fake_projects["proj_dir"] / "simplex.yaml").write_text("version: 1\nroles: []\n", encoding="utf-8")
    res = doctor.check_generation_record(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == ("alpha - manifest or its files changed since simplex project use alpha; "
                             "run it again (+1 more)")
    assert res["remedy"] == "simplex project use alpha"


def test_generation_record_setting_not_generated_and_no_setting(fake_repo, fake_projects):
    root = _record_root(fake_repo, fake_projects, setting="alpha")
    res = doctor.check_generation_record(root)             # a setting, no record yet
    assert (res["level"], res["detail"]) == (doctor.WARN, "no record, while the active_project setting is alpha")
    assert res["remedy"] == "simplex project use alpha (or simplex project use --clear)"
    _generate_alpha()
    (root / "database" / "config.json").write_text('{"onboarding_complete": true}', encoding="utf-8")
    res = doctor.check_generation_record(root)             # the setting cleared: alpha's files stay (C12a)
    assert (res["level"], res["detail"], res["remedy"]) == (
        doctor.OK, "1 project(s) generated (alpha) - every file and key matches", "")


def test_generation_record_setting_without_manifest_or_record_is_ok(fake_repo, fake_projects):
    """F9: nothing is generated for a project with no manifest, so a setting
    from before plan step C8 with no record is not a difference."""
    root = _record_root(fake_repo, fake_projects, setting="alpha")
    (fake_projects["proj_dir"] / "simplex.yaml").unlink()
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "none (alpha has no manifest: nothing to generate)")


def test_generation_record_setting_without_manifest_beside_a_generated_project_is_ok(fake_repo, fake_projects,
                                                                                    tmp_path):
    """C12a review I1: another project generated beside a setting whose project has no
    manifest is not a difference; use of it would write nothing."""
    root = _record_root(fake_repo, fake_projects, setting="beta")
    beta = tmp_path / "proj_beta"
    beta.mkdir()
    with open(root / "projects.yaml", "a", encoding="utf-8") as f:
        f.write(f"  beta:\n    path: {beta.as_posix()}\n    ticket_prefix: BETA\n")
    _generate_alpha()
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "1 project(s) generated (alpha) - every file and key matches")
    (beta / "simplex.yaml").write_text("version: 1\n", encoding="utf-8")       # with a manifest it is one
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, "the active_project setting beta is not generated")
    assert res["remedy"] == "simplex project use beta (or simplex project use --clear)"


def _add_beta(root, fake_projects, tmp_path):
    """beta registered in both projects.yaml files, with a manifest of one role."""
    import project_resolver
    beta = tmp_path / "proj_beta"
    (beta / "roles").mkdir(parents=True)
    (beta / "roles" / "helper.md").write_text("---\nname: helper\ndescription: Helps.\n---\nHelp.\n",
                                              encoding="utf-8")
    (beta / "simplex.yaml").write_text("version: 1\nroles: [roles/helper.md]\n", encoding="utf-8")
    for path in (root / "projects.yaml", fake_projects["yaml"]):
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"  beta:\n    path: {beta.as_posix()}\n    ticket_prefix: BETA\n")
    project_resolver._projects_cache = None
    return beta


def _generate(name):
    import project_resolver
    from project_relay import generator
    generator.use(project_resolver.get_project(name), lambda: None)
    return generator.BRAIN_ROOT / ".claude" / "agents"


@pytest.mark.parametrize("setting", ["alpha", "beta", None])
def test_generation_record_checks_every_generated_project(fake_repo, fake_projects, tmp_path, setting):
    """C12a: two projects side by side; the check names each one whose files
    differ, whichever project the setting names."""
    root = _record_root(fake_repo, fake_projects, setting=setting)
    _add_beta(root, fake_projects, tmp_path)
    _generate("alpha")
    agents = _generate("beta")
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"], res["remedy"]) == (
        doctor.OK, "2 project(s) generated (alpha, beta) - every file and key matches", "")
    (agents / "beta--helper.md").write_text("edited by hand\n", encoding="utf-8")
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, "beta - .claude/agents/beta--helper.md was changed since it was generated; "
                     "run simplex project use beta again")
    assert res["remedy"] == "simplex project use beta"
    (agents / "alpha--builder.md").unlink()
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, "alpha - .claude/agents/alpha--builder.md is missing; run simplex project use alpha again; "
                     "beta - .claude/agents/beta--helper.md was changed since it was generated; "
                     "run simplex project use beta again")
    assert res["remedy"] == "simplex project use alpha; simplex project use beta"


def test_generation_record_damaged_entry_beside_a_good_one(fake_repo, fake_projects, tmp_path):
    import json
    from project_relay import generated
    root = _record_root(fake_repo, fake_projects, setting="alpha")
    _add_beta(root, fake_projects, tmp_path)
    _generate("alpha")
    _generate("beta")
    record = json.loads(generated.GENERATED_JSON.read_text(encoding="utf-8"))
    record["generated"]["beta"]["files"][".claude/settings.json"] = "0" * 64
    generated.GENERATED_JSON.write_text(json.dumps(record), encoding="utf-8")
    res = doctor.check_generation_record(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, "database/generated.json is damaged "
                     "(generated.beta.files names '.claude/settings.json', not a generated path)")
    assert res["remedy"] == ("move it aside and run simplex project use alpha again "
                             "(the ticket gate reads MCP edit tools from it)")


def test_generation_record_check_runs_after_config_branches():
    names = [c.__name__ for c in doctor.CHECKS]
    assert names[names.index("check_config_branches") + 1] == "check_generation_record"


# ── SIMP-L3-062: project layer readiness checks (plan step C9) ───────────────

READINESS = ["check_project_manifest", "check_brain_python", "check_relay_registration",
             "check_generated_ignored", "check_changeover", "check_machine_content"]


def test_readiness_checks_run_after_the_generation_record():
    names = [c.__name__ for c in doctor.CHECKS]
    i = names.index("check_generation_record")
    assert names[i + 1:i + 7] == READINESS
    assert names[i + 7:i + 9] == ["check_statusline", "check_memory_tree"]   # SIMP-L3-050, plan step C14
    assert names[i + 9] == "check_project_repos"   # SIMP-D2-191, right after them
    assert names[-1] == "check_hermes"               # SIMP-D1-319: optional Hermes wiring check
    assert names[names.index("check_agy_hooks") + 1] == "check_agy_config"
    assert len(doctor.CHECKS) == 45   # SIMP-D1-348 added check_agy_tab_anchor; SIMP-D1-343 added check_ref_file_size; SIMP-D1-326 added check_file_index; SIMP-D2-287 added check_agy_config; SIMP-D1-325 added check_repo_consistency; SIMP-D1-320 removed check_claude_code_version; SIMP-D1-319 added check_hermes; SIMP-D2-276 added the agy-hooks check; SIMP-D2-275 added the agy-statusline check; SIMP-L3-083 added the pixelbrowse check; SIMP-D2-197 removed the two subconscious checks; SIMP-D1-180 added the split's, then the memory-id and project-database checks; SIMP-D1-242 added the instruction-files check; SIMP-D2-211 the tab-project check; SIMP-D2-223 the rule-index check; SIMP-D2-233 the file-sweep check



@pytest.fixture
def home(tmp_path, monkeypatch):
    """A fake home folder: Path.home() and user-home env vars point into tmp_path."""
    from pathlib import Path
    fake = tmp_path / "home"
    fake.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake))
    monkeypatch.setenv("HOME", str(fake))
    monkeypatch.setenv("USERPROFILE", str(fake))
    monkeypatch.delenv("HERMES_HOME", raising=False)
    monkeypatch.delenv("HERMES_DATA_DIR_SUFFIX", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(fake / "AppData" / "Local"))
    return fake


def _brain_copy(root):
    """The brain's own .gitignore and .claude/settings.json in a temp root."""
    import shutil
    from conftest import REPO_ROOT
    (root / ".claude").mkdir(exist_ok=True)
    shutil.copy(REPO_ROOT / ".gitignore", root / ".gitignore")
    shutil.copy(REPO_ROOT / ".claude" / "settings.json", root / ".claude" / "settings.json")


def test_readiness_checks_stay_quiet_in_branch_mode(fake_repo, home, monkeypatch):
    """Memory #263: a machine in branch mode with no manifests and no setting gets
    no new warning, whatever machine-level content it has."""
    import json
    import sys
    root = _brain_repo(fake_repo, config={"onboarding_complete": True})
    _brain_copy(root)
    _git(root, "branch", "alpha-branch")                       # alpha still has its brain branch
    (home / ".claude" / "skills" / "kit").mkdir(parents=True)
    (home / ".claude" / "skills" / "kit" / "SKILL.md").write_text("x\n", encoding="utf-8")
    (home / ".claude" / "agents").mkdir()
    (home / ".claude" / "agents" / "helper.md").write_text("x\n", encoding="utf-8")
    (home / ".claude.json").write_text(json.dumps(
        {"projects": {str(root): {"mcpServers": {"cad": {}}}}}), encoding="utf-8")
    monkeypatch.setattr(doctor, "_brain_python", lambda r: (sys.executable, ""))
    results = {r["name"]: r for r in doctor.run_checks(root)}
    six = ["project manifest", "brain python", "relay", "generated paths ignored", "changeover",
           "machine-level content"]
    assert [(n, results[n]["level"]) for n in six] == [(n, doctor.OK) for n in six]
    assert results["machine-level content"]["detail"] == (
        "3 item(s) to decide at migration (plan step C13): skills kit; agents helper; MCP servers cad")


# check_project_manifest

def _manifest_root(fake_repo, fake_projects, manifest=None, setting="alpha"):
    """A brain root registering alpha (the fake project) with `setting` active;
    `manifest` is written as alpha's simplex.yaml."""
    root = fake_repo(config={"active_project": setting} if setting else {"onboarding_complete": True})
    (root / "projects.yaml").write_text(fake_projects["yaml"].read_text(encoding="utf-8"), encoding="utf-8")
    if manifest is not None:
        (fake_projects["proj_dir"] / "simplex.yaml").write_text(manifest, encoding="utf-8")
    return root


def test_project_manifest_branch_mode(fake_repo, fake_projects):
    for setting in (None, "nope"):
        res = doctor.check_project_manifest(_manifest_root(fake_repo, fake_projects, setting=setting))
        assert (res["name"], res["level"], res["detail"]) == ("project manifest", doctor.OK, "none — branch mode")


def test_project_manifest_without_manifest_checks_the_systems_file(fake_repo, fake_projects):
    root = _manifest_root(fake_repo, fake_projects)
    systems = fake_projects["proj_dir"] / "simplex-systems.md"
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, f"alpha: no systems file at {systems}; the digest shows no systems for it")
    assert res["remedy"] == "create it (the project's section of its old brain branch's database/memory/systems.md)"
    systems.write_text("# alpha\n", encoding="utf-8")
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (doctor.OK, f"alpha: no manifest; systems file {systems}")


def test_project_manifest_error_fails(fake_repo, fake_projects):
    root = _manifest_root(fake_repo, fake_projects, manifest="version: 2\n")
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (doctor.FAIL, "alpha: unknown version 2")
    assert res["remedy"] == (f"fix {fake_projects['proj_dir'] / 'simplex.yaml'} "
                             "(simplex project use alpha checks it again)")


def test_project_manifest_over_the_event_timeout_limit_fails(fake_repo, fake_projects):
    """SIMP-D2-182: the relay's per-event limit (core.validate) reaches doctor's line."""
    root = _manifest_root(fake_repo, fake_projects, manifest=(
        "version: 1\nhooks:\n  stop:\n"
        "    - {id: unity-compile, script: a.py, timeout: 170}\n"
        "    - {id: lint, script: b.py, timeout: 10}\n"))
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (
        doctor.FAIL, "alpha: hooks.stop: timeouts add up to 180 s (unity-compile 170, lint 10); "
                     "the limit for stop is 175 s (Claude Code's 180 s minus 5)")


def _full_project(fake_projects, home, monkeypatch):
    """alpha with a project venv, one program (this test's own python, put first
    on PATH), a required skill and program, and a systems file."""
    import os
    import shutil
    import sys
    from pathlib import Path
    proj = fake_projects["proj_dir"]
    bindir = proj / "venv" / ("Scripts" if os.name == "nt" else "bin")
    bindir.mkdir(parents=True)
    # A real home: on Windows the symlinked venv launcher reads this file and runs home's python.exe
    # ("home = x" made it fail with "No Python at", SIMP-D2-239).
    base = Path(getattr(sys, "_base_executable", sys.executable)).parent
    (proj / "venv" / "pyvenv.cfg").write_text(f"home = {base}\n", encoding="utf-8")
    python = bindir / ("python.exe" if os.name == "nt" else "python")
    try:
        os.symlink(sys.executable, python)
    except OSError:     # Windows without the symlink privilege: a stand-in file the version run answers for
        python.write_bytes(b"")
        real = doctor._python_version
        monkeypatch.setattr(doctor, "_python_version",
                            lambda exe, *a: real(sys.executable, *a) if Path(exe) == python else real(exe, *a))
    monkeypatch.setenv("PATH", os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""))
    program = Path(sys.executable).name
    (home / ".claude" / "skills" / "kit").mkdir(parents=True)
    (home / ".claude" / "skills" / "kit" / "SKILL.md").write_text("x\n", encoding="utf-8")
    (proj / "simplex-systems.md").write_text("# alpha\n", encoding="utf-8")
    rel = python.relative_to(proj).as_posix()
    (proj / "simplex.yaml").write_text(
        f"version: 1\npython: {rel}\nprograms: [{program}]\n"
        f"requires:\n  skills: [kit]\n  programs: [{program}]\n"
        f"hooks:\n  stop:\n    - {{id: prog, run: program, program: {program}, timeout: 10}}\n"
        f"    - {{id: rec, script: hooks/rec.py, timeout: 10}}\n", encoding="utf-8")
    return program, shutil.which(program)


def test_project_manifest_ok_names_python_programs_requires_and_systems(fake_repo, fake_projects, home,
                                                                         monkeypatch):
    import platform
    root = _manifest_root(fake_repo, fake_projects)
    program, resolved = _full_project(fake_projects, home, monkeypatch)
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, f"alpha - manifest ok; python {platform.python_version()}; programs {program}={resolved}; "
                   "requires 2 present; systems simplex-systems.md")


def test_project_manifest_warns_on_every_missing_need(fake_repo, fake_projects, home, monkeypatch):
    import shutil
    root = _manifest_root(fake_repo, fake_projects)
    _full_project(fake_projects, home, monkeypatch)
    shutil.rmtree(home / ".claude" / "skills" / "kit")
    (fake_projects["proj_dir"] / "simplex-systems.md").unlink()
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN,
        "alpha - required skill kit not found in user skills "
        "(~/.claude/skills, ~/.hermes/skills, ~/.gemini/antigravity-cli/skills) (+1 more)",
    )
    assert res["remedy"] == (
        "install the skill kit into your AI CLI's skills folder "
        "(e.g. ~/.claude/skills/kit, ~/.hermes/skills/kit, or ~/.gemini/antigravity-cli/skills/kit)"
    )


def test_project_manifest_required_skill_needs_its_skill_md(fake_repo, fake_projects, home, monkeypatch):
    """SIMP-D2-184: a required skill's folder without SKILL.md is not a skill."""
    root = _manifest_root(fake_repo, fake_projects)
    _full_project(fake_projects, home, monkeypatch)
    (home / ".claude" / "skills" / "kit" / "SKILL.md").unlink()
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN,
        "alpha - required skill kit not found in user skills "
        "(~/.claude/skills, ~/.hermes/skills, ~/.gemini/antigravity-cli/skills)",
    )


@pytest.mark.parametrize("location", ["hermes-top", "hermes-category", "antigravity"])
def test_project_manifest_accepts_required_skill_in_hermes_or_antigravity(
        fake_repo, fake_projects, home, monkeypatch, location):
    """SIMP-D1-330: requires.skills passes when installed only under Hermes (top-level or
    one category folder deep) or Antigravity CLI, with ~/.claude/skills absent."""
    import shutil
    import sys
    root = _manifest_root(fake_repo, fake_projects)
    _full_project(fake_projects, home, monkeypatch)
    shutil.rmtree(home / ".claude" / "skills")
    if location == "hermes-top":
        target = doctor._hermes_skills_dir() / "kit"
        if sys.platform != "win32":
            assert doctor._hermes_skills_dir() == home / ".hermes" / "skills"
    elif location == "hermes-category":
        target = doctor._hermes_skills_dir() / "productivity" / "kit"
    else:
        target = home / ".gemini" / "antigravity-cli" / "skills" / "kit"
    target.mkdir(parents=True)
    # Folder without SKILL.md is still missing
    assert doctor.check_project_manifest(root)["level"] == doctor.WARN
    (target / "SKILL.md").write_text("x\n", encoding="utf-8")
    res = doctor.check_project_manifest(root)
    assert res["level"] == doctor.OK


def test_project_manifest_accepts_required_skill_under_custom_hermes_home(
        fake_repo, fake_projects, home, tmp_path, monkeypatch):
    """SIMP-D1-330: requires.skills respects an explicit HERMES_HOME override."""
    import shutil
    root = _manifest_root(fake_repo, fake_projects)
    _full_project(fake_projects, home, monkeypatch)
    shutil.rmtree(home / ".claude" / "skills")
    custom = tmp_path / "custom-hermes"
    (custom / "skills" / "productivity" / "kit").mkdir(parents=True)
    (custom / "skills" / "productivity" / "kit" / "SKILL.md").write_text("x\n", encoding="utf-8")
    monkeypatch.setenv("HERMES_HOME", str(custom))
    res = doctor.check_project_manifest(root)
    assert res["level"] == doctor.OK


def test_project_manifest_warns_when_the_project_python_is_gone(fake_repo, fake_projects, home, monkeypatch):
    import os
    root = _manifest_root(fake_repo, fake_projects)
    _full_project(fake_projects, home, monkeypatch)
    python = next(p for p in (fake_projects["proj_dir"] / "venv").rglob("python*"))
    os.unlink(python)
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, f"alpha - project python {python} not found")


def test_project_manifest_warns_when_the_project_python_will_not_run(fake_repo, fake_projects, home, monkeypatch):
    import os
    original = doctor._python_version        # _full_project may stand it in on Windows
    root = _manifest_root(fake_repo, fake_projects)
    _full_project(fake_projects, home, monkeypatch)
    monkeypatch.setattr(doctor, "_python_version", original)
    python = next(p for p in (fake_projects["proj_dir"] / "venv").rglob("python*"))
    os.unlink(python)
    python.write_bytes(b"")                  # there, but no interpreter: the run fails
    res = doctor.check_project_manifest(root)
    assert res["level"] == doctor.WARN
    assert res["detail"].startswith(f"alpha - project python {python} does not run (")
    assert res["remedy"] == f"repair the project's venv at {python}"


def test_project_manifest_warns_on_a_missing_required_program(fake_repo, fake_projects, home, monkeypatch):
    root = _manifest_root(fake_repo, fake_projects)
    _full_project(fake_projects, home, monkeypatch)
    real_which = doctor.shutil.which
    monkeypatch.setattr(doctor.shutil, "which", lambda name, *a, **k: None if name == "nosuchreq"
                        else real_which(name, *a, **k))
    manifest = fake_projects["proj_dir"] / "simplex.yaml"
    text = manifest.read_text(encoding="utf-8")
    assert text.count("\n  programs: [") == 1          # the requires: entry, not the top-level programs:
    manifest.write_text(text.replace("\n  programs: [", "\n  programs: [nosuchreq, ", 1), encoding="utf-8")
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, "alpha - required program nosuchreq not found on PATH")
    assert res["remedy"] == "install nosuchreq"


def test_project_manifest_warns_on_a_program_not_on_path(fake_repo, fake_projects, home, monkeypatch):
    root = _manifest_root(fake_repo, fake_projects)
    _full_project(fake_projects, home, monkeypatch)
    real_which = doctor.shutil.which
    monkeypatch.setattr(doctor.shutil, "which", lambda name, *a, **k: None if name == "nosuchtool"
                        else real_which(name, *a, **k))
    manifest = fake_projects["proj_dir"] / "simplex.yaml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace("programs: [", "programs: [nosuchtool, ", 1),
                        encoding="utf-8")
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, "alpha - program nosuchtool not found on PATH")
    assert res["remedy"] == "install nosuchtool or put it on PATH"


def _relay_row(root, monkeypatch, check, reason):
    """One project_relay event in <root>/database/hooks.db, written by hook_state."""
    from memory import hook_state
    monkeypatch.setattr(hook_state, "DB_PATH", root / "database" / "hooks.db")
    hook_state.log_event("project_relay", "s1", check, "ok", reason=reason)


def test_project_manifest_compares_the_relays_program_path(fake_repo, fake_projects, home, monkeypatch):
    """Rows are matched by check name (<event>/<command id>) of the commands that
    run the program; another command's same-named interpreter is not compared."""
    from pathlib import Path
    root = _manifest_root(fake_repo, fake_projects)
    program, resolved = _full_project(fake_projects, home, monkeypatch)
    other = str(Path(resolved).parent.parent / "elsewhere" / Path(resolved).name)
    _relay_row(root, monkeypatch, "stop/prog", f"project=alpha path={resolved} repeat=False")
    assert doctor.check_project_manifest(root)["level"] == doctor.OK          # same path: nothing to say
    _relay_row(root, monkeypatch, "stop/rec", f"project=alpha path={other} repeat=False")   # brain-python, same name
    _relay_row(root, monkeypatch, "stop/prog", f"project=beta path={other} repeat=False")   # another project's row
    assert doctor.check_project_manifest(root)["level"] == doctor.OK
    _relay_row(root, monkeypatch, "stop/prog", f"project=alpha path={other}: exited 1")
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, f"alpha - relay resolved {program} to {other}, doctor to {resolved}")
    assert res["remedy"] == f"make {program} resolve to one path on the agent hook's PATH and the shell's"
    why = f"program {program} not found on the hook's PATH"
    _relay_row(root, monkeypatch, "stop/prog", f"project=alpha path={why}: could not start: {why}")
    res = doctor.check_project_manifest(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, f"alpha - relay could not start {program} ({why}), doctor finds {resolved}")
    assert res["remedy"] == f"put {program} on the agent hook's PATH"


# check_brain_python

def test_brain_python_ok_with_this_interpreter(fake_repo, monkeypatch):
    import platform
    import sys
    monkeypatch.setattr(doctor, "_brain_python", lambda r: (sys.executable, ""))
    res = doctor.check_brain_python(fake_repo())
    assert (res["name"], res["level"], res["detail"]) == (
        "brain python", doctor.OK, f"{sys.executable} ({platform.python_version()}, -S ok)")


def test_brain_python_is_the_venv_else_python3_off_windows(fake_repo, monkeypatch):
    root = fake_repo()
    monkeypatch.setattr(doctor, "_WINDOWS", False)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: f"/usr/bin/{name}")
    assert doctor._brain_python(root) == ("/usr/bin/python3", "fallback: no venv")
    venv = root / "venv" / "bin" / "python"
    venv.parent.mkdir(parents=True)
    venv.write_bytes(b"")
    assert doctor._brain_python(root) == (str(venv), "")
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    venv.unlink()
    res = doctor.check_brain_python(root)
    assert (res["level"], res["detail"], res["remedy"]) == (
        doctor.FAIL, "no venv and no python3 on PATH", "scripts/bootstrap.sh")


def test_brain_python_is_the_venv_else_py_on_windows(fake_repo, monkeypatch):
    """The settings.json Windows arm runs the venv's python.exe when it exists, else `py`
    (SIMP-L3-050)."""
    import subprocess
    root = fake_repo()
    venv = root / "venv" / "Scripts" / "python.exe"
    venv.parent.mkdir(parents=True)
    venv.write_bytes(b"")
    monkeypatch.setattr(doctor, "_WINDOWS", True)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: "C:/Windows/py.exe" if name == "py" else None)
    assert doctor._brain_python(root) == (str(venv), "")
    venv.unlink()
    assert doctor._brain_python(root) == (
        "C:/Windows/py.exe", "fallback: no venv, py as the hooks run it on Windows")
    seen = []

    def run(cmd, **kw):
        seen.append(cmd[:2])
        return subprocess.CompletedProcess(cmd, 0, "3.12.4\n", "")
    monkeypatch.setattr(doctor.subprocess, "run", run)
    res = doctor.check_brain_python(root)
    assert seen == [["C:/Windows/py.exe", "-S"]]
    assert (res["level"], res["detail"]) == (
        doctor.OK, "C:/Windows/py.exe (fallback: no venv, py as the hooks run it on Windows) (3.12.4, -S ok)")
    venv.write_bytes(b"")
    seen.clear()
    res = doctor.check_brain_python(root)
    assert seen == [[str(venv), "-S"]]
    assert (res["level"], res["detail"]) == (doctor.OK, f"{venv} (3.12.4, -S ok)")
    venv.unlink()
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    res = doctor.check_brain_python(root)
    assert (res["level"], res["detail"], res["remedy"]) == (doctor.FAIL, "no py on PATH", "SETUP-WINDOWS.md")


def test_brain_python_fails_below_3_10_or_when_it_does_not_run(fake_repo, monkeypatch):
    import subprocess
    root = fake_repo()
    monkeypatch.setattr(doctor, "_brain_python", lambda r: ("/opt/py", "fallback: no venv"))
    seen = []

    def old(cmd, **kw):
        seen.append(cmd[:2])
        return subprocess.CompletedProcess(cmd, 0, "3.9.6\n", "")
    monkeypatch.setattr(doctor.subprocess, "run", old)
    res = doctor.check_brain_python(root)
    assert seen == [["/opt/py", "-S"]]
    assert (res["level"], res["detail"]) == (
        doctor.FAIL, "/opt/py (fallback: no venv) is Python 3.9.6; the brain needs 3.10 or newer")
    assert res["remedy"] in ("scripts/bootstrap.sh", "SETUP-WINDOWS.md")
    monkeypatch.setattr(doctor.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 1, "", "Traceback\nModuleNotFoundError: No module named 'json'\n"))
    res = doctor.check_brain_python(root)
    assert (res["level"], res["detail"]) == (
        doctor.FAIL, "/opt/py (fallback: no venv) does not run with -S (ModuleNotFoundError: No module named 'json')")


# check_relay_registration

def test_relay_registration_ok_on_the_brains_settings(fake_repo):
    root = fake_repo()
    _brain_copy(root)
    res = doctor.check_relay_registration(root)
    assert (res["name"], res["level"], res["detail"]) == (
        "relay", doctor.OK, "registered on 6 events; ticket gate and evidence capture on ^mcp__")


def test_relay_registration_names_every_missing_item(fake_repo):
    import json
    root = fake_repo()
    _brain_copy(root)
    path = root / ".claude" / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["hooks"]["SubagentStop"]
    data["hooks"]["Stop"] = [e for e in data["hooks"]["Stop"]
                             if "project_relay" not in json.dumps(e)]
    data["hooks"]["PreToolUse"] = [e for e in data["hooks"]["PreToolUse"] if e.get("matcher") != "^mcp__"]
    for entry in data["hooks"]["PostToolUse"]:
        if entry.get("matcher") == "^mcp__":
            entry["matcher"] = "mcp"                      # the wrong matcher does not count
    path.write_text(json.dumps(data), encoding="utf-8")
    res = doctor.check_relay_registration(root)
    assert (res["level"], res["detail"]) == (
        doctor.FAIL, "not registered: project_relay/claude_code.py on Stop, project_relay/claude_code.py on "
                     "SubagentStop, tickets/pretooluse_gate.py on PreToolUse ^mcp__, evidence_capture.py on "
                     "PostToolUse ^mcp__")
    assert res["remedy"] == "restore .claude/settings.json from git"


def test_relay_registration_fails_on_a_missing_or_broken_file(fake_repo):
    root = fake_repo()
    assert doctor.check_relay_registration(root)["level"] == doctor.FAIL
    (root / ".claude").mkdir()
    (root / ".claude" / "settings.json").write_text("{nope", encoding="utf-8")
    res = doctor.check_relay_registration(root)
    assert res["level"] == doctor.FAIL and "unparseable" in res["detail"]


# check_generated_ignored

def test_generated_paths_ignored_by_the_brains_gitignore(fake_repo):
    root = _brain_repo(fake_repo)
    _brain_copy(root)
    res = doctor.check_generated_ignored(root)
    assert (res["name"], res["level"], res["detail"]) == (
        "generated paths ignored", doctor.OK, "11 generated path patterns ignored by .gitignore")


def test_generated_paths_not_ignored_fail(fake_repo):
    root = _brain_repo(fake_repo)
    _brain_copy(root)
    gitignore = root / ".gitignore"
    lines = gitignore.read_text(encoding="utf-8").splitlines()
    gitignore.write_text("\n".join(line for line in lines if line not in (".mcp.json", ".claude/agents/*--*.md")) + "\n",
                         encoding="utf-8")
    res = doctor.check_generated_ignored(root)
    assert (res["level"], res["detail"]) == (doctor.FAIL, "not ignored: .claude/agents/demo--role.md, .mcp.json")
    assert res["remedy"] == "restore .gitignore from git"


def _without(root, *patterns):
    """Drop `patterns` from root's .gitignore."""
    gitignore = root / ".gitignore"
    lines = gitignore.read_text(encoding="utf-8").splitlines()
    gitignore.write_text("\n".join(line for line in lines if line not in patterns) + "\n", encoding="utf-8")


def test_generated_paths_also_in_the_exclude_block_are_ok(fake_repo):
    """R4: piece 1's per-clone block beside an intact .gitignore: .gitignore decides."""
    from project_relay import generator
    root = _brain_repo(fake_repo)
    _brain_copy(root)
    (root / ".git" / "info" / "exclude").write_text(
        "\n".join([generator.EXCLUDE_BEGIN, *generator.EXCLUDE_PATTERNS, generator.EXCLUDE_END]) + "\n",
        encoding="utf-8")
    res = doctor.check_generated_ignored(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "11 generated path patterns ignored by .gitignore")


def test_generated_paths_ignored_only_by_the_exclude_block_warn(fake_repo):
    """R4: the per-clone block hides a broken tracked rule unless the check asks
    git where each match comes from."""
    from project_relay import generator
    root = _brain_repo(fake_repo)
    _brain_copy(root)
    _without(root, ".mcp.json", ".claude/agents/*--*.md")
    (root / ".git" / "info" / "exclude").write_text(
        "\n".join([generator.EXCLUDE_BEGIN, *generator.EXCLUDE_PATTERNS, generator.EXCLUDE_END]) + "\n",
        encoding="utf-8")
    res = doctor.check_generated_ignored(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, "not ignored by .gitignore: "
                     ".claude/agents/demo--role.md only by .git/info/exclude:4 (.claude/agents/*--*.md); "
                     ".mcp.json only by .git/info/exclude:3 (.mcp.json)")
    assert res["remedy"] == ".gitignore must carry every generated pattern: restore .gitignore from git"


def test_generated_paths_ignored_only_by_a_global_excludes_file_warn(fake_repo, tmp_path):
    """An absolute source path (a drive colon on Windows) is named whole."""
    from pathlib import Path
    root = _brain_repo(fake_repo)
    _brain_copy(root)
    _without(root, ".claude/settings.local.json")
    excludes = tmp_path / "global ignore"
    excludes.write_text("# mine\n.claude/settings.local.json\n", encoding="utf-8")
    _git(root, "config", "core.excludesFile", str(excludes))
    res = doctor.check_generated_ignored(root)
    assert res["level"] == doctor.WARN
    source = res["detail"].split(" only by ", 1)[1].rsplit(":2 (", 1)[0]
    assert res["detail"].startswith("not ignored by .gitignore: .claude/settings.local.json only by ")
    assert res["detail"].endswith(":2 (.claude/settings.local.json)")
    assert Path(source) == excludes


def test_generated_path_unignored_by_a_negation_fails(fake_repo):
    root = _brain_repo(fake_repo)
    _brain_copy(root)
    with open(root / ".gitignore", "a", encoding="utf-8") as f:
        f.write("!.mcp.json\n")
    (root / ".git" / "info" / "exclude").write_text(".mcp.json\n", encoding="utf-8")
    res = doctor.check_generated_ignored(root)
    assert (res["level"], res["detail"]) == (doctor.FAIL, "not ignored: .mcp.json")


def test_generated_paths_outside_git_warns(fake_repo):
    res = doctor.check_generated_ignored(fake_repo())
    assert res["level"] == doctor.WARN and res["detail"].startswith("cannot run git check-ignore")


# check_changeover

def test_changeover_no_projects(fake_repo):
    root = fake_repo(projects_yaml=True)
    res = doctor.check_changeover(root)
    assert (res["name"], res["level"], res["detail"]) == ("changeover", doctor.OK, "no registered projects")


def test_changeover_counts_manifests_branches_and_refusals(fake_repo, tmp_path):
    root = _brain_repo(fake_repo)
    res = doctor.check_changeover(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "2 project(s): 0 with a manifest, 0 in branch mode, 2 with no manifest, no branch")
    _git(root, "branch", "bad-branch")                     # only systems.md-free history: not refused
    _git(root, "checkout", "-q", "-b", "alpha-branch")     # carries brain code: refused
    (root / "src").mkdir()
    (root / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
    _git(root, "add", "src/x.py")
    _git(root, "commit", "-q", "-m", "brain code")
    _git(root, "checkout", "-q", "develop")
    res = doctor.check_changeover(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "2 project(s): 0 with a manifest, 2 in branch mode (alpha, bad+name); "
                   "project use would refuse 1: alpha")
    proj = tmp_path / "with_manifest"
    proj.mkdir()
    (proj / "simplex.yaml").write_text("version: 1\n", encoding="utf-8")
    yaml = root / "projects.yaml"
    yaml.write_text(yaml.read_text(encoding="utf-8").replace("path: /nowhere\n    ticket_prefix: ALPH",
                                                             f"path: {proj}\n    ticket_prefix: ALPH"),
                    encoding="utf-8")
    res = doctor.check_changeover(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "2 project(s): 1 with a manifest, 1 in branch mode (bad+name)")


def test_changeover_counts_a_failing_project_as_unknown(fake_repo, monkeypatch):
    from project_relay import changeover
    root = _brain_repo(fake_repo)
    _git(root, "branch", "alpha-branch")

    def boom(project, repo=None):
        raise RuntimeError("kaput")
    monkeypatch.setattr(changeover, "refusal", boom)
    res = doctor.check_changeover(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "2 project(s): 0 with a manifest, 0 in branch mode, 1 with no manifest, no branch, "
                   "1 unknown (alpha)")


# check_machine_content

def test_machine_content_none(fake_repo, home):
    res = doctor.check_machine_content(fake_repo())
    assert (res["name"], res["level"], res["detail"]) == ("machine-level content", doctor.OK, "none outside requires:")


def _machine_items(root, home):
    import json
    for skill in ("kit", "solo", ".hidden"):
        (home / ".claude" / "skills" / skill).mkdir(parents=True)
        (home / ".claude" / "skills" / skill / "SKILL.md").write_text("x\n", encoding="utf-8")
    (home / ".claude" / "agents").mkdir()
    (home / ".claude" / "agents" / "helper.md").write_text("x\n", encoding="utf-8")
    (home / ".claude.json").write_text(json.dumps({"projects": {
        str(root): {"mcpServers": {"cad": {"command": "x"}}},
        "/somewhere/else": {"mcpServers": {"other": {}}}}}), encoding="utf-8")


def test_machine_content_branch_mode_lists_what_to_decide(fake_repo, fake_projects, home):
    root = _manifest_root(fake_repo, fake_projects, setting=None)
    _machine_items(root, home)
    res = doctor.check_machine_content(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "4 item(s) to decide at migration (plan step C13): skills kit, solo; agents helper; "
                   "MCP servers cad")
    (fake_projects["proj_dir"] / "simplex.yaml").write_text("version: 1\nrequires:\n  skills: [kit]\n",
                                                           encoding="utf-8")
    res = doctor.check_machine_content(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "3 item(s) to decide at migration (plan step C13): skills solo; agents helper; MCP servers cad")


def test_machine_content_warns_while_a_setting_is_active(fake_repo, fake_projects, home):
    root = _manifest_root(fake_repo, fake_projects, manifest="version: 1\nrequires:\n  skills: [kit, solo]\n")
    _machine_items(root, home)
    res = doctor.check_machine_content(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, "2 item(s) outside any manifest: agents helper; "
                                                          "MCP servers cad")
    assert res["remedy"] == ("move each into a project's manifest (procedures, roles, mcp_servers) "
                             "or name it under requires:")
    (home / ".claude" / "agents" / "helper.md").unlink()
    (home / ".claude.json").unlink()
    res = doctor.check_machine_content(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "none outside requires: (2 expected)")


def test_machine_content_warns_on_an_unreadable_claude_json(fake_repo, home):
    (home / ".claude.json").write_text("{nope", encoding="utf-8")
    res = doctor.check_machine_content(fake_repo())
    assert res["level"] == doctor.WARN and res["detail"].startswith("cannot read ~/.claude.json (JSONDecodeError")


def test_machine_content_counts_only_folders_holding_skill_md(fake_repo, home):
    """SIMP-D2-184: ~/.claude/skills/synced is Claude's account-wide sync (bucket
    files, uuid folders with skills one level down), not a skill; nor is any
    folder without its own SKILL.md."""
    skills = home / ".claude" / "skills"
    (skills / "synced" / "0f1e-uuid" / "some-skill").mkdir(parents=True)
    (skills / "synced" / ".bucket-x").write_text("x\n", encoding="utf-8")
    (skills / "synced" / "0f1e-uuid" / "some-skill" / "SKILL.md").write_text("x\n", encoding="utf-8")
    (skills / "empty").mkdir()
    res = doctor.check_machine_content(fake_repo())
    assert (res["level"], res["detail"]) == (doctor.OK, "none outside requires:")
    (skills / "real").mkdir()
    (skills / "real" / "SKILL.md").write_text("x\n", encoding="utf-8")
    res = doctor.check_machine_content(fake_repo())
    assert (res["level"], res["detail"]) == (doctor.OK, "1 item(s) to decide at migration (plan step C13): skills real")


# ── SIMP-L3-050: statusline and memory tree readiness (plan step C14) ─────────

# check_statusline

STATUSLINE = "#!/bin/bash\necho line one\necho line two\n"


def _statusline(root, home, repo=None, live=None):
    """Write the repo copy and the live copy as bytes (None leaves one out)."""
    if repo is not None:
        (root / "scripts").mkdir(exist_ok=True)
        (root / "scripts" / "statusline.sh").write_bytes(repo.encode("utf-8"))
    if live is not None:
        (home / ".claude").mkdir(exist_ok=True)
        (home / ".claude" / "statusline.sh").write_bytes(live.encode("utf-8"))


def test_statusline_not_installed_is_ok(fake_repo, home):
    root = fake_repo()
    _statusline(root, home, repo=STATUSLINE)
    res = doctor.check_statusline(root)
    assert (res["name"], res["level"], res["detail"]) == (
        "statusline", doctor.OK, 'not installed (optional; SETUP.md "Statusline")')


def test_statusline_equal_copies_are_ok(fake_repo, home):
    root = fake_repo()
    _statusline(root, home, repo=STATUSLINE, live=STATUSLINE)
    res = doctor.check_statusline(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "~/.claude/statusline.sh matches scripts/statusline.sh")


@pytest.mark.parametrize("crlf_side", ["repo", "live"])
def test_statusline_equal_after_crlf_is_ok(fake_repo, home, crlf_side):
    """A Windows checkout may give the repo copy CRLF line endings."""
    root = fake_repo()
    crlf = STATUSLINE.replace("\n", "\r\n")
    _statusline(root, home, repo=crlf if crlf_side == "repo" else STATUSLINE,
                live=crlf if crlf_side == "live" else STATUSLINE)
    res = doctor.check_statusline(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "~/.claude/statusline.sh matches scripts/statusline.sh")


def test_statusline_different_copies_warn_with_both_directions(fake_repo, home):
    root = fake_repo()
    _statusline(root, home, repo=STATUSLINE, live=STATUSLINE.replace("two", "2"))
    res = doctor.check_statusline(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, "~/.claude/statusline.sh differs from scripts/statusline.sh")
    assert res["remedy"] == ("copy the one you want over the other: cp scripts/statusline.sh "
                             "~/.claude/statusline.sh (an edit made in the live copy goes the other way "
                             "and is committed)")


def test_statusline_without_the_repo_copy_is_ok(fake_repo, home):
    root = fake_repo()
    _statusline(root, home, live=STATUSLINE)
    res = doctor.check_statusline(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "scripts/statusline.sh not on this branch: nothing to compare")


def test_statusline_unreadable_copy_warns_and_never_fails(fake_repo, home, monkeypatch):
    root = fake_repo()
    _statusline(root, home, repo=STATUSLINE, live=STATUSLINE)

    def refuse(self):
        raise PermissionError("denied")
    monkeypatch.setattr(Path, "read_bytes", refuse)
    res = doctor.check_statusline(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, "cannot read the statusline copies (PermissionError: denied)")


def test_agy_statusline_states(fake_repo, home):
    root = fake_repo()
    assert doctor.check_agy_statusline(root)["level"] == doctor.OK

    live = home / ".gemini" / "antigravity-cli" / "statusline.sh"
    live.parent.mkdir(parents=True, exist_ok=True)
    live.write_bytes(b"#!/bin/sh\necho agy\n")
    assert doctor.check_agy_statusline(root)["level"] == doctor.OK

    repo = root / "scripts" / "agy_statusline.sh"
    repo.parent.mkdir(parents=True, exist_ok=True)
    repo.write_bytes(b"#!/bin/sh\r\necho agy\r\n")  # CRLF normalized to LF
    ok = doctor.check_agy_statusline(root)
    assert ok["level"] == doctor.OK and "matches" in ok["detail"]

    live.write_bytes(b"#!/bin/sh\necho drifted\n")
    warn = doctor.check_agy_statusline(root)
    assert warn["level"] == doctor.WARN and "differs" in warn["detail"]
    assert "agy_statusline.sh" in warn["remedy"]


def test_agy_hooks_states(fake_repo):
    import json
    root = fake_repo()
    # Missing on bare repo -> OK
    bare = doctor.check_agy_hooks(root)
    assert bare["level"] == doctor.OK

    # Adapter exists without .agents/hooks.json -> WARN
    adapter = root / "src" / "utils" / "agent_skills" / "antigravity_hooks.py"
    adapter.parent.mkdir(parents=True, exist_ok=True)
    adapter.write_text("# adapter\n", encoding="utf-8")
    missing_cfg = doctor.check_agy_hooks(root)
    assert missing_cfg["level"] == doctor.WARN and ".agents/hooks.json" in missing_cfg["detail"]

    # Invalid JSON -> FAIL
    hooks_file = root / ".agents" / "hooks.json"
    hooks_file.parent.mkdir(parents=True, exist_ok=True)
    hooks_file.write_text("{not valid json", encoding="utf-8")
    bad_json = doctor.check_agy_hooks(root)
    assert bad_json["level"] == doctor.FAIL

    # Missing event -> FAIL
    hooks_file.write_text(json.dumps({
        "simplex-mind": {
            "SessionStart": [{"type": "command", "command": "antigravity_hooks.py SessionStart"}],
        }
    }), encoding="utf-8")
    missing_ev = doctor.check_agy_hooks(root)
    assert missing_ev["level"] == doctor.FAIL and "PreInvocation" in missing_ev["detail"]

    # Valid -> OK
    hooks_file.write_text(json.dumps({
        "simplex-mind": {
            "SessionStart": [{"type": "command", "command": "antigravity_hooks.py SessionStart"}],
            "PreInvocation": [{"type": "command", "command": "antigravity_hooks.py PreInvocation"}],
            "PreToolUse": [{"matcher": "read_file", "hooks": [{"type": "command", "command": "antigravity_hooks.py PreToolUse"}]}],
            "PostToolUse": [{"matcher": "read_file", "hooks": [{"type": "command", "command": "antigravity_hooks.py PostToolUse"}]}],
            "Stop": [{"type": "command", "command": "antigravity_hooks.py Stop"}],
        }
    }), encoding="utf-8")
    ok = doctor.check_agy_hooks(root)
    assert ok["level"] == doctor.OK and "antigravity_hooks.py" in ok["detail"]


def test_agy_config_states(fake_repo):
    import json
    root = fake_repo()

    # Absent on bare repo -> OK
    bare = doctor.check_agy_config(root)
    assert bare["level"] == doctor.OK and "not on this branch" in bare["detail"]

    # Trigger active check by creating .agents/ (no skills.json) -> WARN
    (root / ".agents").mkdir(parents=True, exist_ok=True)
    missing_skills = doctor.check_agy_config(root)
    assert missing_skills["level"] == doctor.WARN and ".agents/skills.json missing" in missing_skills["detail"]

    # Invalid JSON -> FAIL
    skills_file = root / ".agents" / "skills.json"
    skills_file.write_text("{not valid json", encoding="utf-8")
    bad_json = doctor.check_agy_config(root)
    assert bad_json["level"] == doctor.FAIL

    # Missing .claude/skills entry -> FAIL
    skills_file.write_text(json.dumps({"entries": [{"path": ".other/skills"}]}), encoding="utf-8")
    missing_entry = doctor.check_agy_config(root)
    assert missing_entry["level"] == doctor.FAIL and ".claude/skills" in missing_entry["detail"]

    # Valid skills.json + small AGENTS.md without overflow -> OK
    skills_file.write_text(json.dumps({"entries": [{"path": ".claude/skills"}]}), encoding="utf-8")
    (root / "AGENTS.md").write_text("# small\n", encoding="utf-8")
    small_ok = doctor.check_agy_config(root)
    assert small_ok["level"] == doctor.OK and "no overflow needed" in small_ok["detail"]

    # Large AGENTS.md (> 24,000 bytes) without overflow file -> WARN
    (root / "AGENTS.md").write_text("x" * 24_001, encoding="utf-8")
    missing_overflow = doctor.check_agy_config(root)
    assert missing_overflow["level"] == doctor.WARN and "agents-overflow*.md is missing" in missing_overflow["detail"]

    # Empty overflow file -> FAIL
    rules_dir = root / ".agents" / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    overflow = rules_dir / "agents-overflow.md"
    overflow.write_text("", encoding="utf-8")
    empty_overflow = doctor.check_agy_config(root)
    assert empty_overflow["level"] == doctor.FAIL and "empty" in empty_overflow["detail"]

    # Oversized (> 24,000 bytes) overflow file -> FAIL
    overflow.write_text("y" * 24_001, encoding="utf-8")
    big_overflow = doctor.check_agy_config(root)
    assert big_overflow["level"] == doctor.FAIL and "24001 bytes" in big_overflow["detail"]

    # Valid skills.json + valid overflow chunk -> OK
    overflow.write_text("# overflow chunk\n", encoding="utf-8")
    valid_ok = doctor.check_agy_config(root)
    assert valid_ok["level"] == doctor.OK and "1 overflow rule chunk(s)" in valid_ok["detail"]


# check_memory_tree (tree_status: memory_tree.py)

def _memory_db(root, version, memories=0, nodes=(), links=(), scopes=None):
    """A memory.db under root at schema `version` (5: no tree tables, 6: with
    them), `memories` active entries plus one inactive, `nodes` paths
    (a path without '/' is a scope root) and `links` (entry id, path).
    `scopes` (one per memory) adds a scope column; without it there is none."""
    import sqlite3
    from memory import memory_db
    db = root / "database" / "memory" / "memory.db"
    con = sqlite3.connect(db)
    try:
        con.execute("CREATE TABLE memory_entries (id INTEGER PRIMARY KEY, content TEXT, "
                    "is_active INTEGER DEFAULT 1" + (", scope TEXT" if scopes else "") + ")")
        for i in range(memories):
            if scopes:
                con.execute("INSERT INTO memory_entries (content, scope) VALUES (?, ?)", (f"memory {i}", scopes[i]))
            else:
                con.execute("INSERT INTO memory_entries (content) VALUES (?)", (f"memory {i}",))
        con.execute("INSERT INTO memory_entries (content, is_active) VALUES ('retired', 0)")
        if version >= 6:
            memory_db._migration_6_memory_tree(con)
            for path in nodes:
                parent = path.rsplit("/", 1)[0] if "/" in path else None
                con.execute("INSERT INTO memory_nodes (path, scope, parent_path, name) VALUES (?, ?, ?, ?)",
                            (path, path.split("/")[0], parent, path))
            for entry_id, path in links:
                con.execute("INSERT INTO memory_node_links (entry_id, node_id, source) "
                            "SELECT ?, id, 'manual' FROM memory_nodes WHERE path = ?", (entry_id, path))
        con.commit()
    finally:
        con.close()
    return db


def _tables(db):
    import sqlite3
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        return sorted(r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'"))
    finally:
        con.close()


def test_tree_status_without_the_tree_tables_is_not_built_and_adds_none(fake_repo):
    from memory import memory_tree
    db = _memory_db(fake_repo(), 5, memories=3)
    before = _tables(db)
    assert memory_tree.tree_status(db) == {"success": True, "exists": True, "tables": False,
                                           "active": 3, "nodes": 0, "placed": 0, "unsorted": 0,
                                           "unplaced_scopes": {}, "built": False}
    assert _tables(db) == before == ["memory_entries"]


def test_tree_status_with_roots_only_is_not_built(fake_repo):
    from memory import memory_tree
    db = _memory_db(fake_repo(), 6, memories=2, nodes=("global", "alpha"), links=((1, "global"),))
    status = memory_tree.tree_status(db)
    assert (status["tables"], status["active"], status["nodes"], status["built"]) == (True, 2, 0, False)


def test_tree_status_of_a_loaded_tree_counts_nodes_and_placed(fake_repo):
    from memory import memory_tree
    db = _memory_db(fake_repo(), 6, memories=4, nodes=("global", "global/tools", "global/tools/clamps"),
                    links=((1, "global/tools"), (1, "global/tools/clamps"), (2, "global/tools/clamps"),
                           (5, "global/tools")))                       # entry 5 is the inactive one
    assert memory_tree.tree_status(db) == {"success": True, "exists": True, "tables": True,
                                           "active": 4, "nodes": 2, "placed": 2, "unsorted": 0,
                                           "unplaced_scopes": {"global": 2}, "built": True}


def test_tree_status_counts_the_memories_in_each_scopes_unsorted_node(fake_repo):
    from memory import memory_tree
    db = _memory_db(fake_repo(), 6, memories=5,
                    nodes=("global", "global/unsorted", "global/tools", "global/tools/unsorted",
                           "alpha", "alpha/unsorted"),
                    links=((1, "global/unsorted"), (1, "alpha/unsorted"), (2, "alpha/unsorted"),
                           (3, "global/tools/unsorted"), (4, "global/tools"),
                           (6, "global/unsorted")))           # entry 6 is the inactive one
    status = memory_tree.tree_status(db)
    # a level-2 node named unsorted is an ordinary node; #1 counts once
    assert (status["placed"], status["unsorted"]) == (4, 2)


@pytest.mark.parametrize("version", [5, 6])
def test_tree_status_with_no_memories_is_built(fake_repo, version):
    from memory import memory_tree
    status = memory_tree.tree_status(_memory_db(fake_repo(), version))
    assert (status["active"], status["built"]) == (0, True)


def test_tree_status_on_a_file_with_no_tables_is_built(fake_repo):
    from memory import memory_tree
    root = fake_repo(dbs=["database/memory/memory.db"])        # a hook-created empty file
    status = memory_tree.tree_status(root / "database" / "memory" / "memory.db")
    assert (status["exists"], status["tables"], status["active"], status["built"]) == (True, False, 0, True)


def test_tree_status_never_creates_a_missing_db(fake_repo):
    from memory import memory_tree
    db = fake_repo() / "database" / "memory" / "memory.db"
    assert memory_tree.tree_status(db) == {"success": True, "exists": False, "tables": False,
                                           "active": 0, "nodes": 0, "placed": 0, "unsorted": 0,
                                           "unplaced_scopes": {}, "built": True}
    assert not db.exists()


def test_tree_status_defaults_to_memory_dbs_path(mem_db):
    from memory import memory_tree
    assert not mem_db.DB_PATH.exists()
    assert memory_tree.tree_status()["exists"] is False
    mem_db.add_entry("a fact about clamps")
    assert memory_tree.tree_status()["active"] == 1


def _upkeep(root, at="2026-10-18T04:30:00Z", error=None, build=None):
    """The record every real memory tree upkeep run writes beside memory.db."""
    import json
    state = {"tree_maintain": {"at": at, "summary": "filed 0", "error": error}}
    if build:
        state["build"] = build
    (root / "database" / "memory" / "memory_tree_state.json").write_text(json.dumps(state), encoding="utf-8")


def test_memory_tree_check_unbuilt_is_ok_while_the_build_is_switched_off(fake_repo, monkeypatch):
    from memory import memory_tree
    monkeypatch.setattr(memory_tree, "TREE_BUILD_READY", False)
    root = fake_repo()
    _memory_db(root, 5, memories=3)
    res = doctor.check_memory_tree(root)
    assert (res["name"], res["level"], res["detail"], res["remedy"]) == (
        "memory tree", doctor.OK, "not built yet: the first build is switched off (memory_tree.TREE_BUILD_READY); "
                                  "the weekly memory sweep builds it once it is on", "")


def test_memory_tree_check_unbuilt_warns_once_the_build_is_ready(fake_repo, monkeypatch):
    from memory import memory_tree
    monkeypatch.setattr(memory_tree, "TREE_BUILD_READY", True)
    root = fake_repo()
    _memory_db(root, 6, memories=3, nodes=("global",), links=((1, "global"),))     # roots only
    res = doctor.check_memory_tree(root)
    assert (res["level"], res["detail"], res["remedy"]) == (
        doctor.WARN, "not built yet",
        "the weekly memory sweep builds it; to build now: simplex memory tree maintain")


def test_memory_tree_check_ok_once_built_and_every_memory_placed(fake_repo):
    root = fake_repo()
    _memory_db(root, 6, memories=3, nodes=("global", "global/tools", "global/unsorted"),
               links=((1, "global/tools"), (2, "global/unsorted"), (3, "global/unsorted")))
    res = doctor.check_memory_tree(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "2 node(s), 3 of 3 active memories placed, 2 in unsorted, last upkeep never")
    _upkeep(root)
    res = doctor.check_memory_tree(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "2 node(s), 3 of 3 active memories placed, 2 in unsorted, last upkeep 2026-10-18")


def test_memory_tree_check_warns_when_memories_stay_unplaced(fake_repo):
    root = fake_repo()
    _memory_db(root, 6, memories=3, nodes=("global", "global/tools"), links=((1, "global/tools"),))
    _upkeep(root)
    res = doctor.check_memory_tree(root)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, "1 node(s), 1 of 3 active memories placed, 0 in unsorted, last upkeep 2026-10-18")
    assert res["remedy"] == ("2 unplaced: the weekly memory sweep files them; to file now: "
                             "simplex memory tree maintain")


def test_memory_tree_check_warns_when_the_last_upkeep_failed(fake_repo):
    root = fake_repo()
    _memory_db(root, 6, memories=1, nodes=("global", "global/tools"), links=((1, "global/tools"),))
    _upkeep(root, error="grow: disk full")
    res = doctor.check_memory_tree(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == "1 node(s), 1 of 1 active memories placed, 0 in unsorted, last upkeep 2026-10-18"
    assert res["remedy"] == ("the last upkeep failed (grow: disk full): see logs/memory_sweep.log, then "
                             "simplex memory tree maintain")


def test_memory_tree_check_names_unregistered_scopes_without_warning(fake_repo):
    """SIMP-D1-147: a memory of a project projects.yaml no longer registers
    cannot be filed; doctor names the scope and stays OK. A registered
    project's unplaced memory still warns."""
    root = fake_repo()
    (root / "projects.yaml").write_text("machine: T9\nprojects:\n  alpha:\n    path: /tmp/alpha\n",
                                        encoding="utf-8")
    _memory_db(root, 6, memories=4, nodes=("global", "global/tools"), links=((1, "global/tools"),),
               scopes=["global", "beta", "beta", "gamma"])
    _upkeep(root)
    res = doctor.check_memory_tree(root)
    assert (res["level"], res["detail"], res["remedy"]) == (
        doctor.OK, "1 node(s), 1 of 4 active memories placed, 0 in unsorted, last upkeep 2026-10-18; "
                   "3 in unregistered scope(s) beta, gamma (not in projects.yaml): not filed", "")
    import sqlite3
    con = sqlite3.connect(root / "database" / "memory" / "memory.db")
    con.execute("INSERT INTO memory_entries (content, scope) VALUES ('an alpha memory', 'alpha')")
    con.commit()
    con.close()
    res = doctor.check_memory_tree(root)
    assert res["level"] == doctor.WARN
    assert res["detail"].endswith("3 in unregistered scope(s) beta, gamma (not in projects.yaml): not filed")
    assert res["remedy"].startswith("1 unplaced: ")


def test_memory_tree_check_knows_the_you_and_simplex_mind_scopes(fake_repo):
    """SIMP-D1-180: unplaced memories of 'you' and 'simplex_mind' are filable (the upkeep files them),
    so they warn instead of being named as unregistered scopes."""
    root = fake_repo()
    (root / "projects.yaml").write_text("machine: T9\nprojects:\n  alpha:\n    path: /tmp/alpha\n",
                                        encoding="utf-8")
    _memory_db(root, 6, memories=4, nodes=("simplex_mind", "simplex_mind/tools"),
               links=((1, "simplex_mind/tools"),), scopes=["simplex_mind", "you", "simplex_mind", "beta"])
    _upkeep(root)
    res = doctor.check_memory_tree(root)
    assert res["level"] == doctor.WARN
    assert res["detail"].endswith("1 in unregistered scope(s) beta (not in projects.yaml): not filed")
    assert res["remedy"].startswith("2 unplaced: ")


def test_memory_tree_check_warns_while_the_first_build_is_incomplete(fake_repo):
    """Fix round 1: a first build cut short leaves nodes; doctor warns until an
    upkeep finishes it from the recorded draft, not 'built' with an OK."""
    root = fake_repo()
    _memory_db(root, 6, memories=2, nodes=("global", "global/tools"), links=((1, "global/tools"), (2, "global/tools")))
    _upkeep(root, error="build: OperationalError: database is locked",
            build={"draft": "/x/memory_tree_draft-1.yaml", "status": "in_progress"})
    res = doctor.check_memory_tree(root)
    assert (res["level"], res["detail"], res["remedy"]) == (
        doctor.WARN, "first build incomplete (1 node(s) so far, draft /x/memory_tree_draft-1.yaml): "
                     "build: OperationalError: database is locked",
        "the weekly memory sweep finishes it from that draft; to finish now: simplex memory tree maintain")
    _upkeep(root, build={"draft": "/x/memory_tree_draft-1.yaml", "status": "complete"})
    assert doctor.check_memory_tree(root)["level"] == doctor.OK


def test_memory_tree_check_reads_an_unreadable_tree_state_as_no_upkeep(fake_repo):
    root = fake_repo()
    _memory_db(root, 6, memories=1, nodes=("global", "global/tools"), links=((1, "global/tools"),))
    (root / "database" / "memory" / "memory_tree_state.json").write_text("{not json", encoding="utf-8")
    res = doctor.check_memory_tree(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "1 node(s), 1 of 1 active memories placed, 0 in unsorted, last upkeep never")


def test_memory_tree_check_ok_with_no_memories_or_no_db(fake_repo):
    root = fake_repo()
    db = root / "database" / "memory" / "memory.db"
    res = doctor.check_memory_tree(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "no memory.db yet")
    assert not db.exists()
    _memory_db(root, 6)
    res = doctor.check_memory_tree(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK, "no memories yet (each new memory is filed when it is written)")


def test_memory_tree_check_warns_on_an_unreadable_db(fake_repo):
    root = fake_repo()
    (root / "database" / "memory" / "memory.db").write_bytes(b"not a database at all, just text" * 4)
    res = doctor.check_memory_tree(root)
    assert res["level"] == doctor.WARN and res["detail"].startswith("unreadable (")


def test_fresh_clone_gets_no_new_warning(fake_repo, home):
    """SIMP-L3-050: no live statusline and no memories - both checks OK, so a
    new machine's doctor warning list is unchanged (piece 2 and 3 rely on it)."""
    import shutil
    from conftest import REPO_ROOT
    root = fake_repo(dbs=["database/memory/memory.db"])
    (root / "scripts").mkdir()
    shutil.copy(REPO_ROOT / "scripts" / "statusline.sh", root / "scripts" / "statusline.sh")
    results = {r["name"]: r for r in doctor.run_checks(root)}
    assert [(n, results[n]["level"]) for n in ("statusline", "memory tree")] == [
        ("statusline", doctor.OK), ("memory tree", doctor.OK)]


# ── SIMP-D2-191: project repos with unpushed commits (plan step C13b Part C) ──

def _commit(repo, label):
    (repo / f"{label}.txt").write_text(label + "\n", encoding="utf-8")
    _git(repo, "add", f"{label}.txt")
    _git(repo, "commit", "-q", "-m", label)


def _project_repo(tmp_path, name, remote=True, upstream=True):
    """A project repo on `main` with one commit; with remote, a bare repo cloned
    from it is its origin (fetched, so origin/main exists: no push needed)."""
    repo = tmp_path / "projects" / name
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    _commit(repo, "base")
    _git(repo, "branch", "-M", "main")
    if remote:
        bare = tmp_path / "remotes" / f"{name}.git"
        bare.parent.mkdir(exist_ok=True)
        _git(tmp_path, "clone", "-q", "--bare", str(repo), str(bare))
        _git(repo, "remote", "add", "origin", str(bare))
        _git(repo, "fetch", "-q", "origin")
        if upstream:
            _git(repo, "branch", "-q", "-u", "origin/main")
    return repo


def _register_projects(root, entries):
    """entries: (name, path, ref-file text or None)."""
    lines = ["machine: T9", "projects:"]
    for name, path, ref in entries:
        lines += [f"  {name}:", f"    path: {Path(path).as_posix()}", f"    ticket_prefix: {name[:4].upper()}"]
        if ref is not None:
            lines.append("    ref_file: CLAUDE.md.ref")
            (Path(path) / "CLAUDE.md.ref").write_text(f"## Git\n{ref}\n", encoding="utf-8")
    (root / "projects.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_project_repos_ok_when_nothing_is_ahead(fake_repo, tmp_path):
    root = fake_repo()
    _register_projects(root, [("alpha", _project_repo(tmp_path, "alpha"), "- Pushing: the user's")])
    res = doctor.check_project_repos(root)
    assert (res["name"], res["level"], res["detail"]) == (
        "project repos", doctor.OK, "1 project repo(s) with a remote: nothing unpushed")


def test_project_repos_warns_on_commits_ahead_of_the_upstream(fake_repo, tmp_path):
    root = fake_repo()
    repo = _project_repo(tmp_path, "alpha")
    _commit(repo, "one")
    _commit(repo, "two")
    _register_projects(root, [("alpha", repo, None)])
    res = doctor.check_project_repos(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == "1 of 1 project repo(s) with a remote: alpha main 2 unpushed"
    assert res["remedy"] == ("push per each ref file's Pushing line (git -C <path> push origin <branch>); "
                             "a clone behind its origin is not shown (no fetch)")


def test_project_repos_counts_commits_on_no_remote_when_there_is_no_upstream(fake_repo, tmp_path):
    root = fake_repo()
    repo = _project_repo(tmp_path, "alpha")
    _git(repo, "checkout", "-q", "-b", "feature")
    for label in ("a", "b", "c"):
        _commit(repo, label)
    _register_projects(root, [("alpha", repo, None)])
    res = doctor.check_project_repos(root)
    # 3, not 4: the base commit is on origin (git rev-list --count HEAD --not --remotes)
    assert (res["level"], res["detail"]) == (
        doctor.WARN, "1 of 1 project repo(s) with a remote: alpha feature (no upstream) 3 unpushed")


def test_project_repos_leaves_out_no_remote_never_detached_missing_and_the_brain(fake_repo, tmp_path):
    root = fake_repo()
    lonely = _project_repo(tmp_path, "lonely", remote=False)
    _commit(lonely, "x")
    never = _project_repo(tmp_path, "never")
    _commit(never, "x")
    detached = _project_repo(tmp_path, "detached")
    _commit(detached, "x")
    _git(detached, "checkout", "-q", "--detach")
    brain_named = _project_repo(tmp_path, "brainnamed")
    _commit(brain_named, "x")
    ok = _project_repo(tmp_path, "ok")
    _register_projects(root, [("lonely", lonely, None), ("never", never, "- Pushing: Never (no remote here)"),
                              ("detached", detached, None), ("simplex_mind", brain_named, None),
                              ("gone", tmp_path / "nowhere", None), ("ok", ok, None)])
    res = doctor.check_project_repos(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "1 project repo(s) with a remote: nothing unpushed")


def test_project_repos_leaves_out_an_entry_that_is_the_brain_folder(fake_repo, tmp_path):
    root = fake_repo()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    _commit(root, "base")
    _git(root, "remote", "add", "origin", str(tmp_path / "nowhere.git"))   # no upstream: every commit counts
    _register_projects(root, [("brain-alias", root, None)])
    res = doctor.check_project_repos(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "0 project repo(s) with a remote: nothing unpushed")


@pytest.mark.parametrize("platform,fix", [
    ("win32", "run scripts/bootstrap.sh in Git Bash — until venv/ exists the hooks fall back to py"),
    ("darwin", "run scripts/bootstrap.sh — until venv/ exists the hooks fall back to system python3"),
])
def test_venv_missing_points_at_the_installer_on_every_os(fake_repo, monkeypatch, platform, fix):
    """SIMP-L3-050: bootstrap.sh is the installer on Windows too; the hand-built venv
    steps the Windows remedy named are gone from SETUP-WINDOWS.md."""
    monkeypatch.setattr(doctor.sys, "platform", platform)
    res = doctor.check_venv(fake_repo())
    assert (res["level"], res["detail"], res["remedy"]) == (doctor.WARN, "no venv directory", fix)


def test_venv_drift_names_the_one_command_that_installs_both_requirement_files(fake_repo, monkeypatch):
    """SIMP-L3-010: a venv without ruff passed with `pip install -r requirements.txt` as the remedy."""
    from memory import session_digest
    root = fake_repo()
    (root / "venv").mkdir()
    fix = session_digest.venv_install_command()
    issues = [f"DEP MISSING in venv: pytest-xdist (requirements-dev.txt); run {fix}",
              f"DEP MISSING in venv: ruff (requirements-dev.txt); run {fix}",
              "DEP DRIFT: pyyaml installed 6.0.1, requirements.txt pins 6.0.3"]
    monkeypatch.setattr(session_digest, "_check_venv_drift", lambda: issues)
    res = doctor.check_venv(root)
    assert (res["level"], res["detail"], res["remedy"]) == (
        doctor.WARN,
        "DEP MISSING in venv: pytest-xdist (requirements-dev.txt); DEP MISSING in venv: ruff "
        "(requirements-dev.txt); DEP DRIFT: pyyaml installed 6.0.1, requirements.txt pins 6.0.3",
        fix)                                                   # the command once, as the remedy
    assert res["remedy"].endswith("-m pip install -r requirements.txt -r requirements-dev.txt -e .")


def test_venv_ok_names_both_requirement_files(fake_repo, monkeypatch):
    from memory import session_digest
    root = fake_repo()
    (root / "venv").mkdir()
    monkeypatch.setattr(session_digest, "_check_venv_drift", lambda: [])
    res = doctor.check_venv(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "deps match requirements.txt and requirements-dev.txt")


# SIMP-D2-207: run_checks(skip=...) and the doctor_stop.py registration

def test_run_checks_leaves_out_the_skipped_checks_and_runs_all_by_default(monkeypatch, tmp_path):
    def check_a(root):
        return doctor._result("a", doctor.OK, "")

    def check_b(root):
        return doctor._result("b", doctor.WARN, "")
    monkeypatch.setattr(doctor, "CHECKS", [check_a, check_b])
    assert [r["name"] for r in doctor.run_checks(tmp_path)] == ["a", "b"]
    assert [r["name"] for r in doctor.run_checks(tmp_path, skip=(check_b,))] == ["a"]
    assert doctor.CHECKS == [check_a, check_b]                      # not mutated


def test_check_hooks_fails_naming_doctor_stop_when_it_is_not_registered(tmp_path):
    import json
    from conftest import REPO_ROOT
    root = tmp_path / "brainroot"
    (root / ".claude").mkdir(parents=True)
    data = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert doctor.check_hooks(REPO_ROOT)["level"] == doctor.OK
    data["hooks"]["Stop"] = [e for e in data["hooks"]["Stop"] if "doctor_stop.py" not in json.dumps(e)]
    (root / ".claude" / "settings.json").write_text(json.dumps(data), encoding="utf-8")
    res = doctor.check_hooks(root)
    assert res["level"] == doctor.FAIL and res["detail"] == "not registered: doctor_stop.py"


# ── SIMP-D2-211: does Claude Code hand the SessionStart hook its CLAUDE_PID ──

UUID_A = "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"
UUID_B = "11111111-2222-3333-4444-555555555555"


def _start_rows(root, monkeypatch, rows):
    """SessionStart trace rows (session id, reason) in <root>/database/hooks.db, oldest first."""
    from memory import hook_state
    monkeypatch.setattr(hook_state, "DB_PATH", root / "database" / "hooks.db")
    for sid, reason in rows:
        hook_state.log_event("session_digest", sid, "session_start", "recorded", reason=reason)


def test_tab_project_check_runs_beside_hook_events():
    names = [c.__name__ for c in doctor.CHECKS]
    assert names[names.index("check_hook_events") + 1] == "check_tab_project"


def test_tab_project_with_no_hooks_db_or_no_clear_is_ok(fake_repo, monkeypatch):
    root = fake_repo()
    res = doctor.check_tab_project(root)
    assert (res["name"], res["level"], res["detail"]) == (
        "tab project", doctor.OK, "no hooks.db yet (created on first hook run)")
    _start_rows(root, monkeypatch, [(UUID_A, "source=startup pid=missing project=none why=setting")])
    res = doctor.check_tab_project(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "no /clear seen in 7 days")


@pytest.mark.parametrize("reason", ["source=clear pid=missing project=alpha why=no-process-key",
                                    "source=clear pid=82124 project=alpha why=no-process-key"])
def test_tab_project_warns_when_the_newest_clear_had_no_usable_pid(fake_repo, monkeypatch, reason):
    root = fake_repo()
    _start_rows(root, monkeypatch, [(UUID_B, "source=clear pid=4321 project=alpha why=inherited"),
                                    (UUID_A, reason)])
    res = doctor.check_tab_project(root)
    assert (res["level"], res["detail"], res["remedy"]) == (
        doctor.WARN,
        "Claude Code did not hand the SessionStart hook a usable CLAUDE_PID: a tab takes the machine setting "
        "at /clear (SIMP-D2-211)",
        "check the newest session_digest / session_start row in database/hooks.db")


def test_tab_project_names_the_why_of_the_newest_real_clear(fake_repo, monkeypatch):
    """A hand-run hook's made-up session id is not a real session: it is skipped."""
    root = fake_repo()
    _start_rows(root, monkeypatch, [(UUID_A, "source=clear pid=missing project=alpha why=no-process-key"),
                                    (UUID_B, "source=clear pid=4321 project=alpha why=pending"),
                                    ("s9", "source=clear pid=missing project=beta why=no-process-key"),
                                    (UUID_A, "source=compact pid=missing project=beta why=no-process-key")])
    res = doctor.check_tab_project(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "newest /clear had CLAUDE_PID (why=pending)")


def test_tab_project_ignores_rows_older_than_7_days_and_never_fails(fake_repo, monkeypatch):
    import sqlite3
    root = fake_repo()
    _start_rows(root, monkeypatch, [(UUID_A, "source=clear pid=missing project=alpha why=no-process-key")])
    con = sqlite3.connect(root / "database" / "hooks.db")
    con.execute("UPDATE hook_events SET created_at = datetime('now', '-8 days')")
    con.commit()
    con.close()
    assert doctor.check_tab_project(root)["detail"] == "no /clear seen in 7 days"
    (root / "database" / "hooks.db").unlink()
    (root / "database" / "hooks.db").write_bytes(b"not a database at all, just bytes" * 20)
    assert doctor.check_tab_project(root)["level"] != doctor.FAIL


# ── SIMP-D1-348: Antigravity CLI tab anchor observability ───────────────────

def test_agy_tab_anchor_check_runs_right_after_tab_project():
    names = [c.__name__ for c in doctor.CHECKS]
    assert names[names.index("check_tab_project") + 1] == "check_agy_tab_anchor"


def test_agy_tab_anchor_ok_without_db_or_rows_or_with_valid_anchor(fake_repo, monkeypatch):
    root = fake_repo()
    res = doctor.check_agy_tab_anchor(root)
    assert (res["name"], res["level"], res["detail"]) == (
        "agy tab anchor", doctor.OK, "no hooks.db yet (created on first hook run)")

    # Claude Code row without agy_anchor= -> no Antigravity SessionStart seen
    _start_rows(root, monkeypatch, [(UUID_A, "source=startup pid=4321 project=none why=setting")])
    res = doctor.check_agy_tab_anchor(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "no Antigravity SessionStart seen in 7 days")

    # Valid root Antigravity SessionStart row
    _start_rows(
        root,
        monkeypatch,
        [(UUID_B, "source=startup pid=missing project=alpha why=agy-tab agy_anchor=agy-123-456")],
    )
    res = doctor.check_agy_tab_anchor(root)
    assert (res["level"], res["detail"]) == (
        doctor.OK,
        "newest Antigravity SessionStart had tab anchor (why=agy-tab)",
    )


def test_agy_tab_anchor_warns_on_missing_and_ignores_non_uuid_subagent_suppressed(fake_repo, monkeypatch):
    root = fake_repo()
    _start_rows(
        root,
        monkeypatch,
        [
            (UUID_A, "source=startup pid=missing project=alpha why=agy-start agy_anchor=agy-123-456"),
            (UUID_B, "source=startup pid=missing project=none why=agy-start agy_anchor=missing"),
            ("test-conv-1", "source=startup pid=missing project=alpha why=agy-tab agy_anchor=agy-999-1"),
            (UUID_A, "source=startup pid=missing project=alpha why=agy-record agy_anchor=subagent"),
            (UUID_B, "source=startup pid=missing project=none why=agy-start agy_anchor=suppressed"),
        ],
    )
    res = doctor.check_agy_tab_anchor(root)
    assert (res["level"], res["detail"], res["remedy"]) == (
        doctor.WARN,
        "Antigravity SessionStart could not find an interactive agy ancestor process: "
        "a tab loses its project on /clear (SIMP-D1-348)",
        "check the newest session_digest / session_start row in database/hooks.db",
    )


def test_agy_tab_anchor_ignores_rows_older_than_7_days_and_never_fails(fake_repo, monkeypatch):
    import sqlite3
    root = fake_repo()
    _start_rows(
        root,
        monkeypatch,
        [(UUID_A, "source=startup pid=missing project=none why=agy-start agy_anchor=missing")],
    )
    con = sqlite3.connect(root / "database" / "hooks.db")
    con.execute("UPDATE hook_events SET created_at = datetime('now', '-8 days')")
    con.commit()
    con.close()
    assert doctor.check_agy_tab_anchor(root)["detail"] == "no Antigravity SessionStart seen in 7 days"
    (root / "database" / "hooks.db").unlink()
    (root / "database" / "hooks.db").write_bytes(b"not a database at all, just bytes" * 20)
    assert doctor.check_agy_tab_anchor(root)["level"] != doctor.FAIL


# ── SIMP-D2-223: the rule files the index names and rule_guard guards exist ──

def _rule_tree(root, index_rows=("docs/rules/120-projects.md",)):
    import rule_guard
    for rel in [r["file"] for r in rule_guard.RULES] + list(index_rows):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("rules\n", encoding="utf-8")
    rows = "\n".join(f"| x | y | `{rel}` |" for rel in index_rows)
    (root / "CLAUDE.md").write_text(f"# x\n\n## Rule index\n\n| Id | Before | Read |\n|---|---|---|\n{rows}\n\n"
                                    "## Next\n\n`docs/rules/999-not-in-the-index.md`\n", encoding="utf-8")


def test_rule_index_ok_counts_indexed_and_guarded_files(tmp_path):
    import rule_guard
    _rule_tree(tmp_path, ("docs/rules/120-projects.md", "docs/rules/610-cli.md"))
    res = doctor.check_rule_index(tmp_path)
    assert res["level"] == doctor.OK and res["detail"] == f"2 rule files, {len(rule_guard.RULES)} guarded"


def test_rule_index_warns_on_a_missing_guarded_file(tmp_path):
    _rule_tree(tmp_path)
    (tmp_path / "docs/rules/630-git.md").unlink()
    res = doctor.check_rule_index(tmp_path)
    assert res["level"] == doctor.WARN and res["detail"] == "missing rule files: docs/rules/630-git.md"


def test_rule_index_warns_on_a_missing_indexed_file(tmp_path):
    _rule_tree(tmp_path, ("docs/rules/610-cli.md",))
    (tmp_path / "docs/rules/610-cli.md").unlink()
    res = doctor.check_rule_index(tmp_path)
    assert res["level"] == doctor.WARN and "docs/rules/610-cli.md" in res["detail"]


def test_rule_index_without_an_index_is_ok(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# an older branch\n", encoding="utf-8")
    assert doctor.check_rule_index(tmp_path) == doctor._result("rule index", doctor.OK, "no rule index")
    assert doctor.check_rule_index(tmp_path / "nowhere")["detail"] == "no rule index"


def test_rule_index_holds_on_this_checkout():
    from conftest import REPO_ROOT
    assert doctor.check_rule_index(REPO_ROOT)["level"] == doctor.OK


# ── SIMP-D1-326: per-file SQLite index DB health & integrity checks ─────────

def _file_index_repo(tmp_path, *, include_fail_hit=False, include_unclassified=False):
    import yaml

    root = tmp_path / "idx_repo"
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    (root / "docs").mkdir()
    (root / "src").mkdir()
    cfg = {
        "version": 1,
        "roles": [
            {"name": "docs", "audience": "internal", "patterns": ["docs/**"]},
            {"name": "code", "audience": "internal", "patterns": ["src/**"]},
        ],
        "rules": [
            {
                "id": "no-forbidden",
                "description": "No forbidden token",
                "severity": "fail",
                "pattern": "FORBIDDEN_TOKEN",
                "roles": ["code"],
            }
        ],
        "chains": [],
        "critical_terms": [
            {"tag": "claude", "pattern": "claude", "ignore_case": True, "match_path": True},
        ],
    }
    (root / "docs" / "repo_consistency.yaml").write_text(
        yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8"
    )
    body = "'''App module.'''\nFORBIDDEN_TOKEN = 1\n" if include_fail_hit else "'''App module.'''\nx = 'claude'\n"
    (root / "src" / "app.py").write_text(body, encoding="utf-8")
    if include_unclassified:
        (root / "stray.txt").write_text("orphan\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    return root


def test_file_index_check_registered_right_after_repo_consistency():
    names = [c.__name__ for c in doctor.CHECKS]
    assert doctor.check_file_index in doctor.CHECKS
    assert names[names.index("check_repo_consistency") + 1] == "check_file_index"


def test_file_index_check_states(tmp_path):
    import file_index

    # 1. OK when docs/repo_consistency.yaml does not exist
    empty = tmp_path / "no_cfg"
    empty.mkdir()
    res = doctor.check_file_index(empty)
    assert res == doctor._result("file index", doctor.OK, "no consistency config")

    # 2. WARN (never FAIL) when database/file_index.db is missing
    root = _file_index_repo(tmp_path)
    res = doctor.check_file_index(root)
    assert res["level"] == doctor.WARN
    assert "database/file_index.db not built yet" in res["detail"]
    assert "simplex files sync" in res["remedy"]

    # 3. OK after sync_index on a clean repo
    file_index.sync_index(root)
    res = doctor.check_file_index(root)
    assert res["level"] == doctor.OK
    assert "2 tracked files indexed" in res["detail"]
    assert "LLM summaries" in res["detail"]

    # 4. WARN when a tracked file changes or a new tracked file is added after sync
    (root / "src" / "app.py").write_text("'''App module.'''\nx = 'claude updated'\n", encoding="utf-8")
    (root / "src" / "extra.py").write_text("'''Extra.'''\n", encoding="utf-8")
    _git(root, "add", "src/extra.py")
    res = doctor.check_file_index(root)
    assert res["level"] == doctor.WARN
    assert "1 missing" in res["detail"]
    assert "1 stale" in res["detail"]
    assert "simplex files sync" in res["remedy"]

    # 5. FAIL on fail-severity audit hit in a fresh DB (remedy names both audit and sync)
    bad_hit_root = _file_index_repo(tmp_path / "fail_hit", include_fail_hit=True)
    file_index.sync_index(bad_hit_root)
    res = doctor.check_file_index(bad_hit_root)
    assert res["level"] == doctor.FAIL
    assert "1 fail hit(s)" in res["detail"]
    assert "simplex files audit" in res["remedy"]
    assert "simplex files sync" in res["remedy"]

    # Fixing the fail violation on disk immediately flips check_file_index to WARN (stale)
    (bad_hit_root / "src" / "app.py").write_text("'''App module.'''\nx = 'fixed'\n", encoding="utf-8")
    res_fixed = doctor.check_file_index(bad_hit_root)
    assert res_fixed["level"] == doctor.WARN
    assert "1 stale" in res_fixed["detail"]
    assert "simplex files sync" in res_fixed["remedy"]

    # 6. WARN (not FAIL) on unclassified-only file in a fresh DB (matches check_repo_consistency)
    unclass_root = _file_index_repo(tmp_path / "unclass", include_unclassified=True)
    file_index.sync_index(unclass_root)
    res = doctor.check_file_index(unclass_root)
    assert res["level"] == doctor.WARN
    assert "1 unclassified file(s)" in res["detail"]
    assert "simplex files audit" in res["remedy"]
    assert "simplex files sync" in res["remedy"]


def test_db_integrity_checks_file_index_db_when_present(tmp_path):
    import sqlite3
    import file_index

    root = _file_index_repo(tmp_path)
    file_index.sync_index(root)
    ok_res = doctor.check_db_integrity(root)
    assert ok_res["level"] == doctor.OK
    assert "1 database(s)" in ok_res["detail"]

    # Inject a foreign-key violation into file_index.db -> check_db_integrity fails
    db_path = root / "database" / "file_index.db"
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute(
            "INSERT INTO file_tags (path, tag, source, match_count) VALUES ('ghost.py', 'claude', 'auto', 1)"
        )
        con.commit()
    finally:
        con.close()
    fk_res = doctor.check_db_integrity(root)
    assert fk_res["level"] == doctor.FAIL
    assert "file_index.db" in fk_res["detail"]
    assert "foreign-key violation" in fk_res["detail"]

    # Corrupt file_index.db -> check_db_integrity fails
    db_path.write_bytes(b"corrupt non-sqlite bytes" * 20)
    corrupt_res = doctor.check_db_integrity(root)
    assert corrupt_res["level"] == doctor.FAIL
    assert "file_index.db" in corrupt_res["detail"]
