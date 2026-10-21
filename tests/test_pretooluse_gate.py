"""Ticket gate PreToolUse hook contract (SIMP-D2-039): warn-once when a
file-editing tool starts with no open ticket, silent when one exists, silent
for unmanaged paths, fail-open on malformed input, never a permissionDecision
(that would alter the harness's permission flow)."""
import io
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from memory import hook_state
from tickets import pretooluse_gate


@pytest.fixture
def ticket_gate_env(tmp_path, monkeypatch, fake_projects, on_branch):
    """Active project alpha with an empty (zero-ticket) tickets.db, temp
    hooks.db, brain root fenced to a temp dir."""
    brain_root = tmp_path / "brainroot"
    brain_root.mkdir()
    monkeypatch.setattr(pretooluse_gate, "_REPO_ROOT", brain_root)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")

    tickets_db = fake_projects["proj_dir"] / "database" / "tickets.db"
    con = sqlite3.connect(tickets_db)
    con.execute("CREATE TABLE tickets (id TEXT, status TEXT, created_at TEXT, updated_at TEXT)")
    con.commit()
    con.close()
    on_branch("alpha-branch")

    project_file = fake_projects["proj_dir"] / "src" / "thing.py"

    def run(session_id="s1", tool_name="Edit", file_path=None, raw=None):
        payload = raw if raw is not None else json.dumps({
            "session_id": session_id,
            "tool_name": tool_name,
            "tool_input": {"file_path": str(file_path or project_file)},
            "cwd": str(fake_projects["proj_dir"]),
        }).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = pretooluse_gate.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    return SimpleNamespace(run=run, tickets_db=tickets_db, tmp=tmp_path,
                           project_file=project_file)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _ago(**kw) -> str:
    return (datetime.now(timezone.utc) - timedelta(**kw)).strftime("%Y-%m-%d %H:%M:%S")


def _events(tmp):
    con = sqlite3.connect(tmp / "hooks.db")
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='ticket_gate'").fetchall()
    con.close()
    return [(r["outcome"], r["reason"]) for r in rows]


def test_no_ticket_warns_once_then_stays_quiet(ticket_gate_env):
    rc, out = ticket_gate_env.run("w1")
    assert rc == 0
    assert "[ticket-gate: no ticket created or touched this session" in out["systemMessage"]
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<ticket-gate>" in ctx and "ticket_create" in ctx
    assert "permissionDecision" not in json.dumps(out)  # never touches permissions

    rc, out = ticket_gate_env.run("w1")  # same session: once only
    assert rc == 0 and out is None
    outcomes = _events(ticket_gate_env.tmp)
    assert ("fired", "no-session-ticket") in outcomes
    assert ("skipped", "already-warned") in outcomes


