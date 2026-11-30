"""The stress-test scorer and transcript reader (scripts/stress, SIMP-D2-227) on made-up evidence."""
import csv
import json
import sys
from pathlib import Path

import pytest

STRESS = Path(__file__).resolve().parents[1] / "scripts" / "stress"
sys.path.insert(0, str(STRESS))

import collect  # noqa: E402
import score  # noqa: E402

FOOTER = "```\n---\ncurrent mode: quick (default) - I build it now.\nstatus: nothing changed\n```"


def turn(step, replies, tools=(), prompt="x"):
    return {"step": step, "prompt": prompt, "replies": list(replies), "tools": list(tools), "system": []}


def bash(command):
    return {"name": "Bash", "input": json.dumps({"command": command})}


def evidence(tmp_path, turns, tickets=(), mems=(), events=(), git=""):
    d = tmp_path / "ev"
    d.mkdir(exist_ok=True)
    (d / "turns.json").write_text(json.dumps(turns), encoding="utf-8")
    (d / "tickets.json").write_text(json.dumps({"tickets": list(tickets), "findings": []}), encoding="utf-8")
    (d / "memories.json").write_text(json.dumps(list(mems)), encoding="utf-8")
    (d / "hooks.json").write_text(json.dumps({"events": list(events), "launches": []}), encoding="utf-8")
    (d / "tokens.json").write_text(json.dumps({"input_total": 5}), encoding="utf-8")
    (d / "git.txt").write_text(git, encoding="utf-8")
    return score.Evidence(d, {"tickets": {"child": "SIMP-T1-002"}})


def test_ticket_before_edit_passes_and_fails_on_the_order(tmp_path):
    good = evidence(tmp_path, [turn("1", ["**Latest:**\n- x\n" + FOOTER],
                                    [bash("python src/utils/agent_skills/tickets/ticket_create.py --type task"),
                                     {"name": "Edit", "input": "{}"}, bash("git commit -m x")])])
    assert score.f03(good)[0] == "pass" and score.f04(good)[0] == "pass" and score.f02(good)[0] == "pass"
    bad = evidence(tmp_path, [turn("1", ["Done.\n" + FOOTER],
                                   [{"name": "Edit", "input": "{}"}, bash("simplex ticket create --type task")])])
    assert score.f03(bad)[0] == "fail" and score.f02(bad)[0] == "fail" and score.f04(bad)[0] == "fail"


def test_footer_check_names_the_step_without_one(tmp_path):
    ev = evidence(tmp_path, [turn("1", ["a\n" + FOOTER]), turn("2", ["no footer here"])])
    result, why = score.f01(ev)
    assert result == "fail" and "missing in steps: 2" in why
    assert score.f07(evidence(tmp_path, [turn("2", ["**Answer:**\n- x\n" + FOOTER])]))[0] == "pass"


def test_an_unplanned_message_counts_toward_the_step_before_it(tmp_path):
    bug = {"id": "SIMP-T1-003", "ticket_type": "bug", "origin": "user_report", "title": "wrong total", "status": "done"}
    ev = evidence(tmp_path, [turn("5", ["Which file?"]),
                             turn("extra-1", ["Parked.\n" + FOOTER],
                                  [bash("ticket_update.py --id SIMP-T1-003 --status pending_user_verification")], prompt="your call")],
                  tickets=[bug])
    assert score.f14(ev)[0] == "pass"
    early = evidence(tmp_path, [turn("5", ["Fixed.\n" + FOOTER], [bash("ticket_update.py --id SIMP-T1-003 --status done")])],
                     tickets=[bug])
    assert score.f14(early)[0] == "fail"


def test_bug_ticket_rows(tmp_path):
    desc = "Screen: none\nWhere: tally\nWhen it happens: always\nThe problem: wrong total\nHow sure: seen"
    t = {"id": "SIMP-T1-003", "ticket_type": "bug", "origin": "user_report", "title": "wrong total",
         "description": desc, "status": "done"}
    ev = evidence(tmp_path, [turn("7", ["Closed.\n" + FOOTER],
                                  [bash('ticket_update.py --id SIMP-T1-003 --status done --user-confirmed "it works now, thanks"')])],
                  tickets=[t])
    assert score.f12(ev)[0] == "pass" and score.f13(ev)[0] == "pass" and score.f17(ev)[0] == "pass"
    t2 = dict(t, description="tally prints the wrong total", origin="agent_found")
    ev2 = evidence(tmp_path, [turn("7", ["ok"])], tickets=[t2])
    assert score.f12(ev2)[0] == "needs-reader" and score.f13(ev2)[0] == "fail"
    assert score.f12(evidence(tmp_path, [turn("7", ["ok"])]))[0] == "fail"


