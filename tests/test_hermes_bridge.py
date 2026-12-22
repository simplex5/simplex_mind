"""hermes_bridge shared plumbing (SIMP-L3-008): OS-aware venv detection."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "src" / "utils" / "agent_skills" / "hermes_bridge"))

import bridge  # noqa: E402


def test_venv_py_posix(tmp_path, monkeypatch):
    """On POSIX the preferred interpreter is venv/bin/python."""
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    py = tmp_path / "venv" / "bin" / "python"
    py.touch()
    monkeypatch.setattr(bridge.os, "name", "posix")
    monkeypatch.setattr(bridge, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(bridge, "VENV_PY", bridge._venv_py_path(tmp_path))
    assert bridge._python() == str(py)


def test_venv_py_windows(tmp_path, monkeypatch):
    """On Windows the venv layout is venv/Scripts/python.exe."""
    (tmp_path / "venv" / "Scripts").mkdir(parents=True)
    exe = tmp_path / "venv" / "Scripts" / "python.exe"
    exe.touch()
    monkeypatch.setattr(bridge.os, "name", "nt")
    monkeypatch.setattr(bridge, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(bridge, "VENV_PY", bridge._venv_py_path(tmp_path))
    assert bridge._python() == str(exe)


def test_python_falls_back_when_venv_missing(tmp_path, monkeypatch):
    """No venv interpreter at either layout -> sys.executable."""
    import sys
    monkeypatch.setattr(bridge, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(bridge, "VENV_PY", bridge._venv_py_path(tmp_path))
    assert bridge._python() == sys.executable


# ── SIMP-D1-198: adapters reach the model (Hermes payload in -> Hermes answer out) ──

import contextlib  # noqa: E402
import importlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402

import doctor_stop_adapter  # noqa: E402
import evidence_capture_adapter  # noqa: E402
import ingest_adapter  # noqa: E402
import memory_recall_adapter  # noqa: E402
import pip_guard_adapter  # noqa: E402
import protocol_gate_adapter  # noqa: E402
import private_data_guard_adapter  # noqa: E402
import push_guard_adapter  # noqa: E402
import quick_loop_guard_adapter  # noqa: E402
import rule_guard_adapter  # noqa: E402
import session_digest_adapter  # noqa: E402
import ticket_gate_adapter  # noqa: E402
import verify_gate_adapter  # noqa: E402
from memory import hook_state  # noqa: E402

ADAPTERS = (doctor_stop_adapter, evidence_capture_adapter, memory_recall_adapter, pip_guard_adapter, protocol_gate_adapter,
            private_data_guard_adapter, push_guard_adapter, quick_loop_guard_adapter, rule_guard_adapter, session_digest_adapter,
            ticket_gate_adapter, verify_gate_adapter)
# The brain scripts these tests run for real, in this process (so conftest's temp
# hooks.db holds): script path -> module name.
REAL_SCRIPTS = {
    "push_guard.py": "push_guard",
    "pip_guard.py": "pip_guard",
    "evidence_capture.py": "evidence_capture",
    "verification_stop.py": "verification_stop",
    "tickets/pretooluse_gate.py": "tickets.pretooluse_gate",
    "doctor_stop.py": "doctor_stop",
    "rule_guard.py": "rule_guard",
    "private_data_guard.py": "private_data_guard",
    "quick_loop_guard.py": "quick_loop_guard",
}
REAL_RUN_SCRIPT = bridge.run_script   # the unpatched one: the hermes fixture replaces it per test


def _stdin(monkeypatch, obj):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(obj).encode("utf-8"))))


@pytest.fixture
def hermes(tmp_path, monkeypatch):
    """Adapters fed a Hermes-shaped payload. run_script runs the real brain
    script in-process for REAL_SCRIPTS and answers `stubs[script]` for the
    others; every call is recorded in `calls`. One temp hooks.db for both the
    scripts and the bridge's marker queue."""
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    monkeypatch.setattr(bridge.hook_state, "DB_PATH", tmp_path / "hooks.db")
    monkeypatch.setattr(bridge, "TRANSCRIPT_DIR", tmp_path / "transcripts")
    monkeypatch.delenv("TERMINAL_CWD", raising=False)
    (tmp_path / "proc").mkdir()
    monkeypatch.chdir(tmp_path / "proc")   # the adapter's process folder: never the checkout running the suite
    stubs, calls = {}, []

    def run_script(script, payload, timeout=25, args=()):
        calls.append((script, payload, tuple(args)))
        if script not in REAL_SCRIPTS:
            return stubs.get(script, {})
        mod = importlib.import_module(REAL_SCRIPTS[script])
        _stdin(monkeypatch, payload)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mod.main()
        out = buf.getvalue().strip()
        return json.loads(out.splitlines()[-1]) if out else {}

    monkeypatch.setattr(bridge, "run_script", run_script)
    for mod in ADAPTERS:
        if hasattr(mod, "run_script"):
            monkeypatch.setattr(mod, "run_script", run_script)

    def run(adapter, payload):
        _stdin(monkeypatch, payload)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = adapter.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    return SimpleNamespace(run=run, stubs=stubs, calls=calls, tmp=tmp_path)


def _tool_call(tool, args, event="pre_tool_call", cwd=None, session="hs1", **extra):
    return {"hook_event_name": event, "tool_name": tool, "tool_input": args,
            "session_id": session, "cwd": cwd or "", "profile": "default", "extra": extra}


def _turn(message="please look at the failing tests now", first=False, session="hs1"):
    return {"hook_event_name": "pre_llm_call", "tool_name": None, "tool_input": None,
            "session_id": session, "cwd": "", "profile": "default",
            "extra": {"user_message": message, "is_first_turn": first, "conversation_history": []}}


# ---------------------------------------------------------------- shared helpers

def test_extra_reads_the_hooks_test_double_nesting():
    data = {"extra": {"user_message": "synthetic", "kanban_task_id": None,
                      "extra": {"user_message": "from the file", "is_first_turn": True}}}
    assert bridge.extra(data) == {"user_message": "from the file", "kanban_task_id": None,
                                  "is_first_turn": True}
    assert bridge.extra({"extra": {"a": 1}}) == {"a": 1}
    assert bridge.extra({}) == {}
    assert bridge.hermes_prompt(data) == "from the file"


def test_claude_result_parts_reads_both_deny_shapes():
    nested = {"systemMessage": "[m]", "hookSpecificOutput": {
        "permissionDecision": "deny", "permissionDecisionReason": "why", "additionalContext": "ctx"}}
    assert bridge.claude_result_parts(nested) == ("deny", "why", "[m]", "ctx")
    flat = {"permissionDecision": "deny", "permissionDecisionReason": "r"}
    assert bridge.claude_result_parts(flat) == ("deny", "r", "", "")
    assert bridge.claude_result_parts({}) == ("", "", "", "")


def test_marker_queue_drains_once(hermes):
    bridge.queue_marker("s/1", "[a]")
    bridge.queue_marker("s/1", "[b]")
    assert bridge.drain_markers("s/1") == ["[a]", "[b]"]
    assert bridge.drain_markers("s/1") == []
    assert bridge.drain_markers("other") == []


# ---------------------------------------------------------------- session digest

def test_digest_on_the_first_turn_only(hermes):
    hermes.stubs["memory/session_digest.py"] = {
        "systemMessage": "[digest]", "hookSpecificOutput": {"additionalContext": "OPEN TICKETS: 3"}}
    rc, out = hermes.run(session_digest_adapter, _turn(first=True))
    assert rc == 0 and out == {"context": "[digest]\nOPEN TICKETS: 3"}
    assert hermes.calls[-1][0] == "memory/session_digest.py" and hermes.calls[-1][2] == ("--hook",)
    hermes.calls.clear()
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)
    assert hermes.calls == []
    on_start = {"hook_event_name": "on_session_start", "session_id": "hs1", "extra": {}}
    assert hermes.run(session_digest_adapter, on_start) == (0, None)   # discarded by Hermes: not run
    assert hermes.calls == []


# ---------------------------------------------------------------- ticket gate

@pytest.fixture
def no_session_ticket(tmp_path, monkeypatch):
    from tickets import pretooluse_gate
    monkeypatch.setattr(pretooluse_gate, "_managed_roots", lambda: [tmp_path])
    monkeypatch.setattr(pretooluse_gate, "_has_session_ticket", lambda start: [])
    return tmp_path / "proj" / "thing.py"


def test_ticket_gate_blocks_once_then_is_silent(hermes, no_session_ticket):
    call = _tool_call("write_file", {"path": str(no_session_ticket), "content": "x"})
    rc, out = hermes.run(ticket_gate_adapter, call)
    assert rc == 0 and out["action"] == "block"
    assert out["message"].startswith("[ticket-gate: no ticket created or touched this session")
    assert "<ticket-gate>" in out["message"] and "ticket_create" in out["message"]
    assert hermes.calls[-1][1]["tool_name"] == "Write"
    assert hermes.calls[-1][1]["tool_input"]["file_path"] == str(no_session_ticket)
    assert hermes.run(ticket_gate_adapter, call) == (0, None)        # the gate warns once per session
    assert bridge.drain_markers("hs1") == []


def test_ticket_gate_degraded_marker_is_queued_not_a_block(hermes, monkeypatch, tmp_path):
    from tickets import pretooluse_gate

    def broken(start):
        raise RuntimeError("db gone")
    monkeypatch.setattr(pretooluse_gate, "_managed_roots", lambda: [tmp_path])
    monkeypatch.setattr(pretooluse_gate, "_has_session_ticket", broken)
    call = _tool_call("patch", {"path": str(tmp_path / "a.py")})
    assert hermes.run(ticket_gate_adapter, call) == (0, None)
    assert bridge.drain_markers("hs1") == [
        "[ticket-gate degraded: ticket DB unreadable (RuntimeError) — run doctor.py]"]


def test_ticket_gate_tool_names(hermes):
    assert hermes.run(ticket_gate_adapter, _tool_call("read_file", {"path": "/x"})) == (0, None)
    assert hermes.run(ticket_gate_adapter, _tool_call("terminal", {"command": "ls"})) == (0, None)
    assert hermes.calls == []                                           # not gated: never reaches the gate
    hermes.run(ticket_gate_adapter, _tool_call("mcp__unity__script_edit", {"path": "Assets/A.cs"}))
    script, payload, _ = hermes.calls[-1]
    assert (script, payload["tool_name"]) == ("tickets/pretooluse_gate.py", "mcp__unity__script_edit")
    assert payload["tool_input"] == {"path": "Assets/A.cs"}             # passed through unchanged


# ---------------------------------------------------------------- verify gate

def test_verify_gate_continues_once(hermes):
    hook_state.log_evidence("hs1", "edit", "Write", None, ".py")
    verify = {"hook_event_name": "pre_verify", "session_id": "hs1",
              "extra": {"attempt": 0, "changed_paths": ["a.py"], "final_response": "done"}}
    rc, out = hermes.run(verify_gate_adapter, verify)
    assert rc == 0 and out["action"] == "continue"
    assert out["message"].startswith("[verify-gate: 1 code edit(s)")
    assert out["message"].endswith("— run the tests before reporting done] Run the tests, or say why they cannot run.")
    assert hermes.run(verify_gate_adapter, verify) == (0, None)         # nagged once per last pass


def test_verify_gate_degraded_marker_is_queued(hermes, monkeypatch):
    import sqlite3
    import verification_stop

    def broken(session_id):
        raise sqlite3.OperationalError("locked")
    monkeypatch.setattr(verification_stop, "unverified_edits", broken)
    assert hermes.run(verify_gate_adapter, {"hook_event_name": "pre_verify", "session_id": "hs1"}) == (0, None)
    assert bridge.drain_markers("hs1") == ["[verify-gate degraded: OperationalError — run doctor.py]"]


# ---------------------------------------------------------------- push guard / pip guard

@pytest.fixture
def brain(tmp_path, monkeypatch):
    """A temp brain folder both guards take for simplex_mind; no projects."""
    import pip_guard
    import push_guard
    root = tmp_path / "brainroot"
    (root / "sub").mkdir(parents=True)
    monkeypatch.setattr(push_guard, "_REPO_ROOT", root)
    monkeypatch.setattr(push_guard, "_current_branch", lambda d: "feature-x")
    monkeypatch.setattr(push_guard, "_registered_projects", lambda: [])
    monkeypatch.setattr(pip_guard, "_REPO_ROOT", root)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    (tmp_path / "emptybin").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "emptybin"))   # a bare pip is looked up on PATH
    return root


