import sqlite3
import sys
from pathlib import Path

import pytest

from tickets import ticket_db

# The ticket CLIs use script-mode imports (`from ticket_db import ...`); recreate
# that environment the way tests/test_ticket_list.py does. hook_state is the
# top-level module ticket_db's guard logging falls back to — imported here so
# conftest's isolation reaches it before any test logs a guard decision.
SKILLS = Path(__file__).resolve().parents[1] / "src" / "utils" / "agent_skills"
for d in (SKILLS / "tickets", SKILLS / "memory"):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import hook_state  # noqa: E402
import ticket_create  # noqa: E402
import ticket_update  # noqa: E402


def test_create_ticket_id_format_and_counter(fake_projects):
    r1 = ticket_db.create_ticket("task", "First", target="alpha")
    r2 = ticket_db.create_ticket("bug", "Second", target="alpha")
    assert r1["success"] and r2["success"]
    assert r1["id"] == "ALPH-T9-001"
    assert r2["id"] == "ALPH-T9-002"
    assert r1["ticket"]["project"] == "alpha"
    assert r1["ticket"]["status"] == "open"


def test_id_number_grows_past_999(fake_projects):
    # :03d is a minimum width, not a cap — 999 rolls over to a 4-digit id
    conn = ticket_db.get_connection(target="alpha")
    conn.execute("UPDATE ticket_counter SET next_num = 999 WHERE id = 1")
    conn.commit()
    conn.close()
    r1 = ticket_db.create_ticket("task", "Last 3-digit", target="alpha")
    r2 = ticket_db.create_ticket("task", "First 4-digit", target="alpha")
    assert r1["id"] == "ALPH-T9-999"
    assert r2["id"] == "ALPH-T9-1000"
    # 4-digit id round-trips through prefix routing and updates
    got = ticket_db.get_ticket("ALPH-T9-1000")
    assert got["success"] and got["ticket"]["title"] == "First 4-digit"
    done = ticket_db.update_ticket("ALPH-T9-1000", status="done")
    assert done["success"] and done["ticket"]["resolved_at"] is not None


def test_create_rejects_invalid_type_and_priority(fake_projects):
    assert not ticket_db.create_ticket("chore", "X", target="alpha")["success"]
    assert not ticket_db.create_ticket("task", "X", priority="urgent", target="alpha")["success"]


def test_create_unknown_target_fails_cleanly(fake_projects):
    r = ticket_db.create_ticket("task", "X", target="ghost")
    assert r["success"] is False
    assert "Unknown project target" in r["error"]


def test_create_without_machine_id_fails_cleanly(fake_projects, monkeypatch):
    # No `machine:` key → _next_id raises RuntimeError; create_ticket must
    # return the guidance as a clean error, not leak a traceback (SIMP-D2-034)
    import textwrap
    import project_resolver
    fake_projects["yaml"].write_text(textwrap.dedent(f"""\
        projects:
          alpha:
            path: {fake_projects['proj_dir']}
            ref_file: CLAUDE.md.ref
            ticket_prefix: ALPH
            branch: alpha-branch
    """))
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    monkeypatch.setattr(project_resolver, "_machine_cache", ...)
    r = ticket_db.create_ticket("task", "X", target="alpha")
    assert r["success"] is False
    assert "machine" in r["error"].lower()


def test_update_sets_and_clears_resolved_at(fake_projects):
    tid = ticket_db.create_ticket("task", "Lifecycle", target="alpha")["id"]
    done = ticket_db.update_ticket(tid, target="alpha", status="done")
    assert done["ticket"]["resolved_at"] is not None
    reopened = ticket_db.update_ticket(tid, target="alpha", status="open")
    assert reopened["ticket"]["resolved_at"] is None


def test_update_rejects_invalid_status(fake_projects):
    tid = ticket_db.create_ticket("task", "X", target="alpha")["id"]
    r = ticket_db.update_ticket(tid, target="alpha", status="finished")
    assert r["success"] is False


def test_update_missing_ticket(fake_projects):
    r = ticket_db.update_ticket("ALPH-T9-999", target="alpha", status="done")
    assert r["success"] is False and "not found" in r["error"]


def test_get_ticket_routes_by_prefix(fake_projects):
    tid = ticket_db.create_ticket("task", "Routed", target="alpha")["id"]
    # No explicit target: must infer 'alpha' from the ALPH prefix
    r = ticket_db.get_ticket(tid)
    assert r["success"] and r["ticket"]["title"] == "Routed"


def test_append_note_accumulates(fake_projects):
    tid = ticket_db.create_ticket("task", "Notes", target="alpha")["id"]
    ticket_db.append_note(tid, "first", target="alpha")
    r = ticket_db.append_note(tid, "second", target="alpha")
    notes = r["ticket"]["notes"]
    assert "first" in notes and "second" in notes
    assert notes.index("first") < notes.index("second")


def test_list_defaults_to_open_and_filters(fake_projects):
    a = ticket_db.create_ticket("task", "Open one", target="alpha")["id"]
    # origin declared: a NULL-origin bug is closure-guarded (SIMP-D2-063) and
    # could not be closed without user confirmation — not this test's subject
    b = ticket_db.create_ticket("bug", "Closed one", target="alpha",
                                origin="agent_found")["id"]
    ticket_db.update_ticket(b, target="alpha", status="done")
    r = ticket_db.list_tickets(target="alpha")
    ids = {t["id"] for t in r["tickets"]}
    assert a in ids and b not in ids
    r_all = ticket_db.list_tickets(target="alpha", show_all=True)
    assert {a, b} <= {t["id"] for t in r_all["tickets"]}


def test_list_orders_by_priority(fake_projects):
    lo = ticket_db.create_ticket("task", "low", priority="low", target="alpha")["id"]
    crit = ticket_db.create_ticket("task", "crit", priority="critical", target="alpha")["id"]
    r = ticket_db.list_tickets(target="alpha")
    ids = [t["id"] for t in r["tickets"]]
    assert ids.index(crit) < ids.index(lo)


def test_find_similar_tickets_flags_reworded_and_reordered_titles(fake_projects):
    ticket_db.create_ticket(
        "bug", "subconscious_autotune: --reject silently ignored when combined with --approve",
        target="alpha", origin="agent_found")
    ticket_db.create_ticket("task", "Completely unrelated cleanup of the README", target="alpha")
    hits = ticket_db.find_similar_tickets(
        "subconscious_autotune --reject is ignored silently when combined with --approve in one call",
        target="alpha")
    assert [h["id"] for h in hits] == ["ALPH-T9-001"]
    assert hits[0]["status"] == "open" and hits[0]["score"] >= 0.6
    assert ticket_db.find_similar_tickets("Something entirely different about deploys",
                                          target="alpha") == []
    assert ticket_db.find_similar_tickets("", target="alpha") == []


def test_find_similar_tickets_never_raises(fake_projects, monkeypatch):
    def boom(**kw):
        raise RuntimeError("boom")
    monkeypatch.setattr(ticket_db, "get_connection", boom)
    assert ticket_db.find_similar_tickets("anything at all", target="alpha") == []


