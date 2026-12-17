"""The project hook relay under Hermes (SIMP-D1-248): hermes_bridge/project_relay_adapter.py
turns a Hermes hook payload into the neutral core call and answers in Hermes's terms.
session_start then prompt on a session's first pre_llm_call (resumed sessions too), blocks
on pre_tool_call, a continue on pre_verify, markers and after_tool contexts to the marker
queue, subagent_stop observed only, one deadline per invocation, inert without a setting.
Hermetic: the project relay fixture's temp projects.yaml, project folder and hooks.db."""
import contextlib
import io
import json
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import project_resolver as pr
from memory import hook_state
from project_relay import core, generated
from test_project_relay import answer, cmd, events, relay  # noqa: F401 (relay is a fixture)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "utils" / "agent_skills" / "hermes_bridge"))
import bridge  # noqa: E402
import project_relay_adapter as adapter  # noqa: E402

SLOW_BLOCK = "import json, time\ntime.sleep(1)\nprint(json.dumps({'block': True, 'reason': 'slow no'}))\n"
BIG = "import json\nprint(json.dumps({'context': 'y' * 20000}))\n"


@pytest.fixture
def hermes(relay, monkeypatch):  # noqa: F811
    """The relay fixture's project alpha switched on, with the bridge's hooks.db
    (the top-level hook_state) the same file as the core's."""
    monkeypatch.setattr(bridge.hook_state, "DB_PATH", hook_state.DB_PATH)
    monkeypatch.delenv("TERMINAL_CWD", raising=False)
    (relay.proj.parent / "proc").mkdir()
    monkeypatch.chdir(relay.proj.parent / "proc")   # the adapter's process folder: never the checkout
    for name, body in (("slow_block.py", SLOW_BLOCK), ("big.py", BIG)):
        (relay.proj / "hooks" / name).write_text(body, encoding="utf-8")

    def run(event, session="hs1", tool=None, args=None, cwd="", **extra):
        payload = {"hook_event_name": event, "tool_name": tool, "tool_input": args,
                   "session_id": session, "cwd": cwd, "profile": "default", "extra": extra}
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(payload).encode("utf-8"))))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            assert adapter.main() == 0
        out = buf.getvalue().strip()
        return json.loads(out) if out else None

    def queued(session="hs1"):
        return hook_state.get_state(bridge.MARKER_HOOK, session) or []

    relay.hrun, relay.queued = run, queued
    return relay


def ids(relay):  # noqa: F811
    return [r["id"] for r in relay.runs()]


# ── inert ─────────────────────────────────────────────────────────────────────

def test_no_setting_is_inert(hermes):
    hermes.manifest({"prompt": [cmd("p", answer(context="c"))],
                     "before_tool": [cmd("gate", answer(block=True, reason="no"))]})
    assert hermes.hrun("pre_llm_call", user_message="hello there", is_first_turn=True) is None
    assert hermes.hrun("pre_tool_call", tool="write_file", args={"path": "a.py"}) is None
    assert hermes.runs() == [] and hermes.queued() == []
    assert hook_state.get_state(adapter.RELAY_START_HOOK, "hs1") is None


def test_a_branch_mode_session_stays_inert_after_a_later_setting(hermes):
    hook_state.stamp_session_start("hs1", "2026-11-15 08:00:00")      # no project: branch mode
    pr.set_active_setting("alpha")
    hermes.manifest({"before_tool": [cmd("gate", answer(block=True, reason="no"))]})
    assert hermes.hrun("pre_tool_call", tool="terminal", args={"command": "ls"}) is None
    assert hermes.runs() == []


def test_an_event_it_does_not_serve_prints_nothing(hermes):
    pr.set_active_setting("alpha")
    hermes.manifest({"session_start": [cmd("s", answer(context="c"))]})
    assert hermes.hrun("on_session_start") is None
    assert hermes.runs() == []


INERT_PROBE = textwrap.dedent("""\
    import io, sys
    sys.path.insert(0, sys.argv[1])
    from project_relay import claude_code, fastcheck
    claude_code.CONFIG_JSON = sys.argv[2]
    fastcheck.HOOKS_DB = sys.argv[3]
    import project_relay_adapter as adapter
    sys.stdin = io.TextIOWrapper(io.BytesIO(
        b'{"hook_event_name":"pre_tool_call","tool_name":"read_file","tool_input":{},"session_id":"probe"}'))
    rc = adapter.main()
    heavy = [m for m in ("bridge", "project_resolver", "yaml", "_common", "project_relay.core", "hook_state",
                         "memory.hook_state", "subprocess") if m in sys.modules]
    sys.stdout.write("rc=%s heavy=%s" % (rc, ",".join(heavy)))
""")


