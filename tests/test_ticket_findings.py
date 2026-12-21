"""Findings, merge, subject groups / epics and the bug work order (SIMP-D2-155).

A finding made while resolving a ticket is recorded ON that ticket; closure
guard rule 3 holds the ticket open until each finding has an outcome; an
entirely new bug is promoted to its own ticket; a ticket that was part of
another's work is merged into it without losing a word — and without letting
the parent close past what the child still owed the user. Schema v4 carries
it: ticket_findings, tickets.subject / epic / merged_into, status 'merged'."""
import json
import sqlite3
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS = REPO_ROOT / "src" / "utils" / "agent_skills"
for d in (SKILLS / "tickets", SKILLS / "memory", SKILLS):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import hook_state  # noqa: E402 — same top-level module ticket_db's fallback imports
import project_resolver  # noqa: E402
import ticket_db  # noqa: E402
import ticket_create  # noqa: E402
import ticket_list  # noqa: E402
import ticket_merge  # noqa: E402
import ticket_read  # noqa: E402
import ticket_update  # noqa: E402
import checklist_new  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_hooks_db(tmp_path, monkeypatch):
    """Guard denials log to hooks.db — keep that out of the real database/."""
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")


def run(module, monkeypatch, capsys, *argv, exit_code=None):
    """Run a ticket CLI's main() with argv; returns stdout."""
    monkeypatch.setattr(sys, "argv", [f"{module.__name__}.py", *argv])
    if exit_code is None:
        module.main()
    else:
        with pytest.raises(SystemExit) as exc:
            module.main()
        assert exc.value.code == exit_code
    return capsys.readouterr().out


def mk(kind="task", title="T", **kw):
    return ticket_db.create_ticket(kind, title, target="alpha", **kw)["id"]


def get(tid):
    return ticket_db.get_ticket(tid)["ticket"]


def db_path(fake_projects) -> Path:
    return fake_projects["proj_dir"] / "database" / "tickets.db"


def guard_events(tmp_path):
    con = sqlite3.connect(tmp_path / "hooks.db")
    rows = con.execute("SELECT check_name, outcome, reason FROM hook_events "
                       "WHERE hook = 'closure_guard'").fetchall()
    con.close()
    return rows


# ── migration 3 -> 4 ────────────────────────────────────────────────────────

V3_SQL = """
CREATE TABLE tickets (
    id TEXT PRIMARY KEY,
    ticket_type TEXT NOT NULL CHECK(ticket_type IN ('bug', 'feature', 'task', 'improvement', 'documentation')),
    status TEXT DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'blocked', 'pending_user_verification', 'done', 'wont_fix')),
    priority TEXT DEFAULT 'medium' CHECK(priority IN ('low', 'medium', 'high', 'critical')),
    title TEXT NOT NULL,
    description TEXT,
    project TEXT DEFAULT 'global',
    how_discovered TEXT DEFAULT 'manually logged',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT,
    notes TEXT,
    origin TEXT CHECK(origin IN ('user_report', 'agent_found', 'checklist_review', 'automated')),
    split_from TEXT
);
ALTER TABLE tickets ADD COLUMN user_facing INTEGER NOT NULL DEFAULT 0;
ALTER TABLE tickets ADD COLUMN checklist TEXT;
CREATE TABLE ticket_counter (id INTEGER PRIMARY KEY CHECK (id = 1), next_num INTEGER DEFAULT 1);
INSERT INTO ticket_counter (id, next_num) VALUES (1, 8);
CREATE INDEX idx_tickets_status ON tickets(status);
CREATE INDEX idx_tickets_split_from ON tickets(split_from);
INSERT INTO tickets (id, ticket_type, status, priority, title, description, project, notes,
                     origin, split_from, user_facing, checklist, created_at, resolved_at) VALUES
 ('ALPH-T9-001', 'bug', 'open', 'high', 'Open user bug', 'desc one', 'alpha', NULL,
  'user_report', NULL, 0, NULL, '2026-01-01 10:00:00', NULL),
 ('ALPH-T9-002', 'bug', 'in_progress', 'critical', 'Split bug', 'desc two', 'alpha',
  '[2026-01-02 09:00:00] a note', 'agent_found', 'ALPH-T9-001', 0, NULL, '2026-01-02 10:00:00', NULL),
 ('ALPH-T9-003', 'task', 'blocked', 'low', 'Blocked task', NULL, 'alpha', NULL,
  NULL, NULL, 0, NULL, '2026-01-03 10:00:00', NULL),
 ('ALPH-T9-004', 'feature', 'pending_user_verification', 'medium', 'Parked feature', 'd', 'alpha', NULL,
  NULL, NULL, 1, 'testing/2026-01-04/01-2026-01-04_x-manual-tests.md', '2026-01-04 10:00:00', NULL),
 ('ALPH-T9-005', 'task', 'done', 'medium', 'Done task', 'd', 'alpha', NULL,
  NULL, NULL, 0, NULL, '2026-01-05 10:00:00', '2026-01-06 10:00:00'),
 ('ALPH-T9-006', 'bug', 'wont_fix', 'low', 'Declined bug', 'd', 'alpha', NULL,
  'agent_found', NULL, 0, NULL, '2026-01-06 10:00:00', '2026-01-07 10:00:00'),
 ('ALPH-T9-007', 'bug', 'open', 'high', 'Legacy null-origin bug', 'd', 'alpha', NULL,
  NULL, NULL, 0, NULL, '2026-01-07 10:00:00', NULL);
PRAGMA user_version = 3;
"""
V3_COLUMNS = ("id, ticket_type, status, priority, title, description, project, how_discovered, "
              "created_at, updated_at, resolved_at, notes, origin, split_from, user_facing, checklist")


def _v3_db(path: Path) -> list:
    """Build a level-3 DB with one row per status; returns its rows as tuples."""
    con = sqlite3.connect(path)
    con.executescript(V3_SQL)
    con.commit()
    rows = con.execute(f"SELECT {V3_COLUMNS} FROM tickets ORDER BY rowid").fetchall()
    con.close()
    return rows


def _raw(path: Path, sql: str, params=()):
    con = sqlite3.connect(path)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def test_migration_4_keeps_every_row_and_status(fake_projects):
    path = db_path(fake_projects)
    before = _v3_db(path)
    ticket_db.get_connection(target="alpha").close()  # runs migration 4, then 5 (SIMP-D2-157), 6 (SIMP-D1-200)
    assert _raw(path, "PRAGMA user_version") == [(7,)]
    # every level-3 column of every row, in the same insertion order
    assert _raw(path, f"SELECT {V3_COLUMNS} FROM tickets ORDER BY rowid") == before
    assert len(before) == 7
    assert _raw(path, "SELECT subject, epic, merged_into FROM tickets") == [(None, None, None)] * 7
    assert sorted(r[0] for r in _raw(path, "SELECT DISTINCT status FROM tickets")) == sorted(
        ticket_db.VALID_STATUSES)
    # the counter lives in its own table and survived; indexes were recreated
    assert mk("task", "Post-migration") == "ALPH-T9-008"
    indexes = {r[0] for r in _raw(path, "SELECT name FROM sqlite_master WHERE type='index'")}
    assert {"idx_tickets_status", "idx_tickets_split_from", "idx_tickets_subject",
            "idx_tickets_epic", "idx_tickets_merged_into"} <= indexes
    assert "tickets_v3" not in {r[0] for r in _raw(path, "SELECT name FROM sqlite_master")}
    # the rebuilt CHECK accepts 'merged' and the findings table is there
    assert ticket_db.merge_ticket("ALPH-T9-003", "ALPH-T9-002")["success"] is True
    assert _raw(path, "SELECT status FROM tickets WHERE id='ALPH-T9-003'") == [("merged",)]
    assert _raw(path, "SELECT COUNT(*) FROM ticket_findings") == [(1,)]