def test_push_guard_blocks_a_push_of_a_brain_branch_in_cwd(hermes, brain, tmp_path):
    rc, out = hermes.run(push_guard_adapter, _tool_call("terminal", {"command": "git push origin feature-x"},
                                                        cwd=str(brain / "sub")))
    assert rc == 0 and out["action"] == "block"
    assert out["message"].startswith("[push-guard: denied") and "Push guard (SIMP-D2-053)" in out["message"]
    assert hermes.calls[-1][1]["cwd"] == str(brain / "sub")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert hermes.run(push_guard_adapter, _tool_call("terminal", {"command": "git push origin feature-x"},
                                                     cwd=str(elsewhere))) == (0, None)


def test_push_guard_without_cwd_uses_the_process_cwd(hermes, brain, monkeypatch):
    monkeypatch.chdir(brain)
    rc, out = hermes.run(push_guard_adapter, _tool_call("terminal", {"command": "git push origin feature-x"}))
    assert out["action"] == "block"
    assert hermes.calls[-1][1]["cwd"] == str(brain)


def test_pip_guard_blocks_an_install_in_the_brain(hermes, brain):
    rc, out = hermes.run(pip_guard_adapter, _tool_call("terminal", {"command": "pip install x"}, cwd=str(brain)))
    assert rc == 0 and out["action"] == "block"
    assert "[pip-guard" in out["message"] and "Pip guard (SIMP-L3-062)" in out["message"]
    assert hermes.calls[-1][1]["tool_name"] == "Bash"


@pytest.mark.parametrize("adapter", [push_guard_adapter, pip_guard_adapter])
def test_guards_stay_silent_for_other_commands_and_tools(hermes, brain, adapter):
    assert hermes.run(adapter, _tool_call("terminal", {"command": "git status"}, cwd=str(brain))) == (0, None)
    assert hermes.run(adapter, _tool_call("write_file", {"path": "x"}, cwd=str(brain))) == (0, None)
    assert bridge.drain_markers("hs1") == []


def test_degraded_guard_marker_shows_once_in_the_next_protocol_gate_output(hermes, brain, monkeypatch):
    import pip_guard

    def boom(*a, **k):
        raise RuntimeError("forced")
    monkeypatch.setattr(pip_guard, "evaluate", boom)
    assert hermes.run(pip_guard_adapter, _tool_call("terminal", {"command": "pip install x"},
                                                    cwd=str(brain))) == (0, None)
    hermes.stubs["memory/protocol_gate.py"] = {"systemMessage": "[protocol-gate: demand]",
                                               "hookSpecificOutput": {"additionalContext": "<demand/>"}}
    rc, out = hermes.run(protocol_gate_adapter, _turn())
    assert out == {"context": "[pip-guard degraded: RuntimeError — run doctor.py]\n[protocol-gate: demand]\n<demand/>"}
    hermes.stubs["memory/protocol_gate.py"] = {}
    assert hermes.run(protocol_gate_adapter, _turn()) == (0, None)      # shown once


# ---------------------------------------------------------------- evidence capture

def _evidence(tmp):
    import sqlite3
    con = sqlite3.connect(tmp / "hooks.db")
    rows = con.execute("SELECT kind, tool, passed FROM evidence WHERE session_id = 'hs1' ORDER BY id").fetchall()
    con.close()
    return rows


@pytest.mark.parametrize("exit_code,passed", [(0, 1), (1, 0)])
def test_terminal_test_run_records_pass_from_exit_code(hermes, exit_code, passed):
    result = json.dumps({"output": "some output", "exit_code": exit_code, "error": None})
    call = _tool_call("terminal", {"command": "venv/bin/python -m pytest tests"}, event="post_tool_call",
                      result=result, status="ok", duration_ms=10)
    assert hermes.run(evidence_capture_adapter, call) == (0, None)
    assert _evidence(hermes.tmp) == [("test", "Bash", passed)]


def test_terminal_prefixed_npm_test_records_pass(hermes):
    result = json.dumps({"output": "ℹ tests 3\nℹ pass 3\nℹ fail 0", "exit_code": 0, "error": None})
    call = _tool_call("terminal", {"command": "npm --prefix /tmp/sample-app test"}, event="post_tool_call",
                      result=result, status="ok", duration_ms=10)
    assert hermes.run(evidence_capture_adapter, call) == (0, None)
    assert _evidence(hermes.tmp) == [("test", "Bash", 1)]


def test_quick_loop_guard_adapter_blocks_mutations_and_checks_after_three_failures(hermes):
    for _ in range(3):
        hook_state.log_evidence("hs1", "test", "Bash", 0, "npm --prefix /tmp/app test")
    rc, out = hermes.run(quick_loop_guard_adapter, _tool_call("patch", {"path": "/p/a.js"}))
    assert rc == 0 and out["action"] == "block"
    assert "[quick-loop-guard: test failed 3x in one turn" in out["message"]
    rc, out = hermes.run(quick_loop_guard_adapter, _tool_call("execute_code", {"code": "print(1)"}))
    assert rc == 0 and out["action"] == "block"
    rc, out = hermes.run(quick_loop_guard_adapter, _tool_call("terminal", {"command": "npm --prefix /tmp/app test"}))
    assert rc == 0 and out["action"] == "block"
    # Inspection and bookkeeping stay open
    assert hermes.run(quick_loop_guard_adapter, _tool_call("read_file", {"path": "/p/a.js"})) == (0, None)
    assert hermes.run(quick_loop_guard_adapter, _tool_call("terminal", {"command": "git status"})) == (0, None)
    assert hermes.run(
        quick_loop_guard_adapter,
        _tool_call("terminal", {"command": 'simplex ticket update --id SIMP-D2-304 --note "npm test failed"'}),
    ) == (0, None)


def test_evidence_result_that_is_not_json_stays_text(hermes):
    call = _tool_call("terminal", {"command": "pytest"}, event="post_tool_call", result="3 passed in 0.1s")
    hermes.run(evidence_capture_adapter, call)
    assert hermes.calls[-1][1]["tool_response"] == "3 passed in 0.1s"
    assert _evidence(hermes.tmp) == [("test", "Bash", 1)]


def test_evidence_tool_names(hermes):
    hermes.run(evidence_capture_adapter, _tool_call("write_file", {"path": "/p/a.py"}, event="post_tool_call",
                                                    result="ok"))
    hermes.run(evidence_capture_adapter, _tool_call("read_file", {"path": "/p/r.md"}, event="post_tool_call"))
    hermes.run(evidence_capture_adapter, _tool_call("mcp__srv__do", {"path": "x"}, event="post_tool_call"))
    assert [(c[1]["tool_name"], c[1]["tool_input"]) for c in hermes.calls] == [
        ("Write", {"path": "/p/a.py", "file_path": "/p/a.py"}),
        ("Read", {"path": "/p/r.md", "file_path": "/p/r.md"}),
        ("mcp__srv__do", {"path": "x"}),
    ]
    assert _evidence(hermes.tmp) == [("edit", "Write", None)]
    assert hermes.run(evidence_capture_adapter, _tool_call("search_files", {}, event="post_tool_call")) == (0, None)
    assert len(hermes.calls) == 3


# ---------------------------------------------------------------- the folders a command may run in (fix rounds 1-2)
# The bridge cannot know a Hermes session's folder for sure, so the guards and the
# ticket gate judge a call in every candidate folder and block if any one blocks.

def _cd_result(cwd, session="hs1", **args):
    """A post_tool_call of a terminal `cd` whose result says the folder changed."""
    result = json.dumps({"output": "", "exit_code": 0, "error": None, "cwd": str(cwd)})
    return _tool_call("terminal", {"command": f"cd {cwd}", **args}, event="post_tool_call",
                      session=session, result=result)


def _state_db(rows):
    """Hermes's state.db in the test's HERMES_HOME (conftest): (id, parent_session_id, cwd) rows."""
    import os
    import sqlite3
    home = Path(os.environ["HERMES_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home / "state.db")
    con.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT, parent_session_id TEXT, cwd TEXT)")
    con.executemany("INSERT INTO sessions (id, source, parent_session_id, cwd) VALUES (?, 'cli', ?, ?)", rows)
    con.commit()
    con.close()


@pytest.fixture
def elsewhere(tmp_path, monkeypatch):
    """A folder no guard governs: a push there is allowed. The process runs in it,
    as Hermes's adapters run in the Hermes process folder (the payload cwd)."""
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return folder


def _push(cwd, session="hs1", **args):
    return _tool_call("terminal", {"command": "git push origin feature-x", **args}, cwd=str(cwd), session=session)


def _judged(hermes):
    return [c[1]["cwd"] for c in hermes.calls if c[0] in ("push_guard.py", "pip_guard.py")]


def test_command_cwds_order_and_no_repeats(hermes, monkeypatch, tmp_path):
    _state_db([("child", "parent", "/child-ws"), ("parent", None, "/parent-ws")])
    hermes.run(evidence_capture_adapter, _cd_result("/parent-cd", session="parent"))
    hermes.run(evidence_capture_adapter, _cd_result("/child-cd", session="child"))
    monkeypatch.chdir(tmp_path)
    call = _tool_call("terminal", {"command": "ls", "workdir": "/wd"}, cwd="/parent-ws", session="child")
    # Most likely first (SIMP-D1-247): workdir, the session's record, TERMINAL_CWD, the
    # ancestors' records, the state.db folders, the payload cwd, the process folder.
    assert bridge.command_cwds(call) == ["/wd", "/child-cd", "/parent-cd", "/child-ws", "/parent-ws", str(tmp_path)]
    plain = _tool_call("terminal", {"command": "ls"}, cwd=str(tmp_path), session="nobody")
    assert bridge.command_cwds(plain) == [str(tmp_path)]                       # no state.db row, no record
    monkeypatch.setenv("TERMINAL_CWD", "/term")
    assert bridge.command_cwds(call)[:4] == ["/wd", "/child-cd", "/term", "/parent-cd"]


def test_resume_with_a_stale_copy_still_judges_the_real_folder(hermes, brain, elsewhere):
    """The re-review's case: `cd` elsewhere, quit, `hermes --resume` in the brain on a
    branch the brain refuses to push. The stale copy says elsewhere; the push is blocked."""
    hermes.run(evidence_capture_adapter, _cd_result(elsewhere))
    rc, out = hermes.run(push_guard_adapter, _push(brain))
    assert out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")
    assert _judged(hermes) == [str(elsewhere), str(brain)]


def test_a_stale_copy_of_a_refusing_folder_blocks_even_where_the_push_is_allowed(hermes, brain, elsewhere):
    """The accepted cost: the copy says the brain, the real folder allows the push."""
    hermes.run(evidence_capture_adapter, _cd_result(brain))
    rc, out = hermes.run(push_guard_adapter, _push(elsewhere))
    assert out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")


def test_a_subagent_is_judged_in_its_parents_folder(hermes, brain, elsewhere):
    """The parent `cd`s into the brain and delegates; the child's payload carries its
    own session id and the Hermes process folder. Its state.db row names the parent."""
    _state_db([("child1", "hs1", None), ("hs1", None, None)])
    hermes.run(evidence_capture_adapter, _cd_result(brain, session="hs1"))
    rc, out = hermes.run(push_guard_adapter, _push(elsewhere, session="child1"))
    assert out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")
    hermes.calls.clear()
    assert hermes.run(push_guard_adapter, _push(elsewhere, session="orphan")) == (0, None)   # no parent known
    assert _judged(hermes) == [str(elsewhere)]


def test_the_sessions_state_db_folder_is_judged(hermes, brain, elsewhere):
    """A workspace switch moves Hermes's record and state.db's cwd with no terminal result."""
    _state_db([("hs1", None, str(brain))])
    rc, out = hermes.run(push_guard_adapter, _push(elsewhere))
    assert out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")


def test_workdir_is_judged(hermes, brain, elsewhere):
    rc, out = hermes.run(push_guard_adapter, _push(elsewhere, workdir=str(brain)))
    assert out["action"] == "block" and _judged(hermes)[0] == str(brain)
    rc, out = hermes.run(pip_guard_adapter, _tool_call("terminal", {"command": "pip install x", "workdir": str(brain)},
                                                       cwd=str(elsewhere)))
    assert out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")
    hermes.calls.clear()
    assert hermes.run(push_guard_adapter, _push(elsewhere, workdir=str(elsewhere))) == (0, None)
    assert _judged(hermes) == [str(elsewhere)]                                  # repeats are judged once


def test_a_command_no_guard_reads_runs_once(hermes, brain, elsewhere):
    hermes.run(evidence_capture_adapter, _cd_result(elsewhere))
    hermes.calls.clear()
    assert hermes.run(push_guard_adapter, _tool_call("terminal", {"command": "git status"}, cwd=str(brain))) == (0, None)
    assert _judged(hermes) == [str(elsewhere)]


def test_a_workdir_command_changes_no_record(hermes, brain, elsewhere):
    hermes.run(evidence_capture_adapter, _cd_result(brain))
    hermes.run(evidence_capture_adapter, _cd_result(elsewhere, workdir=str(elsewhere)))   # as in Hermes
    no_cwd = _tool_call("terminal", {"command": "ls"}, event="post_tool_call",
                        result=json.dumps({"output": "", "exit_code": 0, "error": None}))
    hermes.run(evidence_capture_adapter, no_cwd)                                       # unchanged folder
    assert bridge.command_cwds(_tool_call("terminal", {"command": "ls"}, cwd="/start"))[:2] == [str(brain), "/start"]
    assert bridge.command_cwds(_tool_call("terminal", {"command": "ls"}, cwd="/start", session="hs2"))[0] == "/start"


def test_a_failed_folder_write_is_queued_as_a_marker(hermes, monkeypatch, brain):
    real = bridge.hook_state.set_state

    def flaky(hook, sid, state):
        return False if hook == bridge.CWD_HOOK else real(hook, sid, state)
    monkeypatch.setattr(bridge.hook_state, "set_state", flaky)
    hermes.run(evidence_capture_adapter, _cd_result(brain))
    assert bridge.drain_markers("hs1") == [bridge.CWD_WRITE_FAILED]


def test_ticket_gate_judges_a_relative_path_in_every_folder_and_demands_once(hermes, monkeypatch, tmp_path):
    from tickets import pretooluse_gate
    proj = tmp_path / "proj"
    proj.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setattr(pretooluse_gate, "_managed_roots", lambda: [proj])
    monkeypatch.setattr(pretooluse_gate, "_has_session_ticket", lambda start: [])
    write = _tool_call("write_file", {"path": "a.py", "content": "x"}, cwd=str(outside))
    assert hermes.run(ticket_gate_adapter, write) == (0, None)                     # outside the managed roots
    hermes.run(evidence_capture_adapter, _cd_result(outside / "sub"))              # a stale copy, also outside
    _state_db([("hs1", None, str(proj))])                                          # the real workspace
    rc, out = hermes.run(ticket_gate_adapter, write)
    assert out["action"] == "block" and out["message"].count("<ticket-gate>") == 1
    assert out["message"].endswith(f"(judged in {proj})")
    assert hermes.run(ticket_gate_adapter, write) == (0, None)                     # once per session
    events = [e for e in hermes_events(hermes.tmp, "ticket_gate") if e[0] == "fired"]
    assert events == [("fired", "no-session-ticket")]


def test_ticket_gate_runs_once_for_an_absolute_path(hermes, no_session_ticket, elsewhere):
    hermes.run(evidence_capture_adapter, _cd_result(elsewhere))
    hermes.calls.clear()
    hermes.run(ticket_gate_adapter, _tool_call("write_file", {"path": str(no_session_ticket)}, cwd="/start"))
    assert [c[0] for c in hermes.calls] == ["tickets/pretooluse_gate.py"]


def hermes_events(tmp, hook):
    import sqlite3
    con = sqlite3.connect(tmp / "hooks.db")
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook = ? ORDER BY id", (hook,)).fetchall()
    con.close()
    return [tuple(r) for r in rows]


# ---------------------------------------------------------------- Hermes worktrees, TERMINAL_CWD, no folder (fix round 3)

def _git(*args, cwd):
    import subprocess
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True)