@pytest.mark.parametrize("stamped", [False, True])
def test_inert_path_imports_nothing_heavy(tmp_path, stamped):
    """A fresh interpreter, as the hook runs: with no setting and no stamp, main()
    returns before the bridge, the resolver, PyYAML or the core load. The second
    case is the positive control: a stamp naming an unregistered project, so the
    full path loads and finds nothing to run (no setting is read: the stamp decides)."""
    import sqlite3
    db = tmp_path / "hooks.db"
    if stamped:
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE hook_session_state (session_id TEXT, hook TEXT, state TEXT)")
        conn.execute("INSERT INTO hook_session_state VALUES ('probe', 'session', '{\"project\": \"nobody\"}')")
        conn.commit()
        conn.close()
    env = {k: v for k, v in os.environ.items() if k != "SIMPLEX_PROJECT"}
    folder = Path(adapter.__file__).resolve().parent
    probe = INERT_PROBE.replace("sys.path.insert(0, sys.argv[1])",
                                f"sys.path.insert(0, sys.argv[1]); sys.path.insert(0, {str(folder)!r})")
    out = subprocess.run([sys.executable, "-c", probe, str(folder.parent), str(tmp_path / "config.json"), str(db)],
                         capture_output=True, text=True, env=env, timeout=60)
    assert out.stdout.startswith("rc=0 heavy="), out.stdout + out.stderr
    heavy = [m for m in out.stdout[len("rc=0 heavy="):].split(",") if m]
    if not stamped:
        assert heavy == [], out.stdout
    else:
        assert "bridge" in heavy and "project_resolver" in heavy, out.stdout


# ── pre_llm_call ──────────────────────────────────────────────────────────────

def test_first_turn_runs_session_start_then_prompt_and_later_turns_prompt_only(hermes):
    pr.set_active_setting("alpha")
    hermes.manifest({"session_start": [cmd("start", answer(context="from start", marker="[s]"))],
                     "prompt": [cmd("ask", answer(context="from prompt"))]})
    out = hermes.hrun("pre_llm_call", user_message="fix the login page", is_first_turn=True)
    assert out == {"context": "[s]\nfrom start\n\nfrom prompt"}
    assert ids(hermes) == ["start", "ask"]
    assert hermes.runs()[1]["input"]["prompt"] == "fix the login page"
    assert hermes.hrun("pre_llm_call", user_message="and the footer", is_first_turn=False) == \
        {"context": "from prompt"}
    assert ids(hermes) == ["start", "ask", "ask"]


def test_a_resumed_session_gets_session_start_once(hermes):
    """is_first_turn is false on a resumed session; the hooks.db record decides."""
    pr.set_active_setting("alpha")
    hermes.manifest({"session_start": [cmd("start", answer(context="s"))]})
    assert hermes.hrun("pre_llm_call", user_message="carry on please", is_first_turn=False) == {"context": "s"}
    assert hermes.hrun("pre_llm_call", user_message="carry on please", is_first_turn=False) is None
    assert ids(hermes) == ["start"]


def test_an_unreadable_record_runs_no_session_start(hermes, monkeypatch):
    pr.set_active_setting("alpha")
    hermes.manifest({"session_start": [cmd("start", answer(context="s"))],
                     "prompt": [cmd("ask", answer(context="p"))]})
    monkeypatch.setattr(bridge, "read_state", lambda hook, key: bridge.UNREADABLE)
    assert hermes.hrun("pre_llm_call", user_message="hello there", is_first_turn=True) == {"context": "p"}
    assert ids(hermes) == ["ask"]


def test_an_unknown_session_falls_back_to_is_first_turn(hermes):
    pr.set_active_setting("alpha")
    hermes.manifest({"session_start": [cmd("start")]})
    hermes.hrun("pre_llm_call", session="", user_message="hello there", is_first_turn=False)
    hermes.hrun("pre_llm_call", session="", user_message="hello there", is_first_turn=True)
    assert ids(hermes) == ["start"]


def test_read_state_tells_no_row_from_a_value(monkeypatch):
    monkeypatch.setattr(bridge.hook_state, "DB_PATH", hook_state.DB_PATH)
    assert bridge.read_state("nothing-here", "nobody") is None
    hook_state.set_state("some-hook", "k", {"a": 1})
    assert bridge.read_state("some-hook", "k") == {"a": 1}