def test_migration_4_rolls_back_whole_rebuild_on_copy_failure(fake_projects, monkeypatch):
    path = db_path(fake_projects)
    before = _v3_db(path)
    good = ticket_db._V4_COPY_SQL
    monkeypatch.setattr(ticket_db, "_V4_COPY_SQL", "INSERT INTO tickets SELECT * FROM no_such_table")
    with pytest.raises(sqlite3.OperationalError):
        ticket_db.get_connection(target="alpha")
    names = {r[0] for r in _raw(path, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert "tickets" in names and "tickets_v3" not in names and "ticket_findings" not in names
    assert _raw(path, "PRAGMA user_version") == [(3,)]
    assert _raw(path, f"SELECT {V3_COLUMNS} FROM tickets ORDER BY rowid") == before
    assert "subject" not in {r[1] for r in _raw(path, "PRAGMA table_info(tickets)")}
    # and the untouched DB migrates cleanly once the fault is gone
    monkeypatch.setattr(ticket_db, "_V4_COPY_SQL", good)
    ticket_db.get_connection(target="alpha").close()
    assert _raw(path, f"SELECT {V3_COLUMNS} FROM tickets ORDER BY rowid") == before


def test_migration_4_replay_is_a_no_op(fake_projects):
    """A second session that also read user_version 3 runs migration 4 after
    the first one committed: it must see the rebuilt table and change nothing."""
    path = db_path(fake_projects)
    _v3_db(path)
    ticket_db.get_connection(target="alpha").close()
    ticket_db.update_ticket("ALPH-T9-001", subject="mob-combat")
    ticket_db.add_finding("ALPH-T9-001", "kept across the replay")
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA user_version = 3")
    con.commit()
    ticket_db._migration_4_findings_groups_merge(con)
    con.close()
    assert _raw(path, "SELECT COUNT(*) FROM tickets") == [(7,)]
    assert _raw(path, "SELECT subject FROM tickets WHERE id='ALPH-T9-001'") == [("mob-combat",)]
    assert _raw(path, "SELECT text FROM ticket_findings") == [("kept across the replay",)]


def test_migration_4_refuses_ambiguous_remnant(fake_projects):
    path = db_path(fake_projects)
    _v3_db(path)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE tickets_v3 AS SELECT * FROM tickets WHERE 0")
    con.commit()
    con.close()
    with pytest.raises(RuntimeError, match="ambiguous"):
        ticket_db.get_connection(target="alpha")
    assert _raw(path, "SELECT COUNT(*) FROM tickets") == [(7,)]  # nothing dropped
    assert _raw(path, "PRAGMA user_version") == [(3,)]


def test_fresh_db_carries_the_v4_tables_and_columns(fake_projects):
    conn = ticket_db.get_connection(target="alpha")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    cols = {r[1] for r in conn.execute("PRAGMA table_info(tickets)").fetchall()}
    fcols = {r[1] for r in conn.execute("PRAGMA table_info(ticket_findings)").fetchall()}
    conn.close()
    assert version == 7  # v5 adds a type, no column (SIMP-D2-157); v6 the size column (SIMP-D1-200); v7 fast_base (SIMP-D1-208)
    assert {"subject", "epic", "merged_into", "user_facing", "origin"} <= cols
    assert {"ticket_id", "seq", "text", "state", "found_by", "moved_to", "resolved_at",
            "resolution_note", "created_at"} <= fcols


def test_level_3_code_still_reads_and_writes_a_level_4_db(fake_projects):
    """Rollout safety: branches that have not merged this change keep running
    level-3 code on a file a newer branch already migrated. Its three moves —
    run_migrations with the first three steps, the 10-column INSERT, SELECT *
    — must all work, and the level-4 data must be untouched by them."""
    path = db_path(fake_projects)
    a = mk("bug", "Has a finding", origin="agent_found", subject="mob-combat")
    ticket_db.add_finding(a, "stays put")
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    from _common import run_migrations
    assert run_migrations(con, ticket_db.MIGRATIONS[:3]) == 7  # nothing replayed
    con.execute("INSERT INTO tickets (id, ticket_type, title, description, project, how_discovered, "
                "priority, origin, split_from, user_facing) VALUES "
                "('ALPH-T9-900', 'task', 'old code wrote me', '', 'alpha', 'x', 'low', NULL, NULL, 0)")
    con.execute("UPDATE tickets SET status = 'done', resolved_at = '2026-01-01 00:00:00' "
                "WHERE id = 'ALPH-T9-900'")
    con.commit()
    row = dict(con.execute("SELECT * FROM tickets WHERE id = 'ALPH-T9-900'").fetchone())
    con.close()
    assert row["status"] == "done" and row["subject"] is None and row["merged_into"] is None
    assert get(a)["subject"] == "mob-combat" and get(a)["findings"][0]["text"] == "stays put"


def test_doctor_names_the_dbs_still_awaiting_migration_4(fake_projects, tmp_path):
    """The rollout view: which ticket DBs carry the findings schema yet."""
    import doctor
    _v3_db(db_path(fake_projects))
    r = doctor.check_closure_guard(tmp_path)
    assert r["level"] == doctor.WARN and "awaiting migration: alpha" in r["detail"]
    ticket_db.get_connection(target="alpha").close()
    r = doctor.check_closure_guard(tmp_path)
    assert r["level"] == doctor.OK
    assert r["detail"] == ("v7 schema (origin, user_facing/checklist, findings/groups/merged, "
                           "consideration type, size, fast_base): alpha")


# ── findings: add, number, resolve ──────────────────────────────────────────

def test_findings_are_numbered_per_ticket_and_start_open(fake_projects):
    a, b = mk(title="A"), mk(title="B")
    r1 = ticket_db.add_finding(a, "first", found_by="Reviewer")
    r2 = ticket_db.add_finding(a, "second")
    r3 = ticket_db.add_finding(b, "other ticket")
    assert (r1["seq"], r2["seq"], r3["seq"]) == (1, 2, 1)
    f = get(a)["findings"]
    assert [(x["seq"], x["state"], x["text"], x["found_by"]) for x in f] == [
        (1, "open", "first", "reviewer"), (2, "open", "second", None)]
    assert ticket_db.add_finding(a, "   ")["success"] is False


def test_adding_a_finding_touches_the_ticket(fake_projects):
    """The ticket gate counts a ticket 'touched this session' by updated_at —
    recording a finding is work under that ticket."""
    a = mk()
    _raw_exec(db_path(fake_projects), "UPDATE tickets SET updated_at = '2020-01-01 00:00:00'")
    ticket_db.add_finding(a, "x")
    assert get(a)["updated_at"] > "2026-01-01"


def _raw_exec(path: Path, sql: str, params=()):
    con = sqlite3.connect(path)
    con.execute(sql, params)
    con.commit()
    con.close()


@pytest.mark.parametrize("state", ["fixed", "accepted_limit", "wont_fix"])
def test_resolve_finding_each_outcome(fake_projects, state):
    a = mk()
    ticket_db.add_finding(a, "thing")
    r = ticket_db.resolve_finding(a, 1, state, note="because")
    assert r["success"] is True and r["was"] == "open" and r["state"] == state
    f = get(a)["findings"][0]
    assert f["state"] == state and f["resolution_note"] == "because" and f["resolved_at"]


def test_accepted_limit_and_wont_fix_need_a_reason_fixed_does_not(fake_projects):
    a = mk()
    ticket_db.add_finding(a, "thing")
    for state in ("accepted_limit", "wont_fix"):
        r = ticket_db.resolve_finding(a, 1, state)
        assert r["success"] is False and "--finding-note" in r["error"]
    assert get(a)["findings"][0]["state"] == "open"
    assert ticket_db.resolve_finding(a, 1, "fixed")["success"] is True
    assert ticket_db.resolve_finding(a, 1, "bogus")["success"] is False
    assert ticket_db.resolve_finding(a, 9, "fixed")["error"] == f"{a} has no finding F9"


def test_reopen_keeps_the_earlier_outcome(fake_projects):
    a = mk()
    ticket_db.add_finding(a, "thing")
    ticket_db.resolve_finding(a, 1, "fixed", note="patched the clamp")
    r = ticket_db.resolve_finding(a, 1, "open", note="still stalls on slopes")
    assert r["success"] is True and r["was"] == "fixed"
    f = get(a)["findings"][0]
    assert f["state"] == "open" and f["resolved_at"] is None
    assert f["resolution_note"] == "reopened (was fixed: patched the clamp) — still stalls on slopes"


def test_finding_refused_on_closed_ticket_and_warned_on_parked(fake_projects):
    done = mk(title="Done")
    ticket_db.update_ticket(done, status="done")
    r = ticket_db.add_finding(done, "late")
    assert r["success"] is False and "reopen it first" in r["error"] and "--split-from" in r["error"]
    assert get(done)["findings"] == []
    parked = mk(title="Parked")
    ticket_db.update_ticket(parked, status="pending_user_verification")
    r = ticket_db.add_finding(parked, "the user's box 3 failed", found_by="user")
    assert r["success"] is True and "cannot close until F1 is resolved" in r["warning"]
    # a fixed finding on a done ticket cannot be reopened behind the closed status
    t = mk(title="Closed with a fixed finding")
    ticket_db.add_finding(t, "x")
    ticket_db.resolve_finding(t, 1, "fixed")
    ticket_db.update_ticket(t, status="done")
    r = ticket_db.resolve_finding(t, 1, "open")
    assert r["success"] is False and "reopen the ticket first" in r["error"]


# ── closure guard rule 3 ────────────────────────────────────────────────────

@pytest.mark.parametrize("status", ["pending_user_verification", "done", "wont_fix"])
def test_rule_3_denies_closing_statuses_while_a_finding_is_open(fake_projects, tmp_path, status):
    a = mk()
    ticket_db.add_finding(a, "Chase also stalls on slopes", found_by="reviewer")
    ticket_db.add_finding(a, "fixed one")
    ticket_db.resolve_finding(a, 2, "fixed")
    r = ticket_db.update_ticket(a, status=status)
    assert r["success"] is False
    assert f"[closure-guard] {a} has 1 open finding(s)" in r["error"]
    assert "  F1 [reviewer] Chase also stalls on slopes" in r["error"]
    assert "fixed one" not in r["error"]  # only the open ones are listed
    for exit_ in ("--resolve-finding N --as fixed", "--resolve-finding N --as accepted_limit",
                  "--promote-finding N"):
        assert exit_ in r["error"]
    assert get(a)["status"] == "open"  # denied before any write
    assert (a, "denied", "findings:open") in guard_events(tmp_path)


def test_rule_3_leaves_working_statuses_alone(fake_projects):
    a = mk()
    ticket_db.add_finding(a, "x")
    for status in ("in_progress", "blocked", "open"):
        assert ticket_db.update_ticket(a, status=status)["success"] is True


def test_rule_3_exit_fixed(fake_projects):
    a = mk()
    ticket_db.add_finding(a, "x")
    ticket_db.resolve_finding(a, 1, "fixed")
    assert ticket_db.update_ticket(a, status="done")["success"] is True


def test_rule_3_exit_accepted_limit(fake_projects):
    a = mk()
    ticket_db.add_finding(a, "x")
    ticket_db.resolve_finding(a, 1, "accepted_limit", note="slopes over 40 degrees still stall")
    assert ticket_db.update_ticket(a, status="pending_user_verification")["success"] is True


def test_rule_3_exit_promote(fake_projects):
    a = mk()
    ticket_db.add_finding(a, "x")
    assert ticket_db.promote_finding(a, 1)["success"] is True
    assert ticket_db.update_ticket(a, status="done")["success"] is True


def test_rules_1_and_2_still_apply_once_findings_are_resolved(fake_projects):
    bug = mk("bug", "User saw it", origin="user_report")
    ticket_db.add_finding(bug, "x")
    assert "open finding(s)" in ticket_db.update_ticket(bug, status="done")["error"]
    ticket_db.resolve_finding(bug, 1, "fixed")
    r = ticket_db.update_ticket(bug, status="done")
    assert r["success"] is False and "is a user-reported bug" in r["error"]  # rule 1
    assert ticket_db.update_ticket(bug, status="done", user_confirmed="it is gone")["success"]
    uf = mk("feature", "Visible", user_facing=True)
    ticket_db.add_finding(uf, "x")
    ticket_db.resolve_finding(uf, 1, "fixed")
    r = ticket_db.update_ticket(uf, status="pending_user_verification")
    assert r["success"] is False and "is user-facing" in r["error"]  # rule 2


def test_rule_3_fails_open_when_the_findings_query_breaks(fake_projects, monkeypatch, capsys):
    a = mk()
    ticket_db.add_finding(a, "x")

    def boom(*a, **k):
        raise RuntimeError("findings table gone")
    monkeypatch.setattr(ticket_db, "_open_findings", boom)
    assert ticket_db.update_ticket(a, status="done")["success"] is True
    assert "[closure-guard degraded:" in capsys.readouterr().err


# ── ticket_update CLI: findings ─────────────────────────────────────────────

def test_cli_adds_repeated_findings_and_resolves_in_the_closing_call(fake_projects, monkeypatch, capsys):
    a = mk()
    out = run(ticket_update, monkeypatch, capsys, "--id", a, "--finding", "one",
              "--finding", "two", "--found-by", "verifier")
    assert f"OK {a} finding F1 added (open)" in out and f"OK {a} finding F2 added (open)" in out
    assert [f["found_by"] for f in get(a)["findings"]] == ["verifier", "verifier"]
    # denied close: the finding recorded in the same call stays, the note does not land
    out = run(ticket_update, monkeypatch, capsys, "--id", a, "--finding", "three",
              "--status", "done", "--note", "closing", exit_code=1)
    assert f"OK {a} finding F3 added (open)" in out and "ERROR [closure-guard]" in out
    t = get(a)
    assert t["status"] == "open" and not t["notes"] and len(t["findings"]) == 3
    # resolve several with one --as, and close, in one call
    out = run(ticket_update, monkeypatch, capsys, "--id", a, "--resolve-finding", "1", "F2", "3",
              "--as", "fixed", "--status", "done")
    assert f"OK {a} finding F2 open -> fixed" in out and f"OK {a} updated" in out
    assert get(a)["status"] == "done"
    data = json.loads(out[out.index("{"):])
    assert [f["state"] for f in data["ticket"]["findings"]] == ["fixed"] * 3


def test_cli_argument_pairs_are_checked(fake_projects, monkeypatch, capsys):
    a = mk()
    ticket_db.add_finding(a, "x")
    assert "go together" in run(ticket_update, monkeypatch, capsys, "--id", a,
                                "--resolve-finding", "1", exit_code=1)
    assert "go together" in run(ticket_update, monkeypatch, capsys, "--id", a,
                                "--as", "fixed", exit_code=1)
    assert "--found-by describes" in run(ticket_update, monkeypatch, capsys, "--id", a,
                                         "--found-by", "user", exit_code=1)
    out = run(ticket_update, monkeypatch, capsys, "--id", a, "--resolve-finding", "1",
              "--as", "accepted_limit", exit_code=1)
    assert "needs --finding-note" in out
    out = run(ticket_update, monkeypatch, capsys, "--id", a, "--resolve-finding", "1",
              "--as", "accepted_limit", "--finding-note", "known: slopes")
    assert f"OK {a} finding F1 open -> accepted_limit" in out


def test_cli_cannot_set_or_undo_merged_by_status_flag(fake_projects, monkeypatch, capsys):
    a, b = mk(title="A"), mk(title="B")
    with pytest.raises(SystemExit) as exc:  # argparse: not one of the choices
        run(ticket_update, monkeypatch, capsys, "--id", a, "--status", "merged")
    assert exc.value.code == 2
    assert ticket_db.update_ticket(a, status="merged")["success"] is False
    ticket_db.merge_ticket(a, b)
    r = ticket_db.update_ticket(a, status="open")
    assert r["success"] is False and f"{a} is merged into {b}" in r["error"]
    assert get(a)["status"] == "merged"


# ── promote ─────────────────────────────────────────────────────────────────

def test_promote_mints_a_new_open_bug_and_marks_the_finding_moved(fake_projects, monkeypatch, capsys):
    epic = mk("feature", "[EPIC] Combat")
    a = mk("bug", "Chase stalls", origin="user_report", subject="mob-combat", epic=epic,
           priority="critical")
    ticket_db.add_finding(a, "Archers ignore line of sight\nseen in ProvingGrounds", found_by="verifier")
    out = run(ticket_update, monkeypatch, capsys, "--id", a, "--promote-finding", "1")
    new_id = "ALPH-T9-003"
    assert f"OK {a} finding F1 promoted -> {new_id}" in out
    new = get(new_id)
    assert (new["ticket_type"], new["origin"], new["split_from"], new["status"]) == (
        "bug", "agent_found", a, "open")
    assert (new["subject"], new["epic"], new["priority"]) == ("mob-combat", epic, "medium")
    assert new["title"] == "Archers ignore line of sight"
    assert "seen in ProvingGrounds" in new["description"] and f"Promoted from {a} finding F1" in new["description"]
    f = get(a)["findings"][0]
    assert f["state"] == "moved" and f["moved_to"] == new_id
    # moved is terminal on this ticket
    assert "resolved on that ticket" in ticket_db.resolve_finding(a, 1, "fixed")["error"]
    assert "already promoted" in ticket_db.promote_finding(a, 1)["error"]


def test_promoting_what_the_user_found_keeps_it_under_rule_1(fake_projects):
    a = mk("feature", "Parked feature")
    ticket_db.add_finding(a, "The button also overlaps the minimap", found_by="user")
    new = ticket_db.promote_finding(a, 1)["ticket"]
    assert new["origin"] == "user_report"
    denied = ticket_db.update_ticket(new["id"], status="done")
    assert denied["success"] is False and "user-reported bug" in denied["error"]


def test_promote_refuses_fixed_and_merge_findings(fake_projects):
    a, child = mk(title="A"), mk(title="Child")
    ticket_db.add_finding(a, "done already")
    ticket_db.resolve_finding(a, 1, "fixed")
    assert "nothing is left to promote" in ticket_db.promote_finding(a, 1)["error"]
    ticket_db.merge_ticket(child, a)
    r = ticket_db.promote_finding(a, 2)
    assert r["success"] is False and f"is merged ticket {child}" in r["error"]
    assert f"ticket_merge.py {child} --undo" in r["error"]      # the way that does exist
    assert len(_raw_ids(fake_projects)) == 2  # no ticket was minted by the refusals


def _raw_ids(fake_projects):
    return [r[0] for r in _raw(db_path(fake_projects), "SELECT id FROM tickets ORDER BY rowid")]


# ── create: the new-bug test, subject, epic ─────────────────────────────────

def test_split_from_prints_the_new_bug_test_and_still_creates(fake_projects, monkeypatch, capsys):
    parent = mk("bug", "Parent", origin="user_report", subject="mob-combat")
    out = run(ticket_create, monkeypatch, capsys, "--type", "bug", "--origin", "agent_found",
              "--title", "Entirely new", "--target", "alpha", "--split-from", parent.lower())
    assert f"NOTE --split-from {parent}: a new ticket is for an ENTIRELY NEW bug" in out
    assert f"ticket_update.py --id {parent} --finding" in out
    assert "recorded and not worked right away" in out
    assert f"NOTE inherited from {parent}: subject mob-combat" in out
    assert "OK ALPH-T9-002 created" in out
    new = get("ALPH-T9-002")
    assert new["split_from"] == parent and new["subject"] == "mob-combat"
    # no advisory without --split-from; an explicit subject is not overridden
    out = run(ticket_create, monkeypatch, capsys, "--type", "task", "--title", "Plain",
              "--target", "alpha")
    assert "NOTE" not in out
    out = run(ticket_create, monkeypatch, capsys, "--type", "bug", "--origin", "agent_found",
              "--title", "Other group", "--target", "alpha", "--split-from", parent,
              "--subject", "ui")
    assert "inherited" not in out and get("ALPH-T9-004")["subject"] == "ui"


def test_subject_is_a_slug_and_epic_is_a_ticket_in_the_same_db(fake_projects, monkeypatch, capsys):
    epic = mk("feature", "[EPIC] Combat")
    assert ticket_db.create_ticket("task", "X", target="alpha", subject="Mob Combat")["success"] is False
    assert ticket_db.create_ticket("task", "X", target="alpha", epic="ALPH-T9-999")["success"] is False
    out = run(ticket_create, monkeypatch, capsys, "--type", "task", "--title", "Member",
              "--target", "alpha", "--subject", "mob-combat", "--epic", epic.lower())
    member = "ALPH-T9-002"
    assert f"OK {member} created" in out
    assert (get(member)["subject"], get(member)["epic"]) == ("mob-combat", epic)
    # update: set, validate, clear
    other = mk(title="Other")
    assert ticket_db.update_ticket(other, subject="ui", epic=epic)["success"] is True
    assert "not found in this ticket DB" in ticket_db.update_ticket(other, epic="ALPH-T9-999")["error"]
    assert "cannot be its own epic" in ticket_db.update_ticket(other, epic=other)["error"]
    assert "Invalid subject" in ticket_db.update_ticket(other, subject="has space")["error"]
    # epics are one level deep, both ways
    assert "one level" in ticket_db.update_ticket(other, epic=member)["error"]   # member has an epic
    assert "one level" in ticket_db.update_ticket(epic, epic=other)["error"]     # epic has members
    run(ticket_update, monkeypatch, capsys, "--id", other, "--subject", "", "--epic", "none")
    assert (get(other)["subject"], get(other)["epic"]) == (None, None)
    assert get(epic)["epic_of"] == {"open": 1}


# ── merge ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("child_status, finding_state", [
    ("open", "open"), ("in_progress", "open"), ("blocked", "open"),
    ("pending_user_verification", "fixed"), ("done", "fixed"), ("wont_fix", "wont_fix"),
])
def test_merge_in_each_child_state(fake_projects, child_status, finding_state):
    parent = mk("bug", "Parent", origin="agent_found")
    child = mk("bug", "Child title", origin="agent_found", description="child description text")
    ticket_db.append_note(child, "a note that\nspans lines")
    if child_status != "open":
        assert ticket_db.update_ticket(child, status=child_status)["success"]
    before = get(child)
    r = ticket_db.merge_ticket(child, parent, reason="same stall")
    assert r["success"] is True and r["finding"] == 1 and r["finding_state"] == finding_state
    assert r["child_was"] == child_status
    f = get(parent)["findings"][0]
    assert f["state"] == finding_state and f["merged_ticket"] == child
    assert f["merged_status"] == child_status
    assert f["text"].startswith(f"[merged {child}] Child title\n\nchild description text")
    assert "a note that spans lines" in f["text"]  # the notes digest, one line per note
    after = get(child)
    assert after["status"] == "merged" and after["merged_into"] == parent
    assert after["merged_finding"] == {"ticket_id": parent, "seq": 1}
    # nothing is deleted: every word the child had is still on it
    for key in ("title", "description", "origin", "created_at", "resolved_at", "priority"):
        assert after[key] == before[key]
    assert after["notes"].startswith(before["notes"])
    assert f"MERGED into {parent} as finding F1 (was {child_status}). Reason: same stall" in after["notes"]
    assert f"MERGED IN {child} as finding F1 [{finding_state}]" in get(parent)["notes"]


