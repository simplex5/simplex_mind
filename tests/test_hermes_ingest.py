"""Tests for the Hermes state.db conversation ingest adapter (SIMP-D2-060)."""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "utils" / "agent_skills" / "conversation"))
import hermes_ingest
import hermes_cli
import conversation_db


def _target_db(tmp_path, monkeypatch):
    """Fresh conversation_history.db in tmp, monkeypatched into conversation_db."""
    db = tmp_path / "conversation_history.db"
    monkeypatch.setattr(conversation_db, "DB_PATH", db)
    return db


def _make_hermes_db(tmp_path):
    db = tmp_path / "state.db"
    con = sqlite3.connect(db)
    con.execute("""CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT, title TEXT,
        cwd TEXT, git_branch TEXT, started_at REAL, last_activity_at REAL,
        message_count INTEGER, profile_name TEXT, archived INTEGER DEFAULT 0)""")
    con.execute("""CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT,
        content TEXT, timestamp REAL, token_count INTEGER, active INTEGER DEFAULT 1,
        compacted INTEGER DEFAULT 0, tool_name TEXT)""")
    con.execute("INSERT INTO sessions VALUES ('s1','tui','Test','H:/projects/simplex_mind','develop-hermesTUI',1786259381.5,1786259400.0,2,'default',0)")
    con.execute("INSERT INTO messages (id,session_id,role,content,timestamp,token_count,active) VALUES (1,'s1','user','hello',1786259382.0,5,1)")
    con.execute("INSERT INTO messages (id,session_id,role,content,timestamp,token_count,active) VALUES (2,'s1','assistant','hi there',1786259390.0,7,1)")
    con.execute("INSERT INTO messages (id,session_id,role,content,timestamp,token_count,active) VALUES (3,'s1','tool','result...',1786259391.0,99,1)")
    con.execute("""CREATE TABLE session_model_usage (session_id TEXT, model TEXT,
        input_tokens INTEGER, output_tokens INTEGER, cache_read_tokens INTEGER,
        cache_write_tokens INTEGER, last_seen REAL)""")
    con.execute("INSERT INTO session_model_usage VALUES ('s1','kimi-k3',1000,200,5000,300,1786259400.0)")
    con.commit()
    con.close()
    return db


