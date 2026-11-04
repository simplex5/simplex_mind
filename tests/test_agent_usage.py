"""simplex agents: the launch log read back (SIMP-D1-079)."""
import json

import agent_usage
from memory import hook_state


def _seed():
    hook_state.log_launch("sess-aaa", "scribe", "launched", "definition-file",
                          ticket="ALPH-D1-001", model="opus", effort="low", description="records")
    hook_state.log_launch("sess-aaa", "scribe", "launched", "definition-file",
                          ticket="ALPH-D1-002,ALPH-D1-001", model="opus", effort="low")
    hook_state.log_launch("sess-bbb", "general-purpose", "refused", "no-definition-file",
                          ticket="ALPH-D1-001")
    hook_state.log_launch("sess-bbb", "Explore", "launched", "allow-list")


def test_table_lists_every_launch_and_counts_by_type(capsys):
    _seed()
    assert agent_usage.main(["launches"]) == 0
    out = capsys.readouterr().out
    assert "AGENT LAUNCHES: last 7 day(s), 4 row(s)" in out
    assert "opus/low" in out and "-/-" in out
    assert "ALPH-D1-002 +1" in out
    assert "By type: scribe 2 · Explore 1 · general-purpose 0 (+1 refused)" in out


def test_long_agent_type_is_shown_whole_and_the_columns_stay_aligned(capsys):
    """SIMP-D1-200: sized and generated agent types run past the old 22-character column."""
    long_type = "acme--project-implementer-l"     # 27 characters
    hook_state.log_launch("sess-ccc", long_type, "launched", "definition-file",
                          ticket="ALPH-D1-003", model="opus", effort="high")
    agent_usage.main(["launches"])
    lines = capsys.readouterr().out.splitlines()
    header = next(line for line in lines if line.startswith("time (UTC)"))
    row = next(line for line in lines if long_type in line)
    assert row.index("ALPH-D1-003") == header.index("ticket")


def test_filters(capsys):
    _seed()
    agent_usage.main(["launches", "--ticket", "ALPH-D1-001", "--json"])
    rows = json.loads(capsys.readouterr().out)
    assert [r["agent_type"] for r in rows] == ["scribe", "scribe", "general-purpose"]
    agent_usage.main(["launches", "--ticket", "ALPH-D1-00", "--json"])
    assert json.loads(capsys.readouterr().out) == [], "a partial id must not match"
    agent_usage.main(["launches", "--refused", "--json"])
    assert [r["reason"] for r in json.loads(capsys.readouterr().out)] == ["no-definition-file"]
    agent_usage.main(["launches", "--session", "sess-b", "--json"])
    assert len(json.loads(capsys.readouterr().out)) == 2


def test_no_database_is_an_empty_report(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "absent" / "hooks.db")
    assert agent_usage.main(["launches"]) == 0
    assert "0 row(s)" in capsys.readouterr().out


# ── simplex cost (SIMP-D1-079) ───────────────────────────────────────────────

import sqlite3  # noqa: E402

import pytest  # noqa: E402

from conversation import conversation_db  # noqa: E402

NOW = "2099-01-02T10:00:0%dZ"      # later than any --since default
OLD = "2020-01-01T00:00:00Z"
S_A = "aaaa1111-0000-0000-0000-000000000001"
S_B = "aaaa2222-0000-0000-0000-000000000002"
S_OLD = "bbbb0000-0000-0000-0000-000000000003"


@pytest.fixture
def usage(tmp_path, monkeypatch):
    """A temp conversation DB: session A (main + two agents), session B (main only,
    it only mentions the ticket), and an old session."""
    monkeypatch.setattr(conversation_db, "DB_PATH", tmp_path / "conv.db")
    conn = conversation_db.get_connection()
    conversation_db.upsert_session(conn, S_A, slug="shiny-slug", first_message_at=NOW % 0)

    def add(uuid, session, mid, tokens, ts, **who):
        conversation_db.insert_usage(conn, uuid=uuid, session_id=session, timestamp=ts, message_id=mid,
                                     input_tokens=tokens[0], output_tokens=tokens[1],
                                     cache_creation_tokens=tokens[2], cache_read_tokens=tokens[3], **who)
    add("a1", S_A, "m1", (1, 10, 100, 1000), NOW % 0)
    add("a2", S_A, "m1", (1, 10, 100, 1000), NOW % 0)          # the same response, a second record
    add("a3", S_A, "m2", (1, 20, 0, 2000), NOW % 1)
    add("r1", S_A, "m3", (2, 30, 300, 0), NOW % 2, agent_id="agent0001xyz", agent_type="code-reviewer",
        ticket="ALPH-D1-001")
    add("r2", S_A, "m4", (2, 40, 0, 300), NOW % 3, agent_id="agent0001xyz", agent_type="code-reviewer",
        ticket="ALPH-D1-001")
    add("s1", S_A, "m5", (3, 5, 50, 0), NOW % 4, agent_id="agent0002xyz", agent_type="scribe",
        ticket="ALPH-D1-002")
    add("b1", S_B, "m6", (1, 1, 1, 7000), NOW % 5)
    add("o1", S_OLD, "m7", (9, 9, 9, 9), OLD)
    for uuid, session, text in (("t1", S_A, "work on ALPH-D1-001 now"),
                                ("t2", S_B, "what did ALPH-D1-001 change?"),
                                ("t3", S_OLD, "ALPH-D1-0010 is another ticket")):
        conversation_db.upsert_session(conn, session)
        conversation_db.insert_message(conn, uuid=uuid, session_id=session, role="user", content=text,
                                       timestamp=OLD)
    conn.commit()
    conn.close()