def test_merge_moves_the_childs_findings_and_renumbers_them(fake_projects):
    parent, child = mk(title="Parent"), mk(title="Child")
    ticket_db.add_finding(parent, "parent's own")
    ticket_db.add_finding(child, "child one", found_by="reviewer")
    ticket_db.add_finding(child, "child two")
    ticket_db.resolve_finding(child, 2, "fixed", note="patched")
    r = ticket_db.merge_ticket(child, parent)
    assert r["finding"] == 2 and r["moved_findings"] == [{"from": 1, "to": 3}, {"from": 2, "to": 4}]
    f = get(parent)["findings"]
    assert [(x["seq"], x["state"], x["text"].splitlines()[0], x["moved_from"]) for x in f] == [
        (1, "open", "parent's own", None),
        (2, "open", f"[merged {child}] Child", None),
        (3, "open", "child one", f"{child} F1"),
        (4, "fixed", "child two", f"{child} F2"),
    ]
    assert f[2]["found_by"] == "reviewer" and f[3]["resolution_note"] == "patched"
    assert get(child)["findings"] == []
    assert "Findings moved: F1 -> F3, F2 -> F4." in get(child)["notes"]
    # the parent is now held open by the child's unfinished work (rule 3)
    assert "3 open finding(s)" in ticket_db.update_ticket(parent, status="done")["error"]


