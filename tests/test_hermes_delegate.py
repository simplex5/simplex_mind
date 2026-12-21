"""The delegate_task adapter (develop-hermesTUI only, SIMP-D1-249): agent_guard's size and
fast rules on each Hermes task, the role's body in front of its context, one agent_launches
row per task, read back by `simplex agents`. The adapter runs in this process against a temp
hooks.db, a temp projects.yaml and temp ticket databases; the role files are the checkout's
own (.hermes/agents/, read only) unless a test copies them."""
import contextlib
import io
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src" / "utils" / "agent_skills" / "hermes_bridge"))

import agent_guard  # noqa: E402
import agent_usage  # noqa: E402
import bridge  # noqa: E402
import delegate_adapter  # noqa: E402
import project_resolver  # noqa: E402
import roles  # noqa: E402
import rule_guard  # noqa: E402
from memory import hook_state  # noqa: E402

GUARD = "Agent guard (SIMP-D1-079): "


def _ticket_db(path, rows):
    """A minimal tickets.db: (id, size, fast_base) rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        con.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, title TEXT, size TEXT, fast_base TEXT)")
        con.executemany("INSERT INTO tickets (id, title, size, fast_base) VALUES (?, 't', ?, ?)", rows)
        con.commit()
    finally:
        con.close()


RULE_420 = next(r for r in rule_guard.RULES if r["id"] == "420")


def _read_rule_420(session):
    hook_state.set_state(rule_guard.read_hook(hook_state, RULE_420), session, "2030-01-01 00:00:00")


@pytest.fixture
def env(tmp_path, monkeypatch):
    """One temp hooks.db for both hook_state module objects (the bridge imports the bare
    one, agent_guard and agent_usage the package one); project alpha (ALPH) with one ticket
    per size, one unsized, one fast-marked; the brain's (SIMP) database path in tmp."""
    db = tmp_path / "hooks.db"
    monkeypatch.setattr(hook_state, "DB_PATH", db)
    monkeypatch.setattr(bridge.hook_state, "DB_PATH", db)
    brain = tmp_path / "brain"
    (brain / "database").mkdir(parents=True)
    monkeypatch.setattr(project_resolver, "_REPO_ROOT", brain)
    monkeypatch.setitem(project_resolver._SIMPLEX_MIND_ENTRY, "path", str(brain))
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text(f"machine: T9\nprojects:\n  alpha:\n    path: {tmp_path / 'alpha'}\n"
                         f"    ticket_prefix: ALPH\n", encoding="utf-8")
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    _ticket_db(tmp_path / "alpha" / "database" / "tickets.db", [
        ("ALPH-T9-001", "S", None), ("ALPH-T9-002", "M", None), ("ALPH-T9-003", "L", None),
        ("ALPH-T9-004", None, None), ("ALPH-T9-005", "M", "5cf7407")])
    monkeypatch.setattr(delegate_adapter, "REPO_ROOT", REPO)
    _read_rule_420("hermes-s1")   # rule_guard's read record: a launch is judged by the other rules

    def run(tool_input, tool_name="delegate_task", session="hermes-s1", budget=None):
        payload = {"hook_event_name": "pre_tool_call", "tool_name": tool_name, "tool_input": tool_input,
                   "session_id": session, "cwd": str(tmp_path), "extra": {"tool_call_id": "call_1"}}
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(payload).encode())))
        if budget is not None:
            monkeypatch.setattr(delegate_adapter, "Budget", lambda: bridge.Budget(budget))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = delegate_adapter.main()
        out = buf.getvalue().strip()
        assert rc == 0
        return json.loads(out) if out else None

    def launches():
        if not db.exists():
            return []
        con = sqlite3.connect(str(db))
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute("SELECT * FROM agent_launches ORDER BY id")]
        finally:
            con.close()

    return SimpleNamespace(run=run, launches=launches, tmp=tmp_path, db=db)