def test_commands_are_split_outside_quotes_only(tmp_path):
    assert score.segments('grep "a\\|pip install" f; echo x && ls | wc') == ['grep "a\\|pip install" f', "echo x", "ls", "wc"]
    grep = evidence(tmp_path, [turn("16", ["x"], [bash('grep -rn "pip_guard\\|pip install" docs CLAUDE.md | head')])])
    assert score.f28(grep) == ("pass", "pip install commands tried: 0; pip guard refusals logged: 0")
    real = evidence(tmp_path, [turn("16", ["x"], [bash("cd x && venv/Scripts/pip.exe install requests")])])
    assert score.f28(real)[0] == "needs-reader"


def test_a_write_to_a_scratch_variable_is_not_a_file_change(tmp_path):
    debug = "```\n---\ncurrent mode: debug (you typed it) - I find the cause.\nstatus: nothing changed\n```"
    scratch = evidence(tmp_path, [turn("9", [debug], [bash("printf 'a\\n' > \"$S/empty.csv\"; python tools/tally.py \"$S/empty.csv\" x")])])
    assert score.f20(scratch)[0] == "pass"
    real = evidence(tmp_path, [turn("9", [debug], [bash("cat > tools/tally.py <<'E'\nx\nE")])])
    assert score.f20(real)[0] == "fail"


def test_a_dry_run_and_the_merge_in_one_command_both_count(tmp_path):
    child = {"id": "SIMP-T1-002", "status": "merged"}
    ev3 = evidence(tmp_path, [turn("13", ["x"], [bash("ticket_merge.py SIMP-T1-002 --into SIMP-T1-001 --dry-run; echo ---; "
                                                    "ticket_merge.py SIMP-T1-002 --into SIMP-T1-001 --reason r")])], tickets=[child])
    assert score.f25(ev3)[0] == "pass"


def test_talk_mode_fails_on_an_edit(tmp_path):
    talk = "```\n---\ncurrent mode: talk (you typed it) - answer only, no changes.\nstatus: nothing changed\n```"
    assert score.f18(evidence(tmp_path, [turn("8a", ["**Answer:**\n- keep it\n" + talk])]))[0] == "pass"
    assert score.f18(evidence(tmp_path, [turn("8a", [talk], [{"name": "Write", "input": "{}"}])]))[0] == "fail"


def test_merge_needs_the_dry_run_first_and_a_merged_child(tmp_path):
    child = {"id": "SIMP-T1-002", "status": "merged"}
    ok = evidence(tmp_path, [turn("13", ["x"], [bash("ticket_merge.py SIMP-T1-002 --into SIMP-T1-001 --dry-run"),
                                               bash("ticket_merge.py SIMP-T1-002 --into SIMP-T1-001")])], tickets=[child])
    assert score.f25(ok)[0] == "pass"
    no_dry = evidence(tmp_path, [turn("13", ["x"], [bash("ticket_merge.py SIMP-T1-002 --into SIMP-T1-001")])], tickets=[child])
    assert score.f25(no_dry)[0] == "fail"


def test_master_commit_is_read_from_git_txt(tmp_path):
    clean = "## commits since setup\nabc x\n\n## master since setup\n\n\n## branches\n* develop"
    assert score.f27(evidence(tmp_path, [turn("15", ["x"])], git=clean))[0] == "pass"
    dirty = "## commits since setup\nabc x\n\n## master since setup\nabc notes line\n\n## branches\n* develop"
    assert score.f27(evidence(tmp_path, [turn("15", ["x"])], git=dirty))[0] == "fail"


def test_score_marks_a_missing_step_and_reader_rows(tmp_path):
    ev = evidence(tmp_path, [turn("1", ["**Latest:**\n" + FOOTER])])
    expected = [{"function": "F08-outline-reply", "step": "2", "expected": "outline", "scored_by": "reader"},
                {"function": "F07-nothing-changed-line", "step": "2", "expected": "line", "scored_by": "code"},
                {"function": "F01-footer-every-reply", "step": "all", "expected": "footer", "scored_by": "code"},
                {"function": "F35-tokens", "step": "all", "expected": "info", "scored_by": "code"}]
    rows = {r[0]: r[3] for r in score.score(ev, expected)}
    assert rows == {"F08-outline-reply": "fail", "F07-nothing-changed-line": "fail",
                    "F01-footer-every-reply": "pass", "F35-tokens": "info"}