def _insert(db, status, created_at, updated_at=None, ticket_id=None):
    con = sqlite3.connect(db)
    if ticket_id is None:
        ticket_id = f"ALPH-T9-{con.execute('SELECT COUNT(*) FROM tickets').fetchone()[0] + 1:03d}"
    con.execute("INSERT INTO tickets (id, status, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (ticket_id, status, created_at, updated_at or created_at))
    con.commit()
    con.close()


def test_ticket_created_this_session_keeps_gate_silent(ticket_gate_env):
    _insert(ticket_gate_env.tickets_db, "open", _now())
    rc, out = ticket_gate_env.run("q1")
    assert rc == 0 and out is None
    assert ("skipped", "session-ticket-exists") in _events(ticket_gate_env.tmp)


def test_in_progress_ticket_touched_this_session_also_satisfies(ticket_gate_env):
    _insert(ticket_gate_env.tickets_db, "in_progress", _ago(days=3), updated_at=_now())
    rc, out = ticket_gate_env.run("q2")
    assert rc == 0 and out is None


def test_pending_verification_ticket_touched_this_session_satisfies(ticket_gate_env):
    """SIMP-D2-099: review-round work (re-issued checklists, notes) happens
    under a ticket parked at pending_user_verification — a note added this
    session is as much evidence of ticketed work as an in_progress touch."""
    _insert(ticket_gate_env.tickets_db, "pending_user_verification", _ago(days=3), updated_at=_now())
    rc, out = ticket_gate_env.run("pv1")
    assert rc == 0 and out is None
    assert ("skipped", "session-ticket-exists") in _events(ticket_gate_env.tmp)


def test_untouched_pending_verification_ticket_is_backlog(ticket_gate_env):
    """The backlog rule still holds for parked tickets: awaiting the user's
    marks since before the session is not a touch."""
    _insert(ticket_gate_env.tickets_db, "pending_user_verification", _ago(days=3), updated_at=_ago(days=2))
    rc, out = ticket_gate_env.run("pv2")
    assert rc == 0
    assert "[ticket-gate:" in out["systemMessage"]


def test_stale_backlog_ticket_does_not_satisfy(ticket_gate_env):
    """SIMP-D2-071: the v1 gate accepted ANY open ticket and therefore never
    fired. An open ticket untouched since before the session is backlog, not
    evidence that this edit is ticketed."""
    _insert(ticket_gate_env.tickets_db, "open", _ago(days=3))
    _insert(ticket_gate_env.tickets_db, "in_progress", _ago(days=9), updated_at=_ago(days=1))
    rc, out = ticket_gate_env.run("b1")
    assert rc == 0
    assert "[ticket-gate:" in out["systemMessage"]
    assert ("fired", "no-session-ticket") in _events(ticket_gate_env.tmp)


def test_session_ticket_check_returns_the_touched_ids_newest_first(ticket_gate_env):
    """SIMP-L3-033: memory_recall reads the session's tickets from the same check; the
    gate keeps reading it for its truthiness."""
    start = _ago(hours=1)
    assert pretooluse_gate._has_session_ticket(start) == []
    assert not pretooluse_gate._has_session_ticket(start)
    _insert(ticket_gate_env.tickets_db, "open", _ago(days=3), ticket_id="ALPH-T9-001")             # backlog
    _insert(ticket_gate_env.tickets_db, "in_progress", _ago(days=3), updated_at=_ago(minutes=30),
            ticket_id="ALPH-T9-002")
    _insert(ticket_gate_env.tickets_db, "open", _ago(minutes=5), ticket_id="ALPH-T9-003")
    _insert(ticket_gate_env.tickets_db, "done", _ago(minutes=2), ticket_id="ALPH-T9-004")         # closed
    ids = pretooluse_gate._has_session_ticket(start)
    assert ids == ["ALPH-T9-003", "ALPH-T9-002"]
    assert ids   # truthy for the gate


def test_session_start_prefers_the_sessionstart_stamp(ticket_gate_env):
    """SIMP-D2-108 (round 16, 2026-09-07): '!' prompts never run protocol_gate,
    so a session whose first real activity was an edit fell back to
    first-call minus 120 s and missed a parked ticket touched 135 s earlier.
    The SessionStart stamp wins over protocol_gate's later stamp and over the
    fallback, so a touch made between the two counts."""
    hook_state.stamp_session_start("ss1", _ago(minutes=10))
    hook_state.set_state("protocol_gate", "ss1", {"session_start": _ago(minutes=1)})
    _insert(ticket_gate_env.tickets_db, "pending_user_verification", _ago(days=3), updated_at=_ago(minutes=5))
    rc, out = ticket_gate_env.run("ss1")
    assert rc == 0 and out is None
    assert hook_state.get_state("ticket_gate", "ss1")["session_start"] == hook_state.get_session_start("ss1")
    assert ("skipped", "session-ticket-exists") in _events(ticket_gate_env.tmp)


def test_session_start_comes_from_protocol_gate_when_present(ticket_gate_env):
    """protocol_gate stamps session_start on the first prompt; the ticket
    gate must scope to THAT start, so a ticket created after the first prompt
    but before the first edit counts."""
    start = _ago(hours=2)
    hook_state.set_state("protocol_gate", "pg1", {"prompts": 3, "once": [], "session_start": start})
    _insert(ticket_gate_env.tickets_db, "open", _ago(hours=1))
    rc, out = ticket_gate_env.run("pg1")
    assert rc == 0 and out is None
    assert hook_state.get_state("ticket_gate", "pg1")["session_start"] == start


def test_session_start_is_stamped_and_stable_without_protocol_gate(ticket_gate_env):
    rc, out = ticket_gate_env.run("solo")
    assert rc == 0 and out is not None  # fired: nothing touched yet
    first = hook_state.get_state("ticket_gate", "solo")["session_start"]
    rc, out = ticket_gate_env.run("solo")
    assert hook_state.get_state("ticket_gate", "solo")["session_start"] == first


def test_unmanaged_path_is_none_of_the_gates_business(ticket_gate_env):
    scratch = ticket_gate_env.tmp / "scratch" / "notes.md"
    rc, out = ticket_gate_env.run("p1", file_path=scratch)
    assert rc == 0 and out is None
    assert ("skipped", "outside-managed-paths") in _events(ticket_gate_env.tmp)


def test_ungated_tool_is_skipped(ticket_gate_env):
    rc, out = ticket_gate_env.run("t1", tool_name="Read")
    assert rc == 0 and out is None
    assert ("skipped", "ungated-tool") in _events(ticket_gate_env.tmp)


def test_malformed_stdin_fails_open(ticket_gate_env):
    rc, out = ticket_gate_env.run(raw=b"not json at all")
    assert rc == 0 and out is None


def test_unreadable_ticket_db_degrades_visibly_once(ticket_gate_env):
    ticket_gate_env.tickets_db.write_bytes(b"corrupt")
    rc, out = ticket_gate_env.run("d1")
    assert rc == 0
    assert "degraded" in out["systemMessage"]
    rc, out = ticket_gate_env.run("d1")  # reported once per session
    assert rc == 0 and out is None


# ── SIMP-D2-049, plan step C13b: an engine's MCP edit tools and their read actions, from the record ──

def _mcp(env, session_id, tool_name, tool_input):
    payload = json.dumps({"session_id": session_id, "tool_name": tool_name,
                          "tool_input": tool_input, "cwd": str(env.tmp)}).encode()
    return env.run(session_id, raw=payload)


ENGINE = {"version": 2,
          "projects": {"alpha": {"edit_tools": ["mcp__Engine__apply_text_edits", "mcp__Engine__execute_code",
                                                "mcp__Engine__manage_asset", "mcp__Engine__manage_prefabs"],
                                 "read_only_actions": {
                                     "mcp__Engine__manage_asset": ["get_info", "search"],
                                     "mcp__Engine__manage_prefabs": ["get_hierarchy", "get_info"]}}},
          "generated": {"alpha": {}}, "shared": {}}


@pytest.fixture
def engine(ticket_gate_env, monkeypatch):
    """A temp generation record: alpha generated, its manifest marking an engine
    server's tools as edits and some of their actions as read-only. No stamp:
    a generated project's lists count in every session."""
    path = ticket_gate_env.tmp / "brain-database" / "generated.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(ENGINE), encoding="utf-8")
    monkeypatch.setattr(pretooluse_gate.generated, "GENERATED_JSON", path)
    return ticket_gate_env


def test_mcp_uri_edit_is_gated(engine):
    rc, out = _mcp(engine, "m1", "mcp__Engine__apply_text_edits",
                   {"uri": "mcpforunity://path/Assets/Scripts/A.cs", "edits": []})
    assert rc == 0 and "[ticket-gate:" in out["systemMessage"]
    assert ("fired", "no-session-ticket") in _events(engine.tmp)


@pytest.mark.parametrize("scheme", ["mcpforunity://path/", "other-engine://path/", "file://"])
def test_an_mcp_uri_scheme_is_stripped_before_the_containment_check(engine, scheme):
    """Any <scheme>://path/ (and file://) comes off: an absolute path behind it
    outside every managed root is skipped; read without the strip it would be
    a relative target, which runs the gate."""
    outside = (engine.tmp / "elsewhere" / "A.cs").as_posix()
    rc, out = _mcp(engine, "m5", "mcp__Engine__apply_text_edits", {"uri": scheme + outside})
    assert rc == 0 and out is None
    assert _events(engine.tmp) == [("skipped", "outside-managed-paths")]


def test_mcp_read_only_action_is_skipped(engine):
    rc, out = _mcp(engine, "m2", "mcp__Engine__manage_asset", {"action": "search", "path": "Assets"})
    assert rc == 0 and out is None
    assert ("skipped", "read-only-action") in _events(engine.tmp)
    rc, out = _mcp(engine, "m2", "mcp__Engine__manage_asset",
                   {"action": "create", "path": "Assets/Materials/M.mat"})
    assert "[ticket-gate:" in out["systemMessage"]


@pytest.mark.parametrize("tool_input", [{"path": "Assets"}, {"action": 3, "path": "Assets"},
                                        {"action": "get_hierarchy", "path": "Assets"}])   # another tool's action
def test_an_mcp_call_with_no_listed_action_is_gated(engine, tool_input):
    rc, out = _mcp(engine, "m6", "mcp__Engine__manage_asset", tool_input)
    assert rc == 0 and "[ticket-gate:" in out["systemMessage"]


def test_mcp_execute_code_without_path_is_gated(engine):
    rc, out = _mcp(engine, "m3", "mcp__Engine__execute_code", {"code": "Debug.Log(1);"})
    assert "[ticket-gate:" in out["systemMessage"]


def test_mcp_prefab_path_is_gated(engine):
    rc, out = _mcp(engine, "m4", "mcp__Engine__manage_prefabs",
                   {"action": "modify_contents", "prefab_path": "Assets/Prefabs/P.prefab"})
    assert "[ticket-gate:" in out["systemMessage"]


def test_a_read_action_of_a_manifest_declared_tool_is_skipped_and_its_edit_gated(ticket_gate_env, monkeypatch):
    """No engine at all: any server's tool declared in edits: with read_only:."""
    _record(ticket_gate_env, monkeypatch, tools=("mcp__Foo__do",), read_only={"mcp__Foo__do": ["list"]})
    hook_state.stamp_session_start("m7", project="alpha")
    rc, out = _mcp(ticket_gate_env, "m7", "mcp__Foo__do", {"action": "list"})
    assert rc == 0 and out is None
    assert _events(ticket_gate_env.tmp) == [("skipped", "read-only-action")]
    rc, out = _mcp(ticket_gate_env, "m7", "mcp__Foo__do", {"action": "write"})
    assert rc == 0 and "[ticket-gate:" in out["systemMessage"]


def test_two_projects_read_only_lists_are_a_union(ticket_gate_env, monkeypatch):
    path = ticket_gate_env.tmp / "brain-database" / "generated.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"version": 2, "projects": {
        "alpha": {"edit_tools": ["mcp__Foo__do"], "read_only_actions": {"mcp__Foo__do": ["list"]}},
        "beta": {"edit_tools": ["mcp__Foo__do"], "read_only_actions": {"mcp__Foo__do": ["get"]}}},
        "generated": {"alpha": {}, "beta": {}}, "shared": {}}), encoding="utf-8")
    monkeypatch.setattr(pretooluse_gate.generated, "GENERATED_JSON", path)
    for action in ("list", "get"):
        rc, out = _mcp(ticket_gate_env, "m8", "mcp__Foo__do", {"action": action})
        assert rc == 0 and out is None
    assert _events(ticket_gate_env.tmp) == [("skipped", "read-only-action")] * 2
    rc, out = _mcp(ticket_gate_env, "m8", "mcp__Foo__do", {"action": "put"})
    assert "[ticket-gate:" in out["systemMessage"]


