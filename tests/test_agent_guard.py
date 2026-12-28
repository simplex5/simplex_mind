"""Agent guard (PreToolUse on Agent|Write|Skill): launch rules, the launch log, report-only
writes (SIMP-D1-079), and each session's own project's agents and skills (SIMP-D1-131, C12a)."""
import contextlib
import io
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import agent_guard
import project_resolver
import review_package
from memory import hook_state
from project_relay import fastcheck

REPO = Path(__file__).resolve().parent.parent

DEFS = {
    "scribe": "tools: Bash, Read, Edit, Write\nmodel: opus\neffort: low",
    "code-reviewer": "tools: Read, Grep, Bash, Write\nmodel: opus\neffort: high",
    "implementer": "tools: Read, Edit, Write, Bash\nmodel: opus\neffort: high",
    "designer": "tools: Read, Grep\nmodel: opus\neffort: high",
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    brain = tmp_path / "brain"
    agents = brain / ".claude" / "agents"
    agents.mkdir(parents=True)
    for name, body in DEFS.items():
        (agents / f"{name}.md").write_text(
            f"---\nname: {name}\ndescription: test agent: with a colon\n{body}\n---\n\nBody.\n",
            encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    work = tmp_path / "proj" / ".work"
    monkeypatch.setattr(agent_guard, "_REPO_ROOT", brain)
    # rule_guard reads its rule files under the same temp brain, which has none: it passes
    # every launch unless a test writes the file (SIMP-D2-223)
    import rule_guard
    monkeypatch.setattr(rule_guard, "_REPO_ROOT", brain)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    monkeypatch.setattr(review_package, "ROOT", brain)  # not this machine's real checkout and its worktrees
    monkeypatch.setattr(review_package, "_repos", lambda: [("ALPH", tmp_path / "proj")])
    monkeypatch.setattr(review_package, "CONFIG_PATH", tmp_path / "no-config.json")

    def run(tool_name="Agent", tool_input=None, agent_type=None, session_id="s1", raw=None, cwd=None):
        body = {"session_id": session_id, "tool_name": tool_name, "tool_input": tool_input or {},
                "tool_use_id": "toolu_1", "cwd": str(cwd or brain)}
        if agent_type:
            body["agent_type"] = agent_type
        payload = raw if raw is not None else json.dumps(body).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = agent_guard.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    def launches():
        con = sqlite3.connect(str(tmp_path / "hooks.db"))
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute("SELECT * FROM agent_launches ORDER BY id")]
        finally:
            con.close()

    def events():
        con = sqlite3.connect(str(tmp_path / "hooks.db"))
        try:
            return con.execute(
                "SELECT outcome, reason FROM hook_events WHERE hook='agent_guard' ORDER BY id").fetchall()
        finally:
            con.close()

    return SimpleNamespace(run=run, launches=launches, events=events, brain=brain, home=home,
                           work=work, tmp=tmp_path)


def _is_deny(out):
    return bool(out) and out["hookSpecificOutput"].get("permissionDecision") == "deny"


def _reason(out):
    return out["hookSpecificOutput"]["permissionDecisionReason"]


# ------------------------------------------------------------------ launches

def test_defined_type_launches_and_is_logged_with_its_files_settings(env):
    rc, out = env.run(tool_input={"subagent_type": "scribe", "description": "Record tickets",
                                  "prompt": "Update ALPH-D1-042 and ALPH-D1-043 as listed."})
    assert rc == 0 and out is None
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"]) == ("scribe", "launched", "definition-file")
    assert (row["model"], row["effort"]) == ("opus", "low")
    assert row["ticket"] == "ALPH-D1-042,ALPH-D1-043"
    assert row["tool_use_id"] == "toolu_1" and row["description"] == "Record tickets"


@pytest.mark.parametrize("agent_type", ["general-purpose", "claude", "fork", ""])
def test_type_without_definition_file_is_refused(env, agent_type):
    rc, out = env.run(tool_input={"subagent_type": agent_type, "prompt": "do things"})
    assert rc == 0 and _is_deny(out)
    shown = agent_type or "general-purpose"
    assert f"'{shown}' has no definition file" in _reason(out)
    assert "scribe" in _reason(out) and "Explore" in _reason(out)
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"]) == (shown, "refused", "no-definition-file")
    assert env.events()[-1][0] == "fired"


def test_missing_subagent_type_key_is_general_purpose(env):
    _, out = env.run(tool_input={"prompt": "x"})
    assert _is_deny(out) and "'general-purpose'" in _reason(out)


@pytest.mark.parametrize("agent_type", agent_guard.ALLOW_WITHOUT_FILE)
def test_allow_list_types_launch_without_a_file(env, agent_type):
    rc, out = env.run(tool_input={"subagent_type": agent_type, "prompt": "find it"})
    assert rc == 0 and out is None
    (row,) = env.launches()
    assert (row["outcome"], row["reason"], row["model"]) == ("launched", "allow-list", None)


def test_allow_list_is_the_five_the_user_chose():
    assert agent_guard.ALLOW_WITHOUT_FILE == (
        "Explore", "Plan", "claude-code-guide", "browser", "image-generator"
    )


@pytest.mark.parametrize("extra, word", [
    ({"model": "opus"}, "model"), ({"effort": "low"}, "effort"),
    ({"model": "haiku", "effort": "high"}, "model or effort"),
])
@pytest.mark.parametrize("agent_type", ["scribe", "Explore", "browser", "image-generator"])
def test_launch_with_its_own_model_or_effort_is_refused(env, extra, word, agent_type):
    _, out = env.run(tool_input={"subagent_type": agent_type, "prompt": "x", **extra})
    assert _is_deny(out) and f"must not set its own {word}" in _reason(out)
    (row,) = env.launches()
    assert row["outcome"] == "refused" and row["reason"].startswith("own-")


def test_plugin_agent_with_a_definition_in_its_plugin_launches(env):
    install = env.home / ".claude" / "plugins" / "cache" / "acme" / "1.0"
    (install / "agents").mkdir(parents=True)
    (install / "agents" / "helper.md").write_text(
        "---\nname: helper\nmodel: sonnet\neffort: medium\n---\n", encoding="utf-8")
    (env.home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"acme@market": [{"installPath": str(install)}]}}), encoding="utf-8")
    _, out = env.run(tool_input={"subagent_type": "acme:helper", "prompt": "x"})
    assert out is None
    assert env.launches()[0]["model"] == "sonnet"
    _, out = env.run(tool_input={"subagent_type": "acme:missing", "prompt": "x"})
    assert _is_deny(out)


def test_user_level_definition_counts(env):
    folder = env.home / ".claude" / "agents"
    folder.mkdir(parents=True)
    (folder / "mine.md").write_text("---\nname: mine\nmodel: opus\neffort: high\n---\n", encoding="utf-8")
    _, out = env.run(tool_input={"subagent_type": "mine", "prompt": "x"})
    assert out is None


def test_every_definition_in_this_repo_is_launchable():
    defs = agent_guard.load_definitions([REPO / ".claude" / "agents"])
    assert "scribe" in defs and "code-reviewer-m" in defs
    for name, d in defs.items():
        got = agent_guard.decide_launch({"subagent_type": name, "prompt": "x"}, defs, lambda t: None)
        assert got["kind"] == "allow", name
        assert d["model"] and d["effort"], name


# ------------------------------------------------------------------ report-only writes

def test_main_session_write_is_never_touched(env):
    rc, out = env.run("Write", {"file_path": str(env.brain / "x.py"), "content": "x"})
    assert rc == 0 and out is None
    assert env.events()[-1] == ("skipped", "main-session")


def test_report_only_agent_may_write_inside_the_scratch_folder(env):
    target = env.work / "ALPH-D1-001" / "review.md"
    rc, out = env.run("Write", {"file_path": str(target), "content": "x"}, agent_type="code-reviewer")
    assert rc == 0 and out is None
    assert env.events()[-1] == ("skipped", "write:code-reviewer:report-file")