def test_collect_sessions_maps_fields(tmp_path):
    db = _make_hermes_db(tmp_path)
    sessions = hermes_ingest.collect_sessions(db, allowed_cwds={"h:/projects/simplex_mind"})
    assert len(sessions) == 1
    s = sessions["s1"]
    assert s["slug"] == "Test"
    assert s["git_branch"] == "develop-hermesTUI"
    msgs = s["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]  # tool role skipped
    assert msgs[0]["uuid"] == "hermes-s1-1"
    assert msgs[0]["timestamp"].startswith("2026-")  # ISO-8601, not unix float


def test_ingest_is_incremental(tmp_path, monkeypatch):
    """Second run ingests only new messages; watermark lives in ingest_state."""
    hermes_db = _make_hermes_db(tmp_path)
    _target_db(tmp_path, monkeypatch)
    allowed = {"h:/projects/simplex_mind"}

    with conversation_db.get_connection() as conn:
        stats1 = hermes_ingest.ingest_hermes(hermes_db, conn, allowed)
        conn.commit()
    assert stats1["messages_inserted"] == 2

    # Append a new message to the Hermes fixture
    con = sqlite3.connect(hermes_db)
    con.execute("INSERT INTO messages (id,session_id,role,content,timestamp,token_count,active) VALUES (4,'s1','user','again',1786259395.0,3,1)")
    con.commit()
    con.close()

    with conversation_db.get_connection() as conn:
        stats2 = hermes_ingest.ingest_hermes(hermes_db, conn, allowed)
        conn.commit()
    assert stats2["messages_inserted"] == 1  # only the new one

    # Third run: nothing new
    with conversation_db.get_connection() as conn:
        stats3 = hermes_ingest.ingest_hermes(hermes_db, conn, allowed)
        conn.commit()
        assert stats3["messages_inserted"] == 0
        rows = conversation_db.get_session_messages(conn, "s1")
    assert len(rows) == 3


def test_usage_rows_from_session_model_usage(tmp_path, monkeypatch):
    """Per-session-per-model usage lands in message_usage; idempotent re-run."""
    hermes_db = _make_hermes_db(tmp_path)
    _target_db(tmp_path, monkeypatch)
    allowed = {"h:/projects/simplex_mind"}

    with conversation_db.get_connection() as conn:
        stats = hermes_ingest.ingest_hermes(hermes_db, conn, allowed)
        conn.commit()
        assert stats["usage_inserted"] == 1
        row = conn.execute("SELECT * FROM message_usage").fetchone()
    assert row["uuid"] == "hermes-usage-s1-kimi-k3"
    assert row["input_tokens"] == 1000
    assert row["output_tokens"] == 200
    assert row["cache_read_tokens"] == 5000
    assert row["cache_creation_tokens"] == 300  # cache_write -> cache_creation
    assert row["timestamp"].startswith("2026-")

    with conversation_db.get_connection() as conn:
        stats2 = hermes_ingest.ingest_hermes(hermes_db, conn, allowed)
        conn.commit()
    assert stats2["usage_inserted"] == 0  # unchanged values -> no rewrite

    # Tokens grow -> the row is UPDATED (session_model_usage is cumulative)
    con = sqlite3.connect(hermes_db)
    con.execute("UPDATE session_model_usage SET input_tokens = 2500 WHERE session_id='s1'")
    con.commit()
    con.close()
    with conversation_db.get_connection() as conn:
        stats3 = hermes_ingest.ingest_hermes(hermes_db, conn, allowed)
        conn.commit()
        row = conn.execute("SELECT input_tokens FROM message_usage").fetchone()
    assert stats3["usage_inserted"] == 1
    assert row["input_tokens"] == 2500


def test_cli_source_hermes_dry_run(tmp_path, monkeypatch, capsys):
    """--source hermes --dry-run reports sessions without writing."""
    hermes_db = _make_hermes_db(tmp_path)
    _target_db(tmp_path, monkeypatch)
    monkeypatch.setattr(hermes_ingest, "hermes_db_path", lambda: hermes_db)
    monkeypatch.setattr(hermes_ingest, "hermes_db_available", lambda: True)
    import conversation_ingest
    monkeypatch.setattr(
        hermes_cli, "_hermes_allowed_cwds",
        lambda ci: {"h:/projects/simplex_mind"})
    monkeypatch.setattr(sys, "argv",
                        ["conversation_ingest.py", "--source", "hermes", "--dry-run"])
    conversation_ingest.main()
    out = capsys.readouterr().out
    assert "hermes" in out.lower()
    # dry-run wrote nothing
    with conversation_db.get_connection() as conn:
        assert conversation_db.get_stats(conn)["total_messages"] == 0


def test_cli_source_all_without_claude_dirs_still_runs_hermes(tmp_path, monkeypatch, capsys):
    """SIMP-L3-003: --source all on a machine with no Claude transcript dirs skips
    the Claude half and still runs Hermes, instead of exiting 1."""
    hermes_db = _make_hermes_db(tmp_path)
    _target_db(tmp_path, monkeypatch)
    monkeypatch.setattr(hermes_ingest, "hermes_db_path", lambda: hermes_db)
    monkeypatch.setattr(hermes_ingest, "hermes_db_available", lambda: True)
    import conversation_ingest
    monkeypatch.setattr(hermes_cli, "_hermes_allowed_cwds",
                        lambda ci: {"h:/projects/simplex_mind"})
    # No Claude transcript folder on this machine: the real run_ingestion finds none.
    monkeypatch.setattr(conversation_ingest, "_default_source_dirs", lambda: [tmp_path / "missing"])
    monkeypatch.setattr(sys, "argv",
                        ["conversation_ingest.py", "--source", "all", "--dry-run"])
    conversation_ingest.main()
    out = capsys.readouterr().out
    assert "Claude ingestion skipped: no source directories found" in out
    assert "Hermes: 1 sessions, 2 messages (dry run)" in out


def _hermes_only_cli(monkeypatch, *flags):
    """conversation_ingest.main() with --source hermes and `flags`; Hermes ingestion
    recorded instead of run."""
    import conversation_ingest
    ran = []
    monkeypatch.setattr(hermes_cli, "run_hermes_ingestion",
                        lambda ci, dry_run=False: ran.append(dry_run) or {"sessions_seen": 0, "messages_inserted": 0})
    monkeypatch.setattr(sys, "argv", ["conversation_ingest.py", "--source", "hermes", *flags])
    conversation_ingest.main()
    return ran


def test_cli_source_hermes_stats_shows_stats(tmp_path, monkeypatch):
    """--source hermes --stats shows the stats, as without --source; it ingests nothing."""
    import conversation_ingest
    shown = []
    monkeypatch.setattr(conversation_ingest, "show_stats", lambda: shown.append(True))
    assert _hermes_only_cli(monkeypatch, "--stats") == []
    assert shown == [True]


def test_cli_source_hermes_rebuild_headers_rebuilds(tmp_path, monkeypatch, capsys):
    """--source hermes --rebuild-headers rebuilds the headers; it ingests nothing."""
    import conversation_ingest
    monkeypatch.setattr(conversation_ingest, "rebuild_headers", lambda only_missing: 3)
    assert _hermes_only_cli(monkeypatch, "--rebuild-headers") == []
    assert "Rebuilt header/keywords for 3 session(s)" in capsys.readouterr().out


def test_cli_source_hermes_log_writes_one_line_and_never_exits_nonzero(tmp_path, monkeypatch):
    """--source hermes --log keeps the --log contract (SIMP-D1-051): one log line,
    no exit, also when Hermes has no state.db."""
    import conversation_ingest
    monkeypatch.setattr(conversation_ingest, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(hermes_ingest, "hermes_db_path", lambda: tmp_path / "missing" / "state.db")
    monkeypatch.setattr(sys, "argv", ["conversation_ingest.py", "--source", "hermes", "--log"])
    conversation_ingest.main()                                     # no SystemExit
    lines = (tmp_path / "logs" / "conversation_ingest.log").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and " ERROR: Hermes state.db not found at " in lines[0]
    monkeypatch.setattr(hermes_cli, "run_hermes_ingestion",
                        lambda ci, dry_run=False: 1 / 0)               # an exception is logged too
    conversation_ingest.main()
    text = (tmp_path / "logs" / "conversation_ingest.log").read_text(encoding="utf-8")
    assert " EXCEPTION:" in text and "ZeroDivisionError" in text


def test_hermes_db_path_honors_hermes_home(monkeypatch, tmp_path):
    """HERMES_HOME env override wins over platform default (SIMP-D1-061)."""
    custom_home = tmp_path / "custom_hermes_home"
    monkeypatch.setenv("HERMES_HOME", str(custom_home))
    path = hermes_ingest.hermes_db_path()
    assert path == custom_home / "state.db"


@pytest.mark.skipif(sys.platform == "win32", reason="the POSIX default")
def test_hermes_db_path_posix_default(monkeypatch, tmp_path):
    """POSIX default is ~/.hermes/state.db, NOT ~/.local/share/hermes (SIMP-D1-061);
    the lookup is hermes_bridge/hermes_home.py (SIMP-D1-250)."""
    monkeypatch.delenv("HERMES_HOME", raising=False)
    monkeypatch.delenv("HERMES_DATA_DIR_SUFFIX", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    path = hermes_ingest.hermes_db_path()
    assert path == tmp_path / ".hermes" / "state.db"


# ── SIMP-D1-198 F4: the cron --log path ingests Hermes when the source is 'all' ──

def _log_lines(tmp_path):
    return (tmp_path / "logs" / "conversation_ingest.log").read_text(encoding="utf-8").splitlines()


def _cron_cli(tmp_path, monkeypatch, *flags):
    """conversation_ingest.main() as cron runs it (--quiet --log), its log in tmp."""
    import conversation_ingest
    monkeypatch.setattr(conversation_ingest, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(hermes_cli, "_hermes_allowed_cwds", lambda ci: {"h:/projects/simplex_mind"})
    monkeypatch.setattr(conversation_ingest, "_default_source_dirs", lambda: [tmp_path / "no-claude-dir"])
    monkeypatch.setattr(sys, "argv", ["conversation_ingest.py", "--quiet", "--log", *flags])
    conversation_ingest.main()                                     # never a SystemExit
    return conversation_ingest


def _with_hermes_db(tmp_path, monkeypatch):
    hermes_db = _make_hermes_db(tmp_path)
    monkeypatch.setattr(hermes_ingest, "hermes_db_path", lambda: hermes_db)
    return hermes_db


def test_cron_log_with_a_hermes_state_db_ingests_hermes(tmp_path, monkeypatch):
    """No --source and a Hermes state.db: the source resolves to 'all', and the one
    log line carries the Claude half and the Hermes half; Hermes rows are stored."""
    _with_hermes_db(tmp_path, monkeypatch)
    _target_db(tmp_path, monkeypatch)
    _cron_cli(tmp_path, monkeypatch)
    lines = _log_lines(tmp_path)
    assert len(lines) == 1
    assert lines[0].endswith(" claude skipped: no source directories found; ok: hermes 1 sessions, 2 messages")
    with conversation_db.get_connection() as conn:
        assert len(conversation_db.get_session_messages(conn, "s1")) == 2
    _cron_cli(tmp_path, monkeypatch, "--source", "all")              # explicit 'all', incremental
    assert _log_lines(tmp_path)[1].endswith("; ok: hermes 0 sessions, 0 messages")   # nothing new


def test_cron_log_all_with_claude_transcripts_keeps_the_claude_line(tmp_path, monkeypatch):
    import conversation_ingest
    _with_hermes_db(tmp_path, monkeypatch)
    _target_db(tmp_path, monkeypatch)
    monkeypatch.setattr(conversation_ingest, "run_ingestion", lambda **kw: {
        "files_processed": 2, "messages_new": 5, "usage_new": 3, "unresolved_dirs": [], "subagent_errors": []})
    _cron_cli(tmp_path, monkeypatch)
    (line,) = _log_lines(tmp_path)
    assert line.endswith(" ok: 2 files, 5 new messages, 3 usage rows; ok: hermes 1 sessions, 2 messages")


def test_cron_log_on_a_claude_only_machine_is_unchanged(tmp_path, monkeypatch):
    """No Hermes state.db (conftest's HERMES_HOME is empty): 'claude' only, the line
    as before, and Hermes ingestion is never called."""
    import conversation_ingest
    called = []
    monkeypatch.setattr(hermes_cli, "run_hermes_ingestion", lambda ci, dry_run=False: called.append(1))
    monkeypatch.setattr(conversation_ingest, "run_ingestion", lambda **kw: {
        "files_processed": 1, "messages_new": 4, "usage_new": 2, "unresolved_dirs": [], "subagent_errors": []})
    _cron_cli(tmp_path, monkeypatch)
    (line,) = _log_lines(tmp_path)
    assert line.endswith(" ok: 1 files, 4 new messages, 2 usage rows") and "hermes" not in line
    assert called == []
    monkeypatch.setattr(conversation_ingest, "run_ingestion", lambda **kw: {"error": "No source directories found"})
    _cron_cli(tmp_path, monkeypatch)
    assert _log_lines(tmp_path)[1].endswith(" ERROR: No source directories found")   # still an error there


def test_cron_log_all_logs_one_line_on_errors_and_never_exits(tmp_path, monkeypatch):
    import conversation_ingest
    _with_hermes_db(tmp_path, monkeypatch)
    _target_db(tmp_path, monkeypatch)
    monkeypatch.setattr(hermes_cli, "run_hermes_ingestion",
                        lambda ci, dry_run=False: {"error": "Hermes ingest failed: database is locked",
                                               "messages_inserted": 0})
    _cron_cli(tmp_path, monkeypatch)
    (line,) = _log_lines(tmp_path)
    assert line.endswith(" claude skipped: no source directories found; ERROR: Hermes ingest failed: database is locked")
    # the Claude half raising still lets the Hermes half run and log
    monkeypatch.setattr(conversation_ingest, "run_ingestion", lambda **kw: 1 / 0)
    monkeypatch.setattr(hermes_cli, "run_hermes_ingestion",
                        lambda ci, dry_run=False: {"sessions_seen": 1, "messages_inserted": 0})
    _cron_cli(tmp_path, monkeypatch, "--source", "all")
    text = "\n".join(_log_lines(tmp_path)[1:])
    assert " EXCEPTION:" in text and "ZeroDivisionError" in text and text.endswith("; ok: hermes 1 sessions, 0 messages")


# ── SIMP-D1-198 fix round 1: incremental chunks continue the session's numbering ──

def _add_hermes_messages(hermes_db, *rows):
    con = sqlite3.connect(hermes_db)
    for mid, role, content, ts in rows:
        con.execute("INSERT INTO messages (id,session_id,role,content,timestamp,token_count,active) "
                    "VALUES (?,'s1',?,?,?,1,1)", (mid, role, content, ts))
    con.commit()
    con.close()


def _ingest(hermes_db):
    with conversation_db.get_connection() as conn:
        stats = hermes_ingest.ingest_hermes(hermes_db, conn, {"h:/projects/simplex_mind"})
        conn.commit()
    return stats


def _stored(sid="s1"):
    with conversation_db.get_connection() as conn:
        return [(r["sequence_num"], r["content"]) for r in conversation_db.get_session_messages(conn, sid)]


def test_an_incremental_chunk_continues_the_numbering(tmp_path, monkeypatch):
    """Ingesting after every turn: each turn's chunk numbers on from the stored
    maximum, so the session reads in order (it restarted at 1 and interleaved)."""
    hermes_db = _make_hermes_db(tmp_path)
    _target_db(tmp_path, monkeypatch)
    _ingest(hermes_db)
    _add_hermes_messages(hermes_db, (4, "user", "turn2 q", 1786259395.0), (5, "assistant", "turn2 a", 1786259396.0))
    _ingest(hermes_db)
    _add_hermes_messages(hermes_db, (6, "user", "turn3 q", 1786259397.0))
    _ingest(hermes_db)
    assert _stored() == [(1, "hello"), (2, "hi there"), (3, "turn2 q"), (4, "turn2 a"), (5, "turn3 q")]


def test_sessions_stored_with_the_old_numbering_are_renumbered_once(tmp_path, monkeypatch):
    """Rows an earlier ingest numbered from 1 in every chunk are put in Hermes
    message order on the next ingest; a session numbered right is left alone."""
    hermes_db = _make_hermes_db(tmp_path)
    _target_db(tmp_path, monkeypatch)
    _ingest(hermes_db)
    _add_hermes_messages(hermes_db, (4, "user", "turn2 q", 1786259395.0), (5, "assistant", "turn2 a", 1786259396.0))
    _ingest(hermes_db)
    with conversation_db.get_connection() as conn:     # what the old ingest stored
        conn.executemany("UPDATE messages SET sequence_num = ? WHERE uuid = ?",
                         [(1, "hermes-s1-4"), (2, "hermes-s1-5")])
        conversation_db.upsert_session(conn, session_id="claude-1", slug="c", source_file="c.jsonl",
                                       git_branch="develop", first_message_at="2026-01-01T00:00:00Z",
                                       last_message_at="2026-01-01T00:00:00Z", message_count=2)
        for uuid in ("c-a", "c-b"):
            conversation_db.insert_message(conn, uuid=uuid, session_id="claude-1", role="user",
                                           content=uuid, timestamp="2026-01-01T00:00:00Z", sequence_num=0)
        conn.commit()
    assert _stored()[:2] == [(1, "hello"), (1, "turn2 q")]          # interleaved
    stats = _ingest(hermes_db)
    assert stats["sessions_renumbered"] == 1
    assert _stored() == [(1, "hello"), (2, "hi there"), (3, "turn2 q"), (4, "turn2 a")]
    assert [s for s, _ in _stored("claude-1")] == [0, 0]               # a Claude session is never touched
    assert _ingest(hermes_db)["sessions_renumbered"] == 0              # idempotent
