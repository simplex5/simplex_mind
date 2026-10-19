"""Ticket gate PreToolUse hook contract (SIMP-D2-039): warn-once when a
file-editing tool starts with no open ticket, silent when one exists, silent
for unmanaged paths, fail-open on malformed input, never a permissionDecision
(that would alter the harness's permission flow)."""
import io
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from memory import hook_state
from tickets import pretooluse_gate


@pytest.fixture
def ticket_gate_env(tmp_path, monkeypatch, fake_projects, on_branch):
    """Active project alpha with an empty (zero-ticket) tickets.db, temp
    hooks.db, brain root fenced to a temp dir."""
    brain_root = tmp_path / "brainroot"
    brain_root.mkdir()
    monkeypatch.setattr(pretooluse_gate, "_REPO_ROOT", brain_root)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")

    tickets_db = fake_projects["proj_dir"] / "database" / "tickets.db"
    con = sqlite3.connect(tickets_db)
    con.execute("CREATE TABLE tickets (id TEXT, status TEXT, created_at TEXT, updated_at TEXT)")
    con.commit()
    con.close()
    on_branch("alpha-branch")

    project_file = fake_projects["proj_dir"] / "src" / "thing.py"

    def run(session_id="s1", tool_name="Edit", file_path=None, raw=None):
        payload = raw if raw is not None else json.dumps({
            "session_id": session_id,
            "tool_name": tool_name,
            "tool_input": {"file_path": str(file_path or project_file)},
            "cwd": str(fake_projects["proj_dir"]),
        }).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = pretooluse_gate.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    return SimpleNamespace(run=run, tickets_db=tickets_db, tmp=tmp_path,
                           project_file=project_file)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _ago(**kw) -> str:
    return (datetime.now(timezone.utc) - timedelta(**kw)).strftime("%Y-%m-%d %H:%M:%S")


def _events(tmp):
    con = sqlite3.connect(tmp / "hooks.db")
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='ticket_gate'").fetchall()
    con.close()
    return [(r["outcome"], r["reason"]) for r in rows]


def test_no_ticket_warns_once_then_stays_quiet(ticket_gate_env):
    rc, out = ticket_gate_env.run("w1")
    assert rc == 0
    assert "[ticket-gate: no ticket created or touched this session" in out["systemMessage"]
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<ticket-gate>" in ctx and "ticket_create" in ctx
    assert "permissionDecision" not in json.dumps(out)  # never touches permissions

    rc, out = ticket_gate_env.run("w1")  # same session: once only
    assert rc == 0 and out is None
    outcomes = _events(ticket_gate_env.tmp)
    assert ("fired", "no-session-ticket") in outcomes
    assert ("skipped", "already-warned") in outcomes


