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


# ── SIMP-D2-211 piece 2: the per-process record ──────────────────────────────

def _process_row(db, pid, text):
    conn = db.get_connection()
    conn.execute("INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) VALUES (?, ?, ?)",
                 (f"pid-{pid}", db.PROCESS_HOOK, text))
    conn.commit()
    conn.close()


def test_read_tells_no_row_unreadable_and_the_record_apart(hooks_db):
    assert hooks_db.read_process_record("111") == ("none", {})
    assert hooks_db.read_process_record(None) == ("none", {})
    _process_row(hooks_db, "111", "{not json")
    assert hooks_db.read_process_record("111") == ("unreadable", {})
    _process_row(hooks_db, "111", "[1, 2]")
    assert hooks_db.read_process_record("111") == ("unreadable", {})
    _process_row(hooks_db, "111", "{}")
    assert hooks_db.read_process_record("111") == ("ok", {})                          # neither key
    _process_row(hooks_db, "111", '{"current": ""}')
    assert hooks_db.read_process_record("111") == ("ok", {"current": ""})             # no pending key
    _process_row(hooks_db, "111", '{"current": "alpha", "pending": ""}')
    assert hooks_db.read_process_record("111") == ("ok", {"current": "alpha", "pending": ""})
    _process_row(hooks_db, "111", '{"pending": "beta"}')
    assert hooks_db.read_process_record("111") == ("ok", {"pending": "beta"})         # no current key
    _process_row(hooks_db, "111", '{"current": 7, "pending": null, "other": "x"}')
    assert hooks_db.read_process_record("111") == ("ok", {})                          # not strings: absent


def test_read_is_unreadable_on_a_broken_db_and_never_raises(hooks_db, tmp_path, monkeypatch):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(hooks_db, "DB_PATH", bad)
    assert hooks_db.read_process_record("111") == ("unreadable", {})


def test_the_record_is_a_process_row_never_a_session_row(hooks_db):
    assert hooks_db.set_process_pending("111", "beta")
    conn = hooks_db.get_connection()
    rows = [tuple(r) for r in conn.execute("SELECT session_id, hook FROM hook_session_state")]
    conn.close()
    assert rows == [("pid-111", "process")]
    assert hooks_db.get_state(hooks_db.SESSION_HOOK, "pid-111") is None


def test_seed_writes_only_where_no_row_exists(hooks_db):
    assert hooks_db.seed_process_record("111", "alpha")
    assert hooks_db.read_process_record("111") == ("ok", {"current": "alpha"})
    assert hooks_db.seed_process_record("111", "beta")                  # ran, changed nothing
    assert hooks_db.read_process_record("111") == ("ok", {"current": "alpha"})
    _process_row(hooks_db, "222", "{not json")
    assert hooks_db.seed_process_record("222", "beta")
    assert hooks_db.read_process_record("222") == ("unreadable", {})   # an unreadable row is left too
    assert hooks_db.seed_process_record("333", "")
    assert hooks_db.read_process_record("333") == ("ok", {"current": ""})


def test_set_current_keeps_or_drops_pending_as_told(hooks_db):
    assert hooks_db.set_process_current("111", "alpha", keep_pending=True)       # no row yet
    assert hooks_db.read_process_record("111") == ("ok", {"current": "alpha"})
    assert hooks_db.set_process_pending("111", "beta")
    assert hooks_db.set_process_current("111", "gamma", keep_pending=True)
    assert hooks_db.read_process_record("111") == ("ok", {"current": "gamma", "pending": "beta"})
    assert hooks_db.set_process_current("111", "", keep_pending=False)
    assert hooks_db.read_process_record("111") == ("ok", {"current": ""})
    _process_row(hooks_db, "111", "{not json")
    assert hooks_db.set_process_current("111", "alpha", keep_pending=True)       # an unreadable row is replaced
    assert hooks_db.read_process_record("111") == ("ok", {"current": "alpha"})


