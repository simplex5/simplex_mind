"""recall misses (SIMP-L3-030): record_miss is idempotent per (session, memory),
`simplex memory miss` picks the prompt that should have shown the memory (the
latest row that did not, --prompt-id, or --at from conversation history), and
--list shows every miss. Every database is a temp file."""
import json
import sqlite3

import pytest

from memory import hook_state, recall_miss


@pytest.fixture
def miss_env(tmp_path, monkeypatch, mem_db):
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    monkeypatch.delenv(recall_miss.SESSION_ENV, raising=False)
    cdb = recall_miss._conversation_db()
    monkeypatch.setattr(cdb, "DB_PATH", tmp_path / "conversation_history.db")

    def add(content="The navmesh bake uses the walkable layer only.", importance=7):
        return mem_db.add_entry(content, importance=importance, scope="simplex_mind")["entry"]["id"]

    def log(session, prompt, injected=(), created_at=None):
        log_id = hook_state.log_recall(session, prompt, None, [], list(injected))
        if created_at:
            con = hook_state.get_connection()
            con.execute("UPDATE recall_log SET created_at = ? WHERE id = ?", (created_at, log_id))
            con.commit()
            con.close()
        return log_id

    def misses():
        con = hook_state.get_connection()
        rows = [dict(r) for r in con.execute("SELECT * FROM recall_misses ORDER BY id")]
        con.close()
        return rows

    return type("Env", (), {"add": staticmethod(add), "log": staticmethod(log),
                            "misses": staticmethod(misses), "cdb": cdb, "tmp": tmp_path})


def _run(capsys, *argv):
    rc = recall_miss.main(list(argv))
    out = capsys.readouterr().out
    return rc, out


def test_record_miss_is_idempotent_per_session_and_entry(miss_env):
    first = recall_miss.record_miss(7, "s1", None, "manual")
    again = recall_miss.record_miss(7, "s1", 3, "overlap-write")
    other = recall_miss.record_miss(7, "s2", None, "manual")
    assert first["existing"] is False and again["existing"] is True
    assert again["id"] == first["id"] and again["detected_by"] == "manual"
    assert other["id"] != first["id"]
    assert first["refile_state"] == "none"
    assert len(miss_env.misses()) == 2


def test_default_row_skips_the_latest_row_that_showed_the_entry(miss_env, capsys):
    eid = miss_env.add()
    before = miss_env.log("sess-default-1", "how does the navmesh bake treat walkable layers",
                          created_at="2026-10-15 18:42:12")
    miss_env.log("sess-default-1", "no, the navmesh rule we wrote down", injected=[eid],
                 created_at="2026-10-15 18:45:00")
    rc, out = _run(capsys, str(eid), "--session", "sess-default-1")
    assert rc == 0
    assert out == (f"OK miss #1 recorded: memory {eid} should have been shown at prompt {before} "
                   f"(session sess-def, 2026-10-15 18:42:12): \"how does the navmesh bake treat walkable layers\"\n")
    assert miss_env.misses()[0]["recall_log_id"] == before
    rc, out = _run(capsys, str(eid), "--session", "sess-default-1")
    assert rc == 0 and out == f"OK miss #1 already recorded for memory {eid} in session sess-def\n"


def test_session_defaults_to_the_env_and_accepts_a_unique_prefix(miss_env, capsys, monkeypatch):
    eid = miss_env.add()
    log_id = miss_env.log("5a2dd641-aaaa", "where is the navmesh rule")
    miss_env.log("77777777-bbbb", "something else entirely")
    monkeypatch.setenv(recall_miss.SESSION_ENV, "5a2dd641-aaaa")
    rc, out = _run(capsys, str(eid))
    assert rc == 0 and f"prompt {log_id} (session 5a2dd641," in out
    monkeypatch.delenv(recall_miss.SESSION_ENV)
    other = miss_env.add("A second fact about blender plugin installs and wrong packages.")
    rc, out = _run(capsys, str(other), "--session", "5a2d")
    assert rc == 0 and miss_env.misses()[-1]["session_id"] == "5a2dd641-aaaa"


def test_ambiguous_and_unknown_prefixes_are_errors(miss_env, capsys):
    eid = miss_env.add()
    miss_env.log("abc-one", "first prompt about the navmesh")
    miss_env.log("abc-two", "second prompt about the navmesh")
    rc, out = _run(capsys, str(eid), "--session", "abc")
    assert rc == 1 and "ambiguous" in out and "abc-one" in out and "abc-two" in out
    rc, out = _run(capsys, str(eid), "--session", "zzz")
    assert rc == 1 and "unknown session 'zzz'" in out
    rc, out = _run(capsys, str(eid))
    assert rc == 1 and "no session" in out
    assert miss_env.misses() == []