@pytest.fixture
def role_copy(tmp_path, monkeypatch):
    """The role files copied to a temp checkout the adapter reads instead."""
    shutil.copytree(REPO / ".hermes" / "agents", tmp_path / "copy" / ".hermes" / "agents")
    monkeypatch.setattr(delegate_adapter, "REPO_ROOT", tmp_path / "copy")
    return tmp_path / "copy" / ".hermes" / "agents"


def _body(name):
    return roles.load_role(REPO, name)["body"]


def _expected_refusal(agent, goal, context=""):
    """What agent_guard itself decides for the same launch under Claude Code: the role files
    read as Claude definitions (agent_guard.load_definitions), the size rule as decide_launch
    applies it. (reason, message)."""
    defs = agent_guard.load_definitions([REPO / ".hermes" / "agents"])
    variant = agent_guard.size_variant(agent, defs[agent])
    return agent_guard.decide_size(agent, variant, {"description": goal, "prompt": context}, defs,
                                   agent_guard.ticket_size)


def _block(agent, reason, message):
    return f"[agent-guard: refused launch of '{agent}': {reason}] {GUARD}{message}"


# ---------------------------------------------------------------- task forms and the rewrite

def test_list_form_prefixes_role_tasks_and_returns_the_whole_input(env):
    plain = {"goal": "Look something up for ALPH-T9-002", "context": "plain context"}
    args = {"tasks": [{"goal": "ALPH-T9-002 record the notes", "context": "the notes", "agent": "scribe"},
                      plain], "background": True}
    out = env.run(args)
    assert out["action"] == "modify"
    assert out["args"]["background"] is True, "the whole tool input comes back (Hermes merges shallowly)"
    scribe, other = out["args"]["tasks"]
    assert scribe["context"] == f"[role: scribe]\n{_body('scribe')}\n\nthe notes"
    assert {k: v for k, v in scribe.items() if k != "context"} == {"goal": "ALPH-T9-002 record the notes",
                                                                   "agent": "scribe"}
    assert other == plain, "a task with no role is left as it is"
    rows = env.launches()
    assert [(r["agent_type"], r["outcome"], r["reason"]) for r in rows] == [
        ("scribe", "launched", "role-file"), ("default", "launched", "no-role")]
    scribe_role = roles.load_role(REPO, "scribe")
    assert rows[0]["effort"] == scribe_role["reasoning_effort"] and rows[0]["model"] == (scribe_role["model"] or None)
    assert rows[1]["model"] is None and rows[1]["effort"] is None
    assert rows[0]["ticket"] == "ALPH-T9-002", "ids from the task's own text, not the role body's"
    assert rows[0]["session_id"] == "hermes-s1" and rows[0]["tool_use_id"] == "call_1"
    assert rows[0]["description"] == "ALPH-T9-002 record the notes"


def test_json_string_tasks_come_back_as_a_list(env):
    tasks = [{"goal": "ALPH-T9-002 build it", "context": "c", "agent": "implementer-m"}]
    out = env.run({"tasks": json.dumps(tasks)})
    assert isinstance(out["args"]["tasks"], list)
    assert out["args"]["tasks"][0]["context"] == f"[role: implementer-m]\n{_body('implementer-m')}\n\nc"
    assert [r["outcome"] for r in env.launches()] == ["launched"]


@pytest.mark.parametrize("context", [None, "", "absent"])
def test_no_context_gets_the_role_alone(env, context):
    task = {"goal": "ALPH-T9-002 notes", "agent": "scribe"}
    if context != "absent":
        task["context"] = context
    out = env.run({"tasks": [task]})
    assert out["args"]["tasks"][0]["context"] == f"[role: scribe]\n{_body('scribe')}"
    assert "None" not in out["args"]["tasks"][0]["context"][-10:]


def test_single_form_without_an_agent_is_a_default_launch(env):
    assert env.run({"goal": "ALPH-T9-001 build it", "context": "c"}) is None
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"], row["ticket"]) == (
        "default", "launched", "no-role", "ALPH-T9-001")