def test_an_old_record_without_read_only_actions_gates_every_action(ticket_gate_env, monkeypatch):
    _record(ticket_gate_env, monkeypatch, tools=("mcp__Foo__do",))     # a version-1 record from before C13b
    hook_state.stamp_session_start("m9", project="alpha")
    rc, out = _mcp(ticket_gate_env, "m9", "mcp__Foo__do", {"action": "list"})
    assert rc == 0 and "[ticket-gate:" in out["systemMessage"]
    assert _events(ticket_gate_env.tmp) == [("fired", "no-session-ticket")]


def test_the_gate_holds_no_project_tool_names():
    """Ruling #574: the in-code engine sets left once the manifest says the same."""
    text = Path(pretooluse_gate.__file__).read_text(encoding="utf-8")
    assert "UnityMCP" not in text and "mcpforunity" not in text
    assert pretooluse_gate.GATED_TOOLS == {"Edit", "Write", "NotebookEdit", "MultiEdit"}


# ── SIMP-D2-177: MCP edit tools from the generation record (spec 5.1) ─────────

ROOT = Path(__file__).resolve().parents[1]


def _record(env, monkeypatch, tools=("mcp__Foo__write_thing",), read_only=None):
    """A temp generation record listing `tools` as alpha's edit tools (and
    `read_only` as its read_only_actions; without it, a record from before C13b)."""
    path = env.tmp / "brain-database" / "generated.json"
    path.parent.mkdir(exist_ok=True)
    entry = {"edit_tools": list(tools)}
    if read_only is not None:
        entry["read_only_actions"] = read_only
    path.write_text(json.dumps({"version": 1, "projects": {"alpha": entry}}), encoding="utf-8")
    monkeypatch.setattr(pretooluse_gate.generated, "GENERATED_JSON", path)


