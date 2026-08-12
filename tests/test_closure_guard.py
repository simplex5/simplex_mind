"""Closure guard + origin/split_from schema (SIMP-D2-063): user-reported bugs
cannot reach done/wont_fix without a verbatim user confirmation; NULL-origin
bugs are guarded fail-safe; pending_user_verification is a non-terminal status;
migration v2 rebuilds the CHECK-constrained table idempotently."""
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TICKETS_DIR = REPO_ROOT / "src" / "utils" / "agent_skills" / "tickets"
MEMORY_DIR = REPO_ROOT / "src" / "utils" / "agent_skills" / "memory"
for d in (TICKETS_DIR, MEMORY_DIR):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import hook_state  # noqa: E402 — same top-level module ticket_db's fallback imports
import ticket_db  # noqa: E402
import ticket_create  # noqa: E402
import ticket_list  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_hooks_db(tmp_path, monkeypatch):
    """Guard denials log to hooks.db — keep that out of the real database/."""
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")


# ── the guard ───────────────────────────────────────────────────────────────

def test_user_report_bug_denied_done_without_confirmation(fake_projects):
    tid = ticket_db.create_ticket("bug", "User saw it", target="alpha",
                                  origin="user_report")["id"]
    r = ticket_db.update_ticket(tid, target="alpha", status="done")
    assert r["success"] is False
    assert "[closure-guard]" in r["error"]
    # denied before any write — status unchanged
    assert ticket_db.get_ticket(tid)["ticket"]["status"] == "open"


def test_user_report_bug_denied_wont_fix_without_confirmation(fake_projects):
    # wont_fix is the natural landing for "your component is innocent"
    # diagnoses — it must not be a bypass (review gap G1)
    tid = ticket_db.create_ticket("bug", "User saw it", target="alpha",
                                  origin="user_report")["id"]
    r = ticket_db.update_ticket(tid, target="alpha", status="wont_fix")
    assert r["success"] is False
    assert "[closure-guard]" in r["error"]


def test_confirmed_closure_allowed_and_audited(fake_projects):
    tid = ticket_db.create_ticket("bug", "User saw it", target="alpha",
                                  origin="user_report")["id"]
    r = ticket_db.update_ticket(tid, target="alpha", status="done",
                                user_confirmed="yes, the bars move now")
    assert r["success"] is True
    ticket = ticket_db.get_ticket(tid)["ticket"]
    assert ticket["status"] == "done"
    assert ticket["resolved_at"] is not None
    assert 'CLOSURE CONFIRMED BY USER (verbatim): "yes, the bars move now"' in ticket["notes"]


def test_null_origin_bug_is_guarded_fail_safe(fake_projects):
    # Pre-migration bugs have NULL origin — exactly the population the guard
    # exists to protect (review gap G3, decided: guarded)
    tid = ticket_db.create_ticket("bug", "Legacy shape", target="alpha")["id"]
    assert ticket_db.get_ticket(tid)["ticket"]["origin"] is None
    r = ticket_db.update_ticket(tid, target="alpha", status="done")
    assert r["success"] is False and "[closure-guard]" in r["error"]


def test_null_origin_non_bug_is_unguarded(fake_projects):
    tid = ticket_db.create_ticket("task", "Chore", target="alpha")["id"]
    r = ticket_db.update_ticket(tid, target="alpha", status="done")
    assert r["success"] is True


def test_agent_found_bug_is_unguarded(fake_projects):
    tid = ticket_db.create_ticket("bug", "Found in review", target="alpha",
                                  origin="agent_found")["id"]
    r = ticket_db.update_ticket(tid, target="alpha", status="wont_fix")
    assert r["success"] is True


def test_whitespace_confirmation_does_not_unlock(fake_projects):
    tid = ticket_db.create_ticket("bug", "User saw it", target="alpha",
                                  origin="user_report")["id"]
    r = ticket_db.update_ticket(tid, target="alpha", status="done", user_confirmed="   ")
    assert r["success"] is False


def test_guard_fails_open_on_internal_error(fake_projects, monkeypatch, capsys):
    # A broken guard must never block ticket operations — degrade visibly, allow
    tid = ticket_db.create_ticket("bug", "User saw it", target="alpha",
                                  origin="user_report")["id"]
    monkeypatch.setattr(ticket_db, "TERMINAL_STATUSES", None)  # `in None` raises
    r = ticket_db.update_ticket(tid, target="alpha", status="done")
    assert r["success"] is True
    assert "[closure-guard degraded:" in capsys.readouterr().err


def test_deny_and_allow_are_logged(fake_projects, tmp_path):
    tid = ticket_db.create_ticket("bug", "User saw it", target="alpha",
                                  origin="user_report")["id"]
    ticket_db.update_ticket(tid, target="alpha", status="done")
    ticket_db.update_ticket(tid, target="alpha", status="done", user_confirmed="works")
    con = sqlite3.connect(tmp_path / "hooks.db")
    rows = con.execute(
        "SELECT check_name, outcome FROM hook_events WHERE hook = 'closure_guard'"
    ).fetchall()
    con.close()
    assert (tid, "denied") in rows and (tid, "allowed") in rows


# ── pending_user_verification ───────────────────────────────────────────────