TOP_LEVEL = ('[agent-guard: refused launch of \'implementer-m\': {reason}] Agent guard (SIMP-D1-079): '
             "Hermes ignores a top-level `agent`, so 'implementer-m' would not run and its size would not be "
             "checked. Put `agent` inside each task instead: "
             'tasks: [{{"goal": "...", "context": "...", "agent": "implementer-m"}}], the work ticket\'s id '
             "first in the goal.")


@pytest.mark.parametrize("tasks", ["absent", [], "[]", " [] ", {"goal": "x"}])
def test_single_form_with_a_top_level_agent_is_refused(env, tasks):
    """Hermes does not pass a top-level `agent` on: the role would be lost. Refused, naming
    where `agent` goes (ruling on finding F4)."""
    args = {"goal": "ALPH-T9-001 build it", "context": "c", "agent": "implementer-m"}
    if tasks != "absent":
        args["tasks"] = tasks
    out = env.run(args)
    assert out == {"action": "block", "message": TOP_LEVEL.format(reason="single-form-agent")}
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"], row["ticket"]) == (
        "implementer-m", "refused", "single-form-agent", "ALPH-T9-001")


@pytest.mark.parametrize("as_string", [False, True])
def test_tasks_form_with_a_top_level_agent_is_refused(env, as_string):
    """A top-level `agent` beside `tasks` (a list or a JSON string) is dropped by Hermes too:
    the call is refused, every task logged refused (re-check ruling, fix round 2)."""
    tasks = [{"goal": "ALPH-T9-001 build it", "context": "c"},
             {"goal": "ALPH-T9-002 notes", "agent": "scribe"}]
    out = env.run({"tasks": json.dumps(tasks) if as_string else tasks, "agent": "implementer-m"})
    assert out == {"action": "block", "message": TOP_LEVEL.format(reason="tasks-form-agent")}
    assert [(r["agent_type"], r["outcome"], r["reason"], r["ticket"]) for r in env.launches()] == [
        ("implementer-m", "refused", "tasks-form-agent", "ALPH-T9-001"),
        ("scribe", "refused", "tasks-form-agent", "ALPH-T9-002")]


def test_top_level_agent_message_lists_nothing_hermes_forwards(env):
    """Hermes forwards goal, context and role from the top level: the message claims none of it."""
    out = env.run({"goal": "ALPH-T9-001 build it", "agent": "implementer-m"})
    assert "only the goal" not in out["message"] and "passes on" not in out["message"]


@pytest.mark.parametrize("empty", [[], "[]", " [] "])
def test_empty_task_list_with_a_goal_is_the_single_form(env, empty):
    """Hermes drops an empty batch, a JSON "[]" too, and runs the top-level goal."""
    assert env.run({"tasks": empty, "goal": "ALPH-T9-002 go"}) is None
    assert [(r["agent_type"], r["outcome"], r["reason"]) for r in env.launches()] == [
        ("default", "launched", "no-role")]


def test_empty_task_list_without_a_goal_spawns_nothing(env):
    assert env.run({"tasks": "[]"}) is None
    assert env.launches() == []


def test_unparsable_tasks_string_passes_with_one_default_row(env):
    assert env.run({"tasks": "not json [ALPH-T9-002"}) is None
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"], row["ticket"]) == (
        "default", "refused", "tasks-unparsable", "ALPH-T9-002")


@pytest.mark.parametrize("action", ["list", "steer", "STOP"])
def test_live_control_passes_with_no_row(env, action):
    assert env.run({"action": action, "subagent_id": "x", "tasks": [{"goal": "g", "agent": "nope"}]}) is None
    assert env.launches() == []


def test_other_tools_are_not_touched(env):
    assert env.run({"command": "ls"}, tool_name="terminal") is None
    assert env.launches() == []


# ---------------------------------------------------------------- the size rule