def test_read_state_unreadable(monkeypatch):
    def broken():
        raise OSError("disk gone")
    monkeypatch.setattr(bridge.hook_state, "get_connection", broken)
    assert bridge.read_state("h", "k") is bridge.UNREADABLE


def test_an_over_long_context_is_cut_with_the_note(hermes):
    pr.set_active_setting("alpha")
    hermes.manifest({"prompt": [cmd("big", script="hooks/big.py")]})
    hook_state.set_state(adapter.RELAY_START_HOOK, "hs1", {"started_at": "x"})
    out = hermes.hrun("pre_llm_call", user_message="hello there")
    assert len(out["context"]) < bridge.SPILL_MAX_CHARS
    assert out["context"].endswith("\n" + adapter.CUT_NOTE)
    assert events("prompt/output", "cut")


# ── pre_tool_call ─────────────────────────────────────────────────────────────

def test_an_edit_and_a_shell_command_are_blocked(hermes):
    pr.set_active_setting("alpha")
    hermes.manifest({"before_tool": [cmd("edits", answer(block=True, reason="no edits"), tools=["edit"]),
                                     cmd("shell", answer(block=True, reason="no shell", marker="[sh]"),
                                         tools=["shell"])]})
    assert hermes.hrun("pre_tool_call", tool="write_file", args={"path": "src/a.py", "content": "x"}) == \
        {"action": "block", "message": "no edits"}
    assert hermes.hrun("pre_tool_call", tool="terminal", args={"command": "rm -f a"}) == \
        {"action": "block", "message": "no shell"}
    assert hermes.hrun("pre_tool_call", tool="read_file", args={"path": "a.py"}) is None
    tools = [r["input"]["tool"] for r in hermes.runs()]
    assert [(t["kind"], t["name"]) for t in tools] == [("edit", "write_file"), ("shell", "terminal")]
    assert tools[0]["input"] == {"path": "src/a.py", "content": "x",
                                 "file_path": str(hermes.proj.parent / "proc" / "src" / "a.py")}
    assert hermes.queued() == ["[sh]"]


# ── post_tool_call ────────────────────────────────────────────────────────────

def test_after_tool_context_and_marker_go_to_the_queue(hermes):
    pr.set_active_setting("alpha")
    hermes.manifest({"after_tool": [cmd("seen", answer(context="ctx", marker="[after]"))]})
    result = json.dumps({"output": "ok", "exit_code": 0})
    assert hermes.hrun("post_tool_call", tool="terminal", args={"command": "ls"}, result=result) is None
    assert hermes.queued() == ["[after]\nctx"]
    tool = hermes.runs()[0]["input"]["tool"]
    assert tool["output"] == {"output": "ok", "exit_code": 0}
    assert hermes.runs()[0]["input"]["event"] == "after_tool"


# ── pre_verify ────────────────────────────────────────────────────────────────

def test_a_stop_block_is_a_continue_and_attempt_1_is_the_repeat(hermes):
    """Hermes counts the nudges already given this turn: attempt 0 first, 1 after one continue."""
    pr.set_active_setting("alpha")
    hermes.manifest({"stop": [cmd("tests", answer(block=True, reason="run the tests"))]})
    assert hermes.hrun("pre_verify", attempt=0) == {"action": "continue", "message": "run the tests"}
    hermes.hrun("pre_verify", attempt=1)
    hermes.hrun("pre_verify", attempt=2)
    assert [r["input"]["repeat"] for r in hermes.runs()] == [False, True, True]


def test_attempt_without_an_earlier_block_is_no_repeat(hermes):
    pr.set_active_setting("alpha")
    hermes.manifest({"stop": [cmd("quiet")]})
    hermes.hrun("pre_verify", attempt=2)
    assert hermes.runs()[0]["input"]["repeat"] is False


# ── subagent_stop ─────────────────────────────────────────────────────────────

def test_subagent_stop_runs_and_never_blocks(hermes):
    pr.set_active_setting("alpha")
    hermes.manifest({"subagent_stop": [cmd("child", answer(block=True, reason="no", marker="[child]"))]})
    out = hermes.hrun("subagent_stop", session="parent1", child_session_id="kid", child_role="reviewer",
                      child_summary="done", child_status="completed", duration_ms=10)
    assert out is None
    run = hermes.runs()[0]["input"]
    assert run["subagent"] == {"type": "reviewer"} and run["session"] == "parent1"
    assert hermes.queued("parent1") == ["[child]\n[project-hook: alpha subagent_stop/child answered block (no), "
                                        "which Hermes ignores - let through]"]