# ── SIMP-D2-157: the 'consideration' type ───────────────────────────────────
# A problem seen on placeholder content that may still apply once real content
# replaces it. Schema v5 adds the type to the tickets CHECK (a table rebuild);
# a consideration always carries the subject naming its placeholder; a
# user-reported bug leaves 'bug' only on the user's word.

# A frozen level-4 file, as migration 4 leaves it: every type, every status
# (merged included), findings, every index.
V4_SQL = """
CREATE TABLE tickets (
    id TEXT PRIMARY KEY,
    ticket_type TEXT NOT NULL CHECK(ticket_type IN ('bug', 'feature', 'task', 'improvement', 'documentation')),
    status TEXT DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'blocked', 'pending_user_verification', 'done', 'wont_fix', 'merged')),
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
    split_from TEXT,
    user_facing INTEGER NOT NULL DEFAULT 0,
    checklist TEXT,
    subject TEXT,
    epic TEXT,
    merged_into TEXT
);
CREATE TABLE ticket_counter (id INTEGER PRIMARY KEY CHECK (id = 1), next_num INTEGER DEFAULT 1);
INSERT INTO ticket_counter (id, next_num) VALUES (1, 11);
CREATE TABLE ticket_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    text TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'open' CHECK(state IN ('open', 'fixed', 'accepted_limit', 'wont_fix', 'moved')),
    found_by TEXT,
    moved_to TEXT,
    merged_ticket TEXT,
    merged_status TEXT,
    moved_from TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT,
    resolution_note TEXT,
    UNIQUE(ticket_id, seq)
);
CREATE INDEX idx_tickets_status ON tickets(status);
CREATE INDEX idx_tickets_type ON tickets(ticket_type);
CREATE INDEX idx_tickets_project ON tickets(project);
CREATE INDEX idx_tickets_priority ON tickets(priority);
CREATE INDEX idx_tickets_split_from ON tickets(split_from);
CREATE INDEX idx_tickets_subject ON tickets(subject);
CREATE INDEX idx_tickets_epic ON tickets(epic);
CREATE INDEX idx_tickets_merged_into ON tickets(merged_into);
CREATE INDEX idx_findings_merged_ticket ON ticket_findings(merged_ticket);
INSERT INTO tickets (id, ticket_type, status, priority, title, description, project, notes, origin,
                     split_from, user_facing, checklist, subject, epic, merged_into,
                     created_at, updated_at, resolved_at) VALUES
 ('ALPH-T9-001', 'bug', 'open', 'high', 'Open user bug', 'desc one', 'alpha', NULL, 'user_report',
  NULL, 0, NULL, 'mob-combat', NULL, NULL, '2026-01-01 10:00:00', '2026-01-01 10:00:00', NULL),
 ('ALPH-T9-002', 'bug', 'in_progress', 'critical', 'Split bug', 'desc two', 'alpha',
  '[2026-01-02 09:00:00] a note', 'agent_found', 'ALPH-T9-001', 0, NULL, 'mob-combat', 'ALPH-T9-004',
  NULL, '2026-01-02 10:00:00', '2026-01-02 11:00:00', NULL),
 ('ALPH-T9-003', 'feature', 'blocked', 'low', 'Blocked feature', NULL, 'alpha', NULL, NULL,
  NULL, 0, NULL, NULL, NULL, NULL, '2026-01-03 10:00:00', '2026-01-03 10:00:00', NULL),
 ('ALPH-T9-004', 'task', 'pending_user_verification', 'medium', 'Parked task', 'd', 'alpha', NULL,
  NULL, NULL, 1, 'testing/2026-01-04/01-2026-01-04_x-manual-tests.md', NULL, NULL, NULL,
  '2026-01-04 10:00:00', '2026-01-04 10:00:00', NULL),
 ('ALPH-T9-005', 'improvement', 'done', 'medium', 'Done improvement', 'd', 'alpha', NULL, NULL,
  NULL, 0, NULL, NULL, NULL, NULL, '2026-01-05 10:00:00', '2026-01-06 10:00:00', '2026-01-06 10:00:00'),
 ('ALPH-T9-006', 'documentation', 'wont_fix', 'low', 'Declined docs', 'd', 'alpha', NULL, NULL,
  NULL, 0, NULL, NULL, NULL, NULL, '2026-01-06 10:00:00', '2026-01-07 10:00:00', '2026-01-07 10:00:00'),
 ('ALPH-T9-007', 'task', 'merged', 'medium', 'Folded task', 'folded text', 'alpha',
  '[2026-01-08 09:00:00] MERGED into ALPH-T9-002 as finding F1 (was open).', NULL,
  NULL, 0, NULL, 'mob-combat', NULL, 'ALPH-T9-002', '2026-01-07 10:00:00', '2026-01-08 09:00:00', NULL),
 ('ALPH-T9-008', 'bug', 'open', 'high', 'Legacy null-origin bug', 'd', 'alpha', NULL, NULL,
  NULL, 0, NULL, NULL, NULL, NULL, '2026-01-08 10:00:00', '2026-01-08 10:00:00', NULL),
 ('ALPH-T9-009', 'improvement', 'open', 'low', 'Open improvement', 'd', 'alpha', NULL, NULL,
  NULL, 0, NULL, 'placeholder-mobs', NULL, NULL, '2026-01-09 10:00:00', '2026-01-09 10:00:00', NULL),
 ('ALPH-T9-010', 'documentation', 'in_progress', 'medium', 'Docs under way', 'd', 'alpha', NULL, NULL,
  NULL, 0, NULL, NULL, NULL, NULL, '2026-01-10 10:00:00', '2026-01-10 10:00:00', NULL);
INSERT INTO ticket_findings (ticket_id, seq, text, state, found_by, merged_ticket, merged_status,
                             created_at, resolved_at, resolution_note) VALUES
 ('ALPH-T9-002', 1, '[merged ALPH-T9-007] Folded task', 'open', NULL, 'ALPH-T9-007', 'open',
  '2026-01-08 09:00:00', NULL, NULL),
 ('ALPH-T9-002', 2, 'Chase also stalls on slopes', 'open', 'reviewer', NULL, NULL,
  '2026-01-08 09:30:00', NULL, NULL),
 ('ALPH-T9-001', 1, 'Side measurement', 'fixed', 'verifier', NULL, NULL,
  '2026-01-01 11:00:00', '2026-01-01 12:00:00', 'fixed in the same change');
PRAGMA user_version = 4;
"""
V4_COLUMNS = ("id, ticket_type, status, priority, title, description, project, how_discovered, "
              "created_at, updated_at, resolved_at, notes, origin, split_from, user_facing, "
              "checklist, subject, epic, merged_into")
TICKET_INDEXES = {"idx_tickets_status", "idx_tickets_type", "idx_tickets_project",
                  "idx_tickets_priority", "idx_tickets_split_from", "idx_tickets_subject",
                  "idx_tickets_epic", "idx_tickets_merged_into", "idx_findings_merged_ticket"}


def _db_path(fake_projects) -> Path:
    return fake_projects["proj_dir"] / "database" / "tickets.db"


def _raw(path: Path, sql: str, params=()):
    con = sqlite3.connect(path)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def _v4_db(path: Path) -> dict:
    """Build the level-4 file; returns what must survive migration 5."""
    con = sqlite3.connect(path)
    con.executescript(V4_SQL)
    con.commit()
    con.close()
    return _snapshot(path)