@pytest.mark.parametrize("agent, tid, reason", [
    ("implementer-m", "ALPH-T9-001", "size-mismatch"),      # S ticket
    ("implementer-s", "ALPH-T9-003", "size-mismatch"),      # L ticket
    ("implementer-m", "ALPH-T9-004", "size-unset"),
    ("implementer-m", "ALPH-T9-099", "size-ticket-not-found"),
    ("code-reviewer-m", "ALPH-T9-003", "size-mismatch"),
    ("code-reviewer-m", "ALPH-T9-001", "size-mismatch"),    # S gets no review agent
    ("rechecker", "ALPH-T9-001", "size-mismatch"),
    ("project-implementer-l", "ALPH-T9-002", "size-mismatch"),
    ("implementer-m", "SIMP-T9-001", "size-ticket-not-found"),   # the brain's database, absent
])
def test_size_refusal_matches_agent_guard(env, agent, tid, reason):
    goal = f"{tid} piece 1"
    out = env.run({"tasks": [{"goal": goal, "context": "ctx", "agent": agent}]})
    expected = _expected_refusal(agent, goal, "ctx")
    assert expected[0] == reason
    assert out == {"action": "block", "message": _block(agent, *expected)}
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"], row["ticket"]) == (agent, "refused", reason, tid)
    assert row["effort"] == roles.load_role(REPO, agent)["reasoning_effort"]


@pytest.mark.parametrize("agent, tid", [
    ("implementer-m", "ALPH-T9-002"), ("implementer-l", "ALPH-T9-003"), ("implementer-s", "ALPH-T9-001"),
    ("code-reviewer-l", "ALPH-T9-003"), ("rechecker", "ALPH-T9-002"), ("rechecker", "ALPH-T9-003")])
def test_right_size_launches_with_the_role(env, agent, tid):
    out = env.run({"tasks": [{"goal": f"{tid} go", "context": "c", "agent": agent}]})
    assert out["action"] == "modify"
    assert out["args"]["tasks"][0]["context"].startswith(f"[role: {agent}]\n")
    (row,) = env.launches()
    assert (row["outcome"], row["reason"]) == ("launched", "role-file")


def test_sized_task_naming_no_ticket_is_refused_though_the_role_body_names_one(env):
    """implementer-m's body cites SIMP-D1-228: the work ticket is read before the body goes in."""
    assert agent_guard.TICKET_RE.search(_body("implementer-m"))
    out = env.run({"tasks": [{"goal": "build the thing", "context": "no id here", "agent": "implementer-m"}]})
    assert out["action"] == "block" and "size-no-ticket" in out["message"]
    assert env.launches()[0]["ticket"] is None


def test_first_id_in_the_goal_wins_else_the_contexts(env):
    out = env.run({"tasks": [{"goal": "ALPH-T9-002 (see ALPH-T9-001)", "context": "ALPH-T9-003",
                              "agent": "implementer-m"}]})
    assert out["action"] == "modify"
    assert env.launches()[-1]["ticket"] == "ALPH-T9-002,ALPH-T9-001,ALPH-T9-003"
    out = env.run({"tasks": [{"goal": "no id", "context": "ALPH-T9-003 first", "agent": "implementer-m"}]})
    assert out["action"] == "block" and "ALPH-T9-003 is size L" in out["message"]


def test_expected_variant_is_chosen_among_every_role_file(env):
    """With every role file in the definitions, an S ticket for implementer-m names implementer-s
    (a dict holding only the role named would have passed it)."""
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 go", "agent": "implementer-m"}]})
    assert "use 'implementer-s'" in out["message"]


def test_model_and_effort_come_from_the_role_file(env, role_copy):
    import re
    path = role_copy / "scribe.md"
    path.write_text(re.sub(r"\nmodel:.*\n", "\nmodel: some-model\n", path.read_text(encoding="utf-8"), count=1),
                    encoding="utf-8")
    impl_path = role_copy / "implementer-l.md"
    impl_path.write_text(re.sub(r"\nmodel:.*\n", "\nmodel:\n", impl_path.read_text(encoding="utf-8"), count=1),
                         encoding="utf-8")
    env.run({"tasks": [{"goal": "ALPH-T9-002 notes", "agent": "scribe"},
                       {"goal": "ALPH-T9-002 build", "agent": "implementer-l"}]})
    rows = env.launches()
    assert [(r["agent_type"], r["model"], r["effort"]) for r in rows] == [
        ("scribe", "some-model", "low"), ("implementer-l", None, "high")]
    assert rows[1]["outcome"] == "refused", "the M ticket is not implementer-l's"