def test_set_pending_keeps_current(hooks_db):
    assert hooks_db.set_process_pending("111", "beta")                           # no row: pending alone
    assert hooks_db.read_process_record("111") == ("ok", {"pending": "beta"})
    assert hooks_db.set_process_current("111", "alpha", keep_pending=True)
    assert hooks_db.set_process_pending("111", "")                               # a switch to no project
    assert hooks_db.read_process_record("111") == ("ok", {"current": "alpha", "pending": ""})
    assert hooks_db.set_process_pending("111", "gamma")
    assert hooks_db.read_process_record("111") == ("ok", {"current": "alpha", "pending": "gamma"})


def test_each_record_write_fails_open_on_a_broken_db(hooks_db, tmp_path, monkeypatch):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(hooks_db, "DB_PATH", bad)
    assert hooks_db.seed_process_record("111", "alpha") is False
    assert hooks_db.set_process_current("111", "alpha", keep_pending=False) is False
    assert hooks_db.set_process_pending("111", "alpha") is False
    assert bad.read_bytes() == b"this is not sqlite" * 100
    assert hooks_db.seed_process_record(None, "alpha") is False


def test_a_record_write_holds_the_write_lock_from_its_read_to_its_write(hooks_db, monkeypatch):
    """BEGIN IMMEDIATE before the read: while one write has read the row, another
    connection cannot start a write, so neither can lose the other's field."""
    import sqlite3
    assert hooks_db.set_process_current("111", "alpha", keep_pending=False)
    real, probes = hooks_db.process_record_from_text, []

    def probe(text):
        other = sqlite3.connect(str(hooks_db.DB_PATH), timeout=0)
        try:
            other.execute("BEGIN IMMEDIATE")
            probes.append("free")
            other.rollback()
        except sqlite3.OperationalError:
            probes.append("locked")
        finally:
            other.close()
        return real(text)
    monkeypatch.setattr(hooks_db, "process_record_from_text", probe)
    assert hooks_db.set_process_pending("111", "beta")
    assert probes == ["locked"]
    monkeypatch.setattr(hooks_db, "process_record_from_text", real)
    assert hooks_db.read_process_record("111") == ("ok", {"current": "alpha", "pending": "beta"})


def test_a_pending_write_and_a_current_write_keep_each_others_field(hooks_db):
    """A pending write and a current write, one after the other, keep both
    fields (the lock itself is the test above)."""
    assert hooks_db.set_process_current("111", "alpha", keep_pending=True)
    assert hooks_db.set_process_pending("111", "beta")
    assert hooks_db.set_process_current("111", "alpha", keep_pending=True)
    assert hooks_db.read_process_record("111") == ("ok", {"current": "alpha", "pending": "beta"})


