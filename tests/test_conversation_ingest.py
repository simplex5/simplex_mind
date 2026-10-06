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
    conn = conversation_db.get_connection()  # runs migrations 3 + 4
    row = conn.execute("SELECT kind FROM messages WHERE uuid='m1'").fetchone()
    assert row["kind"] == "text"
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
    assert conversation_db.search_messages(conn, "hello", kind="text")[0]["uuid"] == "m1"
    conn.close()


# ── SIMP-D2-041 ingest identity / SIMP-D2-043 session header ─────────────────

def _db(tmp_path, monkeypatch):
    # conversation_ingest binds the bare `conversation_db` module; patch both
    # instances so helpers that open their own connection never touch the real DB
    import conversation_db as bare_db
    monkeypatch.setattr(conversation_db, "DB_PATH", tmp_path / "conv.db")
    monkeypatch.setattr(bare_db, "DB_PATH", tmp_path / "conv.db")
    return conversation_db.get_connection()


def test_migration_4_rebuilds_ingest_state_keeping_legacy_rows(tmp_path, monkeypatch):
    db = tmp_path / "v3.db"
    monkeypatch.setattr(conversation_db, "DB_PATH", db)
    con = sqlite3.connect(db)
    conversation_db._migration_1_base_schema(con)
    conversation_db._migration_2_byte_offset(con)
    conversation_db._migration_3_message_kind(con)
    con.execute("PRAGMA user_version = 3")
    con.execute("INSERT INTO ingest_state (file_name, file_size, file_mtime, lines_processed, byte_offset) "
                "VALUES ('s.jsonl', 10, 1.0, 2, 10)")
    con.commit()
    con.close()
    conn = conversation_db.get_connection()
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ingest_state)")}
    assert {"source_dir", "tail_hash", "byte_offset"} <= cols
    scols = {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}
    assert {"header", "keywords", "summary", "summary_source"} <= scols
    legacy = conversation_db.get_ingest_state(conn, "s.jsonl", source_dir="abc123")  # adopted once
    assert legacy and legacy["byte_offset"] == 10
    assert conn.execute("SELECT source_dir FROM ingest_state WHERE file_name='s.jsonl'").fetchone()[0] == "abc123"
    assert conversation_db.get_ingest_state(conn, "s.jsonl", source_dir="other") is None
    conn.close()