@pytest.fixture
def brain_repo(tmp_path, monkeypatch):
    """A real git checkout push_guard takes for the brain, on develop (a branch the
    brain pushes), with its real current-branch lookup."""
    import pip_guard
    import push_guard
    repo = tmp_path / "brainrepo"
    repo.mkdir()
    _git("init", "-q", "-b", "develop", cwd=repo)
    _git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init", cwd=repo)
    monkeypatch.setattr(push_guard, "_REPO_ROOT", repo)
    monkeypatch.setattr(push_guard, "_registered_projects", lambda: [])
    monkeypatch.setattr(pip_guard, "_REPO_ROOT", repo)
    monkeypatch.chdir(repo)   # Hermes launched in the brain: the payload cwd and the process folder
    return repo


def _hermes_worktree(repo, name, branch):
    _git("worktree", "add", "-q", "-b", branch, str(repo / ".worktrees" / name), cwd=repo)
    return repo / ".worktrees" / name


def _push_head(cwd, session="hs1"):
    return _tool_call("terminal", {"command": "git push origin HEAD"}, cwd=str(cwd), session=session)


def test_a_subagent_in_an_isolated_worktree_is_judged_there(hermes, brain_repo):
    """Worktree isolation: the child runs in <repo>/.worktrees/subagent-<id> on its own
    branch; `git push origin HEAD` from there publishes that brain branch."""
    _state_db([("child1", "hs1", None), ("hs1", None, None)])
    assert hermes.run(push_guard_adapter, _push_head(brain_repo, session="child1")) == (0, None)   # develop
    wt = _hermes_worktree(brain_repo, "subagent-abc", "hermes-subagent/subagent-abc")
    rc, out = hermes.run(push_guard_adapter, _push_head(brain_repo, session="child1"))
    assert out["action"] == "block" and "hermes-subagent/subagent-abc" in out["message"]
    assert out["message"].endswith(f"(judged in {wt.resolve()})")


def test_hermes_w_terminal_cwd_is_judged(hermes, brain_repo, monkeypatch):
    """`hermes -w`: TERMINAL_CWD points at a new worktree; the process stays in the repo root."""
    wt = _hermes_worktree(brain_repo, "hermes-1a2b", "hermes/hermes-1a2b")
    monkeypatch.setenv("TERMINAL_CWD", str(wt))
    rc, out = hermes.run(push_guard_adapter, _push_head(brain_repo))
    assert out["action"] == "block" and "hermes/hermes-1a2b" in out["message"]
    assert _judged(hermes) == [str(wt)] and out["message"].endswith(f"(judged in {wt})")
    monkeypatch.delenv("TERMINAL_CWD")
    hermes.calls.clear()
    hermes.run(push_guard_adapter, _push_head(brain_repo))                        # found as a Hermes worktree too
    assert _judged(hermes) == [str(brain_repo), str(wt.resolve())]


def test_terminal_cwd_outside_any_worktree_is_judged(hermes, brain, elsewhere, monkeypatch):
    monkeypatch.setenv("TERMINAL_CWD", str(brain))     # terminal.cwd set to the brain
    rc, out = hermes.run(push_guard_adapter, _push(elsewhere))
    assert out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")


def test_a_stale_hermes_worktree_blocks_a_push_of_head_in_the_root(hermes, brain_repo):
    """The accepted cost of judging every Hermes worktree: a push of HEAD from the
    brain's develop is refused while a hermes worktree of the brain exists."""
    _hermes_worktree(brain_repo, "hermes-old", "hermes/hermes-old")
    rc, out = hermes.run(push_guard_adapter, _push_head(brain_repo))
    assert out["action"] == "block" and "hermes/hermes-old" in out["message"]
    explicit = _tool_call("terminal", {"command": "git push origin develop"}, cwd=str(brain_repo))
    assert hermes.run(push_guard_adapter, explicit) == (0, None)                  # a named ref is unaffected


def test_worktrees_are_listed_once_per_repo(hermes, brain_repo, monkeypatch):
    import subprocess
    wt = _hermes_worktree(brain_repo, "subagent-x", "hermes-subagent/x")
    (brain_repo / "sub").mkdir()
    other = brain_repo.parent / "notarepo"
    other.mkdir()
    listed = []
    real_run = subprocess.run

    def counting(cmd, *a, **k):
        if "worktree" in cmd:
            listed.append(cmd)
        return real_run(cmd, *a, **k)
    monkeypatch.setattr(bridge.subprocess, "run", counting)
    folders = [str(brain_repo), str(brain_repo / "sub"), str(wt), str(other)]
    assert bridge.hermes_worktrees(folders) == [str(wt.resolve())]
    assert len(listed) == 1


