"""Memory distiller (SIMP-D2-046): selection gates, transcript capping, the
model call mocked, summary written to the session row, candidates queued only
(never written), approve/reject validated together, provenance + scope on
approved entries. Nothing here touches the real DBs or calls claude."""
import json
import sqlite3

import pytest

from conversation import conversation_db as pkg_conv_db
from memory import distiller


@pytest.fixture
def world(tmp_path, monkeypatch, fake_projects, mem_db):
    """Temp conversation DB with two sessions (one quiet + big, one fresh),
    temp distiller state, memory_db on temp, hybrid_search stubbed out."""
    import conversation_db as bare_db  # the instance distiller binds
    monkeypatch.setattr(pkg_conv_db, "DB_PATH", tmp_path / "conv.db")
    monkeypatch.setattr(bare_db, "DB_PATH", tmp_path / "conv.db")
    monkeypatch.setattr(distiller, "STATE_PATH", tmp_path / "distiller_state.json")
    monkeypatch.setattr(distiller, "JOURNAL_PATH", tmp_path / "logs" / "distiller.log")
    monkeypatch.setattr(distiller, "dup_hint", lambda content: "SIMP-M-T9-007" if "duplicate" in content else None)

    conn = bare_db.get_connection()
    bare_db.upsert_session(conn, "QUIET", slug="quiet", git_branch="alpha-branch",
                           first_message_at="2026-09-01T10:00:00Z", last_message_at="2026-09-01T11:00:00Z",
                           message_count=12)
    for i in range(12):
        role = "user" if i % 2 == 0 else "assistant"
        bare_db.insert_message(conn, uuid=f"q{i}", session_id="QUIET", role=role,
                               content=f"message {i} " + ("z" * 100), timestamp=f"2026-09-01T10:{i:02d}:00Z",
                               sequence_num=i)
    bare_db.upsert_session(conn, "FRESH", slug="fresh", git_branch="develop",
                           first_message_at="2099-01-01T00:00:00Z", last_message_at="2099-01-01T00:00:01Z",
                           message_count=12)
    bare_db.upsert_session(conn, "SMALL", slug="small", git_branch="develop",
                           first_message_at="2026-09-01T10:00:00Z", last_message_at="2026-09-01T10:00:01Z",
                           message_count=2)
    conn.commit()
    conn.close()
    return tmp_path


def _reply(summary="Did things.", candidates=None):
    return {"summary": summary, "candidates": candidates if candidates is not None else [
        {"content": "User prefers big modal windows", "type": "preference", "importance": 9, "tags": ["ui"]},
        {"content": "duplicate of something known", "type": "fact", "importance": 6},
        {"content": "", "type": "fact"},                       # dropped: empty
        {"content": "bogus type falls back", "type": "wat", "importance": 99},
    ]}


def test_select_sessions_applies_quiet_size_and_distilled_gates(world):
    import conversation_db as bare_db
    conn = bare_db.get_connection()
    ids = [s["session_id"] for s in distiller.select_sessions(conn, limit=10)]
    assert ids == ["QUIET"]  # FRESH is not quiet, SMALL is too small
    conn.execute("INSERT INTO distilled_sessions (session_id, distilled_at) VALUES ('QUIET', 'x')")
    conn.commit()
    assert distiller.select_sessions(conn, limit=10) == []
    assert [s["session_id"] for s in distiller.select_sessions(conn, session_id="SMALL")] == ["SMALL"]
    conn.close()


def test_transcript_caps_head_and_tail(world, monkeypatch):
    import conversation_db as bare_db
    monkeypatch.setattr(distiller, "TRANSCRIPT_HEAD", 300)
    monkeypatch.setattr(distiller, "TRANSCRIPT_TAIL", 200)
    conn = bare_db.get_connection()
    text = distiller.build_transcript(conn, "QUIET")
    conn.close()
    assert text.startswith("[USER] message 0") and "[ASSISTANT] message 11" in text
    assert "chars of the middle omitted" in text and len(text) < 700