def test_report_only_agent_may_write_in_the_brains_own_scratch_folder(env):
    """SIMP-D1-088: every registered checkout's .work is a scratch root, the brain's too."""
    target = review_package.ROOT / ".work" / "SIMP-D1-001" / "review.md"
    _, out = env.run("Write", {"file_path": str(target), "content": "x"}, agent_type="code-reviewer")
    assert out is None
    assert env.events()[-1] == ("skipped", "write:code-reviewer:report-file")


def test_the_brain_and_this_checkout_ignore_the_scratch_folder():
    lines = (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".work/" in lines


@pytest.mark.parametrize("path", ["{brain}/src/x.py", "relative/x.py", "{work}/../escape.md", ""])
def test_report_only_agent_is_refused_outside_the_scratch_folder(env, path):
    target = path.format(brain=env.brain, work=env.work)
    _, out = env.run("Write", {"file_path": target, "content": "x"}, agent_type="code-reviewer")
    assert _is_deny(out)
    assert "may write only its report" in _reason(out)
    # The folder list itself must name the scratch folder - not just the refused path, which can contain it.
    roots_part = _reason(out).split(" under ", 1)[1].split(". '", 1)[0]
    assert str(env.work) in roots_part
    assert env.events()[-1] == ("fired", "write:code-reviewer:outside-scratch")


@pytest.mark.parametrize("agent_type, reason", [
    ("scribe", "not-report-only"), ("implementer", "not-report-only"),
    ("designer", "not-report-only"), ("someone-else", "no-definition"),
])
def test_other_agents_writes_are_not_decided_here(env, agent_type, reason):
    _, out = env.run("Write", {"file_path": str(env.brain / "x.py"), "content": "x"}, agent_type=agent_type)
    assert out is None
    assert env.events()[-1] == ("skipped", f"write:{agent_type}:{reason}")


def test_this_repos_reviewer_is_report_only_and_its_scribe_is_not():
    """The property, not the list: project branches carry other agent files."""
    defs = agent_guard.load_definitions([REPO / ".claude" / "agents"])
    reviewer, scribe = defs["code-reviewer-m"]["tools"], defs["scribe"]["tools"]
    assert "Write" in reviewer and "Edit" not in reviewer
    assert "Write" in scribe and "Edit" in scribe


def test_this_repos_implementer_writes_code_and_cannot_launch(tmp_path):
    """SIMP-D1-085: the brain's implementer edits the checkout, so the write rule leaves it
    alone, and it holds no Agent tool, so it cannot hand its piece on."""
    defs = agent_guard.load_definitions([REPO / ".claude" / "agents"])
    tools = defs["implementer-m"]["tools"]
    assert {"Edit", "Write", "Bash"} <= set(tools)
    assert "Agent" not in tools
    got = agent_guard.decide_write("implementer-m", str(REPO / "src" / "x.py"), defs, tmp_path)
    assert (got["kind"], got["reason"]) == ("skip", "not-report-only")


# ------------------------------------------------------------------ bad input never opens the gate

def test_unreadable_definition_file_is_skipped_not_a_crash(env):
    agents = env.brain / ".claude" / "agents"
    (agents / "latin.md").write_bytes("---\nname: latin\ndescription: caf\xe9\n---\n".encode("latin-1"))
    (agents / "wide.md").write_bytes("---\nname: wide\n---\n".encode("utf-16"))
    _, out = env.run(tool_input={"subagent_type": "general-purpose", "prompt": "x"})
    assert _is_deny(out), "a bad file in the folder must not open the gate"
    assert env.launches()[-1]["outcome"] == "refused"
    assert env.events()[-1][0] == "fired"


def test_definition_with_a_byte_order_mark_is_still_a_definition(env):
    (env.brain / ".claude" / "agents" / "bom.md").write_bytes(
        b"\xef\xbb\xbf---\nname: bom\nmodel: opus\neffort: high\n---\n")
    _, out = env.run(tool_input={"subagent_type": "bom", "prompt": "x"})
    assert out is None and env.launches()[-1]["model"] == "opus"


@pytest.mark.parametrize("registry", [
    '{"plugins": {"acme@market": {"installPath": "/nowhere"}}}',
    '{"plugins": {"acme@market": ["not-a-dict"]}}',
    '{"plugins": ["a list"]}', 'not json', '[]',
])
def test_odd_plugin_registry_is_no_definition(env, registry):
    folder = env.home / ".claude" / "plugins"
    folder.mkdir(parents=True)
    (folder / "installed_plugins.json").write_text(registry, encoding="utf-8")
    _, out = env.run(tool_input={"subagent_type": "acme:helper", "prompt": "x"})
    assert _is_deny(out)
    assert env.launches()[-1]["reason"] == "no-definition-file"


def test_unresolvable_write_path_is_refused(env):
    _, out = env.run("Write", {"file_path": "~no-such-user-xyz/report.md", "content": "x"},
                     agent_type="code-reviewer")
    assert _is_deny(out)


def test_tools_written_as_a_yaml_list(env):
    (env.brain / ".claude" / "agents" / "lister.md").write_text(
        "---\nname: lister\ntools:\n  - Read\n  - Write\nmodel: opus\neffort: high\n---\n",
        encoding="utf-8")
    _, out = env.run("Write", {"file_path": str(env.brain / "x.py"), "content": "x"}, agent_type="lister")
    assert _is_deny(out)


def test_quoted_flow_list_and_zero_indent_block_list(env):
    agents = env.brain / ".claude" / "agents"
    (agents / "quoted.md").write_text(
        '---\nname: quoted\ntools: ["Write", "Read"]\nmodel: opus\neffort: high\n---\n', encoding="utf-8")
    (agents / "flush.md").write_text(
        "---\nname: flush\ntools:\n- Read\n- 'Write'\nmodel: opus\neffort: high\n---\n", encoding="utf-8")
    defs = agent_guard.load_definitions([agents])
    assert defs["quoted"]["tools"] == ["Write", "Read"]
    assert defs["flush"]["tools"] == ["Read", "Write"]
    assert defs["flush"]["model"] == "opus", "the key after a block list is still read"


def test_report_only_rule_binds_brain_definitions_only(env):
    """A user-level or plugin agent with Write and no Edit may be a real writer."""
    folder = env.home / ".claude" / "agents"
    folder.mkdir(parents=True)
    (folder / "creator.md").write_text(
        "---\nname: creator\ntools: Write, Read\nmodel: opus\neffort: high\n---\n", encoding="utf-8")
    _, out = env.run("Write", {"file_path": str(env.brain / "x.md"), "content": "x"}, agent_type="creator")
    assert out is None
    assert env.events()[-1] == ("skipped", "write:creator:not-a-brain-definition")
    _, out = env.run("Write", {"file_path": str(env.brain / "x.md"), "content": "x"},
                     agent_type="acme:helper")
    assert out is None
    assert env.events()[-1] == ("skipped", "write:acme:helper:no-definition")


def test_model_inherit_counts_as_no_model(env):
    (env.brain / ".claude" / "agents" / "heir.md").write_text(
        "---\nname: heir\nmodel: inherit\neffort: high\n---\n", encoding="utf-8")
    env.run(tool_input={"subagent_type": "heir", "prompt": "x"})
    assert env.launches()[-1]["reason"] == "definition-file:no-model"


def test_definition_without_effort_launches_and_says_so(env):
    (env.brain / ".claude" / "agents" / "loose.md").write_text(
        "---\nname: loose\nmodel: opus\n---\n", encoding="utf-8")
    _, out = env.run(tool_input={"subagent_type": "loose", "prompt": "x"})
    assert out is None
    assert env.launches()[-1]["reason"] == "definition-file:no-effort"


# ------------------------------------------------------------------ the project rule (C12a)

@pytest.fixture
def projects(env, monkeypatch):
    """alpha and beta registered in a temp projects.yaml; generated agents of both on disk;
    the stamp read (fastcheck) on the same temp hooks.db the guard logs to."""
    yaml_path = env.tmp / "projects.yaml"
    yaml_path.write_text("machine: T9\nprojects:\n"
                         + "".join(f"  {n}:\n    path: {env.tmp / n}\n    ticket_prefix: {n.upper()[:4]}\n"
                                   for n in ("alpha", "beta")), encoding="utf-8")
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(env.tmp / "hooks.db"))
    agents = env.brain / ".claude" / "agents"
    for name in ("alpha--builder", "beta--builder", "gamma--builder"):
        (agents / f"{name}.md").write_text(
            f"---\nname: {name}\nmodel: opus\neffort: high\n---\n", encoding="utf-8")

    def stamp(project=None, session_id="s1"):
        hook_state.stamp_session_start(session_id, project=project)

    def setting(name):
        cfg = env.tmp / "cfg" / "config.json"
        cfg.parent.mkdir(exist_ok=True)
        cfg.write_text(json.dumps({"active_project": name}), encoding="utf-8")
        monkeypatch.setattr(project_resolver, "_CONFIG_JSON", cfg)
    return SimpleNamespace(stamp=stamp, setting=setting)