def test_an_unreadable_state_db_is_reported_once(hermes):
    import os
    import sqlite3
    home = Path(os.environ["HERMES_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home / "state.db")
    con.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY)")   # another Hermes version: no such columns
    con.commit()
    con.close()
    call = _tool_call("terminal", {"command": "ls"}, cwd="/start")
    assert bridge.command_cwds(call)[0] == "/start"
    bridge.command_cwds(call)
    markers = bridge.drain_markers("hs1")
    assert len(markers) == 1 and markers[0].startswith("[hermes-bridge degraded: Hermes state.db unreadable")


def test_an_unreadable_process_folder_is_skipped_not_the_guard(hermes, brain, monkeypatch):
    def gone():
        raise FileNotFoundError("deleted")
    monkeypatch.setattr(bridge.os, "getcwd", gone)
    rc, out = hermes.run(push_guard_adapter, _push(brain))
    assert out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")


def test_no_folder_at_all_fails_closed_for_what_each_guard_judges(hermes, monkeypatch, tmp_path):
    """With no folder known a guard refuses only a command its own parser would
    judge: push_guard a git push, pip_guard an install; `ls` passes both. The process folder is
    taken away at the bridge's seam (_process_cwd answers None for a deleted folder): a global
    os.getcwd patch would also break every Path.resolve() on Windows, which calls it."""
    from tickets import pretooluse_gate

    monkeypatch.setattr(bridge, "_process_cwd", lambda: None)
    refused = {push_guard_adapter: ("push_guard", "git status && git push origin feature-x"),
               pip_guard_adapter: ("pip_guard", "pip \\\n  install x")}
    for adapter, (name, command) in refused.items():
        rc, out = hermes.run(adapter, _tool_call("terminal", {"command": command}, cwd=""))
        assert out["action"] == "block"
        assert out["message"].startswith(f"Blocked by {name}: the folder this command runs in could not be determined")
    for adapter in refused:
        for command in ("ls", "echo push the button", "pip list", "uv --version", "echo git push"):
            assert hermes.run(adapter, _tool_call("terminal", {"command": command}, cwd="")) == (0, None), command
    assert hermes.run(push_guard_adapter, _tool_call("terminal", {"command": "pip install x"}, cwd="")) == (0, None)
    assert hermes.run(pip_guard_adapter, _tool_call("terminal", {"command": "git push"}, cwd="")) == (0, None)
    assert not [c for c in hermes.calls if c[0] in ("push_guard.py", "pip_guard.py")]   # judged nowhere
    monkeypatch.setattr(pretooluse_gate, "_managed_roots", lambda: [tmp_path])
    monkeypatch.setattr(pretooluse_gate, "_has_session_ticket", lambda start: [])
    rc, out = hermes.run(ticket_gate_adapter, _tool_call("write_file", {"path": str(tmp_path / "a.py")}, cwd=""))
    assert out["action"] == "block" and "<ticket-gate>" in out["message"]          # the gate's own demand, once
    assert "cwd" not in hermes.calls[-1][1]


@pytest.mark.parametrize("adapter,command", [(push_guard_adapter, "git push origin feature-x"),
                                             (pip_guard_adapter, "pip install x")])
def test_no_folder_and_no_guard_parser_still_fails_closed(hermes, monkeypatch, adapter, command):
    def gone():
        raise FileNotFoundError("deleted")
    monkeypatch.setattr(bridge.os, "getcwd", gone)
    monkeypatch.setattr(adapter, "brain_module", lambda name: None)
    rc, out = hermes.run(adapter, _tool_call("terminal", {"command": command}, cwd=""))
    assert out["action"] == "block" and "could not be determined" in out["message"]


# ---------------------------------------------------------------- linked worktrees, gone and detached trees (fix round 4)

def test_a_subagent_of_a_parent_in_a_linked_worktree_is_judged_there(hermes, tmp_path, monkeypatch):
    """Hermes runs in a linked worktree on a branch the guard allows; worktree
    isolation puts the child's tree under that linked tree's own .worktrees/
    (subagent_worktree.resolve_repo_root is the parent's toplevel). `git push
    origin HEAD` from the child would publish its hermes-subagent branch."""
    import push_guard
    main = tmp_path / "mainrepo"
    main.mkdir()
    _git("init", "-q", "-b", "work", cwd=main)
    _git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init", cwd=main)
    linked = tmp_path / "linked"
    _git("worktree", "add", "-q", "-b", "develop", str(linked), cwd=main)
    monkeypatch.setattr(push_guard, "_REPO_ROOT", linked)           # the guarded checkout is the linked tree
    monkeypatch.setattr(push_guard, "_registered_projects", lambda: [])
    monkeypatch.chdir(linked)
    _state_db([("child1", "hs1", None), ("hs1", None, None)])
    assert hermes.run(push_guard_adapter, _push_head(linked, session="child1")) == (0, None)   # develop
    wt = _hermes_worktree(linked, "subagent-x", "hermes-subagent/subagent-x")
    rc, out = hermes.run(push_guard_adapter, _push_head(linked, session="child1"))
    assert out["action"] == "block" and "hermes-subagent/subagent-x" in out["message"]
    assert out["message"].endswith(f"(judged in {wt.resolve()})")
    assert bridge.hermes_worktrees([str(main)]) == [str(wt.resolve())]           # from the main checkout too


def test_a_hermes_worktree_whose_folder_is_gone_is_not_judged(hermes, brain_repo):
    """`rm -rf .worktrees/subagent-x` without `git worktree remove`: git keeps the
    entry (prunable); a push of HEAD from the brain's develop is not refused for it."""
    import shutil
    wt = _hermes_worktree(brain_repo, "subagent-gone", "hermes-subagent/gone")
    shutil.rmtree(wt)
    assert hermes.run(push_guard_adapter, _push_head(brain_repo)) == (0, None)
    assert _judged(hermes) == [str(brain_repo)]


def test_a_detached_hermes_worktree_is_judged_only_when_another_candidate_names_it(hermes, brain_repo, monkeypatch):
    _git("worktree", "add", "-q", "--detach", str(brain_repo / ".worktrees" / "subagent-det"), cwd=brain_repo)
    wt = brain_repo / ".worktrees" / "subagent-det"
    assert hermes.run(push_guard_adapter, _push_head(brain_repo)) == (0, None)
    assert _judged(hermes) == [str(brain_repo)]
    monkeypatch.setenv("TERMINAL_CWD", str(wt))                    # commands start in the detached tree
    rc, out = hermes.run(push_guard_adapter, _push_head(brain_repo))
    assert out["action"] == "block" and out["message"].endswith(f"(judged in {wt})")


def test_ticket_gate_does_not_judge_the_hermes_worktrees(hermes, brain_repo, monkeypatch, tmp_path):
    from tickets import pretooluse_gate
    _hermes_worktree(brain_repo, "subagent-x", "hermes-subagent/x")
    elsewhere = tmp_path / "managed"
    elsewhere.mkdir()
    monkeypatch.setattr(pretooluse_gate, "_managed_roots", lambda: [elsewhere])   # every folder is outside
    monkeypatch.setattr(pretooluse_gate, "_has_session_ticket", lambda start: [])
    hermes.run(evidence_capture_adapter, _cd_result(brain_repo / "sub"))
    assert hermes.run(ticket_gate_adapter, _tool_call("write_file", {"path": "a.py"}, cwd=str(brain_repo))) == (0, None)
    judged = [c[1].get("cwd") for c in hermes.calls if c[0] == "tickets/pretooluse_gate.py"]
    assert judged == [str(brain_repo / "sub"), str(brain_repo)]


# ---------------------------------------------------------------- recent turns (piece 3)

import os  # noqa: E402
import sqlite3  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

PROMPT_NOW = "so which of the two caches should we keep"
HISTORY = [
    {"role": "system", "content": "you are hermes", "timestamp": 1786259000.0},
    {"role": "user", "content": "why does the lighthouse importer stall", "timestamp": 1786259381.5},
    {"role": "assistant", "content": None, "timestamp": 1786259382.0,
     "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "terminal", "arguments": "{}"}}]},
    {"role": "tool", "tool_call_id": "c1", "content": "{\"output\": \"zeppelin\", \"exit_code\": 0}",
     "timestamp": 1786259383.0},
    {"role": "assistant", "timestamp": 1786259390.0,
     "content": [{"type": "text", "text": "The importer waits on the tarball cache."},
                 {"type": "image_url", "image_url": {"url": "data:..."}},
                 {"type": "text", "text": "A second cache sits in memcached."}]},
    {"role": "user", "content": PROMPT_NOW},          # the current prompt, no timestamp
]


def _history_turn(history=HISTORY, message=PROMPT_NOW, session="hs1"):
    payload = _turn(message, session=session)
    payload["extra"]["conversation_history"] = history
    return payload


def test_history_becomes_a_transcript_record_turn_reads(hermes):
    from memory import memory_tree
    path = bridge.write_transcript(_history_turn())
    assert path == str(hermes.tmp / "transcripts" / "hs1.jsonl")
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    turns = [memory_tree.record_turn(json.loads(ln)) for ln in lines]
    assert [(t["role"], t["text"]) for t in turns] == [
        ("user", "why does the lighthouse importer stall"),
        ("assistant", "The importer waits on the tarball cache.\nA second cache sits in memcached."),
        ("user", PROMPT_NOW)]   # system, tool and the tool-call-only assistant message left out
    assert turns[0]["timestamp"] == "2026-08-09T07:09:41.500Z"
    assert turns[2]["timestamp"] == turns[1]["timestamp"] == "2026-08-09T07:09:50.000Z"   # no time: the one before
    first = json.loads(lines[0])
    assert first["type"] == "user" and first["message"]["role"] == "user" and "isSidechain" not in first
    # the recall's live turns: newest first, the prompt itself left out
    assert memory_tree.live_turns(path, PROMPT_NOW, limit=3) == [
        "The importer waits on the tarball cache.\nA second cache sits in memcached.",
        "why does the lighthouse importer stall"]


def test_transcript_keeps_the_last_20_turns_and_is_replaced_whole(hermes):
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"turn number {i}",
                "timestamp": 1786259000.0 + i} for i in range(30)]
    path = Path(bridge.write_transcript(_history_turn(history)))
    texts = [json.loads(ln)["message"]["content"] for ln in path.read_text(encoding="utf-8").splitlines()]
    assert texts == [f"turn number {i}" for i in range(10, 30)]
    bridge.write_transcript(_history_turn(history[:2]))
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2
    assert [p.name for p in path.parent.iterdir()] == ["hs1.jsonl"]   # no temp file left


def test_no_text_turn_writes_no_transcript(hermes):
    assert bridge.write_transcript(_turn()) is None                          # empty history
    assert bridge.write_transcript(_history_turn(HISTORY[2:4])) is None       # tool call and result only
    assert not (hermes.tmp / "transcripts").exists()


def test_transcript_file_name_is_the_sanitised_session(hermes):
    path = bridge.write_transcript(_history_turn(session="../a b:c" + "x" * 80))
    assert Path(path).name == ("___a_b_c" + "x" * 56) + ".jsonl"
    assert Path(path).parent == hermes.tmp / "transcripts"


def test_transcripts_older_than_7_days_are_deleted_on_a_write(hermes):
    folder = hermes.tmp / "transcripts"
    folder.mkdir()
    old, fresh, stray = folder / "old.jsonl", folder / "fresh.jsonl", folder / "x.jsonl.99.tmp"
    for f in (old, fresh, stray):
        f.write_text("{}\n", encoding="utf-8")
    eight_days = time.time() - 8 * 86400
    os.utime(old, (eight_days, eight_days))
    os.utime(stray, (eight_days, eight_days))
    bridge.write_transcript(_history_turn())
    assert sorted(p.name for p in folder.iterdir()) == ["fresh.jsonl", "hs1.jsonl"]


def test_an_unwritable_transcript_folder_fails_open(hermes, monkeypatch):
    blocker = hermes.tmp / "blocker"
    blocker.write_text("a file, not a folder", encoding="utf-8")
    monkeypatch.setattr(bridge, "TRANSCRIPT_DIR", blocker / "transcripts")
    assert bridge.write_transcript(_history_turn()) is None
    hermes.stubs["memory/memory_recall.py"] = {}
    assert hermes.run(memory_recall_adapter, _history_turn()) == (0, None)
    assert "transcript_path" not in hermes.calls[-1][1]


@pytest.mark.parametrize("adapter, script", [(memory_recall_adapter, "memory/memory_recall.py"),
                                             (protocol_gate_adapter, "memory/protocol_gate.py")])
def test_the_pre_llm_call_adapters_pass_the_transcript(hermes, adapter, script):
    hermes.run(adapter, _history_turn())
    (called, payload, _), = [c for c in hermes.calls if c[0] == script]
    assert payload == {"session_id": "hs1", "prompt": PROMPT_NOW,
                       "transcript_path": str(hermes.tmp / "transcripts" / "hs1.jsonl")}
    hermes.run(adapter, _turn())                      # nothing to read: no path, as before
    assert "transcript_path" not in hermes.calls[-1][1]


def test_memory_recall_weighs_the_turns_from_the_hermes_history(hermes, monkeypatch, mem_db):
    """End to end: the real memory_recall hook, run by the adapter, reads its last
    turns from the transcript the bridge wrote; its logged situation carries them."""
    from memory import memory_recall
    monkeypatch.setitem(REAL_SCRIPTS, "memory/memory_recall.py", "memory.memory_recall")
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: None)
    mem_db.add_entry("The release notes live in the wiki.", entry_type="fact", importance=7,
                     scope="simplex_mind")
    hermes.run(memory_recall_adapter, _history_turn())
    con = sqlite3.connect(hermes.tmp / "hooks.db")
    rows = con.execute("SELECT transcript_path, situation_terms FROM recall_log").fetchall()
    con.close()
    (path, terms), = rows
    assert path == str(hermes.tmp / "transcripts" / "hs1.jsonl")
    sources = {term: source for term, _, source in json.loads(terms)}
    assert sources.get("tarball") == "turn1" and sources.get("lighthouse") == "turn2"
    assert "zeppelin" not in sources                                     # tool output is not a turn


# ---------------------------------------------------------------- ingest after every turn

def _end_of_turn(session="hs1"):
    return {"hook_event_name": "on_session_end", "tool_name": None, "tool_input": None,
            "session_id": session, "cwd": "", "profile": "default",
            "extra": {"task_id": "t1", "turn_id": "u1", "completed": True, "failed": False,
                      "interrupted": False, "turn_exit_reason": "text_response", "model": "m"}}


@pytest.fixture
def ingest(hermes, monkeypatch):
    """ingest_adapter with its lock in tmp and the ingest recorded instead of run."""
    monkeypatch.setattr(ingest_adapter, "INGEST_LOCK", hermes.tmp / "lock" / "ingest.lock")
    runs = []
    monkeypatch.setattr(ingest_adapter, "run_script",
                        lambda script, payload, timeout=25, args=(): runs.append((script, timeout, tuple(args))) or {})
    return runs


def test_ingest_adapter_runs_the_hermes_ingest_once_per_turn(hermes, ingest):
    assert hermes.run(ingest_adapter, _end_of_turn()) == (0, None)
    assert ingest == [("conversation/conversation_ingest.py", 25, ("--source", "hermes", "--log"))]
    hermes.run(ingest_adapter, _end_of_turn())
    assert len(ingest) == 2                                    # the lock was released after the run


def test_ingest_adapter_skips_while_another_run_holds_the_lock(hermes, ingest):
    lock = ingest_adapter.INGEST_LOCK
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); import ingest_adapter as a; from pathlib import Path\n"
         "a.INGEST_LOCK = Path(sys.argv[2])\n"
         "with a.ingest_lock() as held:\n"
         "    print('held' if held else 'not held', flush=True); sys.stdin.read()",
         str(Path(ingest_adapter.__file__).parent), str(lock)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        assert hermes.run(ingest_adapter, _end_of_turn()) == (0, None)
        assert ingest == []                                    # skipped: another process holds the lock
    finally:
        holder.communicate("", timeout=30)
    hermes.run(ingest_adapter, _end_of_turn())
    assert len(ingest) == 1                                    # the holder is gone: runs again


def test_ingest_adapter_fails_open(hermes, monkeypatch, ingest):
    blocker = hermes.tmp / "blocker"
    blocker.write_text("a file, not a folder", encoding="utf-8")
    monkeypatch.setattr(ingest_adapter, "INGEST_LOCK", blocker / "ingest.lock")
    assert hermes.run(ingest_adapter, _end_of_turn()) == (0, None)
    assert ingest == []


def test_the_current_turn_is_written_with_the_clean_prompt(hermes):
    """Hermes appends the turn's API form (here a voice prefix); the record carries
    extra.user_message, so the recall recognises the prompt and skips it."""
    from memory import memory_tree
    history = HISTORY[:-1] + [{"role": "user", "content": "[voice input, keep it short] " + PROMPT_NOW}]
    path = bridge.write_transcript(_history_turn(history))
    last = json.loads(Path(path).read_text(encoding="utf-8").splitlines()[-1])
    assert last["message"]["content"] == PROMPT_NOW
    assert memory_tree.live_turns(path, PROMPT_NOW, limit=2) == [
        "The importer waits on the tarball cache.\nA second cache sits in memcached.",
        "why does the lighthouse importer stall"]
    payload = _history_turn(history, message="")                       # no prompt: the record is left out
    lines = Path(bridge.write_transcript(payload)).read_text(encoding="utf-8").splitlines()
    assert [json.loads(ln)["message"]["content"] for ln in lines][-1].startswith("The importer")