def test_merge_dry_run_reports_and_changes_nothing(fake_projects, monkeypatch, capsys):
    parent, child = mk(title="Parent", priority="low"), mk(title="Child", priority="high")
    ticket_db.add_finding(child, "child one")
    snapshot = _raw(db_path(fake_projects), "SELECT * FROM tickets ORDER BY rowid")
    out = run(ticket_merge, monkeypatch, capsys, child, "--into", parent, "--dry-run")
    assert f"DRY RUN — would merge {child} into {parent} as finding F1 (open)" in out
    assert f"finding {child} F1 -> {parent} F2" in out
    assert f"NOTE {parent} priority raised low -> high (from {child})" in out
    assert "Nothing was changed." in out
    assert _raw(db_path(fake_projects), "SELECT * FROM tickets ORDER BY rowid") == snapshot
    assert get(parent)["findings"] == [] and len(get(child)["findings"]) == 1
    # the real run does what the dry run said
    out = run(ticket_merge, monkeypatch, capsys, child, "--into", parent)
    assert f"OK {child} merged into {parent} as finding F1 (open)" in out
    assert get(parent)["priority"] == "high"


def test_ticket_read_leads_with_the_merge_pointer_and_shows_findings(fake_projects, monkeypatch, capsys):
    parent, child = mk(title="Parent"), mk(title="Child")
    ticket_db.add_finding(parent, "Chase also stalls on slopes", found_by="reviewer")
    ticket_db.resolve_finding(parent, 1, "accepted_limit", note="over 40 degrees")
    ticket_db.merge_ticket(child, parent)
    out = run(ticket_read, monkeypatch, capsys, "--id", child)
    assert out.splitlines()[0] == f"MERGED into {parent} (finding F2)"
    out = run(ticket_read, monkeypatch, capsys, "--id", parent)
    assert not out.startswith("MERGED")
    assert "Findings (1 open / 2):" in out
    assert "  F1  accepted_limit  [reviewer] Chase also stalls on slopes — over 40 degrees" in out
    assert f"  F2  {'open'.ljust(len('accepted_limit'))}  [was open] [merged {child}] Child" in out
    data = json.loads(out[out.index("{"):])
    assert [f["state"] for f in data["ticket"]["findings"]] == ["accepted_limit", "open"]


