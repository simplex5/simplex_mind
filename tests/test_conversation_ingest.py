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
