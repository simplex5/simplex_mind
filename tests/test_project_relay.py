"""The project hook relay (SIMP-D2-177, project layer spec 3, 4 and 5): the neutral
core, the Claude Code translator and the registration. Inert in branch mode and
without a manifest; in setting mode it runs the manifest's commands in order, the
first block ending the chain, fails open with a marker, refuses a bad manifest
whole, tracks `repeat` per command and keeps every printed string within the
hook-text budget. Hermetic: temp projects.yaml, project folder, state folder,
generation record and hooks.db."""
import io
import json
import os
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import _common
import project_resolver as pr
from memory import hook_state
from project_relay import claude_code, core, fastcheck, generated

ROOT = Path(__file__).resolve().parents[1]

# Records what it received, then answers with argv[2] when given. Standard
# library only: it runs under `-S`.
RECORD = textwrap.dedent("""\
    import json, os, sys
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    env = {k: v for k, v in os.environ.items() if k.startswith("SIMPLEX_")}
    with open(os.path.join(os.environ["SIMPLEX_PROJECT_PATH"], "runs.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"id": sys.argv[1], "input": data, "env": env,
                            "no_site": sys.flags.no_site, "cwd": os.getcwd()}) + "\\n")
    if len(sys.argv) > 2:
        sys.stdout.write(sys.argv[2])
""")
SLEEP = "import time\ntime.sleep(10)\n"
EXIT3 = "import sys\nsys.exit(3)\n"
BAD_JSON = "print('this is not json')\n"
BIG = "import json\nprint(json.dumps({'context': 'x' * 20000 + '\\U0001F600' * 10}))\n"


@pytest.fixture
def relay(tmp_path, monkeypatch):
    """One registered project, alpha, whose brain branch is the current one (so
    branch mode would pick it), a temp brain folder for the state folders and
    the generation record."""
    proj = tmp_path / "proj_alpha"
    (proj / "hooks").mkdir(parents=True)
    for name, body in (("record.py", RECORD), ("sleep.py", SLEEP), ("exit3.py", EXIT3),
                       ("bad_json.py", BAD_JSON), ("big.py", BIG)):
        (proj / "hooks" / name).write_text(body, encoding="utf-8")
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {proj.as_posix()}
            ticket_prefix: ALPH
            branch: alpha-branch
    """), encoding="utf-8")
    monkeypatch.setattr(pr, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(pr, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(pr, "_projects_cache", None)
    monkeypatch.setattr(pr, "_machine_cache", ...)
    monkeypatch.setattr(pr, "_branch_cache", "alpha-branch")
    # core.STATE_ROOT, generated.GENERATED_JSON, claude_code.CONFIG_JSON and
    # fastcheck.HOOKS_DB are redirected for every test by conftest._isolate_live_dbs.

    def manifest(hooks, **top):
        doc = {"version": 1, "hooks": hooks, **top}
        (proj / "simplex.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")

    def runs():
        path = proj / "runs.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def run(event, session="s1", **fields):
        payload = {"session_id": session, "hook_event_name": event,
                   "transcript_path": "/tmp/t.jsonl", "cwd": str(tmp_path), **fields}
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(payload).encode())))
        out = io.StringIO()
        monkeypatch.setattr(sys, "stdout", out)
        assert claude_code.main() == 0
        text = out.getvalue().strip()
        return json.loads(text) if text else None

    return SimpleNamespace(proj=proj, manifest=manifest, runs=runs, run=run)


def cmd(cid, *args, script="hooks/record.py", timeout=10, **extra):
    return {"id": cid, "script": script, "args": [cid, *args], "timeout": timeout, **extra}


def answer(**fields):
    return json.dumps(fields)


def events(check=None, outcome=None):
    conn = hook_state.get_connection()
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT check_name, outcome, reason, duration_ms FROM hook_events WHERE hook = 'project_relay'")]
    finally:
        conn.close()
    return [r for r in rows if (check is None or r["check_name"] == check)
            and (outcome is None or r["outcome"] == outcome)]


# ── inert ─────────────────────────────────────────────────────────────────────

def test_branch_mode_runs_nothing_even_with_a_manifest(relay):
    relay.manifest({"session_start": [cmd("hello", answer(marker="[m]"))],
                    "before_tool": [cmd("gate", answer(block=True, reason="no"))]})
    assert pr.active_source() == "branch"
    assert relay.run("SessionStart") is None
    assert relay.run("PreToolUse", tool_name="Edit", tool_input={}) is None
    assert relay.runs() == []
    assert events() == []
    assert not core.STATE_ROOT.exists()


def test_no_project_at_all_is_inert(relay):
    pr._branch_cache = "develop"
    relay.manifest({"session_start": [cmd("hello", answer(marker="[m]"))]})
    assert relay.run("SessionStart") is None
    assert relay.runs() == []


def test_setting_mode_without_a_manifest_prints_nothing(relay):
    pr.set_active_setting("alpha")
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00", project="alpha")
    for event in claude_code.EVENTS:
        assert relay.run(event, tool_name="Edit", tool_input={}) is None
    assert events() == []


def test_session_start_context_and_marker(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"session_start": [cmd("hello", answer(context="x", marker="[m]"))]})
    assert relay.run("SessionStart") == {
        "systemMessage": "[m]",
        "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "x"}}


def test_session_stamp_alone_activates_the_relay(relay):
    """The stamp is the resolver's first step: no setting, no env, the stamp says alpha."""
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00", project="alpha")
    relay.manifest({"prompt": [cmd("hello", answer(context="c"))]})
    out = relay.run("UserPromptSubmit", prompt="hi")
    assert out["hookSpecificOutput"] == {"hookEventName": "UserPromptSubmit", "additionalContext": "c"}
    assert relay.run("UserPromptSubmit", session="other-session", prompt="hi") is None   # branch mode there


def test_markers_and_contexts_are_joined(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"after_tool": [cmd("one", answer(marker="[a]", context="c1")),
                                   cmd("two", answer(marker="[b]", context="c2"))]})
    assert relay.run("PostToolUse", tool_name="Read", tool_input={}, tool_response={}) == {
        "systemMessage": "[a] [b]",
        "hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "c1\n\nc2"}}


# ── tool kinds ────────────────────────────────────────────────────────────────

def test_edit_command_blocks_an_edit_and_skips_bash(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"before_tool": [cmd("gate", answer(block=True, reason="not now"), tools=["edit"])]})
    assert relay.run("PreToolUse", tool_name="Edit", tool_input={"file_path": "a.py"}) == {
        "hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                               "permissionDecisionReason": "not now"}}
    assert relay.run("PreToolUse", tool_name="Bash", tool_input={"command": "ls"}) is None
    assert [r["input"]["tool"]["name"] for r in relay.runs()] == ["Edit"]


def test_mcp_server_glob_matches_its_tools_only(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"before_tool": [cmd("unity", tools=["mcp:UnityMCP/*"]),
                                    cmd("one", tools=["mcp:Other/do_it"])]})
    relay.run("PreToolUse", tool_name="mcp__UnityMCP__manage_scene", tool_input={})
    relay.run("PreToolUse", tool_name="mcp__Other__something_else", tool_input={})
    relay.run("PreToolUse", tool_name="mcp__Other__do_it", tool_input={})
    got = [(r["id"], r["input"]["tool"]["name"], r["input"]["tool"]["kind"]) for r in relay.runs()]
    assert got == [("unity", "mcp__UnityMCP__manage_scene", "mcp"), ("one", "mcp__Other__do_it", "mcp")]


def test_generated_edit_tool_counts_as_edit(relay):
    pr.set_active_setting("alpha")
    generated.GENERATED_JSON.parent.mkdir(parents=True, exist_ok=True)
    generated.GENERATED_JSON.write_text(json.dumps(
        {"version": 1, "projects": {"alpha": {"edit_tools": ["mcp__UnityMCP__apply_text_edits"]}}}),
        encoding="utf-8")
    relay.manifest({"after_tool": [cmd("edits", tools=["edit"]), cmd("unity", tools=["mcp:UnityMCP/*"])]})
    relay.run("PostToolUse", tool_name="mcp__UnityMCP__apply_text_edits", tool_input={}, tool_response={})
    relay.run("PostToolUse", tool_name="mcp__UnityMCP__read_console", tool_input={}, tool_response={})
    got = [(r["id"], r["input"]["tool"]["name"], r["input"]["tool"]["kind"]) for r in relay.runs()]
    assert got == [("edits", "mcp__UnityMCP__apply_text_edits", "edit"),
                   ("unity", "mcp__UnityMCP__apply_text_edits", "edit"),
                   ("unity", "mcp__UnityMCP__read_console", "mcp")]


@pytest.mark.parametrize("tool,kind", [("Write", "edit"), ("MultiEdit", "edit"), ("NotebookEdit", "edit"),
                                       ("PowerShell", "shell"), ("Monitor", "shell"), ("Agent", "agent"),
                                       ("Read", "other")])
def test_tool_kind_of_claude_code_tools(relay, tool, kind):
    assert claude_code.tool_of("alpha", tool, {}).kind == kind


# ── order, chain, answers ─────────────────────────────────────────────────────

def test_first_block_ends_the_chain(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"stop": [cmd("first", answer(block=True, reason="fix it", marker="[first]")),
                             cmd("second", answer(marker="[second]"))]})
    assert relay.run("Stop", stop_hook_active=False) == {
        "systemMessage": "[first]", "decision": "block", "reason": "fix it"}
    assert [r["id"] for r in relay.runs()] == ["first"]
    assert [r["outcome"] for r in events("stop/first")] == ["blocked"]


