"""Agent office reader (SIMP-D2-161): Claude Code's per-agent files become
agent_spawned / agent_working / agent_completed events, on invented transcript
lines and an invented clock. Nothing but the reduced fields may leave it."""
import json
import os
from types import SimpleNamespace

import pytest

from agent_office import agent_watch
from agent_office.agent_watch import AgentWatcher, classify_line, describe_tool_use

T0 = 1_700_000_000.0


def _tool(name, **tool_input):
    return {"type": "assistant", "message": {"role": "assistant", "stop_reason": None, "content": [
        {"type": "tool_use", "id": "toolu_x", "name": name, "input": tool_input}]}}


def _text(text="All done.", stop="end_turn"):
    return {"type": "assistant", "message": {"role": "assistant", "stop_reason": stop,
                                             "content": [{"type": "text", "text": text}]}}


def _thinking():
    return {"type": "assistant", "message": {"role": "assistant", "stop_reason": None, "content": [
        {"type": "thinking", "thinking": "hm", "signature": "s"}]}}


def _user(content="Do the thing"):
    return {"type": "user", "message": {"role": "user", "content": content}}


def _result(text="ok"):
    return _user([{"type": "tool_result", "tool_use_id": "toolu_x", "content": text}])


@pytest.fixture
def room(tmp_path):
    """A fake ~/.claude/projects/<folder> with one session, an adjustable clock,
    and a watcher over it. Files are stamped with the fake clock's time."""
    base = tmp_path / "projects" / "H--fake-brain"
    agents = base / "session-1" / "subagents"
    agents.mkdir(parents=True)
    (base / "session-0").mkdir()  # a session that never started an agent
    clock = SimpleNamespace(now=T0)

    def _stamp(path, when=None):
        when = clock.now if when is None else when
        os.utime(path, (when, when))

    def add(agent_id, lines=(), meta=None, when=None, transcript=True):
        meta = {"agentType": "code-reviewer", "description": "Review the diff"} if meta is None else meta
        meta_path = agents / f"agent-{agent_id}.meta.json"
        meta_path.write_text(json.dumps(meta), encoding="utf-8")
        _stamp(meta_path, when)
        if transcript:
            path = agents / f"agent-{agent_id}.jsonl"
            path.write_bytes(b"".join(json.dumps(x).encode() + b"\n" for x in lines))
            _stamp(path, when)

    def append(agent_id, *lines, raw=None):
        path = agents / f"agent-{agent_id}.jsonl"
        with open(path, "ab") as fh:
            fh.write(raw if raw is not None else
                     b"".join(json.dumps(x).encode() + b"\n" for x in lines))
        _stamp(path)

    def set_meta(agent_id, meta):
        path = agents / f"agent-{agent_id}.meta.json"
        path.write_text(json.dumps(meta), encoding="utf-8")
        _stamp(path, clock.now + 1)  # a visibly newer mtime

    watcher = AgentWatcher([base], clock=lambda: clock.now, rescan=0)

    def poll(advance=0.0):
        clock.now += advance
        return watcher.poll()

    return SimpleNamespace(add=add, append=append, set_meta=set_meta, poll=poll, clock=clock,
                           watcher=watcher, base=base, agents=agents)


def _types(events):
    return [e["type"] for e in events]


# ── the reduced status line ─────────────────────────────────────────────────

def test_status_keeps_the_base_name_only():
    status = describe_tool_use("Read", {"file_path": "H:\\projects\\secret_client\\notes.md"})
    assert status == "reading notes.md"
    assert describe_tool_use("Edit", {"file_path": "/home/u/private/app.py"}) == "editing app.py"
    assert describe_tool_use("Write", {"file_path": "a/b/c.txt"}) == "writing c.txt"


def test_status_truncates_commands_and_patterns():
    status = describe_tool_use("Bash", {"command": "echo " + "x" * 500})
    assert status.startswith("running: echo xxx")
    assert len(status) <= len("running: ") + agent_watch.COMMAND_CHARS
    assert len(describe_tool_use("Grep", {"pattern": "p" * 200})) <= 20 + agent_watch.PATTERN_CHARS
    assert describe_tool_use("Bash", {"command": "git status\nrm -rf x"}) == "running: git status rm -rf x"