def test_second_merge_keeps_the_first_childs_pointer_true(fake_projects, monkeypatch, capsys):
    """G -> C, then C -> P: G's finding travelled to P, and reading G says so."""
    p, c, g = mk(title="P"), mk(title="C"), mk(title="G")
    ticket_db.merge_ticket(g, c)
    ticket_db.merge_ticket(c, p)
    assert get(g)["merged_into"] == c and get(g)["merged_finding"] == {"ticket_id": p, "seq": 2}
    out = run(ticket_read, monkeypatch, capsys, "--id", g)
    assert out.splitlines()[0] == f"MERGED into {c} (finding F2 on {p})"


@pytest.fixture
def two_projects(tmp_path, monkeypatch):
    dirs = {}
    for name in ("alpha", "beta"):
        d = tmp_path / f"proj_{name}"
        (d / "database").mkdir(parents=True)
        dirs[name] = d
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {dirs['alpha']}
            ref_file: CLAUDE.md.ref
            ticket_prefix: ALPH
            branch: alpha-branch
          beta:
            path: {dirs['beta']}
            ref_file: CLAUDE.md.ref
            ticket_prefix: BETA
            branch: beta-branch
    """))
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(project_resolver, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    monkeypatch.setattr(project_resolver, "_machine_cache", ...)
    monkeypatch.setattr(project_resolver, "_branch_cache", ...)
    monkeypatch.setitem(project_resolver._SIMPLEX_MIND_ENTRY, "path", str(tmp_path / "brain"))
    return dirs


def test_merge_refuses_cross_db(two_projects, monkeypatch, capsys):
    a = ticket_db.create_ticket("task", "In alpha", target="alpha")["id"]
    b = ticket_db.create_ticket("task", "In beta", target="beta")["id"]
    out = run(ticket_merge, monkeypatch, capsys, a, "--into", b, exit_code=1)
    assert f"ERROR {a} and {b} live in different ticket DBs" in out
    assert ticket_db.get_ticket(a)["ticket"]["status"] == "open"
    assert ticket_db.get_ticket(b)["ticket"]["findings"] == []


def test_merge_refusals(fake_projects):
    a, b, c = mk(title="A"), mk(title="B"), mk(title="C")
    assert "cannot be merged into itself" in ticket_db.merge_ticket(a, a.lower())["error"]
    assert "not found in the ticket DB" in ticket_db.merge_ticket(a, "ALPH-T9-999")["error"]
    assert "not found" in ticket_db.merge_ticket("ALPH-T9-999", a)["error"]
    assert ticket_db.merge_ticket(a, b)["success"] is True
    assert f"{a} is already merged into {b}" in ticket_db.merge_ticket(a, c)["error"]      # twice
    assert f"{a} is itself merged into {b}" in ticket_db.merge_ticket(c, a)["error"]       # into merged
    r = ticket_db.merge_ticket(b, a)                                                       # cycle
    assert r["success"] is False and "would loop" in r["error"]
    assert get(b)["status"] == "open" and get(c)["status"] == "open"
    assert len(get(b)["findings"]) == 1  # only the one real merge landed


def test_merge_refuses_a_child_that_is_an_epic(fake_projects):
    epic, member, other = mk("feature", "[EPIC]"), mk(title="Member"), mk(title="Other")
    ticket_db.update_ticket(member, epic=epic)
    r = ticket_db.merge_ticket(epic, other)
    assert r["success"] is False and f"{epic} is the epic of 1 ticket(s)" in r["error"]
    assert get(epic)["status"] == "open"


def test_merge_refuses_unfinished_work_into_a_closed_parent(fake_projects):
    """An open child folded into a done parent would put an open finding behind
    a closed status — and, for a parked child, drop the user's pending word."""
    parent = mk(title="Parent")
    ticket_db.update_ticket(parent, status="done")
    for child_status in ("open", "pending_user_verification"):
        child = mk(title=f"Child {child_status}")
        if child_status != "open":
            ticket_db.update_ticket(child, status=child_status)
        r = ticket_db.merge_ticket(child, parent)
        assert r["success"] is False and "Reopen" in r["error"]
        assert get(child)["status"] == child_status
    finished = mk(title="Finished child")
    ticket_db.update_ticket(finished, status="done")
    assert ticket_db.merge_ticket(finished, parent)["success"] is True  # history folds into history
    assert get(parent)["findings"][0]["state"] == "fixed"