def _snapshot(path: Path) -> dict:
    return {
        "tickets": _raw(path, f"SELECT {V4_COLUMNS} FROM tickets ORDER BY rowid"),
        "findings": _raw(path, "SELECT * FROM ticket_findings ORDER BY id"),
        "counter": _raw(path, "SELECT next_num FROM ticket_counter"),
        "columns": [r[1] for r in _raw(path, "PRAGMA table_info(tickets)")],
        "indexes": {r[0] for r in _raw(path, "SELECT name FROM sqlite_master WHERE type='index' "
                                             "AND name NOT LIKE 'sqlite_%'")},
    }


def _plus_size(snapshot: dict) -> dict:
    """What a level-4 snapshot looks like once migrations 6 and 7 have run on
    top of 5: the same rows, findings, counter and indexes, and two more
    columns, size (SIMP-D1-200) and fast_base (SIMP-D1-208), added last."""
    return {**snapshot, "columns": snapshot["columns"] + ["size", "fast_base"]}


def _tickets_ddl(path: Path) -> str:
    return _raw(path, "SELECT sql FROM sqlite_master WHERE type='table' AND name='tickets'")[0][0]


def test_migration_5_keeps_every_row_finding_and_index(fake_projects):
    path = _db_path(fake_projects)
    before = _v4_db(path)
    assert len(before["tickets"]) == 10 and len(before["findings"]) == 3
    assert {r[1] for r in before["tickets"]} == set(ticket_db.VALID_TYPES) - {"consideration"}
    assert {r[2] for r in before["tickets"]} == set(ticket_db.LIST_STATUSES)
    assert before["indexes"] == TICKET_INDEXES
    assert "'consideration'" not in _tickets_ddl(path)

    ticket_db.get_connection(target="alpha").close()  # runs migrations 5, 6 and 7

    assert _raw(path, "PRAGMA user_version") == [(7,)]
    assert _snapshot(path) == _plus_size(before)   # rows in order, findings, counter, columns, indexes
    assert "'consideration'" in _tickets_ddl(path)
    assert "tickets_v4" not in {r[0] for r in _raw(path, "SELECT name FROM sqlite_master")}
    assert _raw(path, "PRAGMA integrity_check") == [("ok",)]
    # the read model still joins: the merged ticket points at its finding
    merged = ticket_db.get_ticket("ALPH-T9-007")["ticket"]
    assert merged["status"] == "merged" and merged["merged_finding"] == {
        "ticket_id": "ALPH-T9-002", "seq": 1}
    # the rebuilt CHECK takes the new type, and the counter carried on
    r = ticket_db.create_ticket("consideration", "Seen on the stand-in mob", target="alpha",
                                subject="placeholder-mobs")
    assert r["success"] is True and r["id"] == "ALPH-T9-011"


def test_migration_5_replay_is_a_no_op(fake_projects):
    """A second session that also read user_version 4 runs migration 5 after
    the first one committed: it must see the rebuilt table and not rebuild it."""
    path = _db_path(fake_projects)
    _v4_db(path)
    ticket_db.get_connection(target="alpha").close()
    ticket_db.create_ticket("consideration", "Kept across the replay", target="alpha",
                            subject="placeholder-mobs")
    after_first = _snapshot(path)
    rootpage = _raw(path, "SELECT rootpage FROM sqlite_master WHERE name='tickets'")
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA user_version = 4")
    con.commit()
    ticket_db._migration_5_consideration_type(con)
    con.close()
    assert _snapshot(path) == after_first
    assert len(after_first["tickets"]) == 11
    # same table, not a second rebuild
    assert _raw(path, "SELECT rootpage FROM sqlite_master WHERE name='tickets'") == rootpage
    # and a whole second connection (version back at 4) lands on 7 without touching a row
    ticket_db.get_connection(target="alpha").close()
    assert _raw(path, "PRAGMA user_version") == [(7,)]
    assert _snapshot(path) == after_first


def test_migration_5_rolls_back_whole_rebuild_on_copy_failure(fake_projects, monkeypatch):
    path = _db_path(fake_projects)
    before = _v4_db(path)
    good = ticket_db._V5_COPY_SQL
    monkeypatch.setattr(ticket_db, "_V5_COPY_SQL", "INSERT INTO tickets SELECT * FROM no_such_table")
    with pytest.raises(sqlite3.OperationalError):
        ticket_db.get_connection(target="alpha")
    assert _raw(path, "PRAGMA user_version") == [(4,)]
    assert _snapshot(path) == before          # the v4 table, its rows and its indexes are back
    assert "'consideration'" not in _tickets_ddl(path)
    assert "tickets_v4" not in {r[0] for r in _raw(path, "SELECT name FROM sqlite_master")}
    # and the untouched DB migrates cleanly once the fault is gone
    monkeypatch.setattr(ticket_db, "_V5_COPY_SQL", good)
    ticket_db.get_connection(target="alpha").close()
    assert _raw(path, "PRAGMA user_version") == [(7,)]
    assert _snapshot(path) == _plus_size(before)


def test_migration_5_refuses_ambiguous_remnant(fake_projects):
    path = _db_path(fake_projects)
    before = _v4_db(path)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE tickets_v4 AS SELECT * FROM tickets WHERE 0")
    con.commit()
    con.close()
    with pytest.raises(RuntimeError, match="ambiguous"):
        ticket_db.get_connection(target="alpha")
    assert _raw(path, f"SELECT {V4_COLUMNS} FROM tickets ORDER BY rowid") == before["tickets"]
    assert _raw(path, "PRAGMA user_version") == [(4,)]


def test_fresh_db_lands_on_v7_and_accepts_the_type(fake_projects):
    conn = ticket_db.get_connection(target="alpha")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    conn.close()
    path = _db_path(fake_projects)
    assert version == 7
    assert "'consideration'" in _tickets_ddl(path)
    assert {r[0] for r in _raw(path, "SELECT name FROM sqlite_master WHERE type='index' "
                                     "AND name NOT LIKE 'sqlite_%'")} == TICKET_INDEXES
    r = ticket_db.create_ticket("consideration", "Clips through the stand-in", target="alpha",
                                subject="placeholder-mobs")
    assert r["success"] is True and r["ticket"]["ticket_type"] == "consideration"
    assert r["ticket"]["origin"] is None and r["ticket"]["subject"] == "placeholder-mobs"
    # the CHECK is still a CHECK
    con = sqlite3.connect(path)
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO tickets (id, ticket_type, title) VALUES ('ALPH-T9-900', 'chore', 'x')")
    con.close()


