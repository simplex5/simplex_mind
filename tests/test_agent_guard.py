"""Agent guard (PreToolUse on Agent|Write): launch rules, the launch log, report-only writes
(SIMP-D1-079)."""
import contextlib
import io
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import agent_guard
import review_package
from memory import hook_state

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


def test_allow_list_is_the_three_the_user_chose():
    assert agent_guard.ALLOW_WITHOUT_FILE == ("Explore", "Plan", "claude-code-guide")


@pytest.mark.parametrize("extra, word", [
    ({"model": "opus"}, "model"), ({"effort": "low"}, "effort"),
    ({"model": "haiku", "effort": "high"}, "model or effort"),
])
@pytest.mark.parametrize("agent_type", ["scribe", "Explore"])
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
    assert "scribe" in defs and "code-reviewer" in defs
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
    reviewer, scribe = defs["code-reviewer"]["tools"], defs["scribe"]["tools"]
    assert "Write" in reviewer and "Edit" not in reviewer
    assert "Write" in scribe and "Edit" in scribe


def test_this_repos_implementer_writes_code_and_cannot_launch(tmp_path):
    """SIMP-D1-085: the brain's implementer edits the checkout, so the write rule leaves it
    alone, and it holds no Agent tool, so it cannot hand its piece on."""
    defs = agent_guard.load_definitions([REPO / ".claude" / "agents"])
    tools = defs["implementer"]["tools"]
    assert {"Edit", "Write", "Bash"} <= set(tools)
    assert "Agent" not in tools
    got = agent_guard.decide_write("implementer", str(REPO / "src" / "x.py"), defs, tmp_path)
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
    assert hook["timeout"] >= 30
