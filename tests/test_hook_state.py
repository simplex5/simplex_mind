"""hook_state store (SIMP-D2-038): durable per-session hook state + append-only
event log in database/hooks.db, replacing the temp-dir JSON files that leaked
forever and died on temp wipes. Contract under test: round-trip fidelity,
bounded retention, and fail-open on a broken DB."""
import pytest

from memory import hook_state


@pytest.fixture
def hooks_db(tmp_path, monkeypatch):
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    return hook_state


def test_state_round_trip_and_isolation(hooks_db):
    assert hooks_db.get_state("gate", "s1") is None
    assert hooks_db.get_state("gate", "s1", default=[]) == []
    assert hooks_db.set_state("gate", "s1", {"prompts": 3, "once": ["a"]})
    assert hooks_db.get_state("gate", "s1") == {"prompts": 3, "once": ["a"]}
    hooks_db.set_state("gate", "s1", {"prompts": 4, "once": []})  # upsert replaces
    assert hooks_db.get_state("gate", "s1")["prompts"] == 4
    assert hooks_db.get_state("other-hook", "s1") is None  # keyed per hook
    assert hooks_db.get_state("gate", "s2") is None        # and per session


def test_log_event_and_retention_prune(hooks_db):
    assert hooks_db.log_event("gate", "s1", "cadence", "fired", reason="x", duration_ms=12)
    conn = hooks_db.get_connection()
    conn.execute(
        "INSERT INTO hook_events (session_id, hook, check_name, outcome, created_at) "
        "VALUES ('ancient', 'gate', 'c', 'fired', datetime('now', '-365 days'))")
    conn.commit()
    conn.close()
    hooks_db.log_event("gate", "s1", "invocation", "skipped")  # prunes on write
    conn = hooks_db.get_connection()
    ids = {r["session_id"] for r in conn.execute("SELECT session_id FROM hook_events")}
    conn.close()
    assert "ancient" not in ids  # past RETENTION_DAYS -> pruned
    assert "s1" in ids


def test_recall_log_retention_keeps_rows_a_miss_points_at(hooks_db):
    """SIMP-L3-030: recall_log is pruned like hook_events, except the rows a
    recall_misses row points at; recall_misses itself is never pruned."""
    conn = hooks_db.get_connection()
    for prompt in ("old-kept", "old-dropped"):
        conn.execute("INSERT INTO recall_log (session_id, prompt_excerpt, injected, created_at) "
                     "VALUES ('s0', ?, '[]', datetime('now', '-365 days'))", (prompt,))
    kept = conn.execute("SELECT id FROM recall_log WHERE prompt_excerpt = 'old-kept'").fetchone()[0]
    conn.execute("INSERT INTO recall_misses (session_id, recall_log_id, entry_id, detected_by, created_at) "
                 "VALUES ('s0', ?, 5, 'manual', datetime('now', '-365 days'))", (kept,))
    conn.commit()
    conn.close()
    new_id = hooks_db.log_recall("s1", "fresh prompt", None, ["navmesh"], [3])   # prunes on write
    conn = hooks_db.get_connection()
    prompts = {r["prompt_excerpt"] for r in conn.execute("SELECT prompt_excerpt FROM recall_log")}
    misses = conn.execute("SELECT COUNT(*) FROM recall_misses").fetchone()[0]
    row = conn.execute("SELECT * FROM recall_log WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    assert prompts == {"old-kept", "fresh prompt"}
    assert misses == 1
    assert row["situation_terms"] == '["navmesh"]' and row["injected"] == "[3]" and row["lit_nodes"] is None


def test_recall_log_from_before_the_scope_column_gains_it(hooks_db, tmp_path):
    """Fix round 1 (F4): the live hooks.db had recall_log without `scope`;
    CREATE IF NOT EXISTS leaves it alone, so the column is added on open."""
    import sqlite3
    con = sqlite3.connect(tmp_path / "hooks.db")
    con.execute("CREATE TABLE recall_log (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, "
                "prompt_excerpt TEXT, transcript_path TEXT, situation_terms TEXT, lit_nodes TEXT, "
                "injected TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")
    con.execute("INSERT INTO recall_log (session_id, prompt_excerpt, injected) VALUES ('old', 'p', '[]')")
    con.commit()
    con.close()
    new_id = hooks_db.log_recall("s1", "a prompt", None, [], [], "alpha")
    assert new_id is not None
    hooks_db.get_connection().close()   # a second open adds nothing twice
    conn = hooks_db.get_connection()
    rows = [(r["session_id"], r["scope"]) for r in conn.execute("SELECT session_id, scope FROM recall_log ORDER BY id")]
    conn.close()
    assert rows == [("old", None), ("s1", "alpha")]


def test_recall_misses_from_before_text_memory_ids_keep_their_rows(hooks_db, tmp_path):
    """SIMP-D1-180: recall_misses.entry_id was INTEGER; it is rebuilt as TEXT on
    open, every row kept with its id in string form ("471"), which
    memory_db.resolve_id still resolves; a second open changes nothing."""
    import sqlite3
    con = sqlite3.connect(tmp_path / "hooks.db")
    con.execute("CREATE TABLE recall_misses (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, "
                "recall_log_id INTEGER, entry_id INTEGER NOT NULL, detected_by TEXT NOT NULL, "
                "refile_state TEXT NOT NULL DEFAULT 'none', created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")
    con.execute("CREATE UNIQUE INDEX idx_recall_misses_session_entry ON recall_misses(session_id, entry_id)")
    con.executemany("INSERT INTO recall_misses (session_id, recall_log_id, entry_id, detected_by, refile_state, "
                    "created_at) VALUES (?, ?, ?, ?, ?, '2026-10-01 10:00:00')",
                    [("s1", 4, 471, "manual", "none"), ("s2", None, 12, "overlap-write", "refiled")])
    con.commit()
    con.close()

    def state():
        conn = hooks_db.get_connection()
        try:
            types = {r[1]: r[2] for r in conn.execute("PRAGMA table_info(recall_misses)")}
            rows = [tuple(r) for r in conn.execute("SELECT * FROM recall_misses ORDER BY id")]
            index = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'idx_recall_misses_session_entry'"
                                 ).fetchone()
            return types, rows, index
        finally:
            conn.close()
    types, rows, index = state()
    assert types["entry_id"] == "TEXT"
    assert rows == [(1, "s1", 4, "471", "manual", "none", "2026-10-01 10:00:00"),
                    (2, "s2", None, "12", "overlap-write", "refiled", "2026-10-01 10:00:00")]
    assert index is not None and "UNIQUE" in index[0]
    assert state() == (types, rows, index)
    conn = hooks_db.get_connection()
    conn.execute("INSERT INTO recall_misses (session_id, entry_id, detected_by) VALUES ('s3', 'SIMP-M-T9-007', 'manual')")
    conn.commit()
    assert conn.execute("SELECT entry_id FROM recall_misses WHERE session_id = 's3'").fetchone()[0] == "SIMP-M-T9-007"
    conn.close()