def test_level_4_code_still_reads_and_writes_a_level_5_db(fake_projects):
    """Rollout safety: a branch that has not merged this change runs level-4
    code on a file a newer branch already migrated. run_migrations with the
    first four steps, its column-naming INSERT, SELECT * and a status change
    on a consideration row must all work."""
    path = _db_path(fake_projects)
    c = ticket_db.create_ticket("consideration", "Waits on the mob model", target="alpha",
                                subject="placeholder-mobs")["id"]
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    from _common import run_migrations
    assert run_migrations(con, ticket_db.MIGRATIONS[:4]) == 7  # nothing replayed
    con.execute("INSERT INTO tickets (id, ticket_type, title, description, project, how_discovered, "
                "priority, origin, split_from, user_facing, subject, epic) VALUES "
                "('ALPH-T9-900', 'task', 'old code wrote me', '', 'alpha', 'x', 'low', NULL, NULL, 0, "
                "NULL, NULL)")
    con.execute("UPDATE tickets SET status = 'in_progress' WHERE id = ?", (c,))
    con.commit()
    row = dict(con.execute("SELECT * FROM tickets WHERE id = ?", (c,)).fetchone())
    con.close()
    assert row["ticket_type"] == "consideration" and row["status"] == "in_progress"
    assert ticket_db.get_ticket("ALPH-T9-900")["ticket"]["ticket_type"] == "task"


def test_doctor_names_the_dbs_still_awaiting_migration_5(fake_projects, tmp_path):
    """v5 adds no column, so doctor reads the type list out of the table's DDL."""
    import doctor
    _v4_db(_db_path(fake_projects))
    r = doctor.check_closure_guard(tmp_path)
    assert r["level"] == doctor.WARN and "awaiting migration: alpha" in r["detail"]
    ticket_db.get_connection(target="alpha").close()
    assert doctor.check_closure_guard(tmp_path)["level"] == doctor.OK


def test_doctor_names_the_dbs_still_awaiting_migration_6(fake_projects, tmp_path):
    """A v5 file (no size column, SIMP-D1-200) is not current until migration 6 runs."""
    import doctor
    from _common import run_migrations
    con = sqlite3.connect(_db_path(fake_projects))
    con.row_factory = sqlite3.Row
    assert run_migrations(con, ticket_db.MIGRATIONS[:5]) == 5
    con.close()
    r = doctor.check_closure_guard(tmp_path)
    assert r["level"] == doctor.WARN and "awaiting migration: alpha" in r["detail"]
    assert r["detail"].startswith("v7 schema (")
    ticket_db.get_connection(target="alpha").close()
    r = doctor.check_closure_guard(tmp_path)
    assert r["level"] == doctor.OK and r["detail"].endswith("consideration type, size, fast_base): alpha")


def test_ticket_migrate_builds_its_tables_through_the_versioned_migrations(tmp_path):
    """The historical migrate tool no longer carries its own CREATE TABLE."""
    from tickets import ticket_migrate
    path = tmp_path / "made-by-migrate.db"
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    ticket_migrate.init_db(con)
    con.execute("INSERT INTO tickets (id, ticket_type, title, subject) VALUES "
                "('X-T9-001', 'consideration', 't', 'placeholder-mobs')")
    con.commit()
    con.close()
    assert _raw(path, "PRAGMA user_version") == [(7,)]
    assert _raw(path, "SELECT next_num FROM ticket_counter") == [(1,)]


# ── create rule ─────────────────────────────────────────────────────────────

def test_consideration_needs_a_subject_and_no_origin(fake_projects):
    refused = ticket_db.create_ticket("consideration", "No placeholder named", target="alpha")
    assert refused["success"] is False
    assert "--subject" in refused["error"] and "placeholder" in refused["error"]
    assert ticket_db.list_tickets(target="alpha", show_all=True)["total"] == 0  # nothing minted
    assert ticket_db.create_ticket("consideration", "Blank", target="alpha",
                                   subject="none")["success"] is False
    ok = ticket_db.create_ticket("consideration", "Named", target="alpha",
                                 subject="placeholder-mobs")
    assert ok["success"] is True and ok["id"] == "ALPH-T9-001"   # the refusals took no number


def test_consideration_subject_is_given_not_inherited(fake_projects):
    """A subject inherited from --split-from names the parent's group, not a placeholder."""
    parent = ticket_db.create_ticket("bug", "Parent", target="alpha", origin="agent_found",
                                     subject="mob-combat")["id"]
    r = ticket_db.create_ticket("consideration", "Split off", target="alpha", split_from=parent)
    assert r["success"] is False and "--subject" in r["error"]
    r = ticket_db.create_ticket("consideration", "Split off", target="alpha", split_from=parent,
                                subject="placeholder-mobs")
    assert r["success"] is True and r["ticket"]["subject"] == "placeholder-mobs"
    assert r["ticket"]["split_from"] == parent


# ── CLI helpers ─────────────────────────────────────────────────────────────

def _cli(module, monkeypatch, capsys, *argv, exit_code=None):
    """Run a ticket CLI's main() with argv; returns stdout."""
    monkeypatch.setattr(sys, "argv", [f"{module.__name__}.py", *argv])
    if exit_code is None:
        module.main()
    else:
        with pytest.raises(SystemExit) as exc:
            module.main()
        assert exc.value.code == exit_code
    return capsys.readouterr().out


def _get(tid):
    return ticket_db.get_ticket(tid)["ticket"]


def test_cli_create_consideration_refused_without_subject(fake_projects, monkeypatch, capsys):
    out = _cli(ticket_create, monkeypatch, capsys, "--type", "consideration", "--title", "X",
               "--target", "alpha", exit_code=1)
    assert out.startswith("ERROR A consideration needs --subject")
    assert "--subject placeholder-mobs" in out
    assert ticket_db.list_tickets(target="alpha", show_all=True)["total"] == 0
    # with the subject it is created, and --origin is not asked for
    out = _cli(ticket_create, monkeypatch, capsys, "--type", "consideration", "--title", "X",
               "--target", "alpha", "--subject", "placeholder-mobs")
    assert "OK ALPH-T9-001 created" in out
    assert _get("ALPH-T9-001")["ticket_type"] == "consideration"
    # bugs keep their rule
    out = _cli(ticket_create, monkeypatch, capsys, "--type", "bug", "--title", "Y",
               "--target", "alpha", exit_code=1)
    assert out.startswith("ERROR --origin is required for bug tickets")


# ── re-type ─────────────────────────────────────────────────────────────────

def test_retype_to_consideration_needs_a_subject(fake_projects):
    tid = ticket_db.create_ticket("task", "Was a task", target="alpha")["id"]
    before = _get(tid)
    r = ticket_db.update_ticket(tid, ticket_type="consideration")
    assert r["success"] is False and "--subject" in r["error"] and tid in r["error"]
    assert _get(tid) == before                       # type, notes, updated_at untouched
    # the subject given in the same call counts
    r = ticket_db.update_ticket(tid, ticket_type="consideration", subject="placeholder-mobs")
    assert r["success"] is True and r["retyped"] == {"from": "task", "to": "consideration"}
    t = _get(tid)
    assert (t["ticket_type"], t["subject"]) == ("consideration", "placeholder-mobs")
    assert t["notes"].endswith("] Re-typed task -> consideration")
    # so does one the ticket already has
    other = ticket_db.create_ticket("improvement", "Grouped", target="alpha",
                                    subject="placeholder-scene")["id"]
    assert ticket_db.update_ticket(other, ticket_type="consideration")["success"] is True
    assert _get(other)["notes"].endswith("] Re-typed improvement -> consideration")