def test_subagent_stop_block_uses_decision_block(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"subagent_stop": [cmd("gate", answer(block=True, reason="again"))]})
    assert relay.run("SubagentStop", agent_type="implementer") == {"decision": "block", "reason": "again"}
    assert relay.runs()[0]["input"]["subagent"] == {"type": "implementer"}


def test_field_not_allowed_on_the_event_is_ignored_and_noted(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"prompt": [cmd("p", answer(block=True, reason="r", marker="[p]"))],
                    "stop": [cmd("s", answer(context="nope"))]})
    assert relay.run("UserPromptSubmit", prompt="hi") == {"systemMessage": "[p]"}
    assert relay.run("Stop") is None
    noted = {r["check_name"]: r["reason"] for r in events(outcome="ignored-field")}
    assert noted == {"prompt/p": "not allowed on prompt: block, reason",
                     "stop/s": "not allowed on stop: context"}


@pytest.mark.parametrize("script,what", [("hooks/exit3.py", "exited 3"),
                                         ("hooks/bad_json.py", "answered unreadable JSON"),
                                         ("hooks/sleep.py", "timed out after 1 s")])
def test_failure_is_allow_with_a_marker(relay, script, what):
    pr.set_active_setting("alpha")
    relay.manifest({"stop": [{"id": "gate", "script": script, "timeout": 1}, cmd("after")]})
    out = relay.run("Stop")
    assert out == {"systemMessage": f"[project-hook: alpha stop/gate {what} - run simplex doctor]"}
    assert [r["id"] for r in relay.runs()] == ["after"]      # a failure does not end the chain
    (row,) = events("stop/gate")
    assert row["outcome"] == "failed" and what in row["reason"] and sys.executable in row["reason"]


def test_before_tool_failure_never_blocks(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"before_tool": [{"id": "gate", "script": "hooks/exit3.py", "timeout": 5}]})
    out = relay.run("PreToolUse", tool_name="Edit", tool_input={})
    assert out == {"systemMessage": "[project-hook: alpha before_tool/gate exited 3 - run simplex doctor]"}


# ── manifest errors ───────────────────────────────────────────────────────────

MANIFEST_ERRORS = {
    "outside-script": ({"stop": [cmd("ok"), cmd("bad", script="../outside.py")]}, {},
                       "stop/bad: script ../outside.py is outside the project folder"),
    "unknown-version": ({"stop": [cmd("ok")]}, {"version": 2}, "unknown version 2"),
    "duplicate-id": ({"stop": [cmd("ok")], "prompt": [cmd("ok")]}, {}, "duplicate id ok"),
    "missing-timeout": ({"stop": [cmd("ok"), {"id": "bad", "script": "hooks/record.py"}]}, {},
                        "stop/bad: timeout is required"),
    "program-not-listed": ({"stop": [cmd("ok"), {"id": "bad", "run": "program", "program": "uv", "timeout": 5}]},
                           {"programs": ["node"]}, "stop/bad: program uv is not listed in programs:"),
    "tools-on-stop": ({"stop": [cmd("ok", tools=["edit"])]}, {},
                      "stop/ok: tools is allowed on before_tool and after_tool only"),
    "cmd-program-on-windows": ({"stop": [cmd("ok"), {"id": "bad", "run": "program", "program": "tool.cmd",
                                                     "timeout": 5}]},
                               {"programs": ["tool.cmd"]}, "stop/bad: program tool.cmd is not an .exe"),
    "unknown-event": ({"on_save": [cmd("ok")]}, {}, "unknown hook event 'on_save'"),
    "bad-tool-kind": ({"before_tool": [cmd("ok", tools=["edits"])]}, {},
                      "before_tool/ok: tools must list edit, shell, agent, any or mcp:<server>/<tool>"),
}


@pytest.mark.parametrize("case", sorted(MANIFEST_ERRORS))
def test_manifest_error_runs_nothing_marks_once_logs_each_time(relay, monkeypatch, case):
    hooks, top, reason = MANIFEST_ERRORS[case]
    monkeypatch.setattr(core, "_WINDOWS", True)       # the .exe rule, on every platform
    pr.set_active_setting("alpha")
    relay.manifest(hooks, **top)
    marker = f"[project-hook: alpha manifest error: {reason} - run simplex doctor]"
    assert relay.run("Stop") == {"systemMessage": marker}
    assert relay.run("Stop") is None
    assert relay.run("UserPromptSubmit", prompt="hi") is None
    assert relay.run("Stop", session="s2") == {"systemMessage": marker}     # once per session
    assert relay.runs() == []
    rows = events(outcome="manifest-error")
    assert len(rows) == 4 and all(reason in r["reason"] for r in rows)


def test_named_manifest_missing_or_outside_is_an_error(relay, tmp_path):
    pr.set_active_setting("alpha")
    project = dict(pr.get_project("alpha"))
    with pytest.raises(core.ManifestError, match="manifest tools/simplex.yaml not found"):
        core.load_manifest({**project, "manifest": "tools/simplex.yaml"})
    (tmp_path / "elsewhere.yaml").write_text("version: 1\n", encoding="utf-8")
    with pytest.raises(core.ManifestError, match="outside the project folder"):
        core.load_manifest({**project, "manifest": "../elsewhere.yaml"})
    assert core.load_manifest(project) is None          # the default file missing: no extras


def test_python_checked_as_written(relay):
    root = relay.proj
    hooks = {"stop": [cmd("p", run="project-python")]}
    with pytest.raises(core.ManifestError, match="needs python:"):
        core.validate({"version": 1, "hooks": hooks}, root)
    with pytest.raises(core.ManifestError, match="outside the project folder"):
        core.validate({"version": 1, "python": "../venv/bin/python", "hooks": hooks}, root)
    with pytest.raises(core.ManifestError, match="no pyvenv.cfg"):
        core.validate({"version": 1, "python": ".venv/bin/python", "hooks": hooks}, root)
    (root / ".venv").mkdir()
    (root / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    manifest = core.validate({"version": 1, "python": ".venv/bin/python", "hooks": hooks}, root)
    assert manifest.python == root / ".venv" / "bin" / "python"


@pytest.mark.parametrize("event", core.EVENTS)
def test_event_timeouts_add_up_to_at_most_the_limit(relay, event):
    """Spec 5.3: one event's commands run one after another; their timeouts
    together stay within the registered ceiling minus 5 s."""
    limit = core.EVENT_TIMEOUT_LIMITS[event]
    assert core.validate({"version": 1, "hooks": {event: [cmd("one", timeout=limit)]}}, relay.proj)
    with pytest.raises(core.ManifestError) as e:
        core.validate({"version": 1, "hooks": {event: [cmd("one", timeout=limit + 1)]}}, relay.proj)
    assert str(e.value) == (f"hooks.{event}: timeouts add up to {limit + 1} s (one {limit + 1}); "
                            f"the limit for {event} is {limit} s (Claude Code's {limit + 5} s minus 5)")


def test_two_commands_that_fit_alone_fail_together(relay):
    hooks = {"stop": [cmd("unity-compile", timeout=170), cmd("lint", timeout=10)]}
    for one in hooks["stop"]:
        core.validate({"version": 1, "hooks": {"stop": [one]}}, relay.proj)
    with pytest.raises(core.ManifestError) as e:
        core.validate({"version": 1, "hooks": hooks}, relay.proj)
    assert str(e.value) == ("hooks.stop: timeouts add up to 180 s (unity-compile 170, lint 10); "
                            "the limit for stop is 175 s (Claude Code's 180 s minus 5)")
    two = {"before_tool": [cmd("a", timeout=12.5), cmd("b", timeout=12.5)]}
    assert [c.id for c in core.validate({"version": 1, "hooks": two}, relay.proj).hooks["before_tool"]] == ["a", "b"]


def test_a_sum_just_over_the_limit_never_prints_as_the_limit(relay):
    hooks = {"stop": [cmd("a", timeout=170), cmd("b", timeout=5.0000001)]}
    with pytest.raises(core.ManifestError) as e:
        core.validate({"version": 1, "hooks": hooks}, relay.proj)
    assert str(e.value) == ("hooks.stop: timeouts add up to 175.0000001 s (a 170, b 5.0000001); "
                            "the limit for stop is 175 s (Claude Code's 180 s minus 5)")


def test_over_the_limit_relay_runs_nothing(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"session_start": [cmd("hello", answer(marker="[m]"))],
                    "stop": [cmd("slow", timeout=176)]})
    reason = ("hooks.stop: timeouts add up to 176 s (slow 176); "
              "the limit for stop is 175 s (Claude Code's 180 s minus 5)")
    assert relay.run("SessionStart") == {"systemMessage":
                                         f"[project-hook: alpha manifest error: {reason} - run simplex doctor]"}
    assert relay.runs() == []


def test_a_unity_shaped_manifest_passes(relay):
    """The shape plan step C11 built: a compile check on both stops, a short one at session start."""
    hooks = {"session_start": [cmd("pipeline", timeout=5)], "stop": [cmd("compile-stop", timeout=170)],
             "subagent_stop": [cmd("compile-subagent", timeout=170)]}
    manifest = core.validate({"version": 1, "hooks": hooks}, relay.proj)
    assert {e: [c.timeout for c in cs] for e, cs in manifest.hooks.items()} == {
        "session_start": [5.0], "stop": [170.0], "subagent_stop": [170.0]}