def test_subagent_stop_with_no_role_has_no_type(hermes):
    pr.set_active_setting("alpha")
    hermes.manifest({"subagent_stop": [cmd("child")]})
    hermes.hrun("subagent_stop", session="parent1", child_role=None)
    assert hermes.runs()[0]["input"]["subagent"] == {"type": None}


# ── the deadline ──────────────────────────────────────────────────────────────

@pytest.fixture
def short(monkeypatch):
    monkeypatch.setattr(adapter, "RELAY_BUDGET_S", 3)
    monkeypatch.setattr(adapter, "RELAY_KILL_RESERVE_S", 0.5)
    monkeypatch.setattr(adapter, "RELAY_MIN_START_S", 0.5)


def test_a_command_past_the_deadline_is_stopped_and_the_next_not_started(hermes, short):
    pr.set_active_setting("alpha")
    hermes.manifest({"after_tool": [cmd("slow", script="hooks/sleep.py", timeout=10), cmd("later")]})
    t0 = time.monotonic()
    assert hermes.hrun("post_tool_call", tool="terminal", args={"command": "ls"}, result="{}") is None
    elapsed = time.monotonic() - t0
    assert elapsed < 3 + 1.5, elapsed           # under the budget, loose for -n auto
    assert ids(hermes) == []                     # sleep.py records nothing; later never started
    assert hermes.queued() == ["[project-hook: alpha after_tool project hooks cut at 3 s "
                               "(slow, later stopped or not run, let through) - run simplex doctor]"]
    assert core.run_command.__name__ == "run_command"     # the wrap is undone
    assert [e["check_name"] for e in events(outcome="failed")] == ["after_tool/slow", "after_tool/later"]


def test_a_before_tool_block_decided_in_time_stands(hermes, short):
    pr.set_active_setting("alpha")
    hermes.manifest({"before_tool": [cmd("slowno", script="hooks/slow_block.py", timeout=10), cmd("later")]})
    assert hermes.hrun("pre_tool_call", tool="patch", args={"path": "a.py"}) == \
        {"action": "block", "message": "slow no"}
    assert ids(hermes) == [] and hermes.queued() == []


def test_session_start_and_prompt_share_one_deadline(hermes, short):
    pr.set_active_setting("alpha")
    hermes.manifest({"session_start": [cmd("slow", script="hooks/sleep.py", timeout=10)],
                     "prompt": [cmd("ask", answer(context="p"))]})
    out = hermes.hrun("pre_llm_call", user_message="hello there", is_first_turn=True)
    assert out == {"context": "[project-hook: alpha session_start project hooks cut at 3 s (slow stopped or "
                              "not run, let through) - run simplex doctor]\n"
                              "[project-hook: alpha prompt project hooks cut at 3 s (ask stopped or not run, "
                              "let through) - run simplex doctor]"}
    assert ids(hermes) == []


def test_an_internal_error_is_degraded_and_undoes_the_wrap(hermes, monkeypatch):
    pr.set_active_setting("alpha")
    hermes.manifest({"prompt": [cmd("ask")]})
    original = core.run_command

    def boom(call):
        raise RuntimeError("bad")
    monkeypatch.setattr(core, "run_event", boom)
    hook_state.set_state(adapter.RELAY_START_HOOK, "hs1", {"started_at": "x"})
    assert hermes.hrun("pre_llm_call", user_message="hello there") == \
        {"context": "[project-hook degraded: RuntimeError - run simplex doctor]"}
    assert core.run_command is original
    assert hermes.hrun("pre_tool_call", tool="terminal", args={"command": "ls"}) is None
    assert hermes.queued() == ["[project-hook degraded: RuntimeError - run simplex doctor]"]
    assert events("before_tool/relay", "degraded")


# ── tool kinds ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("tool,kind", [("write_file", "edit"), ("patch", "edit"), ("terminal", "shell"),
                                       ("execute_code", "shell"), ("delegate_task", "agent"),
                                       ("mcp__srv__do_it", "mcp"), ("mcp__nosep", "other"),
                                       ("read_file", "other"), ("web_search", "other"), (None, "other")])
def test_tool_kind_of_hermes_tools(hermes, tool, kind):
    project = pr.load_projects()["alpha"]
    assert adapter.tool_of(project, tool, {}).kind == kind