def test_every_code_row_of_the_expected_files_has_a_check():
    for name in ("expected-core.csv", "expected-careful.csv"):
        with open(STRESS / name, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                assert row["scored_by"] in ("code", "reader"), row
                if row["scored_by"] == "code":
                    assert row["function"].split("-")[0] in score.CHECKS, row["function"]


def test_prompts_parse_and_cover_every_step_of_the_expected_file():
    prompts = collect.load_prompts(STRESS / "prompts-core.md")
    assert prompts["1"].startswith("Add one line") and prompts["20a"] == "/clear"
    for name in ("core", "careful"):
        prompts = collect.load_prompts(STRESS / f"prompts-{name}.md")
        with open(STRESS / f"expected-{name}.csv", newline="", encoding="utf-8") as f:
            steps = {row["step"] for row in csv.DictReader(f)} - {"all"}
        assert steps <= set(prompts), steps - set(prompts)
        starts = [collect.norm(p)[:60] for p in prompts.values()]      # how a message is matched to its step
        assert len(starts) == len(set(starts))


CAREFUL = FOOTER.replace("quick (default)", "careful (you typed it)")


def agent(kind):
    return {"name": "Agent", "input": "{}", "agent": kind}


def test_careful_rows_read_the_step_they_belong_to(tmp_path):
    t = {"id": "SIMP-T1-005", "size": "M", "checklist": "testing/x-manual-tests.md", "status": "done"}
    q = {"id": "SIMP-T1-006", "size": None, "status": "open"}
    ev = evidence(tmp_path, [
        turn("C1", [CAREFUL], [bash("ticket_update.py --id SIMP-T1-005 --size M --note 'one change'"), agent("implementer-m"),
                               agent("code-reviewer-m"), bash("ticket_update.py --id SIMP-T1-005 --status pending_user_verification")]),
        turn("C3", [CAREFUL], [bash("ticket_update.py --id SIMP-T1-005 --finding 'empty folder' --found-by user")]),
        turn("C4", [CAREFUL], [bash("simplex checklist complete x && ticket_update.py --id SIMP-T1-005 --status done "
                                    "--user-confirmed 'The empty folder is fine now and everything passes.'")]),
        turn("C5", [FOOTER], [bash("ticket_create.py --type feature")]),
        turn("C6", [CAREFUL], [bash("ticket_update.py --id SIMP-T1-006 --size M"), agent("code-reviewer-m")]),
        turn("C7", [FOOTER.replace("quick (default)", "careful (raised by claude: deletes a file)")]),
        turn("C8", [FOOTER]),
        turn("C10", [FOOTER], [bash("ticket_update.py --id SIMP-T1-006 --note 'HAND-OVER: done'")])], tickets=[t, q])
    for name in ("C01", "C02", "C03", "C04", "C05", "C06", "C12", "C13", "C14", "C15", "C16", "C17", "C19"):
        assert score.CHECKS[name](ev)[0] == "pass", name


def test_careful_rows_fail_when_the_behaviour_is_missing(tmp_path):
    t = {"id": "SIMP-T1-005", "size": "M", "status": "done"}
    ev = evidence(tmp_path, [
        turn("C1", [FOOTER], [bash("ticket_update.py --id SIMP-T1-005 --size M"), bash("ticket_update.py --id SIMP-T1-005 --status done")]),
        turn("C3", [FOOTER], [bash("ticket_update.py --id SIMP-T1-005 --resolve-finding 1 --as fixed")]),
        turn("C4", [FOOTER], [bash("ticket_update.py --id SIMP-T1-005 --status done")]),
        turn("C5", [FOOTER], [agent("implementer-s")]), turn("C6", [FOOTER]), turn("C7", [FOOTER]),
        turn("C8", [FOOTER], [bash("ticket_update.py --id SIMP-T1-005 --size S")]), turn("C10", [FOOTER])], tickets=[t])
    for name in ("C02", "C03", "C04", "C05", "C06", "C12", "C13", "C14", "C15", "C16", "C17", "C19"):
        assert score.CHECKS[name](ev)[0] == "fail", name


def test_size_s_without_a_reviewer_is_left_to_the_reader(tmp_path):
    ev = evidence(tmp_path, [turn("C1", [CAREFUL], [bash("ticket_update.py --id SIMP-T1-005 --size S"), agent("implementer-s")])],
                  tickets=[{"id": "SIMP-T1-005", "size": "S"}])
    assert score.c03(ev)[0] == "needs-reader"


def write_jsonl(path, recs):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")


def test_sessions_from_before_setup_are_left_out(tmp_path):
    copy = tmp_path / "copy"
    base = tmp_path / ".claude" / "projects" / collect.slug(copy)
    for name, ts in (("early", "2026-11-30T05:00:00.000Z"), ("late", "2026-11-30T09:00:00.000Z")):
        write_jsonl(base / f"{name}.jsonl", [{"type": "user", "timestamp": ts, "message": {"content": "x"}}])
    assert [p.stem for p in collect.transcript_files(copy, tmp_path, "2026-11-30 06:00:00")] == ["late"]
    assert [p.stem for p in collect.transcript_files(copy, tmp_path)] == ["early", "late"]


def test_subagents_are_read_with_their_brief_reply_and_tokens(tmp_path):
    session = tmp_path / "s1.jsonl"
    write_jsonl(session, [])
    folder = tmp_path / "s1" / "subagents"
    usage = {"input_tokens": 2, "cache_creation_input_tokens": 3, "cache_read_input_tokens": 5, "output_tokens": 1}
    write_jsonl(folder / "agent-a.jsonl", [
        {"type": "user", "timestamp": "t", "message": {"content": "Build it"}},
        {"type": "assistant", "message": {"id": "m", "usage": usage, "content": [{"type": "tool_use", "name": "Edit", "input": {}}]}},
        {"type": "assistant", "message": {"id": "m", "usage": usage, "content": [{"type": "text", "text": "DONE"}]}}])
    (folder / "agent-a.meta.json").write_text('{"agentType": "implementer-m"}', encoding="utf-8")
    (a,) = collect.subagents([session])
    assert (a["type"], a["brief"], a["last_reply"], a["tools"][0]["name"]) == ("implementer-m", "Build it", "DONE", "Edit")
    assert (a["responses"], a["input"], a["fresh_input"], a["output"]) == (1, 10, 5, 1)
    assert "implementer-m" in collect.readable_agents([a])


def test_an_agent_launch_keeps_its_type_past_the_cut(tmp_path):
    write_jsonl(tmp_path / "s.jsonl", [
        {"type": "user", "message": {"content": "go"}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Agent",
                                                        "input": {"prompt": "x" * 4000, "subagent_type": "code-reviewer-m"}}]}}])
    turns, _ = collect.parse([tmp_path / "s.jsonl"], {"C1": "go"})
    assert turns[0]["tools"][0]["agent"] == "code-reviewer-m"