def _insert(db, status, created_at, updated_at=None, ticket_id=None):
    con = sqlite3.connect(db)
    if ticket_id is None:
        ticket_id = f"ALPH-T9-{con.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] + 1:03d}"
    con.execute("INSERT INTO tickets (id, status, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (ticket_id, status, created_at, updated_at or created_at))
    con.commit()
    con.close()


def test_ticket_created_this_session_keeps_gate_silent(ticket_gate_env):
    _insert(ticket_gate_env.tickets_db, "open", _now())
    rc, out = ticket_gate_env.run("q1")
    assert rc == 0 and out is None
    assert ("skipped", "session-ticket-exists") in _events(ticket_gate_env.tmp)


def test_in_progress_ticket_touched_this_session_also_satisfies(ticket_gate_env):
    _insert(ticket_gate_env.tickets_db, "in_progress", _ago(days=3), updated_at=_now())
    rc, out = ticket_gate_env.run("q2")
    assert rc == 0 and out is None


def test_pending_verification_ticket_touched_this_session_satisfies(ticket_gate_env):
    """SIMP-D2-099: review-round work (re-issued checklists, notes) happens
    under a ticket parked at pending_user_verification — a note added this
    session is as much evidence of ticketed work as an in_progress touch."""
    _insert(ticket_gate_env.tickets_db, "pending_user_verification", _ago(days=3), updated_at=_now())
    rc, out = ticket_gate_env.run("pv1")
    assert rc == 0 and out is None
    assert ("skipped", "session-ticket-exists") in _events(ticket_gate_env.tmp)


def test_untouched_pending_verification_ticket_is_backlog(ticket_gate_env):
    """The backlog rule still holds for parked tickets: awaiting the user's
    marks since before the session is not a touch."""
    _insert(ticket_gate_env.tickets_db, "pending_user_verification", _ago(days=3), updated_at=_ago(days=2))
    rc, out = ticket_gate_env.run("pv2")
    assert rc == 0
    assert "[ticket-gate:" in out["systemMessage"]


def test_stale_backlog_ticket_does_not_satisfy(ticket_gate_env):
    """SIMP-D2-071: the v1 gate accepted ANY open ticket and therefore never
    fired. An open ticket untouched since before the session is backlog, not
    evidence that this edit is ticketed."""
    _insert(ticket_gate_env.tickets_db, "open", _ago(days=3))
    _insert(ticket_gate_env.tickets_db, "in_progress", _ago(days=9), updated_at=_ago(days=1))
    rc, out = ticket_gate_env.run("b1")
    assert rc == 0
    assert "[ticket-gate:" in out["systemMessage"]
    assert ("fired", "no-session-ticket") in _events(ticket_gate_env.tmp)


def test_session_ticket_check_returns_the_touched_ids_newest_first(ticket_gate_env):
    """SIMP-L3-033: memory_recall reads the session's tickets from the same check; the
    gate keeps reading it for its truthiness."""
    start = _ago(hours=1)
    assert pretooluse_gate._has_session_ticket(start) == []
    assert not pretooluse_gate._has_session_ticket(start)
    _insert(ticket_gate_env.tickets_db, "open", _ago(days=3), ticket_id="ALPH-T9-001")             # backlog
    _insert(ticket_gate_env.tickets_db, "in_progress", _ago(days=3), updated_at=_ago(minutes=30),
            ticket_id="ALPH-T9-002")
    _insert(ticket_gate_env.tickets_db, "open", _ago(minutes=5), ticket_id="ALPH-T9-003")
    _insert(ticket_gate_env.tickets_db, "done", _ago(minutes=2), ticket_id="ALPH-T9-004")         # closed
    ids = pretooluse_gate._has_session_ticket(start)
    assert ids == ["ALPH-T9-003", "ALPH-T9-002"]
    assert ids   # truthy for the gate


def test_session_start_prefers_the_sessionstart_stamp(ticket_gate_env):
    """SIMP-D2-108 (round 16, 2026-09-07): '!' prompts never run protocol_gate,
    so a session whose first real activity was an edit fell back to
    first-call minus 120 s and missed a parked ticket touched 135 s earlier.
    The SessionStart stamp wins over protocol_gate's later stamp and over the
    fallback, so a touch made between the two counts."""
    hook_state.stamp_session_start("ss1", _ago(minutes=10))
    hook_state.set_state("protocol_gate", "ss1", {"session_start": _ago(minutes=1)})
    _insert(ticket_gate_env.tickets_db, "pending_user_verification", _ago(days=3), updated_at=_ago(minutes=5))
    rc, out = ticket_gate_env.run("ss1")
    assert rc == 0 and out is None
    assert hook_state.get_state("ticket_gate", "ss1")["session_start"] == hook_state.get_session_start("ss1")
    assert ("skipped", "session-ticket-exists") in _events(ticket_gate_env.tmp)


def test_session_start_comes_from_protocol_gate_when_present(ticket_gate_env):
    """protocol_gate stamps session_start on the first prompt; the ticket
    gate must scope to THAT start, so a ticket created after the first prompt
    but before the first edit counts."""
    start = _ago(hours=2)
    hook_state.set_state("protocol_gate", "pg1", {"prompts": 3, "once": [], "session_start": start})
    _insert(ticket_gate_env.tickets_db, "open", _ago(hours=1))
    rc, out = ticket_gate_env.run("pg1")
    assert rc == 0 and out is None
    assert hook_state.get_state("ticket_gate", "pg1")["session_start"] == start


def test_session_start_is_stamped_and_stable_without_protocol_gate(ticket_gate_env):
    rc, out = ticket_gate_env.run("solo")
    assert rc == 0 and out is not None  # fired: nothing touched yet
    first = hook_state.get_state("ticket_gate", "solo")["session_start"]
    rc, out = ticket_gate_env.run("solo")
    assert hook_state.get_state("ticket_gate", "solo")["session_start"] == first


def test_unmanaged_path_is_none_of_the_gates_business(ticket_gate_env):
    scratch = ticket_gate_env.tmp / "scratch" / "notes.md"
    rc, out = ticket_gate_env.run("p1", file_path=scratch)
    assert rc == 0 and out is None
    assert ("skipped", "outside-managed-paths") in _events(ticket_gate_env.tmp)


def test_ungated_tool_is_skipped(ticket_gate_env):
    rc, out = ticket_gate_env.run("t1", tool_name="Read")
    assert rc == 0 and out is None
    assert ("skipped", "ungated-tool") in _events(ticket_gate_env.tmp)


def test_malformed_stdin_fails_open(ticket_gate_env):
    rc, out = ticket_gate_env.run(raw=b"not json at all")
    assert rc == 0 and out is None


def test_unreadable_ticket_db_degrades_visibly_once(ticket_gate_env):
    ticket_gate_env.tickets_db.write_bytes(b"corrupt")
    rc, out = ticket_gate_env.run("d1")
    assert rc == 0
    assert "degraded" in out["systemMessage"]
    rc, out = ticket_gate_env.run("d1")  # reported once per session
    assert rc == 0 and out is None


# ── SIMP-D2-049: Unity MCP authoring tools ────────────────────────────────────

def _mcp(env, session_id, tool_name, tool_input):
    payload = json.dumps({"session_id": session_id, "tool_name": tool_name,
                          "tool_input": tool_input, "cwd": str(env.tmp)}).encode()
    return env.run(session_id, raw=payload)


def test_mcp_uri_edit_is_gated(ticket_gate_env):
    rc, out = _mcp(ticket_gate_env, "m1", "mcp__UnityMCP__apply_text_edits",
                   {"uri": "mcpforunity://path/Assets/Scripts/A.cs", "edits": []})
    assert rc == 0 and "[ticket-gate:" in out["systemMessage"]
    assert ("fired", "no-session-ticket") in _events(ticket_gate_env.tmp)


def test_mcp_read_only_action_is_skipped(ticket_gate_env):
    rc, out = _mcp(ticket_gate_env, "m2", "mcp__UnityMCP__manage_asset",
                   {"action": "search", "path": "Assets"})
    assert rc == 0 and out is None
    assert ("skipped", "read-only-action") in _events(ticket_gate_env.tmp)
    rc, out = _mcp(ticket_gate_env, "m2", "mcp__UnityMCP__manage_asset",
                   {"action": "create", "path": "Assets/Materials/M.mat"})
    assert "[ticket-gate:" in out["systemMessage"]


def test_mcp_execute_code_without_path_is_gated(ticket_gate_env):
    rc, out = _mcp(ticket_gate_env, "m3", "mcp__UnityMCP__execute_code", {"code": "Debug.Log(1);"})
    assert "[ticket-gate:" in out["systemMessage"]


def test_mcp_prefab_path_is_gated(ticket_gate_env):
    rc, out = _mcp(ticket_gate_env, "m4", "mcp__UnityMCP__manage_prefabs",
                   {"action": "modify_contents", "prefab_path": "Assets/Prefabs/P.prefab"})
    assert "[ticket-gate:" in out["systemMessage"]