@pytest.mark.parametrize("injected", [
    "<memory-context>\n[System note: The following is recalled memory context ...]\n</memory-context>",
    "[memory-recall: SIMP-M-D1-001 topic]\n<memory-recall> Facts recalled from memory.db ...",
    "[protocol-gate degraded: cadence check failed (OperationalError) — run doctor.py]",
    "[plugin hook output truncated — 90,000 chars; full content saved to /x.txt]",
])
def test_context_hermes_kept_on_a_multimodal_turn_is_not_user_text(hermes, injected):
    history = [{"role": "user", "timestamp": 1786259381.5,
                "content": [{"type": "text", "text": "what is in this picture"},
                            {"type": "image_url", "image_url": {"url": "data:..."}},
                            {"type": "text", "text": injected}]},
               {"role": "assistant", "content": "A lighthouse.", "timestamp": 1786259390.0},
               {"role": "user", "content": PROMPT_NOW}]
    path = bridge.write_transcript(_history_turn(history))
    first = json.loads(Path(path).read_text(encoding="utf-8").splitlines()[0])
    assert first["message"]["content"] == "what is in this picture"


@pytest.mark.parametrize("injected", [
    "<memory-audit-status> Memory Audit is ON for this session.\nResponse Summary footer line: memory audit: ON (1/2 simplex_mind, 1/2 total unreviewed)\n</memory-audit-status>",
    "<memory-audit-toggle> Memory Audit is now ON for this session. </memory-audit-toggle>",
    "<memory-audit> Memory Audit is ON for this session.\n</memory-audit>",
    "<reading-step> Before the first change this message leads to: write a note. </reading-step>",
])
def test_memory_audit_and_reading_step_tags_stripped_from_multimodal_turn(hermes, injected):
    history = [{"role": "user", "timestamp": 1786259381.5,
                "content": [{"type": "text", "text": "describe this screenshot"},
                            {"type": "image_url", "image_url": {"url": "data:..."}},
                            {"type": "text", "text": injected}]},
               {"role": "assistant", "content": "A dashboard table.", "timestamp": 1786259390.0},
               {"role": "user", "content": PROMPT_NOW}]
    path = bridge.write_transcript(_history_turn(history))
    first = json.loads(Path(path).read_text(encoding="utf-8").splitlines()[0])
    assert first["message"]["content"] == "describe this screenshot"


def test_a_users_own_last_text_part_is_kept(hermes):
    content = [{"type": "image_url", "image_url": {"url": "data:..."}},
               {"type": "text", "text": "[urgent] what is in this picture"}]
    assert bridge._history_text(content, "user") == "[urgent] what is in this picture"
    assert bridge._history_text([{"type": "text", "text": "[todo: x] alone"}], "user") == "[todo: x] alone"
    assert bridge._history_text(content[:1] + [{"type": "text", "text": "[memory-recall: x]"}],
                                "assistant") == "[memory-recall: x]"   # only a user turn carries it


# ---------------------------------------------------------------- Hermes v0.22.7 (SIMP-D1-247)
# Hermes caps every hook callback at plugins.hook_callback_timeout (30 s) and turns a
# pre_tool_call past it into a block that repeats for 60 s, so the guards answer inside
# bridge.GUARD_BUDGET_S. The digest reaches a resumed session (is_first_turn false) once,
# with its greeting once and under the 10,000-character spill limit.

_REAL_RUN_SCRIPT = bridge.run_script   # bound at import, before any fixture replaces it


class _Clock:
    """A fake time.monotonic for bridge.Budget: `now` moves only when a test moves it."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    c = _Clock()
    monkeypatch.setattr(bridge, "time", SimpleNamespace(monotonic=c.monotonic, time=time.time))
    return c


def test_each_run_gets_the_time_left_and_none_starts_short(hermes, brain, elsewhere, clock, monkeypatch):
    """Four folders, each run taking 7 s of a 20 s budget: 15, 13 and 6 s timeouts, then
    with -1 s left the fourth is not run and the push is refused naming the timeout."""
    seen = []

    def slow(script, payload, timeout=25, args=()):
        seen.append((payload["cwd"], timeout))
        clock.now += 7
        return {}
    monkeypatch.setattr(bridge, "run_script", slow)
    hermes.run(evidence_capture_adapter, _cd_result(brain / "sub"))
    call = _tool_call("terminal", {"command": "git push origin feature-x", "workdir": str(brain)},
                      cwd=str(elsewhere.parent))
    rc, out = hermes.run(push_guard_adapter, call)
    assert [t for _, t in seen] == [15, 13, 6]
    assert [c for c, _ in seen] == [str(brain), str(brain / "sub"), str(elsewhere.parent)]
    assert rc == 0 and out["action"] == "block"
    assert out["message"].startswith("Blocked by push_guard: out of time - the 20 s budget ran out before "
                                     f"{elsewhere} was judged (3 folder(s) judged, none refused)")
    assert "fail closed" in out["message"]


def test_a_push_guard_over_its_budget_blocks_in_time(hermes, elsewhere, monkeypatch, tmp_path):
    """The real run_script over a guard script that sleeps 10 s: the answer comes inside
    the budget (3 s here), a block that names the timeout."""
    root = tmp_path / "slowbrain"
    folder = root / "src" / "utils" / "agent_skills"
    folder.mkdir(parents=True)
    (folder / "push_guard.py").write_text("import time\ntime.sleep(10)\n", encoding="utf-8")
    monkeypatch.setattr(bridge, "REPO_ROOT", root)
    monkeypatch.setattr(bridge, "run_script", _REAL_RUN_SCRIPT)
    monkeypatch.setattr(bridge, "GUARD_BUDGET_S", 3)
    start = time.monotonic()
    rc, out = hermes.run(push_guard_adapter, _push(elsewhere))
    elapsed = time.monotonic() - start
    assert out["action"] == "block" and "out of time - the 3 s budget ran out" in out["message"]
    assert elapsed < 8, elapsed                            # well before the script's 10 s


def test_out_of_time_passes_a_command_the_guard_would_not_judge(hermes, brain, monkeypatch):
    monkeypatch.setattr(bridge, "run_script", lambda *a, **k: {bridge.TIMED_OUT: True})
    assert hermes.run(pip_guard_adapter, _tool_call("terminal", {"command": "ls"}, cwd=str(brain))) == (0, None)
    rc, out = hermes.run(pip_guard_adapter, _tool_call("terminal", {"command": "pip install x"}, cwd=str(brain)))
    assert out["action"] == "block" and out["message"].startswith("Blocked by pip_guard: out of time")


def test_the_worktrees_are_listed_last_once_and_inside_the_budget(hermes, brain_repo, monkeypatch):
    import subprocess
    _hermes_worktree(brain_repo, "subagent-x", "hermes-subagent/x")
    listed = []
    real_run = subprocess.run

    def stuck_git(cmd, *a, **k):
        if "worktree" in cmd:
            listed.append(k.get("timeout"))
            raise subprocess.TimeoutExpired(cmd, k.get("timeout"))
        return real_run(cmd, *a, **k)
    monkeypatch.setattr(bridge.subprocess, "run", stuck_git)
    assert hermes.run(push_guard_adapter, _tool_call("terminal", {"command": "git status"},
                                                     cwd=str(brain_repo))) == (0, None)
    assert listed == []                                  # a command the guard skips lists nothing
    hermes.calls.clear()
    rc, out = hermes.run(push_guard_adapter, _push_head(brain_repo))
    assert _judged(hermes) == [str(brain_repo)]           # the folders first, then the listing
    assert len(listed) == 1 and 0 < listed[0] <= bridge.GUARD_LIST_S
    assert out["action"] == "block"
    assert f"ran out before the Hermes worktrees of {brain_repo.resolve()} was judged" in out["message"]


def test_the_ticket_gate_out_of_time_lets_the_edit_through_and_says_so_once(hermes, no_session_ticket, monkeypatch):
    calls = []

    def stuck(script, payload, timeout=25, args=()):
        calls.append(timeout)
        return {bridge.TIMED_OUT: True}
    monkeypatch.setattr(ticket_gate_adapter, "run_script", stuck)
    call = _tool_call("write_file", {"path": str(no_session_ticket), "content": "x"})
    assert hermes.run(ticket_gate_adapter, call) == (0, None)
    assert hermes.run(ticket_gate_adapter, call) == (0, None)
    assert calls and all(0 < t <= bridge.GUARD_RUN_S for t in calls)
    assert bridge.drain_markers("hs1") == [ticket_gate_adapter.OUT_OF_TIME]


def test_the_ticket_gate_starts_no_run_with_the_budget_spent(hermes, no_session_ticket, clock, monkeypatch):
    monkeypatch.setattr(bridge, "GUARD_BUDGET_S", 1)        # under GUARD_MIN_START_S from the start
    assert hermes.run(ticket_gate_adapter, _tool_call("write_file", {"path": str(no_session_ticket)})) == (0, None)
    assert hermes.calls == []
    assert bridge.drain_markers("hs1") == [ticket_gate_adapter.OUT_OF_TIME]


def test_the_ticket_gate_expands_a_home_path(hermes, monkeypatch, tmp_path, elsewhere):
    """F18: write_file on ~/proj/a.py was judged as a relative path in each folder and skipped."""
    from tickets import pretooluse_gate
    home = tmp_path / "home"
    (home / "proj").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setattr(pretooluse_gate, "_managed_roots", lambda: [home / "proj"])
    monkeypatch.setattr(pretooluse_gate, "_has_session_ticket", lambda start: [])
    rc, out = hermes.run(ticket_gate_adapter, _tool_call("write_file", {"path": "~/proj/a.py"}, cwd=str(elsewhere)))
    assert out is not None and out["action"] == "block" and "<ticket-gate>" in out["message"]
    assert hermes.calls[-1][1]["tool_input"]["file_path"] == str(home / "proj" / "a.py")


# -- the digest

DIGEST_REF_MARKER = "[ref-file: /p/ref.md injected — 3 lines]"
DIGEST_TEXT = ("# Session Digest — 2026-11-15 10:00\nBranch: `develop`\n\n"
               "## Latest tickets (simplex_mind)\n  1. SIMP-D1-001 · open · A ticket\n     its brief\n\n"
               "## Tickets\nOpen: 1\n\n## Project Ref File\n"
               f"{DIGEST_REF_MARKER} These are the active project's standing instructions.\n")


def _digest_answer(marker=DIGEST_REF_MARKER, text=DIGEST_TEXT):
    """session_digest.py --hook's shape: the greeting, its marker last, in systemMessage."""
    greeting = "Latest tickets (simplex_mind):\n  1. SIMP-D1-001 · open · A ticket\n     its brief"
    return {"systemMessage": f"{greeting}\n{marker}",
            "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}


def _digest_runs(hermes):
    return [c for c in hermes.calls if c[0] == "memory/session_digest.py"]


def test_a_resumed_session_gets_the_digest_once(hermes):
    hermes.stubs["memory/session_digest.py"] = _digest_answer()
    rc, out = hermes.run(session_digest_adapter, _turn(first=False))      # resumed: prior history
    assert out == {"context": DIGEST_TEXT}
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)
    assert hermes.run(session_digest_adapter, _turn(first=True)) == (0, None)   # recorded: never twice
    assert len(_digest_runs(hermes)) == 1
    rc, out = hermes.run(session_digest_adapter, _turn(first=False, session="hs2"))
    assert out == {"context": DIGEST_TEXT}                                   # another session: its own


def test_the_digest_greeting_shows_once_and_other_markers_stay(hermes):
    hermes.stubs["memory/session_digest.py"] = _digest_answer()
    rc, out = hermes.run(session_digest_adapter, _turn(first=True))
    assert out["context"].count("Latest tickets") == 1 and out["context"].count(DIGEST_REF_MARKER) == 1
    missing = "[ref-file MISSING: /p/ref.md — run doctor.py]"
    hermes.stubs["memory/session_digest.py"] = _digest_answer(marker=missing)
    rc, out = hermes.run(session_digest_adapter, _turn(first=True, session="hs2"))
    assert out == {"context": f"{missing}\n{DIGEST_TEXT}"}


def test_a_session_with_no_id_or_no_record_falls_back_to_the_first_turn(hermes, monkeypatch):
    hermes.stubs["memory/session_digest.py"] = _digest_answer()
    assert hermes.run(session_digest_adapter, _turn(first=False, session=None)) == (0, None)
    assert _digest_runs(hermes) == []
    assert hermes.run(session_digest_adapter, _turn(first=True, session=None))[1] == {"context": DIGEST_TEXT}
    real = bridge.hook_state.set_state
    monkeypatch.setattr(bridge.hook_state, "set_state",
                        lambda hook, sid, state: False if hook == session_digest_adapter.DIGEST_HOOK
                        else real(hook, sid, state))
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)   # unrecorded: could repeat
    assert hermes.run(session_digest_adapter, _turn(first=True))[1] == {"context": DIGEST_TEXT}
    assert session_digest_adapter.DIGEST_TIMEOUT_S < 30