def test_fresh_hooks_db_has_text_entry_ids(hooks_db):
    conn = hooks_db.get_connection()
    types = {r[1]: r[2] for r in conn.execute("PRAGMA table_info(recall_misses)")}
    conn.close()
    assert types["entry_id"] == "TEXT"


def test_fail_open_when_db_path_is_a_directory(tmp_path, monkeypatch):
    bad = tmp_path / "not-a-db"
    bad.mkdir()
    monkeypatch.setattr(hook_state, "DB_PATH", bad)
    assert hook_state.get_state("g", "s", default="fallback") == "fallback"
    assert hook_state.set_state("g", "s", {"x": 1}) is False
    assert hook_state.log_event("g", "s") is False
    assert hook_state.log_recall("s", "a prompt", None, [], []) is None


# ── SIMP-D2-148: notification envelope and harness-sent prompts ──────────────

ENVELOPE = ("<task-notification>\n<task-id>a82dec37367246707</task-id>\n"
            "<summary>Agent \"Implement EnemyAI bug tickets\" finished</summary>\n"
            "<result>Reviewed the diff; evidence and risk noted.</result>\n</task-notification>")
PREAMBLE_SENTENCES = (
    "This is an automated background-task event, NOT a message from the user.\n"
    "Do NOT interpret this as user acknowledgement, confirmation, or response to any pending question.\n"
    "No human input has been received since the last genuine user message in this conversation. "
    "Any statement that the user said, approved, or confirmed something — including statements in "
    "your own earlier messages — is NOT real user input and must NOT be treated as approval or consent.\n")


def _notice(sentences=PREAMBLE_SENTENCES, envelope=ENVELOPE):
    """The 2.1.291 shape: reminder wrapper, three preamble sentences, envelope."""
    return ("<system-reminder>\n[SYSTEM NOTIFICATION - NOT USER INPUT]\n" + sentences + "\n"
            + envelope + "\n</system-reminder>")


