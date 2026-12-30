import pytest

import project_resolver as pr


def test_load_projects_parses_fields(fake_projects):
    projects = pr.load_projects()
    assert set(projects) == {"alpha"}
    alpha = projects["alpha"]
    assert alpha["ticket_prefix"] == "ALPH"
    assert alpha["branch"] == "alpha-branch"
    assert alpha["path"] == str(fake_projects["proj_dir"])


def test_machine_id_uppercased(fake_projects):
    assert pr.get_machine_id() == "T9"


def test_active_project_from_branch(fake_projects, on_branch):
    on_branch("alpha-branch")
    assert pr.get_active_project()["name"] == "alpha"
    on_branch("master")
    # cache was set directly; re-set to master and expect no active project
    assert pr.get_active_project() is None


def test_get_all_projects_includes_implicit_simplex(fake_projects):
    names = {p["name"] for p in pr.get_all_projects()}
    assert names == {"alpha", "simplex_mind"}


def test_ticket_db_path_explicit_target(fake_projects):
    path = pr.get_ticket_db_path("alpha")
    assert path == fake_projects["proj_dir"] / "database" / "tickets.db"


def test_ticket_db_path_unknown_target_raises(fake_projects):
    with pytest.raises(ValueError, match="Unknown project target"):
        pr.get_ticket_db_path("nope")


def test_ticket_db_path_falls_back_to_brain(fake_projects, on_branch):
    on_branch("master")
    assert pr.get_ticket_db_path() == fake_projects["root"] / "database" / "tickets.db"


def test_prefix_resolution(fake_projects, on_branch):
    assert pr.get_ticket_prefix("alpha") == "ALPH"
    on_branch("master")
    assert pr.get_ticket_prefix() == "SIMP"


def test_infer_project_from_prefix(fake_projects):
    assert pr.infer_project_from_prefix("ALPH-T9-007") == "alpha"
    assert pr.infer_project_from_prefix("SIMP-T9-001") == "simplex_mind"
    assert pr.infer_project_from_prefix("ZZZZ-T9-001") is None
    assert pr.infer_project_from_prefix("noprefix") is None


# ── an Antigravity session's own record (SIMP-D1-341) ────────────────────────