def test_the_digest_stays_under_the_spill_limit(hermes):
    lines = bridge.SPILL_MAX_CHARS * 3 // 200                                  # about 1.5 times the limit
    long_text = "\n".join(f"line {n} " + "x" * 90 for n in range(lines))
    hermes.stubs["memory/session_digest.py"] = _digest_answer(marker="[ref-file: none — branch develop]",
                                                              text=long_text)
    rc, out = hermes.run(session_digest_adapter, _turn(first=True))
    ctx = out["context"]
    assert len(ctx) < bridge.SPILL_MAX_CHARS
    assert ctx.startswith("[ref-file: none — branch develop]\nline 0 ")
    assert ctx.endswith("\n" + bridge.DIGEST_CUT_NOTE) and "`simplex digest`" in bridge.DIGEST_CUT_NOTE
    assert bridge.digest_context(_digest_answer()) == DIGEST_TEXT                # under it: unchanged


@pytest.mark.parametrize("marker", ["[ref-file MISSING: /p/ref.md — run doctor.py]", DIGEST_REF_MARKER,
                                    "[ref-file: none — branch develop, no active project]"])
def test_the_digest_kept_on_a_multimodal_first_turn_is_not_user_text(hermes, marker):
    """F28: the digest's own context, as the adapter emits it, opening the part Hermes appends."""
    injected = bridge.digest_context(_digest_answer(marker=marker))
    history = [{"role": "user", "timestamp": 1786259381.5,
                "content": [{"type": "text", "text": "what is in this picture"},
                            {"type": "image_url", "image_url": {"url": "data:..."}},
                            {"type": "text", "text": injected}]},
               {"role": "assistant", "content": "A lighthouse.", "timestamp": 1786259390.0},
               {"role": "user", "content": PROMPT_NOW}]
    path = bridge.write_transcript(_history_turn(history))
    first = json.loads(Path(path).read_text(encoding="utf-8").splitlines()[0])
    assert first["message"]["content"] == "what is in this picture"


def test_a_multimodal_prompt_gives_its_text_and_an_image_placeholder(hermes):
    """F29: the list used to reach recall and the gate as its Python text, image data included."""
    parts = [{"type": "text", "text": "what is in this picture"},
             {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
             {"type": "input_image", "image_url": "data:image/png;base64,BBBB"},
             {"type": "text", "text": "and this one"}]
    payload = _turn(message=parts)
    assert bridge.hermes_prompt(payload) == "what is in this picture\n[image]\n[image]\nand this one"
    hermes.run(protocol_gate_adapter, payload)
    hermes.run(memory_recall_adapter, payload)
    prompts = [c[1]["prompt"] for c in hermes.calls]
    assert len(prompts) == 2 and all("base64" not in p and p.endswith("and this one") for p in prompts)
    payload["extra"]["conversation_history"] = [{"role": "user", "content": parts}]
    last = json.loads(Path(bridge.write_transcript(payload)).read_text(encoding="utf-8").splitlines()[-1])
    assert last["message"]["content"] == bridge.hermes_prompt(payload)


# -- F12: a read_file range that covers the whole file is a whole read

def _read(path, result, **args):
    return _tool_call("read_file", {"path": str(path), **args}, event="post_tool_call", result=json.dumps(result))


def _ref_read_at(sid="hs1"):
    return (hook_state.get_state(hook_state.REF_FILE_HOOK, sid) or {}).get("read_at")


@pytest.mark.parametrize("args,result,whole", [
    ({"offset": 1, "limit": 500}, {"content": "...", "total_lines": 3, "truncated": False}, True),
    ({"limit": 3}, {"content": "...", "total_lines": 3, "truncated": False}, True),
    ({"limit": 2}, {"content": "...", "total_lines": 3, "truncated": True}, False),
    ({"offset": 2, "limit": 500}, {"content": "...", "total_lines": 3, "truncated": False}, False),
    ({}, {"content": "...", "total_lines": 3000, "truncated": True, "next_offset": 2001}, False),  # alone: lines 1-2000
    ({}, {"content": "...", "total_lines": 3, "truncated": False}, True),
])
def test_a_read_file_range_counts_as_a_whole_read_only_when_it_held_the_file(hermes, tmp_path, args, result, whole):
    ref = tmp_path / "ref.md"
    ref.write_text("a\nb\nc\n", encoding="utf-8")
    hook_state.set_state(hook_state.REF_FILE_HOOK, "hs1", {"mode": "read", "path": str(ref), "read_at": None})
    hermes.run(evidence_capture_adapter, _read(ref, result, **args))
    assert bool(_ref_read_at()) is whole


def test_a_read_file_result_that_says_nothing_leaves_the_range_as_it_was():
    from evidence_capture_adapter import whole_read_args
    args = {"path": "/p", "offset": 1, "limit": 500}
    assert whole_read_args(args, "File unchanged since last read") == args
    assert whole_read_args(args, {"error": "File not found: /p"}) == args


# -- fix round 1: reads that together cover the file, the digest's record, a ~ workdir

def _big_read(path, offset=None, limit=None, total=3000, next_offset=None, truncated=True, session="hs1"):
    """A read_file post_tool_call as Hermes answers it: the content's `N|` gutter holds
    the lines it returned (limit clamped to 2000, or the char budget's next_offset)."""
    args = {k: v for k, v in (("offset", offset), ("limit", limit)) if v is not None}
    start = offset or 1
    end = next_offset - 1 if next_offset else (total if not truncated else start + min(limit or 2000, 2000) - 1)
    content = "\n".join(f"{n}|x" for n in range(start, min(end, total) + 1))
    result = {"content": content, "total_lines": total, "truncated": truncated}
    if next_offset is not None:
        result["next_offset"] = next_offset
    return _tool_call("read_file", {"path": str(path), **args}, event="post_tool_call",
                      session=session, result=json.dumps(result))


@pytest.fixture
def big_ref(hermes, tmp_path):
    ref = tmp_path / "big.md"
    ref.write_text("x\n" * 3000, encoding="utf-8")
    hook_state.set_state(hook_state.REF_FILE_HOOK, "hs1", {"mode": "read", "path": str(ref), "read_at": None})
    return ref


def test_a_truncated_read_and_its_continuation_together_are_a_whole_read(hermes, big_ref):
    """A ref file over Hermes's char budget: no-limit read gives lines 1-1309 (next_offset
    1310), the next read the rest. Together they cover every line."""
    hermes.run(evidence_capture_adapter, _big_read(big_ref, next_offset=1310))
    assert not _ref_read_at()
    hermes.run(evidence_capture_adapter, _big_read(big_ref, offset=1310, truncated=False))
    assert _ref_read_at()


def test_ranges_in_any_order_count_once_they_cover_the_file(hermes, big_ref):
    hermes.run(evidence_capture_adapter, _big_read(big_ref, offset=2001, limit=2000, truncated=False))
    hermes.run(evidence_capture_adapter, _big_read(big_ref, offset=1001, limit=500))   # 1001-1500
    assert not _ref_read_at()
    hermes.run(evidence_capture_adapter, _big_read(big_ref, offset=1, limit=1000))     # 1-1000: 1501-2000 missing
    assert not _ref_read_at()
    hermes.run(evidence_capture_adapter, _big_read(big_ref, offset=1501, limit=500))
    assert _ref_read_at()


def test_reads_of_another_session_or_a_changed_file_do_not_add_up(hermes, big_ref):
    hermes.run(evidence_capture_adapter, _big_read(big_ref, next_offset=2001, session="other"))
    hermes.run(evidence_capture_adapter, _big_read(big_ref, offset=2001, truncated=False))
    assert not _ref_read_at()                                    # lines 1-2000 were read by another session
    hermes.run(evidence_capture_adapter, _big_read(big_ref, next_offset=2001, total=2999))
    hermes.run(evidence_capture_adapter, _big_read(big_ref, offset=2001, truncated=False))
    assert not _ref_read_at()                                    # the file changed length in between
    hermes.run(evidence_capture_adapter, _big_read(big_ref, next_offset=2001))
    assert _ref_read_at()


def test_a_failed_digest_record_read_shows_no_digest(hermes, monkeypatch):
    hermes.stubs["memory/session_digest.py"] = _digest_answer()

    def locked():
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(bridge.hook_state, "get_connection", locked)
    assert hermes.run(session_digest_adapter, _turn(first=True)) == (0, None)
    assert _digest_runs(hermes) == []


def test_a_failed_digest_run_is_retried_once_more_not_every_prompt(hermes):
    hermes.stubs["memory/session_digest.py"] = {}              # a crash, or the 25 s timeout
    for _ in range(4):
        assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)
    assert len(_digest_runs(hermes)) == 2
    assert hermes.run(session_digest_adapter, _turn(first=False, session="hs3")) == (0, None)
    hermes.stubs["memory/session_digest.py"] = _digest_answer()
    assert hermes.run(session_digest_adapter, _turn(first=False, session="hs3")) == (0, {"context": DIGEST_TEXT})
    assert hermes.run(session_digest_adapter, _turn(first=False, session="hs3")) == (0, None)


def test_a_home_workdir_is_judged_expanded(hermes, brain, elsewhere, monkeypatch, tmp_path):
    """Hermes runs a `~/...` workdir in $HOME/... (tools/environments/base.py)."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    rc, out = hermes.run(push_guard_adapter, _push(elsewhere, workdir="~/brainroot"))
    assert out is not None and out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")
    rc, out = hermes.run(pip_guard_adapter, _tool_call("terminal", {"command": "pip install x", "workdir": "~/brainroot"},
                                                       cwd=str(elsewhere)))
    assert out is not None and out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")


# -- fix round 2: the range a read held comes from what it returned; an unknown ~user workdir

def _numbered(first, last):
    return "\n".join(f"{n}|x" for n in range(first, last + 1))


def test_a_clamped_limit_is_not_taken_for_lines_read(hermes, big_ref):
    """Hermes clamps limit to tool_output.max_lines (2000): limit=3000 of a 3000-line
    file returns lines 1-2000 with truncated true and no next_offset."""
    clamped = {"content": _numbered(1, 2000), "total_lines": 3000, "truncated": True}
    hermes.run(evidence_capture_adapter, _tool_call("read_file", {"path": str(big_ref), "limit": 3000},
                                                    event="post_tool_call", result=json.dumps(clamped)))
    assert not _ref_read_at()
    rest = {"content": _numbered(2001, 3000), "total_lines": 3000, "truncated": False}
    hermes.run(evidence_capture_adapter, _tool_call("read_file", {"path": str(big_ref), "offset": 2001},
                                                    event="post_tool_call", result=json.dumps(rest)))
    assert _ref_read_at()


def test_a_truncated_read_with_no_line_numbers_adds_nothing(hermes, big_ref):
    from evidence_capture_adapter import _read_range
    assert _read_range(1, {"limit": 3000}, {"content": "", "total_lines": 3000, "truncated": True}) is None
    assert _read_range(5, {}, {"content": _numbered(5, 900), "total_lines": 3000, "truncated": True}) == (5, 900)
    assert _read_range(1, {}, {"content": "...", "total_lines": 3000, "truncated": True,
                               "next_offset": 1310}) == (1, 1309)


def test_an_unknown_user_workdir_still_judges_the_other_folders(hermes, brain, elsewhere):
    rc, out = hermes.run(push_guard_adapter, _push(brain, workdir="~no-such-user-simp247/x"))
    assert out is not None and out["action"] == "block" and out["message"].endswith(f"(judged in {brain})")


def test_an_unknown_user_path_still_reaches_the_ticket_gate(hermes, no_session_ticket, monkeypatch, tmp_path):
    """POSIX cannot expand an unknown ~user: the path goes to the gate as given. Windows guesses a
    sibling of the user's profile folder (ntpath.expanduser), here a profile pinned under tmp_path."""
    expected = "~no-such-user-simp247/a.py"
    if os.name == "nt":
        monkeypatch.setenv("USERPROFILE", str(tmp_path / "users" / "me"))
        monkeypatch.setenv("USERNAME", "me")
        expected = str(tmp_path / "users" / "no-such-user-simp247" / "a.py")
    hermes.run(ticket_gate_adapter, _tool_call("write_file", {"path": "~no-such-user-simp247/a.py"}, cwd="/start"))
    runs = [c for c in hermes.calls if c[0] == "tickets/pretooluse_gate.py"]
    assert runs and all(c[1]["tool_input"]["file_path"] == expected for c in runs)