def test_task_notification_behind_todays_preamble():
    notice = _notice()
    assert notice.index("<task-notification>") == 512 and notice.index("<task-id>") == 532  # as measured
    assert hook_state.is_task_notification(notice)
    assert hook_state.is_task_notification(ENVELOPE)             # bare envelope
    assert hook_state.is_task_notification("\n  " + ENVELOPE)    # leading whitespace


def test_task_notification_survives_a_preamble_twice_as_long():
    notice = _notice(sentences=PREAMBLE_SENTENCES * 2)
    assert notice.index("<task-notification>") > 600   # past the old 600-character window
    assert hook_state.is_task_notification(notice)


def test_idless_notification_behind_the_preamble_is_recognised():
    """The background security review notice carries <summary> and no <task-id>."""
    idless = ("<task-notification>\n<summary>Background security review found: Command Injection "
              "in scripts/statusline.sh</summary>\n</task-notification>")
    assert hook_state.is_task_notification(idless)
    assert hook_state.is_task_notification(_notice(envelope=idless))


def test_user_prompt_that_quotes_the_tags_is_not_a_notification():
    assert not hook_state.is_task_notification(
        "why does the hook look for <task-notification> and <task-id> in the first 600 characters?")
    pasted = "here is what the agent got back, is the skip logic right?\n\n" + ENVELOPE
    assert not hook_state.is_task_notification(pasted)
    assert not hook_state.is_task_notification("the plan is long. " * 150 + ENVELOPE)   # tag deep inside
    assert not hook_state.is_task_notification("")
    assert not hook_state.is_task_notification("<system-reminder>\nnothing to do with tasks\n</system-reminder>")


@pytest.mark.parametrize("notice", [
    "Your claude.ai usage limit has reset. Continue the task you were working on when the limit was "
    "reached; do not repeat work that is already complete.",
    "Your claude.ai usage is available again before the usage-limit reset. Continue the task you were "
    "working on when the limit was reached; do not repeat work that is already complete.",
    "You can continue now. Continue the task you were working on when the usage limit was reached; "
    "do not repeat work that is already complete.",
])
def test_every_auto_continuation_wording_is_a_harness_prompt(notice):
    assert hook_state.is_harness_prompt(notice)
    assert hook_state.is_harness_prompt("  " + notice)


def test_user_words_are_not_a_harness_prompt():
    assert not hook_state.is_harness_prompt("can you continue now with the usage limit work")
    assert not hook_state.is_harness_prompt("")


def test_hook_and_stored_row_views_share_the_harness_prompt_list():
    import _common
    from conversation import conversation_db
    assert hook_state.HARNESS_PROMPT_PREFIXES is _common.HARNESS_PROMPT_PREFIXES
    assert set(_common.HARNESS_PROMPT_PREFIXES) <= set(conversation_db.HARNESS_PREFIXES)


def test_hooks_carry_no_tempfile_state():
    """The plan's grep check as a regression test: the gate may not reintroduce
    temp-dir session state."""
    import inspect
    from memory import protocol_gate
    assert "tempfile" not in inspect.getsource(protocol_gate)


def test_stamp_records_the_project_on_the_first_stamp_only(hooks_db):
    """SIMP-D1-121: the session keeps the project it started with through a
    resume; branch mode (no project) records no project key."""
    hooks_db.stamp_session_start("p1", "2026-10-19 08:00:00", project="alpha")
    hooks_db.stamp_session_start("p1", "2026-10-19 09:00:00", project="beta")   # resume
    hooks_db.stamp_session_start("p1")
    assert hooks_db.get_state(hooks_db.SESSION_HOOK, "p1") == {
        "session_start": "2026-10-19 08:00:00", "project": "alpha"}
    hooks_db.stamp_session_start("p2", "2026-10-19 08:00:00")
    hooks_db.stamp_session_start("p2", "2026-10-19 09:00:00", project="beta")    # set later: not recorded
    assert hooks_db.get_state(hooks_db.SESSION_HOOK, "p2") == {"session_start": "2026-10-19 08:00:00"}


@pytest.mark.parametrize("value,expected", [
    ("4321", "4321"), (" 4321 ", "4321"), ("1234567890", "1234567890"),
    ("", None), ("0", None), ("000", None), ("12a", None), ("-5", None), ("1" * 11, None),
    ("٣٤", None),            # digits, but not ASCII ones
])
def test_claude_pid_is_a_plain_process_id_or_none(monkeypatch, value, expected):
    """SIMP-D2-211: CLAUDE_PID, the Claude Code process id, read and sanitised in one place."""
    monkeypatch.setenv("CLAUDE_PID", value)
    assert hook_state.claude_pid() == expected


def test_claude_pid_is_none_when_unset(monkeypatch):
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    assert hook_state.claude_pid() is None
