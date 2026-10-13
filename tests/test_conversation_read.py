"""conversation_read views (SIMP-D2-043): header + outline by default, head+tail
truncation under --full, merged context windows under --query, one window
under --around, keyword-ranked list-sessions. Transcripts are stored whole;
these are views over them."""
import json

import pytest

from conversation import conversation_db, conversation_read


@pytest.fixture
def conv(tmp_path, monkeypatch):
    # conversation_read binds the bare `conversation_db` module (its own dir is
    # on sys.path); the package import above is a second instance. Patch both
    # so no test can ever touch the real conversation_history.db.
    import conversation_db as bare_db
    monkeypatch.setattr(conversation_db, "DB_PATH", tmp_path / "conv.db")
    monkeypatch.setattr(bare_db, "DB_PATH", tmp_path / "conv.db")
    conn = conversation_db.get_connection()
    conversation_db.upsert_session(conn, "S1", slug="alpha-session", git_branch="develop",
                                   first_message_at="2026-09-05T10:00:00Z",
                                   last_message_at="2026-09-05T10:00:09Z", message_count=10)
    rows = [
        ("user", "text", "please fix the campfire smoke bug SIMP-D2-999"),
        ("assistant", "text", "Looking at the campfire code now."),
        ("assistant", "tool_use", "[tool_use: Edit] file_path: H:/proj/Assets/Campfire.cs"),
        ("user", "tool_result", "[tool_result: Edit] ok"),
        ("user", "text", "also the smoke never stops"),
        ("assistant", "text", "x" * 6000),
        ("user", "text", "thanks, commit it"),
        ("assistant", "text", "Committed the campfire fix."),
        ("user", "text", "unrelated: list the branches"),
        ("assistant", "text", "develop, master"),
    ]
    for i, (role, kind, content) in enumerate(rows):
        conversation_db.insert_message(conn, uuid=f"m{i:02d}-uuid-{i}", session_id="S1", role=role,
                                       content=content, timestamp=f"2026-09-05T10:00:0{i}Z",
                                       sequence_num=i, kind=kind)
    conversation_db.build_session_header(conn, "S1")
    conversation_db.upsert_session(conn, "S2", slug="beta-session", git_branch="develop",
                                   first_message_at="2026-09-04T10:00:00Z",
                                   last_message_at="2026-09-04T10:00:01Z", message_count=1)
    conversation_db.insert_message(conn, uuid="s2-m0", session_id="S2", role="user",
                                   content="rotate the building with the scroll wheel",
                                   timestamp="2026-09-04T10:00:00Z", sequence_num=0)
    conversation_db.build_session_header(conn, "S2")
    conn.commit()
    conn.close()
    return tmp_path


def _run(capsys, *argv):
    conversation_read.main(list(argv))
    return capsys.readouterr().out


def test_header_and_keywords_built_from_messages(conv):
    conn = conversation_db.get_connection()
    s = conversation_db.get_session(conn, "S1")
    conn.close()
    assert s["header"].startswith("please fix the campfire smoke bug SIMP-D2-999")
    assert "tickets: SIMP-D2-999" in s["header"]
    assert "edited: Campfire.cs" in s["header"]
    kws = json.loads(s["keywords"])
    assert "campfire" in kws and "smoke" in kws and "simp-d2-999" in kws
    assert "the" not in kws and "please" not in kws


def test_get_session_default_is_outline(conv, capsys):
    out = _run(capsys, "--action", "get-session", "--session-id", "S1")
    assert "Header:   please fix the campfire" in out
    assert "Keywords:" in out
    assert "## Outline — 4 user prompt(s) of 10 messages" in out  # tool_result rows are not prompts
    assert "#0000  m00-uuid" in out and "#0008  m08-uuid" in out
    assert "Looking at the campfire code now." not in out  # assistant text is not in the outline
    assert "x" * 100 not in out