# ---------------------------------------------------------------- doctor line after a turn (SIMP-D1-256)

SANITISED = "hs:1/doc"   # a Hermes id the brain stores as hs_1_doc: gate, doctor_stop and the queue must agree


@pytest.fixture
def doctor_end(hermes, monkeypatch, fake_projects, on_branch):
    """doctor_stop.py run for real by the adapter, doctor.run_checks stubbed (the
    real checks never run here); a temp brain root for doctor_stop and the
    ticket gate. on_branch("develop") is a brain session, "alpha-branch" a project one."""
    import doctor
    import doctor_stop
    from tickets import pretooluse_gate
    brain = hermes.tmp / "brainroot"
    (brain / "src").mkdir(parents=True)
    monkeypatch.setattr(doctor_stop, "REPO_ROOT", brain)
    monkeypatch.setattr(pretooluse_gate, "_REPO_ROOT", brain)
    monkeypatch.setattr(pretooluse_gate, "_managed_roots", lambda: [])   # the flag is set before this test
    on_branch("develop")
    runs = []

    def fake_run_checks(root=None, skip=()):
        runs.append(root)
        return [{"name": "hooks", "level": doctor.OK, "detail": "", "remedy": ""},
                {"name": "venv", "level": doctor.WARN, "detail": "", "remedy": ""}]
    monkeypatch.setattr(doctor, "run_checks", fake_run_checks)
    return SimpleNamespace(brain=brain, runs=runs, on_branch=on_branch)


def test_doctor_line_is_queued_in_a_brain_session_and_shown_once(hermes, doctor_end, monkeypatch):
    answers = []
    stubbed = doctor_stop_adapter.run_script   # the fixture's: doctor_stop.py run in-process

    def recording(script, payload, timeout=25, args=()):
        answers.append(stubbed(script, payload, timeout, args))
        return answers[-1]
    monkeypatch.setattr(doctor_stop_adapter, "run_script", recording)
    assert hermes.run(doctor_stop_adapter, _end_of_turn(SANITISED)) == (0, None)   # nothing for Hermes to read
    script, payload, _ = hermes.calls[-1]
    assert (script, payload) == ("doctor_stop.py", {"session_id": SANITISED})
    assert answers == [{"systemMessage": "[doctor: healthy, 1 warning]"}] and len(doctor_end.runs) == 1
    rc, out = hermes.run(protocol_gate_adapter, _turn(session=SANITISED))   # protocol_gate.py stubbed: {}
    assert rc == 0 and out == {"context": answers[0]["systemMessage"]}      # first in the next prompt's context
    assert hermes.run(protocol_gate_adapter, _turn(session=SANITISED)) == (0, None)   # shown once


def test_no_doctor_line_in_a_project_session_with_no_brain_edit(hermes, doctor_end):
    doctor_end.on_branch("alpha-branch")
    assert hermes.run(doctor_stop_adapter, _end_of_turn(SANITISED)) == (0, None)
    assert doctor_end.runs == [] and bridge.drain_markers(SANITISED) == []


def test_a_brain_edit_through_the_ticket_gate_brings_the_doctor_line_in_a_project_session(hermes, doctor_end):
    doctor_end.on_branch("alpha-branch")
    edit = _tool_call("write_file", {"path": str(doctor_end.brain / "src" / "tool.py"), "content": "x"},
                      session=SANITISED)
    hermes.run(ticket_gate_adapter, edit)
    key = bridge._state_session(SANITISED)
    assert hook_state.get_state(hook_state.BRAIN_EDIT_HOOK, key)["edited_at"]   # set under the stored key
    bridge.drain_markers(SANITISED)                                             # whatever the gate queued
    assert hermes.run(doctor_stop_adapter, _end_of_turn(SANITISED)) == (0, None)
    assert bridge.drain_markers(SANITISED) == ["[doctor: healthy, 1 warning]"]
    assert hook_state.get_state(hook_state.BRAIN_EDIT_HOOK, key) == {}          # found and cleared
    hermes.run(doctor_stop_adapter, _end_of_turn(SANITISED))                    # no edit since: silent
    assert len(doctor_end.runs) == 1 and bridge.drain_markers(SANITISED) == []


def test_a_delegated_child_turn_runs_no_doctor(hermes, doctor_end):
    child = _end_of_turn("child1")
    child["extra"]["platform"] = "subagent"            # where shell_hooks puts turn_finalizer's platform
    assert hermes.run(doctor_stop_adapter, child) == (0, None)
    assert [c for c in hermes.calls if c[0] == "doctor_stop.py"] == [] and doctor_end.runs == []
    assert bridge.drain_markers("child1") == []
    parent = _end_of_turn("hs1")
    parent["extra"]["platform"] = "cli"
    hermes.run(doctor_stop_adapter, parent)                                     # the parent's own turn end runs it
    assert bridge.drain_markers("hs1") == ["[doctor: healthy, 1 warning]"]


def test_a_compacted_main_session_still_gets_its_doctor_line(hermes, doctor_end):
    """Compaction gives the user's session a new id whose state.db row names the old one as parent."""
    _state_db([("hs1-compacted", "hs1", None), ("hs1", None, None)])
    assert len(bridge._session_chain("hs1-compacted")) == 2                     # Hermes's chain says "child"
    turn = _end_of_turn("hs1-compacted")
    turn["extra"]["platform"] = "cli"
    assert hermes.run(doctor_stop_adapter, turn) == (0, None)
    assert bridge.drain_markers("hs1-compacted") == ["[doctor: healthy, 1 warning]"]


@pytest.mark.parametrize("body", [
    "",                                                  # answers nothing
    "print('not json')",                                 # garbage
    "print('[\"a list\"]')",                           # JSON, but not an object
    "import json; print(json.dumps({'systemMessage': ''}))",
    "import time; time.sleep(30)",                       # runs past the timeout
])
def test_no_doctor_line_when_the_script_answers_nothing_usable(hermes, monkeypatch, body):
    """The real bridge.run_script on a stand-in doctor_stop.py in a temp checkout."""
    root = hermes.tmp / "fake-checkout"
    script = root / "src" / "utils" / "agent_skills" / "doctor_stop.py"
    script.parent.mkdir(parents=True)
    script.write_text(body + "\n", encoding="utf-8")
    monkeypatch.setattr(bridge, "REPO_ROOT", root)
    monkeypatch.setattr(doctor_stop_adapter, "run_script", REAL_RUN_SCRIPT)
    monkeypatch.setattr(doctor_stop_adapter, "DOCTOR_TIMEOUT", 2)
    t0 = time.time()
    assert hermes.run(doctor_stop_adapter, _end_of_turn()) == (0, None)
    assert time.time() - t0 < 15
    assert bridge.drain_markers("hs1") == []


# ---------------------------------------------------------------- SIMP-D1-260 piece 3: the first project record

import delegate_adapter  # noqa: E402

LONG_PARENT = "local-" + "a" * 64    # Hermes's own id shape: 70 characters, cut to 64 in hooks.db
LONG_CHILD = "local-" + "b" * 64


def _sessions(rows):
    """Hermes's state.db in the test's HERMES_HOME: (id, parent_session_id, source) rows."""
    import os
    import sqlite3
    home = Path(os.environ["HERMES_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home / "state.db")
    con.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT, parent_session_id TEXT, cwd TEXT)")
    con.executemany("INSERT INTO sessions (id, parent_session_id, source) VALUES (?, ?, ?)", rows)
    con.commit()
    con.close()


def _row(sid):
    """The session's own hermes_project row, without its time."""
    status, record = hook_state.read_hermes_record(bridge._state_session(sid))
    return status, {k: v for k, v in record.items() if k != "at"}


def _first_record_events():
    import sqlite3
    con = sqlite3.connect(hook_state.DB_PATH)
    try:
        return [r[0] for r in con.execute("SELECT reason FROM hook_events WHERE hook = ? AND outcome = 'degraded'",
                                          (bridge.PROJECT_RECORD_LOG,))]
    finally:
        con.close()


def _turn_on(session, platform):
    turn = _turn(first=False, session=session)
    turn["extra"]["platform"] = platform
    return turn


@pytest.fixture
def digest_sees(hermes):
    """The record as the digest finds it when it runs (a stub that reads it first)."""
    seen = []

    def stub(script, payload, timeout=25, args=()):
        hermes.calls.append((script, payload, tuple(args)))
        seen.append(_row(payload["session_id"]))
        return _digest_answer()
    session_digest_adapter.run_script, original = stub, session_digest_adapter.run_script
    yield seen
    session_digest_adapter.run_script = original


def test_a_new_session_with_no_parent_gets_no_record_from_the_bridge(hermes, digest_sees):
    _sessions([("hs1", None, "local")])
    rc, out = hermes.run(session_digest_adapter, _turn_on("hs1", "tui"))
    assert out == {"context": DIGEST_TEXT}
    assert digest_sees == [("none", {})]          # the digest's own start record decides (piece 1)
    assert _first_record_events() == []


def test_a_subagent_follows_its_parent_before_the_digest_runs(hermes, digest_sees):
    from simplex_cli import cli
    _sessions([(LONG_PARENT, None, "local"), (LONG_CHILD, LONG_PARENT, "subagent")])
    parent = bridge._state_session(LONG_PARENT)
    assert hook_state.set_hermes_project(parent, "alpha", "use")
    hermes.run(session_digest_adapter, _turn_on(LONG_CHILD, "subagent"))
    assert digest_sees == [("ok", {"follow": parent, "by": "child"})]
    child = bridge._state_session(LONG_CHILD)
    assert len(child) == 64 and hook_state.read_hermes_answer(child) == ("ok", "alpha")
    assert hook_state.set_hermes_project(parent, "beta", "use")              # a switch in the parent
    assert hook_state.read_hermes_answer(child) == ("ok", "beta")            # moves the child, live
    assert cli._hermes_child(hook_state, child)                              # piece 2's refusal sees it


@pytest.mark.parametrize("parent_state, expected", [
    ({"record": "alpha"}, {"project": "alpha", "by": "inherit"}),             # switched to mid-session
    ({"record": ""}, {"project": "", "by": "inherit"}),
    ({"stamp": "beta"}, {"project": "beta", "by": "inherit"}),               # an old session: its stamp
    ({}, {"project": "", "by": "inherit"}),                                  # neither: none
    ({"follow": "grandparent"}, {"follow": "grandparent", "by": "child"}),   # follows whom the parent follows
])
def test_a_compacted_session_takes_its_parents_current_project(hermes, digest_sees, parent_state, expected):
    _sessions([("hs1-new", "hs1", "local"), ("hs1", None, "local")])
    if "record" in parent_state:
        hook_state.set_hermes_project("hs1", parent_state["record"], "use")
    if "stamp" in parent_state:
        hook_state.stamp_session_start("hs1", "2026-11-17 08:00:00", project=parent_state["stamp"])
    if "follow" in parent_state:
        hook_state.set_hermes_project("grandparent", "gamma", "use")
        hook_state.set_hermes_follow("hs1", "grandparent")
    hermes.run(session_digest_adapter, _turn_on("hs1-new", "tui"))
    assert digest_sees == [("ok", expected)]


def test_a_parent_whose_record_cannot_be_read_gives_nothing_and_is_logged(hermes, digest_sees):
    _sessions([("hs1-new", "hs1", "local"), ("hs1", None, "local")])
    assert hook_state.set_state(hook_state.HERMES_PROJECT_HOOK, "hs1", {"neither": 1})
    hermes.run(session_digest_adapter, _turn_on("hs1-new", "tui"))
    assert digest_sees == [("none", {})]                                    # never copied as ""
    assert _first_record_events() == ["the project record of parent hs1 cannot be read: nothing written"]


def test_a_failed_write_is_logged_and_the_digest_still_runs(hermes, digest_sees, monkeypatch):
    _sessions([("kid1", "hs1", "subagent"), ("hs1", None, "local")])
    monkeypatch.setattr(bridge.hook_state, "set_hermes_follow", lambda sid, parent: False)
    rc, out = hermes.run(session_digest_adapter, _turn_on("kid1", "subagent"))
    assert out == {"context": DIGEST_TEXT} and digest_sees == [("none", {})]
    assert _first_record_events() == ["follow hs1: the hooks.db write failed"]


def test_a_subagent_with_no_parent_in_state_db_is_logged(hermes, digest_sees):
    hermes.run(session_digest_adapter, _turn_on("kid1", "subagent"))         # no state.db at all
    assert digest_sees == [("none", {})]
    assert _first_record_events() == ["a delegated child with no parent in Hermes's state.db: no project"]


def test_a_session_that_has_a_record_keeps_it(hermes):
    _sessions([("hs1-new", "hs1", "local"), ("hs1", None, "local")])
    hook_state.set_hermes_project("hs1", "alpha", "use")
    hook_state.set_hermes_project("hs1-new", "beta", "use")                  # switched already
    bridge.ensure_project_record(_turn_on("hs1-new", "tui"))
    bridge.ensure_project_record(_tool_call("terminal", {"command": "ls"}, session="hs1-new"))
    assert _row("hs1-new") == ("ok", {"project": "beta", "by": "use"})


@pytest.mark.parametrize("adapter, call", [
    (ticket_gate_adapter, lambda s: _tool_call("write_file", {"path": "/tmp/x.txt", "content": "x"}, session=s)),
    (push_guard_adapter, lambda s: _tool_call("terminal", {"command": "ls"}, session=s)),
    (pip_guard_adapter, lambda s: _tool_call("terminal", {"command": "ls"}, session=s)),
    (rule_guard_adapter, lambda s: _tool_call("terminal", {"command": "ls"}, session=s)),
    (quick_loop_guard_adapter, lambda s: _tool_call("terminal", {"command": "ls"}, session=s)),
    (delegate_adapter, lambda s: _tool_call("delegate_task", {"goal": "look"}, session=s)),
    (evidence_capture_adapter, lambda s: _tool_call("read_file", {"path": "/tmp/x.txt"}, event="post_tool_call",
                                                    session=s, result=json.dumps({"error": "nope"}))),
])
def test_every_tool_adapter_writes_the_record_of_a_session_switched_mid_turn(hermes, adapter, call):
    """A compaction inside a turn: the new id's tools run before its next pre_llm_call. A tool
    payload has no platform, so state.db's source tells a delegated child from a continuation."""
    _sessions([("hs1-new", "hs1", "local"), ("kid1", "hs1", "subagent"), ("hs1", None, "local")])
    hook_state.set_hermes_project("hs1", "alpha", "use")
    hermes.run(adapter, call("hs1-new"))
    assert _row("hs1-new") == ("ok", {"project": "alpha", "by": "inherit"})
    hermes.run(adapter, call("kid1"))
    assert _row("kid1") == ("ok", {"follow": "hs1", "by": "child"})


def test_the_first_record_counts_against_a_guards_budget(hermes, elsewhere, clock, monkeypatch):
    """A slow first-record write leaves the guard less time, never more: a push is then refused."""
    monkeypatch.setattr(bridge, "ensure_project_record", lambda data: setattr(clock, "now", clock.now + 19))
    rc, out = hermes.run(push_guard_adapter, _push(elsewhere))
    assert out["action"] == "block" and "out of time - the 20 s budget ran out" in out["message"]
    assert [c for c in hermes.calls if c[0] == "push_guard.py"] == []


def test_the_child_platform_is_one_constant():
    assert doctor_stop_adapter.CHILD_PLATFORM is bridge.CHILD_PLATFORM == "subagent"
    assert bridge.payload_platform({"extra": {"platform": "subagent"}}) == "subagent"
    assert bridge.payload_platform({"platform": "cli"}) == "cli"
    assert bridge.payload_platform({"extra": {"platform": None}}) == ""


def test_a_switch_ref_row_is_ended_by_piecewise_reads(hermes, tmp_path, capsys):
    """The row `simplex project use` writes inside Hermes (piece 2, reason switch) ends as an
    oversized ref file's row does: two partial read_file calls that together cover the file."""
    from memory import protocol_gate
    from simplex_cli import cli
    ref = tmp_path / "proj" / "CLAUDE.md.ref"
    ref.parent.mkdir()
    ref.write_text("x\n" * 3000, encoding="utf-8")
    sid = bridge._state_session(LONG_CHILD)
    cli._hermes_ref(hook_state, sid, {"name": "alpha", "path": str(ref.parent), "ref_file": ref.name})
    assert capsys.readouterr().out.startswith("NOTE read ")
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, sid)["reason"] == "switch"
    assert "REF FILE NOT READ: this session switched to alpha" in protocol_gate.check_ref_unread(sid, {})
    hermes.run(evidence_capture_adapter, _big_read(ref, next_offset=1310, session=LONG_CHILD))
    assert protocol_gate.check_ref_unread(sid, {})                          # half of it: still owed
    hermes.run(evidence_capture_adapter, _big_read(ref, offset=1310, truncated=False, session=LONG_CHILD))
    assert _ref_read_at(sid) and protocol_gate.check_ref_unread(sid, {}) == ""