def test_retype_refused_on_a_merged_ticket(fake_projects):
    parent = ticket_db.create_ticket("task", "Parent", target="alpha")["id"]
    child = ticket_db.create_ticket("task", "Child", target="alpha", subject="placeholder-mobs")["id"]
    assert ticket_db.merge_ticket(child, parent)["success"] is True
    before = _get(child)
    r = ticket_db.update_ticket(child, ticket_type="consideration")
    assert r["success"] is False and f"merged into {parent}" in r["error"]
    assert _get(child) == before


@pytest.mark.parametrize("origin", ["user_report", None])
def test_retype_of_a_user_reported_bug_needs_the_users_word(fake_projects, tmp_path,
                                                            monkeypatch, origin):
    """origin user_report, and the NULL-origin bug the closure guard treats the same."""
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    tid =ticket_db.create_ticket("bug", "User's symptom", target="alpha", origin=origin,
                                  subject="placeholder-mobs")["id"]
    before = _get(tid)
    for new_type in ("consideration", "task"):
        r = ticket_db.update_ticket(tid, ticket_type=new_type)
        assert r["success"] is False
        assert r["error"].startswith(f"[closure-guard] {tid} is a user-reported bug")
        assert "--user-confirmed" in r["error"] and f"'{new_type}'" in r["error"]
    assert ticket_db.update_ticket(tid, ticket_type="consideration",
                                   user_confirmed="   ")["success"] is False
    assert _get(tid) == before
    r = ticket_db.update_ticket(tid, ticket_type="consideration",
                                user_confirmed="that only happens with the test mob, park it")
    assert r["success"] is True
    notes = _get(tid)["notes"]
    assert "] Re-typed bug -> consideration" in notes
    assert ('RE-TYPE CONFIRMED BY USER (verbatim): "that only happens with the test mob, park it"'
            in notes)
    con = sqlite3.connect(tmp_path / "hooks.db")
    events = con.execute("SELECT outcome, reason FROM hook_events WHERE hook = 'closure_guard' "
                         "ORDER BY rowid").fetchall()
    con.close()
    assert events == [("denied", "retype:consideration"), ("denied", "retype:task"),
                      ("denied", "retype:consideration"), ("allowed", "retype:consideration")]


def test_retype_keeps_a_user_report_under_rule_1(fake_projects):
    """The origin travels with the ticket: re-typed on the user's word, it still
    closes only on the user's word."""
    tid = ticket_db.create_ticket("bug", "User's symptom", target="alpha", origin="user_report",
                                  subject="placeholder-mobs")["id"]
    ticket_db.update_ticket(tid, ticket_type="consideration", user_confirmed="park it")
    r = ticket_db.update_ticket(tid, status="wont_fix")
    assert r["success"] is False and "[closure-guard]" in r["error"]


def test_retype_of_an_agent_found_bug_needs_no_confirmation(fake_projects):
    tid = ticket_db.create_ticket("bug", "Agent found", target="alpha", origin="agent_found",
                                  subject="placeholder-mobs")["id"]
    assert ticket_db.update_ticket(tid, ticket_type="consideration")["success"] is True
    t = _get(tid)
    assert t["ticket_type"] == "consideration" and "CONFIRMED BY USER" not in t["notes"]
    # ...and back, once the placeholder is replaced and it still applies
    r = ticket_db.update_ticket(tid, ticket_type="bug")
    assert r["success"] is True and "warning" not in r
    assert _get(tid)["notes"].endswith("] Re-typed consideration -> bug")


def test_retype_to_bug_without_an_origin_warns(fake_projects):
    tid = ticket_db.create_ticket("consideration", "No origin", target="alpha",
                                  subject="placeholder-mobs")["id"]
    r = ticket_db.update_ticket(tid, ticket_type="bug")
    assert r["success"] is True and "no origin" in r["warning"]
    assert ticket_db.update_ticket(tid, status="done")["success"] is False  # rule 1, fail-safe


def test_retype_rejects_an_unknown_type_and_a_same_type_no_op(fake_projects):
    tid = ticket_db.create_ticket("task", "T", target="alpha")["id"]
    before = _get(tid)
    assert "Invalid type" in ticket_db.update_ticket(tid, ticket_type="chore")["error"]
    r = ticket_db.update_ticket(tid, ticket_type="task")
    assert r["success"] is False and r["error"] == f"{tid} is already a task — nothing to update"
    assert _get(tid) == before
    # the same type beside a real change: the change lands, no re-type note
    r = ticket_db.update_ticket(tid, ticket_type="task", priority="high")
    assert r["success"] is True and "retyped" not in r
    assert _get(tid)["priority"] == "high" and _get(tid)["notes"] is None


def test_a_consideration_keeps_its_subject(fake_projects):
    tid = ticket_db.create_ticket("consideration", "C", target="alpha",
                                  subject="placeholder-mobs")["id"]
    r = ticket_db.update_ticket(tid, subject="none")
    assert r["success"] is False and "cannot be cleared" in r["error"]
    assert _get(tid)["subject"] == "placeholder-mobs"
    assert ticket_db.update_ticket(tid, subject="placeholder-scene")["success"] is True
    # leaving the type may drop the placeholder in the same call
    assert ticket_db.update_ticket(tid, ticket_type="task", subject="none")["success"] is True
    t = _get(tid)
    assert (t["ticket_type"], t["subject"]) == ("task", None)


def test_cli_retype_prints_the_change_and_orders_the_note_after_it(fake_projects, monkeypatch,
                                                                    capsys):
    tid = ticket_db.create_ticket("bug", "Agent found", target="alpha", origin="agent_found")["id"]
    out = _cli(ticket_update, monkeypatch, capsys, "--id", tid, "--type", "consideration",
               "--subject", "placeholder-mobs", "--note", "seen in the test scene only so far")
    assert f"OK {tid} re-typed bug -> consideration" in out and f"OK {tid} updated" in out
    notes = _get(tid)["notes"]
    assert notes.index("Re-typed bug -> consideration") < notes.index("seen in the test scene")


def test_cli_retype_denial_keeps_the_finding_and_leaves_fields_and_notes(fake_projects,
                                                                         monkeypatch, capsys):
    """Ordering rule: finding steps, then field updates, then --note."""
    tid = ticket_db.create_ticket("bug", "User's symptom", target="alpha",
                                  origin="user_report")["id"]
    out = _cli(ticket_update, monkeypatch, capsys, "--id", tid, "--finding", "also at night",
               "--type", "consideration", "--subject", "placeholder-mobs", "--priority", "low",
               "--note", "must not land", exit_code=1)
    assert f"OK {tid} finding F1 added (open)" in out
    assert f"ERROR [closure-guard] {tid} is a user-reported bug" in out
    t = _get(tid)
    assert (t["ticket_type"], t["subject"], t["priority"], t["notes"]) == ("bug", None, "medium", None)
    assert [f["text"] for f in t["findings"]] == ["also at night"]
    # the missing-subject refusal behaves the same way
    out = _cli(ticket_update, monkeypatch, capsys, "--id", tid, "--type", "consideration",
               "--user-confirmed", "park it", "--note", "must not land either", exit_code=1)
    assert f"ERROR {tid} has no subject" in out
    assert (_get(tid)["ticket_type"], _get(tid)["notes"]) == ("bug", None)
    # with the user's words and the placeholder named, it goes through
    out = _cli(ticket_update, monkeypatch, capsys, "--id", tid, "--type", "consideration",
               "--subject", "placeholder-mobs", "--user-confirmed", "park it")
    assert f"OK {tid} re-typed bug -> consideration" in out