def test_distill_writes_summary_and_queues_candidates_only(world, monkeypatch, mem_db):
    calls = []
    monkeypatch.setattr(distiller, "call_claude", lambda prompt, model=None, timeout=None: calls.append(prompt) or _reply())
    assert distiller.distill(limit=5) == 0
    assert len(calls) == 1 and "=== TRANSCRIPT START ===" in calls[0] and "alpha-branch" in calls[0]
    import conversation_db as bare_db
    conn = bare_db.get_connection()
    s = bare_db.get_session(conn, "QUIET")
    assert s["summary"] == "Did things." and s["summary_source"] == "distiller"
    assert conn.execute("SELECT candidates_n FROM distilled_sessions WHERE session_id='QUIET'").fetchone()[0] == 3
    conn.close()
    state = distiller.load_state()
    assert [c["content"][:12] for c in state["pending"]] == ["User prefers", "duplicate of", "bogus type f"]
    assert state["pending"][0]["scope"] == "alpha" and state["pending"][0]["importance"] == 9
    assert state["pending"][1]["dup_hint"] == "SIMP-M-T9-007"
    assert state["pending"][2]["type"] == "fact" and state["pending"][2]["importance"] == 10
    # nothing reached memory.db
    if mem_db.DB_PATH.exists():  # schema is created lazily by the first add_entry
        con = sqlite3.connect(mem_db.DB_PATH)
        try:
            assert con.execute("SELECT COUNT(*) FROM memory_entries").fetchone()[0] == 0
        except sqlite3.OperationalError:
            pass  # no table at all: nothing was written
        con.close()


def test_bad_model_reply_leaves_everything_untouched(world, monkeypatch):
    def boom(prompt, model=None, timeout=None):
        raise ValueError("model reply carries no JSON object")
    monkeypatch.setattr(distiller, "call_claude", boom)
    assert distiller.distill(limit=5) == 0
    import conversation_db as bare_db
    conn = bare_db.get_connection()
    assert conn.execute("SELECT COUNT(*) FROM distilled_sessions").fetchone()[0] == 0
    assert bare_db.get_session(conn, "QUIET")["summary"] is None
    conn.close()
    assert distiller.load_state()["pending"] == []


def test_dry_run_calls_nothing(world, monkeypatch, capsys):
    monkeypatch.setattr(distiller, "call_claude", lambda *a, **k: pytest.fail("must not be called"))
    assert distiller.distill(limit=5, dry_run=True) == 0
    assert "DRY RUN" in capsys.readouterr().out
    assert not distiller.STATE_PATH.exists()


def test_approve_and_reject_validated_together_then_applied(world, monkeypatch, mem_db):
    monkeypatch.setattr(distiller, "call_claude", lambda *a, **k: _reply())
    distiller.distill(limit=5)
    ids = [c["id"] for c in distiller.load_state()["pending"]]
    # overlap refuses without mutation
    assert distiller.resolve([ids[0]], [ids[0], ids[1]]) == 1
    assert len(distiller.load_state()["pending"]) == 3
    # unknown id refuses
    assert distiller.resolve([ids[0]], ["nope"]) == 1
    assert len(distiller.load_state()["pending"]) == 3
    # valid mixed call
    assert distiller.resolve([ids[0]], [ids[1]]) == 0
    state = distiller.load_state()
    assert [c["id"] for c in state["pending"]] == [ids[2]]
    assert state["applied"][0]["id"] == ids[0] and state["applied"][0]["memory_id"]
    assert state["rejected"][0]["id"] == ids[1]
    con = sqlite3.connect(mem_db.DB_PATH)
    row = con.execute("SELECT content, type, importance, scope, provenance, tags FROM memory_entries").fetchone()
    con.close()
    assert row[0] == "User prefers big modal windows" and row[1] == "preference" and row[2] == 9
    assert row[3] == "alpha" and row[4] == "distiller"
    tags = json.loads(row[5])
    assert "project:alpha" in tags and "distiller" in tags and "session:QUIET" in tags


def test_extract_json_tolerates_fences_and_prose():
    assert distiller._extract_json('Sure!\n```json\n{"summary": "s", "candidates": []}\n```')["summary"] == "s"
    with pytest.raises(ValueError):
        distiller._extract_json("no object here")


def test_cli_row_exists():
    from simplex_cli import cli
    assert cli.COMMANDS[("distill",)] == ("memory.distiller", [])


def test_envelope_error_surfaces_the_real_message():
    env = json.dumps({"is_error": True, "terminal_reason": "api_error",
                      "result": "You've hit your session limit · resets 10pm", "usage": {}})
    msg = distiller._envelope_error(env, "", 1)
    assert "api_error" in msg and "session limit" in msg
    assert distiller._envelope_error("garbage", "boom", 2) == "claude exited 2: boom"