def test_own_projects_agent_launches(env, projects):
    projects.stamp("alpha")
    rc, out = env.run(tool_input={"subagent_type": "alpha--builder", "prompt": "x"})
    assert rc == 0 and out is None
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"]) == ("alpha--builder", "launched", "definition-file")


def test_other_projects_agent_is_refused_and_logged(env, projects):
    projects.stamp("alpha")
    rc, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"})
    assert rc == 0 and _is_deny(out)
    text = ("[agent-guard: refused agent 'beta--builder': it belongs to project beta, "
            "this session works in alpha]")
    assert out["systemMessage"] == text
    assert text in _reason(out)
    assert ("start a session in beta: run `simplex project use beta` in this session, then /clear (or start a "
            "fresh session).") in _reason(out)
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"]) == ("beta--builder", "refused", "other-project")
    assert (row["model"], row["effort"]) == ("opus", "high")
    assert env.events()[-1] == ("fired", "launch:beta--builder:other-project")


def test_own_projects_skill_runs(env, projects):
    projects.stamp("alpha")
    rc, out = env.run("Skill", {"skill": "alpha--release"})
    assert rc == 0 and out is None
    assert env.events()[-1] == ("skipped", "skill:alpha--release:own-project")
    assert env.launches() == []


def test_other_projects_skill_is_refused_and_logged_as_an_event(env, projects):
    projects.stamp("alpha")
    rc, out = env.run("Skill", {"skill": "beta--release", "args": "now"})
    assert rc == 0 and _is_deny(out)
    assert out["systemMessage"] == ("[agent-guard: refused skill 'beta--release': it belongs to "
                                    "project beta, this session works in alpha]")
    assert "`simplex project use beta`" in _reason(out)
    assert env.events()[-1] == ("fired", "skill:beta--release:other-project")
    assert env.launches() == []          # a skill is not a launch


def test_skill_in_slash_form_meets_the_project_rule(env, projects):
    projects.stamp("alpha")
    _, out = env.run("Skill", {"skill": "/beta--release"})
    assert _is_deny(out) and "refused skill 'beta--release'" in out["systemMessage"]
    assert env.events()[-1] == ("fired", "skill:beta--release:other-project")
    _, out = env.run("Skill", {"skill": "/alpha--release"})
    assert out is None and env.events()[-1] == ("skipped", "skill:alpha--release:own-project")


@pytest.mark.parametrize("tool, tool_input, kind, name", [
    ("Agent", {"subagent_type": "alpha--builder", "prompt": "x"}, "agent", "alpha--builder"),
    ("Skill", {"skill": "alpha--release"}, "skill", "alpha--release"),
])
def test_branch_mode_stamp_refuses_every_project_name(env, projects, tool, tool_input, kind, name):
    projects.stamp(None)                     # a stamp with no project: branch mode
    projects.setting("alpha")                # a later setting does not change this session
    _, out = env.run(tool, tool_input)
    assert _is_deny(out)
    assert out["systemMessage"] == (f"[agent-guard: refused {kind} '{name}': it belongs to project "
                                    f"alpha, this session has no project (branch mode)]")


def test_no_stamp_falls_back_to_simplex_project_then_the_setting(env, projects, monkeypatch):
    projects.setting("beta")
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"}, session_id="old")
    assert out is None                       # no stamp, no SIMPLEX_PROJECT: the setting (beta)
    _, out = env.run(tool_input={"subagent_type": "alpha--builder", "prompt": "x"}, session_id="old")
    assert _is_deny(out) and "this session works in beta" in out["systemMessage"]
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")   # SIMPLEX_PROJECT comes before the setting
    _, out = env.run(tool_input={"subagent_type": "alpha--builder", "prompt": "x"}, session_id="old")
    assert out is None
    _, out = env.run("Skill", {"skill": "beta--release"}, session_id="old")
    assert _is_deny(out) and "this session works in alpha" in out["systemMessage"]
    monkeypatch.setenv("SIMPLEX_PROJECT", "nosuch")  # an unregistered export is passed over
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"}, session_id="old")
    assert out is None


def test_no_stamp_no_export_no_setting_is_no_project(env, projects):
    _, out = env.run(tool_input={"subagent_type": "alpha--builder", "prompt": "x"}, session_id="old")
    assert _is_deny(out) and "this session has no project (branch mode)" in out["systemMessage"]


def test_a_hermes_session_takes_its_project_from_its_record(env, projects, monkeypatch):
    """SIMP-D1-260: the record answers, live, and with no record the stamp
    (memory SIMP-M-D1-298); never the export or the setting; the same answer
    as the resolver."""
    monkeypatch.setenv("HERMES_SESSION_ID", "s1")
    projects.setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "beta")
    hook_state.set_state("other", "x", {})
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"})
    assert _is_deny(out) and "this session has no project (branch mode)" in out["systemMessage"]   # neither
    projects.stamp("alpha")
    _, out = env.run(tool_input={"subagent_type": "alpha--builder", "prompt": "x"})
    assert out is None                                   # no record: the stamp's project
    hook_state.set_hermes_project("s1", "beta", "use")   # the record wins over the stamp
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"})
    assert out is None
    _, out = env.run("Skill", {"skill": "alpha--release"})
    assert _is_deny(out) and "this session works in beta" in out["systemMessage"]
    for record in ("alpha", "", "nosuch"):
        hook_state.set_hermes_project("s1", record, "use")
        project_resolver.use_session("s1")
        resolved = project_resolver.get_active_project()
        assert agent_guard.session_project("s1") == (resolved["name"] if resolved else None)


def test_a_hermes_child_follows_its_parent_in_the_guard(env, projects):
    """No HERMES_SESSION_ID: the child's row marks it Hermes."""
    projects.stamp(None, session_id="child")
    hook_state.set_hermes_project("parent", "beta", "use")
    hook_state.set_hermes_follow("child", "parent")
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"}, session_id="child")
    assert out is None
    hook_state.set_hermes_project("parent", "alpha", "use")
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"}, session_id="child")
    assert _is_deny(out) and "this session works in alpha" in out["systemMessage"]


def test_an_unreadable_hermes_record_degrades_the_guard(env, projects):
    hook_state.set_state("other", "x", {})
    conn = hook_state.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) VALUES ('s1', 'hermes_project', '[1]')")
    conn.commit()
    conn.close()
    with pytest.raises(RuntimeError):
        agent_guard.session_project("s1")
    rc, out = env.run(tool_input={"subagent_type": "alpha--builder", "prompt": "x"})
    assert rc == 0 and out == {"systemMessage": "[agent-guard degraded: RuntimeError: run doctor.py]"}