def test_prompt_id_from_another_session_is_refused(miss_env, capsys):
    eid = miss_env.add()
    miss_env.log("sess-mine", "my prompt about the navmesh")
    theirs = miss_env.log("sess-theirs", "their prompt about the navmesh")
    rc, out = _run(capsys, str(eid), "--session", "sess-mine", "--prompt-id", str(theirs))
    assert rc == 1 and "belongs to session sess-the" in out
    assert miss_env.misses() == []
    mine = miss_env.log("sess-mine", "another prompt of mine")
    rc, out = _run(capsys, str(eid), "--session", "sess-mine", "--prompt-id", str(mine))
    assert rc == 0 and miss_env.misses()[0]["recall_log_id"] == mine


def test_unknown_entry_and_no_row_are_refused(miss_env, capsys):
    eid = miss_env.add()
    miss_env.log("sess-x", "a prompt that showed it", injected=[eid])
    rc, out = _run(capsys, "9999", "--session", "sess-x")
    assert rc == 1 and "memory entry 9999 not found" in out
    rc, out = _run(capsys, str(eid), "--session", "sess-x")
    assert rc == 1 and "--prompt-id" in out and "--at" in out
    assert miss_env.misses() == []


def _old_id(mem_db, eid, old_id):
    con = mem_db.get_connection()
    con.execute("UPDATE memory_entries SET old_id = ? WHERE id = ?", (old_id, eid))
    con.commit()
    con.close()


def test_an_old_integer_id_names_the_memory_and_old_rows_resolve(miss_env, mem_db, capsys):
    """SIMP-D1-180: `simplex memory miss 471` names the memory by its id from
    before v7; a recall_log row logged then lists [471], a miss logged then
    holds '471' (the hooks.db retype). Each resolves to the text id: the row
    that showed it is skipped, the old miss is the one already recorded, and
    --list shows the text id."""
    eid = miss_env.add()
    _old_id(mem_db, eid, 471)
    before = miss_env.log("sess-old", "how does the navmesh bake treat walkable layers",
                          created_at="2026-10-15 18:42:12")
    miss_env.log("sess-old", "no, the navmesh rule we wrote down", injected=[471], created_at="2026-10-15 18:45:00")
    assert recall_miss.shown_ids("sess-old") == {eid}
    rc, out = _run(capsys, "#471", "--session", "sess-old")
    assert rc == 0 and out.startswith(f"OK miss #1 recorded: memory {eid} should have been shown at prompt {before} ")
    assert miss_env.misses()[0]["entry_id"] == eid
    con = hook_state.get_connection()
    con.execute("INSERT INTO recall_misses (session_id, recall_log_id, entry_id, detected_by) "
                "VALUES ('sess-older', NULL, '471', 'manual')")
    con.commit()
    con.close()
    again = recall_miss.record_miss(eid, "sess-older", None, "overlap-write")
    assert again["existing"] is True and again["entry_id"] == "471"
    rc, out = _run(capsys, "--list")
    assert [line.split("  ")[1] for line in out.splitlines()[:2]] == [f"memory {eid}", f"memory {eid}"]


def test_at_resolves_the_old_ids_of_a_reason_logged_before_v7(miss_env, mem_db, capsys):
    eid = miss_env.add()
    _old_id(mem_db, eid, 149)
    session = "5a2dd641-old"
    _history(miss_env, session, [("user", "the navmesh question", "2026-10-15T18:42:12Z")])
    con = hook_state.get_connection()
    con.execute("INSERT INTO hook_events (session_id, hook, check_name, outcome, reason, created_at) "
                "VALUES (?, 'memory_recall', 'invocation', 'fired', ?, '2026-10-15 18:42:13')",
                (session, f"#149 emb b=0.00 cov=0.06 c=0.75; #147 emb b=0.00; {eid} kw b=1.00"))
    con.commit()
    con.close()
    other = miss_env.add("A second fact about blender plugin installs and wrong packages.")
    rc, out = _run(capsys, other, "--session", session, "--at", "2026-10-15 18:42:12", "--json")
    assert rc == 0, out
    assert json.loads(json.loads(out)["recall_log"]["injected"]) == [eid, 147, eid]