def test_other_top_level_keys_are_accepted_unchecked(relay):
    data = {"version": 1, "roles": ["x.md"], "mcp_servers": {"s": {"url": "http://h"}}, "anything": 3}
    assert core.validate(data, relay.proj).hooks == {}


# ── repeat ────────────────────────────────────────────────────────────────────

def test_repeat_only_for_the_command_that_blocked_last_time(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"stop": [cmd("watch"), cmd("gate", answer(block=True, reason="r"))]})
    relay.run("Stop", stop_hook_active=False)
    relay.run("Stop", stop_hook_active=True)
    relay.run("Stop", stop_hook_active=False)
    repeats = [(r["id"], r["input"]["repeat"]) for r in relay.runs()]
    assert repeats == [("watch", False), ("gate", False),
                       ("watch", False), ("gate", True),
                       ("watch", False), ("gate", False)]


def test_repeat_false_when_nothing_blocked_before(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"stop": [cmd("gate", answer(block=True, reason="r"))],
                    "subagent_stop": [cmd("sub")]})
    relay.run("SubagentStop", stop_hook_active=True)
    relay.run("Stop", stop_hook_active=True)
    relay.run("Stop", session="s2", stop_hook_active=False)
    relay.run("Stop", session="s3", stop_hook_active=True)
    assert [r["input"]["repeat"] for r in relay.runs()] == [False, False, False, False]


# ── what a command receives ───────────────────────────────────────────────────

EXPECTED_KEYS = {
    "SessionStart": set(),
    "UserPromptSubmit": {"prompt"},
    "PreToolUse": {"tool"},
    "PostToolUse": {"tool"},
    "Stop": set(),
    "SubagentStop": {"subagent"},
}


@pytest.mark.parametrize("event", sorted(EXPECTED_KEYS))
def test_input_and_environment(relay, event):
    pr.set_active_setting("alpha")
    neutral = claude_code.EVENTS[event]
    relay.manifest({neutral: [cmd("rec")]})
    relay.run(event, session="sess-1", prompt="hello", tool_name="Bash",
              tool_input={"command": "ls"}, tool_response={"stdout": "x"}, agent_type="scribe",
              stop_hook_active=False)
    (rec,) = relay.runs()
    data = rec["input"]
    assert set(data) == {"contract", "event", "session", "project", "repeat"} | EXPECTED_KEYS[event]
    assert data["contract"] == 1 and data["event"] == neutral and data["session"] == "sess-1"
    assert data["project"] == {"name": "alpha", "path": str(relay.proj)} and data["repeat"] is False
    if "tool" in data:
        want = {"kind", "name", "input"} | ({"output"} if neutral == "after_tool" else set())
        assert set(data["tool"]) == want and data["tool"]["kind"] == "shell"
        assert data["tool"]["input"] == {"command": "ls"}
    if neutral == "after_tool":
        assert data["tool"]["output"] == {"stdout": "x"}
    if neutral == "prompt":
        assert data["prompt"] == "hello"
    assert "transcript_path" not in json.dumps(data) and "cwd" not in json.dumps(data)
    state_dir = core.STATE_ROOT / "alpha" / "sess-1"
    assert rec["env"] == {"SIMPLEX_CONTRACT": "1", "SIMPLEX_EVENT": neutral, "SIMPLEX_PROJECT": "alpha",
                          "SIMPLEX_PROJECT_PATH": str(relay.proj), "SIMPLEX_SESSION": "sess-1",
                          "SIMPLEX_STATE_DIR": str(state_dir)}
    assert state_dir.is_dir()
    assert Path(rec["cwd"]).resolve() == relay.proj.resolve()


def test_brain_python_runs_with_no_site(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"stop": [cmd("rec")]})
    relay.run("Stop")
    assert relay.runs()[0]["no_site"] == 1
    (row,) = events("stop/rec")
    assert row["outcome"] == "ok" and sys.executable in row["reason"] and row["duration_ms"] is not None


def test_program_resolves_on_the_hook_path_and_is_logged(relay, monkeypatch):
    pr.set_active_setting("alpha")
    monkeypatch.setenv("PATH", os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""))
    name = Path(sys.executable).name
    relay.manifest({"stop": [{"id": "prog", "run": "program", "program": name,
                              "args": ["-S", "hooks/record.py", "prog"], "timeout": 10}]},
                   programs=[name])
    relay.run("Stop")
    assert [r["id"] for r in relay.runs()] == ["prog"]
    (row,) = events("stop/prog")
    assert row["outcome"] == "ok"
    assert os.path.normcase(os.path.dirname(sys.executable)) in os.path.normcase(row["reason"])


SPAWN = textwrap.dedent("""    import subprocess, sys, time
    subprocess.Popen([sys.executable, "-S", "-c",
                      "import sys, time; open(sys.argv[1], 'w').close(); time.sleep(3); open(sys.argv[2], 'w').close()",
                      sys.argv[1], sys.argv[2]])
    time.sleep(30)
""")


def test_timeout_kills_what_the_command_started(relay, tmp_path):
    """Spec 5.3: the relay kills a command at its own timeout, children included
    (`uv run ... python` is two processes), and returns close to that timeout."""
    import time
    (relay.proj / "hooks" / "spawn.py").write_text(SPAWN, encoding="utf-8")
    started, survived = tmp_path / "child-started", tmp_path / "child-survived"
    cmd_ = core.Command(id="spawn", event="stop", run="brain-python", timeout=1.5,
                        script=relay.proj / "hooks" / "spawn.py", args=[str(started), str(survived)])
    manifest = core.Manifest(root=relay.proj, hooks={"stop": [cmd_]})
    t0 = time.time()
    outcome, data, failure, _ = core.run_command(cmd_, manifest, {}, dict(os.environ))
    elapsed = time.time() - t0
    assert (outcome, data, failure) == ("failed", None, "timed out after 1.5 s")
    assert elapsed < 1.5 + 2.0, elapsed
    assert started.exists()                      # the child really ran
    time.sleep(max(0.0, 4.5 - (time.time() - t0)))
    assert not survived.exists()                 # and was killed with its parent


# ── output budget ─────────────────────────────────────────────────────────────

def test_over_budget_context_is_cut_with_the_note(relay):
    pr.set_active_setting("alpha")
    relay.manifest({"session_start": [{"id": "big", "script": "hooks/big.py", "timeout": 10}]})
    ctx = relay.run("SessionStart")["hookSpecificOutput"]["additionalContext"]
    assert _common.hook_text_len(ctx) <= _common.HOOK_TEXT_BUDGET
    assert ctx.endswith(claude_code.CUT_NOTE) and ctx.startswith("x" * 9000)
    (row,) = events("session_start/output", "cut")
    assert row["reason"].startswith("additionalContext 20020 units")


def test_cut_never_splits_a_surrogate_pair():
    room = _common.HOOK_TEXT_BUDGET - _common.hook_text_len(claude_code.CUT_NOTE)
    text = "a" * (room - 1) + "\U0001F600" * 100      # the cut falls inside the first emoji
    out = claude_code.fit(text, "reason", "s1", "stop")
    assert out == "a" * (room - 1) + claude_code.CUT_NOTE


def test_hook_text_helpers_moved_to_common():
    from memory import session_digest
    assert session_digest.hook_text_len is _common.hook_text_len
    assert session_digest.HOOK_TEXT_BUDGET == _common.HOOK_TEXT_BUDGET == 9_500


# ── fail open ─────────────────────────────────────────────────────────────────

def test_internal_error_is_degraded_marker_and_exit_zero(relay, monkeypatch):
    pr.set_active_setting("alpha")

    def boom(call):
        raise RuntimeError("broken")
    monkeypatch.setattr(core, "run_event", boom)
    assert relay.run("Stop") == {"systemMessage": "[project-hook degraded: RuntimeError - run simplex doctor]"}
    (row,) = events("stop/relay", "degraded")
    assert "broken" in row["reason"]


@pytest.mark.parametrize("raw", [b"{not json", b"[1, 2]", b'{"hook_event_name": "Unknown"}'])
def test_unusable_input_prints_nothing(relay, monkeypatch, raw):
    pr.set_active_setting("alpha")
    relay.manifest({"stop": [cmd("rec")]})
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(raw)))
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    assert claude_code.main() == 0 and out.getvalue() == ""


def test_error_after_the_fast_check_is_logged_and_marked(relay, monkeypatch):
    """Brief item 10: once setting mode is possible, a failure resolving the
    project is logged and marked, never silent."""
    pr.set_active_setting("alpha")

    def boom(session_id, event=None, source=""):
        raise OSError("projects.yaml unreadable")
    monkeypatch.setattr(claude_code, "setting_project", boom)
    assert relay.run("UserPromptSubmit", prompt="hi") == {
        "systemMessage": "[project-hook degraded: OSError - run simplex doctor]"}
    (row,) = events("prompt/relay", "degraded")
    assert "projects.yaml unreadable" in row["reason"]


# ── a branch-mode session stays branch mode (whole-review I1) ────────────────