def test_an_agy_session_takes_its_project_from_its_record(env, projects, monkeypatch):
    """SIMP-D1-341: an Antigravity session resolves from agy_project (or stamp
    fallback), never SIMPLEX_PROJECT or config.json; matches project_resolver."""
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "s1")
    projects.setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "beta")
    hook_state.set_state("other", "x", {})
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"})
    assert _is_deny(out) and "this session has no project (branch mode)" in out["systemMessage"]
    projects.stamp("alpha")
    _, out = env.run(tool_input={"subagent_type": "alpha--builder", "prompt": "x"})
    assert out is None                                   # no record: stamp fallback
    hook_state.set_agy_project("s1", "beta", "use")      # record wins over stamp
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"})
    assert out is None
    _, out = env.run("Skill", {"skill": "alpha--release"})
    assert _is_deny(out) and "this session works in beta" in out["systemMessage"]
    for record in ("alpha", "", "nosuch"):
        hook_state.set_agy_project("s1", record, "use")
        project_resolver.use_session("s1")
        resolved = project_resolver.get_active_project()
        assert agent_guard.session_project("s1") == (resolved["name"] if resolved else None)


def test_an_agy_child_follows_its_parent_and_root_in_the_guard(env, projects, monkeypatch):
    """Follow row works without env; unstamped subagent falls back to root."""
    projects.stamp(None, session_id="child")
    hook_state.set_agy_project("parent", "beta", "use")
    hook_state.set_agy_follow("child", "parent")
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"}, session_id="child")
    assert out is None
    hook_state.set_agy_project("parent", "alpha", "use")
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"}, session_id="child")
    assert _is_deny(out) and "this session works in alpha" in out["systemMessage"]

    # Unstamped subagent via ANTIGRAVITY_ROOT_CONVERSATION_ID
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "sub-2")
    monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", "parent")
    assert agent_guard.session_project("sub-2") == "alpha"


def test_an_unreadable_agy_record_degrades_the_guard(env, projects):
    hook_state.set_state("other", "x", {})
    conn = hook_state.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) VALUES ('s1', 'agy_project', '[1]')")
    conn.commit()
    conn.close()
    with pytest.raises(RuntimeError, match="Antigravity"):
        agent_guard.session_project("s1")
    rc, out = env.run(tool_input={"subagent_type": "alpha--builder", "prompt": "x"})
    assert rc == 0 and out == {"systemMessage": "[agent-guard degraded: RuntimeError: run doctor.py]"}


def test_the_stamp_wins_over_export_and_setting(env, projects, monkeypatch):
    projects.stamp("alpha")
    projects.setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "beta")
    _, out = env.run(tool_input={"subagent_type": "alpha--builder", "prompt": "x"})
    assert out is None
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x"})
    assert _is_deny(out)


@pytest.mark.parametrize("tool, tool_input, reason", [
    ("Agent", {"subagent_type": "scribe", "prompt": "x"}, "launch:scribe:definition-file"),
    ("Agent", {"subagent_type": "Explore", "prompt": "x"}, "launch:Explore:allow-list"),
    ("Skill", {"skill": "checklist-pass"}, "skill:checklist-pass:not-a-project-skill"),
    ("Skill", {"skill": "superpowers:brainstorming"}, "skill:superpowers:brainstorming:not-a-project-skill"),
    ("Skill", {"skill": "gamma--release"}, "skill:gamma--release:not-a-project-skill"),
    ("Agent", {"subagent_type": "gamma--builder", "prompt": "x"}, "launch:gamma--builder:definition-file"),
])
def test_names_that_are_not_a_registered_projects_are_untouched(env, projects, tool, tool_input, reason):
    projects.stamp("alpha")
    _, out = env.run(tool, tool_input)
    assert out is None
    assert env.events()[-1] == ("skipped", reason)


def test_plugin_agent_is_untouched_by_the_project_rule(env, projects):
    install = env.home / ".claude" / "plugins" / "cache" / "acme" / "1.0"
    (install / "agents").mkdir(parents=True)
    (install / "agents" / "helper.md").write_text(
        "---\nname: helper\nmodel: sonnet\neffort: medium\n---\n", encoding="utf-8")
    (env.home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"acme@market": [{"installPath": str(install)}]}}), encoding="utf-8")
    projects.stamp(None)
    _, out = env.run(tool_input={"subagent_type": "acme:helper", "prompt": "x"})
    assert out is None


def test_unregistered_prefix_still_meets_the_no_definition_rule(env, projects):
    projects.stamp("alpha")
    _, out = env.run(tool_input={"subagent_type": "delta--builder", "prompt": "x"})
    assert _is_deny(out) and "has no definition file" in _reason(out)
    assert env.launches()[-1]["reason"] == "no-definition-file"


def test_own_projects_agent_without_a_file_meets_the_no_definition_rule(env, projects):
    projects.stamp("alpha")
    _, out = env.run(tool_input={"subagent_type": "alpha--missing", "prompt": "x"})
    assert _is_deny(out) and env.launches()[-1]["reason"] == "no-definition-file"


def test_own_model_check_comes_before_the_project_rule(env, projects):
    projects.stamp("alpha")
    _, out = env.run(tool_input={"subagent_type": "beta--builder", "prompt": "x", "model": "haiku"})
    assert _is_deny(out) and "must not set its own model" in _reason(out)
    assert env.launches()[-1]["reason"] == "own-model"


def test_names_with_no_stamp_read_for_shared_agents(env, projects, monkeypatch):
    def boom(session_id):
        raise AssertionError("stamp read for a shared agent")
    monkeypatch.setattr(fastcheck, "stamp_state", boom)
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": "x"})
    assert out is None
    _, out = env.run("Skill", {"skill": "checklist-pass"})
    assert out is None


def test_unreadable_hooks_db_degrades_and_fails_open(env, projects, monkeypatch):
    def boom(session_id):
        raise sqlite3.OperationalError("locked")
    monkeypatch.setattr(fastcheck, "stamp_state", boom)
    rc, out = env.run("Skill", {"skill": "beta--release"})
    assert rc == 0 and "agent-guard degraded: OperationalError" in out["systemMessage"]
    assert "hookSpecificOutput" not in out


def test_project_slug_rule_is_the_generators():
    from project_relay import generator
    assert project_resolver._PROJECT_NAME_RE.pattern == generator._PROJECT_RE.pattern


def test_generated_names_split_back_into_their_project(env, projects):
    """The names the generator writes for an agent and a skill read back as their project."""
    from project_relay import generator, manifest
    role = manifest.Role(name="code-reviewer", description="d", claude_code={"model": "opus"},
                         body="Body.\n", source=env.tmp, owner="alpha")
    agent_file = env.tmp / "agent.md"
    agent_file.write_bytes(generator.render_agent("alpha", role))
    agent_name = agent_guard.parse_definition(agent_file)["name"]
    folder = env.tmp / "proc"
    folder.mkdir()
    (folder / "SKILL.md").write_text("---\nname: release\ndescription: d\n---\nSteps.\n", encoding="utf-8")
    skill_md = generator.render_procedure(
        "beta", manifest.Procedure(name="release", source=folder, owner="beta"))["SKILL.md"]
    (folder / "out.md").write_bytes(skill_md)
    skill_name = agent_guard.parse_definition(folder / "out.md")["name"]
    assert (agent_name, skill_name) == ("alpha--code-reviewer", "beta--release")
    assert (agent_guard.name_project(agent_name), agent_guard.name_project(skill_name)) == ("alpha", "beta")
    # a size variant (spec 3.4, SIMP-D1-200) reads back as its project too
    sized = manifest.Role(name="frontend-engineer", description="d", body="Body.\n", source=env.tmp, owner="alpha",
                          claude_code={"sizes": {"m": {"model": "opus", "effort": "medium"}}})
    agent_file.write_bytes(generator.render_agent("alpha", sized, "m"))
    definition = agent_guard.parse_definition(agent_file)
    assert (definition["name"], definition["model"], definition["effort"]) == (
        "alpha--frontend-engineer-m", "opus", "medium")
    assert agent_guard.name_project(definition["name"]) == "alpha"