def test_mcp_entries_match_hermes_renamed_and_clamped_names(hermes):
    pr.set_active_setting("alpha")
    long_server, long_tool = "plugin-" + "s" * 30, "t" * 40
    clamped = adapter.hermes_mcp_name(long_server, long_tool)
    assert len(clamped) == 64 and clamped != f"mcp__{long_server}__{long_tool}"
    hermes.manifest({"before_tool": [cmd("one", tools=["mcp:my-server/do_it"], timeout=5),
                                     cmd("long", tools=[f"mcp:{long_server}/{long_tool}"], timeout=5),
                                     cmd("glob", tools=["mcp:other-srv/*"], timeout=5)]})
    project = pr.load_projects()["alpha"]
    assert adapter.mcp_pair("mcp__my_server__do_it", project) == ("my-server", "do_it")
    assert adapter.mcp_pair(clamped, project) == (long_server, long_tool)
    assert adapter.mcp_pair("mcp__other_srv__anything", project) == ("other-srv", "anything")
    assert adapter.mcp_pair("mcp__plain__x", project) == ("plain", "x")
    for name in ("mcp__my_server__do_it", clamped, "mcp__other_srv__anything", "mcp__other_srv__x"):
        hermes.hrun("pre_tool_call", tool=name, args={})
    assert ids(hermes) == ["one", "long", "glob", "glob"]


def test_a_generated_edit_tool_counts_as_edit_by_its_hermes_name(hermes):
    generated.GENERATED_JSON.parent.mkdir(parents=True, exist_ok=True)
    generated.GENERATED_JSON.write_text(json.dumps(
        {"version": 1, "projects": {"alpha": {"edit_tools": ["mcp__Unity-MCP__apply_text_edits"]}}}),
        encoding="utf-8")
    project = pr.load_projects()["alpha"]
    assert adapter.tool_of(project, "mcp__Unity_MCP__apply_text_edits", {}).kind == "edit"
    assert adapter.tool_of(project, "mcp__Unity_MCP__read_console", {}).kind == "mcp"


def test_the_events_served():
    assert adapter.EVENTS == {"pre_llm_call": "prompt", "pre_tool_call": "before_tool",
                              "post_tool_call": "after_tool", "pre_verify": "stop",
                              "subagent_stop": "subagent_stop"}
    assert adapter.RELAY_BUDGET_S == 25


# ── fix round 1 (review.md) ───────────────────────────────────────────────────