# ── un-merge ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("child_status", ["open", "pending_user_verification", "done"])
def test_undo_gives_the_child_back_its_status_and_findings(fake_projects, monkeypatch, capsys,
                                                           child_status):
    parent, child = mk(title="Parent"), mk(title="Child")
    ticket_db.add_finding(parent, "parent's own")
    ticket_db.add_finding(child, "child one")
    ticket_db.resolve_finding(child, 1, "fixed")
    ticket_db.add_finding(child, "child two")
    ticket_db.resolve_finding(child, 2, "accepted_limit", note="known")
    if child_status != "open":
        ticket_db.update_ticket(child, status=child_status)
    before = get(child)
    ticket_db.merge_ticket(child, parent)
    out = run(ticket_merge, monkeypatch, capsys, child, "--undo", "--dry-run")
    assert (f"DRY RUN — would un-merge {child} from {parent} (finding F2): "
            f"status back to {child_status}") in out
    assert get(child)["status"] == "merged"                      # the dry run changed nothing
    out = run(ticket_merge, monkeypatch, capsys, child, "--undo", "--reason", "not the same bug")
    assert f"OK un-merged {child} from {parent} (finding F2): status back to {child_status}" in out
    assert f"finding {parent} F3 -> {child} F1" in out and f"finding {parent} F4 -> {child} F2" in out
    after = get(child)
    assert (after["status"], after["merged_into"]) == (child_status, None)
    assert after["resolved_at"] == before["resolved_at"]
    assert [(f["seq"], f["state"], f["text"], f["moved_from"]) for f in after["findings"]] == [
        (1, "fixed", "child one", None), (2, "accepted_limit", "child two", None)]
    held = get(parent)["findings"]
    assert [(f["seq"], f["state"]) for f in held] == [(1, "open"), (2, "moved")]   # kept, not deleted
    assert held[1]["moved_to"] == child and "not the same bug" in held[1]["resolution_note"]
    assert f"UN-MERGED from {parent}" in after["notes"] and f"UN-MERGED {child}" in get(parent)["notes"]
    # and it can be merged again; the pointer follows the live merge finding, not the old one
    assert ticket_db.merge_ticket(child, parent)["finding"] == 3
    assert get(child)["merged_finding"] == {"ticket_id": parent, "seq": 3}


def test_undo_ends_the_carried_requirement_and_names_what_stays(fake_projects):
    parent = mk("task", "Parent", priority="low")
    child = mk("bug", "User report", origin="user_report", priority="high", user_facing=True)
    ticket_db.merge_ticket(child, parent)
    assert get(parent)["carries_user_reports"] == [child]
    r = ticket_db.unmerge_ticket(child)
    assert r["success"] is True and r["restored_status"] == "open"
    assert "carries_user_reports" not in get(parent)
    assert any("stays user-facing" in line for line in r["kept"])
    assert any("keeps priority high (the merge raised it from low)" in line for line in r["kept"])
    assert get(child)["origin"] == "user_report"     # the child is guarded on its own again
    assert ticket_db.update_ticket(child, status="done")["success"] is False


def test_undo_of_the_middle_of_a_chain_sends_each_finding_home(fake_projects, monkeypatch, capsys):
    p, c, g = mk(title="P"), mk(title="C"), mk(title="G")
    ticket_db.add_finding(g, "g one")
    ticket_db.merge_ticket(g, c)          # C: F1 = merged G, F2 = g one
    ticket_db.merge_ticket(c, p)          # P: F1 = merged C, F2 = merged G, F3 = g one
    assert get(p)["findings"][2]["moved_from"] == f"{g} F1 > {c} F2"
    assert ticket_db.unmerge_ticket(c)["returned_findings"] == [{"from": 2, "to": 1},
                                                              {"from": 3, "to": 2}]
    assert [(f["seq"], f["merged_ticket"], f["moved_from"]) for f in get(c)["findings"]] == [
        (1, g, None), (2, None, f"{g} F1")]
    out = run(ticket_read, monkeypatch, capsys, "--id", g)
    assert out.splitlines()[0] == f"MERGED into {c} (finding F1)"


def test_undo_finishes_a_merge_that_level_3_code_half_undid(fake_projects):
    """A branch still on level-3 code accepts --status on a merged ticket: the
    status changes, merged_into and the merge finding stay. --undo repairs it."""
    parent, child = mk(title="Parent"), mk(title="Child")
    ticket_db.merge_ticket(child, parent)
    _raw_exec(db_path(fake_projects), "UPDATE tickets SET status = 'in_progress' WHERE id = ?",
              (child,))                                   # what level-3 update_ticket does
    r = ticket_db.unmerge_ticket(child)
    assert r["success"] is True and r["restored_status"] == "in_progress"
    assert (get(child)["status"], get(child)["merged_into"]) == ("in_progress", None)
    assert get(parent)["findings"][0]["state"] == "moved"


def test_undo_refusals(fake_projects, monkeypatch, capsys):
    a, b = mk(title="A"), mk(title="B")
    assert f"{a} is not merged (open)" in ticket_db.unmerge_ticket(a)["error"]
    out = run(ticket_merge, monkeypatch, capsys, a, exit_code=1)
    assert "exactly one of --into PARENT (merge) or --undo" in out
    out = run(ticket_merge, monkeypatch, capsys, a, "--into", b, "--undo", exit_code=1)
    assert "exactly one of" in out and get(a)["status"] == "open"


# ── merge is not a way round the closure guard ──────────────────────────────

@pytest.mark.parametrize("origin", ["user_report", None])
def test_parent_inherits_the_user_confirmation_of_a_user_reported_child(fake_projects, tmp_path, origin):
    parent = mk("bug", "Agent-found parent", origin="agent_found")
    child = mk("bug", "The user saw this", origin=origin)   # None = legacy NULL-origin bug
    r = ticket_db.merge_ticket(child, parent)
    assert any(f"closing {parent} now needs --user-confirmed" in line for line in r["inherits"])
    ticket_db.resolve_finding(parent, 1, "fixed")
    for status in ("done", "wont_fix"):
        denied = ticket_db.update_ticket(parent, status=status)
        assert denied["success"] is False
        assert f"{parent} carries user-reported bug(s) merged into it ({child})" in denied["error"]
    assert get(parent)["carries_user_reports"] == [child]
    assert (parent, "denied", "done") in guard_events(tmp_path)
    ok = ticket_db.update_ticket(parent, status="done", user_confirmed="yes both are gone")
    assert ok["success"] is True
    assert 'CLOSURE CONFIRMED BY USER (verbatim): "yes both are gone"' in get(parent)["notes"]