MAIN_A = 1111 + 2021
REVIEWER = 332 + 342
SCRIBE = 58


def test_cost_lists_sessions_split_main_and_subagents(usage, capsys):
    assert agent_usage.main(["cost"]) == 0
    out = capsys.readouterr().out
    assert ", 2 session(s)" in out and "bbbb0000" not in out, "the old session is outside the last 7 days"
    row = next(line for line in out.splitlines() if line.startswith("aaaa1111-000"))
    assert row.split()[3:] == ["5", f"{MAIN_A:,}", f"{REVIEWER + SCRIBE:,}", f"{MAIN_A + REVIEWER + SCRIBE:,}"]
    total = MAIN_A + REVIEWER + SCRIBE + 7003
    assert f"Total: {total:,} tokens: main {MAIN_A + 7003:,}, subagents {REVIEWER + SCRIBE:,} (" in out
    assert agent_usage.COST_FOOT in out

    agent_usage.main(["cost", "--since", "2019-12-31", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert [s["session_id"] for s in report["sessions"]] == [S_OLD, S_A, S_B]
    assert report["sessions"][0]["total_tokens"] == 36


def test_cost_of_one_session_names_each_agent(usage, capsys):
    assert agent_usage.main(["cost", "--session", "aaaa1"]) == 0
    out = capsys.readouterr().out
    assert f"TOKEN COST: session {S_A}" in out
    lines = out.splitlines()
    main = next(line for line in lines if line.startswith("main session"))
    assert main.split()[2:] == ["-", "2", "2", "100", "3,000", "30", f"{MAIN_A:,}"], \
        "the response written twice is counted once"
    reviewer = next(line for line in lines if line.startswith("code-reviewer agent0001"))
    assert reviewer.split()[2:] == ["ALPH-D1-001", "2", "4", "300", "300", "70", f"{REVIEWER:,}"]
    assert any(line.startswith("scribe agent0002") and "ALPH-D1-002" in line for line in lines)
    assert f"Subagents: 2 agent(s), {REVIEWER + SCRIBE:,} tokens, " in out

    assert agent_usage.main(["cost", "--session", "shiny-slug", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["session_id"] == S_A


def test_cost_session_reference_must_name_one_session(usage, capsys):
    assert agent_usage.main(["cost", "--session", "aaaa"]) == 1
    err = capsys.readouterr().err
    assert "names 2 sessions" in err and "aaaa1111-000, aaaa2222-000" in err
    assert agent_usage.main(["cost", "--session", "nothing-like-it"]) == 1
    assert "names 0 sessions" in capsys.readouterr().err
    assert agent_usage.main(["cost", "--session", "%"]) == 1, "a wildcard is not a session"
    capsys.readouterr()


def test_cost_of_a_ticket_exact_agents_and_upper_bound_sessions(usage, capsys):
    assert agent_usage.main(["cost", "--ticket", "alph-d1-001"]) == 0
    out = capsys.readouterr().out
    assert "TOKEN COST: ticket ALPH-D1-001" in out
    assert f"Subagents whose brief names it first (exact): 1 agent(s), {REVIEWER:,} tokens" in out
    assert "scribe" not in out, "the scribe worked for another ticket"
    assert f"2 session(s), {MAIN_A + 7003:,} tokens" in out and "upper bound" in out
    assert "bbbb0000" not in out, "ALPH-D1-0010 is not ALPH-D1-001"

    agent_usage.main(["cost", "--ticket", "ALPH-D1-00", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert report["agents"] == [] and report["sessions"] == [], "a partial id matches nothing"

    agent_usage.main(["cost", "--ticket", "ALPH-D1-001", "--since", "2099-01-02", "--json"])
    assert json.loads(capsys.readouterr().out)["subagent_tokens"] == REVIEWER
    agent_usage.main(["cost", "--ticket", "ALPH-D1-001", "--since", "2099-01-03", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert (report["subagent_tokens"], report["main_tokens_upper_bound"]) == (0, 0)


def test_cost_shows_a_generated_size_variant_name_whole_and_aligned(usage, capsys):
    """SIMP-D1-200: a generated sized agent type (30 characters) ran past the old 24-character
    ticket column and the 32-character session column."""
    long_type = "app_test2--frontend-engineer-m"
    conn = conversation_db.get_connection()
    conversation_db.insert_usage(conn, uuid="f1", session_id=S_A, timestamp=NOW % 6, message_id="m8",
                                 input_tokens=1, output_tokens=1, cache_creation_tokens=0,
                                 cache_read_tokens=0, agent_id="agent0003xyz", agent_type=long_type,
                                 ticket="ALPH-D1-001")
    conn.commit()
    conn.close()
    agent_usage.main(["cost", "--ticket", "ALPH-D1-001"])
    lines = capsys.readouterr().out.splitlines()
    long_row = next(line for line in lines if long_type in line)
    short_row = next(line for line in lines if line.startswith("  code-reviewer "))
    assert long_row.index(" agent(s)") == short_row.index(" agent(s)")
    agent_usage.main(["cost", "--session", "aaaa1"])
    lines = capsys.readouterr().out.splitlines()
    header = next(line for line in lines if line.startswith("who"))
    long_row = next(line for line in lines if line.startswith(f"{long_type} agent0003"))
    assert long_row.index("ALPH-D1-001") == header.index("ticket")
    assert next(line for line in lines if line.startswith("main session")).index("-") == header.index("ticket")


def test_cost_of_one_session_from_a_date(usage, capsys):
    conn = conversation_db.get_connection()
    conversation_db.insert_usage(conn, uuid="early", session_id=S_A, timestamp=OLD, message_id="m0",
                                 cache_read_tokens=1000)
    conn.commit()
    conn.close()
    agent_usage.main(["cost", "--session", "aaaa1", "--json"])
    assert json.loads(capsys.readouterr().out)["total_tokens"] == MAIN_A + REVIEWER + SCRIBE + 1000
    assert agent_usage.main(["cost", "--session", "aaaa1", "--since", "2099-01-01"]) == 0
    out = capsys.readouterr().out
    assert f"TOKEN COST: session {S_A}, usage since 2099-01-01" in out
    main = next(line for line in out.splitlines() if line.startswith("main session"))
    assert main.split()[-1] == f"{MAIN_A:,}", "the row before the date is left out"
    agent_usage.main(["cost", "--session", "aaaa1", "--since", "2099-02-01"])
    assert "(no token usage recorded for it in that time)" in capsys.readouterr().out


def test_cost_only_reads(tmp_path, monkeypatch, capsys):
    absent = tmp_path / "nowhere" / "conversation_history.db"
    monkeypatch.setattr(conversation_db, "DB_PATH", absent)
    for argv in (["cost"], ["cost", "--ticket", "ALPH-D1-001"], ["cost", "--session", "abc"]):
        agent_usage.main(argv)
    capsys.readouterr()
    assert not absent.exists() and not absent.parent.exists(), "no database is created by asking"

    old = tmp_path / "v4.db"
    monkeypatch.setattr(conversation_db, "DB_PATH", old)
    con = sqlite3.connect(old)
    for migrate in (conversation_db._migration_1_base_schema, conversation_db._migration_2_byte_offset,
                    conversation_db._migration_3_message_kind,
                    conversation_db._migration_4_session_header_and_ingest_identity):
        migrate(con)
    con.execute("PRAGMA user_version = 4")
    con.commit()
    con.close()
    before = old.read_bytes()
    assert agent_usage.main(["cost"]) == 1
    assert "Run `simplex history ingest` once" in capsys.readouterr().err
    assert old.read_bytes() == before, "an older database is left as it was"

    con = sqlite3.connect(old)      # caught in the middle of migration 5: columns there, version not moved
    con.execute("ALTER TABLE message_usage ADD COLUMN counted INTEGER NOT NULL DEFAULT 1")
    con.commit()
    con.close()
    assert agent_usage.main(["cost"]) == 1
    assert "Run `simplex history ingest` once" in capsys.readouterr().err


def test_cost_with_nothing_recorded_and_bad_arguments(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(conversation_db, "DB_PATH", tmp_path / "empty.db")
    conversation_db.get_connection().close()
    assert agent_usage.main(["cost"]) == 0
    assert "(no token usage recorded in that time)" in capsys.readouterr().out
    assert agent_usage.main(["cost", "--ticket", "ALPH-D1-001"]) == 0
    assert "0 agent(s), 0 tokens" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        agent_usage.main(["cost", "--since", "last week"])
    with pytest.raises(SystemExit):
        agent_usage.main(["cost", "--session", "a", "--ticket", "ALPH-D1-001"])
    capsys.readouterr()