# ------------------------------------------------------------------ the size rule (SIMP-D1-202)

SIZED = ("implementer-s", "implementer-m", "implementer-l", "code-reviewer-m", "code-reviewer-l",
         "rechecker")


def _write_agent(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.md").write_text(
        f"---\nname: {name}\nmodel: opus\neffort: high\n---\n", encoding="utf-8")


def _ticket_db(path, rows, with_size=True):
    """A minimal tickets.db: (id, size) rows; with_size=False is a database from before v6."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        if with_size:
            con.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, title TEXT, size TEXT)")
            con.executemany("INSERT INTO tickets (id, title, size) VALUES (?, 't', ?)", rows)
        else:
            con.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, title TEXT)")
            con.executemany("INSERT INTO tickets (id, title) VALUES (?, 't')", [(r[0],) for r in rows])
        con.commit()
    finally:
        con.close()


@pytest.fixture
def sized(env, projects, monkeypatch):
    """The brain's sized agents on disk; alpha's tickets.db holds one ticket per size and one
    unsized; the brain (SIMP) database path points into the temp brain."""
    for name in SIZED:
        _write_agent(env.brain / ".claude" / "agents", name)
    monkeypatch.setitem(project_resolver._SIMPLEX_MIND_ENTRY, "path", str(env.brain))
    _ticket_db(env.tmp / "alpha" / "database" / "tickets.db", [
        ("ALPH-T9-001", "S"), ("ALPH-T9-002", "M"), ("ALPH-T9-003", "L"), ("ALPH-T9-004", None)])
    projects.stamp("alpha")

    def launch(agent_type, description="", prompt="x", **extra):
        return env.run(tool_input={"subagent_type": agent_type, "description": description,
                                   "prompt": prompt, **extra})
    return launch


def test_small_variant_on_a_large_ticket_is_refused_and_logged(env, sized):
    rc, out = sized("implementer-s", "Build ALPH-T9-003 piece 1")
    assert rc == 0 and _is_deny(out)
    assert out["systemMessage"] == "[agent-guard: refused launch of 'implementer-s': size-mismatch]"
    assert "ALPH-T9-003 is size L" in _reason(out) and "use 'implementer-l'" in _reason(out)
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"]) == ("implementer-s", "refused", "size-mismatch")
    assert row["ticket"] == "ALPH-T9-003"
    assert env.events()[-1] == ("fired", "launch:implementer-s:size-mismatch")


def test_matching_variant_launches_with_todays_reason(env, sized):
    rc, out = sized("implementer-m", "Build ALPH-T9-002")
    assert rc == 0 and out is None
    (row,) = env.launches()
    assert (row["outcome"], row["reason"]) == ("launched", "definition-file")


def test_ticket_without_a_size_is_refused_with_the_command(env, sized):
    _, out = sized("implementer-m", "Build ALPH-T9-004")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "size-unset"
    assert ("python3 src/utils/agent_skills/tickets/ticket_update.py --id ALPH-T9-004 --size S|M|L "
            '--note "Size <X>: <reason>"') in _reason(out)


def test_sized_launch_naming_no_ticket_is_refused(env, sized):
    _, out = sized("implementer-m", "Build the thing", "no id here")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "size-no-ticket"
    assert "launch description" in _reason(out)


@pytest.mark.parametrize("tid", ["ZZZZ-T9-001", "ALPH-T9-099", "SIMP-T9-001"])
def test_ticket_in_no_database_is_refused(env, sized, tid):
    """An unregistered prefix, a registered one with no such row, and a database that does not exist."""
    _, out = sized("implementer-m", f"Build {tid}")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "size-ticket-not-found"
    assert tid in _reason(out)


def test_first_id_in_the_description_wins_else_the_prompts(env, sized):
    _, out = sized("implementer-m", "Build ALPH-T9-002 (see ALPH-T9-003)", "ALPH-T9-001 first")
    assert out is None
    _, out = sized("implementer-m", "Build it", "Work ALPH-T9-003, then ALPH-T9-002")
    assert _is_deny(out) and "ALPH-T9-003 is size L" in _reason(out)


@pytest.mark.parametrize("agent_type, tid, allowed", [
    ("code-reviewer-m", "ALPH-T9-001", False), ("code-reviewer-l", "ALPH-T9-002", False),
    ("code-reviewer-m", "ALPH-T9-002", True), ("code-reviewer-l", "ALPH-T9-003", True),
    ("rechecker", "ALPH-T9-001", False), ("rechecker", "ALPH-T9-002", True),
    ("rechecker", "ALPH-T9-003", True),
])
def test_review_roles(env, sized, agent_type, tid, allowed):
    _, out = sized(agent_type, f"Review {tid}")
    assert (out is None) is allowed
    if not allowed:
        assert env.launches()[-1]["reason"] == "size-mismatch"
        if tid == "ALPH-T9-001":
            assert "S tickets get no review agent" in _reason(out) and "Re-size the ticket to M first" in _reason(out)
        else:
            assert "use 'code-reviewer-m'" in _reason(out)


@pytest.mark.parametrize("declared, launched, tid, allowed", [
    (("m", "l"), "m", "ALPH-T9-001", True),     # S ticket, no -s: the smallest larger
    (("m", "l"), "l", "ALPH-T9-001", False),
    (("s",), "s", "ALPH-T9-003", True),          # L ticket, only -s: the largest declared
    (("s", "m", "l"), "m", "ALPH-T9-002", True),
    (("s", "m", "l"), "l", "ALPH-T9-002", False),
    (("s", "m", "l"), "s", "ALPH-T9-001", True),
])
def test_partly_sized_project_role(env, sized, declared, launched, tid, allowed):
    for x in declared:
        _write_agent(env.brain / ".claude" / "agents", f"alpha--builder-{x}")
    _, out = sized(f"alpha--builder-{launched}", f"Build {tid}")
    assert (out is None) is allowed, out


def test_expected_variant_rule():
    defs = {f"r-{x}": {"source": "project"} for x in ("m", "l")}
    assert [agent_guard.expected_variant("r", t, defs) for t in "SML"] == ["r-m", "r-m", "r-l"]
    defs = {"r-s": {"source": "project"}, "r-m": {"source": "user"}}
    assert [agent_guard.expected_variant("r", t, defs) for t in "SML"] == ["r-s", "r-s", "r-s"]


def test_unsized_agents_never_read_a_ticket(env, sized, monkeypatch):
    def boom(tid):
        raise AssertionError(f"ticket lookup for an unsized agent: {tid}")
    monkeypatch.setattr(agent_guard, "ticket_size", boom)
    user = env.home / ".claude" / "agents"
    _write_agent(user, "foo-s")
    install = env.home / ".claude" / "plugins" / "cache" / "acme" / "1.0"
    _write_agent(install / "agents", "helper-m")
    (env.home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"acme@market": [{"installPath": str(install)}]}}), encoding="utf-8")
    for agent_type in ("scribe", "alpha--builder", "foo-s", "acme:helper-m", "Explore"):
        _, out = sized(agent_type, "Work ALPH-T9-003")
        assert out is None, agent_type
    assert {r["outcome"] for r in env.launches()} == {"launched"}


def test_database_read_error_degrades_and_fails_open(env, sized):
    (env.tmp / "alpha" / "database" / "tickets.db").write_bytes(b"not a database at all" * 100)
    rc, out = sized("implementer-m", "Build ALPH-T9-002")
    assert rc == 0 and "agent-guard degraded: DatabaseError" in out["systemMessage"]
    assert "hookSpecificOutput" not in out
    assert env.events()[-1] == ("degraded", "DatabaseError")


def test_lookup_routes_by_prefix_and_creates_nothing(env, sized):
    """The active project is alpha; a SIMP id is read from the brain's database, never alpha's."""
    brain_db = env.brain / "database" / "tickets.db"
    assert agent_guard.ticket_size("SIMP-T9-001") is None
    assert not brain_db.exists(), "a read-only lookup must create no file"
    _ticket_db(brain_db, [("SIMP-T9-001", "L"), ("ALPH-T9-001", "M")])
    assert agent_guard.ticket_size("SIMP-T9-001") == "L"
    assert agent_guard.ticket_size("ALPH-T9-001") == "S"      # alpha's own row, not the brain's
    assert agent_guard.ticket_size("SIMP-T9-002") is None


def test_database_without_a_size_column_reads_as_no_size(env, sized):
    _ticket_db(env.tmp / "beta" / "database" / "tickets.db", [("BETA-T9-001", None)], with_size=False)
    assert agent_guard.ticket_size("BETA-T9-001") == agent_guard.NO_SIZE
    _, out = sized("implementer-m", "Build BETA-T9-001")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "size-unset"


def test_own_model_check_comes_before_the_size_rule(env, sized):
    _, out = sized("implementer-s", "Build ALPH-T9-003", model="haiku")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "own-model"


def test_no_lookup_leaves_the_size_rule_out():
    defs = {"implementer-s": {"source": "project", "model": "opus", "effort": "high"}}
    got = agent_guard.decide_launch({"subagent_type": "implementer-s", "prompt": "x"}, defs, lambda t: None)
    assert (got["kind"], got["reason"]) == ("allow", "definition-file")


def test_every_sized_definition_in_this_repo_launches_for_a_size_it_serves():
    defs = agent_guard.load_definitions([REPO / ".claude" / "agents"])
    found = []
    for name, d in defs.items():
        variant = agent_guard.size_variant(name, d)
        if not variant:
            continue
        found.append(name)
        size = "M" if variant[1] is None else variant[1].upper()
        got = agent_guard.decide_launch({"subagent_type": name, "description": "Do SIMP-D1-001"},
                                        defs, lambda t: None, ticket_size=lambda t, s=size: s)
        assert got["kind"] == "allow", (name, got["message"])
    assert set(SIZED) <= set(found)


def test_size_names_match_the_manifest():
    from project_relay import manifest
    assert agent_guard.SIZE_NAMES == manifest.SIZE_NAMES



# ------------------------------------------------------------------ the fast rule (SIMP-D1-208)

FAST = ("prototyper", "project-prototyper")


def _fast_db(path, rows, with_fast=True):
    """A minimal tickets.db: (id, size, fast_base) rows; with_fast=False is one from before v7."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        if with_fast:
            con.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, title TEXT, size TEXT, fast_base TEXT)")
            con.executemany("INSERT INTO tickets (id, title, size, fast_base) VALUES (?, 't', ?, ?)", rows)
        else:
            con.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, title TEXT, size TEXT)")
            con.executemany("INSERT INTO tickets (id, title, size) VALUES (?, 't', ?)",
                            [r[:2] for r in rows])
        con.commit()
    finally:
        con.close()