def test_settings_runs_the_gate_on_the_exact_edit_tools_and_every_mcp_tool():
    """SIMP-D2-177 review I1: Claude Code compares a matcher made only of letters,
    digits, _ and | exactly, name by name; any other matcher is an unanchored
    regex (`mcp__.*` in one matcher let TodoWrite through). So the plain tools
    are one pure alternation, and the MCP tools a separate group anchored with ^."""
    import re
    text = (ROOT / ".claude" / "settings.json").read_text(encoding="utf-8")
    groups = [(g.get("matcher", ""), g["hooks"]) for g in json.loads(text)["hooks"]["PreToolUse"]
              if any("pretooluse_gate.py" in h["command"] for h in g["hooks"])]
    (plain_matcher, plain_hooks), (mcp_matcher, mcp_hooks) = groups
    assert plain_matcher == "Edit|Write|NotebookEdit|MultiEdit"
    assert re.fullmatch(r"[A-Za-z0-9_|]+", plain_matcher)
    assert mcp_matcher == "^mcp__" and plain_hooks == mcp_hooks      # same command, shell, timeout
    assert "mcp__UnityMCP__" not in text


def test_manifest_edit_tool_is_gated_in_a_stamped_session(ticket_gate_env, monkeypatch):
    _record(ticket_gate_env, monkeypatch)
    hook_state.stamp_session_start("g1", project="alpha")
    rc, out = _mcp(ticket_gate_env, "g1", "mcp__Foo__write_thing", {"path": "Assets/A.cs"})
    assert rc == 0 and "[ticket-gate:" in out["systemMessage"]
    assert "<ticket-gate>" in out["hookSpecificOutput"]["additionalContext"]
    assert ("fired", "no-session-ticket") in _events(ticket_gate_env.tmp)


