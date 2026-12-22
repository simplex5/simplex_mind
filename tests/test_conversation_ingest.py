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
    conn = conversation_db.get_connection()  # runs migrations 3 to 5
    row = conn.execute("SELECT kind FROM messages WHERE uuid='m1'").fetchone()
    assert row["kind"] == "text"
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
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
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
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


# ── SIMP-D2-148: prompts typed mid-turn, wider tool rows, folder naming ──────

def _queued(uuid, session, prompt, ts, parent, mode="prompt", origin=None):
    """A queued_command attachment, field for field as Claude Code 2.1.263 wrote
    the one human instance on disk (session 5bd1ca38…)."""
    att = {"type": "queued_command", "prompt": prompt,
           "source_uuid": "cb057225-9269-43d5-b2aa-a943bbf50387", "commandMode": mode}
    if origin is not None:
        att["origin"] = origin
    att["timestamp"] = ts
    return json.dumps({
        "parentUuid": parent, "isSidechain": False, "attachment": att, "type": "attachment",
        "uuid": uuid, "timestamp": ts,
        "rendered": [{"content": "<system-reminder>\nThe user sent a new message while you were working:\n"
                                 + prompt + "\n\nAddress the message above as you continue this turn.\n"
                                            "</system-reminder>"}],
        "session_id": "f0f1b754-16a2-4fbd-b23c-07243b540a3f", "userType": "external", "entrypoint": "cli",
        "cwd": "H:\\projects\\simplex_mind", "sessionId": session, "version": "2.1.263",
        "gitBranch": "develop"})


NOTICE = "<task-notification>\n<task-id>bn00867uo</task-id>\n<status>completed</status>\n</task-notification>"


@pytest.fixture
def transcript_with_queued(transcript):
    extra = [
        _queued("q1", "S1", "no we're not merging to master", "2026-09-05T10:00:01.500Z", "a1",
                origin={"kind": "human"}),
        # absorbed task notifications: same attachment type, never a prompt
        _queued("q2", "S1", NOTICE, "2026-09-05T10:00:01.600Z", "a1", mode="task-notification"),
        _queued("q3", "S1", NOTICE, "2026-09-05T10:00:01.700Z", "a1", mode="task-notification",
                origin={"kind": "task-notification", "producer": "session-task"}),
        # prompt mode without a human origin is not the user's either
        _queued("q4", "S1", "auto-continue", "2026-09-05T10:00:01.800Z", "a1"),
        _queued("q5", "S1", "auto-continue", "2026-09-05T10:00:01.900Z", "a1", origin={"kind": "harness"}),
        json.dumps({"type": "attachment", "uuid": "h1", "sessionId": "S1", "timestamp": "2026-09-05T10:00:02Z",
                    "attachment": {"type": "hook_success", "content": "ok"}}),
    ]
    with open(transcript, "a", encoding="utf-8") as f:
        f.write("\n".join(extra) + "\n")
    return transcript


def test_prompt_typed_mid_turn_is_parsed_as_a_user_text_row(transcript_with_queued):
    sessions, _, _ = conversation_ingest.parse_jsonl_file(str(transcript_with_queued))
    extra = [m for m in sessions["S1"]["messages"] if m["uuid"][0] in "qh"]
    assert extra == [{"uuid": "q1", "parent_uuid": "a1", "role": "user", "kind": "text",
                      "content": "no we're not merging to master",
                      "timestamp": "2026-09-05T10:00:01.500Z", "git_branch": "develop"}]