def test_branch_mode_session_ignores_a_setting_written_later(relay):
    """Spec 4.4 item 1: a session stamped without a project (it started in branch
    mode) does not start running a project's commands when `simplex project use`
    writes the setting mid-session, on any event."""
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00")          # branch mode: no project
    relay.manifest({"stop": [cmd("gate", answer(block=True, reason="cad says no"))],
                    "before_tool": [cmd("pre", answer(block=True, reason="no"))]})
    pr.set_active_setting("alpha")                                         # the switch, elsewhere
    assert pr.active_source() == "setting"                                 # the resolver's C6 fallback
    assert claude_code.setting_possible("s1") is False                     # the fast check: inert
    assert relay.run("Stop", session="s1", stop_hook_active=False) is None
    assert relay.run("PreToolUse", session="s1", tool_name="Edit", tool_input={}) is None
    assert relay.runs() == []
    assert events() == []


def test_branch_mode_session_full_path_also_refuses_the_setting(relay, monkeypatch):
    """The same with the fast check out of the way (a hooks.db the fast read
    could not open): the full path sees the stamp and stays inert."""
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00")
    relay.manifest({"stop": [cmd("gate", answer(block=True, reason="no"))]})
    pr.set_active_setting("alpha")
    monkeypatch.setattr(claude_code, "setting_possible", lambda session_id: True)
    assert relay.run("Stop", session="s1") is None
    assert relay.runs() == []


def test_no_stamp_uses_the_setting_and_says_so(relay):
    """A hook before SessionStart (no stamp at all): the live setting is used and
    hooks.db records the fallback."""
    pr.set_active_setting("alpha")
    relay.manifest({"stop": [cmd("gate", answer(marker="[ran]"))]})
    assert relay.run("Stop", session="fresh") == {"systemMessage": "[ran]"}
    assert [r["id"] for r in relay.runs()] == ["gate"]
    (row,) = events("stop/relay", "no-stamp")
    assert row["reason"] == "no session stamp: using setting project alpha"


def test_no_stamp_uses_simplex_project_and_says_so(relay, monkeypatch):
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    relay.manifest({"stop": [cmd("gate", answer(marker="[ran]"))]})
    assert relay.run("Stop", session="fresh") == {"systemMessage": "[ran]"}
    (row,) = events("stop/relay", "no-stamp")
    assert row["reason"] == "no session stamp: using env project alpha"


def test_stamped_project_wins_and_logs_no_fallback(relay):
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00", project="alpha")
    relay.manifest({"stop": [cmd("gate", answer(marker="[ran]"))]})
    assert relay.run("Stop", session="s1") == {"systemMessage": "[ran]"}
    assert events(outcome="no-stamp") == []


# ── the stamp lands while the relay runs (whole-rereview N1) ─────────────────

@pytest.mark.parametrize("mode", ["setting", "record"])
@pytest.mark.parametrize("after_read", [0, 1, 2, 3, 4, 5, None])
def test_session_start_runs_wherever_the_stamp_lands(relay, monkeypatch, after_read, mode):
    """The digest's SessionStart writes the stamp beside the relay's SessionStart.
    Wherever the write lands among the relay's reads of the stamp (before the
    first, after any later one, or not before the relay ends), a setting-mode
    session runs its session_start command once, never silently drops it.
    Every stamp read counts, through fastcheck or hook_state. In `record` mode
    (SIMP-D2-211) the setting was cleared elsewhere and this tab's record holds
    a switch to alpha that waits for the /clear: the digest (its own functions)
    stamps alpha and then rewrites the record, and the relay's record reads
    count too, so the relay reads the record before and after that rewrite."""
    from memory import session_digest
    if mode == "setting":
        pr.set_active_setting("alpha")
        source = "startup"
    else:
        monkeypatch.setenv("CLAUDE_PID", "111")
        assert hook_state.set_process_current("111", "", keep_pending=False)
        assert hook_state.set_process_pending("111", "alpha")
        source = "clear"
    monkeypatch.setattr(session_digest, "_resolver", pr)
    monkeypatch.setattr(session_digest, "_session_source", source)
    relay.manifest({"session_start": [cmd("hello", answer(marker="[m]"))]})
    reads, writing, landed = [], [], []
    real_stamp_state, real_get_state = fastcheck.stamp_state, hook_state.get_state
    real_row = fastcheck._process_row

    def digest_stamps():            # what session_digest writes, through its own functions
        writing.append(True)
        project, _ = session_digest._choose_project(hook_state, "s1")
        hook_state.stamp_session_start("s1", "2026-10-20 08:00:00", project=project)
        session_digest._record_process("s1")
        writing.clear()
        landed.append(True)

    def counted(value):
        if not writing:
            reads.append(value)
            if len(reads) == after_read:
                digest_stamps()
        return value

    def get_state(hook, session_id, default=None):
        value = real_get_state(hook, session_id, default)
        return counted(value) if hook == hook_state.SESSION_HOOK else value
    monkeypatch.setattr(fastcheck, "stamp_state", lambda session_id: counted(real_stamp_state(session_id)))
    monkeypatch.setattr(fastcheck, "_process_row", lambda pid: counted(real_row(pid)))
    monkeypatch.setattr(hook_state, "get_state", get_state)
    if after_read == 0:
        digest_stamps()
    assert relay.run("SessionStart", source=source) == {"systemMessage": "[m]"}
    assert [r["id"] for r in relay.runs()] == ["hello"]
    assert events(outcome="degraded") == []
    if landed:                      # the digest ran during the relay, or before it
        assert real_stamp_state("s1") == "alpha"
        if mode == "record":
            assert hook_state.read_process_record("111") == ("ok", {"current": "alpha"})
    assert bool(landed) == (after_read is not None and after_read <= len(reads))
    if mode == "record" and after_read is None:
        assert reads[:4] == [None, '{"current": "", "pending": "alpha"}', None,
                             '{"current": "", "pending": "alpha"}']   # stamp, record, stamp, record


def test_session_start_without_a_stamp_reads_what_the_digest_stamps(relay, monkeypatch):
    """No stamp yet on SessionStart: the relay decides as the digest is about to
    stamp, from the setting alone. SIMPLEX_PROJECT without a setting is a
    branch-mode session (the digest stamps no project), so session_start stays
    inert, before the stamp lands and after. A later event with no stamp at all
    still falls back to SIMPLEX_PROJECT (spec 4.4 item 1)."""
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    relay.manifest({"session_start": [cmd("hello", answer(marker="[m]"))],
                    "stop": [cmd("gate", answer(marker="[ran]"))]})
    assert relay.run("SessionStart", session="s1") is None
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00", project=pr.get_active_setting())
    assert relay.run("SessionStart", session="s1") is None
    assert relay.run("Stop", session="s1") is None
    assert relay.runs() == []
    assert relay.run("Stop", session="unstamped") == {"systemMessage": "[ran]"}


def test_session_start_without_a_stamp_reads_the_tabs_record_after_clear(relay, monkeypatch):
    """SIMP-D2-211: a tab on alpha whose setting was cleared elsewhere keeps
    alpha after /clear: the fast check counts the record as "could name a
    project", the relay runs alpha's session_start once and says why; a
    startup in the same tab takes the (empty) setting and stays inert."""
    monkeypatch.setenv("CLAUDE_PID", "111")
    assert hook_state.set_process_current("111", "alpha", keep_pending=False)
    relay.manifest({"session_start": [cmd("hello", answer(marker="[m]"))]})
    assert claude_code.setting_possible("c1") is True
    assert relay.run("SessionStart", session="c1", source="clear") == {"systemMessage": "[m]"}
    assert [r["id"] for r in relay.runs()] == ["hello"]
    (row,) = events("session_start/relay", "no-stamp")
    assert row["reason"] == "no session stamp: using inherited project alpha"
    assert relay.run("SessionStart", session="c2", source="startup") is None
    assert [r["id"] for r in relay.runs()] == ["hello"]


def test_a_record_naming_no_project_is_inert_whatever_the_setting(relay, monkeypatch):
    monkeypatch.setenv("CLAUDE_PID", "111")
    assert hook_state.set_process_current("111", "", keep_pending=False)
    pr.set_active_setting("alpha")
    relay.manifest({"session_start": [cmd("hello", answer(marker="[m]"))]})
    assert relay.run("SessionStart", session="n1", source="clear") is None
    assert relay.runs() == [] and events(outcome="no-stamp") == []


def test_setting_possible_reads_the_process_record_last(relay, monkeypatch):
    assert claude_code.setting_possible("p1") is False
    monkeypatch.setenv("CLAUDE_PID", "111")
    assert claude_code.setting_possible("p1") is False             # no record
    for text, possible in (("{}", False), ('{"current": ""}', False),
                           ('{"current": "", "pending": ""}', False), ('{"current": "alpha"}', True),
                           ('{"pending": ""}', False), ('{"pending": "alpha"}', True),
                           ("{not json", True), ('{"current": 7}', True)):
        conn = hook_state.get_connection()
        conn.execute("INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) "
                     "VALUES ('pid-111', 'process', ?)", (text,))
        conn.commit()
        conn.close()
        assert claude_code.setting_possible("p1") is possible, text
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "another")             # a foreign shell: not its record
    assert claude_code.setting_possible("p1") is False
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "p1")
    assert claude_code.setting_possible("p1") is True
    hook_state.stamp_session_start("p1", "2026-10-20 08:00:00")         # the stamp still decides first
    assert claude_code.setting_possible("p1") is False