@pytest.mark.parametrize("pid,own,session,expected", [
    ("111", None, "s9", "111"),             # a hook with no CLAUDE_CODE_SESSION_ID: trusted
    ("111", "", "s9", "111"),               # empty counts as unset
    ("111", "s9", "s9", "111"),             # the payload's own session
    ("111", "a/b", "a_b", "111"),           # spelt the hooks' way on both sides
    ("111", "other", "s9", None),           # a foreign shell: the tab's real session differs
    (None, None, "s9", None),               # no CLAUDE_PID
    ("0", "s9", "s9", None),
])
def test_process_key(monkeypatch, pid, own, session, expected):
    for name, value in (("CLAUDE_PID", pid), ("CLAUDE_CODE_SESSION_ID", own)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    assert hook_state.process_key(session) == expected


# ── a Hermes session's own project record (SIMP-D1-260) ──────────────────────

def _env(monkeypatch, **values):
    for name in ("HERMES_SESSION_ID", "CLAUDE_PID", "CLAUDE_CODE_SESSION_ID"):
        value = values.get(name)
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


@pytest.mark.parametrize("hermes,pid,own,expected", [
    ("local-abc", None, None, "local-abc"),
    (" local/abc ", None, None, "local_abc"),     # stripped, spelt the hooks' way
    ("x" * 70, None, None, "x" * 64),
    (None, None, None, None),
    ("", None, None, None),
    ("  ", None, None, None),
    ("local-abc", "4321", None, None),             # a Claude Code process is never Hermes
    ("local-abc", None, "cc-session", None),
    ("local-abc", "garbage", None, None),          # set at all is enough
])
def test_hermes_session_id(monkeypatch, hermes, pid, own, expected):
    _env(monkeypatch, HERMES_SESSION_ID=hermes, CLAUDE_PID=pid, CLAUDE_CODE_SESSION_ID=own)
    assert hook_state.hermes_session_id() == expected


def test_hermes_record_round_trip_and_overwrite(hooks_db):
    assert hooks_db.read_hermes_project("h1") == ("unreadable", "")      # no hooks.db
    assert not hooks_db.DB_PATH.exists()                                  # read-only: never created
    assert hooks_db.set_hermes_project("h1", "", "start")
    assert hooks_db.read_hermes_project("h1") == ("ok", "")
    assert hooks_db.read_hermes_project("h2") == ("none", "")
    assert hooks_db.set_hermes_project("h1", "alpha", "use")             # a switch overwrites
    assert hooks_db.read_hermes_project("h1") == ("ok", "alpha")
    state = hooks_db.get_state(hooks_db.HERMES_PROJECT_HOOK, "h1")
    assert (state["project"], state["by"]) == ("alpha", "use")
    assert len(state["at"]) == 19 and state["at"][4] == "-" and state["at"][10] == " "
    assert hooks_db.set_hermes_project("a/b", "beta", "use")             # spelt the hooks' way
    assert hooks_db.read_hermes_project("a_b") == hooks_db.read_hermes_project("a/b") == ("ok", "beta")


def test_hermes_follow_reads_the_parent_live(hooks_db):
    hooks_db.set_hermes_project("parent", "alpha", "use")
    assert hooks_db.set_hermes_follow("child", "parent")
    assert hooks_db.read_hermes_project("child") == ("ok", "alpha")
    hooks_db.set_hermes_project("parent", "beta", "use")
    assert hooks_db.read_hermes_project("child") == ("ok", "beta")
    hooks_db.set_hermes_project("parent", "", "clear")
    assert hooks_db.read_hermes_project("child") == ("ok", "")
    assert hooks_db.read_hermes_record("child") == ("ok", {"follow": "parent", "by": "child",
                                                           "at": hooks_db.get_state("hermes_project", "child")["at"]})
    assert hooks_db.read_hermes_record("parent")[1]["project"] == ""
    assert hooks_db.read_hermes_project("orphan") == ("none", "")
    hooks_db.set_hermes_follow("orphan", "nobody")                        # a parent with no record
    assert hooks_db.read_hermes_project("orphan") == ("none", "")
    assert not hooks_db.set_hermes_follow("self", "self")                 # never its own parent
    assert not hooks_db.set_hermes_follow("", "parent")


def test_hermes_follow_stops_after_five_links_and_on_a_loop(hooks_db):
    hooks_db.set_hermes_project("s0", "alpha", "use")
    for i in range(1, 7):
        hooks_db.set_hermes_follow(f"s{i}", f"s{i - 1}")
    assert hooks_db.read_hermes_project("s5") == ("ok", "alpha")         # five links
    assert hooks_db.read_hermes_project("s6") == ("unreadable", "")      # a sixth
    hooks_db.set_hermes_follow("a", "b")
    hooks_db.set_hermes_follow("b", "a")
    assert hooks_db.read_hermes_project("a") == ("unreadable", "")


@pytest.mark.parametrize("text", ["{not json", "[1]", "{}", '{"project": 3}', '{"follow": ""}', '{"follow": 7}',
                                  '{"project": "a", "follow": "b"}'])
def test_a_hermes_row_of_neither_shape_is_unreadable_but_marks_a_hermes_session(hooks_db, text):
    hooks_db.set_state("other", "h1", {})                                 # creates hooks.db
    conn = hooks_db.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) VALUES ('h1', 'hermes_project', ?)",
                 (text,))
    conn.commit()
    conn.close()
    assert hooks_db.read_hermes_project("h1") == ("unreadable", "")
    assert hooks_db.read_hermes_record("h1") == ("unreadable", {})
    assert hooks_db.hermes_row_exists("h1") is True
    assert hooks_db.hermes_row_exists("h2") is False