def test_a_listed_but_not_generated_projects_edit_tool_is_not_gated(ticket_gate_env, monkeypatch):
    """The record lists alpha's edit tool but generates no project, so a session
    that is not alpha's (here branch mode) does not watch it. A generated
    project's tools are watched in branch mode too (C12a design item 4:
    test_another_generated_projects_edit_tool_is_gated)."""
    _record(ticket_gate_env, monkeypatch)
    hook_state.stamp_session_start("g2")                     # branch mode: not alpha's session
    rc, out = _mcp(ticket_gate_env, "g2", "mcp__Foo__write_thing", {"path": "Assets/A.cs"})
    assert rc == 0 and out is None
    assert _events(ticket_gate_env.tmp) == [("skipped", "ungated-tool")]


def test_unlisted_mcp_tool_is_not_gated(ticket_gate_env, monkeypatch):
    _record(ticket_gate_env, monkeypatch)
    hook_state.stamp_session_start("g3", project="alpha")
    rc, out = _mcp(ticket_gate_env, "g3", "mcp__Foo__read_thing", {"path": "Assets/A.cs"})
    assert rc == 0 and out is None
    assert _events(ticket_gate_env.tmp) == [("skipped", "ungated-tool")]


# ── C12a design item 4: every session watches every generated project's edit tools ──

SIDE_BY_SIDE = {"version": 2,
                "projects": {"alpha": {"edit_tools": ["mcp__Foo__write_thing"]},
                             "beta": {"edit_tools": ["mcp__Bar__write_other"]},
                             "gamma": {"edit_tools": ["mcp__Baz__write_gone"]}},
                "generated": {"beta": {}}, "shared": {}}