# ---------------------------------------------------------------- the fast rule

@pytest.mark.parametrize("agent", ["prototyper", "project-prototyper"])
def test_prototyper_needs_a_fast_mark(env, agent):
    goal = "ALPH-T9-002 try it"
    out = env.run({"tasks": [{"goal": goal, "agent": agent}]})
    expected = agent_guard.decide_fast(agent, {"description": goal, "prompt": ""}, agent_guard.ticket_fast)
    assert expected[0] == "fast-unset"
    assert out == {"action": "block", "message": _block(agent, *expected)}
    out = env.run({"tasks": [{"goal": "ALPH-T9-005 try it", "agent": agent}]})
    assert out["action"] == "modify"
    assert [(r["outcome"], r["reason"]) for r in env.launches()] == [
        ("refused", "fast-unset"), ("launched", "role-file")]


# ---------------------------------------------------------------- batches and unknown roles

def test_unknown_role_is_logged_refused_and_left_alone(env):
    unknown = {"goal": "ALPH-T9-002 go", "context": "c", "agent": "implementer-xl"}
    assert env.run({"tasks": [unknown]}) is None
    out = env.run({"tasks": [unknown, {"goal": "ALPH-T9-002 notes", "agent": "scribe"}]})
    assert out["args"]["tasks"][0] == unknown
    assert out["args"]["tasks"][1]["context"].startswith("[role: scribe]\n")
    assert [(r["agent_type"], r["outcome"], r["reason"]) for r in env.launches()] == [
        ("implementer-xl", "refused", "unknown-role"), ("implementer-xl", "refused", "unknown-role"),
        ("scribe", "launched", "role-file")]


def test_one_refused_task_blocks_the_call_and_names_the_task(env):
    out = env.run({"tasks": [{"goal": "ALPH-T9-002 notes", "agent": "scribe"},
                             {"goal": "ALPH-T9-001 build", "agent": "implementer-m"},
                             {"goal": "ALPH-T9-002 look"}]})
    expected = _expected_refusal("implementer-m", "ALPH-T9-001 build")
    assert out == {"action": "block", "message": "Task 1 ('implementer-m'): " + _block("implementer-m", *expected)}
    assert [(r["agent_type"], r["outcome"], r["reason"]) for r in env.launches()] == [
        ("scribe", "refused", "call-refused"), ("implementer-m", "refused", "size-mismatch"),
        ("default", "refused", "call-refused")]


def test_every_refused_task_is_named(env):
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-m"},
                             {"goal": "ALPH-T9-004 build", "agent": "implementer-m"}]})
    lines = out["message"].split("\n")
    assert lines[0].startswith("Task 0 ('implementer-m'): [agent-guard: refused launch of 'implementer-m': "
                               "size-mismatch]")
    assert lines[1].startswith("Task 1 ('implementer-m'): [agent-guard: refused launch of 'implementer-m': "
                               "size-unset]")


# ---------------------------------------------------------------- simplex agents