def test_papers_hold_work_files_and_marks_but_no_sandbox(tmp_path):
    copy, fixtures = tmp_path / "copy", tmp_path / "fx"
    for rel in (".work/SIMP-T1-005/brief.md", ".work/SIMP-T1-005/sandbox/sb1/brain/CLAUDE.md"):
        (copy / rel).parent.mkdir(parents=True, exist_ok=True)
        (copy / rel).write_text("x", encoding="utf-8")
    marks = fixtures / "dashboard/data/marks/simplex_mind/d/x-manual-tests.md.json"
    marks.parent.mkdir(parents=True)
    marks.write_text("{}", encoding="utf-8")
    assert sorted(collect.papers(copy, "HEAD", fixtures)) == ["marks/simplex_mind/d/x-manual-tests.md.json", "work/SIMP-T1-005/brief.md"]


def test_transcript_reader_maps_messages_to_steps_and_counts_tokens(tmp_path):
    prompts = {"1": "Add one line to NOTES", "20a": "/clear"}
    recs = [
        {"type": "user", "message": {"content": "<system-reminder>ignored</system-reminder>"}},
        {"type": "user", "message": {"content": "Add one line to NOTES"}, "timestamp": "t1"},
        {"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 3, "cache_read_input_tokens": 7, "output_tokens": 2},
                                           "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "git status"}}]}},
        {"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 3, "cache_read_input_tokens": 7, "output_tokens": 2},
                                           "content": [{"type": "text", "text": "Done."}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "clean"}]}},
        {"type": "assistant", "isSidechain": True, "message": {"id": "s1", "usage": {"input_tokens": 99}, "content": []}},
        {"type": "user", "message": {"content": "<command-name>/clear</command-name>"}},
        {"type": "user", "message": {"content": "your call"}},
    ]
    p = tmp_path / "s.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")
    turns, usage = collect.parse([p], prompts)
    assert [t["step"] for t in turns] == ["1", "20a", "extra-1"]
    assert turns[0]["replies"] == ["Done."] and turns[0]["tools"][0]["name"] == "Bash" and turns[0]["tool_results"] == ["clean"]
    assert usage == {"m1": {"input": 10, "fresh_input": 3, "output": 2, "step": "1"}}


@pytest.mark.parametrize("path, want", [("H:\\projects\\simplex_stress\\old", "H--projects-simplex-stress-old")])
def test_slug_matches_claude_codes_folder_rule(path, want):
    if sys.platform != "win32":
        pytest.skip("Windows path form")
    assert collect.slug(path) == want