def test_digest_and_relay_choose_the_same_project(relay, monkeypatch, tmp_path):
    """One table over source x process key x record x setting: the project the
    digest stamps (its own functions) equals the one the relay's session_start
    picks with no stamp yet, whether the relay reads the record before the
    digest rewrites it or after."""
    from memory import session_digest
    beta = tmp_path / "proj_beta"
    beta.mkdir()
    with open(pr._PROJECTS_YAML, "a", encoding="utf-8") as f:
        f.write(f"  beta:\n    path: {beta.as_posix()}\n    ticket_prefix: BETA\n")
    pr._projects_cache = None
    monkeypatch.setattr(session_digest, "_resolver", pr)
    monkeypatch.setattr(core, "log", lambda *a, **k: None)
    records = [None, "{}", '{"current": "alpha"}', '{"current": ""}', '{"current": "alpha", "pending": ""}',
               '{"current": "", "pending": "beta"}', '{"pending": "gone"}', '{"current": "gone"}',
               '{"current": "beta", "pending": "alpha"}', "{not json"]
    real_stamp_state, n, seen = fastcheck.stamp_state, 0, set()

    def name(cfg):
        return cfg["name"] if cfg else None
    for source in ("startup", "resume", "clear", "compact", "unknown"):
        for pid in (None, "111"):
            for record in records:
                for setting in (None, "alpha", "beta", "nope"):
                    n += 1
                    sid, key = f"t{n}", str(1000 + n)
                    if pid:
                        monkeypatch.setenv("CLAUDE_PID", key)
                    else:
                        monkeypatch.delenv("CLAUDE_PID", raising=False)
                    if record is not None:
                        conn = hook_state.get_connection()
                        conn.execute("INSERT INTO hook_session_state (session_id, hook, state) "
                                     "VALUES (?, 'process', ?)", (f"pid-{key}", record))
                        conn.commit()
                        conn.close()
                    pr.set_active_setting(setting)
                    case = (source, pid, record, setting)
                    before = claude_code.setting_project(sid, "session_start", source)
                    monkeypatch.setattr(session_digest, "_session_source", source)
                    project, why = session_digest._choose_project(hook_state, sid)
                    hook_state.stamp_session_start(sid, "2026-10-20 08:00:00", project=project)
                    session_digest._record_process(sid)
                    stamped = hook_state.get_state(hook_state.SESSION_HOOK, sid).get("project")
                    monkeypatch.setattr(fastcheck, "stamp_state", lambda session_id: None)   # read before it landed
                    after = claude_code.setting_project(sid, "session_start", source)
                    monkeypatch.setattr(fastcheck, "stamp_state", real_stamp_state)
                    landed = claude_code.setting_project(sid, "session_start", source)
                    assert name(before) == name(after) == name(landed) == stamped, case
                    seen.add(why)
    assert n == 5 * 2 * len(records) * 4
    assert seen == {"setting", "no-process-key", "record-unreadable", "no-record", "pending", "inherited",
                    "unregistered"}


def test_unreadable_hooks_db_is_degraded_not_the_live_setting(relay, monkeypatch, tmp_path):
    """Whole-rereview N1 sibling: a hooks.db that cannot be read is not "no stamp".
    The relay shows the degraded marker and runs nothing, so a branch-mode
    session never runs the live setting's project because its stamp was unreadable."""
    pr.set_active_setting("alpha")
    relay.manifest({"stop": [cmd("gate", answer(block=True, reason="no"))]})
    bad = tmp_path / "not-a-db.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(bad))
    monkeypatch.setattr(hook_state, "DB_PATH", bad)
    assert relay.run("Stop", session="s1") == {
        "systemMessage": "[project-hook degraded: DatabaseError - run simplex doctor]"}
    assert relay.runs() == []


def test_stamp_naming_an_unregistered_project_is_inert(relay):
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00", project="gone")
    pr.set_active_setting("alpha")
    relay.manifest({"stop": [cmd("gate", answer(marker="[ran]"))]})
    assert relay.run("Stop", session="s1") is None
    assert relay.runs() == []


def test_stamp_state_tells_no_stamp_from_branch_mode(relay):
    assert fastcheck.stamp_state("s1") is None                 # no hooks.db
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00")
    hook_state.stamp_session_start("s2", "2026-10-20 08:00:00", project="alpha")
    assert (fastcheck.stamp_state("s1"), fastcheck.stamp_state("s2"), fastcheck.stamp_state("s3"))         == ("", "alpha", None)
    assert (fastcheck.stamped_project("s1"), fastcheck.stamped_project("s2")) == (None, "alpha")


# ── the fast inert check ──────────────────────────────────────────────────────

def test_setting_possible_reads_env_setting_and_stamp(relay, monkeypatch):
    assert claude_code.setting_possible("s1") is False             # no hooks.db yet
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00")     # branch mode: no project in it
    assert claude_code.setting_possible("s1") is False
    hook_state.stamp_session_start("s2", "2026-10-20 08:00:00", project="alpha")
    assert claude_code.setting_possible("s2") is True
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    assert claude_code.setting_possible("s3") is True              # no stamp: the env counts
    assert claude_code.setting_possible("s1") is False             # a branch-mode stamp beats it (I1)
    monkeypatch.delenv("SIMPLEX_PROJECT")
    pr.set_active_setting("alpha")
    assert claude_code.setting_possible("s3") is True              # no stamp: the setting counts
    assert claude_code.setting_possible("s1") is False             # a branch-mode stamp beats it (I1)


def test_config_json_not_utf8_still_runs_a_stamped_session(relay):
    """N1: a config.json that is not UTF-8 never escapes main() and never turns a
    stamped setting-mode session inert: the fast check reads bytes, and the
    resolver (which counts the unreadable file as no setting) answers from the stamp."""
    pr._CONFIG_JSON.parent.mkdir(parents=True, exist_ok=True)
    pr._CONFIG_JSON.write_bytes(b'{"onboarding_complete": true, "note": "' + bytes([0xFF, 0xFE]) + b'"}')
    hook_state.stamp_session_start("s1", "2026-10-20 08:00:00", project="alpha")
    relay.manifest({"prompt": [cmd("hello", answer(context="c"))]})
    assert claude_code.setting_possible("s1") is True
    out = relay.run("UserPromptSubmit", prompt="hi")
    assert out == {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "c"}}
    assert [r["id"] for r in relay.runs()] == ["hello"]


def test_unreadable_config_json_counts_as_possible(relay, monkeypatch, tmp_path):
    folder = tmp_path / "config-is-a-folder"
    folder.mkdir()
    monkeypatch.setattr(claude_code, "CONFIG_JSON", str(folder))
    assert claude_code.setting_possible("s1") is True


def test_broken_fast_check_falls_through_to_the_full_path(relay, monkeypatch):
    pr.set_active_setting("alpha")
    relay.manifest({"prompt": [cmd("hello", answer(context="c"))]})

    def boom(session_id):
        raise UnicodeDecodeError("utf-8", bytes([0xFF]), 0, 1, "invalid start byte")
    monkeypatch.setattr(claude_code, "setting_possible", boom)
    assert relay.run("UserPromptSubmit", prompt="hi")["hookSpecificOutput"]["additionalContext"] == "c"


def test_unreadable_hooks_db_counts_as_possible(relay, monkeypatch, tmp_path):
    bad = tmp_path / "not-a-db.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(bad))
    assert claude_code.setting_possible("s1") is True


@pytest.mark.parametrize("raw,want", [
    ('{"session_id":"abc-123","hook_event_name":"Stop"}', "abc-123"),
    (' { "session_id" : "x.y" }', "x_y"),
    ('{"hook_event_name":"Stop","session_id":"abc"}', None),             # not the first key
    ('{"tool_input":{"session_id":"evil"},"session_id":"abc"}', None),   # nested key never read
    ('{"session_id":"a\\"b"}', None),                                  # an escape: json decides
    ('{"session_id":null}', None),
    ('[1]', None),
])
def test_leading_session_id(raw, want):
    assert claude_code.leading_session_id(raw) == want


def test_stamp_key_matches_hook_state():
    assert fastcheck.STAMP_HOOK == hook_state.SESSION_HOOK


def test_fastcheck_reads_the_hooks_db_hook_state_writes():
    """Unpatched, the fast stamp read opens hook_state's own file (the suite
    redirects both HOOKS_DB and hook_state.DB_PATH, so compare the roots they are
    built from), and the relay's config.json is the resolver's."""
    assert Path(fastcheck._REPO_ROOT) / "database" / "hooks.db" == hook_state._REPO_ROOT / "database" / "hooks.db"
    assert Path(claude_code._DATABASE) / "config.json" == Path(pr.__file__).resolve().parents[3] / "database" / "config.json"


def test_suite_isolates_the_relay_paths(tmp_path):
    """F14: every test, not only the relay fixture's, sees temp relay paths."""
    assert Path(fastcheck.HOOKS_DB) == hook_state.DB_PATH
    assert Path(claude_code.CONFIG_JSON) == pr._CONFIG_JSON
    for path in (Path(fastcheck.HOOKS_DB), generated.GENERATED_JSON, Path(claude_code.CONFIG_JSON),
                 core.STATE_ROOT):
        assert path.is_relative_to(tmp_path), path


def test_the_stamp_hook_state_writes_is_the_one_the_relay_reads(relay):
    """SIMP-D2-177 review I2: the fast stamp read is tied to the writer, not to a
    hand-built table: a stamp written by hook_state.stamp_session_start is found
    by fastcheck and by the relay."""
    hook_state.stamp_session_start("tie-1", "2026-10-20 08:00:00", project="alpha")
    hook_state.stamp_session_start("tie-2", "2026-10-20 08:00:00")
    assert fastcheck.stamped_project("tie-1") == "alpha"
    assert fastcheck.stamped_project("tie-2") is None
    assert claude_code.setting_possible("tie-1") is True
    assert claude_code.setting_possible("tie-2") is False