def test_parked_user_reported_child_still_needs_the_users_word_on_the_parent(fake_projects):
    parent = mk("task", "Parent")
    child = mk("bug", "Parked, awaiting the user", origin="user_report")
    ticket_db.update_ticket(child, status="pending_user_verification")
    ticket_db.merge_ticket(child, parent)                 # finding lands 'fixed' — nothing open
    assert get(parent)["findings"][0]["state"] == "fixed"
    assert ticket_db.update_ticket(parent, status="done")["success"] is False
    assert ticket_db.update_ticket(parent, status="done", user_confirmed="works")["success"] is True


def test_already_confirmed_child_adds_no_requirement(fake_projects):
    parent = mk("task", "Parent")
    child = mk("bug", "Closed with the user's word", origin="user_report")
    ticket_db.update_ticket(child, status="done", user_confirmed="gone")
    r = ticket_db.merge_ticket(child, parent)
    assert r["inherits"] == [] and "carries_user_reports" not in get(parent)
    assert ticket_db.update_ticket(parent, status="done")["success"] is True


def test_requirement_survives_a_second_merge(fake_projects):
    p, c = mk("task", "P"), mk("task", "C")
    g = mk("bug", "User report", origin="user_report")
    ticket_db.merge_ticket(g, c)
    r = ticket_db.merge_ticket(c, p)
    assert any(g in line for line in r["inherits"])
    for seq in (1, 2):
        ticket_db.resolve_finding(p, seq, "fixed")
    denied = ticket_db.update_ticket(p, status="done")
    assert denied["success"] is False and g in denied["error"]


def test_parent_inherits_user_facing_from_an_unfinished_child(fake_projects):
    parent = mk("task", "Internal parent")
    child = mk("feature", "Visible change", user_facing=True)
    r = ticket_db.merge_ticket(child, parent)
    assert any(f"{parent} is now user-facing" in line for line in r["inherits"])
    assert get(parent)["user_facing"] == 1
    ticket_db.resolve_finding(parent, 1, "fixed")
    denied = ticket_db.update_ticket(parent, status="pending_user_verification")
    assert denied["success"] is False and "is user-facing" in denied["error"]   # rule 2: no checklist
    assert ticket_db.update_ticket(parent, status="done", user_confirmed="x")["success"] is False


# ── listing: findings column, merged hidden, never hidden ───────────────────

def test_list_shows_open_over_total_findings(fake_projects, monkeypatch, capsys):
    a = mk(title="With findings")
    mk(title="Without")
    ticket_db.add_finding(a, "one")
    ticket_db.add_finding(a, "two")
    ticket_db.resolve_finding(a, 2, "fixed")
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--json")
    header, _, row_a, row_b = out.splitlines()[:4]
    assert header.split()[:9] == ["ID", "Type", "Status", "Priority", "Origin", "UF", "Sz", "Find",
                                  "Subject"]
    assert row_a.split()[:5] == [a, "task", "open", "medium", "1/2"]
    assert "/" not in row_b
    assert "OPEN FINDINGS" not in out
    data = json.loads(out[out.index("{"):])
    assert (data["tickets"][0]["findings_open"], data["tickets"][0]["findings_total"]) == (1, 2)
    assert data["findings_summary"]["open"] == 1 and data["findings_summary"]["tickets"] == 1


def test_open_finding_behind_a_closed_looking_row_is_never_hidden(fake_projects, monkeypatch, capsys):
    parked = mk(title="Parked")
    ticket_db.update_ticket(parked, status="pending_user_verification")
    ticket_db.add_finding(parked, "the user's box failed")
    mk(title="Plain open")
    # the row itself is flagged
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha",
              "--status", "pending_user_verification")
    assert "1/1!" in out
    line = f"!! OPEN FINDINGS behind a closed-looking status: {parked} (1 open, pending_user_verification) !!"
    assert line in out
    # and the default (open-only) listing, which does not show that row at all, still says so
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha")
    assert parked not in out.split("ticket(s) shown")[0] and line in out
    ticket_db.resolve_finding(parked, 1, "fixed")
    assert "OPEN FINDINGS" not in run(ticket_list, monkeypatch, capsys, "--target", "alpha")


def test_merged_is_hidden_from_open_counts_and_all_but_never_lost(fake_projects, monkeypatch, capsys):
    parent = mk(title="Parent ticket")
    child = mk(title="Child zebra")
    ticket_db.merge_ticket(child, parent)
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha")
    assert child not in out and "1 of 1 ticket(s) shown" in out            # open count
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--all")
    assert child not in out and "1 of 1 ticket(s) shown" in out
    assert "+1 merged ticket(s) hidden — --include-merged or --status merged" in out
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--all", "--include-merged")
    assert child in out and "2 of 2 ticket(s) shown" in out and "hidden" not in out
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--status", "merged")
    assert f"[-> {parent}] Child zebra" in out and "1 of 1 ticket(s) shown" in out
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--query", "zebra")
    assert child in out and "merged" in out     # the duplicate check sees where it went


# ── listing: order and --next ───────────────────────────────────────────────

def _bug(fake_projects, title, priority, created, status="open"):
    tid = mk("bug", title, origin="agent_found", priority=priority)
    _raw_exec(db_path(fake_projects), "UPDATE tickets SET created_at = ? WHERE id = ?", (created, tid))
    if status != "open":
        ticket_db.update_ticket(tid, status=status)
    return tid


def test_next_lists_open_bugs_high_to_low_oldest_first(fake_projects, monkeypatch, capsys):
    low = _bug(fake_projects, "low old", "low", "2026-01-01 00:00:00")
    high_new = _bug(fake_projects, "high new", "high", "2026-03-01 00:00:00")
    crit = _bug(fake_projects, "critical", "critical", "2026-04-01 00:00:00")
    high_old = _bug(fake_projects, "high old", "high", "2026-02-01 00:00:00")
    medium = _bug(fake_projects, "medium", "medium", "2026-01-15 00:00:00")
    in_prog = _bug(fake_projects, "being worked", "critical", "2025-01-01 00:00:00", "in_progress")
    done = _bug(fake_projects, "done", "critical", "2025-01-01 00:00:00", "done")
    merged = _bug(fake_projects, "folded", "critical", "2025-01-01 00:00:00")
    ticket_db.merge_ticket(merged, low)
    _raw_exec(db_path(fake_projects), "UPDATE tickets SET priority = 'low' WHERE id = ?", (low,))
    feature = mk("feature", "not a bug", priority="critical")

    def ids(out):
        return [line.split()[0] for line in out.splitlines() if line.startswith("ALPH-")]

    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--next", "0")
    assert ids(out) == [crit, high_old, high_new, medium, low]
    assert out.splitlines()[0] == ("NEXT 5 of 5 open bug ticket(s) — "
                                   "critical > high > medium > low, oldest first")
    for skipped in (in_prog, done, merged, feature):
        assert skipped not in ids(out)
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--next", "2")
    assert ids(out) == [crit, high_old]
    assert out.splitlines()[0].startswith("NEXT 2 of 5 open bug ticket(s)") and "TRUNCATED" not in out
    # the plain listing uses the same order (it is the default, not a mode)
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--type", "bug")
    assert ids(out) == [crit, high_old, high_new, medium, low]
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--next", "3", "--all", exit_code=1)
    assert "does not combine" in out