def test_status_for_other_tools_carries_no_input():
    assert describe_tool_use("WebSearch", {"query": "confidential merger"}) == "searching the web"
    assert describe_tool_use("WebFetch", {"url": "https://example.com/a/b?token=1"}) == "fetching example.com"
    # only the host name: no credentials, query, fragment, or text that is not a URL
    for url in ("https://user:hunter2-SECRET@example.com/path", "https://example.com?token=SECRET",
                "https://example.com#frag-SECRET", "https://example.com\\private\\SECRET"):
        assert "SECRET" not in describe_tool_use("WebFetch", {"url": url}), url
    assert describe_tool_use("WebFetch", {"url": "summarise the SECRET merger memo"}) == "fetching"
    assert describe_tool_use("WebFetch", {"url": {"nested": "SECRET"}}) == "fetching"
    assert describe_tool_use("mcp__UnityMCP__read_console", {"x": 1}) == "UnityMCP: read_console"
    assert describe_tool_use("Agent", {"prompt": "secret"}) == "starting a helper"
    assert describe_tool_use("SomethingNew", {"body": "secret"}) == "using SomethingNew"
    assert describe_tool_use(None, None) == "using tool"
    assert describe_tool_use({"name": "SECRET"}, None) == "using tool"


def test_only_real_strings_are_shown():
    assert describe_tool_use("Read", {"file_path": {"nested": "SECRET value in a dict"}}) == "reading"
    assert describe_tool_use("Bash", {"command": ["rm", "SECRET"]}) == "running: "
    assert describe_tool_use("Grep", {"pattern": 12345}) == "searching for ''"
    assert describe_tool_use("Skill", {"skill": {"x": "SECRET"}}) == "using a skill"
    assert describe_tool_use("Skill", {"skill": "unity-cli"}) == "using /unity-cli"


def test_classify_line():
    assert classify_line(_tool("Read", file_path="/a/b.py")) == ("tool", "reading b.py", None)
    assert classify_line(_text()) == ("text", None, "end_turn")
    assert classify_line(_text(stop=None)) == ("text", None, None)
    assert classify_line(_thinking()) == ("thinking", None, None)
    assert classify_line(_user()) == ("user", None, None)
    assert classify_line({"type": "attachment", "attachment": {}}) == (None, None, None)
    assert classify_line("not a record") == (None, None, None)
    assert classify_line({"type": "assistant", "message": None}) == (None, None, None)


# ── what is in the room when the watcher starts ─────────────────────────────

def test_start_announces_live_agents_with_their_last_status(room):
    room.add("aaa111", [_user(), _tool("Read", file_path="/x/one.py"), _result(),
                        _tool("Bash", command="pytest")], when=T0 - 30)
    events = room.poll()
    assert _types(events) == ["agent_spawned", "agent_working"]
    assert events[0]["agent"] == {"id": "agent-aaa111", "name": "code-reviewer",
                                  "role": "code-reviewer", "task": "Review the diff"}
    assert events[1] == {"type": "agent_working", "agentId": "agent-aaa111",
                         "status": "running: pytest"}
    assert [a["id"] for a in room.watcher.alive()] == ["agent-aaa111"]


def test_start_ignores_old_and_already_finished_agents(room):
    room.add("old111", [_user(), _tool("Read", file_path="a.py")], when=T0 - 3600)
    room.add("fin111", [_user(), _tool("Read", file_path="a.py"), _text()], when=T0 - 60)
    assert room.poll() == []
    assert room.watcher.alive() == []


def test_meta_without_transcript(room):
    room.add("new111", transcript=False, when=T0 - 5)            # just launched
    room.add("ghost1", transcript=False, when=T0 - 7200)          # never ran
    room.add("stop11", transcript=False, when=T0 - 5,
             meta={"agentType": "Explore", "stoppedByUser": True})
    events = room.poll()
    assert [e["agent"]["id"] for e in events] == ["agent-new111"]


# ── an agent's life while the watcher is running ────────────────────────────

def test_arrive_work_finish(room):
    assert room.poll() == []
    room.add("bbb222", [_user()])
    events = room.poll(1)
    assert _types(events) == ["agent_spawned"]
    room.append("bbb222", _thinking(), _tool("Grep", pattern="def main"))
    assert room.poll(1) == [{"type": "agent_working", "agentId": "agent-bbb222",
                             "status": "searching for 'def main'"}]
    room.append("bbb222", _result(), _text("Found it."))
    assert room.poll(1) == []                       # final text just landed
    assert room.poll(agent_watch.DONE_QUIET_S - 1) == []
    assert room.poll(1) == [{"type": "agent_completed", "agentId": "agent-bbb222",
                             "result": "done"}]
    assert room.watcher.alive() == []
    assert room.poll(60) == []                      # completed once, not again