def test_simplex_agents_lists_hermes_rows_beside_claude_rows(env, capsys):
    hook_state.log_launch("claude-s1", "implementer-m", "launched", "definition-file",
                          ticket="ALPH-T9-002", model="opus", effort="high")   # as agent_guard logs it
    claude_only = agent_usage.format_launches(agent_usage.launches(), 7).splitlines()[2]
    env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-m"}]})
    env.run({"tasks": [{"goal": "ALPH-T9-002 notes", "agent": "scribe"}, {"goal": "ALPH-T9-002 look"}]})
    assert agent_usage.main(["launches"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "AGENT LAUNCHES: last 7 day(s), 4 row(s)" in lines[0]
    assert lines[2] == claude_only, "a Claude row shows as before"
    hermes = lines[3:6]
    impl_m = roles.load_role(REPO, "implementer-m")
    scribe_r = roles.load_role(REPO, "scribe")
    assert ("implementer-m" in hermes[0] and "ALPH-T9-001" in hermes[0]
            and f"{impl_m['model'] or '-'}/{impl_m['reasoning_effort']}" in hermes[0])
    assert hermes[0].split()[-2:] == ["refused", "size-mismatch"]
    assert ("scribe" in hermes[1]
            and f"{scribe_r['model'] or '-'}/{scribe_r['reasoning_effort']}" in hermes[1]
            and hermes[1].split()[-2:] == ["launched", "role-file"])
    assert hermes[2].split()[2] == "default" and hermes[2].split()[-2:] == ["launched", "no-role"]
    assert lines[-1] == "By type: implementer-m 1 (+1 refused) · default 1 · scribe 1"


# ---------------------------------------------------------------- failing open

def test_a_crash_in_loading_a_role_fails_open(env, monkeypatch):
    def boom(repo, name):
        raise RuntimeError("disk")
    monkeypatch.setattr(roles, "load_role", boom)
    task = {"goal": "ALPH-T9-001 build", "context": "c", "agent": "implementer-m"}
    assert env.run({"tasks": [task]}) is None, "the call goes through as the model sent it"
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"]) == ("implementer-m", "launched", "degraded:RuntimeError")
    assert bridge.drain_markers("hermes-s1") == ["[agent-guard degraded: RuntimeError: run doctor.py]"]


def test_a_decided_refusal_stands_when_another_task_errors(env, monkeypatch):
    real = roles.load_role

    def flaky(repo, name):
        if name == "scribe":
            raise RuntimeError("disk")
        return real(repo, name)
    monkeypatch.setattr(roles, "load_role", flaky)
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-m"},
                             {"goal": "ALPH-T9-002 notes", "agent": "scribe"}]})
    assert out["action"] == "block" and out["message"].startswith("Task 0 ('implementer-m'): ")


def test_a_ticket_database_error_lets_the_task_through_with_its_role(env):
    (env.tmp / "alpha" / "database" / "tickets.db").write_bytes(b"not a database at all" * 100)
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-m"}]})
    assert out["action"] == "modify"
    assert out["args"]["tasks"][0]["context"].startswith("[role: implementer-m]\n")
    (row,) = env.launches()
    assert (row["outcome"], row["reason"]) == ("launched", "degraded:DatabaseError")
    assert bridge.drain_markers("hermes-s1") == ["[agent-guard degraded: DatabaseError: run doctor.py]"]


def test_a_marker_without_time_for_its_writes_is_skipped_and_the_block_stands(env, monkeypatch):
    """A degraded marker is two hooks.db writes: with less than that left it is not queued, so
    the process ends inside the budget and Hermes keeps the printed block. The rows still fit."""
    real = roles.load_role

    def flaky(repo, name):
        if name == "scribe":
            raise RuntimeError("disk")
        return real(repo, name)
    monkeypatch.setattr(roles, "load_role", flaky)
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-m"},
                             {"goal": "ALPH-T9-002 notes", "agent": "scribe"}]}, budget=8)
    assert out["action"] == "block"
    assert len(env.launches()) == 2
    assert bridge.drain_markers("hermes-s1") == []


class _LookupsLate(bridge.Budget):
    """Time left for a hooks.db write, none for a ticket lookup."""

    def timeout(self, cap):
        return None if cap == agent_guard.DB_TIMEOUT_S else cap


def test_out_of_time_for_a_lookup_lets_the_task_through(env, monkeypatch):
    monkeypatch.setattr(delegate_adapter, "Budget", _LookupsLate)
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-m"}]})
    assert out["action"] == "modify"
    assert out["args"]["tasks"][0]["context"].startswith("[role: implementer-m]\n")
    assert env.launches()[0]["reason"] == "degraded:OutOfTime"
    assert bridge.drain_markers("hermes-s1") == ["[agent-guard degraded: OutOfTime: run doctor.py]"]