# ── listing: subject / epic filters, grouping, epics ────────────────────────

@pytest.fixture
def grouped(fake_projects):
    epic = mk("feature", "[EPIC] G4 Combat")
    t = {
        "epic": epic,
        "c1": mk("bug", "Chase stalls", origin="agent_found", subject="mob-combat", epic=epic),
        "c2": mk("bug", "Archer LOS", origin="agent_found", subject="mob-combat", epic=epic,
                 priority="high"),
        "c3": mk("bug", "Old combat bug", origin="agent_found", subject="mob-combat", epic=epic),
        "u1": mk("bug", "Button clipped", origin="agent_found", subject="ui"),
        "n1": mk("bug", "No group", origin="agent_found"),
    }
    ticket_db.update_ticket(t["c3"], status="done")
    ticket_db.add_finding(t["c1"], "also on slopes")
    return t


def test_subject_and_epic_filters(grouped, monkeypatch, capsys):
    def ids(*argv):
        out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", *argv)
        return [line.split()[0] for line in out.splitlines() if line.startswith("ALPH-")]

    assert ids("--subject", "mob-combat") == [grouped["c2"], grouped["c1"]]      # open only, high first
    assert ids("--subject", "MOB-COMBAT", "--all") == [grouped["c2"], grouped["c1"], grouped["c3"]]
    assert ids("--subject", "none") == [grouped["epic"], grouped["n1"]]
    assert ids("--epic", grouped["epic"].lower()) == [grouped["c2"], grouped["c1"]]
    assert ids("--epic", "none", "--type", "bug") == [grouped["u1"], grouped["n1"]]


def test_group_by_subject(grouped, monkeypatch, capsys):
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--type", "bug",
              "--group-by", "subject", "--json")
    heads = [line for line in out.splitlines() if line.startswith("== ")]
    assert heads == [
        "== mob-combat — 3 ticket(s): 2 open, 1 done; 1 open finding(s) ==",
        "== ui — 1 ticket(s): 1 open ==",
        "== (no subject) — 1 ticket(s): 1 open ==",
    ]
    assert grouped["c3"] not in out.split("{")[0]          # done rows are not listed by default...
    assert "4 of 4 ticket(s) shown in 3 group(s) by subject" in out
    data = json.loads(out[out.index("{"):])
    assert [g["key"] for g in data["groups"]] == ["mob-combat", "ui", None]
    assert data["groups"][0]["counts"] == {"open": 2, "done": 1}
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--type", "bug",
              "--group-by", "subject", "--all")
    assert grouped["c3"] in out                            # ...and are with --all
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--type", "bug",
              "--group-by", "subject", "--limit", "3")
    assert out.splitlines()[0].startswith("!! TRUNCATED: showing 3 of 4")


def test_group_by_epic_names_the_epic(grouped, monkeypatch, capsys):
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--type", "bug",
              "--group-by", "epic")
    heads = [line for line in out.splitlines() if line.startswith("== ")]
    assert heads == [
        f"== {grouped['epic']} [EPIC] G4 Combat [open] — 3 ticket(s): 2 open, 1 done; "
        f"1 open finding(s) ==",
        "== (no epic) — 2 ticket(s): 2 open ==",
    ]


def test_epics_listing(grouped, monkeypatch, capsys):
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--epics", "--json")
    lines = out.splitlines()
    assert lines[0].split() == ["Epic", "Status", "Linked", "open", "prog", "blk", "pend", "done",
                                "wont", "F.open", "Title"]
    assert lines[2].split()[:10] == [grouped["epic"], "open", "3", "2", "0", "0", "0", "1", "0", "1"]
    assert "[EPIC] G4 Combat" in lines[2] and "1 epic(s)" in out
    data = json.loads(out[out.index("{"):])
    assert data["epics"][0]["counts"] == {"open": 2, "done": 1}
    # a merged member no longer counts
    ticket_db.merge_ticket(grouped["c1"], grouped["c2"])
    out = run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--epics")
    # ...and its finding travelled with it: c2 now holds the merge finding and the moved one
    assert out.splitlines()[2].split()[:10] == [grouped["epic"], "open", "2", "1", "0", "0", "0",
                                                "1", "0", "2"]


def test_epics_listing_empty(fake_projects, monkeypatch, capsys):
    mk()
    assert "(no epics" in run(ticket_list, monkeypatch, capsys, "--target", "alpha", "--epics")


def test_all_projects_carries_the_new_filters(two_projects, monkeypatch, capsys):
    a = ticket_db.create_ticket("bug", "alpha bug", target="alpha", origin="agent_found",
                                subject="mob-combat", priority="low")["id"]
    b = ticket_db.create_ticket("bug", "beta bug", target="beta", origin="agent_found",
                                subject="mob-combat", priority="high")["id"]
    ticket_db.create_ticket("bug", "beta other", target="beta", origin="agent_found", subject="ui")
    out = run(ticket_list, monkeypatch, capsys, "--all-projects", "--subject", "mob-combat")
    assert a in out and b in out and "2 of 2 ticket(s) shown" in out
    out = run(ticket_list, monkeypatch, capsys, "--all-projects", "--next", "1")
    assert b in out and a not in out and out.startswith("NEXT 1 of 3 open bug ticket(s)")
    out = run(ticket_list, monkeypatch, capsys, "--all-projects", "--group-by", "subject")
    assert "== mob-combat — 2 ticket(s): 2 open ==" in out


# ── checklist scaffold: accepted limits ─────────────────────────────────────

def test_checklist_scaffold_lists_accepted_limits(fake_projects, on_branch, capsys):
    root = fake_projects["proj_dir"]
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    on_branch("alpha-branch")
    tid = mk("feature", "Chase fix", user_facing=True)
    ticket_db.add_finding(tid, "Chase also stalls on slopes")
    ticket_db.resolve_finding(tid, 1, "accepted_limit", note="slopes over 40 degrees still stall")
    ticket_db.add_finding(tid, "fixed thing")
    ticket_db.resolve_finding(tid, 2, "fixed")
    assert checklist_new.main(["--feature", "chase-fix", "--ticket", tid]) == 0
    text = (root / get(tid)["checklist"]).read_text(encoding="utf-8")
    limits = text.split("## Known limits")[1].split("## Dev command appendix")[0]
    assert (f"- Accepted limit ({tid} F1): Chase also stalls on slopes — "
            f"slopes over 40 degrees still stall") in limits
    assert "fixed thing" not in text
    assert "- <what this checklist does not cover" in limits   # the template line stays


# ── simplex CLI wiring ──────────────────────────────────────────────────────

def test_simplex_ticket_merge_is_wired(fake_projects, capsys):
    from simplex_cli import cli
    assert cli.COMMANDS[("ticket", "merge")] == ("tickets.ticket_merge", [])
    parent, child = mk(title="Parent"), mk(title="Child")
    assert cli.main(["ticket", "merge", child, "--into", parent, "--reason", "one piece"]) == 0
    assert f"OK {child} merged into {parent} as finding F1 (open)" in capsys.readouterr().out
    assert get(child)["merged_into"] == parent
    assert cli.main(["ticket", "merge", child, "--into", parent]) == 1
    assert "already merged" in capsys.readouterr().out
    assert cli.main(["ticket", "update", "--id", parent, "--resolve-finding", "1", "--as", "fixed"]) == 0
    assert cli.main(["ticket", "list", "--target", "alpha", "--next", "5"]) == 0