def test_text_without_stop_reason_is_not_an_end_by_itself(room):
    room.poll()
    room.add("ccc333", [_user(), _text("Now I will write the file.", stop=None)])
    assert _types(room.poll(1)) == ["agent_spawned"]
    assert room.poll(60) == []                      # a long tool call may still be streaming
    room.append("ccc333", _tool("Write", file_path="/x/out.md"))
    assert _types(room.poll(1)) == ["agent_working"]
    room.append("ccc333", _result(), _text("Wrote it.", stop=None))
    room.poll(1)
    assert room.poll(agent_watch.UNSURE_QUIET_S - 2) == []
    assert room.poll(2) == [{"type": "agent_completed", "agentId": "agent-ccc333",
                             "result": "done"}]


def test_silent_agent_leaves_as_no_activity(room):
    room.poll()
    room.add("ddd444", [_user(), _tool("Bash", command="sleep 9999")])
    room.poll(1)
    assert room.poll(agent_watch.STALE_S - 2) == []
    assert room.poll(2) == [{"type": "agent_completed", "agentId": "agent-ddd444",
                             "result": "no activity"}]


def test_resumed_agent_arrives_again_under_the_same_id(room):
    room.poll()
    room.add("eee555", [_user(), _text()])
    room.poll(1)
    assert _types(room.poll(agent_watch.DONE_QUIET_S)) == ["agent_completed"]
    room.append("eee555", _user("One more thing"), _tool("Read", file_path="b.py"))
    events = room.poll(30)
    assert _types(events) == ["agent_spawned", "agent_working"]
    assert events[0]["agent"]["id"] == "agent-eee555"


def test_resume_of_an_agent_that_was_old_at_start(room):
    room.add("old222", [_user(), _text()], when=T0 - 3600)
    assert room.poll() == []
    room.append("old222", _user("Again"), _tool("Glob", pattern="**/*.py"))
    assert _types(room.poll(5)) == ["agent_spawned", "agent_working"]


def test_attachment_after_the_end_does_not_bring_an_agent_back(room):
    room.poll()
    room.add("fff666", [_user(), _text()])
    room.poll(1)
    room.poll(agent_watch.DONE_QUIET_S)
    room.append("fff666", {"type": "attachment", "attachment": {"type": "hook_output"}})
    assert room.poll(5) == []


def test_half_written_last_line_waits_for_its_newline(room):
    room.poll()
    room.add("ggg777", [_user()])
    room.poll(1)
    whole = json.dumps(_tool("Read", file_path="late.py")).encode()
    room.append("ggg777", raw=whole[:40])
    assert room.poll(1) == []
    room.append("ggg777", raw=whole[40:] + b"\n")
    assert room.poll(1) == [{"type": "agent_working", "agentId": "agent-ggg777",
                             "status": "reading late.py"}]


def test_broken_lines_are_skipped(room):
    room.poll()
    room.add("hhh888", [_user()])
    room.poll(1)
    room.append("hhh888", raw=b"{not json}\n\n[1, 2]\n" + json.dumps(_tool("Read", file_path="ok.py")).encode() + b"\n")
    assert room.poll(1) == [{"type": "agent_working", "agentId": "agent-hhh888",
                             "status": "reading ok.py"}]


def test_stopped_by_user_leaves_at_once(room):
    room.poll()
    room.add("iii999", [_user(), _tool("Bash", command="make")])
    room.poll(1)
    room.set_meta("iii999", {"agentType": "code-reviewer", "description": "Review the diff",
                             "stoppedByUser": True})
    assert room.poll(1) == [{"type": "agent_completed", "agentId": "agent-iii999",
                             "result": "stopped"}]


def test_a_burst_of_tool_calls_shows_only_its_last_few(room):
    room.poll()
    room.add("jjj000", [_user()])
    room.poll(1)
    room.append("jjj000", *[_tool("Read", file_path=f"f{n}.py") for n in range(10)])
    events = room.poll(1)
    assert [e["status"] for e in events] == ["reading f7.py", "reading f8.py", "reading f9.py"]