# ── size track (SIMP-D1-200) ────────────────────────────────────────────────

def test_size_is_stored_upper_case_and_an_invalid_one_is_refused(fake_projects):
    r = ticket_db.create_ticket("task", "Sized", target="alpha", size="m")
    assert r["success"] is True and r["ticket"]["size"] == "M"
    assert ticket_db.create_ticket("task", "Unsized", target="alpha")["ticket"]["size"] is None
    bad = ticket_db.create_ticket("task", "Huge", target="alpha", size="XL")
    assert bad["success"] is False and "Invalid size 'XL'" in bad["error"]
    assert ticket_db.list_tickets(target="alpha", show_all=True)["total"] == 2


def test_update_sets_normalises_and_clears_the_size(fake_projects):
    tid = ticket_db.create_ticket("task", "Grows", target="alpha")["id"]
    assert ticket_db.update_ticket(tid, size="l")["ticket"]["size"] == "L"
    bad = ticket_db.update_ticket(tid, size="medium")
    assert bad["success"] is False and "Invalid size 'medium'" in bad["error"]
    assert _get(tid)["size"] == "L"
    for clear in ("none", ""):
        assert ticket_db.update_ticket(tid, size="S")["ticket"]["size"] == "S"
        assert ticket_db.update_ticket(tid, size=clear)["ticket"]["size"] is None


def test_size_column_refuses_anything_but_s_m_l(fake_projects):
    tid = ticket_db.create_ticket("task", "X", target="alpha")["id"]
    conn = ticket_db.get_connection(target="alpha")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE tickets SET size = 'm' WHERE id = ?", (tid,))
    conn.close()


def test_migration_6_adds_size_to_a_v5_db_without_losing_anything(fake_projects):
    from _common import run_migrations
    db_path = fake_projects["proj_dir"] / "database" / "tickets.db"
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    assert run_migrations(con, ticket_db.MIGRATIONS[:5]) == 5
    con.execute("INSERT INTO tickets (id, ticket_type, status, title, subject, user_facing) "
                "VALUES ('ALPH-T9-001', 'bug', 'done', 'Old one', 'mob-combat', 1)")
    con.execute("UPDATE ticket_counter SET next_num = 2 WHERE id = 1")
    con.commit()
    before = dict(con.execute("SELECT * FROM tickets").fetchone())
    con.close()
    conn = ticket_db.get_connection(target="alpha")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 7
    after = dict(conn.execute("SELECT * FROM tickets").fetchone())
    conn.close()
    assert after == {**before, "size": None, "fast_base": None}
    # rerunning the step is a no-op (a crash before the version bump)
    con = sqlite3.connect(db_path)
    ticket_db._migration_6_size(con)
    con.close()
    assert ticket_db.create_ticket("task", "New", target="alpha", size="S")["id"] == "ALPH-T9-002"


def test_a_promoted_finding_gets_no_size(fake_projects):
    tid = ticket_db.create_ticket("task", "Sized parent", target="alpha", size="L")["id"]
    ticket_db.add_finding(tid, "Something else entirely")
    new_id = ticket_db.promote_finding(tid, 1)["new_id"]
    assert _get(new_id)["size"] is None and _get(tid)["size"] == "L"


def test_cli_size_flags(fake_projects, monkeypatch, capsys):
    out = _cli(ticket_create, monkeypatch, capsys, "--type", "task", "--title", "Via CLI",
               "--target", "alpha", "--size", "m")
    assert "OK ALPH-T9-001 created" in out and _get("ALPH-T9-001")["size"] == "M"
    monkeypatch.setattr(sys, "argv", ["ticket_create.py", "--type", "task", "--title", "Bad",
                                      "--target", "alpha", "--size", "XL"])
    with pytest.raises(SystemExit) as exc:
        ticket_create.main()
    assert exc.value.code == 2 and "invalid choice: 'XL'" in capsys.readouterr().err
    assert ticket_db.list_tickets(target="alpha", show_all=True)["total"] == 1
    out = _cli(ticket_update, monkeypatch, capsys, "--id", "ALPH-T9-001", "--size", "l")
    assert "OK ALPH-T9-001 updated" in out and _get("ALPH-T9-001")["size"] == "L"
    _cli(ticket_update, monkeypatch, capsys, "--id", "ALPH-T9-001", "--size", "huge",
         exit_code=2)
    assert _get("ALPH-T9-001")["size"] == "L"
    _cli(ticket_update, monkeypatch, capsys, "--id", "ALPH-T9-001", "--size", "none")
    assert _get("ALPH-T9-001")["size"] is None


def test_ticket_read_prints_the_size(fake_projects):
    import ticket_read
    assert "Size:     M" in ticket_read.format_ticket({"id": "X", "status": "open", "size": "M"})
    assert "Size:     L" in ticket_read.format_ticket({"id": "X", "status": "done", "size": "L"})
    for status in ("open", "in_progress", "blocked", "pending_user_verification"):
        assert "Size:     not set" in ticket_read.format_ticket({"id": "X", "status": status})
    for status in ("done", "wont_fix", "merged"):
        assert "Size:" not in ticket_read.format_ticket({"id": "X", "status": status})


# ── fast mark (SIMP-D1-208) ─────────────────────────────────────────────────

SHA = "3f9c2ab"


def test_migration_7_adds_fast_base_to_a_v6_db_without_losing_anything(fake_projects):
    from _common import run_migrations
    db_path = fake_projects["proj_dir"] / "database" / "tickets.db"
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    assert run_migrations(con, ticket_db.MIGRATIONS[:6]) == 6
    assert "fast_base" not in {r[1] for r in con.execute("PRAGMA table_info(tickets)")}
    con.execute("INSERT INTO tickets (id, ticket_type, status, title, subject, size) "
                "VALUES ('ALPH-T9-001', 'task', 'in_progress', 'Old one', 'mob-combat', 'M')")
    con.execute("UPDATE ticket_counter SET next_num = 2 WHERE id = 1")
    con.commit()
    before = dict(con.execute("SELECT * FROM tickets").fetchone())
    con.close()
    conn = ticket_db.get_connection(target="alpha")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 7
    after = dict(conn.execute("SELECT * FROM tickets").fetchone())
    conn.close()
    assert after == {**before, "fast_base": None}
    # rerunning the step is a no-op (a crash before the version bump)
    con = sqlite3.connect(db_path)
    ticket_db._migration_7_fast(con)
    con.close()
    r = ticket_db.create_ticket("task", "New", target="alpha", fast=SHA)
    assert r["id"] == "ALPH-T9-002" and r["ticket"]["fast_base"] == SHA