# ── SIMP-D2-083: duplicate hint by coverage, not rank-normalised score ────────

def test_dup_hint_uses_absolute_coverage(mem_db, monkeypatch):
    first = mem_db.add_entry(content="User prefers ticket audits formatted as a single table with ticket, status "
                             "and verdict columns", entry_type="preference", importance=7, scope="global")["entry"]["id"]
    mem_db.add_entry(content="Unity compile-verdict hook runs on Stop and SubagentStop and prints the recompile status",
                     entry_type="decision", importance=7, scope="global")
    # near-verbatim restatement -> flagged, with the id and a snippet
    hint = distiller.dup_hint("User prefers ticket audit responses formatted as a single table (ticket, status, verdict)")
    assert hint and hint.startswith(f"{first} (") and "single table" in hint and "% overlap" in hint
    # shares a word or two with an entry ('hook', 'status') but is a different fact -> not flagged
    assert distiller.dup_hint("The push guard hook denies publishing project branches from the brain repo") is None
    # too short to judge
    assert distiller.dup_hint("Unity hook") is None


def test_approved_candidate_is_authored_at_the_session_date(world, monkeypatch, mem_db):
    """Approval happens today; the decision happened in the session (SIMP-D2-093)."""
    monkeypatch.setattr(distiller, "call_claude", lambda *a, **k: _reply())
    distiller.distill(limit=5)
    first = distiller.load_state()["pending"][0]["id"]
    assert distiller.resolve([first], []) == 0
    con = sqlite3.connect(mem_db.DB_PATH)
    authored, created = con.execute("SELECT authored_at, created_at FROM memory_entries").fetchone()
    con.close()
    assert authored == "2026-09-01 10:00:00"   # QUIET session's first_message_at
    assert created != authored


# ── SIMP-D1-147 (final review F2): an approved memory is filed at write time ──

@pytest.fixture
def tree(monkeypatch):
    from memory import embed_memory, memory_tree
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    return memory_tree


def _links(mem_db):
    con = sqlite3.connect(mem_db.DB_PATH)
    try:
        return con.execute("SELECT l.entry_id, n.path, l.source FROM memory_node_links l "
                           "JOIN memory_nodes n ON n.id = l.node_id ORDER BY l.entry_id").fetchall()
    finally:
        con.close()


def test_an_approved_memory_is_filed_on_a_built_tree(world, monkeypatch, mem_db, tree, capsys):
    monkeypatch.setattr(distiller, "call_claude", lambda *a, **k: _reply())
    assert tree.add_node("alpha/ui", description="big modal windows")["success"]
    distiller.distill(limit=5)
    first = distiller.load_state()["pending"][0]["id"]
    capsys.readouterr()
    assert distiller.resolve([first], []) == 0
    mid = distiller.load_state()["applied"][0]["memory_id"]
    assert _links(mem_db) == [(mid, "alpha/ui", "write")]
    assert f"FILED {mid} under alpha/ui (auto, " in capsys.readouterr().err


def test_an_approval_on_an_unbuilt_tree_files_nothing(world, monkeypatch, mem_db, tree, capsys):
    monkeypatch.setattr(distiller, "call_claude", lambda *a, **k: _reply())
    distiller.distill(limit=5)
    first = distiller.load_state()["pending"][0]["id"]
    assert distiller.resolve([first], []) == 0
    assert distiller.load_state()["applied"][0]["memory_id"]
    assert _links(mem_db) == [] and "FILED" not in capsys.readouterr().err


def test_a_failed_filing_never_fails_the_approval(world, monkeypatch, mem_db, tree, capsys):
    monkeypatch.setattr(distiller, "call_claude", lambda *a, **k: _reply())
    assert tree.add_node("alpha/ui", description="big modal windows")["success"]

    def boom(*a, **k):
        raise RuntimeError("tree exploded")
    monkeypatch.setattr(tree, "file_auto", boom)
    distiller.distill(limit=5)
    first = distiller.load_state()["pending"][0]["id"]
    assert distiller.resolve([first], []) == 0
    mid = distiller.load_state()["applied"][0]["memory_id"]
    assert mid and _links(mem_db) == []
    assert f"WARN filing memory {mid} in the tree failed: tree exploded" in capsys.readouterr().err