def test_missing_type_and_long_task_are_reduced(room):
    room.poll()
    room.add("kkk111", [_user()], meta={"description": "word " * 100})
    agent = room.poll(1)[0]["agent"]
    assert agent["role"] == "general-purpose"
    assert len(agent["task"]) <= agent_watch.TASK_CHARS


def test_unreadable_folder_is_not_fatal(tmp_path):
    watcher = AgentWatcher([tmp_path / "does-not-exist"], clock=lambda: T0)
    assert watcher.poll() == []


def test_half_written_meta_is_announced_only_when_whole(room):
    room.poll()
    meta = room.agents / "agent-half01.meta.json"
    meta.write_text('{"agentType": "resear', encoding="utf-8")
    (room.agents / "agent-half01.jsonl").write_bytes(json.dumps(_user()).encode() + b"\n")
    assert room.poll(1) == []
    meta.write_text(json.dumps({"agentType": "researcher", "description": "Look it up"}), encoding="utf-8")
    events = room.poll(1)
    assert _types(events) == ["agent_spawned"]
    assert events[0]["agent"]["role"] == "researcher" and events[0]["agent"]["task"] == "Look it up"


def test_a_line_half_written_when_the_watcher_starts_is_not_lost(room):
    whole = json.dumps(_tool("Read", file_path="late.py")).encode()
    room.add("tail01", [_user(), _tool("Read", file_path="early.py")], when=T0 - 5)
    room.append("tail01", raw=whole[:40])
    assert [e.get("status") for e in room.poll()] == [None, "reading early.py"]
    room.append("tail01", raw=whole[40:] + b"\n")
    assert room.poll(1) == [{"type": "agent_working", "agentId": "agent-tail01",
                             "status": "reading late.py"}]


def test_late_tool_result_after_a_stop_does_not_bring_the_agent_back(room):
    room.poll()
    room.add("stop22", [_user(), _tool("Bash", command="make")])
    room.poll(1)
    stopped = {"agentType": "code-reviewer", "description": "Review the diff", "stoppedByUser": True}
    room.set_meta("stop22", stopped)
    assert _types(room.poll(1)) == ["agent_completed"]
    room.append("stop22", _result("interrupted"))
    assert room.poll(5) == []                       # a late result is not the agent working
    room.append("stop22", _user("Carry on"), _tool("Read", file_path="again.py"))
    assert _types(room.poll(5)) == ["agent_spawned", "agent_working"]   # the model speaking is


def test_agent_whose_files_vanish_leaves(room):
    room.poll()
    room.add("gone01", [_user(), _tool("Bash", command="make")])
    room.poll(1)
    (room.agents / "agent-gone01.meta.json").unlink()
    (room.agents / "agent-gone01.jsonl").unlink()
    assert room.poll(1) == [{"type": "agent_completed", "agentId": "agent-gone01", "result": "gone"}]
    assert "gone01" not in room.watcher.agents


def test_file_names_that_are_not_agent_ids_are_ignored(room):
    room.poll()
    (room.agents / "agent-has space.meta.json").write_text("{}", encoding="utf-8")
    (room.agents / ("agent-" + "x" * 80 + ".meta.json")).write_text("{}", encoding="utf-8")
    assert room.poll(1) == []
    assert room.watcher.agents == {}


def test_an_over_long_number_does_not_stop_the_reader(room):
    room.poll()
    room.add("num001", [_user()])
    room.poll(1)
    room.append("num001", raw=b'{"type":"assistant","n":' + b"9" * 6000 + b"}\n"
                + json.dumps(_tool("Read", file_path="after.py")).encode() + b"\n")
    assert room.poll(1) == [{"type": "agent_working", "agentId": "agent-num001",
                             "status": "reading after.py"}]


def test_one_agent_that_cannot_be_read_does_not_stop_the_others(room, monkeypatch):
    room.poll()
    room.add("bad001", [_user()])
    room.add("good01", [_user()])
    room.poll(1)
    real = agent_watch.classify_line

    def explode_on_marker(record):
        if isinstance(record, dict) and record.get("poison"):
            raise RuntimeError("unexpected shape")
        return real(record)

    monkeypatch.setattr(agent_watch, "classify_line", explode_on_marker)
    room.append("bad001", {"type": "assistant", "poison": True})
    room.append("good01", _tool("Read", file_path="fine.py"))
    assert room.poll(1) == [{"type": "agent_working", "agentId": "agent-good01",
                             "status": "reading fine.py"}]
    assert room.watcher.errors == 1 and "bad001" in room.watcher.last_error
    room.append("bad001", _tool("Read", file_path="recovered.py"))
    assert room.poll(1) == [{"type": "agent_working", "agentId": "agent-bad001",
                             "status": "reading recovered.py"}]