def test_create_stores_the_fast_base_lower_case_with_its_note(fake_projects):
    r = ticket_db.create_ticket("feature", "Quick idea", target="alpha", fast="3F9C2AB")
    assert r["success"] is True and r["ticket"]["fast_base"] == SHA
    assert r["ticket"]["notes"].endswith(f"] Fast build: unchecked since {SHA}")
    plain = ticket_db.create_ticket("task", "No fast build", target="alpha")["ticket"]
    assert plain["fast_base"] is None and not plain["notes"]
    full = "0123456789abcdef0123456789abcdef01234567"
    assert ticket_db.create_ticket("task", "Full sha", target="alpha",
                                   fast=full)["ticket"]["fast_base"] == full


@pytest.mark.parametrize("bad", ["3f9c2a", "3f9c2ag", "0123456789abcdef0123456789abcdef012345678",
                                 "HEAD", "3f9c 2ab"])
def test_a_bad_fast_base_is_refused(fake_projects, bad):
    r = ticket_db.create_ticket("feature", "Quick idea", target="alpha", fast=bad)
    assert r["success"] is False and f"Invalid fast base '{bad}'" in r["error"]
    assert ticket_db.list_tickets(target="alpha", show_all=True)["total"] == 0   # nothing minted
    tid = ticket_db.create_ticket("feature", "Marked", target="alpha", fast=SHA)["id"]
    r = ticket_db.update_ticket(tid, fast_base=bad)
    assert r["success"] is False and "7 to 40 hex characters" in r["error"]
    assert _get(tid)["fast_base"] == SHA and _get(tid)["notes"].count("Fast build") == 1


def test_update_sets_and_clears_the_fast_mark_with_a_note_each(fake_projects):
    tid = ticket_db.create_ticket("feature", "Quick idea", target="alpha")["id"]
    assert ticket_db.update_ticket(tid, fast_base="ABCDEF1")["ticket"]["fast_base"] == "abcdef1"
    notes = _get(tid)["notes"]
    assert notes.endswith("] Fast build: unchecked since abcdef1") and notes.count("Fast") == 1
    # the same base again is no change, so no second note
    assert ticket_db.update_ticket(tid, fast_base="abcdef1")["success"] is True
    assert _get(tid)["notes"].count("Fast") == 1
    for clear in ("none", ""):
        assert ticket_db.update_ticket(tid, fast_base=SHA)["success"] is True
        r = ticket_db.update_ticket(tid, fast_base=clear)
        assert r["success"] is True and r["ticket"]["fast_base"] is None
        assert r["ticket"]["notes"].endswith(f"] Fast mark cleared (was {SHA})")
    # clearing what is not set writes no note
    before = _get(tid)["notes"]
    assert ticket_db.update_ticket(tid, fast_base="none")["success"] is True
    assert _get(tid)["notes"] == before


def test_size_s_is_refused_while_the_fast_mark_is_set_both_ways(fake_projects):
    refused = ticket_db.create_ticket("feature", "Quick", target="alpha", fast=SHA, size="s")
    assert refused["success"] is False and "never S" in refused["error"]
    assert ticket_db.list_tickets(target="alpha", show_all=True)["total"] == 0
    # --size S on a fast ticket
    fast = ticket_db.create_ticket("feature", "Quick", target="alpha", fast=SHA, size="M")["id"]
    r = ticket_db.update_ticket(fast, size="S")
    assert r["success"] is False and "a fast build is hardened at M or L, never S" in r["error"]
    assert _get(fast)["size"] == "M"
    # --fast on an S ticket
    small = ticket_db.create_ticket("task", "Small", target="alpha", size="S")["id"]
    r = ticket_db.update_ticket(small, fast_base=SHA)
    assert r["success"] is False and "never S" in r["error"] and "sized S now" in r["error"]
    assert _get(small)["fast_base"] is None and not _get(small)["notes"]
    # both in one call
    plain = ticket_db.create_ticket("task", "Plain", target="alpha")["id"]
    assert ticket_db.update_ticket(plain, size="S", fast_base=SHA)["success"] is False
    assert _get(plain)["size"] is None and _get(plain)["fast_base"] is None
    # the ways out: re-size and mark in one call, or clear the mark and size S in one call
    assert ticket_db.update_ticket(small, size="L", fast_base=SHA)["success"] is True
    assert ticket_db.update_ticket(fast, size="S", fast_base="none")["ticket"]["size"] == "S"
    # a file left S + fast by hand or by older code: an unrelated update is not refused,
    # and clearing the mark is not either
    odd = ticket_db.create_ticket("task", "Odd", target="alpha")["id"]
    conn = ticket_db.get_connection(target="alpha")
    conn.execute("UPDATE tickets SET size = 'S', fast_base = ? WHERE id = ?", (SHA, odd))
    conn.commit()
    conn.close()
    assert ticket_db.update_ticket(odd, priority="high")["ticket"]["priority"] == "high"
    assert ticket_db.update_ticket(odd, fast_base=SHA)["success"] is False   # touches the mark
    assert ticket_db.update_ticket(odd, fast_base="none")["ticket"]["fast_base"] is None


def test_merge_gives_an_unmarked_parent_the_childs_fast_mark(fake_projects):
    parent = ticket_db.create_ticket("feature", "Parent", target="alpha", size="L")["id"]
    child = ticket_db.create_ticket("feature", "Fast child", target="alpha", fast=SHA)["id"]
    r = ticket_db.merge_ticket(child, parent)
    assert r["success"] is True and _get(parent)["fast_base"] == SHA
    line = f"{parent} now carries the fast mark (from {child}): unchecked since {SHA}"
    assert any(x.startswith(line) for x in r["inherits"]) and line in _get(parent)["notes"]
    denied = ticket_db.update_ticket(parent, status="done")
    assert denied["success"] is False and f"{parent} is a fast build" in denied["error"]
    # the dry run shows it and changes nothing
    other = ticket_db.create_ticket("feature", "Other parent", target="alpha")["id"]
    child2 = ticket_db.create_ticket("feature", "Fast child 2", target="alpha", fast="abcdef1")["id"]
    dry = ticket_db.merge_ticket(child2, other, dry_run=True)
    assert any("now carries the fast mark" in x for x in dry["inherits"])
    assert _get(other)["fast_base"] is None


def test_merge_keeps_the_parents_own_fast_mark_and_says_so(fake_projects):
    parent = ticket_db.create_ticket("feature", "Parent", target="alpha", fast=SHA)["id"]
    child = ticket_db.create_ticket("feature", "Fast child", target="alpha", fast="abcdef1")["id"]
    r = ticket_db.merge_ticket(child, parent)
    assert _get(parent)["fast_base"] == SHA
    assert f"{parent} keeps its own fast mark ({SHA}); {child}'s was abcdef1" in r["inherits"]


def test_merge_of_a_dropped_fast_child_passes_no_mark(fake_projects):
    parent = ticket_db.create_ticket("feature", "Parent", target="alpha")["id"]
    child = ticket_db.create_ticket("feature", "Dropped", target="alpha", fast=SHA)["id"]
    assert ticket_db.update_ticket(child, status="wont_fix")["success"] is True
    r = ticket_db.merge_ticket(child, parent)
    assert _get(parent)["fast_base"] is None and not any("fast" in x for x in r["inherits"])