def test_parse_injected_reads_the_leading_ids_of_each_verdict():
    reason = "#149 emb b=0.00 cov=0.06 c=0.75; #147 emb b=0.00 cov=0.06 c=0.74"
    assert recall_miss.parse_injected(reason) == [149, 147]
    assert recall_miss.parse_injected("#12 kw b=1.00 cov=0.80 c=0.00 | signal=3 emb=skipped(signal=3)") == [12]
    assert recall_miss.parse_injected("no-match best=#5 kw b=0.10 cov=0.10 c=0.00 signal=4 emb=ran") == []
    assert recall_miss.parse_injected("SIMP-M-D1-149 emb b=0.00; SIMP-M-D1-147 kw b=1.00") == ["SIMP-M-D1-149",
                                                                                                "SIMP-M-D1-147"]
    assert recall_miss.parse_injected("short-or-command-prompt") == []
    assert recall_miss.parse_injected(None) == []


def _history(miss_env, session, messages, branch="develop"):
    con = miss_env.cdb.get_connection()
    miss_env.cdb.upsert_session(con, session, slug=None, source_file=None, git_branch=branch,
                                first_message_at=messages[0][2], last_message_at=messages[-1][2],
                                message_count=len(messages))
    for i, (role, content, ts) in enumerate(messages):
        miss_env.cdb.insert_message(con, f"{session}-u{i}", session, role, content, ts,
                                    git_branch=branch, sequence_num=i)
    con.commit()
    con.close()


def test_at_builds_a_row_from_conversation_history_and_the_hook_event(miss_env, capsys):
    eid = miss_env.add()
    session = "5a2dd641-1111-2222-3333-444455556666"
    _history(miss_env, session, [
        ("user", "earlier prompt", "2026-10-15T18:30:00.000Z"),
        ("user", "how does the navmesh bake treat walkable layers", "2026-10-15T18:42:12.481Z"),
        ("assistant", "an answer", "2026-10-15T18:42:13.000Z"),
    ])
    con = hook_state.get_connection()
    con.execute("INSERT INTO hook_events (session_id, hook, check_name, outcome, reason, created_at) "
                "VALUES (?, 'memory_recall', 'invocation', 'fired', ?, '2026-10-15 18:42:14')",
                (session, "#149 emb b=0.00 cov=0.06 c=0.75; #147 emb b=0.00 cov=0.06 c=0.74"))
    con.commit()
    con.close()
    rc, out = _run(capsys, str(eid), "--session", "5a2dd641", "--at", "2026-10-15 18:42:11", "--json")
    assert rc == 0, out
    result = json.loads(out)
    assert result["success"] and result["existing"] is False and result["detected_by"] == "manual"
    row = result["recall_log"]
    assert row["session_id"] == session and row["created_at"] == "2026-10-15 18:42:12"
    assert row["prompt_excerpt"] == "how does the navmesh bake treat walkable layers"
    assert json.loads(row["injected"]) == [149, 147]
    assert result["recall_log_id"] == row["id"]
    assert row["scope"] == "simplex_mind"   # develop maps to no project


def test_at_takes_the_scope_from_the_messages_branch(miss_env, capsys, fake_projects):
    """Fix round 1 (F4): a project branch maps to that project through projects.yaml."""
    eid = miss_env.add()
    _history(miss_env, "sess-alpha", [("user", "the navmesh question", "2026-10-15T18:30:00Z")],
             branch="alpha-branch")
    rc, out = _run(capsys, str(eid), "--session", "sess-alpha", "--at", "2026-10-15 18:30:00", "--json")
    assert rc == 0 and json.loads(out)["recall_log"]["scope"] == "alpha"
    assert recall_miss.scope_for_branch("alpha-branch") == "alpha"
    assert recall_miss.scope_for_branch("master") == "simplex_mind"
    assert recall_miss.scope_for_branch(None) == "simplex_mind"


def test_at_with_no_message_near_that_time_is_an_error(miss_env, capsys):
    eid = miss_env.add()
    _history(miss_env, "sess-at", [("user", "a prompt", "2026-10-15T18:30:00Z")])
    rc, out = _run(capsys, str(eid), "--session", "sess-at", "--at", "2026-10-15 18:30:05")
    assert rc == 1 and "no user message" in out
    rc, out = _run(capsys, str(eid), "--session", "sess-at", "--at", "yesterday")
    assert rc == 1 and "YYYY-MM-DD HH:MM:SS" in out
    assert miss_env.misses() == []