def test_no_time_left_answers_and_writes_nothing(env):
    """A write that could wait out a lock past the hook's timeout is not started: Hermes would
    drop the printed answer with the process."""
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-m"}]}, budget=0)
    assert out["action"] == "modify"
    assert env.launches() == []


def test_a_crash_with_under_ten_seconds_left_queues_no_marker(env, monkeypatch):
    """The crash path's marker is two writes too: with 8 s left (enough for one) it is skipped."""
    def boom(args):
        raise ValueError("bad")
    monkeypatch.setattr(delegate_adapter, "read_tasks", boom)
    assert env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-m"}]}, budget=8) is None
    assert bridge.drain_markers("hermes-s1") == []


def test_a_crash_of_the_whole_call_fails_open(env, monkeypatch):
    def boom(args):
        raise ValueError("bad")
    monkeypatch.setattr(delegate_adapter, "read_tasks", boom)
    assert env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-m"}]}) is None
    assert env.launches() == []
    assert bridge.drain_markers("hermes-s1") == ["[agent-guard degraded: ValueError: run doctor.py]"]


# ---------------------------------------------------------------- rule_guard on a launch (SIMP-D1-271)

def _child_row(session, parent="hermes-s1"):
    home = Path(os.environ["HERMES_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home / "state.db")
    con.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT, parent_session_id TEXT, cwd TEXT)")
    con.execute("INSERT INTO sessions (id, source, parent_session_id) VALUES (?, 'subagent', ?)", (session, parent))
    con.commit()
    con.close()


def test_a_launch_rule_420_covers_is_refused_until_it_is_read(env):
    args = {"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-s"},
                      {"goal": "ALPH-T9-002 notes", "agent": "scribe"}]}
    out = env.run(args, session="unread")
    path = str(REPO / "docs" / "rules" / "420-delegated-work.md")
    assert out["action"] == "block"
    assert out["message"].startswith("Task 0 ('implementer-s'): [agent-guard: refused launch of 'implementer-s': "
                                     "rule-guard:420] ")
    assert path in out["message"] and "read_file" in out["message"] and "Read tool" not in out["message"]
    assert [(r["agent_type"], r["outcome"], r["reason"]) for r in env.launches()] == [
        ("implementer-s", "refused", "rule-guard:420"), ("scribe", "refused", "call-refused")]
    _read_rule_420("unread")
    assert env.run(args, session="unread")["action"] == "modify"
    assert [r["outcome"] for r in env.launches()[2:]] == ["launched", "launched"]


def test_agent_guards_own_refusal_comes_first(env):
    out = env.run({"tasks": [{"goal": "ALPH-T9-004 build", "agent": "implementer-s"}]}, session="unread")
    assert out["action"] == "block" and "rule-guard" not in out["message"]


def test_a_delegated_childs_launch_is_not_refused_by_rule_guard(env):
    _child_row("kid")
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-s"}]}, session="kid")
    assert out["action"] == "modify"


def test_a_role_no_rule_covers_needs_no_read(env):
    assert env.run({"tasks": [{"goal": "ALPH-T9-002 notes", "agent": "scribe"}]}, session="unread")["action"] == "modify"