INERT_PROBE = textwrap.dedent("""    import io, sys
    sys.path.insert(0, sys.argv[1])
    from project_relay import claude_code, fastcheck
    claude_code.CONFIG_JSON = sys.argv[2]
    fastcheck.HOOKS_DB = sys.argv[3]
    sys.stdin = io.TextIOWrapper(io.BytesIO(
        b'{"session_id":"probe","hook_event_name":"PreToolUse","tool_name":"Read","tool_input":{}}'))
    rc = claude_code.main()
    heavy = [m for m in ("project_resolver", "yaml", "_common", "project_relay.core", "hook_state",
                         "memory.hook_state") if m in sys.modules]
    sys.stdout.write("rc=%s heavy=%s" % (rc, ",".join(heavy)))
""")


@pytest.mark.parametrize("env_project,stamp_row,resolver", [(None, True, False), ("nobody", True, False),
                                                           ("nobody", False, True)])
def test_inert_path_never_imports_the_resolver(tmp_path, env_project, stamp_row, resolver):
    """A fresh interpreter, as the hook runs: with a stamp without a project
    (branch mode), main() returns before the resolver, PyYAML, _common or the
    core load, with or without SIMPLEX_PROJECT (I1). The last case is the
    positive control: no stamp and SIMPLEX_PROJECT set, so the resolver is
    imported (the name is unregistered, so the relay still does nothing)."""
    import sqlite3
    import subprocess
    db = tmp_path / "hooks.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE hook_session_state (session_id TEXT, hook TEXT, state TEXT)")
    if stamp_row:
        conn.execute("INSERT INTO hook_session_state VALUES ('probe', 'session', '{\"session_start\": \"x\"}')")
    conn.commit()
    conn.close()
    env = {k: v for k, v in os.environ.items() if k != "SIMPLEX_PROJECT"}
    if env_project:
        env["SIMPLEX_PROJECT"] = env_project
    out = subprocess.run([sys.executable, "-c", INERT_PROBE, str(ROOT / "src" / "utils" / "agent_skills"),
                          str(tmp_path / "config.json"), str(db)],
                         capture_output=True, text=True, env=env, timeout=60)
    assert out.stdout.startswith("rc=0 heavy="), out.stdout + out.stderr
    heavy = [m for m in out.stdout[len("rc=0 heavy="):].split(",") if m]
    if not resolver:
        assert heavy == [], out.stdout             # nothing heavy loaded on the inert path
    else:
        assert "project_resolver" in heavy, out.stdout     # the check can fail: here it must


@pytest.mark.parametrize("record,resolver", [('{"current": ""}', False), ('{"current": "alpha"}', True)])
def test_inert_path_with_an_empty_process_record_never_imports_the_resolver(tmp_path, record, resolver):
    """SIMP-D2-211: with no stamp, a process record that names no project keeps
    the inert path bare; one that could name a project is the positive control."""
    import sqlite3
    import subprocess
    db = tmp_path / "hooks.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE hook_session_state (session_id TEXT, hook TEXT, state TEXT)")
    conn.execute("INSERT INTO hook_session_state VALUES ('pid-111', 'process', ?)", (record,))
    conn.commit()
    conn.close()
    env = {k: v for k, v in os.environ.items() if k not in ("SIMPLEX_PROJECT", "CLAUDE_CODE_SESSION_ID")}
    env["CLAUDE_PID"] = "111"
    out = subprocess.run([sys.executable, "-c", INERT_PROBE, str(ROOT / "src" / "utils" / "agent_skills"),
                          str(tmp_path / "config.json"), str(db)],
                         capture_output=True, text=True, env=env, timeout=60)
    assert out.stdout.startswith("rc=0 heavy="), out.stdout + out.stderr
    heavy = [m for m in out.stdout[len("rc=0 heavy="):].split(",") if m]
    assert ("project_resolver" in heavy) is resolver, out.stdout


# ── the mirrors of hook_state in fastcheck (SIMP-D2-211) ─────────────────────

# piece 1's claude_pid cases (tests/test_hook_state.py), plus unset
CLAUDE_PID_CASES = ["4321", " 4321 ", "1234567890", "", "0", "000", "12a", "-5", "1" * 11, "\u0663\u0664", None]