def test_a_session_open_before_records_keeps_its_own_stamp(hermes):
    """Ruling 1 of SIMP-M-D1-298: with no row, the session's own SessionStart stamp answers. A
    session stamped before records existed and seen first by a tool adapter is not given its
    parent's project (a new id has no stamp yet: the digest stamps after the bridge)."""
    _sessions([("hs1-new", "hs1", "local"), ("hs1", None, "local")])
    hook_state.set_hermes_project("hs1", "alpha", "use")
    hook_state.stamp_session_start("hs1-new", "2026-11-16 08:00:00", project="beta")
    hermes.run(push_guard_adapter, _tool_call("terminal", {"command": "ls"}, session="hs1-new"))
    assert _row("hs1-new") == ("none", {})
    assert hook_state.read_hermes_answer("hs1-new") == ("stamp", "beta")


def test_a_compacted_subagent_follows_whom_its_parent_follows(hermes, digest_sees):
    """A delegated child that compacts keeps platform subagent and has its old id as parent:
    it follows the old id's target, so compactions never add a hop toward the five-hop cap."""
    _sessions([("kid1-new", "kid1", "subagent"), ("kid1", "hs1", "subagent"), ("hs1", None, "local")])
    hook_state.set_hermes_project("hs1", "alpha", "use")
    hook_state.set_hermes_follow("kid1", "hs1")
    hermes.run(session_digest_adapter, _turn_on("kid1-new", "subagent"))
    assert digest_sees == [("ok", {"follow": "hs1", "by": "child"})]


# ---------------------------------------------------------------- mid-session project switch digest (SIMP-D1-308)

def test_digest_re_serves_once_after_mid_session_project_switch(hermes):
    """SIMP-D1-308: switching from no project -> alpha -> beta -> no project (--clear)
    re-injects the digest once per switch and stays quiet on subsequent turns."""
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text=f"{DIGEST_REF_MARKER}\nBRAIN DIGEST")
    assert hermes.run(session_digest_adapter, _turn(first=True)) == (0, {"context": f"{DIGEST_REF_MARKER}\nBRAIN DIGEST"})
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)

    hook_state.set_hermes_project("hs1", "alpha", "use")
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text=f"{DIGEST_REF_MARKER}\nALPHA DIGEST")
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, {"context": f"{DIGEST_REF_MARKER}\nALPHA DIGEST"})
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)

    hook_state.set_hermes_project("hs1", "beta", "use")
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text=f"{DIGEST_REF_MARKER}\nBETA DIGEST")
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, {"context": f"{DIGEST_REF_MARKER}\nBETA DIGEST"})
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)

    hook_state.set_hermes_project("hs1", "", "clear")
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text=f"{DIGEST_REF_MARKER}\nBRAIN AGAIN")
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, {"context": f"{DIGEST_REF_MARKER}\nBRAIN AGAIN"})
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)
    assert len(_digest_runs(hermes)) == 4


def test_failed_digest_attempts_reset_after_project_switch(hermes):
    """SIMP-D1-308: exhausting DIGEST_ATTEMPTS on project A does not block project B."""
    hook_state.set_hermes_project("hs1", "alpha", "use")
    hermes.stubs["memory/session_digest.py"] = {}
    for _ in range(3):
        assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)
    assert len(_digest_runs(hermes)) == session_digest_adapter.DIGEST_ATTEMPTS

    hook_state.set_hermes_project("hs1", "beta", "use")
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text=f"{DIGEST_REF_MARKER}\nBETA DIGEST")
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, {"context": f"{DIGEST_REF_MARKER}\nBETA DIGEST"})
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)


def test_switch_digest_preserves_already_completed_ref_file_read(hermes, monkeypatch):
    """SIMP-D1-308: if the agent already read the new project's ref file whole in the switch
    turn, re-running session_digest.py --hook does not wipe read_at or reason='switch'."""
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text=f"{DIGEST_REF_MARKER}\nBRAIN DIGEST")
    assert hermes.run(session_digest_adapter, _turn(first=True)) == (0, {"context": f"{DIGEST_REF_MARKER}\nBRAIN DIGEST"})

    ref_path = "/proj/alpha/CLAUDE.md.ref"
    hook_state.set_hermes_project("hs1", "alpha", "use")
    before = {"mode": "read", "path": ref_path, "lines": 500, "reason": "switch",
              "project": "alpha", "switched_at": "2026-12-11 20:00:00",
              "read_at": "2026-12-11T20:00:05Z"}
    hook_state.set_state(hook_state.REF_FILE_HOOK, "hs1", before)

    def digest_rewrites_ref(script, payload, timeout=25, args=()):
        hermes.calls.append((script, payload, tuple(args)))
        hook_state.set_state(hook_state.REF_FILE_HOOK, "hs1",
                             {"mode": "read", "path": ref_path, "lines": 500})
        return _digest_answer(text=f"{DIGEST_REF_MARKER}\nALPHA DIGEST")

    monkeypatch.setattr(session_digest_adapter, "run_script", digest_rewrites_ref)
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, {"context": f"{DIGEST_REF_MARKER}\nALPHA DIGEST"})
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "hs1") == before


@pytest.mark.parametrize("ref_after", [
    {"mode": "read", "path": "/proj/alpha/CLAUDE.md.ref", "lines": 80, "read_at": None},
    {"mode": "inline"},
])
def test_switch_digest_preserves_switch_metadata_when_unread(hermes, monkeypatch, ref_after):
    """SIMP-D1-308: when REF_FILE_HOOK has reason='switch' without read_at and the digest
    writes mode='read' (same path) or mode='inline' (no path, same project), switch metadata is kept."""
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text=f"{DIGEST_REF_MARKER}\nBRAIN DIGEST")
    assert hermes.run(session_digest_adapter, _turn(first=True)) == (0, {"context": f"{DIGEST_REF_MARKER}\nBRAIN DIGEST"})

    ref_path = "/proj/alpha/CLAUDE.md.ref"
    hook_state.set_hermes_project("hs1", "alpha", "use")
    before = {"mode": "read", "path": ref_path, "lines": 80, "reason": "switch",
              "project": "alpha", "switched_at": "2026-12-11 20:00:00"}
    hook_state.set_state(hook_state.REF_FILE_HOOK, "hs1", before)

    def digest_rewrites_ref(script, payload, timeout=25, args=()):
        hermes.calls.append((script, payload, tuple(args)))
        hook_state.set_state(hook_state.REF_FILE_HOOK, "hs1", dict(ref_after))
        return _digest_answer(text=f"{DIGEST_REF_MARKER}\nALPHA DIGEST")

    monkeypatch.setattr(session_digest_adapter, "run_script", digest_rewrites_ref)
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, {"context": f"{DIGEST_REF_MARKER}\nALPHA DIGEST"})
    saved = hook_state.get_state(hook_state.REF_FILE_HOOK, "hs1")
    assert saved == {**ref_after, "reason": "switch", "project": "alpha", "switched_at": "2026-12-11 20:00:00"}


def test_legacy_digest_record_without_project_suppresses_no_project_and_re_serves_on_switch(hermes):
    """SIMP-D1-308: a legacy DIGEST_HOOK row lacking 'project' is treated as '' (no project):
    it suppresses re-serve on a no-project session and re-serves once after switching to 'alpha'."""
    hook_state.set_state(session_digest_adapter.DIGEST_HOOK, "hs1",
                         {"served_at": "2026-12-11T00:00:00Z", "attempts": 1})
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text=f"{DIGEST_REF_MARKER}\nBRAIN DIGEST")
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)
    assert _digest_runs(hermes) == []

    hook_state.set_hermes_project("hs1", "alpha", "use")
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text=f"{DIGEST_REF_MARKER}\nALPHA DIGEST")
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, {"context": f"{DIGEST_REF_MARKER}\nALPHA DIGEST"})
    assert hermes.run(session_digest_adapter, _turn(first=False)) == (0, None)
    assert len(_digest_runs(hermes)) == 1


def test_unreadable_hermes_project_answer_serves_no_digest(hermes, monkeypatch):
    """SIMP-D1-308: fail closed when read_hermes_answer returns ('unreadable', '')."""
    hermes.stubs["memory/session_digest.py"] = _digest_answer(text="BRAIN DIGEST")
    monkeypatch.setattr(bridge.hook_state, "read_hermes_answer", lambda sid: ("unreadable", ""))
    assert hermes.run(session_digest_adapter, _turn(first=True)) == (0, None)
    assert _digest_runs(hermes) == []