def _side_by_side(env, monkeypatch):
    """A version-2 record: beta generated; alpha and gamma listed but not generated."""
    path = env.tmp / "brain-database" / "generated.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(SIDE_BY_SIDE), encoding="utf-8")
    monkeypatch.setattr(pretooluse_gate.generated, "GENERATED_JSON", path)


@pytest.mark.parametrize("project", ["alpha", None])           # a session of another project; branch mode
def test_another_generated_projects_edit_tool_is_gated(ticket_gate_env, monkeypatch, project):
    _side_by_side(ticket_gate_env, monkeypatch)
    hook_state.stamp_session_start("w1", project=project)
    rc, out = _mcp(ticket_gate_env, "w1", "mcp__Bar__write_other", {"path": "Assets/A.cs"})
    assert rc == 0 and "[ticket-gate:" in out["systemMessage"]
    assert ("fired", "no-session-ticket") in _events(ticket_gate_env.tmp)


def test_the_sessions_own_list_counts_when_its_project_is_not_generated(ticket_gate_env, monkeypatch):
    _side_by_side(ticket_gate_env, monkeypatch)
    hook_state.stamp_session_start("w2", project="alpha")
    rc, out = _mcp(ticket_gate_env, "w2", "mcp__Foo__write_thing", {"path": "Assets/A.cs"})
    assert rc == 0 and "[ticket-gate:" in out["systemMessage"]


@pytest.mark.parametrize("tool,project", [("mcp__Bar__read_other", "alpha"),    # beta's server, no edit
                                          ("mcp__Foo__write_thing", "beta"),    # alpha's list, alpha not generated
                                          ("mcp__Baz__write_gone", None)])      # gamma's list, gamma not generated
def test_a_tool_no_generated_project_marks_as_an_edit_is_not_gated(ticket_gate_env, monkeypatch, tool, project):
    _side_by_side(ticket_gate_env, monkeypatch)
    hook_state.stamp_session_start("w3", project=project)
    rc, out = _mcp(ticket_gate_env, "w3", tool, {"path": "Assets/A.cs"})
    assert rc == 0 and out is None
    assert _events(ticket_gate_env.tmp) == [("skipped", "ungated-tool")]


@pytest.mark.parametrize("tool,stamp,skipped", [("mcp__Bar__write_other", "alpha", False),
                                                ("mcp__Bar__write_other", "", False),
                                                ("mcp__Bar__write_other", None, False),
                                                ("mcp__Bar__read_other", "", True),
                                                ("mcp__Foo__write_thing", "", True)])
def test_the_fast_filter_lets_every_generated_projects_edit_tool_through(tmp_path, monkeypatch, tool, stamp,
                                                                         skipped):
    record = tmp_path / "generated.json"
    record.write_text(json.dumps(SIDE_BY_SIDE), encoding="utf-8")
    monkeypatch.setattr(pretooluse_gate.generated, "GENERATED_JSON", record)
    monkeypatch.setattr(pretooluse_gate.fastcheck, "HOOKS_DB", str(hook_state.DB_PATH))
    if stamp is not None:
        hook_state.stamp_session_start("w4", project=stamp or None)
    assert pretooluse_gate.fastcheck.not_an_mcp_edit(tool, "w4") is skipped


def test_the_hook_goes_on_for_another_generated_projects_edit_tool(fast_probe):
    got = fast_probe(GATE_FILE, "mcp__Bar__write_other", "", SIDE_BY_SIDE)
    assert got["rc"] == "blocked" and got["tried"][:1] == ["project_resolver"], got
    got = fast_probe(GATE_FILE, "mcp__Bar__read_other", "", SIDE_BY_SIDE)
    assert got == {"rc": 0, "loaded": [], "tried": []}


def test_an_ungenerated_engine_tool_is_not_gated_with_no_stamp_and_no_record(ticket_gate_env, monkeypatch):
    """The accepted cost of ruling #574 (plan step C13b): an engine's MCP edit is
    gated only while its project is generated or is the session's own."""
    missing = ticket_gate_env.tmp / "no-database" / "generated.json"
    monkeypatch.setattr(pretooluse_gate.generated, "GENERATED_JSON", missing)
    rc, out = _mcp(ticket_gate_env, "g4", "mcp__Engine__apply_text_edits",
                   {"uri": "mcpforunity://path/Assets/Scripts/A.cs", "edits": []})
    assert rc == 0 and out is None
    assert _events(ticket_gate_env.tmp) == [("skipped", "ungated-tool")]
    assert not missing.exists()