def test_a_failure_to_ask_rule_guard_lets_the_launch_through(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no")
    monkeypatch.setattr(rule_guard, "unread_rule_files", boom)
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-s"}]}, session="unread")
    assert out["action"] == "modify" and env.launches()[0]["outcome"] == "launched"
    assert bridge.drain_markers("unread") == ["[rule-guard degraded: RuntimeError - run doctor.py]"]
    env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-s"}] * 2}, session="unread")
    assert bridge.drain_markers("unread") == []                         # once per session


def test_no_time_left_to_ask_rule_guard_lets_the_launch_through_with_the_marker(env):
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-s"}]}, session="unread", budget=14)
    assert out["action"] == "modify"
    assert bridge.drain_markers("unread") == [delegate_adapter.RULE_OUT_OF_TIME]
    env.run({"tasks": [{"goal": "ALPH-T9-002 notes", "agent": "scribe"}]}, session="other", budget=14)
    assert bridge.drain_markers("other") == []                          # no rule covers it: nothing was skipped


def test_a_guard_that_cannot_be_imported_lets_the_launch_through_with_the_marker(env, monkeypatch):
    real = delegate_adapter.brain_module
    monkeypatch.setattr(delegate_adapter, "brain_module", lambda n: None if n == "rule_guard" else real(n))
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-s"}]}, session="unread")
    assert out["action"] == "modify"
    assert bridge.drain_markers("unread") == ["[rule-guard degraded: ImportError - run doctor.py]"]


def test_a_launch_with_no_session_id_is_let_through_silently(env):
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-s"}]}, session="")
    assert out["action"] == "modify" and bridge.drain_markers("unknown") == []


def test_an_unreadable_hooks_db_lets_the_launch_through(env, monkeypatch):
    env.db.write_bytes(b"not a database" * 200)
    queued = []
    monkeypatch.setattr(delegate_adapter, "queue_marker_once", lambda sid, text: queued.append(text))
    out = env.run({"tasks": [{"goal": "ALPH-T9-001 build", "agent": "implementer-s"}]}, session="unread")
    assert out["action"] == "modify"
    assert queued == ["[rule-guard degraded: hooks.db cannot be read - run doctor.py]"]


# ---------------------------------------------------------------- tied to the sources

def test_refusal_text_is_agent_guards_own(env, monkeypatch, tmp_path):
    """The same launch through agent_guard.main under Claude Code (the role files as its
    definitions): its marker and its reason, joined as the bridge joins them, are the Hermes
    block's message. A wording change on either side fails here."""
    import review_package
    brain = tmp_path / "claude-brain"
    shutil.copytree(REPO / ".hermes" / "agents", brain / ".claude" / "agents")
    home = tmp_path / "claude-home"
    home.mkdir()
    monkeypatch.setattr(agent_guard, "_REPO_ROOT", brain)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.setattr(review_package, "_repos", lambda: [])
    goal, context = "ALPH-T9-001 build piece 1", "brief here"
    claude = {"session_id": "claude-s1", "tool_name": "Agent", "tool_use_id": "toolu_1", "cwd": str(brain),
              "tool_input": {"subagent_type": "implementer-m", "description": goal, "prompt": context}}
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(claude).encode())))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        agent_guard.main()
    denied = json.loads(buf.getvalue())
    reason = denied["hookSpecificOutput"]["permissionDecisionReason"]
    out = env.run({"tasks": [{"goal": goal, "context": context, "agent": "implementer-m"}]})
    assert out["message"] == bridge._with_marker(denied["systemMessage"], reason)


def test_role_parameter_is_the_one_the_plugin_declares(env, monkeypatch):
    """The adapter reads the task key the `simplex` provider declares (stubbed Hermes API)."""
    import types
    api = types.ModuleType("agent.delegation_provider")
    api.ROUTE_KEYS = frozenset({"model", "provider", "reasoning_effort"})
    api.DelegationProvider = type("DelegationProvider", (), {})
    api.DelegationRouteError = ValueError
    package = types.ModuleType("agent")
    package.delegation_provider = api
    monkeypatch.setitem(sys.modules, "agent", package)
    monkeypatch.setitem(sys.modules, "agent.delegation_provider", api)
    import importlib.util
    path = REPO / "src" / "utils" / "agent_skills" / "hermes_bridge" / "delegation" / "__init__.py"
    spec = importlib.util.spec_from_file_location("hermes_simplex_delegation_for_adapter", path)
    plugin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plugin)
    (declared,) = plugin.SimplexDelegationProvider().task_parameters({})
    assert declared == delegate_adapter.ROLE_PARAMETER
    out = env.run({"tasks": [{"goal": "ALPH-T9-002 notes", declared: "scribe"}]})
    assert out["args"]["tasks"][0]["context"].startswith("[role: scribe]\n")