@pytest.fixture
def fast(env, sized):
    """The two prototypers and the sized agents on disk; alpha's tickets.db holds a marked
    M ticket, an unmarked M ticket, an empty-string mark and an unmarked S ticket."""
    for name in FAST:
        _write_agent(env.brain / ".claude" / "agents", name)
    alpha_db = env.tmp / "alpha" / "database" / "tickets.db"
    alpha_db.unlink()                                   # the size rule's database, rebuilt with the column
    _fast_db(alpha_db, [
        ("ALPH-T9-001", "M", "5cf7407"), ("ALPH-T9-002", "M", None), ("ALPH-T9-003", None, ""),
        ("ALPH-T9-004", "S", None)])
    return sized


@pytest.mark.parametrize("agent_type", FAST)
def test_prototyper_on_a_marked_ticket_launches(env, fast, agent_type):
    rc, out = fast(agent_type, "Build ALPH-T9-001 fast")
    assert rc == 0 and out is None
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"]) == (agent_type, "launched", "definition-file")
    assert row["ticket"] == "ALPH-T9-001"


@pytest.mark.parametrize("agent_type", FAST)
@pytest.mark.parametrize("tid", ["ALPH-T9-002", "ALPH-T9-003", "ALPH-T9-004"])
def test_prototyper_on_an_unmarked_ticket_is_refused_with_the_command(env, fast, agent_type, tid):
    rc, out = fast(agent_type, f"Build {tid} fast")
    assert rc == 0 and _is_deny(out)
    assert out["systemMessage"] == f"[agent-guard: refused launch of '{agent_type}': fast-unset]"
    assert f"{tid} has no fast mark" in _reason(out)
    assert (f"python3 src/utils/agent_skills/tickets/ticket_update.py --id {tid} --fast "
            "<base sha>") in _reason(out)
    assert "Unmarked work goes to the sized implementers" in _reason(out)
    (row,) = env.launches()
    assert (row["outcome"], row["reason"]) == ("refused", "fast-unset")
    assert env.events()[-1] == ("fired", f"launch:{agent_type}:fast-unset")


def test_prototyper_naming_no_ticket_is_refused(env, fast):
    _, out = fast("prototyper", "Build the idea", "no id here")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "fast-no-ticket"
    assert "launch description" in _reason(out) and "fast mark" in _reason(out)


@pytest.mark.parametrize("tid", ["ZZZZ-T9-001", "ALPH-T9-099", "SIMP-T9-001"])
def test_prototyper_on_a_ticket_in_no_database_is_refused(env, fast, tid):
    """An unregistered prefix, a registered one with no such row, and a database that does not exist."""
    _, out = fast("project-prototyper", f"Build {tid}")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "fast-ticket-not-found"
    assert tid in _reason(out)


def test_prototyper_checks_the_first_id_in_the_description_else_the_prompts(env, fast):
    _, out = fast("prototyper", "Build ALPH-T9-001 (see ALPH-T9-002)", "ALPH-T9-002 first")
    assert out is None
    _, out = fast("prototyper", "Build it", "Work ALPH-T9-002, then ALPH-T9-001")
    assert _is_deny(out) and "ALPH-T9-002 has no fast mark" in _reason(out)


def test_fast_database_read_error_degrades_and_fails_open(env, fast):
    (env.tmp / "alpha" / "database" / "tickets.db").write_bytes(b"not a database at all" * 100)
    rc, out = fast("prototyper", "Build ALPH-T9-001")
    assert rc == 0 and "agent-guard degraded: DatabaseError" in out["systemMessage"]
    assert "hookSpecificOutput" not in out
    assert env.events()[-1] == ("degraded", "DatabaseError")


def test_fast_lookup_reads_the_mark_routes_by_prefix_and_creates_nothing(env, fast):
    brain_db = env.brain / "database" / "tickets.db"
    assert agent_guard.ticket_fast("SIMP-T9-001") is None
    assert not brain_db.exists(), "a read-only lookup must create no file"
    _fast_db(brain_db, [("SIMP-T9-001", "L", "abcdef1"), ("ALPH-T9-002", "M", "1234567")])
    assert agent_guard.ticket_fast("SIMP-T9-001") == "abcdef1"
    assert agent_guard.ticket_fast("ALPH-T9-001") == "5cf7407"
    assert agent_guard.ticket_fast("ALPH-T9-002") == agent_guard.NO_FAST   # alpha's own row
    assert agent_guard.ticket_fast("ALPH-T9-003") == agent_guard.NO_FAST   # an empty string
    assert agent_guard.ticket_fast("SIMP-T9-002") is None