def test_full_view_truncates_head_and_tail(conv, capsys):
    out = _run(capsys, "--action", "get-session", "--session-id", "S1", "--full")
    assert "Looking at the campfire code now." in out
    assert "[... 1000 chars omitted ...]" in out
    assert out.count("x" * 2500) == 2 and "x" * 5001 not in out


def test_query_prints_merged_windows_with_hits_marked(conv, capsys):
    out = _run(capsys, "--action", "get-session", "--session-id", "S1", "--query", "campfire", "--context", "1")
    # hits: #0, #1, #2 (tool_use names Campfire.cs), #7 -> windows [0..3] and [6..8]
    assert "4 match(es)" in out and "2 window(s)" in out
    assert "--- #0000..#0003" in out and "--- #0006..#0008" in out
    assert "*[#0000" in out and "*[#0007" in out
    assert " [#0003" in out  # context row, not a hit
    assert "develop, master" not in out  # #8 is in the window; #9 is not


def test_around_prints_one_window(conv, capsys):
    out = _run(capsys, "--action", "get-session", "--session-id", "S1",
               "--around", "m04", "--before", "1", "--after", "1")
    assert "## Window around #0004 m04-uuid" in out
    assert "*[#0004" in out and "[#0003" in out and "[#0005" in out
    assert "[#0002" not in out and "[#0006" not in out


def test_merge_windows_merges_touching_ranges():
    assert conversation_read.merge_windows([0, 1, 7], 1, 1) == [(0, 2), (6, 8)]
    assert conversation_read.merge_windows([3, 5], 1, 1) == [(2, 6)]  # touching: 2..4 + 4..6
    assert conversation_read.merge_windows([10], 2, 2, hi=11) == [(8, 11)]


def test_list_sessions_query_ranks_by_keyword_coverage(conv, capsys):
    out = _run(capsys, "--action", "list-sessions", "--query", "campfire smoke")
    lines = [ln for ln in out.splitlines() if "-session" in ln]
    assert lines and lines[0].strip().startswith("1.00") and "alpha-session" in lines[0]
    assert "beta-session" not in out  # zero overlap is excluded
    out = _run(capsys, "--action", "list-sessions", "--query", "scroll wheel rotate")
    assert "beta-session" in out and "alpha-session" not in out


def test_search_groups_hits_by_session_with_header(conv, capsys):
    out = _run(capsys, "--action", "search", "--query", "campfire")
    assert "--- session S1 [develop] 2026-09-05 — please fix the campfire" in out
    assert out.count("--- session") == 1
    out = _run(capsys, "--action", "search", "--query", "campfire", "--context", "1")
    assert "*#0000" in out and " #0001" in out


def test_truncate_head_tail_leaves_short_text_alone():
    assert conversation_read.truncate_head_tail("short", 10, 10) == "short"
    t = conversation_read.truncate_head_tail("a" * 30, 10, 10)
    assert t.startswith("a" * 10) and t.endswith("a" * 10) and "[... 10 chars omitted ...]" in t


# ── SIMP-D2-084: harness-injected user rows are not prompts ──────────────────