def test_hermes_reads_fail_open_on_a_broken_hooks_db(hooks_db, tmp_path, monkeypatch):
    bad = tmp_path / "not-a-db.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(hooks_db, "DB_PATH", bad)
    assert hooks_db.read_hermes_project("h1") == ("unreadable", "")
    assert hooks_db.read_hermes_record("h1") == ("unreadable", {})
    assert hooks_db.hermes_row_exists("h1") is False                     # never turns a session Hermes
    assert hooks_db.set_hermes_project("h1", "alpha", "use") is False
    assert hooks_db.set_hermes_follow("h1", "h0") is False
    assert bad.read_bytes() == b"this is not sqlite" * 100


def test_read_hermes_answer_takes_the_stamp_only_with_no_record(hooks_db):
    """Ruling 1 of memory SIMP-M-D1-298: no record -> the stamp of the session
    that lacks one; no record and no stamp -> none; a record wins."""
    assert hooks_db.read_hermes_answer("h1") == ("unreadable", "")       # no hooks.db
    assert not hooks_db.DB_PATH.exists()
    hooks_db.stamp_session_start("h1", "2026-11-17 08:00:00", project="alpha")
    hooks_db.stamp_session_start("h2", "2026-11-17 08:00:00")
    assert hooks_db.read_hermes_answer("h1") == ("stamp", "alpha")
    assert hooks_db.read_hermes_answer("h2") == ("stamp", "")
    assert hooks_db.read_hermes_answer("h3") == ("none", "")
    assert hooks_db.read_hermes_project("h1") == ("none", "")             # the record alone, unchanged
    hooks_db.set_hermes_project("h1", "", "clear")
    assert hooks_db.read_hermes_answer("h1") == ("ok", "")
    hooks_db.set_hermes_follow("c1", "h2")                                # a parent with a stamp only
    assert hooks_db.read_hermes_answer("c1") == ("stamp", "")
    hooks_db.set_state(hooks_db.SESSION_HOOK, "h4", "not an object")
    assert hooks_db.read_hermes_answer("h4") == ("none", "")


# ── SIMP-D2-285: Memory Audit toggle & permanent memory_audit_reviews ────────

def test_memory_audit_reviews_schema_and_not_pruned_on_retention(hooks_db):
    assert hooks_db.record_audit_review("SIMP-M-T9-001", "keep", note="still true", session_id="s1")
    conn = hooks_db.get_connection()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(memory_audit_reviews)").fetchall()}
    assert {"entry_id", "action", "note", "session_id", "reviewed_at"} <= cols
    conn.execute(
        "UPDATE memory_audit_reviews SET reviewed_at = datetime('now', '-365 days') WHERE entry_id = ?",
        ("SIMP-M-T9-001",),
    )
    conn.commit()
    conn.close()
    # Trigger retention prunes across other tables
    assert hooks_db.log_event("gate", "s1", "c", "fired")
    assert hooks_db.log_evidence("s1", "test", "pytest", 1)
    assert hooks_db.log_launch("s1", "implementer-m", "launched")
    assert hooks_db.log_recall("s1", "prompt", None, [], []) is not None
    assert hooks_db.reviewed_entry_ids() == {"SIMP-M-T9-001"}