@pytest.mark.parametrize("value", CLAUDE_PID_CASES)
def test_fastcheck_claude_pid_mirrors_hook_state(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("CLAUDE_PID", raising=False)
    else:
        monkeypatch.setenv("CLAUDE_PID", value)
    assert fastcheck.claude_pid() == hook_state.claude_pid()


@pytest.mark.parametrize("pid,own,session", [
    ("111", None, "s9"), ("111", "", "s9"), ("111", "s9", "s9"), ("111", "a/b", "a_b"),
    ("111", "a/b", "a/b"), ("111", "other", "s9"), (None, None, "s9"), ("0", "s9", "s9"),
    ("111", "x" * 70, "x" * 64),
])
def test_fastcheck_process_key_mirrors_hook_state(monkeypatch, pid, own, session):
    for name, value in (("CLAUDE_PID", pid), ("CLAUDE_CODE_SESSION_ID", own)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    assert fastcheck.process_key(session) == hook_state.process_key(session)


@pytest.mark.parametrize("text", ["{}", '{"current": ""}', '{"current": "a", "pending": ""}', '{"pending": "b"}',
                                  '{"current": 7, "pending": null}', '{"current": "a", "x": "y"}', "{not json",
                                  "[1]", '"text"', "", None])
def test_fastcheck_record_parse_mirrors_hook_state(text):
    assert fastcheck.process_record_from_text(text) == hook_state.process_record_from_text(text)


def test_fastcheck_reads_the_record_hook_state_writes(relay):
    assert fastcheck.PROCESS_HOOK == hook_state.PROCESS_HOOK
    assert fastcheck._PROCESS_KEYS == hook_state._PROCESS_KEYS
    assert fastcheck.process_record("111") == hook_state.read_process_record("111") == ("none", {})
    assert hook_state.set_process_current("111", "alpha", keep_pending=False)
    assert hook_state.set_process_pending("111", "")
    assert fastcheck.process_record("111") == hook_state.read_process_record("111") == (
        "ok", {"current": "alpha", "pending": ""})


def test_fastcheck_record_read_raises_on_an_unreadable_hooks_db(monkeypatch, tmp_path):
    bad = tmp_path / "not-a-db.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(bad))
    with pytest.raises(Exception):
        fastcheck.process_record("111")


# ── a Hermes session's own record (SIMP-D1-260) ──────────────────────────────

def test_fastcheck_hermes_keys_match_hook_state():
    assert fastcheck.HERMES_PROJECT_HOOK == hook_state.HERMES_PROJECT_HOOK
    assert fastcheck.HERMES_FOLLOW_HOPS == hook_state.HERMES_FOLLOW_HOPS


@pytest.mark.parametrize("hermes,pid,own", [
    ("local-abc", None, None), (" local/abc ", None, None), ("x" * 70, None, None), (None, None, None),
    ("", None, None), ("  ", None, None), ("local-abc", "4321", None), ("local-abc", None, "cc"),
    ("local-abc", "garbage", None), ("local-abc", "", ""),
])
def test_fastcheck_hermes_env_session_mirrors_hook_state(monkeypatch, hermes, pid, own):
    for name, value in (("HERMES_SESSION_ID", hermes), ("CLAUDE_PID", pid), ("CLAUDE_CODE_SESSION_ID", own)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    assert fastcheck.hermes_env_session() == hook_state.hermes_session_id()


@pytest.mark.parametrize("text", ['{"project": ""}', '{"project": "alpha", "by": "use", "at": "x"}',
                                  '{"follow": "p", "by": "child"}', '{"follow": "a/b"}', '{"follow": ""}',
                                  '{"follow": 7}', '{"project": 3}', '{"project": "a", "follow": "b"}', "{}",
                                  "{not json", "[1]", '"text"', "", None])
def test_fastcheck_hermes_parse_mirrors_hook_state(text):
    assert fastcheck.hermes_state_from_text(text) == hook_state.hermes_state_from_text(text)


def test_fastcheck_hermes_project_mirrors_hook_state(relay):
    def both(sid):
        return fastcheck.hermes_project(sid), hook_state.read_hermes_project(sid)
    assert both("h1") == (("unreadable", ""),) * 2                     # no hooks.db
    hook_state.set_hermes_project("h0", "alpha", "use")
    for i in range(1, 7):
        hook_state.set_hermes_follow(f"h{i}", f"h{i - 1}")
    hook_state.set_hermes_follow("loop-a", "loop-b")
    hook_state.set_hermes_follow("loop-b", "loop-a")
    hook_state.set_hermes_follow("orphan", "nobody")
    for sid, want in (("h0", ("ok", "alpha")), ("h5", ("ok", "alpha")), ("h6", ("unreadable", "")),
                      ("loop-a", ("unreadable", "")), ("orphan", ("none", "")), ("nobody", ("none", "")),
                      ("", ("none", ""))):
        assert both(sid) == (want, want), sid
    hook_state.set_hermes_project("h0", "", "clear")
    assert both("h3") == (("ok", ""),) * 2


@pytest.mark.parametrize("text", ['{"project": "alpha", "session_start": "x"}', '{"session_start": "x"}',
                                  '{"project": ""}', '{"project": 3}', "{not json", "[1]", "", None])
def test_fastcheck_stamp_parse_mirrors_hook_state(text):
    assert fastcheck.stamp_project_from_text(text) == hook_state.stamp_project_from_text(text)


def test_fastcheck_hermes_answer_mirrors_hook_state(relay):
    """No record: the stamp of the session in the chain that lacks one; no
    record and no stamp: none; a record wins over the stamp."""
    def both(sid):
        return fastcheck.hermes_answer(sid), hook_state.read_hermes_answer(sid)
    assert both("h1") == (("unreadable", ""),) * 2                     # no hooks.db
    hook_state.stamp_session_start("stamped", "2026-11-17 08:00:00", project="alpha")
    hook_state.stamp_session_start("bare", "2026-11-17 08:00:00")
    hook_state.set_hermes_follow("child", "stamped")
    hook_state.stamp_session_start("recorded", "2026-11-17 08:00:00", project="alpha")
    hook_state.set_hermes_project("recorded", "", "clear")
    hook_state.set_hermes_follow("loop-a", "loop-b")
    hook_state.set_hermes_follow("loop-b", "loop-a")
    for sid, want in (("stamped", ("stamp", "alpha")), ("bare", ("stamp", "")), ("nobody", ("none", "")),
                      ("child", ("stamp", "alpha")), ("recorded", ("ok", "")), ("loop-a", ("unreadable", "")),
                      ("", ("none", ""))):
        assert both(sid) == (want, want), sid
    assert fastcheck.hermes_project("stamped") == hook_state.read_hermes_project("stamped") == ("none", "")


def test_fastcheck_hermes_reads_fail_open(monkeypatch, tmp_path):
    bad = tmp_path / "not-a-db.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(bad))
    assert fastcheck.hermes_project("h1") == ("unreadable", "")
    assert fastcheck.is_hermes_session("h1") is False


def test_is_hermes_session_by_env_or_row(relay, monkeypatch):
    assert fastcheck.is_hermes_session("h1") is False
    hook_state.set_hermes_project("h1", "", "start")
    assert fastcheck.is_hermes_session("h1") is True
    assert fastcheck.is_hermes_session("s1") is False
    monkeypatch.setenv("HERMES_SESSION_ID", "h1")
    assert fastcheck.is_hermes_session("s1") is True                   # the process is a Hermes one
    monkeypatch.setenv("CLAUDE_PID", "4321")
    assert fastcheck.is_hermes_session("s1") is False                  # never in Claude Code
    assert fastcheck.is_hermes_session("h1") is True                   # its row still marks it


def test_the_relay_answers_a_hermes_session_from_its_record(relay, monkeypatch):
    """setting_possible and setting_project give the resolver's answer: the
    record, read live, and with no record the stamp (memory SIMP-M-D1-298);
    never SIMPLEX_PROJECT or the setting."""
    monkeypatch.setenv("HERMES_SESSION_ID", "h1")
    pr.set_active_setting("alpha")
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    assert claude_code.setting_possible("h1") is False                 # no hooks.db: no record, no stamp
    assert claude_code.setting_project("h1", "prompt") is None
    hook_state.set_state("other", "x", {})
    assert claude_code.setting_possible("h1") is False                 # no record and no stamp: none
    assert claude_code.setting_project("h1", "session_start", "startup") is None
    hook_state.stamp_session_start("h1", "2026-11-17 08:00:00", project="alpha")
    assert claude_code.setting_possible("h1") is True                  # no record: the stamp's project
    assert claude_code.setting_project("h1", "prompt")["name"] == "alpha"
    hook_state.set_hermes_project("h1", "", "clear")                    # the record wins over the stamp
    assert claude_code.setting_possible("h1") is False
    assert claude_code.setting_project("h1", "prompt") is None
    hook_state.set_hermes_project("h1", "alpha", "use")
    assert claude_code.setting_possible("h1") is True
    assert claude_code.setting_project("h1", "prompt")["name"] == "alpha"
    assert claude_code.setting_project("h1", "session_start", "startup")["name"] == "alpha"
    hook_state.set_hermes_project("h1", "nosuch", "use")                # unregistered
    assert claude_code.setting_project("h1", "prompt") is None
    pr.use_session("h1")
    for record in ("alpha", "", "nosuch"):
        hook_state.set_hermes_project("h1", record, "use")
        resolved = pr.get_active_project()
        assert claude_code.setting_project("h1", "prompt") == resolved


def test_the_relay_takes_a_stamped_hermes_sessions_project_at_session_start(relay, monkeypatch):
    """A Hermes session open before records existed, resumed: at its
    SessionStart the relay runs the stamp's project before the digest writes
    the inherit record (review I1)."""
    monkeypatch.setenv("HERMES_SESSION_ID", "h1")
    relay.manifest({"session_start": [cmd("start", answer(context="c"))]})
    hook_state.stamp_session_start("h1", "2026-11-17 08:00:00", project="alpha")
    out = relay.run("SessionStart", session="h1", source="resume")
    assert out == {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "c"}}
    assert [r["id"] for r in relay.runs()] == ["start"]


def test_the_relay_follows_a_hermes_parent_without_the_env(relay):
    """No HERMES_SESSION_ID (an adapter's subprocess): the row marks the session."""
    hook_state.stamp_session_start("child", "2026-11-17 08:00:00")      # a branch-mode stamp
    hook_state.set_hermes_project("parent", "alpha", "use")
    hook_state.set_hermes_follow("child", "parent")
    assert claude_code.setting_possible("child") is True
    assert claude_code.setting_project("child", "prompt")["name"] == "alpha"
    hook_state.set_hermes_project("parent", "", "clear")
    assert claude_code.setting_possible("child") is False
    assert claude_code.setting_project("child", "prompt") is None


def test_an_unreadable_hermes_record_shows_the_degraded_marker(relay):
    relay.manifest({"prompt": [cmd("hello", answer(context="c"))]})
    hook_state.set_state("other", "x", {})
    conn = hook_state.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) VALUES ('h1', 'hermes_project', '{not')")
    conn.commit()
    conn.close()
    pr.set_active_setting("alpha")
    assert claude_code.setting_possible("h1") is True                  # the full path decides
    out = relay.run("UserPromptSubmit", session="h1", prompt="hi")
    assert out == {"systemMessage": "[project-hook degraded: RuntimeError - run simplex doctor]"}
    assert relay.runs() == []


def test_a_hermes_session_runs_its_records_project_end_to_end(relay):
    relay.manifest({"prompt": [cmd("hello", answer(context="c"))]})
    hook_state.set_hermes_project("h1", "alpha", "use")
    out = relay.run("UserPromptSubmit", session="h1", prompt="hi")
    assert out == {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "c"}}
    hook_state.set_hermes_project("h1", "", "clear")
    pr.set_active_setting("alpha")                                     # the setting never counts
    assert relay.run("UserPromptSubmit", session="h1", prompt="hi") is None
    assert [r["id"] for r in relay.runs()] == ["hello"]


# ── an Antigravity session's own record (SIMP-D1-341) ────────────────────────

def test_fastcheck_agy_keys_match_hook_state():
    assert fastcheck.AGY_PROJECT_HOOK == hook_state.AGY_PROJECT_HOOK == "agy_project"
    assert fastcheck.SESSION_FOLLOW_HOPS == hook_state.SESSION_FOLLOW_HOPS == 5


@pytest.mark.parametrize("agy,root,pid,own,hermes", [
    ("agy-abc", None, None, None, None),
    (" agy/abc ", " root/0 ", None, None, None),
    ("x" * 70, "y" * 70, None, None, None),
    (None, "root-0", None, None, None),
    ("", "root-0", None, None, None),
    ("  ", "root-0", None, None, None),
    ("agy-abc", "root-0", "4321", None, None),
    ("agy-abc", "root-0", None, "cc", None),
    ("agy-abc", "root-0", None, None, "hermes-1"),
    ("agy-abc", "root-0", "garbage", None, None),
    ("agy-abc", "", "", "", ""),
])
def test_fastcheck_agy_env_session_mirrors_hook_state(monkeypatch, agy, root, pid, own, hermes):
    for name, value in (
        ("ANTIGRAVITY_CONVERSATION_ID", agy),
        ("ANTIGRAVITY_ROOT_CONVERSATION_ID", root),
        ("CLAUDE_PID", pid),
        ("CLAUDE_CODE_SESSION_ID", own),
        ("HERMES_SESSION_ID", hermes),
    ):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    assert fastcheck.agy_env_session() == hook_state.agy_session_id()
    assert fastcheck.agy_root_env_session() == hook_state.agy_root_session_id()


@pytest.mark.parametrize("text", ['{"project": ""}', '{"project": "alpha", "by": "use", "at": "x"}',
                                  '{"follow": "p", "by": "child"}', '{"follow": "a/b"}', '{"follow": ""}',
                                  '{"follow": 7}', '{"project": 3}', '{"project": "a", "follow": "b"}', "{}",
                                  "{not json", "[1]", '"text"', "", None])
def test_fastcheck_agy_parse_mirrors_hook_state(text):
    assert fastcheck.agy_state_from_text(text) == hook_state.agy_state_from_text(text)