def test_harness_rows_excluded_from_outline_header_and_keywords(conv, capsys):
    conn = conversation_db.get_connection()
    conversation_db.upsert_session(conn, "S3", slug="gamma-session", git_branch="develop",
                                   first_message_at="2026-09-06T10:00:00Z",
                                   last_message_at="2026-09-06T10:00:05Z", message_count=5)
    rows = [
        "<local-command-caveat>Caveat: The messages below were generated by the user while running local commands.",
        "<command-name>/plan</command-name> <command-message>plan</command-message> <command-args></command-args>",
        "<bash-input>simplex distill limit 1</bash-input>",
        "You can continue now. Continue the task you were working on when the usage limit was reached.",
        "please tune the campfire keyword scoring",
    ]
    for i, content in enumerate(rows):
        conversation_db.insert_message(conn, uuid=f"s3-m{i}", session_id="S3", role="user", content=content,
                                       timestamp=f"2026-09-06T10:00:0{i}Z", sequence_num=i)
    conversation_db.build_session_header(conn, "S3")
    s = conversation_db.get_session(conn, "S3")
    conn.commit()
    conn.close()
    assert s["header"].startswith("please tune the campfire keyword scoring")
    kws = json.loads(s["keywords"])
    assert "campfire" in kws and "caveat" not in kws and "command" not in kws and "local" not in kws
    out = _run(capsys, "--action", "get-session", "--session-id", "S3")
    assert "## Outline — 1 user prompt(s) of 5 messages" in out
    assert "<command-name>" not in out and "<bash-input>" not in out
    assert conversation_db.is_harness_row("  <task-notification>x") is True
    assert conversation_db.is_harness_row("tell me about <task-notification> handling") is False


@pytest.mark.parametrize("row", [
    # row-level: stored user-text rows the list missed (SIMP-D2-148; shapes from real transcripts)
    "Review this change for security vulnerabilities.\n\nChanged files (you may Read these and any other file in the repo):",
    "Base directory for this skill: C:\\Users\\x\\.claude\\plugins\\cache\\superpowers\\skills\\brainstorming\n\n# Brainstorming",
    "[Image: original 3438x1432, displayed at 2000x833. Multiply coordinates by 1.72 to map to original image.]",
    "Stop hook feedback:\n[unity-compile] The Unity editor's real compiler rejected the current .cs set (3 errors)",
    "[Usage limit reached; a short grace allowance remains, then this turn is cut off without warning.",
    "[Earlier usage-limit notes no longer apply. Continue working normally. Don't mention this to the user.]",
    "Background agent \"Play-verify 806 follow-ups + 807 checklist dry-run\" was stopped by the user.",
    # hook-level: the three auto-continuation wordings, shared with hook_state
    "Your claude.ai usage limit has reset. Continue the task you were working on when the limit was reached;",
    "Your claude.ai usage is available again before the usage-limit reset. Continue the task you were working on",
    "You can continue now. Continue the task you were working on when the usage limit was reached;",
])
def test_harness_rows_the_list_used_to_miss(row):
    assert conversation_db.is_harness_row(row) is True


def test_user_rows_that_resemble_harness_rows_stay_prompts():
    assert conversation_db.is_harness_row("please review this change for security before i merge") is False
    assert conversation_db.is_harness_row("the background agent stopped, what happened?") is False
    assert conversation_db.is_harness_row("my claude.ai usage limit has reset, carry on") is False


def test_every_harness_prefix_fits_the_window_is_harness_row_reads():
    assert all(len(p) <= 40 for p in conversation_db.HARNESS_PREFIXES)


def test_stats_show_the_subagent_share_and_the_rows_not_counted(conv, capsys):
    """SIMP-D1-079: totals count one row per response and name the subagent share."""
    conn = conversation_db.get_connection()
    for uuid, mid, out, agent in (("a1", "msg_1", 10, None), ("a2", "msg_1", 10, None),
                                  ("s1", "msg_2", 40, "agent-x")):
        conversation_db.insert_usage(conn, uuid=uuid, session_id="S1", timestamp="2026-09-05T10:00:01Z",
                                     output_tokens=out, cache_read_tokens=50, message_id=mid,
                                     agent_id=agent, agent_type="scribe" if agent else None)
    conn.commit()
    conn.close()
    conversation_read.action_stats(None)
    out = capsys.readouterr().out
    assert "Files ingested:     0 session transcripts, 0 subagent transcripts" in out
    assert "Responses:          2" in out
    assert "Total:              150" in out
    assert "  Of it, subagents: 90 (60.0%) in 1 responses by 1 agent(s), captured from 2026-09-05" in out
    assert "Not counted:        1 stored rows that repeat a response" in out