def test_memory_audit_toggle_round_trip_read_only_and_fail_open(hooks_db, tmp_path, monkeypatch):
    # Read-only queries never create hooks.db
    assert hooks_db.get_memory_audit("s1") == {}
    assert hooks_db.is_memory_audit_on("s1") is False
    assert not hooks_db.DB_PATH.exists()

    # Empty/blank session id refused
    assert hooks_db.set_memory_audit("", True) is False
    assert hooks_db.get_memory_audit("") == {}
    assert not hooks_db.DB_PATH.exists()

    # Round-trip + per-session isolation + cleaning
    assert hooks_db.set_memory_audit("a/b", True, by="chat") is True
    assert hooks_db.is_memory_audit_on("a/b") is True
    assert hooks_db.is_memory_audit_on("a_b") is True
    assert hooks_db.is_memory_audit_on("other") is False
    state = hooks_db.get_memory_audit("a/b")
    assert state["enabled"] is True
    assert state["by"] == "chat"
    assert len(state["set_at"]) == 19

    assert hooks_db.set_memory_audit("a/b", False, by="cli") is True
    assert hooks_db.is_memory_audit_on("a/b") is False
    assert hooks_db.get_memory_audit("a/b")["by"] == "cli"

    # Non-dict JSON in state fails open to {}
    hooks_db.set_state(hooks_db.MEMORY_AUDIT_HOOK, "badjson", [1, 2, 3])
    assert hooks_db.get_memory_audit("badjson") == {}
    assert hooks_db.is_memory_audit_on("badjson") is False

    # Broken DB fails open without raising
    bad = tmp_path / "broken-hooks.db"
    bad.write_bytes(b"not sqlite" * 50)
    monkeypatch.setattr(hooks_db, "DB_PATH", bad)
    assert hooks_db.get_memory_audit("a/b") == {}
    assert hooks_db.is_memory_audit_on("a/b") is False
    assert hooks_db.set_memory_audit("a/b", True) is False


@pytest.mark.parametrize("cc,agy,hermes,pid,expected", [
    ("cc-1", "agy-1", "h-1", None, "cc-1"),        # CLAUDE_CODE_SESSION_ID wins
    ("cc/1", None, None, None, "cc_1"),            # cleaned
    (None, "agy-1", "h-1", None, "agy-1"),         # ANTIGRAVITY_CONVERSATION_ID > HERMES
    ("", "agy/2", "h-1", "999", "agy_2"),          # ANTIGRAVITY works even if CLAUDE_PID set
    (None, None, "h-1", None, "h-1"),              # HERMES fallback
    (None, None, "h-1", "4321", None),             # CLAUDE_PID blocks HERMES
    ("  ", None, "h-1", None, None),               # non-empty CLAUDE_CODE_SESSION_ID blocks HERMES
    (None, None, None, None, None),                # none set
    ("", "", "", None, None),                      # all empty
])
def test_current_session_id_precedence(monkeypatch, cc, agy, hermes, pid, expected):
    for name, val in (
        ("CLAUDE_CODE_SESSION_ID", cc),
        ("ANTIGRAVITY_CONVERSATION_ID", agy),
        ("HERMES_SESSION_ID", hermes),
        ("CLAUDE_PID", pid),
    ):
        if val is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, val)
    assert hook_state.current_session_id() == expected