def test_same_basename_in_two_dirs_keeps_two_states(transcript, tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    twin = other_dir / transcript.name
    twin.write_text(transcript.read_text(encoding="utf-8").replace('"S1"', '"S2"'), encoding="utf-8")
    conversation_ingest.ingest_file(conn, str(transcript))
    conversation_ingest.ingest_file(conn, str(twin))
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM ingest_state WHERE file_name = ?", (transcript.name,)).fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 2
    # both files unchanged -> both skip on the next pass
    assert conversation_ingest.ingest_file(conn, str(transcript))["skipped"]
    assert conversation_ingest.ingest_file(conn, str(twin))["skipped"]
    conn.close()


def test_rewritten_file_with_matching_offset_triggers_full_reparse(transcript, tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    first = conversation_ingest.ingest_file(conn, str(transcript))
    conn.commit()
    assert first["messages_new"] == 6
    original = transcript.read_text(encoding="utf-8")
    # Rewrite in place: same byte length up to the old offset but different
    # bytes inside the tail fingerprint window, plus one appended line. An
    # offset-only resume would parse just the appended line.
    rewritten = original.replace("File not found", "FILE NOT FOUND")
    assert len(rewritten.encode()) == len(original.encode())
    extra = _line("user", "u9", "S1", "one more prompt", "2026-09-05T10:00:09Z")
    transcript.write_text(rewritten + extra + "\n", encoding="utf-8")
    import os
    os.utime(transcript, (os.stat(transcript).st_atime, os.stat(transcript).st_mtime + 5))
    second = conversation_ingest.ingest_file(conn, str(transcript))
    conn.commit()
    assert second["lines"] == 6  # full reparse (5 rewritten + 1 new), not a 1-line resume
    state = conn.execute("SELECT tail_hash FROM ingest_state WHERE file_name = ?", (transcript.name,)).fetchone()
    assert state[0]
    conn.close()


def test_growing_file_resumes_from_offset_when_tail_matches(transcript, tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    conversation_ingest.ingest_file(conn, str(transcript))
    conn.commit()
    with open(transcript, "a", encoding="utf-8") as f:
        f.write(_line("user", "u9", "S1", "one more prompt", "2026-09-05T10:00:09Z") + "\n")
    import os
    os.utime(transcript, (os.stat(transcript).st_atime, os.stat(transcript).st_mtime + 5))
    second = conversation_ingest.ingest_file(conn, str(transcript))
    assert second["lines"] == 1 and second["messages_new"] == 1
    conn.close()


def test_ingest_builds_header_and_keywords(transcript, tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    conversation_ingest.ingest_file(conn, str(transcript))
    conn.commit()
    s = conversation_db.get_session(conn, "S1")
    assert s["header"].startswith("please list the branches")
    assert "edited: README.md" in s["header"]
    assert "branches" in json.loads(s["keywords"])
    conn.close()


def test_rebuild_headers_fills_missing_only(transcript, tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    conversation_ingest.ingest_file(conn, str(transcript))
    conn.execute("UPDATE sessions SET header = NULL, keywords = NULL")
    conversation_db.upsert_session(conn, "S9", slug="s9", message_count=0)
    conn.execute("UPDATE sessions SET header = 'keep me' WHERE session_id = 'S9'")
    conn.commit()
    conn.close()
    assert conversation_ingest.rebuild_headers(only_missing=True) == 1
    conn = conversation_db.get_connection()
    assert conversation_db.get_session(conn, "S1")["header"].startswith("please list the branches")
    assert conversation_db.get_session(conn, "S9")["header"] == "keep me"
    conn.close()
    assert conversation_ingest.rebuild_headers(only_missing=False) == 2


# --- Windows transcript-dir discovery (SIMP-L3-016) -------------------------
# Claude Code opens transcripts with cwd-less header lines; the old 5-line
# window dropped whole folders on Windows with no log line.

HEADERS = [{"type": t} for t in ("last-prompt", "mode", "permission-mode", "atis-latch",
                                 "attachment", "attachment", "attachment")]


def _transcript_file(path, cwd, mtime, headers=HEADERS):
    rows = [json.dumps(h) for h in headers]
    if cwd:
        rows.append(json.dumps({"type": "user", "uuid": "u1", "sessionId": path.stem, "cwd": str(cwd),
                                "timestamp": "2026-10-06T10:00:00Z",
                                "message": {"role": "user", "content": "hello from windows"}}))
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    import os
    os.utime(path, (mtime, mtime))


@pytest.fixture
def windows_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude" / "projects").mkdir(parents=True)
    monkeypatch.setattr(conversation_ingest.Path, "home", staticmethod(lambda: home))
    monkeypatch.setattr(conversation_ingest, "_IS_WINDOWS", True)
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", None)
    monkeypatch.setattr(conversation_ingest, "_UNRESOLVED_DIRS", [])
    return home / ".claude" / "projects"


def test_windows_finds_cwd_after_seven_header_lines(windows_home, tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    d = windows_home / "C--proj"
    d.mkdir()
    _transcript_file(d / "s1.jsonl", project, 1000)
    assert conversation_ingest._transcript_dirs_for(project) == [d]
    assert conversation_ingest._UNRESOLVED_DIRS == []


def test_windows_newest_file_without_cwd_falls_back_to_older(windows_home, tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    d = windows_home / "C--proj"
    d.mkdir()
    for i, name in enumerate(("new1", "new2", "new3")):
        _transcript_file(d / f"{name}.jsonl", None, 3000 + i)  # newest three: no cwd
    _transcript_file(d / "old.jsonl", project, 1000)
    assert conversation_ingest._transcript_dirs_for(project) == [d]


def test_windows_subdirectory_cwd_still_matches(windows_home, tmp_path):
    project = tmp_path / "proj"
    (project / "sub").mkdir(parents=True)
    d = windows_home / "C--proj-sub"
    d.mkdir()
    _transcript_file(d / "s1.jsonl", project / "sub", 1000)
    assert conversation_ingest._transcript_dirs_for(project) == [d]


def test_windows_unresolved_dir_is_reported_in_log_line(windows_home, tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setattr(conversation_ingest, "_REPO_ROOT", repo)
    _db(tmp_path, monkeypatch).close()
    good = windows_home / "C--repo"
    good.mkdir()
    _transcript_file(good / "s1.jsonl", repo, 1000)
    bad = windows_home / "C--lost"
    bad.mkdir()
    _transcript_file(bad / "s2.jsonl", None, 1000)

    result = conversation_ingest.run_ingestion()
    assert result["files_processed"] == 1
    assert result["unresolved_dirs"] == [str(bad)]

    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", None)
    monkeypatch.setattr("sys.argv", ["conversation_ingest.py", "--quiet", "--log"])
    conversation_ingest.main()
    log = (repo / "logs" / "conversation_ingest.log").read_text(encoding="utf-8")
    assert "WARN: 1 transcript folder(s) skipped, no cwd found: C--lost" in log


def test_posix_reports_no_unresolved_dirs(transcript, tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch).close()
    monkeypatch.setattr(conversation_ingest, "_UNRESOLVED_DIRS", [])
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", [])  # hermetic: no real home dirs
    result = conversation_ingest.run_ingestion(extra_dirs=[str(transcript.parent)])
    assert result["unresolved_dirs"] == []
    assert conversation_ingest.unresolved_warning(result) is None