def test_the_fast_filter_lets_a_read_action_of_a_watched_tool_through(tmp_path, monkeypatch):
    """The fast check reads no action: a read call of a watched edit tool goes on
    to the full path, which skips it as read-only-action."""
    record = tmp_path / "generated.json"
    record.write_text(json.dumps(ENGINE), encoding="utf-8")
    monkeypatch.setattr(pretooluse_gate.generated, "GENERATED_JSON", record)
    monkeypatch.setattr(pretooluse_gate.fastcheck, "HOOKS_DB", str(tmp_path / "no-hooks.db"))
    payload = json.dumps({"session_id": "r1", "tool_name": "mcp__Engine__manage_asset",
                          "tool_input": {"action": "search"}}).encode()
    assert pretooluse_gate.fast_not_an_edit(payload) is False


# ── memory #575: a call that cannot be gated never loads the heavy modules ────

GATE_FILE = ROOT / "src" / "utils" / "agent_skills" / "tickets" / "pretooluse_gate.py"


@pytest.mark.parametrize("tool,stamp", [("mcp__Foo__read_thing", "alpha"),     # not listed
                                        ("mcp__Foo__write_thing", ""),         # branch-mode stamp
                                        ("mcp__Foo__write_thing", None)])      # no hooks.db
def test_an_mcp_call_that_cannot_be_gated_exits_before_the_heavy_imports(fast_probe, tool, stamp):
    got = fast_probe(GATE_FILE, tool, stamp)
    assert got == {"rc": 0, "loaded": [], "tried": []}


@pytest.mark.parametrize("tool,stamp,record", [("mcp__Foo__write_thing", "alpha", None),   # listed, stamped
                                               ("mcp__Engine__manage_asset", None, ENGINE),   # generated, no hooks.db
                                               ("Edit", None, None)])
def test_a_call_that_may_be_gated_goes_on_to_the_full_path(fast_probe, tool, stamp, record):
    """Positive control: the same probe sees the resolver import being tried."""
    got = fast_probe(GATE_FILE, tool, stamp, record)
    assert got["rc"] == "blocked" and got["tried"][:1] == ["project_resolver"], got


@pytest.mark.parametrize("payload", [b"{not json", b'{"session_id": "probe", "tool_name": "mcp__Foo__x"}'])
def test_a_failing_fast_check_falls_through_to_the_full_path(tmp_path, monkeypatch, payload):
    """An unreadable hooks.db (or payload) never skips a possible edit: the
    fast check answers False in both hooks and the full path decides."""
    import evidence_capture
    corrupt = tmp_path / "corrupt-hooks.db"
    corrupt.write_bytes(b"this is not a database")
    for mod in (pretooluse_gate, evidence_capture):
        monkeypatch.setattr(mod.fastcheck, "HOOKS_DB", str(corrupt))
        assert mod.fast_not_an_edit(payload) is False


def test_the_fast_check_finds_the_stamp_hook_state_writes(tmp_path, monkeypatch):
    """SIMP-D2-177 review I2: the stamp is written the real way, through
    hook_state, and the gate's fast check reads that project back: the listed
    tool is not skipped, an unlisted one is."""
    record = tmp_path / "generated.json"
    record.write_text(json.dumps({"version": 1, "projects": {"alpha": {"edit_tools": ["mcp__Foo__write_thing"]}}}),
                      encoding="utf-8")
    monkeypatch.setattr(pretooluse_gate.generated, "GENERATED_JSON", record)
    monkeypatch.setattr(pretooluse_gate.fastcheck, "HOOKS_DB", str(hook_state.DB_PATH))
    hook_state.stamp_session_start("tie-1", project="alpha")
    assert pretooluse_gate.fastcheck.stamped_project("tie-1") == "alpha"

    def payload(tool):
        return json.dumps({"session_id": "tie-1", "tool_name": tool, "tool_input": {}}).encode()
    assert pretooluse_gate.fast_not_an_edit(payload("mcp__Foo__write_thing")) is False
    assert pretooluse_gate.fast_not_an_edit(payload("mcp__Foo__read_thing")) is True