def test_audit_reviews_record_query_chunking_and_fail_open(hooks_db, tmp_path, monkeypatch):
    # Read-only before DB exists
    assert hooks_db.reviewed_entry_ids() == set()
    assert hooks_db.get_audit_reviews() == {}
    assert hooks_db.get_audit_reviews([]) == {}
    assert hooks_db.get_audit_reviews(["SIMP-M-T9-001"]) == {}
    assert not hooks_db.DB_PATH.exists()

    # Invalid inputs rejected
    assert hooks_db.record_audit_review("", "keep") is False
    assert hooks_db.record_audit_review("   ", "keep") is False
    assert hooks_db.record_audit_review("SIMP-M-T9-001", "") is False
    assert hooks_db.record_audit_review(None, "keep") is False
    assert not hooks_db.DB_PATH.exists()

    # Upsert and overwrite
    assert hooks_db.record_audit_review("SIMP-M-T9-001", "keep", note="  good  ", session_id="s/1") is True
    assert hooks_db.record_audit_review("SIMP-M-T9-002", "retire", note="   ", session_id=None) is True
    assert hooks_db.reviewed_entry_ids() == {"SIMP-M-T9-001", "SIMP-M-T9-002"}
    reviews = hooks_db.get_audit_reviews()
    assert reviews["SIMP-M-T9-001"]["action"] == "keep"
    assert reviews["SIMP-M-T9-001"]["note"] == "good"
    assert reviews["SIMP-M-T9-001"]["session_id"] == "s_1"
    assert reviews["SIMP-M-T9-002"]["note"] is None
    assert reviews["SIMP-M-T9-002"]["session_id"] is None

    # Replace existing entry_id
    assert hooks_db.record_audit_review("SIMP-M-T9-001", "set-importance", note="raised to 8") is True
    one = hooks_db.get_audit_reviews(["SIMP-M-T9-001", "MISSING"])
    assert list(one.keys()) == ["SIMP-M-T9-001"]
    assert one["SIMP-M-T9-001"]["action"] == "set-importance"

    # Batch chunking (> 500 ids)
    many = [f"SIMP-M-T9-{i:04d}" for i in range(1, 550)]
    res_many = hooks_db.get_audit_reviews(many + ["SIMP-M-T9-001"])
    assert "SIMP-M-T9-001" in res_many

    # DB without memory_audit_reviews table fails open
    import sqlite3
    old_db = tmp_path / "old-hooks.db"
    con = sqlite3.connect(old_db)
    con.execute("CREATE TABLE hook_events (id INTEGER PRIMARY KEY)")
    con.close()
    monkeypatch.setattr(hooks_db, "DB_PATH", old_db)
    assert hooks_db.reviewed_entry_ids() == set()
    assert hooks_db.get_audit_reviews() == {}
    assert hooks_db.get_audit_reviews(["SIMP-M-T9-001"]) == {}

    # Corrupt DB fails open
    bad = tmp_path / "bad-reviews.db"
    bad.write_bytes(b"corrupt" * 50)
    monkeypatch.setattr(hooks_db, "DB_PATH", bad)
    assert hooks_db.reviewed_entry_ids() == set()
    assert hooks_db.get_audit_reviews() == {}
    assert hooks_db.record_audit_review("SIMP-M-T9-001", "keep") is False


# ── SIMP-D1-348: Antigravity tab anchor (`agy_tab`) ──────────────────────────

def _write_fake_proc(proc_root, pid, ppid, comm, start_time, argv=None):
    pdir = proc_root / str(pid)
    pdir.mkdir(parents=True, exist_ok=True)
    # Fields after ')': state(0) ppid(1) pgrp(2)..itrealvalue(18) starttime(19)
    rest = ["S", str(ppid)] + ["0"] * 17 + [str(start_time), "0"]
    (pdir / "stat").write_text(f"{pid} ({comm}) " + " ".join(rest) + "\n", encoding="utf-8")
    if argv is not None:
        (pdir / "cmdline").write_bytes(b"\x00".join(a.encode("utf-8") for a in argv) + b"\x00")


@pytest.mark.parametrize("name,ci,want", [
    ("agy", False, True),
    ("/usr/local/bin/agy", False, True),
    ("agy.exe", False, True),
    (r"C:\Apps\AGY.EXE", True, True),
    ("AGY", False, False),
    ("agy.12345.old", False, True),
    ("agy.99.old.exe", False, True),
    ("AGY.99.OLD.EXE", True, True),
    ("agy_trinity.py", False, False),
    ("agy_statusline.sh", False, False),
    ("agy-helper", False, False),
    ("python3", False, False),
    ("", False, False),
])
def test_is_agy_binary_name(name, ci, want):
    assert hook_state._is_agy_binary_name(name, case_insensitive=ci) is want


@pytest.mark.parametrize("argv,want", [
    (["agy"], False),
    (["agy", "--dangerously-skip-permissions"], False),
    (["agy", "--resume", "conv-123"], False),
    (["agy", "-p", "hello"], True),
    (["agy", "-p=hello"], True),
    (["agy", "--print", "hello"], True),
    (["agy", "--print=hello"], True),
    (["agy", "--prompt", "hello"], True),
    (["agy", "--prompt=hello"], True),
    (["agy", "--model", "claude-opus-5-5-high", "-p=hi"], True),
    (["agy", "acp"], True),
    (["agy", "server"], True),
    (["agy", "update"], True),
    (["agy", "--hub"], True),
    (["agy", "help"], True),
    (["agy", "mic-serve"], True),
])
def test_is_noninteractive_agy_argv(argv, want):
    assert hook_state._is_noninteractive_agy_argv(argv) is want