def test_pending_status_is_non_terminal(fake_projects):
    tid = ticket_db.create_ticket("bug", "User saw it", target="alpha",
                                  origin="user_report")["id"]
    r = ticket_db.update_ticket(tid, target="alpha", status="pending_user_verification")
    assert r["success"] is True
    assert r["ticket"]["resolved_at"] is None
    # and it clears a stale resolved_at on the way in
    t2 = ticket_db.create_ticket("task", "Done then parked", target="alpha")["id"]
    ticket_db.update_ticket(t2, target="alpha", status="done")
    parked = ticket_db.update_ticket(t2, target="alpha", status="pending_user_verification")
    assert parked["ticket"]["resolved_at"] is None


def test_list_pending_round_trip(fake_projects, monkeypatch, capsys):
    tid = ticket_db.create_ticket("bug", "Parked", target="alpha",
                                  origin="user_report")["id"]
    ticket_db.update_ticket(tid, target="alpha", status="pending_user_verification")
    r = ticket_db.list_tickets(target="alpha", status="pending_user_verification")
    assert [t["id"] for t in r["tickets"]] == [tid]
    monkeypatch.setattr(sys, "argv", ["ticket_list.py", "--target", "alpha",
                                      "--status", "pending_user_verification"])
    ticket_list.main()
    out = capsys.readouterr().out
    assert tid in out and "user_report" in out  # origin column shown


# ── origin / split_from plumbing ────────────────────────────────────────────

def test_split_from_round_trip(fake_projects):
    parent = ticket_db.create_ticket("bug", "Reported", target="alpha",
                                     origin="user_report")["id"]
    child = ticket_db.create_ticket("bug", "Split", target="alpha",
                                    origin="agent_found", split_from=parent)["id"]
    assert ticket_db.get_ticket(child)["ticket"]["split_from"] == parent


def test_create_rejects_invalid_origin(fake_projects):
    r = ticket_db.create_ticket("bug", "X", target="alpha", origin="psychic")
    assert r["success"] is False and "origin" in r["error"].lower()


def test_cli_requires_origin_for_bugs(fake_projects, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["ticket_create.py", "--type", "bug",
                                      "--title", "X", "--target", "alpha"])
    with pytest.raises(SystemExit) as exc:
        ticket_create.main()
    assert exc.value.code == 1
    assert "--origin is required" in capsys.readouterr().out


def test_cli_accepts_bug_with_origin(fake_projects, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["ticket_create.py", "--type", "bug",
                                      "--title", "X", "--target", "alpha",
                                      "--origin", "user_report"])
    ticket_create.main()
    assert "created" in capsys.readouterr().out


# ── migration v2 ────────────────────────────────────────────────────────────

V1_DDL = """
CREATE TABLE tickets (
    id TEXT PRIMARY KEY,
    ticket_type TEXT NOT NULL CHECK(ticket_type IN ('bug', 'feature', 'task', 'improvement', 'documentation')),
    status TEXT DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'blocked', 'done', 'wont_fix')),
    priority TEXT DEFAULT 'medium' CHECK(priority IN ('low', 'medium', 'high', 'critical')),
    title TEXT NOT NULL,
    description TEXT,
    project TEXT DEFAULT 'global',
    how_discovered TEXT DEFAULT 'manually logged',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT,
    notes TEXT
);
CREATE TABLE ticket_counter (id INTEGER PRIMARY KEY CHECK (id = 1), next_num INTEGER DEFAULT 1);
INSERT INTO ticket_counter (id, next_num) VALUES (1, 4);
INSERT INTO tickets (id, ticket_type, status, title) VALUES
    ('ALPH-T9-001', 'bug', 'open', 'Pre-migration bug'),
    ('ALPH-T9-002', 'task', 'done', 'Pre-migration done task'),
    ('ALPH-T9-003', 'feature', 'in_progress', 'Pre-migration feature');
PRAGMA user_version = 1;
"""


def _v1_db(path: Path) -> None:
    con = sqlite3.connect(path)
    con.executescript(V1_DDL)
    con.commit()
    con.close()


def test_migration_rebuilds_existing_v1_db(fake_projects):
    db_path = fake_projects["proj_dir"] / "database" / "tickets.db"
    _v1_db(db_path)
    conn = ticket_db.get_connection(target="alpha")  # runs migration 2
    rows = conn.execute("SELECT id, status, origin, split_from FROM tickets ORDER BY id").fetchall()
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    conn.close()
    assert version == 2
    assert [(r["id"], r["status"]) for r in rows] == [
        ("ALPH-T9-001", "open"), ("ALPH-T9-002", "done"), ("ALPH-T9-003", "in_progress")]
    assert all(r["origin"] is None and r["split_from"] is None for r in rows)
    # counter survived the rebuild (it lives in its own table)
    new = ticket_db.create_ticket("task", "Post-migration", target="alpha")
    assert new["id"] == "ALPH-T9-004"
    # the rebuilt CHECK accepts the new status
    parked = ticket_db.update_ticket("ALPH-T9-001", target="alpha",
                                     status="pending_user_verification")
    assert parked["success"] is True


def test_migration_idempotent_on_rerun(fake_projects):
    db_path = fake_projects["proj_dir"] / "database" / "tickets.db"
    _v1_db(db_path)
    ticket_db.get_connection(target="alpha").close()
    # Simulate a crash between the rebuild and the version bump: replay v2
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA user_version = 1")
    con.commit()
    ticket_db._migration_2_origin_split_status(con)  # must no-op, not duplicate
    n = con.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    con.close()
    assert n == 3


def test_fresh_db_lands_on_v2(fake_projects):
    conn = ticket_db.get_connection(target="alpha")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    cols = {r[1] for r in conn.execute("PRAGMA table_info(tickets)").fetchall()}
    conn.close()
    assert version == 2
    assert {"origin", "split_from"} <= cols