def test_database_without_a_fast_column_reads_as_no_mark(env, fast):
    _fast_db(env.tmp / "beta" / "database" / "tickets.db", [("BETA-T9-001", "M", None)], with_fast=False)
    assert agent_guard.ticket_fast("BETA-T9-001") == agent_guard.NO_FAST
    _, out = fast("prototyper", "Build BETA-T9-001")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "fast-unset"


def test_own_model_check_comes_before_the_fast_rule(env, fast):
    _, out = fast("prototyper", "Build ALPH-T9-002", model="haiku")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "own-model"


def test_no_fast_lookup_leaves_the_fast_rule_out():
    defs = {"prototyper": {"source": "project", "model": "opus", "effort": "medium"}}
    got = agent_guard.decide_launch({"subagent_type": "prototyper", "prompt": "x"}, defs, lambda t: None,
                                    ticket_size=lambda t: "M")
    assert (got["kind"], got["reason"]) == ("allow", "definition-file")


def test_prototypers_are_not_sized_and_sized_agents_never_read_a_mark(env, fast, monkeypatch):
    """The two rules stay apart: a prototyper reads no size, a sized agent no fast mark."""
    defs = agent_guard.load_definitions([env.brain / ".claude" / "agents"])
    assert [agent_guard.size_variant(n, defs[n]) for n in FAST] == [None, None]
    assert [agent_guard.name_project(n) for n in FAST] == [None, None]

    def boom(tid):
        raise AssertionError(f"fast lookup for an agent outside the fast rule: {tid}")
    monkeypatch.setattr(agent_guard, "ticket_fast", boom)
    for agent_type in ("implementer-m", "code-reviewer-m", "rechecker", "scribe"):
        _, out = fast(agent_type, "Work ALPH-T9-001")       # a marked M ticket
        assert out is None, agent_type
    _, out = fast("implementer-m", "Work ALPH-T9-002")      # unmarked M: the size rule alone
    assert out is None
    _, out = fast("implementer-s", "Work ALPH-T9-002")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "size-mismatch"


def test_this_repos_prototypers_launch_only_with_a_mark():
    defs = agent_guard.load_definitions([REPO / ".claude" / "agents"])
    for name in FAST:
        assert name in defs, name
        for mark, kind in (("5cf7407", "allow"), (agent_guard.NO_FAST, "deny")):
            got = agent_guard.decide_launch({"subagent_type": name, "description": "Do SIMP-D1-001"},
                                            defs, lambda t: None, ticket_size=lambda t: "M",
                                            ticket_fast=lambda t, m=mark: m)
            assert got["kind"] == kind, (name, mark, got["message"])


# ------------------------------------------------------------------ report names (SIMP-D1-196)

@pytest.mark.parametrize("named, safe", [
    (".work/X/report-scribe.md", ".work/X/out-report-scribe.md"),
    ("SUMMARY.md", "out-SUMMARY.md"),
    ("/tmp/w/Findings_v2.md", "/tmp/w/out-Findings_v2.md"),
    ("analysis.md.", "out-analysis.md"),
])
def test_launch_naming_a_refused_report_file_is_refused(env, named, safe):
    rc, out = env.run(tool_input={"subagent_type": "scribe", "description": "Record ALPH-D1-001",
                                  "prompt": f"Do it.\nReport to: {named}\n"})
    assert rc == 0 and _is_deny(out)
    assert out["systemMessage"] == "[agent-guard: refused launch of 'scribe': report-name]"
    assert f"'{safe}'" in _reason(out) and "the prompt" in _reason(out)
    (row,) = env.launches()
    assert (row["outcome"], row["reason"]) == ("refused", "report-name")
    assert env.events()[-1] == ("fired", "launch:scribe:report-name")


def test_launch_description_is_scanned_too(env):
    _, out = env.run(tool_input={"subagent_type": "scribe", "description": "write summary.md",
                                 "prompt": "x"})
    assert _is_deny(out) and "the launch description" in _reason(out)
    assert "'out-summary.md'" in _reason(out)


def _brief(env, text, name="brief.md"):
    path = env.work / "ALPH-D1-001" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_launch_is_refused_through_the_brief_file_it_names(env):
    """The SIMP-D1-196 case: the prompt names only the brief; the brief names the report."""
    brief = _brief(env, "# Brief\nDo the work.\nReport file: .work/ALPH-D1-001/report-scribe.md\n")
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": f"Brief: {brief}. Read it first."})
    assert _is_deny(out) and env.launches()[-1]["reason"] == "report-name"
    assert f"the brief file {brief}" in _reason(out)
    assert "'.work/ALPH-D1-001/out-report-scribe.md'" in _reason(out)


def test_relative_brief_path_resolves_against_the_launch_cwd(env):
    _brief(env, "Write the full report to `report.md`\n")
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": "Brief: .work/ALPH-D1-001/brief.md"},
                     cwd=env.work.parent)
    assert _is_deny(out) and "'out-report.md'" in _reason(out)


def test_brief_that_only_quotes_a_refused_name_launches(env):
    brief = _brief(env, "The rule forbids `report.md` and `SUMMARY.md`.\n"
                        "Report to: .work/ALPH-D1-001/piece-1-report.md\n")
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": f"Brief: {brief}"})
    assert out is None and env.launches()[-1]["outcome"] == "launched"


def test_a_report_in_a_scratch_root_is_never_opened_as_a_brief(env):
    """SIMP-D1-196 F2: a build report that discusses the rule must not block the review launch."""
    report = _brief(env, "Report file lines quote `analysis.md` and report to findings.md\n",
                    name="build-report.md")
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": f"Review it. The build: {report}"})
    assert out is None and env.launches()[-1]["outcome"] == "launched"


@pytest.mark.parametrize("name", ["piece-2-brief.md", "Brief-scribe.md", "review-BRIEF.md"])
def test_any_name_containing_brief_is_read_as_a_brief(env, name):
    brief = _brief(env, "Report to: summary.md\n", name=name)
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": f"Brief: {brief}"})
    assert _is_deny(out) and "'out-summary.md'" in _reason(out)


def test_brief_outside_every_scratch_root_is_not_read(env):
    outside = env.tmp / "elsewhere" / "brief.md"
    outside.parent.mkdir()
    outside.write_text("Report file: report.md\n", encoding="utf-8")
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": f"Brief: {outside}"})
    assert out is None


def test_oversized_brief_is_not_read(env):
    brief = _brief(env, "Report file: report.md\n" + "x" * agent_guard.BRIEF_MAX_BYTES)
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": f"Brief: {brief}"})
    assert out is None


@pytest.mark.parametrize("prompt", [
    "Report to: .work/X/piece-1-report.md", "Write review.md", "final-fix-report.md, please",
    "Brief: brief.md", "write your report file and reply", "Report file: /no/such/dir/notes.md",
    "Report to: report.txt", "the reports.md.bak file",
])
def test_safe_names_and_prose_launch(env, prompt):
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": prompt})
    assert out is None, prompt
    assert env.launches()[-1]["reason"] == "definition-file"


def test_own_model_check_comes_before_the_report_name_rule(env):
    _, out = env.run(tool_input={"subagent_type": "scribe", "prompt": "Report to report.md", "model": "opus"})
    assert _is_deny(out) and env.launches()[-1]["reason"] == "own-model"


def test_report_name_rule_binds_allow_list_types(env):
    _, out = env.run(tool_input={"subagent_type": "Explore", "prompt": "Report to findings.md"})
    assert _is_deny(out) and env.launches()[-1]["reason"] == "report-name"