def test_find_agy_ancestor_linux_interactive_headless_nearest_and_renamed(tmp_path):
    proc = tmp_path / "proc"
    # Interactive tab: 100 (bash) -> 200 (agy) -> 300 (sh) -> 400 (python3)
    _write_fake_proc(proc, 100, 1, "bash", "1000", ["bash"])
    _write_fake_proc(proc, 200, 100, "agy", "55555", ["agy", "--dangerously-skip-permissions"])
    _write_fake_proc(proc, 300, 200, "sh", "55600", ["sh", "-c", "hook"])
    _write_fake_proc(proc, 400, 300, "python3", "55601", ["python3", "agy_trinity.py"])
    assert hook_state._find_agy_ancestor_linux(400, proc_root=str(proc)) == (200, "55555")

    # Headless `agy -p` spawned inside the interactive tab MUST return None (never walk past to 200!)
    _write_fake_proc(proc, 500, 300, "agy", "66666", ["agy", "--mode", "plan", "-p=hi"])
    _write_fake_proc(proc, 501, 500, "python3", "66667", ["python3", "hook.py"])
    assert hook_state._find_agy_ancestor_linux(501, proc_root=str(proc)) is None

    # Auto-update renamed binary > 15 chars (comm truncated by kernel, argv[0] full)
    _write_fake_proc(
        proc, 600, 100, "agy.1735512345.", "77777",
        ["/home/u/.local/bin/agy.1735512345.old", "--resume", "c1"],
    )
    _write_fake_proc(proc, 601, 600, "python3", "77778", ["python3", "hook.py"])
    assert hook_state._find_agy_ancestor_linux(601, proc_root=str(proc)) == (600, "77777")

    # Helper scripts named agy_* never match
    _write_fake_proc(proc, 700, 100, "agy_statusline.", "88888", ["bash", "agy_statusline.sh"])
    _write_fake_proc(proc, 701, 700, "python3", "88889", ["python3", "-c", "..."])
    assert hook_state._find_agy_ancestor_linux(701, proc_root=str(proc)) is None

    # Process comm containing spaces and parentheses parses cleanly
    _write_fake_proc(proc, 800, 200, "weird (sub) sh", "99990", ["weird (sub) sh"])
    _write_fake_proc(proc, 801, 800, "python3", "99991", ["python3"])
    assert hook_state._find_agy_ancestor_linux(801, proc_root=str(proc)) == (200, "55555")

    # Cycle guard terminates cleanly
    _write_fake_proc(proc, 900, 901, "sh", "10", ["sh"])
    _write_fake_proc(proc, 901, 900, "sh", "11", ["sh"])
    assert hook_state._find_agy_ancestor_linux(900, proc_root=str(proc)) is None


def test_walk_windows_proc_map_cases():
    proc_map = {
        4: (0, "System"),
        100: (4, "wt.exe"),
        200: (100, "AGY.EXE"),
        300: (200, "cmd.exe"),
        400: (300, "python.exe"),
        500: (200, "agy.123.old.exe"),
        501: (500, "python.exe"),
        600: (100, "agy_trinity.py"),
        601: (600, "python.exe"),
        700: (701, "cmd.exe"),
        701: (700, "cmd.exe"),
    }
    times = {200: 133799123456789012, 500: 133799999999999999}
    assert hook_state._walk_windows_proc_map(400, proc_map, times.get) == (200, "133799123456789012")
    assert hook_state._walk_windows_proc_map(501, proc_map, times.get) == (500, "133799999999999999")
    assert hook_state._walk_windows_proc_map(601, proc_map, times.get) is None
    assert hook_state._walk_windows_proc_map(700, proc_map, times.get) is None
    # Missing creation time fails open to None
    assert hook_state._walk_windows_proc_map(400, proc_map, lambda _pid: None) is None