def test_merge_of_a_fast_child_into_an_s_parent_is_refused(fake_projects):
    parent = ticket_db.create_ticket("task", "Small parent", target="alpha", size="S")["id"]
    child = ticket_db.create_ticket("feature", "Fast child", target="alpha", fast=SHA)["id"]
    for dry_run in (True, False):
        r = ticket_db.merge_ticket(child, parent, dry_run=dry_run)
        assert r["success"] is False
        assert r["error"].startswith(f"{parent} is sized S and {child} is a fast build, "
                                     f"unchecked since {SHA}")
        assert f"ticket_update.py --id {parent} --size M, or L" in r["error"]
    assert _get(child)["status"] == "open" and _get(parent)["fast_base"] is None
    assert _get(parent)["findings"] == [] and not _get(parent)["notes"]
    # the exit it names works
    assert ticket_db.update_ticket(parent, size="M")["success"] is True
    assert ticket_db.merge_ticket(child, parent)["success"] is True
    assert _get(parent)["fast_base"] == SHA
    # a dropped fast child into an S parent passes no mark, so nothing is refused
    small = ticket_db.create_ticket("task", "Small", target="alpha", size="S")["id"]
    dropped = ticket_db.create_ticket("feature", "Dropped", target="alpha", fast=SHA)["id"]
    assert ticket_db.update_ticket(dropped, status="wont_fix")["success"] is True
    assert ticket_db.merge_ticket(dropped, small)["success"] is True


def test_undo_clears_a_fast_mark_the_merge_gave_the_parent(fake_projects, monkeypatch, capsys):
    import ticket_merge
    parent = ticket_db.create_ticket("feature", "Parent", target="alpha")["id"]
    child = ticket_db.create_ticket("feature", "Fast child", target="alpha", fast=SHA)["id"]
    assert ticket_db.merge_ticket(child, parent)["success"] is True
    assert _get(parent)["fast_base"] == SHA
    dry = ticket_db.unmerge_ticket(child, dry_run=True)
    assert dry["cleared"] and _get(parent)["fast_base"] == SHA       # the dry run changes nothing
    out = _cli(ticket_merge, monkeypatch, capsys, child, "--undo")
    line = f"{parent} fast mark cleared (was {SHA}, inherited from {child} at the merge; {child} keeps it)"
    assert f"  NOTE {line}" in out.splitlines()
    assert _get(parent)["fast_base"] is None and _get(child)["fast_base"] == SHA
    assert f"{line}." in _get(parent)["notes"]
    assert ticket_db.update_ticket(parent, status="done")["success"] is True


def test_undo_leaves_the_parents_own_fast_mark(fake_projects):
    parent = ticket_db.create_ticket("feature", "Parent", target="alpha", fast="abcdef1")["id"]
    child = ticket_db.create_ticket("feature", "Fast child", target="alpha", fast=SHA)["id"]
    assert ticket_db.merge_ticket(child, parent)["success"] is True
    r = ticket_db.unmerge_ticket(child)
    assert r["success"] is True and r["cleared"] == []
    assert _get(parent)["fast_base"] == "abcdef1" and _get(child)["fast_base"] == SHA
    # the parent's own mark of the same sha as the child's also stays: it did not come from the merge
    same = ticket_db.create_ticket("feature", "Same sha", target="alpha", fast=SHA)["id"]
    child2 = ticket_db.create_ticket("feature", "Child 2", target="alpha", fast=SHA)["id"]
    assert ticket_db.merge_ticket(child2, same)["success"] is True
    assert ticket_db.unmerge_ticket(child2)["cleared"] == [] and _get(same)["fast_base"] == SHA


@pytest.mark.parametrize("status", ["done", "wont_fix"])
def test_a_fast_mark_is_refused_on_a_closed_ticket(fake_projects, status):
    tid = ticket_db.create_ticket("feature", "Closed", target="alpha")["id"]
    assert ticket_db.update_ticket(tid, status=status)["success"] is True
    r = ticket_db.update_ticket(tid, fast_base=SHA)
    assert r["success"] is False
    assert r["error"].startswith(f"{tid} is {status} — a fast mark goes on a ticket still being worked")
    assert _get(tid)["fast_base"] is None and not _get(tid)["notes"]
    # reopening in the same call is the way in
    r = ticket_db.update_ticket(tid, status="in_progress", fast_base=SHA)
    assert r["success"] is True and r["ticket"]["fast_base"] == SHA


def test_a_fast_mark_is_refused_on_a_merged_ticket_and_clearing_stays_allowed(fake_projects):
    parent = ticket_db.create_ticket("feature", "Parent", target="alpha")["id"]
    child = ticket_db.create_ticket("feature", "Child", target="alpha")["id"]
    assert ticket_db.merge_ticket(child, parent)["success"] is True
    r = ticket_db.update_ticket(child, fast_base=SHA)
    assert r["success"] is False and f"merged into {parent} — it takes no fast mark" in r["error"]
    assert _get(child)["fast_base"] is None
    # a wont_fix ticket that carries a mark can still have it cleared
    dropped = ticket_db.create_ticket("feature", "Dropped", target="alpha", fast=SHA)["id"]
    assert ticket_db.update_ticket(dropped, status="wont_fix")["success"] is True
    assert ticket_db.update_ticket(dropped, fast_base="none")["ticket"]["fast_base"] is None


def test_cli_fast_flags(fake_projects, monkeypatch, capsys):
    out = _cli(ticket_create, monkeypatch, capsys, "--type", "feature", "--title", "Via CLI",
               "--target", "alpha", "--fast", "3F9C2AB")
    assert "OK ALPH-T9-001 created" in out and _get("ALPH-T9-001")["fast_base"] == SHA
    out = _cli(ticket_create, monkeypatch, capsys, "--type", "feature", "--title", "Bad",
               "--target", "alpha", "--fast", "xyz", exit_code=1)
    assert out.startswith("ERROR Invalid fast base 'xyz'")
    out = _cli(ticket_update, monkeypatch, capsys, "--id", "ALPH-T9-001", "--size", "s",
               exit_code=1)
    assert "never S" in out and _get("ALPH-T9-001")["size"] is None
    _cli(ticket_update, monkeypatch, capsys, "--id", "ALPH-T9-001", "--fast", "none")
    assert _get("ALPH-T9-001")["fast_base"] is None
    _cli(ticket_update, monkeypatch, capsys, "--id", "ALPH-T9-001", "--fast", "abcdef1")
    assert _get("ALPH-T9-001")["fast_base"] == "abcdef1"
    _cli(ticket_update, monkeypatch, capsys, "--id", "ALPH-T9-001", "--fast", "")
    assert _get("ALPH-T9-001")["fast_base"] is None
    out = _cli(ticket_update, monkeypatch, capsys, "--id", "ALPH-T9-001", exit_code=1)
    assert "--size, --fast, --finding" in out


def test_ticket_read_prints_the_fast_mark(fake_projects):
    import ticket_read
    out = ticket_read.format_ticket({"id": "X", "status": "in_progress", "size": "M",
                                     "fast_base": SHA})
    lines = out.splitlines()
    assert f"Fast:     unchecked since {SHA}" in lines
    assert lines.index(f"Fast:     unchecked since {SHA}") == lines.index("Size:     M") + 1
    assert "Fast:" not in ticket_read.format_ticket({"id": "X", "status": "open", "size": "M"})