def test_queued_prompt_is_stored_once_and_reaches_the_outline(transcript_with_queued, tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    first = conversation_ingest.ingest_file(conn, str(transcript_with_queued))
    again = conversation_ingest.ingest_file(conn, str(transcript_with_queued), force=True)
    conn.commit()
    assert first["messages_new"] == 7 and again["messages_new"] == 0     # the 6 rows of before + q1
    row = conn.execute("SELECT role, kind, parent_uuid, timestamp FROM messages WHERE uuid = 'q1'").fetchone()
    assert tuple(row) == ("user", "text", "a1", "2026-09-05T10:00:01.500Z")
    hits = conversation_db.search_messages(conn, "merging to master", kind="text")
    assert [h["uuid"] for h in hits] == ["q1"]
    assert conn.execute("SELECT COUNT(*) FROM messages WHERE uuid IN ('q2','q3','q4','q5','h1')").fetchone()[0] == 0
    conn.close()


def _row(name, inp):
    block = [{"type": "tool_use", "id": "toolu_x", "name": name, "input": inp}]
    return conversation_ingest.extract_tool_rows(block, {})[0][2]


def test_tool_rows_keep_message_path_and_plan():
    # SendMessage as 2.1.29x sends it: recipient copies `to`, content is a clipped preview of message
    assert _row("SendMessage", {
        "to": "a572cb0e0b42b74ea", "summary": "Review fixes: throw refusals", "type": "message",
        "message": "Code review is back on your diff. Same scope: only Scripts/.",
        "recipient": "a572cb0e0b42b74ea", "content": "Code review is back on your diff. Same scope: on…",
    }) == ("[tool_use: SendMessage] to: a572cb0e0b42b74ea | summary: Review fixes: throw refusals | "
           "message: Code review is back on your diff. Same scope: only Scripts/.")
    assert _row("SendMessage", {"recipient": "older-schema-agent"}) == \
        "[tool_use: SendMessage] recipient: older-schema-agent"
    assert _row("Grep", {"pattern": "is_harness_row", "path": "src/utils", "output_mode": "content"}) == \
        "[tool_use: Grep] pattern: is_harness_row | path: src/utils"
    assert _row("Glob", {"pattern": "**/*.jsonl", "path": "C:/Users/x/.claude"}) == \
        "[tool_use: Glob] pattern: **/*.jsonl | path: C:/Users/x/.claude"
    assert _row("ExitPlanMode", {"plan": "# Plan\n1. stamp the version", "planFilePath": "C:/x/plan.md"}) == \
        "[tool_use: ExitPlanMode] plan: # Plan\n1. stamp the version"
    # a written file's body stays out of the DB: `content` is deliberately not a kept key
    assert _row("Write", {"file_path": "H:/x/secrets.env", "content": "TOKEN=abc"}) == \
        "[tool_use: Write] file_path: H:/x/secrets.env"


def test_long_message_and_plan_stay_inside_the_row_cap():
    cap = conversation_ingest.TOOL_USE_CHARS
    row = _row("SendMessage", {"to": "a57", "recipient": "a57", "summary": "apply fixes", "message": "m" * 5000})
    assert len(row) == cap and row.endswith("...")
    assert row.startswith("[tool_use: SendMessage] to: a57 | summary: apply fixes | message: mmm")
    assert len(_row("ExitPlanMode", {"plan": "p" * 9000})) == cap


def test_posix_folder_name_follows_claude_codes_rule(tmp_path, monkeypatch):
    """A dot and a space: the old slug replaced only '/' and '_' and missed the folder."""
    from _common import claude_project_folder
    home = tmp_path / "home"
    project = tmp_path / "my.project v2"
    project.mkdir()
    monkeypatch.setattr(conversation_ingest.Path, "home", staticmethod(lambda: home))
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_IS_WINDOWS", False)
    folder = home / ".claude" / "projects" / claude_project_folder(project.resolve())
    assert folder.name.endswith("-my-project-v2")
    folder.mkdir(parents=True)
    assert conversation_ingest._transcript_dirs_for(project) == [folder]


def test_posix_falls_back_to_discovery_when_the_computed_folder_is_missing(tmp_path, monkeypatch):
    home = tmp_path / "home"
    d = home / ".claude" / "projects" / "a-folder-the-rule-would-not-compute"
    d.mkdir(parents=True)
    project = tmp_path / "brain"
    project.mkdir()
    (d / "s1.jsonl").write_text(json.dumps({"type": "user", "cwd": str(project)}) + "\n", encoding="utf-8")
    monkeypatch.setattr(conversation_ingest.Path, "home", staticmethod(lambda: home))
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_IS_WINDOWS", False)
    assert conversation_ingest._transcript_dirs_for(project) == [d]
    assert conversation_ingest._transcript_dirs_for(tmp_path / "never-launched") == []


# ── SIMP-D2-147: ingest staleness ───────────────────────────────────────────

def _epoch(iso):
    from datetime import datetime
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def _append(path, *lines):
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def test_ingest_health_fresh_stale_and_caught_up(transcript, tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    db, d = tmp_path / "conv.db", transcript.parent
    health = conversation_ingest.ingest_health
    t0 = _epoch("2026-09-05T10:00:00Z")

    # never ingested: behind by the age of the oldest message on disk
    first = health(db, source_dirs=[d], now=t0 + 3600)
    assert first["db"] and not first["ingested"]
    assert first["stale"] == [{"dir": d, "file": "s1.jsonl", "behind_seconds": 3600.0}]
    assert health(db, source_dirs=[d], now=t0 + 600)["stale"] == []     # 10 minutes: inside the window

    conversation_ingest.ingest_file(conn, str(transcript))
    conn.commit()
    fresh = health(db, source_dirs=[d], now=t0 + 10 ** 7)               # recorded at its size and mtime
    assert fresh["ingested"] and fresh["stale"] == [] and fresh["dirs"] == [d]

    # `/exit` echoes land after the last Stop hook: stored, but not lag
    _append(transcript, _line("user", "u8", "S1", "<command-name>/exit</command-name>", "2026-09-05T11:00:00Z"))
    assert health(db, source_dirs=[d], now=_epoch("2026-09-05T11:00:00Z") + 86400)["stale"] == []

    # a real prompt the DB lacks: stale once it has waited past 15 minutes
    _append(transcript, _line("user", "u9", "S1", "one more prompt", "2026-09-05T12:00:00Z"))
    t9 = _epoch("2026-09-05T12:00:00Z")
    assert health(db, source_dirs=[d], now=t9 + 14 * 60)["stale"] == []
    assert health(db, source_dirs=[d], now=t9 + 13 * 3600)["stale"] == [
        {"dir": d, "file": "s1.jsonl", "behind_seconds": 13 * 3600.0}]

    conversation_ingest.ingest_file(conn, str(transcript))
    conn.commit()
    assert health(db, source_dirs=[d], now=t9 + 13 * 3600)["stale"] == []
    conn.close()


def test_ingest_health_without_a_db_reports_no_staleness(transcript, tmp_path):
    report = conversation_ingest.ingest_health(tmp_path / "absent.db", source_dirs=[transcript.parent],
                                               now=_epoch("2030-01-01T00:00:00Z"))
    assert report["db"] is False and report["stale"] == []
    assert not (tmp_path / "absent.db").exists()   # read-only: never creates it


def test_format_lag_uses_one_unit():
    assert conversation_ingest.format_lag(40 * 60) == "40 min"
    assert conversation_ingest.format_lag(13 * 3600 + 59) == "13 h"
    assert conversation_ingest.format_lag(3 * 86400) == "3 d"


@pytest.fixture
def unresolved_home(tmp_path, monkeypatch):
    """~/.claude/projects holds another project's folder; nothing matches the brain."""
    home, brain = tmp_path / "home", tmp_path / "brain"
    brain.mkdir()
    other = home / ".claude" / "projects" / "-home-sam-other"
    other.mkdir(parents=True)
    (other / "s.jsonl").write_text(json.dumps({"type": "user", "cwd": str(tmp_path / "other")}) + "\n",
                                   encoding="utf-8")
    monkeypatch.setattr(conversation_ingest.Path, "home", staticmethod(lambda: home))
    monkeypatch.setattr(conversation_ingest, "_REPO_ROOT", brain)
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", None)
    return home, brain


def test_unresolved_brain_directory_is_logged_and_reported(unresolved_home, tmp_path, caplog):
    """2026-10-05: hook and scheduled task ran, found 0 files, exited 0 — for 13 hours."""
    import logging
    home, brain = unresolved_home
    assert conversation_ingest.brain_dir_unresolved() is True
    with caplog.at_level(logging.WARNING):
        assert conversation_ingest._load_source_dirs_from_config() == []
    assert "folder discovery" in caplog.text and str(brain) in caplog.text
    report = conversation_ingest.ingest_health(tmp_path / "absent.db")
    assert report["unresolved"] is True and report["dirs"] == []


def test_resolved_or_empty_claude_home_is_not_flagged(unresolved_home, monkeypatch, caplog):
    import logging
    home, brain = unresolved_home
    mine = home / ".claude" / "projects" / "whatever-claude-named-it"
    mine.mkdir()
    (mine / "s.jsonl").write_text(json.dumps({"type": "user", "cwd": str(brain)}) + "\n", encoding="utf-8")
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    with caplog.at_level(logging.WARNING):
        assert conversation_ingest._load_source_dirs_from_config() == [mine]
    assert conversation_ingest.brain_dir_unresolved() is False and "folder discovery" not in caplog.text
    # a machine where Claude Code has no project folders at all is simply new
    monkeypatch.setattr(conversation_ingest.Path, "home", staticmethod(lambda: home / "nobody"))
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    assert conversation_ingest.brain_dir_unresolved() is False


def test_cwd_probe_reads_past_header_records(tmp_path, monkeypatch):
    """SIMP-D2-146: five cwd-less header records must not hide the directory."""
    home = tmp_path / "home"
    d = home / ".claude" / "projects" / "H--projects-brain"
    d.mkdir(parents=True)
    headers = [json.dumps({"type": t}) for t in
               ("last-prompt", "mode", "permission-mode", "atis-latch", "bridge-session")]
    project = tmp_path / "brain"
    project.mkdir()
    body = json.dumps({"type": "attachment", "cwd": str(project)})
    (d / "s1.jsonl").write_text("\n".join(headers + [body]) + "\n", encoding="utf-8")
    monkeypatch.setattr(conversation_ingest.Path, "home", staticmethod(lambda: home))
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_IS_WINDOWS", True)
    assert conversation_ingest._transcript_dirs_for(project) == [d]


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


# ── SIMP-D1-079 token measure: one counted row per response, subagent usage ──

def _reply(uuid, session, message_id, tokens, ts="2026-10-13T10:00:00Z", agent=None):
    """One assistant transcript record: `tokens` is (input, output, cache write, cache read)."""
    rec = {
        "type": "assistant", "uuid": uuid, "sessionId": session, "timestamp": ts,
        "message": {"role": "assistant", "id": message_id, "model": "m",
                    "content": [{"type": "text", "text": f"reply {uuid}"}],
                    "usage": {"input_tokens": tokens[0], "output_tokens": tokens[1],
                              "cache_creation_input_tokens": tokens[2],
                              "cache_read_input_tokens": tokens[3]}},
    }
    if agent:
        rec.update({"agentId": agent, "isSidechain": True})
    return json.dumps(rec)


def _usage_rows(conn):
    return {r["uuid"]: dict(r) for r in conn.execute("SELECT * FROM message_usage")}


def test_a_response_written_as_several_records_is_counted_once(tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    p = tmp_path / "s.jsonl"
    p.write_text("\n".join([
        _reply("a1", "S1", "msg_1", (2, 10, 100, 1000)),
        _reply("a2", "S1", "msg_1", (2, 10, 100, 1000)),
        _reply("a3", "S1", "msg_1", (2, 10, 100, 1000)),
        _reply("b1", "S1", "msg_2", (2, 5, 0, 1100)),
        _reply("b2", "S1", "msg_2", (2, 50, 0, 1100)),   # the last record carries the full figure
    ]) + "\n", encoding="utf-8")
    result = conversation_ingest.ingest_file(conn, str(p))
    assert result["usage_new"] == 5, "every record is still stored"
    rows = _usage_rows(conn)
    assert sorted(u for u, r in rows.items() if r["counted"]) == ["a3", "b2"]
    assert rows["a1"]["message_id"] == "msg_1"
    usage = conversation_db.get_stats(conn)["token_usage"]
    assert usage["responses"] == 2
    assert usage["total_tokens"] == (2 + 10 + 100 + 1000) + (2 + 50 + 0 + 1100)
    assert usage["uncounted_rows"] == 3
    assert conversation_db.get_stats(conn)["token_usage_by_month"][0]["total_tokens"] == usage["total_tokens"]
    conversation_ingest.ingest_file(conn, str(p), force=True)
    assert sorted(u for u, r in _usage_rows(conn).items() if r["counted"]) == ["a3", "b2"], \
        "a forced re-ingest leaves the same rows counted"
    conn.close()


def test_a_record_arriving_in_a_later_chunk_takes_the_count(tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    p = tmp_path / "s.jsonl"
    p.write_text(_reply("a1", "S1", "msg_1", (2, 5, 0, 1000)) + "\n", encoding="utf-8")
    conversation_ingest.ingest_file(conn, str(p))
    assert conversation_db.get_stats(conn)["token_usage"]["output_tokens"] == 5
    with open(p, "a", encoding="utf-8") as f:
        f.write(_reply("a2", "S1", "msg_1", (2, 80, 0, 1000)) + "\n")
    conversation_ingest.ingest_file(conn, str(p))
    rows = _usage_rows(conn)
    assert (rows["a1"]["counted"], rows["a2"]["counted"]) == (0, 1)
    assert conversation_db.get_stats(conn)["token_usage"]["output_tokens"] == 80
    conn.close()


def test_migration_5_flags_legacy_duplicates_and_deletes_nothing(tmp_path, monkeypatch):
    db = tmp_path / "v4.db"
    monkeypatch.setattr(conversation_db, "DB_PATH", db)
    con = sqlite3.connect(db)
    for migrate in (conversation_db._migration_1_base_schema, conversation_db._migration_2_byte_offset,
                    conversation_db._migration_3_message_kind,
                    conversation_db._migration_4_session_header_and_ingest_identity):
        migrate(con)
    con.execute("PRAGMA user_version = 4")
    legacy = [("u1", "S", 2, 10, 100, 1000), ("u2", "S", 2, 10, 100, 1000),   # one response, two records
              ("u3", "S", 2, 11, 100, 1000),                                  # another response
              ("u4", "T", 2, 10, 100, 1000)]                                  # same figures, another session
    for row in legacy:
        con.execute("INSERT INTO message_usage (uuid, session_id, timestamp, model, input_tokens, "
                    "output_tokens, cache_creation_tokens, cache_read_tokens) "
                    "VALUES (?, ?, '2026-07-01T00:00:00Z', 'm', ?, ?, ?, ?)", row)
    con.commit()
    con.close()
    conn = conversation_db.get_connection()
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
    rows = _usage_rows(conn)
    assert len(rows) == 4, "flagged, never deleted"
    assert {u: r["counted"] for u, r in rows.items()} == {"u1": 1, "u2": 0, "u3": 1, "u4": 1}
    usage = conversation_db.get_stats(conn)["token_usage"]
    assert (usage["responses"], usage["uncounted_rows"]) == (3, 1)
    assert usage["total_tokens"] == 1112 + 1113 + 1112
    assert conversation_db.flag_legacy_usage_duplicates(conn) == 1, "re-runnable with the same result"
    conn.close()


def test_forced_reingest_makes_legacy_rows_exact(tmp_path, monkeypatch):
    """Rows stored before v5 have no message_id; when their transcript is still on
    disk a forced re-ingest gives it to them and the count follows the id."""
    conn = _db(tmp_path, monkeypatch)
    for uuid, out in (("a1", 10), ("a2", 10), ("b1", 10)):   # b1 has a1's figures but is another response
        conn.execute("INSERT INTO message_usage (uuid, session_id, timestamp, model, input_tokens, "
                     "output_tokens, cache_creation_tokens, cache_read_tokens) "
                     "VALUES (?, 'S1', '2026-10-13T10:00:00Z', 'm', 2, ?, 0, 1000)", (uuid, out))
    assert conversation_db.flag_legacy_usage_duplicates(conn) == 2, "the rule alone merges all three"
    p = tmp_path / "s.jsonl"
    p.write_text("\n".join([_reply("a1", "S1", "msg_1", (2, 10, 0, 1000)),
                            _reply("a2", "S1", "msg_1", (2, 10, 0, 1000)),
                            _reply("b1", "S1", "msg_2", (2, 10, 0, 1000))]) + "\n", encoding="utf-8")
    result = conversation_ingest.ingest_file(conn, str(p), force=True)
    assert result["usage_new"] == 0
    rows = _usage_rows(conn)
    assert {u: (r["message_id"], r["counted"]) for u, r in rows.items()} == {
        "a1": ("msg_1", 0), "a2": ("msg_1", 1), "b1": ("msg_2", 1)}
    conn.close()


def _subagent(project, session, agent, records, meta=None, prompt="Review the piece."):
    folder = project / session / "subagents"
    folder.mkdir(parents=True, exist_ok=True)
    first = json.dumps({"type": "user", "uuid": f"{agent}-p", "sessionId": session, "agentId": agent,
                        "isSidechain": True, "timestamp": "2026-10-13T10:00:00Z",
                        "message": {"role": "user", "content": prompt}})
    path = folder / f"agent-{agent}.jsonl"
    path.write_text("\n".join([first] + records) + "\n", encoding="utf-8")
    if meta is not None:
        (folder / f"agent-{agent}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return path


def test_subagent_usage_is_filed_under_the_parent_session(tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    conn.close()
    monkeypatch.setattr(conversation_ingest, "_UNRESOLVED_DIRS", [])
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", [])  # hermetic: no real home dirs
    project = tmp_path / "proj"
    project.mkdir()
    (project / "S1.jsonl").write_text(
        _line("user", "u1", "S1", "review piece 4 please", "2026-10-13T09:59:00Z") + "\n"
        + _reply("m1", "S1", "msg_main", (2, 20, 0, 5000)) + "\n", encoding="utf-8")
    _subagent(project, "S1", "abc123def", [
        _reply("r1", "S1", "msg_a", (2, 16, 300, 0), agent="abc123def"),
        _reply("r2", "S1", "msg_a", (2, 238, 300, 0), agent="abc123def"),
        _reply("r3", "S1", "msg_b", (2, 144, 0, 300), agent="abc123def"),
    ], meta={"agentType": "code-reviewer", "description": "Review piece 4"},
        prompt="Review of piece 4 of ALPH-D1-007 (it follows ALPH-D1-003).")

    result = conversation_ingest.run_ingestion(extra_dirs=[str(project)])
    assert (result["subagent_files_total"], result["subagent_files_processed"]) == (1, 1)
    assert (result["usage_new"], result["subagent_usage_new"]) == (4, 3)

    conn = conversation_db.get_connection()
    rows = _usage_rows(conn)
    for uuid in ("r1", "r2", "r3"):
        assert (rows[uuid]["session_id"], rows[uuid]["agent_id"], rows[uuid]["agent_type"],
                rows[uuid]["ticket"]) == ("S1", "abc123def", "code-reviewer", "ALPH-D1-007")
    assert rows["m1"]["agent_id"] is None
    assert sorted(u for u, r in rows.items() if r["counted"]) == ["m1", "r2", "r3"]
    usage = conversation_db.get_stats(conn)["token_usage"]
    assert usage["subagents"]["total_tokens"] == (2 + 238 + 300) + (2 + 144 + 300)
    assert (usage["subagents"]["responses"], usage["subagents"]["agents"]) == (2, 1)
    assert usage["total_tokens"] == usage["subagents"]["total_tokens"] + 5022
    assert conn.execute("SELECT COUNT(*) FROM messages WHERE uuid LIKE 'r%' OR uuid LIKE 'abc%'"
                        ).fetchone()[0] == 0, "a subagent's messages stay out of the store"
    conn.close()

    again = conversation_ingest.run_ingestion(extra_dirs=[str(project)])
    assert (again["subagent_files_processed"], again["usage_new"]) == (0, 0)


def test_subagent_file_that_grew_keeps_its_identity(tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    path = _subagent(tmp_path / "proj", "S1", "abc", [_reply("r1", "S1", "msg_a", (1, 1, 1, 1), agent="abc")],
                     meta={"agentType": "scribe"}, prompt="Records for ALPH-D1-009.")
    assert conversation_ingest.ingest_subagent_file(conn, str(path))["usage_new"] == 1
    with open(path, "a", encoding="utf-8") as f:
        f.write(_reply("r2", "S1", "msg_b", (2, 2, 2, 2), agent="abc") + "\n")
    assert conversation_ingest.ingest_subagent_file(conn, str(path))["usage_new"] == 1
    row = _usage_rows(conn)["r2"]
    assert (row["agent_id"], row["agent_type"], row["ticket"]) == ("abc", "scribe", "ALPH-D1-009")
    conn.close()


def test_subagent_identity_without_meta_or_ticket(tmp_path):
    bare = _subagent(tmp_path / "proj", "S9", "zzz", [], meta=None, prompt="Look something up.")
    assert conversation_ingest.subagent_identity(str(bare)) == {
        "session_id": "S9", "agent_id": "zzz", "agent_type": None, "ticket": None}
    described = _subagent(tmp_path / "proj", "S9", "yyy", [], prompt="Look something up.",
                          meta={"agentType": "researcher", "description": "Lookup for ALPH-D1-011"})
    assert conversation_ingest.subagent_identity(str(described))["ticket"] == "ALPH-D1-011"
    broken = _subagent(tmp_path / "proj", "S9", "xxx", [], prompt="For ALPH-D1-012.")
    broken.with_suffix(".meta.json").write_text("{not json", encoding="utf-8")
    assert conversation_ingest.subagent_identity(str(broken)) == {
        "session_id": "S9", "agent_id": "xxx", "agent_type": None, "ticket": "ALPH-D1-012"}


@pytest.mark.parametrize("separator", [chr(0x2028), chr(0x2029), chr(0x85)])
def test_a_record_holding_a_unicode_line_separator_is_not_dropped(separator, tmp_path, monkeypatch):
    """Claude Code writes these characters unescaped inside a record's text; a
    splitter that cuts there breaks the JSON and loses the record."""
    conn = _db(tmp_path, monkeypatch)
    main = tmp_path / "s.jsonl"
    rec = json.loads(_reply("a1", "S1", "msg_1", (1, 2, 3, 4)))
    rec["message"]["content"][0]["text"] = f"before{separator}after"
    main.write_bytes((json.dumps(rec, ensure_ascii=False) + "\n"
                      + _reply("a2", "S1", "msg_2", (1, 1, 1, 1)) + "\n").encode("utf-8"))
    result = conversation_ingest.ingest_file(conn, str(main))
    assert (result["lines"], result["usage_new"], result["messages_new"]) == (2, 2, 2)
    stored = conn.execute("SELECT content FROM messages WHERE uuid = 'a1'").fetchone()[0]
    assert stored == f"before{separator}after"

    agent = _subagent(tmp_path / "proj", "S1", "abc", [])
    rec["uuid"], rec["message"]["id"] = "r1", "msg_3"
    with open(agent, "ab") as f:
        f.write((json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8"))
    assert conversation_ingest.ingest_subagent_file(conn, str(agent)) == {
        "skipped": False, "usage_new": 1, "lines": 2}
    conn.close()


def test_a_response_the_migration_fell_in_the_middle_of_is_counted_once(tmp_path, monkeypatch):
    conn = _db(tmp_path, monkeypatch)
    conn.execute("INSERT INTO message_usage (uuid, session_id, timestamp, model, input_tokens, "
                 "output_tokens, cache_creation_tokens, cache_read_tokens) "
                 "VALUES ('a1', 'S1', '2026-10-13T10:00:00Z', 'm', 2, 10, 0, 1000)")   # stored before v5
    p = tmp_path / "s.jsonl"
    first = _reply("a1", "S1", "msg_1", (2, 10, 0, 1000))
    p.write_text(first + "\n" + _reply("a2", "S1", "msg_1", (2, 10, 0, 1000)) + "\n", encoding="utf-8")
    rows, _, _ = conversation_ingest.parse_jsonl_file(str(p), start_offset=len(first.encode("utf-8")) + 1)
    urow = rows["S1"]["usage"][0]                      # only the second record: the incremental chunk
    conversation_db.insert_usage(conn, session_id="S1", **urow)
    stored = _usage_rows(conn)
    assert (stored["a1"]["counted"], stored["a2"]["counted"]) == (0, 1)
    assert conversation_db.get_stats(conn)["token_usage"]["total_tokens"] == 1012
    conn.close()


def test_wrong_typed_fields_are_stored_as_absent(tmp_path, monkeypatch):
    """The transcript format is undocumented: a field of the wrong type must not
    reach SQLite as a binding error (it stopped every later file)."""
    conn = _db(tmp_path, monkeypatch)
    odd = json.loads(_reply("r1", "S1", "msg_a", (1, 1, 1, 1), agent="abc"))
    odd["message"]["usage"]["input_tokens"] = [5]
    odd["message"]["usage"]["output_tokens"] = True
    odd["message"]["id"] = {"no": "id"}
    odd["message"]["model"] = 7
    odd["sessionId"] = {"not": "a string"}
    no_uuid = json.loads(_reply("r2", "S1", "msg_b", (1, 1, 1, 1), agent="abc"))
    no_uuid["uuid"] = ["r2"]
    undated = json.loads(_reply("r4", "S1", "msg_e", (1, 1, 1, 1), agent="abc"))
    undated["timestamp"] = None
    path = _subagent(tmp_path / "proj", "S1", "abc",
                     [json.dumps(odd), json.dumps(no_uuid), json.dumps(undated),
                      _reply("r3", "S1", "msg_c", (2, 2, 2, 2), agent="abc")])
    assert conversation_ingest.ingest_subagent_file(conn, str(path))["usage_new"] == 2
    row = _usage_rows(conn)["r1"]
    assert (row["session_id"], row["model"], row["message_id"]) == ("S1", None, None)
    assert (row["input_tokens"], row["output_tokens"], row["cache_read_tokens"]) == (0, 0, 1)
    assert "r4" not in _usage_rows(conn), "a record with no timestamp gives no row"

    main = tmp_path / "m.jsonl"
    main_odd = json.loads(_reply("m1", "S2", "msg_d", (1, 1, 1, 1)))
    main_odd["message"]["usage"]["cache_read_input_tokens"] = "many"
    main.write_text(json.dumps(main_odd) + "\n", encoding="utf-8")
    assert conversation_ingest.ingest_file(conn, str(main))["usage_new"] == 1
    assert _usage_rows(conn)["m1"]["cache_read_tokens"] == 0
    conn.close()


def test_one_failing_subagent_file_does_not_stop_the_others(tmp_path, monkeypatch, capsys):
    conn = _db(tmp_path, monkeypatch)
    conn.close()
    monkeypatch.setattr(conversation_ingest, "_UNRESOLVED_DIRS", [])
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", [])
    project = tmp_path / "proj"
    project.mkdir()
    (project / "S1.jsonl").write_text(_reply("m1", "S1", "msg_main", (1, 1, 1, 1)) + "\n", encoding="utf-8")
    for agent in ("aaa", "bbb", "ccc"):
        _subagent(project, "S1", agent, [_reply(f"r-{agent}", "S1", f"msg_{agent}", (1, 1, 1, 1), agent=agent)])
    real = conversation_ingest.ingest_subagent_file

    def odd(conn, filepath, **kwargs):
        if filepath.endswith("agent-bbb.jsonl"):
            conn.execute("INSERT INTO message_usage (uuid, session_id, timestamp) "
                         "VALUES ('half', 'S1', '2026-10-13T10:00:00Z')")
            raise sqlite3.ProgrammingError("Error binding parameter 3")
        return real(conn, filepath, **kwargs)
    monkeypatch.setattr(conversation_ingest, "ingest_subagent_file", odd)

    result = conversation_ingest.run_ingestion(extra_dirs=[str(project)])
    assert result["subagent_files_processed"] == 2
    assert result["subagent_errors"] == ["agent-bbb.jsonl: ProgrammingError: Error binding parameter 3"]
    assert conversation_ingest.subagent_warning(result) == (
        "WARN: 1 subagent transcript(s) not ingested: "
        "agent-bbb.jsonl: ProgrammingError: Error binding parameter 3")
    conn = conversation_db.get_connection()
    assert sorted(_usage_rows(conn)) == ["m1", "r-aaa", "r-ccc"], "the failed file leaves nothing half-written"
    stats = conversation_db.get_stats(conn)
    assert (stats["files_ingested"], stats["subagent_files_ingested"]) == (1, 2)
    conn.close()
    assert conversation_ingest.subagent_warning({"subagent_errors": []}) is None

    # the same failure through main(): in the log line, and on stderr
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setattr(conversation_ingest, "_REPO_ROOT", repo)
    monkeypatch.setattr("sys.argv", ["conversation_ingest.py", "--force", "--quiet", "--log",
                                     "--source-dirs", str(project)])
    conversation_ingest.main()
    log = (repo / "logs" / "conversation_ingest.log").read_text(encoding="utf-8")
    assert "WARN: 1 subagent transcript(s) not ingested: agent-bbb.jsonl: ProgrammingError" in log
    monkeypatch.setattr("sys.argv", ["conversation_ingest.py", "--force", "--quiet",
                                     "--source-dirs", str(project)])
    capsys.readouterr()
    conversation_ingest.main()
    assert "WARN: 1 subagent transcript(s) not ingested: agent-bbb.jsonl" in capsys.readouterr().err


# ── SIMP-D2-275: Antigravity CLI transcript & subagent token ingestion ───────

def _agy_session(home, cid, lines, title=None, filename="transcript_full.jsonl",
                 product="antigravity-cli"):
    logs = home / ".gemini" / product / "brain" / cid / ".system_generated" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / filename
    path.write_text("\n".join(json.dumps(r) for r in lines) + "\n", encoding="utf-8")
    if title is not None:
        ann = home / ".gemini" / product / "annotations"
        ann.mkdir(parents=True, exist_ok=True)
        (ann / f"{cid}.pbtxt").write_text(f'title:"{title}"\n', encoding="utf-8")
    return path


def test_antigravity_parse_ingest_incremental_and_title(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", None)
    _db(tmp_path, monkeypatch).close()

    cid = "8e365c2b-1dae-4563-a6fa-231027530715"
    initial = [
        {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
         "created_at": "2026-12-17T17:09:25Z",
         "content": "<USER_REQUEST>\nFix SIMP-D2-275 parser\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nnow\n</ADDITIONAL_METADATA>"},
        {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
         "created_at": "2026-12-17T17:09:26Z", "model": "gemini-4-neon-high",
         "input_tokens": 1200, "cache_read_tokens": 400, "output_tokens": 80,
         "tool_calls": [
             {"name": "run_command", "args": {"CommandLine": '"git status -sb"', "toolSummary": '"Check git"'}},
             {"name": "edit_file", "args": {"Path": '"H:\\\\projects\\\\simplex_mind\\\\src\\\\foo.py"'}},
         ]},
        {"step_index": 2, "source": "MODEL", "type": "GENERIC", "status": "DONE", "exit_code": 0,
         "created_at": "2026-12-17T17:09:27Z",
         "content": "Created At: 2026-12-17T12:09:27-05:00\nCompleted At: 2026-12-17T12:09:27-05:00\n## develop"},
        {"step_index": 3, "source": "MODEL", "type": "GENERIC", "status": "DONE", "exit_code": 1,
         "created_at": "2026-12-17T17:09:28Z",
         "content": "Created At: 2026-12-17T12:09:28-05:00\nCompleted At: 2026-12-17T12:09:28-05:00\nTarget not found"},
        {"step_index": 4, "source": "SYSTEM", "type": "SYSTEM_MESSAGE", "status": "DONE",
         "created_at": "2026-12-17T17:09:29Z", "content": "Background task finished"},
        {"step_index": 5, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
         "created_at": "2026-12-17T17:09:30Z", "model": "gemini-4-neon-high",
         "input_tokens": 1500, "cache_read_tokens": 1000, "output_tokens": 120,
         "content": "Done updating foo.py for SIMP-D2-275."},
    ]
    tpath = _agy_session(home, cid, initial, title="Antigravity Ingest Work")

    res = conversation_ingest.run_ingestion()
    assert res["files_processed"] == 1
    assert res["sessions_total"] == 1
    assert res["messages_new"] == 6  # user + 2 tool_use + 2 tool_result + assistant text (SYSTEM skipped)
    assert res["usage_new"] == 2

    conn = conversation_db.get_connection()
    sess = dict(conn.execute("SELECT * FROM sessions WHERE session_id = ?", (cid,)).fetchone())
    assert sess["slug"] == "Antigravity Ingest Work"
    assert "Fix SIMP-D2-275 parser" in sess["header"]
    assert "SIMP-D2-275" in sess["header"]
    assert "edited: foo.py" in sess["header"]

    msgs = [dict(r) for r in conn.execute(
        "SELECT role, kind, content FROM messages WHERE session_id = ? ORDER BY sequence_num", (cid,))]
    assert [(m["role"], m["kind"]) for m in msgs] == [
        ("user", "text"), ("assistant", "tool_use"), ("assistant", "tool_use"),
        ("user", "tool_result"), ("user", "tool_result"), ("assistant", "text"),
    ]
    assert msgs[0]["content"] == "Fix SIMP-D2-275 parser"
    assert msgs[1]["content"] == "[tool_use: run_command] command: git status -sb | description: Check git"
    assert msgs[2]["content"] == "[tool_use: edit_file] file_path: H:\\projects\\simplex_mind\\src\\foo.py"
    assert msgs[3]["content"] == "[tool_result: run_command] ## develop"
    assert msgs[4]["content"] == "[tool_result ERROR: edit_file] Target not found"
    assert msgs[5]["content"] == "Done updating foo.py for SIMP-D2-275."

    usage = conversation_db.get_stats(conn)["token_usage"]
    assert usage["responses"] == 2
    assert usage["input_tokens"] == 2700
    assert usage["cache_read_tokens"] == 1400
    assert usage["output_tokens"] == 200

    # Idempotent force re-ingest adds zero duplicates
    again = conversation_ingest.run_ingestion(force=True)
    assert again["messages_new"] == 0 and again["usage_new"] == 0

    # Incremental append resumes from byte offset
    with open(tpath, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({
            "step_index": 6, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
            "created_at": "2026-12-17T17:10:00Z", "content": "<USER_REQUEST>\nthanks\n</USER_REQUEST>",
        }) + "\n")
    inc = conversation_ingest.run_ingestion()
    assert inc["files_processed"] == 1 and inc["messages_new"] == 1
    assert conn.execute("SELECT message_count FROM sessions WHERE session_id = ?", (cid,)).fetchone()[0] == 7
    conn.close()


def test_antigravity_subagent_usage_filed_under_parent_session(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", None)
    _db(tmp_path, monkeypatch).close()

    parent_cid = "d0dcb144-fd0e-4353-9ad3-188de52079e5"
    sub_cid = "72af497c-635c-482d-bd2d-600dd8433b68"
    _agy_session(home, parent_cid, [
        {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
         "created_at": "2026-12-16T22:50:00Z", "content": "<USER_REQUEST>\nReview SIMP-D2-272\n</USER_REQUEST>"},
        {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
         "created_at": "2026-12-16T22:50:05Z", "model": "gemini-4-neon-high",
         "input_tokens": 500, "cache_read_tokens": 0, "output_tokens": 50, "content": "Launching reviewer."},
    ], title="Main Review Session")
    _agy_session(home, sub_cid, [
        {"step_index": 0, "source": "SYSTEM", "type": "SYSTEM_MESSAGE", "status": "DONE",
         "created_at": "2026-12-16T22:56:29Z",
         "content": f"<SYSTEM_MESSAGE>\n[Message] timestamp=2026-12-16T22:56:29Z sender={parent_cid} content=Review SIMP-D2-272"},
        {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
         "created_at": "2026-12-16T22:56:30Z", "model": "gemini-4-neon-high",
         "input_tokens": 10000, "cache_read_tokens": 2000, "output_tokens": 300},
    ])

    res = conversation_ingest.run_ingestion()
    assert (res["files_processed"], res["subagent_files_processed"]) == (1, 1)
    assert (res["usage_new"], res["subagent_usage_new"]) == (2, 1)

    conn = conversation_db.get_connection()
    rows = _usage_rows(conn)
    sub_row = rows[f"{sub_cid}#step-1"]
    assert (sub_row["session_id"], sub_row["agent_id"], sub_row["ticket"], sub_row["counted"]) == (
        parent_cid, sub_cid, "SIMP-D2-272", 1)
    assert conn.execute("SELECT COUNT(*) FROM sessions WHERE session_id = ?", (sub_cid,)).fetchone()[0] == 0
    conn.close()


def test_antigravity_ingest_health_and_transcript_fallback(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", None)
    _db(tmp_path, monkeypatch).close()

    cid = "11111111-2222-3333-4444-555555555555"
    # Fallback to compact transcript.jsonl when transcript_full.jsonl is absent
    _agy_session(home, cid, [
        {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
         "created_at": "2026-12-16T10:00:00Z", "content": "<USER_REQUEST>\nstale prompt\n</USER_REQUEST>"},
    ], filename="transcript.jsonl")

    now = conversation_ingest._ts_epoch("2026-12-16T11:00:00Z")
    health = conversation_ingest.ingest_health(tmp_path / "conv.db", now=now)
    assert len(health["stale"]) == 1
    assert health["stale"][0]["file"] == "11111111/transcript.jsonl"
    assert health["stale"][0]["behind_seconds"] == 3600.0

    conversation_ingest.run_ingestion()
    health_after = conversation_ingest.ingest_health(tmp_path / "conv.db", now=now)
    assert health_after["stale"] == []


def test_antigravity_multi_product_dirs_and_hooked_subagent(tmp_path, monkeypatch):
    """SIMP-D4-016: discover ~/.gemini/antigravity (2.0), antigravity-cli, and
    antigravity-ide with per-product annotations, dedupe symlinks, and still file
    subagent usage under the parent when SessionStart/PreInvocation SYSTEM_SDK
    hooks precede the dispatch SYSTEM_MESSAGE."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    monkeypatch.setattr(conversation_ingest, "_DIR_CWD_CACHE", None)
    monkeypatch.setattr(conversation_ingest, "_DEFAULT_SOURCE_DIRS", None)
    _db(tmp_path, monkeypatch).close()

    cli_cid = "aaaaaaaa-1111-2222-3333-444444444444"
    app_cid = "bbbbbbbb-1111-2222-3333-444444444444"
    ide_cid = "cccccccc-1111-2222-3333-444444444444"
    sub_cid = "dddddddd-1111-2222-3333-444444444444"

    _agy_session(home, cli_cid, [
        {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
         "created_at": "2026-12-22T20:00:00Z", "content": "<USER_REQUEST>\nCLI prompt\n</USER_REQUEST>"},
    ], title="CLI Session", product="antigravity-cli")

    _agy_session(home, app_cid, [
        {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
         "created_at": "2026-12-22T22:07:35Z", "content": "<USER_REQUEST>\nApp 2.0 prompt SIMP-D4-016\n</USER_REQUEST>"},
        {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
         "created_at": "2026-12-22T22:07:37Z", "model": "gemini-4-neon-xhigh",
         "input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 100, "content": "Working."},
    ], title="Antigravity 2.0 Session", product="antigravity")

    _agy_session(home, ide_cid, [
        {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
         "created_at": "2026-12-22T22:09:00Z", "content": "<USER_REQUEST>\nIDE prompt\n</USER_REQUEST>"},
    ], title="Antigravity IDE Session", product="antigravity-ide")

    # Hooked Antigravity 2.0 subagent: SessionStart (with decoy sender= in digest) and
    # PreInvocation SYSTEM_SDK messages precede the real SYSTEM dispatch message at step 2.
    _agy_session(home, sub_cid, [
        {"step_index": 0, "source": "SYSTEM_SDK", "type": "SYSTEM_MESSAGE", "status": "DONE",
         "created_at": "2026-12-22T22:20:08Z",
         "content": "SessionStart digest mentioning decoy sender=deadbeef-0000-0000-0000-000000000000"},
        {"step_index": 1, "source": "SYSTEM_SDK", "type": "SYSTEM_MESSAGE", "status": "DONE",
         "created_at": "2026-12-22T22:20:10Z", "content": "<reading-step>...</reading-step>"},
        {"step_index": 2, "source": "SYSTEM", "type": "SYSTEM_MESSAGE", "status": "DONE",
         "created_at": "2026-12-22T22:20:10Z",
         "content": f"<SYSTEM_MESSAGE>\n[Message] timestamp=2026-12-22T22:20:07Z sender={app_cid} content=Build SIMP-D4-016"},
        {"step_index": 3, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
         "created_at": "2026-12-22T22:20:15Z", "model": "gemini-4-neon-high",
         "input_tokens": 5000, "cache_read_tokens": 500, "output_tokens": 200},
    ], product="antigravity")

    # Health check and scan_all discovery see all three Antigravity product roots
    now = conversation_ingest._ts_epoch("2026-12-22T23:00:00Z")
    health_before = conversation_ingest.ingest_health(tmp_path / "conv.db", now=now)
    assert len(health_before["dirs"]) == 3
    assert len(health_before["stale"]) == 3
    assert len(conversation_ingest._discover_source_dirs(scan_all=True)) == 3

    res = conversation_ingest.run_ingestion()
    assert (res["files_processed"], res["subagent_files_processed"]) == (3, 1)
    assert (res["usage_new"], res["subagent_usage_new"]) == (2, 1)

    conn = conversation_db.get_connection()
    slugs = {r[0]: r[1] for r in conn.execute("SELECT session_id, slug FROM sessions").fetchall()}
    assert slugs == {
        cli_cid: "CLI Session",
        app_cid: "Antigravity 2.0 Session",
        ide_cid: "Antigravity IDE Session",
    }
    assert sub_cid not in slugs
    rows = _usage_rows(conn)
    sub_row = rows[f"{sub_cid}#step-3"]
    assert (sub_row["session_id"], sub_row["agent_id"], sub_row["ticket"], sub_row["counted"]) == (
        app_cid, sub_cid, "SIMP-D4-016", 1)
    conn.close()

    health_after = conversation_ingest.ingest_health(tmp_path / "conv.db", now=now)
    assert health_after["stale"] == []


def test_antigravity_brain_dirs_dedupes_symlinks(tmp_path, monkeypatch):
    home = tmp_path / "home"
    real_dir = home / ".gemini" / "antigravity"
    (real_dir / "brain").mkdir(parents=True)
    link_dir = home / ".gemini" / "antigravity-cli"
    try:
        link_dir.symlink_to(real_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    dirs = conversation_ingest._antigravity_brain_dirs()
    resolved = [str(d.resolve()) for d in dirs]
    assert len(resolved) == len(set(resolved))
    assert len(dirs) == 2  # antigravity-cli (symlink -> antigravity) deduped + antigravity-ide