def test_at_without_a_hook_event_logs_an_empty_injected(miss_env, capsys):
    eid = miss_env.add()
    _history(miss_env, "sess-quiet", [("user", "the navmesh question", "2026-10-15T18:30:00Z")])
    rc, out = _run(capsys, str(eid), "--session", "sess-quiet", "--at", "2026-10-15 18:30:00", "--json")
    assert rc == 0 and json.loads(json.loads(out)["recall_log"]["injected"]) == []


def test_list_prints_newest_first_with_a_count(miss_env, capsys):
    a = recall_miss.record_miss(5, "aaaaaaaa-1", 12, "manual")
    b = recall_miss.record_miss(6, "bbbbbbbb-2", None, "overlap-write")
    con = hook_state.get_connection()
    con.execute("UPDATE recall_misses SET created_at = '2026-10-15 10:00:00' WHERE id = ?", (a["id"],))
    con.execute("UPDATE recall_misses SET created_at = '2026-10-15 11:00:00' WHERE id = ?", (b["id"],))
    con.commit()
    con.close()
    rc, out = _run(capsys, "--list")
    assert rc == 0
    assert out.splitlines() == [
        f"#{b['id']}  memory 6  overlap-write  session bbbbbbbb  prompt -  2026-10-15 11:00:00",
        f"#{a['id']}  memory 5  manual  session aaaaaaaa  prompt 12  2026-10-15 10:00:00",
        "2 miss(es)",
    ]
    rc, out = _run(capsys, "--list", "--json")
    assert [m["id"] for m in json.loads(out)["misses"]] == [b["id"], a["id"]]


def test_list_with_no_misses(miss_env, capsys):
    assert _run(capsys, "--list") == (0, "0 miss(es)\n")


def test_no_entry_id_is_a_usage_error(miss_env, capsys):
    assert recall_miss.main([]) == 2


def test_tables_and_indexes_exist(miss_env):
    hook_state.get_connection().close()
    con = sqlite3.connect(miss_env.tmp / "hooks.db")
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
    con.close()
    assert {"recall_log", "recall_misses", "idx_recall_log_session",
            "idx_recall_misses_session_entry"} <= names


def test_at_on_a_message_without_a_branch_stores_no_scope(miss_env, capsys):
    """Fix round 2 (F7): no recorded git_branch -> scope NULL, not 'simplex_mind', so
    --eval derives it or says it replayed against the current pool."""
    eid = miss_env.add()
    _history(miss_env, "sess-nobranch", [("user", "the navmesh question", "2026-10-15T18:30:00Z")],
             branch=None)
    rc, out = _run(capsys, str(eid), "--session", "sess-nobranch", "--at", "2026-10-15 18:30:00", "--json")
    assert rc == 0 and json.loads(out)["recall_log"]["scope"] is None


def test_session_defaults_to_antigravity_and_hermes_env_vars(miss_env, capsys, monkeypatch):
    eid1 = miss_env.add()
    log1 = miss_env.log("agy-session-1111", "where is the navmesh rule")
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "agy-session-1111")
    rc, out = _run(capsys, str(eid1))
    assert rc == 0 and f"prompt {log1} (session agy-sess," in out
    assert miss_env.misses()[-1]["session_id"] == "agy-session-1111"

    monkeypatch.delenv("ANTIGRAVITY_CONVERSATION_ID")
    eid2 = miss_env.add("A second fact about blender plugin installs and wrong packages.")
    log2 = miss_env.log("hermes-sess-2222", "where is the blender plugin rule")
    monkeypatch.setenv("HERMES_SESSION_ID", "hermes-sess-2222")
    rc, out = _run(capsys, str(eid2))
    assert rc == 0 and f"prompt {log2} (session hermes-s," in out
    assert miss_env.misses()[-1]["session_id"] == "hermes-sess-2222"


def test_empty_session_flag_fails_cleanly_without_env_fallback(miss_env, capsys, monkeypatch):
    eid = miss_env.add()
    miss_env.log("5a2dd641-aaaa", "where is the navmesh rule")
    monkeypatch.setenv(recall_miss.SESSION_ENV, "5a2dd641-aaaa")
    rc, out = _run(capsys, str(eid), "--session", "")
    assert rc == 1
    assert "no session: pass --session (CLAUDE_CODE_SESSION_ID, ANTIGRAVITY_CONVERSATION_ID, and HERMES_SESSION_ID are not set)" in out
    assert miss_env.misses() == []