def _state_db(rows):
    """Hermes's state.db in the test's HERMES_HOME (conftest): (id, parent_session_id, cwd) rows."""
    import sqlite3
    home = Path(os.environ["HERMES_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home / "state.db")
    con.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT, parent_session_id TEXT, cwd TEXT)")
    con.executemany("INSERT INTO sessions (id, source, parent_session_id, cwd) VALUES (?, 'cli', ?, ?)", rows)
    con.commit()
    con.close()


def _paths(relay):  # noqa: F811
    return [r["input"]["tool"]["input"].get("file_path") for r in relay.runs()]


def test_edit_paths_reach_commands_absolute(hermes, tmp_path, monkeypatch):
    """F1: ~ expanded, a relative path joined to workdir, else the recorded folder, else the payload cwd,
    else this process's folder (bridge.command_cwds' order). Windows reads the home folder from
    USERPROFILE and joins ~/... with mixed separators: the paths are compared normalised."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    pr.set_active_setting("alpha")
    hermes.manifest({"before_tool": [cmd("edits", tools=["edit"])]})
    work, rec, pay = tmp_path / "work", tmp_path / "rec", tmp_path / "pay"
    hermes.hrun("pre_tool_call", tool="write_file", args={"path": "~/proj/a.py"})
    hermes.hrun("pre_tool_call", tool="write_file", args={"path": "src/b.py", "workdir": str(work)})
    hook_state.set_state(bridge.CWD_HOOK, "hs1", {"cwd": str(rec)})
    hermes.hrun("pre_tool_call", tool="patch", args={"path": "src/c.py"})
    hermes.hrun("pre_tool_call", session="hs2", tool="patch", args={"path": "src/d.py"}, cwd=str(pay))
    hermes.hrun("pre_tool_call", tool="write_file", args={"path": "~nosuchuser_x9/e.py"})
    hermes.hrun("pre_tool_call", session="hs3", tool="write_file", args={"path": "f.py"})
    expected = [str(tmp_path / "home" / "proj" / "a.py"), str(work / "src" / "b.py"), str(rec / "src" / "c.py"),
                str(pay / "src" / "d.py"), os.path.expanduser("~nosuchuser_x9/e.py"),   # POSIX: as given
                str(tmp_path / "proc" / "f.py")]
    assert [os.path.normpath(p) for p in _paths(hermes)] == [os.path.normpath(p) for p in expected]
    assert hermes.runs()[0]["input"]["tool"]["input"]["path"] == "~/proj/a.py"     # Hermes's own key kept


def test_a_parents_recorded_folder_comes_before_the_payload_cwd(hermes, tmp_path):
    """A subagent starts in its parent's folder (bridge.command_cwds' order)."""
    hook_state.set_state(bridge.CWD_HOOK, "hs1", {"cwd": str(tmp_path / "parent")})
    data = {"tool_name": "patch", "tool_input": {"path": "x.py"}, "session_id": "kid1",
            "cwd": str(tmp_path / "pay")}
    _state_db([("kid1", "hs1", None), ("hs1", None, None)])
    tools = adapter.tools_of(pr.load_projects()["alpha"], data)
    assert [t.input["file_path"] for t in tools] == [str(tmp_path / "parent" / "x.py")]


V4A = """*** Begin Patch
*** Update File: src/a.py
@@
-x
+y
*** Add File: src/b.py
+new
*** Delete File: src/c.py
*** Move File: src/d.py -> src/e.py
*** End Patch"""


def test_a_v4a_patch_is_one_edit_per_file_and_any_block_blocks(hermes, tmp_path):
    """F2: before_tool runs for each file in the headers and blocks if any blocks; after_tool runs for each."""
    pr.set_active_setting("alpha")
    gate = textwrap.dedent("""\
        import json, os, sys
        data = json.loads(sys.stdin.read())
        path = data["tool"]["input"].get("file_path") or ""
        with open(os.path.join(os.environ["SIMPLEX_PROJECT_PATH"], "runs.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"id": "gate", "input": data}) + "\\n")
        if path.endswith("e.py"):
            print(json.dumps({"block": True, "reason": "not " + os.path.basename(path)}))
    """)
    (hermes.proj / "hooks" / "gate.py").write_text(gate, encoding="utf-8")
    hermes.manifest({"before_tool": [cmd("gate", script="hooks/gate.py", tools=["edit"])],
                     "after_tool": [cmd("seen", tools=["edit"])]})
    work = tmp_path / "w"
    args = {"mode": "patch", "patch": V4A, "workdir": str(work)}
    assert hermes.hrun("pre_tool_call", tool="patch", args=args) == {"action": "block", "message": "not e.py"}
    want = [str(work / "src" / n) for n in ("a.py", "b.py", "c.py", "d.py", "e.py")]
    assert _paths(hermes) == want
    hermes.hrun("post_tool_call", tool="patch", args=args, result="{}")
    assert _paths(hermes)[5:] == want


def test_execute_code_and_delegate_task_inputs_take_claude_keys(hermes):
    """F2 sweep: execute_code's code is the shell command; a delegate goal is the agent description and prompt."""
    pr.set_active_setting("alpha")
    hermes.manifest({"before_tool": [cmd("shell", tools=["shell"]), cmd("agent", tools=["agent"])]})
    hermes.hrun("pre_tool_call", tool="execute_code", args={"code": "print(1)"})
    hermes.hrun("pre_tool_call", tool="delegate_task", args={"goal": "review the diff"})
    hermes.hrun("pre_tool_call", tool="delegate_task", args={"tasks": [{"goal": "one"}, {"goal": "two"}]})
    tools = [r["input"]["tool"]["input"] for r in hermes.runs()]
    assert tools[0]["command"] == "print(1)" and tools[0]["code"] == "print(1)"
    assert (tools[1]["description"], tools[1]["prompt"]) == ("review the diff", "review the diff")
    assert [(t["description"], t["prompt"]) for t in tools[2:]] == [("one", "one"), ("two", "two")]


def test_a_child_session_runs_no_session_start_or_prompt(hermes):
    """F3, SIMP-D1-257: Claude Code fires SessionStart and UserPromptSubmit for the main session
    only; a delegated child is told by its platform, and its tool hooks run its parent's project."""
    hook_state.set_hermes_project("hs1", "alpha", "use")
    hook_state.set_hermes_follow("kid1", "hs1")                        # the bridge's first record
    _state_db([("hs1", None, None), ("kid1", "hs1", None)])
    hermes.manifest({"session_start": [cmd("start", answer(context="s"))],
                     "prompt": [cmd("ask", answer(context="p"))],
                     "before_tool": [cmd("gate", answer(block=True, reason="no"))]})
    assert hermes.hrun("pre_llm_call", session="kid1", user_message="the delegated task",
                       is_first_turn=True, platform="subagent") is None
    assert hermes.runs() == []
    assert hermes.hrun("pre_tool_call", session="kid1", tool="terminal", args={"command": "ls"}) == \
        {"action": "block", "message": "no"}


def test_a_child_of_a_session_with_no_project_stays_inert(hermes):
    """F3: a child follows its parent's project; a parent with none leaves it inert, whatever the setting."""
    hook_state.set_hermes_project("hs1", "", "start")
    hook_state.set_hermes_follow("kid1", "hs1")
    pr.set_active_setting("alpha")                                    # set later, elsewhere
    _state_db([("hs1", None, None), ("kid1", "hs1", None)])
    hermes.manifest({"before_tool": [cmd("gate", answer(block=True, reason="no"))]})
    assert hermes.hrun("pre_tool_call", session="kid1", tool="terminal", args={"command": "ls"}) is None
    assert hermes.runs() == []


def test_a_subagent_stop_block_is_dropped_and_every_command_runs(hermes):
    """F4: Hermes ignores a subagent_stop answer, so a block never ends the chain; it is queued."""
    pr.set_active_setting("alpha")
    hermes.manifest({"subagent_stop": [cmd("gate", answer(block=True, reason="not done")), cmd("log")]})
    assert hermes.hrun("subagent_stop", session="parent1", child_role="reviewer") is None
    assert ids(hermes) == ["gate", "log"]
    assert hermes.queued("parent1") == ["[project-hook: alpha subagent_stop/gate answered block (not done), "
                                        "which Hermes ignores - let through]"]


def test_the_digest_adapter_reads_its_record_through_the_bridge():
    """F5: one reader of a hooks.db record, bridge.read_state."""
    import session_digest_adapter
    assert not hasattr(session_digest_adapter, "_record")
    assert session_digest_adapter.read_state is bridge.read_state


# ── fix round 2 (recheck-1.md) ────────────────────────────────────────────────

def test_delegate_tasks_sent_as_a_json_string_are_parsed_as_hermes_does(hermes):
    """Hermes parses a JSON-array string `tasks` itself (delegate_tool_tasks._recover_tasks_from_json_string)."""
    pr.set_active_setting("alpha")
    hermes.manifest({"before_tool": [cmd("agent", tools=["agent"])]})
    hermes.hrun("pre_tool_call", tool="delegate_task",
                args={"tasks": json.dumps([{"goal": "first job"}, {"goal": "second job"}])})
    hermes.hrun("pre_tool_call", tool="delegate_task", args={"tasks": "[{goal: not json"})
    tools = [r["input"]["tool"]["input"] for r in hermes.runs()]
    assert [(t.get("description"), t.get("prompt")) for t in tools[:2]] == \
        [("first job", "first job"), ("second job", "second job")]
    assert len(tools) == 3 and tools[2]["prompt"] == "[{goal: not json"


def test_the_state_db_cwd_comes_before_the_payload_cwd(hermes, tmp_path, monkeypatch):
    """The base folder follows bridge.command_cwds: workdir, records, TERMINAL_CWD, state.db cwds, payload cwd."""
    pr.set_active_setting("alpha")
    hermes.manifest({"before_tool": [cmd("edits", tools=["edit"])]})
    _state_db([("hs1", None, str(tmp_path / "sdb"))])
    hermes.hrun("pre_tool_call", tool="patch", args={"path": "x.py"}, cwd=str(tmp_path / "pay"))
    assert _paths(hermes) == [str(tmp_path / "sdb" / "x.py")]


def test_a_generated_mcp_edit_tool_keeps_its_input_as_given(hermes):
    """As under Claude Code (claude_code.tool_of passes an MCP edit's input through): no file_path added."""
    generated.GENERATED_JSON.parent.mkdir(parents=True, exist_ok=True)
    generated.GENERATED_JSON.write_text(json.dumps(
        {"version": 1, "projects": {"alpha": {"edit_tools": ["mcp__Unity__apply_text_edits"]}}}), encoding="utf-8")
    data = {"tool_name": "mcp__Unity__apply_text_edits", "tool_input": {"path": "a.cs"}, "session_id": "hs1"}
    tools = adapter.tools_of(pr.load_projects()["alpha"], data)
    assert [(t.kind, t.input) for t in tools] == [("edit", {"path": "a.cs"})]


# ── SIMP-D1-260 piece 3: a child is told by its platform (SIMP-D1-257, finding F1) ─

def test_a_compacted_user_session_still_runs_session_start_and_prompt(hermes):
    """F1: a compaction, /branch or reset gives the user's session a new id whose state.db
    row names the old one as parent; it is not a subagent (platform is not "subagent")."""
    hook_state.set_hermes_project("hs1", "alpha", "use")
    hook_state.set_hermes_project("hs1-compacted", "alpha", "inherit")   # the bridge's first record
    _state_db([("hs1-compacted", "hs1", None), ("hs1", None, None)])
    hermes.manifest({"session_start": [cmd("start", answer(context="s"))],
                     "prompt": [cmd("ask", answer(context="p"))]})
    out = hermes.hrun("pre_llm_call", session="hs1-compacted", user_message="carry on with the login fix",
                      is_first_turn=False, platform="tui")
    assert out == {"context": "s\n\np"}
    assert ids(hermes) == ["start", "ask"]


def test_a_childs_tool_hooks_move_with_its_parents_switch(hermes):
    """SIMP-D1-260: the follow row is read live, so a switch in the parent moves the child too."""
    hook_state.set_hermes_project("hs1", "", "start")
    hook_state.set_hermes_follow("kid1", "hs1")
    hermes.manifest({"before_tool": [cmd("gate", answer(block=True, reason="no"))]})
    assert hermes.hrun("pre_tool_call", session="kid1", tool="terminal", args={"command": "ls"}) is None
    hook_state.set_hermes_project("hs1", "alpha", "use")               # simplex project use alpha in the parent
    assert hermes.hrun("pre_tool_call", session="kid1", tool="terminal", args={"command": "ls"}) == \
        {"action": "block", "message": "no"}


# ── SIMP-D1-308: session_start runs again after switching project mid-session ─

def test_switching_projects_mid_session_runs_new_projects_session_start_once(hermes, tmp_path):
    """SIMP-D1-308: Project A -> Project B runs B's session_start hooks once before prompt,
    and does not re-run them on subsequent turns for Project B."""
    import yaml
    proj_b = tmp_path / "proj_beta"
    (proj_b / "hooks").mkdir(parents=True)
    (proj_b / "hooks" / "record.py").write_text(
        (hermes.proj / "hooks" / "record.py").read_text(encoding="utf-8"), encoding="utf-8")
    (proj_b / "simplex.yaml").write_text(yaml.safe_dump({
        "version": 1,
        "hooks": {
            "session_start": [cmd("b_start", answer(context="from beta start"))],
            "prompt": [cmd("b_prompt", answer(context="from beta prompt"))],
        },
    }, sort_keys=False), encoding="utf-8")
    pr._PROJECTS_YAML.write_text(
        pr._PROJECTS_YAML.read_text(encoding="utf-8")
        + f"  beta:\n    path: {proj_b.as_posix()}\n    ticket_prefix: BETA\n    branch: beta-branch\n",
        encoding="utf-8")
    pr._projects_cache = None

    hermes.manifest({"session_start": [cmd("a_start", answer(context="from alpha start"))],
                     "prompt": [cmd("a_prompt", answer(context="from alpha prompt"))]})
    hook_state.set_hermes_project("hs1", "alpha", "use")

    assert hermes.hrun("pre_llm_call", user_message="hello alpha", is_first_turn=True) == \
        {"context": "from alpha start\n\nfrom alpha prompt"}
    assert hermes.hrun("pre_llm_call", user_message="again alpha", is_first_turn=False) == \
        {"context": "from alpha prompt"}
    assert ids(hermes) == ["a_start", "a_prompt", "a_prompt"]

    hook_state.set_hermes_project("hs1", "beta", "use")
    assert hermes.hrun("pre_llm_call", user_message="hello beta", is_first_turn=False) == \
        {"context": "from beta start\n\nfrom beta prompt"}
    assert hermes.hrun("pre_llm_call", user_message="again beta", is_first_turn=False) == \
        {"context": "from beta prompt"}
    b_runs = [json.loads(line)["id"] for line in (proj_b / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert b_runs == ["b_start", "b_prompt", "b_prompt"]


def test_legacy_relay_start_record_without_project_still_suppresses_session_start(hermes):
    """SIMP-D1-308: a legacy RELAY_START_HOOK row lacking 'project' keeps suppressing session_start."""
    hook_state.set_hermes_project("hs1", "alpha", "use")
    hook_state.set_state(adapter.RELAY_START_HOOK, "hs1", {"started_at": "x"})
    hermes.manifest({"session_start": [cmd("start", answer(context="s"))],
                     "prompt": [cmd("ask", answer(context="p"))]})
    assert hermes.hrun("pre_llm_call", user_message="hello there", is_first_turn=False) == {"context": "p"}
    assert ids(hermes) == ["ask"]