def test_agy_tab_key_suppression_and_runtime_exclusion(monkeypatch):
    monkeypatch.setattr(hook_state, "_find_agy_ancestor", lambda: (4242, "987654"))
    assert hook_state.agy_tab_suppressed() is False
    assert hook_state.agy_tab_key() == "agy-4242-987654"

    monkeypatch.setenv("SIMPLEX_AGY_NO_TAB", "1")
    assert hook_state.agy_tab_suppressed() is True
    assert hook_state.agy_tab_key() is None
    monkeypatch.delenv("SIMPLEX_AGY_NO_TAB")

    for var, val in (("CLAUDE_PID", "1234"), ("CLAUDE_CODE_SESSION_ID", "cc-1"), ("HERMES_SESSION_ID", "h-1")):
        monkeypatch.setenv(var, val)
        assert hook_state.agy_tab_key() is None
        monkeypatch.delenv(var)


def test_agy_tab_round_trip_malformed_and_pruning(hooks_db, tmp_path, monkeypatch):
    # Read-only before DB exists: returns none and never creates hooks.db
    assert hooks_db.read_agy_tab("agy-10-20") == ("none", "")
    assert not hooks_db.DB_PATH.exists()

    # Empty key/sid refused
    assert hooks_db.set_agy_tab("", "conv-1") is False
    assert hooks_db.set_agy_tab("agy-10-20", "") is False
    assert not hooks_db.DB_PATH.exists()

    # Round-trip & overwrite (with extra metadata allowed)
    assert hooks_db.set_agy_tab("agy-10-20", "conv/1") is True
    assert hooks_db.read_agy_tab("agy-10-20") == ("ok", "conv_1")
    state = hooks_db.get_state(hooks_db.AGY_TAB_HOOK, "agy-10-20")
    assert state["last_root"] == "conv_1" and "updated_at" in state
    assert hooks_db.set_agy_tab("agy-10-20", "conv-2") is True
    assert hooks_db.read_agy_tab("agy-10-20") == ("ok", "conv-2")

    # Malformed rows return unreadable
    conn = hooks_db.get_connection()
    for key, raw in (
        ("agy-bad-1", "{not json"),
        ("agy-bad-2", "[1]"),
        ("agy-bad-3", "{}"),
        ("agy-bad-4", '{"last_root": 123}'),
        ("agy-bad-5", '{"last_root": "   "}'),
    ):
        conn.execute(
            "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) VALUES (?, ?, ?)",
            (key, hooks_db.AGY_TAB_HOOK, raw),
        )
    # Age-based pruning: old agy_tab row (>14d) pruned on next write; old non-agy_tab row kept
    conn.execute(
        "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state, updated_at) "
        "VALUES ('agy-old', ?, ?, datetime('now', '-20 days'))",
        (hooks_db.AGY_TAB_HOOK, '{"last_root": "stale-conv"}'),
    )
    conn.execute(
        "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state, updated_at) "
        "VALUES ('keep-me', 'agy_project', '{\"project\": \"alpha\", \"by\": \"use\"}', datetime('now', '-20 days'))",
    )
    conn.commit()
    conn.close()

    for key in ("agy-bad-1", "agy-bad-2", "agy-bad-3", "agy-bad-4", "agy-bad-5"):
        assert hooks_db.read_agy_tab(key) == ("unreadable", "")
    assert hooks_db.read_agy_tab("agy-old") == ("ok", "stale-conv")

    # Next write prunes agy-old while preserving fresh agy-10-20 and non-agy_tab keep-me
    assert hooks_db.set_agy_tab("agy-fresh", "conv-3") is True
    assert hooks_db.read_agy_tab("agy-old") == ("none", "")
    assert hooks_db.read_agy_tab("agy-10-20") == ("ok", "conv-2")
    assert hooks_db.read_agy_tab("agy-fresh") == ("ok", "conv-3")
    assert hooks_db.read_agy_project("keep-me") == ("ok", "alpha")

    # Corrupt DB fails open
    bad = tmp_path / "bad-tab.db"
    bad.write_bytes(b"corrupt" * 50)
    monkeypatch.setattr(hooks_db, "DB_PATH", bad)
    assert hooks_db.read_agy_tab("agy-fresh") == ("unreadable", "")
    assert hooks_db.set_agy_tab("agy-fresh", "conv-4") is False
