"""conversation_ingest tool rows (SIMP-D2-073): tool_use / tool_result blocks
become compact, capped, kind-tagged rows that FTS search can find; text rows
are unchanged; pre-v3 DBs gain the kind column via migration 3."""
import json
import sqlite3

import pytest

from conversation import conversation_db, conversation_ingest


def _line(kind, uuid, session, content, ts, parent=None):
    return json.dumps({
        "type": kind, "uuid": uuid, "parentUuid": parent, "sessionId": session,
        "timestamp": ts, "gitBranch": "develop",
        "message": {"role": kind, "content": content,
                    **({"usage": {"input_tokens": 1, "output_tokens": 2}} if kind == "assistant" else {})},
    })


@pytest.fixture
def transcript(tmp_path):
    p = tmp_path / "s1.jsonl"
    rows = [
        _line("user", "u1", "S1", "please list the branches", "2026-09-05T10:00:00Z"),
        _line("assistant", "a1", "S1", [
            {"type": "text", "text": "I will check the branch list."},
            {"type": "tool_use", "id": "toolu_1", "name": "Bash",
             "input": {"command": "git branch -a", "description": "List branches"}},
        ], "2026-09-05T10:00:01Z", parent="u1"),
        _line("user", "u2", "S1", [
            {"type": "tool_result", "tool_use_id": "toolu_1", "is_error": False,
             "content": [{"type": "text", "text": "  develop\n* master\n" + "x" * 900}]},
        ], "2026-09-05T10:00:02Z", parent="a1"),
        _line("assistant", "a2", "S1", [
            {"type": "tool_use", "id": "toolu_2", "name": "Edit",
             "input": {"file_path": "H:/projects/x/README.md", "old_string": "a", "new_string": "b"}},
        ], "2026-09-05T10:00:03Z", parent="u2"),
        _line("user", "u3", "S1", [
            {"type": "tool_result", "tool_use_id": "toolu_2", "is_error": True, "content": "File not found"},
        ], "2026-09-05T10:00:04Z", parent="a2"),
    ]
    p.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return p


def test_parse_emits_text_and_tool_rows_with_kinds(transcript):
    sessions, lines, _ = conversation_ingest.parse_jsonl_file(str(transcript))
    msgs = sessions["S1"]["messages"]
    kinds = [(m["role"], m["kind"]) for m in msgs]
    assert kinds == [("user", "text"), ("assistant", "text"), ("assistant", "tool_use"),
                     ("user", "tool_result"), ("assistant", "tool_use"), ("user", "tool_result")]
    use = msgs[2]
    assert use["content"] == "[tool_use: Bash] command: git branch -a | description: List branches"
    assert use["uuid"] == "a1#toolu_1" and use["parent_uuid"] == "a1"
    res = msgs[3]
    assert res["content"].startswith("[tool_result: Bash] develop\n* master")
    assert len(res["content"]) <= conversation_ingest.TOOL_RESULT_CHARS and res["content"].endswith("...")
    assert msgs[4]["content"] == "[tool_use: Edit] file_path: H:/projects/x/README.md"  # old/new_string dropped
    assert msgs[5]["content"] == "[tool_result ERROR: Edit] File not found"


def test_ingest_makes_commands_searchable_by_kind(transcript, tmp_path, monkeypatch):
    monkeypatch.setattr(conversation_db, "DB_PATH", tmp_path / "conv.db")
    conn = conversation_db.get_connection()
    conversation_ingest.ingest_file(conn, str(transcript))
    conn.commit()
    hits = conversation_db.search_messages(conn, "git branch", kind="tool_use")
    assert len(hits) == 1 and hits[0]["kind"] == "tool_use" and "git branch -a" in hits[0]["content"]
    assert conversation_db.search_messages(conn, "git branch", kind="text") == []
    assert [h["kind"] for h in conversation_db.search_messages(conn, "develop")] == ["tool_result"]
    stats = conversation_db.get_stats(conn)
    assert stats["messages_by_kind"] == {"text": 2, "tool_use": 2, "tool_result": 2}
    assert conn.execute("SELECT message_count FROM sessions WHERE session_id='S1'").fetchone()[0] == 6
    conn.close()


def test_reingest_is_idempotent(transcript, tmp_path, monkeypatch):
    monkeypatch.setattr(conversation_db, "DB_PATH", tmp_path / "conv.db")
    conn = conversation_db.get_connection()
    first = conversation_ingest.ingest_file(conn, str(transcript))
    again = conversation_ingest.ingest_file(conn, str(transcript), force=True)
    assert first["messages_new"] == 6 and again["messages_new"] == 0
    conn.close()


def test_migration_3_adds_kind_to_existing_v2_db(tmp_path, monkeypatch):
    db = tmp_path / "old.db"
    monkeypatch.setattr(conversation_db, "DB_PATH", db)
    con = sqlite3.connect(db)
    conversation_db._migration_1_base_schema(con)
    conversation_db._migration_2_byte_offset(con)
    con.execute("PRAGMA user_version = 2")
    con.execute("INSERT INTO sessions (session_id) VALUES ('old')")
    con.execute("INSERT INTO messages (uuid, session_id, role, content, timestamp) "
                "VALUES ('m1', 'old', 'user', 'hello there', '2020-01-01T00:00:00Z')")
    con.commit()
    con.close()
    conn = conversation_db.get_connection()  # runs migration 3
    row = conn.execute("SELECT kind FROM messages WHERE uuid='m1'").fetchone()
    assert row["kind"] == "text"
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
    assert conversation_db.search_messages(conn, "hello", kind="text")[0]["uuid"] == "m1"
    conn.close()