def test_report_name_rule_comes_before_the_size_rule(env, sized):
    _, out = sized("implementer-s", "Build ALPH-T9-003", "Report to: .work/ALPH-T9-003/report.md")
    assert _is_deny(out) and env.launches()[-1]["reason"] == "report-name"


def test_no_roots_reads_no_brief_file(tmp_path):
    brief = tmp_path / "brief.md"
    brief.write_text("Report file: report.md\n", encoding="utf-8")
    got = agent_guard.decide_launch({"subagent_type": "Explore", "prompt": f"Brief: {brief}"}, {},
                                    lambda t: None)
    assert got["kind"] == "allow"
    got = agent_guard.decide_launch({"subagent_type": "Explore", "prompt": f"Brief: {brief}"}, {},
                                    lambda t: None, roots=[tmp_path])
    assert (got["kind"], got["reason"]) == ("deny", "report-name")


def test_refused_report_paths_are_in_order_without_duplicates():
    text = "see `report.md`, then (Summary-1.md) and report.md; analysis.md: ok.md review.md"
    assert agent_guard.refused_report_paths(text) == ["report.md", "Summary-1.md", "analysis.md"]
    assert agent_guard.refused_report_paths(r"C:\w\X\findings.md") == [r"C:\w\X\findings.md"]
    assert agent_guard.refused_report_paths("my-report.md reporting.txt") == []


@pytest.mark.parametrize("name, safe", [
    ("report-scribe.md", "out-report-scribe.md"), ("SUMMARY.md", "out-SUMMARY.md"),
    ("analysis.md", "out-analysis.md"), ("Findings_v2.md", "out-Findings_v2.md"),
])
def test_safe_report_name(name, safe):
    assert agent_guard.safe_report_name(name) == safe
    assert not agent_guard.REFUSED_REPORT_NAME.match(safe)


@pytest.mark.parametrize("agent_type", ["code-reviewer", "scribe", "implementer", "someone-else"])
def test_subagent_write_to_a_refused_report_name_is_refused(env, agent_type):
    target = env.work / "X" / "report.md"
    _, out = env.run("Write", {"file_path": str(target), "content": "x"}, agent_type=agent_type)
    assert _is_deny(out)
    assert out["systemMessage"] == (
        f"[agent-guard: refused a write by '{agent_type}' to a report name Claude Code refuses]")
    assert f"'{env.work / 'X' / 'out-report.md'}'" in _reason(out)
    assert env.events()[-1] == ("fired", f"write:{agent_type}:report-name")


def test_main_session_write_to_a_report_name_is_untouched(env):
    _, out = env.run("Write", {"file_path": str(env.work / "X" / "report.md"), "content": "x"})
    assert out is None and env.events()[-1] == ("skipped", "main-session")


def test_subagent_write_to_a_safe_name_goes_on_to_the_scratch_rule(env):
    _, out = env.run("Write", {"file_path": str(env.work / "X" / "review.md"), "content": "x"},
                     agent_type="code-reviewer")
    assert out is None and env.events()[-1] == ("skipped", "write:code-reviewer:report-file")


# ------------------------------------------------------------------ plumbing

def test_ungated_tool_and_bad_payload_fail_open(env):
    assert env.run("Bash", {"command": "ls"}) == (0, None)
    assert env.events()[-1] == ("skipped", "ungated-tool")
    assert env.run(raw=b"not json") == (0, None)


def test_crash_degrades_once_per_session_with_no_decision(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(agent_guard, "load_definitions", boom)
    rc, out = env.run(tool_input={"subagent_type": "scribe", "prompt": "x"})
    assert rc == 0 and "agent-guard degraded: RuntimeError" in out["systemMessage"]
    assert "hookSpecificOutput" not in out
    assert env.run(tool_input={"subagent_type": "scribe", "prompt": "x"}) == (0, None)
    assert env.events()[-1] == ("degraded", "RuntimeError")


def test_ticket_pattern_matches_the_conversation_store():
    from conversation import conversation_db
    assert agent_guard.TICKET_RE.pattern == conversation_db.TICKET_RE.pattern


def test_settings_registration_matches_the_gated_tools():
    data = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))
    found = [(g.get("matcher", ""), h) for g in data["hooks"]["PreToolUse"] for h in g["hooks"]
             if "agent_guard.py" in h["command"]]
    ((matcher, hook),) = found
    assert tuple(matcher.split("|")) == agent_guard.GATED_TOOLS
    assert matcher == "Agent|Write|Skill"
    assert hook["timeout"] >= 30


# ------------------------------------------------------------------ rule_guard's refusal (SIMP-D2-223)

def _delegated_work_rule(env):
    """docs/rules/420-delegated-work.md in the temp brain rule_guard reads; its RULES entry."""
    import rule_guard
    rule = next(r for r in rule_guard.RULES if r["file"] == "docs/rules/420-delegated-work.md")
    path = env.brain / rule["file"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("rules\n", encoding="utf-8")
    return rule


def test_a_launch_rule_guard_will_deny_is_logged_refused(env, sized):
    """Fix round 2: rule_guard runs beside agent_guard on the same Agent call. A launch it
    denies (420 unread) is logged `refused`, reason rule-guard:420, and agent_guard itself
    prints and denies nothing (rule_guard prints the one denial)."""
    import agent_usage
    _delegated_work_rule(env)
    rc, out = sized("implementer-m", "Build ALPH-T9-002")
    assert rc == 0 and out is None
    (row,) = env.launches()
    assert (row["agent_type"], row["outcome"], row["reason"]) == ("implementer-m", "refused", "rule-guard:420")
    assert row["ticket"] == "ALPH-T9-002"
    assert env.events()[-1] == ("skipped", "launch:implementer-m:definition-file")
    # simplex agents --refused shows it; the protocol gate's delegation count does not count it
    assert [r["reason"] for r in agent_usage.launches(refused=True)] == ["rule-guard:420"]
    con = hook_state.get_connection()
    try:
        counted = con.execute("SELECT COUNT(*) FROM agent_launches WHERE session_id = 's1' "
                              "AND outcome = 'launched'").fetchone()[0]
    finally:
        con.close()
    assert counted == 0


def test_after_the_read_the_launch_is_logged_launched(env, sized):
    import time
    import rule_guard
    rule = _delegated_work_rule(env)
    hook_state.set_state(rule_guard.read_hook(hook_state, rule), "s1",
                         time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()))
    rc, out = sized("implementer-m", "Build ALPH-T9-002")
    assert rc == 0 and out is None
    (row,) = env.launches()
    assert (row["outcome"], row["reason"]) == ("launched", "definition-file")


def test_a_rule_guard_failure_leaves_the_launch_logged_launched(env, sized, monkeypatch):
    import rule_guard
    _delegated_work_rule(env)

    def boom(*a, **k):
        raise RuntimeError("forced")
    monkeypatch.setattr(rule_guard, "unread_rule_files", boom)
    rc, out = sized("implementer-m", "Build ALPH-T9-002")
    assert rc == 0 and out is None
    assert (env.launches()[0]["outcome"], env.launches()[0]["reason"]) == ("launched", "definition-file")


def test_a_rule_guard_import_failure_leaves_the_launch_logged_launched(env, sized, monkeypatch):
    _delegated_work_rule(env)
    monkeypatch.setitem(sys.modules, "rule_guard", None)          # `import rule_guard` raises ImportError
    rc, out = sized("implementer-m", "Build ALPH-T9-002")
    assert rc == 0 and out is None
    assert (env.launches()[0]["outcome"], env.launches()[0]["reason"]) == ("launched", "definition-file")


def test_a_launch_agent_guard_refuses_keeps_its_own_reason(env, sized):
    _delegated_work_rule(env)
    sized("implementer-s", "Build ALPH-T9-003 piece 1")
    assert env.launches()[0]["reason"] == "size-mismatch"