# ── nothing private leaves the reader ───────────────────────────────────────

def test_no_prompt_result_or_path_text_reaches_an_event(room):
    marker = "ZEBRA-7731-PRIVATE"
    room.poll()
    room.add("priv01", [_user(f"Prompt with {marker}")],
             meta={"agentType": "researcher", "description": "d" * agent_watch.TASK_CHARS + marker,
                   "toolUseId": marker, "model": marker, "prompt": marker})
    events = room.poll(1)
    room.append(
        "priv01",
        _tool("Read", file_path=f"/home/u/{marker}/notes.md"),
        _result(f"file body {marker}"),
        _tool("Bash", command="echo " + "a" * agent_watch.COMMAND_CHARS + marker),
        _tool("WebSearch", query=marker),
        _tool("WebFetch", url=f"https://user:{marker}@example.com/{marker}?k={marker}#{marker}"),
        _tool("WebFetch", url=f"{marker} is not a url"),
        _tool("Grep", pattern="p" * agent_watch.PATTERN_CHARS + marker),
        _tool("Glob", pattern="g" * agent_watch.PATTERN_CHARS + marker),
        _tool("Skill", skill={"name": marker}),
        _tool("Read", file_path={"path": marker}),
        _tool("Agent", prompt=marker, description="x"),
        _tool("mcp__srv__tool", secret=marker),
        _thinking(),
        _text(f"Final answer {marker}"),
    )
    events += room.poll(1)
    events += room.poll(agent_watch.DONE_QUIET_S)
    assert "agent_completed" in _types(events)
    assert marker not in json.dumps(events)
    assert marker not in json.dumps(room.watcher.alive())


# ── which folders are watched ───────────────────────────────────────────────

def test_default_watch_dirs_reuses_ingest_discovery(monkeypatch):
    from conversation import conversation_ingest
    seen = {}

    def fake(scan_all=False, extra_dirs=None):
        seen.update(scan_all=scan_all, extra_dirs=extra_dirs)
        return ["/some/folder"]

    monkeypatch.setattr(conversation_ingest, "_discover_source_dirs", fake)
    assert agent_watch.default_watch_dirs(scan_all=True, extra_dirs=["x"]) == ["/some/folder"]
    assert seen == {"scan_all": True, "extra_dirs": ["x"]}


# ── multi-CLI watching: Antigravity CLI and Hermes Agent (SIMP-D1-332) ──────

def test_antigravity_subagent_lifecycle(tmp_path):
    brain = tmp_path / "agy-brain"
    sub_logs = brain / "agy-sub-1" / ".system_generated" / "logs"
    sub_logs.mkdir(parents=True)
    main_logs = brain / "agy-main-1" / ".system_generated" / "logs"
    main_logs.mkdir(parents=True)
    # Main session (USER_INPUT first, not a subagent SYSTEM_MESSAGE) is ignored
    (main_logs / "transcript.jsonl").write_text(
        json.dumps({"step_index": 0, "type": "USER_INPUT", "content": "hello"}) + "\n",
        encoding="utf-8",
    )
    clock = SimpleNamespace(now=T0)
    watcher = AgentWatcher([brain], clock=lambda: clock.now, rescan=0)
    assert watcher.poll() == []

    tpath = sub_logs / "transcript.jsonl"
    tpath.write_text(
        json.dumps({"step_index": 0, "type": "SYSTEM_MESSAGE",
                    "content": "[Subagent] sender=parent-12345678 role=code-reviewer"}) + "\n"
        + json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE",
                      "tool_calls": [{"name": "read_file", "args": {"Path": '"/repo/src/app.py"'}}]}) + "\n",
        encoding="utf-8",
    )
    os.utime(tpath, (clock.now, clock.now))
    clock.now += 1
    ev1 = watcher.poll()
    assert [e["type"] for e in ev1] == ["agent_spawned", "agent_working"]
    assert ev1[0]["agent"]["id"] == "antigravity-agy-sub-1"
    assert ev1[0]["agent"]["role"] == "code-reviewer"
    assert ev1[1]["status"] == "reading app.py"

    with open(tpath, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "content": "Done."}) + "\n")
    clock.now += 1
    os.utime(tpath, (clock.now, clock.now))
    watcher.poll()
    clock.now += agent_watch.DONE_QUIET_S
    ev2 = watcher.poll()
    assert [e["type"] for e in ev2] == ["agent_completed"]
    assert ev2[0]["agentId"] == "antigravity-agy-sub-1"