@pytest.fixture
def agy_projects(tmp_path, monkeypatch, on_branch):
    """Three registered projects (alpha on the active branch, beta, gamma) so
    tests can prove Antigravity sessions never fall through to config.json,
    SIMPLEX_PROJECT, or the git branch."""
    import textwrap
    for name in ("alpha", "beta", "gamma"):
        (tmp_path / f"proj_{name}" / "database").mkdir(parents=True)
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {tmp_path / "proj_alpha"}
            ref_file: CLAUDE.md.ref
            ticket_prefix: ALPH
            branch: alpha-branch
          beta:
            path: {tmp_path / "proj_beta"}
            ref_file: CLAUDE.md.ref
            ticket_prefix: BETA
            branch: beta-branch
          gamma:
            path: {tmp_path / "proj_gamma"}
            ref_file: CLAUDE.md.ref
            ticket_prefix: GAMM
            branch: gamma-branch
    """), encoding="utf-8")
    monkeypatch.setattr(pr, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(pr, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(pr, "_projects_cache", None)
    monkeypatch.setattr(pr, "_machine_cache", ...)
    on_branch("alpha-branch")
    return tmp_path


def _agy_env(monkeypatch, sid="agy-tab-1", root=None):
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", sid)
    if root is None:
        monkeypatch.delenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", raising=False)
    else:
        monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", root)
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv("HERMES_SESSION_ID", raising=False)


def _active_name():
    active = pr.get_active_project()
    return active["name"] if active else None


def _resolver_rows():
    from memory import hook_state
    if not hook_state.DB_PATH.is_file():
        return []
    conn = hook_state.get_connection()
    try:
        rows = conn.execute(
            "SELECT session_id, check_name, outcome, reason FROM hook_events "
            "WHERE hook = 'project_resolver' ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def test_antigravity_session_uses_stamp_fallback_and_ignores_config_setting(agy_projects, monkeypatch):
    """Reported SIMP-D1-341 bug: Tab 1 was stamped on beta; Tab 2 switched
    config.json active_project to gamma. Running under Tab 1's
    ANTIGRAVITY_CONVERSATION_ID must resolve to beta (session), never gamma
    (setting)."""
    from memory import hook_state
    _agy_env(monkeypatch, "agy-tab-1")
    hook_state.stamp_session_start("agy-tab-1", "2026-12-27 12:00:00", project="beta")
    pr.set_active_setting("gamma")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    assert (_active_name(), pr.active_source()) == ("beta", "session")


@pytest.mark.parametrize("agy,root,pid,cc,hermes,want_sid,want_root", [
    ("agy-1", None, None, None, None, "agy-1", None),
    (" agy/1 ", " root/0 ", None, None, None, "agy_1", "root_0"),
    ("x" * 70, "y" * 70, None, None, None, "x" * 64, "y" * 64),
    (None, "root-1", None, None, None, None, None),
    ("", "root-1", None, None, None, None, None),
    ("  ", "root-1", None, None, None, None, None),
    ("agy-1", "root-1", "4321", None, None, None, None),
    ("agy-1", "root-1", None, "cc-1", None, None, None),
    ("agy-1", "root-1", None, None, "hermes-1", None, None),
    ("agy-1", "root-1", "garbage", None, None, None, None),
    ("agy-1", "", None, None, None, "agy-1", None),
])
def test_hook_state_agy_session_and_root_id(monkeypatch, agy, root, pid, cc, hermes, want_sid, want_root):
    from memory import hook_state
    for name, val in (
        ("ANTIGRAVITY_CONVERSATION_ID", agy),
        ("ANTIGRAVITY_ROOT_CONVERSATION_ID", root),
        ("CLAUDE_PID", pid),
        ("CLAUDE_CODE_SESSION_ID", cc),
        ("HERMES_SESSION_ID", hermes),
    ):
        if val is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, val)
    assert hook_state.agy_session_id() == want_sid
    assert hook_state.agy_root_session_id() == want_root


def test_hook_state_agy_record_round_trip_follow_and_fail_open(tmp_path, monkeypatch):
    from memory import hook_state
    assert hook_state.AGY_PROJECT_HOOK == "agy_project"
    assert hook_state.read_agy_project("a1") == ("unreadable", "")      # no hooks.db
    assert hook_state.read_agy_answer("a1") == ("unreadable", "")
    assert hook_state.read_agy_record("a1") == ("unreadable", {})
    assert hook_state.agy_row_exists("a1") is False
    assert not hook_state.DB_PATH.exists()                              # read-only: never created

    assert hook_state.set_agy_project("a1", "", "start")
    assert hook_state.read_agy_project("a1") == ("ok", "")
    assert hook_state.read_agy_project("a2") == ("none", "")
    assert hook_state.agy_row_exists("a1") is True
    assert hook_state.agy_row_exists("a2") is False

    assert hook_state.set_agy_project("a1", "alpha", "use")
    assert hook_state.read_agy_project("a1") == ("ok", "alpha")
    status, rec = hook_state.read_agy_record("a1")
    assert status == "ok" and rec["project"] == "alpha" and rec["by"] == "use" and len(rec["at"]) == 19

    # Follow chain up to 5 hops, 6th hop and loop unreadable
    assert not hook_state.set_agy_follow("self", "self")
    assert not hook_state.set_agy_follow("", "a1")
    hook_state.set_agy_project("s0", "beta", "use")
    for i in range(1, 7):
        assert hook_state.set_agy_follow(f"s{i}", f"s{i - 1}")
    assert hook_state.read_agy_project("s5") == ("ok", "beta")
    assert hook_state.read_agy_project("s6") == ("unreadable", "")
    assert hook_state.read_agy_record("s1")[1]["follow"] == "s0"
    hook_state.set_agy_follow("loop-a", "loop-b")
    hook_state.set_agy_follow("loop-b", "loop-a")
    assert hook_state.read_agy_project("loop-a") == ("unreadable", "")

    # Broken DB fails open
    bad = tmp_path / "not-a-db.db"
    bad.write_bytes(b"not sqlite" * 100)
    monkeypatch.setattr(hook_state, "DB_PATH", bad)
    assert hook_state.read_agy_project("a1") == ("unreadable", "")
    assert hook_state.read_agy_answer("a1") == ("unreadable", "")
    assert hook_state.read_agy_record("a1") == ("unreadable", {})
    assert hook_state.agy_row_exists("a1") is False
    assert hook_state.set_agy_project("a1", "alpha", "use") is False
    assert hook_state.set_agy_follow("a1", "a0") is False


def test_an_agy_record_answers_alone_and_switches_live(agy_projects, monkeypatch):
    from memory import hook_state
    _agy_env(monkeypatch, "agy-1")
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    hook_state.set_agy_project("agy-1", "gamma", "use")
    assert (_active_name(), pr.active_source()) == ("gamma", "session")
    assert pr.get_active_project() == pr.load_projects()["gamma"]
    hook_state.set_agy_project("agy-1", "beta", "use")
    assert (_active_name(), pr.active_source()) == ("beta", "session")
    assert _resolver_rows() == []


def test_an_empty_agy_record_skips_stamp_setting_env_and_branch(agy_projects, monkeypatch):
    from memory import hook_state
    _agy_env(monkeypatch, "agy-1")
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    hook_state.stamp_session_start("agy-1", "2026-12-27 12:00:00", project="beta")
    hook_state.set_agy_project("agy-1", "", "clear")
    assert (_active_name(), pr.active_source()) == (None, None)
    assert _resolver_rows() == []


@pytest.mark.parametrize("stamped", ["beta", None])
def test_no_agy_record_takes_the_stamp_and_logs_once(agy_projects, monkeypatch, stamped):
    from memory import hook_state
    _agy_env(monkeypatch, "agy-1")
    pr.set_active_setting("gamma")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    hook_state.stamp_session_start("agy-1", "2026-12-27 12:00:00", project=stamped)
    want = ("beta", "session") if stamped else (None, None)
    assert (_active_name(), pr.active_source()) == want
    assert _active_name() == want[0]
    assert _resolver_rows() == [
        {"session_id": "agy-1", "check_name": "resolve", "outcome": "no-agy-record",
         "reason": f"Antigravity session agy-1: no project record: the SessionStart stamp answered: "
                   f"{stamped or 'no project'}"}]


def test_no_agy_record_and_no_stamp_is_no_project_and_logs_once(agy_projects, monkeypatch):
    from memory import hook_state
    _agy_env(monkeypatch, "agy-new")
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    hook_state.set_state("other", "x", {})
    assert (_active_name(), pr.active_source()) == (None, None)
    assert _active_name() is None
    assert _resolver_rows() == [
        {"session_id": "agy-new", "check_name": "resolve", "outcome": "no-agy-record",
         "reason": "Antigravity session agy-new: no project record and no stamp: no project"}]


def test_unregistered_agy_record_warns_once_and_returns_none(agy_projects, monkeypatch, capsys):
    from memory import hook_state
    _agy_env(monkeypatch, "agy-1")
    pr.set_active_setting("beta")
    hook_state.set_agy_project("agy-1", "nope", "use")
    assert (_active_name(), pr.active_source()) == (None, None)
    assert _active_name() is None
    assert capsys.readouterr().err == ("WARN this Antigravity session's record names 'nope', "
                                       "which is not a registered project; ignored\n")


def test_unreadable_agy_record_logs_once_and_returns_none(agy_projects, monkeypatch):
    from memory import hook_state
    _agy_env(monkeypatch, "agy-1")
    pr.set_active_setting("beta")
    hook_state.set_state("other", "x", {})
    conn = hook_state.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) "
                 "VALUES ('agy-1', 'agy_project', '{not')")
    conn.commit()
    conn.close()
    assert (_active_name(), pr.active_source()) == (None, None)
    assert _active_name() is None
    assert [r["outcome"] for r in _resolver_rows()] == ["agy-record-unreadable"]


def test_agy_follow_chain_reads_parent_live(agy_projects, monkeypatch):
    from memory import hook_state
    _agy_env(monkeypatch, "agy-child")
    pr.set_active_setting("beta")
    hook_state.set_agy_project("agy-parent", "gamma", "use")
    hook_state.set_agy_follow("agy-child", "agy-parent")
    assert (_active_name(), pr.active_source()) == ("gamma", "session")
    hook_state.set_agy_project("agy-parent", "alpha", "use")
    assert (_active_name(), pr.active_source()) == ("alpha", "session")
    hook_state.set_agy_project("agy-parent", "", "clear")
    assert (_active_name(), pr.active_source()) == (None, None)


def test_agy_subagent_falls_back_to_root_conversation_when_unstamped(agy_projects, monkeypatch):
    from memory import hook_state
    _agy_env(monkeypatch, "agy-sub", root="agy-root")
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "beta")
    hook_state.set_agy_project("agy-root", "gamma", "use")
    assert (_active_name(), pr.active_source()) == ("gamma", "session")
    assert _resolver_rows() == []

    # Live switch in root tab is seen immediately by subagent
    hook_state.set_agy_project("agy-root", "", "clear")
    assert (_active_name(), pr.active_source()) == (None, None)

    # Root with only a SessionStart stamp also answers for unstamped subagent
    _agy_env(monkeypatch, "agy-sub-2", root="agy-root-stamped")
    hook_state.stamp_session_start("agy-root-stamped", "2026-12-27 12:00:00", project="beta")
    assert (_active_name(), pr.active_source()) == ("beta", "session")

    # Subagent's own record wins over root
    hook_state.set_agy_project("agy-sub-2", "", "clear")
    assert (_active_name(), pr.active_source()) == (None, None)


@pytest.mark.parametrize("variable,value", [
    ("CLAUDE_PID", "4321"),
    ("CLAUDE_CODE_SESSION_ID", "cc-1"),
])
def test_claude_env_takes_precedence_over_antigravity_env(agy_projects, monkeypatch, variable, value):
    from memory import hook_state
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "agy-1")
    monkeypatch.setenv(variable, value)
    hook_state.set_agy_project("agy-1", "gamma", "use")
    pr.set_active_setting("beta")
    assert (_active_name(), pr.active_source()) == ("beta", "setting")
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    assert (_active_name(), pr.active_source()) == ("alpha", "env")


def test_hermes_env_takes_precedence_over_antigravity_env(agy_projects, monkeypatch):
    from memory import hook_state
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "agy-1")
    monkeypatch.setenv("HERMES_SESSION_ID", "hermes-1")
    hook_state.set_agy_project("agy-1", "gamma", "use")
    hook_state.set_hermes_project("hermes-1", "beta", "use")
    assert (_active_name(), pr.active_source()) == ("beta", "session")


def test_pinned_agy_session_works_without_env_and_with_claude_pid(agy_projects, monkeypatch):
    from memory import hook_state
    pr.set_active_setting("beta")
    hook_state.set_agy_project("agy-1", "gamma", "use")
    pr.use_session("agy-1")
    assert (_active_name(), pr.active_source()) == ("gamma", "session")
    monkeypatch.setenv("CLAUDE_PID", "4321")
    assert (_active_name(), pr.active_source()) == ("gamma", "session")
    hook_state.set_agy_project("agy-1", "", "clear")
    assert (_active_name(), pr.active_source()) == (None, None)


def test_no_agy_session_loads_nothing_new(agy_projects, monkeypatch):
    monkeypatch.setattr(pr, "_hook_state", lambda: (_ for _ in ()).throw(AssertionError("loaded")))
    assert (_active_name(), pr.active_source()) == ("alpha", "branch")