def test_fastcheck_agy_project_and_chain_mirror_hook_state(relay):
    import sqlite3

    def both(sid):
        return fastcheck.agy_project(sid), hook_state.read_agy_project(sid)

    assert both("a1") == (("unreadable", ""),) * 2                     # no hooks.db
    hook_state.set_agy_project("a0", "alpha", "use")
    for i in range(1, 7):
        hook_state.set_agy_follow(f"a{i}", f"a{i - 1}")
    hook_state.set_agy_follow("loop-a", "loop-b")
    hook_state.set_agy_follow("loop-b", "loop-a")
    hook_state.set_agy_follow("orphan", "nobody")
    for sid, want in (("a0", ("ok", "alpha")), ("a5", ("ok", "alpha")), ("a6", ("unreadable", "")),
                      ("loop-a", ("unreadable", "")), ("orphan", ("none", "")), ("nobody", ("none", "")),
                      ("", ("none", ""))):
        assert both(sid) == (want, want), sid
    conn = sqlite3.connect(fastcheck.sqlite_uri(str(hook_state.DB_PATH)), uri=True)
    try:
        assert fastcheck._agy_chain(conn, "a5") == ("ok", "alpha")
        assert fastcheck._agy_chain(conn, "orphan") == ("none", "nobody")
        assert fastcheck._agy_chain(conn, "a6") == ("unreadable", "")
        assert fastcheck._agy_chain(conn, "loop-a") == ("unreadable", "")
    finally:
        conn.close()
    hook_state.set_agy_project("a0", "", "clear")
    assert both("a3") == (("ok", ""),) * 2


def test_fastcheck_agy_answer_mirrors_hook_state(relay):
    def both(sid):
        return fastcheck.agy_answer(sid), hook_state.read_agy_answer(sid)

    assert both("a1") == (("unreadable", ""),) * 2                     # no hooks.db
    hook_state.stamp_session_start("stamped", "2026-12-27 08:00:00", project="alpha")
    hook_state.stamp_session_start("bare", "2026-12-27 08:00:00")
    hook_state.set_agy_follow("child", "stamped")
    hook_state.stamp_session_start("recorded", "2026-12-27 08:00:00", project="alpha")
    hook_state.set_agy_project("recorded", "", "clear")
    hook_state.set_agy_follow("loop-a", "loop-b")
    hook_state.set_agy_follow("loop-b", "loop-a")
    for sid, want in (("stamped", ("stamp", "alpha")), ("bare", ("stamp", "")), ("nobody", ("none", "")),
                      ("child", ("stamp", "alpha")), ("recorded", ("ok", "")), ("loop-a", ("unreadable", "")),
                      ("", ("none", ""))):
        assert both(sid) == (want, want), sid
    assert fastcheck.agy_project("stamped") == hook_state.read_agy_project("stamped") == ("none", "")


def test_fastcheck_agy_reads_fail_open(monkeypatch, tmp_path):
    bad = tmp_path / "not-a-db.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(bad))
    assert fastcheck.agy_project("a1") == ("unreadable", "")
    assert fastcheck.agy_answer("a1") == ("unreadable", "")
    assert fastcheck.is_agy_session("a1") is False


def test_is_agy_session_by_env_or_row(relay, monkeypatch):
    assert fastcheck.is_agy_session("a1") is False
    hook_state.set_agy_project("a1", "", "start")
    assert fastcheck.is_agy_session("a1") is True
    assert fastcheck.is_agy_session("s1") is False
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a1")
    assert fastcheck.is_agy_session("s1") is True
    monkeypatch.setenv("CLAUDE_PID", "4321")
    assert fastcheck.is_agy_session("s1") is False
    assert fastcheck.is_agy_session("a1") is True                      # its row still marks it
    monkeypatch.delenv("CLAUDE_PID")
    monkeypatch.setenv("HERMES_SESSION_ID", "h1")
    assert fastcheck.is_agy_session("s1") is False
    assert fastcheck.is_agy_session("a1") is True                      # its row still marks it


def test_the_relay_answers_an_agy_session_from_its_record(relay, monkeypatch):
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a1")
    pr.set_active_setting("alpha")
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    assert claude_code.setting_possible("a1") is False                 # no hooks.db
    assert claude_code.setting_project("a1", "prompt") is None
    hook_state.set_state("other", "x", {})
    assert claude_code.setting_possible("a1") is False                 # no record and no stamp
    assert claude_code.setting_project("a1", "session_start", "startup") is None
    hook_state.stamp_session_start("a1", "2026-12-27 08:00:00", project="alpha")
    assert claude_code.setting_possible("a1") is True                  # stamp fallback
    assert claude_code.setting_project("a1", "prompt")["name"] == "alpha"
    hook_state.set_agy_project("a1", "", "clear")                      # record wins over stamp
    assert claude_code.setting_possible("a1") is False
    assert claude_code.setting_project("a1", "prompt") is None
    hook_state.set_agy_project("a1", "alpha", "use")
    assert claude_code.setting_possible("a1") is True
    assert claude_code.setting_project("a1", "prompt")["name"] == "alpha"
    hook_state.set_agy_project("a1", "nosuch", "use")                  # unregistered
    assert claude_code.setting_project("a1", "prompt") is None
    pr.use_session("a1")
    for record in ("alpha", "", "nosuch"):
        hook_state.set_agy_project("a1", record, "use")
        resolved = pr.get_active_project()
        assert claude_code.setting_project("a1", "prompt") == resolved


def test_the_relay_falls_back_to_agy_root_for_unstamped_subagent(relay, monkeypatch):
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "sub-1")
    monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", "root-1")
    hook_state.set_agy_project("root-1", "alpha", "use")
    assert claude_code.setting_possible("sub-1") is True
    assert claude_code.setting_project("sub-1", "prompt")["name"] == "alpha"
    hook_state.set_agy_project("root-1", "", "clear")
    assert claude_code.setting_possible("sub-1") is False
    assert claude_code.setting_project("sub-1", "prompt") is None


def test_an_unreadable_agy_record_shows_the_degraded_marker(relay):
    relay.manifest({"prompt": [cmd("hello", answer(context="c"))]})
    hook_state.set_state("other", "x", {})
    conn = hook_state.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) VALUES ('a1', 'agy_project', '{not')")
    conn.commit()
    conn.close()
    pr.set_active_setting("alpha")
    assert claude_code.setting_possible("a1") is True
    out = relay.run("UserPromptSubmit", session="a1", prompt="hi")
    assert out == {"systemMessage": "[project-hook degraded: RuntimeError - run simplex doctor]"}
    assert relay.runs() == []


def test_an_agy_session_runs_its_records_project_end_to_end(relay):
    relay.manifest({"prompt": [cmd("hello", answer(context="c"))]})
    hook_state.set_agy_project("a1", "alpha", "use")
    out = relay.run("UserPromptSubmit", session="a1", prompt="hi")
    assert out == {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "c"}}
    hook_state.set_agy_project("a1", "", "clear")
    pr.set_active_setting("alpha")                                     # the setting never counts
    assert relay.run("UserPromptSubmit", session="a1", prompt="hi") is None
    assert [r["id"] for r in relay.runs()] == ["hello"]


# ── generation record ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("content", [None, "{not json", json.dumps({"version": 2, "projects": {}}),
                                     json.dumps({"version": 1, "projects": {"beta": {"edit_tools": ["x"]}}}),
                                     json.dumps({"version": True, "projects": {"alpha": {"edit_tools": ["x"]}}})])
def test_generated_edit_tools_empty_when_unusable(relay, content):
    if content is not None:
        generated.GENERATED_JSON.parent.mkdir(parents=True, exist_ok=True)
        generated.GENERATED_JSON.write_text(content, encoding="utf-8")
    assert generated.edit_tools("alpha") == frozenset()


def test_generated_edit_tools_reads_the_project_list(relay):
    generated.GENERATED_JSON.parent.mkdir(parents=True, exist_ok=True)
    generated.GENERATED_JSON.write_text(json.dumps({"version": 1, "projects": {
        "alpha": {"edit_tools": ["mcp__S__a", "mcp__S__b", 3]}}}), encoding="utf-8")
    assert generated.edit_tools("alpha") == frozenset({"mcp__S__a", "mcp__S__b"})


# ── registration ──────────────────────────────────────────────────────────────

def test_registered_once_per_event_with_its_ceiling():
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    found = {}
    for event, groups in data["hooks"].items():
        for group in groups:
            for hook in group["hooks"]:
                if "project_relay/claude_code.py" in hook["command"]:
                    assert group["matcher"] == "" and event not in found
                    found[event] = hook["timeout"]
    assert found == {"SessionStart": 60, "UserPromptSubmit": 30, "PreToolUse": 30,
                     "PostToolUse": 30, "Stop": 180, "SubagentStop": 180}


def test_event_timeout_limits_are_the_registered_ceilings_minus_five():
    """core.EVENT_TIMEOUT_LIMITS and the relay's registrations in settings.json
    must not drift apart (spec 5.3)."""
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    limits = {}
    for event, groups in data["hooks"].items():
        for group in groups:
            for hook in group["hooks"]:
                if "project_relay/claude_code.py" in hook["command"]:
                    limits[claude_code.EVENTS[event]] = hook["timeout"] - 5
    assert limits == core.EVENT_TIMEOUT_LIMITS
    assert set(core.EVENT_TIMEOUT_LIMITS) == set(core.EVENTS)