def test_antigravity_subagent_skips_leading_system_sdk_hooks(tmp_path):
    """SIMP-D4-016: SessionStart / PreInvocation SYSTEM_SDK injections precede the
    [Message] sender=<parent> dispatch in Antigravity 2.0 subagent transcripts."""
    brain = tmp_path / "agy-brain"
    sub_logs = brain / "agy-sub-2" / ".system_generated" / "logs"
    sub_logs.mkdir(parents=True)
    tpath = sub_logs / "transcript.jsonl"
    tpath.write_text(
        json.dumps({"step_index": 0, "source": "SYSTEM_SDK", "type": "SYSTEM_MESSAGE",
                    "content": "SessionStart digest with decoy sender=deadbeef-0000"}) + "\n"
        + json.dumps({"step_index": 1, "source": "SYSTEM_SDK", "type": "SYSTEM_MESSAGE",
                      "content": "<reading-step>...</reading-step>"}) + "\n"
        + json.dumps({"step_index": 2, "source": "SYSTEM", "type": "SYSTEM_MESSAGE",
                      "content": "[Message] sender=2feed153-9304-4b75-8160-05e3800d63c4 role=implementer-m"}) + "\n",
        encoding="utf-8",
    )
    role, task = agent_watch._read_antigravity_header(tpath)
    assert role == "implementer-m"
    assert "sender=2feed153-9304-4b75-8160-05e3800d63c4" in task



def test_hermes_state_db_subagent_lifecycle(tmp_path):
    import sqlite3
    db = tmp_path / "state.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE sessions (id TEXT, source TEXT, title TEXT, model_config TEXT, "
                "started_at REAL, ended_at REAL, end_reason TEXT, last_activity_at REAL)")
    con.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, "
                "content TEXT, tool_calls TEXT)")
    con.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
        "20261218_sub1", "subagent", "Build SIMP-D1-330",
        json.dumps({"_role": "implementer-m"}), T0, None, None, T0,
    ))
    con.execute("INSERT INTO messages VALUES (?, ?, ?, ?, ?)", (
        1, "20261218_sub1", "assistant", "",
        json.dumps([{"function": {"name": "terminal", "arguments": json.dumps({"command": "pytest -q"})}}]),
    ))
    con.commit()

    clock = SimpleNamespace(now=T0 + 1)
    watcher = AgentWatcher([], clock=lambda: clock.now, rescan=0, hermes_db=db)
    assert watcher.watch_count == 1
    ev1 = watcher.poll()
    assert [e["type"] for e in ev1] == ["agent_spawned", "agent_working"]
    assert ev1[0]["agent"]["id"] == "hermes-20261218_sub1"
    assert ev1[0]["agent"]["role"] == "implementer-m"
    assert ev1[1]["status"] == "running: pytest -q"

    con.execute("UPDATE sessions SET ended_at = ?, end_reason = 'agent_close' WHERE id = ?",
                (T0 + 5, "20261218_sub1"))
    con.commit()
    con.close()
    clock.now = T0 + 6
    ev2 = watcher.poll()
    assert [e["type"] for e in ev2] == ["agent_completed"]
    assert ev2[0]["agentId"] == "hermes-20261218_sub1"
    assert ev2[0]["result"] == "agent_close"


def test_describe_tool_use_multi_cli_tools():
    assert describe_tool_use("read_file", {"Path": "/a/b/foo.py"}) == "reading foo.py"
    assert describe_tool_use("run_command", {"CommandLine": "git status"}) == "running: git status"
    assert describe_tool_use("search_web", {"query": "x"}) == "searching the web"
    assert describe_tool_use("invoke_subagent", {"Role": "reviewer"}) == "starting a helper"
