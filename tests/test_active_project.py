"""The active_project setting and the resolver order (SIMP-D1-121, project layer
spec 1.7 and 4.4): the session's stamp, then SIMPLEX_PROJECT, then the setting in
database/config.json, then the branch. A name that is not a registered project
is ignored with one WARN line. With no setting, nothing changes."""
import io
import json
import sys
import textwrap
from types import SimpleNamespace

import pytest

import project_resolver as pr
from memory import hook_state


@pytest.fixture
def projects(tmp_path, monkeypatch):
    """Three registered projects; the branch maps to alpha."""
    dirs = {}
    for name in ("alpha", "beta", "gamma"):
        dirs[name] = tmp_path / f"proj_{name}"
        (dirs[name] / "database").mkdir(parents=True)
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {dirs['alpha']}
            ticket_prefix: ALPH
            branch: alpha-branch
          beta:
            path: {dirs['beta']}
            ticket_prefix: BETA
            branch: beta-branch
          gamma:
            path: {dirs['gamma']}
            ticket_prefix: GAMM
            branch: gamma-branch
            manifest: tools/simplex.yaml
    """), encoding="utf-8")
    monkeypatch.setattr(pr, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(pr, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(pr, "_projects_cache", None)
    monkeypatch.setattr(pr, "_machine_cache", ...)
    monkeypatch.setattr(pr, "_branch_cache", "alpha-branch")
    return dirs


def _stamp(sid, project=None):
    hook_state.stamp_session_start(sid, "2026-10-19 08:00:00", project=project)


def _resolver_rows():
    conn = hook_state.get_connection()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT session_id, check_name, outcome, reason FROM hook_events "
            "WHERE hook = 'project_resolver'")]
    finally:
        conn.close()


def _name():
    active = pr.get_active_project()
    return active["name"] if active else None


# ── the order ─────────────────────────────────────────────────────────────────

def test_branch_mode_answers_from_the_branch(projects):
    assert (_name(), pr.active_source()) == ("alpha", "branch")
    pr._branch_cache = "develop"
    assert (_name(), pr.active_source()) == (None, None)


def test_setting_wins_over_branch(projects):
    pr.set_active_setting("beta")
    assert (_name(), pr.active_source()) == ("beta", "setting")


def test_env_wins_over_setting(projects, monkeypatch):
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    assert (_name(), pr.active_source()) == ("gamma", "env")


def test_session_stamp_wins_over_env(projects, monkeypatch):
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    _stamp("s1", project="alpha")
    pr._branch_cache = "develop"
    pr.use_session("s1")
    assert (_name(), pr.active_source()) == ("alpha", "session")


def test_the_stamp_is_read_only_for_a_pinned_session(projects):
    _stamp("s1", project="beta")
    assert _name() == "alpha"           # no pin: shell tools and CLIs never read hooks.db
    pr.use_session("s1")
    assert _name() == "beta"
    pr.use_session("other")             # a session with no stamp
    assert _name() == "alpha"


def test_use_session_sanitizes_like_the_hooks(projects):
    _stamp("a_b_c", project="beta")
    pr.use_session("a/b c")
    assert pr._session_id == "a_b_c" and _name() == "beta"
    pr.use_session("")
    assert pr._session_id is None and _name() == "alpha"


def test_stamp_without_project_skips_the_setting(projects, monkeypatch):
    """SIMP-D2-211 (finding F1, the former SIMP-D2-178): a session whose stamp
    names no project never reads the live setting; SIMPLEX_PROJECT still wins."""
    _stamp("s1")
    pr.set_active_setting("beta")
    pr.use_session("s1")
    assert (_name(), pr.active_source()) == ("alpha", "branch")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    assert (_name(), pr.active_source()) == ("gamma", "env")


def test_an_unpinned_shell_tool_reads_its_session_from_claude_code_session_id(projects, monkeypatch):
    """A shell-run ticket or memory tool (no hook pinned it) in a no-project tab:
    the session CLAUDE_CODE_SESSION_ID names, spelt the hooks' way, decides
    the check; the variable never pins the process."""
    _stamp("a_b", project=None)
    pr.set_active_setting("beta")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "a/b")
    assert (_name(), pr.active_source()) == ("alpha", "branch")
    assert pr._session_id is None
    assert _resolver_rows() == []
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "other")          # no stamp for that session
    assert (_name(), pr.active_source()) == ("beta", "setting")
    assert _resolver_rows() == []                                  # an unpinned run logs nothing


def test_an_unpinned_session_whose_stamp_names_a_project_follows_todays_order(projects, monkeypatch):
    """CLAUDE_CODE_SESSION_ID serves the no-project check only: it never makes
    the stamp's project step 1 (SIMPLEX_PROJECT carries it to the shell)."""
    _stamp("s1", project="gamma")
    pr.set_active_setting("beta")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s1")
    assert (_name(), pr.active_source()) == ("beta", "setting")
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    assert (_name(), pr.active_source()) == ("beta", "setting")


def test_no_stamp_and_no_hooks_db_leave_the_setting_and_create_nothing(projects, monkeypatch):
    pr.set_active_setting("beta")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s1")
    assert not hook_state.DB_PATH.exists()
    assert (_name(), pr.active_source()) == ("beta", "setting")
    assert not hook_state.DB_PATH.exists()                         # read-only: hooks.db never created
    hook_state.set_state("other_hook", "s1", {})                   # hooks.db, but no stamp for s1
    assert (_name(), pr.active_source()) == ("beta", "setting")


@pytest.mark.parametrize("pinned", [True, False])
def test_an_unreadable_hooks_db_leaves_the_setting(projects, monkeypatch, tmp_path, pinned):
    """Fail-open: a ticket command still works when hooks.db is broken."""
    bad = tmp_path / "not-a-db.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(hook_state, "DB_PATH", bad)
    pr.set_active_setting("beta")
    if pinned:
        pr.use_session("s1")
    else:
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s1")
    assert (_name(), pr.active_source()) == ("beta", "setting")
    assert bad.read_bytes() == b"this is not sqlite" * 100


def test_a_stamp_row_that_is_not_json_counts_as_no_stamp(projects, monkeypatch):
    pr.set_active_setting("beta")
    conn = hook_state.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) VALUES ('s1', 'session', '{not')")
    conn.commit()
    conn.close()
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s1")
    assert (_name(), pr.active_source()) == ("beta", "setting")


@pytest.mark.parametrize("step", ["session", "env", "setting"])
def test_an_invalid_name_falls_through_with_one_warning(projects, monkeypatch, capsys, step):
    source = {"session": "this session's stamp", "env": "SIMPLEX_PROJECT",
              "setting": "database/config.json active_project"}[step]
    if step == "session":
        _stamp("s1", project="nope")
        pr.use_session("s1")
    elif step == "env":
        monkeypatch.setenv("SIMPLEX_PROJECT", "nope")
    else:
        pr.set_active_setting("nope")
    assert (_name(), pr.active_source()) == ("alpha", "branch")
    assert _name() == "alpha"           # asked again in the same process
    err = capsys.readouterr().err
    assert err == f"WARN {source} names 'nope', which is not a registered project; ignored\n"


def test_an_invalid_stamp_falls_to_the_env_then_the_setting(projects, monkeypatch, capsys):
    _stamp("s1", project="nope")
    pr.use_session("s1")
    pr.set_active_setting("beta")
    assert (_name(), pr.active_source()) == ("beta", "setting")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    assert (_name(), pr.active_source()) == ("gamma", "env")
    assert "this session's stamp names 'nope'" in capsys.readouterr().err


def test_brain_name_is_valid_only_when_registered(projects, tmp_path, capsys):
    assert not pr.is_valid_project_name("simplex_mind")
    pr.set_active_setting("simplex_mind")
    assert (_name(), pr.active_source()) == ("alpha", "branch")
    assert "names 'simplex_mind'" in capsys.readouterr().err
    with open(pr._PROJECTS_YAML, "a", encoding="utf-8") as f:
        f.write(f"  simplex_mind:\n    path: {tmp_path}\n    ticket_prefix: SIMP\n")
    pr._projects_cache = None
    assert pr.is_valid_project_name("simplex_mind")
    assert (_name(), pr.active_source()) == ("simplex_mind", "setting")


@pytest.mark.parametrize("name", ["", "-alpha", "al pha", "alpha\n", "../alpha", None, 3, ["alpha"]])
def test_names_that_are_not_slugs_are_invalid(projects, name):
    assert not pr.is_valid_project_name(name)


def test_slug_names_registered_are_valid(projects):
    assert pr.is_valid_project_name("alpha")
    assert not pr.is_valid_project_name("delta")


# ── the no-stamp event ────────────────────────────────────────────────────────

def test_no_stamp_event_logged_once_in_setting_mode(projects):
    pr.set_active_setting("beta")
    hook_state.set_state("other_hook", "s1", {})   # hooks.db exists; s1 has no SessionStart stamp
    pr.use_session("s1")
    assert _name() == "beta" and _name() == "beta"
    assert _resolver_rows() == [{"session_id": "s1", "check_name": "resolve", "outcome": "no-stamp",
                                 "reason": "no session stamp: using setting beta"}]


def test_no_stamp_event_not_logged_for_a_stamp_without_a_project(projects):
    """SIMP-D2-211: a session stamped with no project has a stamp; it skips the
    setting and logs no `no-stamp` row (before this piece it took the setting
    and logged one)."""
    pr.set_active_setting("beta")
    _stamp("s1")                        # stamped before the setting existed
    pr.use_session("s1")
    assert (_name(), pr.active_source()) == ("alpha", "branch")
    assert _resolver_rows() == []


def test_no_stamp_event_not_logged_without_a_pin_or_in_branch_mode(projects):
    pr.set_active_setting("beta")
    assert _name() == "beta"            # no pinned session: a CLI or a scheduled task
    pr.set_active_setting(None)
    pr.use_session("s1")
    assert _name() == "alpha"           # branch mode
    assert _resolver_rows() == []


def test_a_stamp_that_names_the_project_logs_nothing(projects):
    pr.set_active_setting("beta")
    _stamp("s1", project="beta")
    pr.use_session("s1")
    assert _name() == "beta"
    assert _resolver_rows() == []


# ── a Hermes session's own record (SIMP-D1-260) ──────────────────────────────

def _hermes_env(monkeypatch, sid="local-abc"):
    monkeypatch.setenv("HERMES_SESSION_ID", sid)
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)


def test_a_hermes_record_answers_alone(projects, monkeypatch):
    """A shell tool in a Hermes session: the record wins over the setting,
    SIMPLEX_PROJECT and the branch, and a switch written in the same process
    is seen at once (nothing cached)."""
    _hermes_env(monkeypatch)
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    hook_state.set_hermes_project("local-abc", "gamma", "use")
    assert (_name(), pr.active_source()) == ("gamma", "session")
    assert pr.get_active_project() == pr.load_projects()["gamma"]
    hook_state.set_hermes_project("local-abc", "beta", "use")
    assert (_name(), pr.active_source()) == ("beta", "session")
    assert _resolver_rows() == []


def test_an_empty_hermes_record_wins_over_the_stamp(projects, monkeypatch):
    """A record naming no project is no project: the stamp, the setting,
    SIMPLEX_PROJECT and the branch (alpha) are not consulted, and nothing is logged."""
    _hermes_env(monkeypatch)
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    _stamp("local-abc", project="beta")
    hook_state.set_hermes_project("local-abc", "", "clear")
    assert (_name(), pr.active_source()) == (None, None)
    hook_state.set_hermes_project("local-abc", "gamma", "use")    # a record naming a project wins too
    assert (_name(), pr.active_source()) == ("gamma", "session")
    assert _resolver_rows() == []


@pytest.mark.parametrize("stamped", ["beta", None])
def test_no_hermes_record_takes_the_stamp(projects, monkeypatch, stamped):
    """Ruling 1 of memory SIMP-M-D1-298: a Hermes session with a stamp and no
    record (open before records existed) keeps the stamp's project, a stamp
    naming none is no project; SIMPLEX_PROJECT, the setting and the branch stay
    unread. Logged once as no-hermes-record, saying the stamp answered."""
    _hermes_env(monkeypatch)
    pr.set_active_setting("gamma")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    _stamp("local-abc", project=stamped)
    want = ("beta", "session") if stamped else (None, None)
    assert (_name(), pr.active_source()) == want
    assert _name() == want[0]
    assert _resolver_rows() == [
        {"session_id": "local-abc", "check_name": "resolve", "outcome": "no-hermes-record",
         "reason": f"Hermes session local-abc: no project record: the SessionStart stamp answered: "
                   f"{stamped or 'no project'}"}]


def test_no_hermes_record_and_no_stamp_is_no_project(projects, monkeypatch):
    _hermes_env(monkeypatch)
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "gamma")
    hook_state.set_state("other", "x", {})                    # hooks.db exists, nothing for local-abc
    assert (_name(), pr.active_source()) == (None, None)
    assert _name() is None
    assert _resolver_rows() == [
        {"session_id": "local-abc", "check_name": "resolve", "outcome": "no-hermes-record",
         "reason": "Hermes session local-abc: no project record and no stamp: no project"}]


def test_an_unregistered_stamp_with_no_hermes_record_warns_once(projects, monkeypatch, capsys):
    _hermes_env(monkeypatch)
    pr.set_active_setting("beta")
    _stamp("local-abc", project="nope")
    assert (_name(), pr.active_source()) == (None, None)
    assert _name() is None
    assert capsys.readouterr().err == ("WARN this session's stamp names 'nope', "
                                       "which is not a registered project; ignored\n")


def test_a_hermes_child_whose_parent_has_no_record_takes_the_parents_stamp(projects, monkeypatch):
    _hermes_env(monkeypatch, "local-child")
    _stamp("local-parent", project="gamma")
    _stamp("local-child", project="beta")                     # the child's own stamp is not the answer
    hook_state.set_hermes_follow("local-child", "local-parent")
    assert (_name(), pr.active_source()) == ("gamma", "session")


def test_an_unreadable_hermes_record_is_no_project_and_logged_once(projects, monkeypatch):
    _hermes_env(monkeypatch)
    pr.set_active_setting("beta")
    hook_state.set_state("other", "x", {})
    conn = hook_state.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) "
                 "VALUES ('local-abc', 'hermes_project', '{not')")
    conn.commit()
    conn.close()
    assert (_name(), pr.active_source()) == (None, None)
    assert _name() is None
    assert [r["outcome"] for r in _resolver_rows()] == ["hermes-record-unreadable"]


def test_a_hermes_record_naming_an_unregistered_project_warns_once(projects, monkeypatch, capsys):
    _hermes_env(monkeypatch)
    pr.set_active_setting("beta")
    hook_state.set_hermes_project("local-abc", "nope", "use")
    assert (_name(), pr.active_source()) == (None, None)
    assert _name() is None
    assert capsys.readouterr().err == ("WARN this Hermes session's record names 'nope', "
                                       "which is not a registered project; ignored\n")


def test_a_hermes_child_follows_its_parent_live(projects, monkeypatch):
    _hermes_env(monkeypatch, "local-child")
    pr.set_active_setting("beta")
    hook_state.set_hermes_project("local-parent", "gamma", "use")
    hook_state.set_hermes_follow("local-child", "local-parent")
    assert (_name(), pr.active_source()) == ("gamma", "session")
    hook_state.set_hermes_project("local-parent", "alpha", "use")
    assert (_name(), pr.active_source()) == ("alpha", "session")
    hook_state.set_hermes_project("local-parent", "", "clear")
    assert (_name(), pr.active_source()) == (None, None)


def test_a_hook_pinned_to_a_hermes_session_answers_as_the_shell_does(projects, monkeypatch):
    """With HERMES_SESSION_ID in the environment, and with none (the pinned id
    has a hermes_project row): the same answers as the shell tool."""
    pr.set_active_setting("beta")
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    hook_state.set_hermes_project("local-abc", "gamma", "use")
    _hermes_env(monkeypatch)
    shell = (_name(), pr.active_source())
    pr.use_session("local-abc")
    assert (_name(), pr.active_source()) == shell == ("gamma", "session")
    monkeypatch.delenv("HERMES_SESSION_ID")
    assert (_name(), pr.active_source()) == ("gamma", "session")      # the row marks it Hermes
    hook_state.set_hermes_project("local-abc", "", "clear")
    assert (_name(), pr.active_source()) == (None, None)


def test_a_pinned_hook_in_a_hermes_process_takes_the_pinned_session(projects, monkeypatch):
    """The pinned id wins over HERMES_SESSION_ID; with no record it has no project."""
    _hermes_env(monkeypatch, "local-other")
    hook_state.set_hermes_project("local-other", "gamma", "use")
    pr.set_active_setting("beta")
    pr.use_session("local-abc")
    assert (_name(), pr.active_source()) == (None, None)


@pytest.mark.parametrize("variable", ["CLAUDE_PID", "CLAUDE_CODE_SESSION_ID"])
def test_a_claude_code_process_is_never_a_hermes_session(projects, monkeypatch, variable):
    """HERMES_SESSION_ID inherited from a Hermes terminal, a record for it, no
    pin: today's order, and nothing read or logged for Hermes."""
    monkeypatch.setenv("HERMES_SESSION_ID", "local-abc")
    monkeypatch.setenv(variable, "4321")
    hook_state.set_hermes_project("local-abc", "gamma", "use")
    pr.set_active_setting("beta")
    assert (_name(), pr.active_source()) == ("beta", "setting")
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")
    assert (_name(), pr.active_source()) == ("alpha", "env")
    _stamp("cc-1", project="beta")
    pr.use_session("cc-1")                               # a Claude Code hook: its stamp, as today
    assert (_name(), pr.active_source()) == ("beta", "session")
    assert _resolver_rows() == []


def test_a_pinned_session_with_a_hermes_row_is_hermes_even_with_claude_pid(projects, monkeypatch):
    """A Hermes started from a Claude Code shell inherits CLAUDE_PID: its hooks,
    pinned to a session that has a row, still answer from the record."""
    monkeypatch.setenv("CLAUDE_PID", "4321")
    monkeypatch.delenv("HERMES_SESSION_ID", raising=False)
    pr.set_active_setting("beta")
    hook_state.set_hermes_project("local-abc", "gamma", "use")
    pr.use_session("local-abc")
    assert (_name(), pr.active_source()) == ("gamma", "session")
    hook_state.set_hermes_project("local-abc", "", "clear")
    assert (_name(), pr.active_source()) == (None, None)


def test_a_pinned_claude_code_session_with_a_broken_hooks_db_is_not_hermes(projects, monkeypatch, tmp_path):
    bad = tmp_path / "not-a-db.db"
    bad.write_bytes(b"this is not sqlite" * 100)
    monkeypatch.setattr(hook_state, "DB_PATH", bad)
    pr.set_active_setting("beta")
    pr.use_session("s1")
    assert (_name(), pr.active_source()) == ("beta", "setting")


def test_no_hermes_session_loads_nothing_new(projects, monkeypatch):
    """No pin and no HERMES_SESSION_ID: step 0 never reaches hook_state."""
    monkeypatch.setattr(pr, "_hook_state", lambda: (_ for _ in ()).throw(AssertionError("loaded")))
    assert (_name(), pr.active_source()) == ("alpha", "branch")


# ── the setting file ──────────────────────────────────────────────────────────

def test_set_active_setting_keeps_other_keys_and_their_order(projects):
    cfg = pr._CONFIG_JSON
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({"onboarding_complete": True, "private_names": ["x"], "zeta": 1}),
                   encoding="utf-8")
    pr.set_active_setting("beta")
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert list(data) == ["onboarding_complete", "private_names", "zeta", "active_project"]
    assert data["private_names"] == ["x"] and pr.get_active_setting() == "beta"
    pr.set_active_setting("gamma")
    assert list(json.loads(cfg.read_text(encoding="utf-8"))) == list(data)
    pr.set_active_setting(None)
    text = cfg.read_text(encoding="utf-8")
    assert text == json.dumps({"onboarding_complete": True, "private_names": ["x"], "zeta": 1},
                              indent=2) + "\n"
    assert pr.get_active_setting() is None
    assert [p.name for p in cfg.parent.iterdir()] == ["config.json"]   # no temp file left


def test_set_active_setting_creates_a_missing_file(projects):
    assert not pr._CONFIG_JSON.exists()
    pr.set_active_setting("alpha")
    assert pr._CONFIG_JSON.read_text(encoding="utf-8") == '{\n  "active_project": "alpha"\n}\n'


@pytest.mark.parametrize("content", ["{not json", "[1, 2]", ""])
def test_set_active_setting_raises_on_an_unreadable_file_and_leaves_it(projects, content):
    cfg = pr._CONFIG_JSON
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        pr.set_active_setting("alpha")
    with pytest.raises(ValueError):
        pr.set_active_setting(None)
    assert cfg.read_text(encoding="utf-8") == content


@pytest.mark.parametrize("content", [None, "{not json", "[1]", '{"other": 1}', '{"active_project": ""}',
                                     '{"active_project": 7}', '{"active_project": null}'])
def test_get_active_setting_is_none_and_never_raises(projects, content):
    if content is not None:
        pr._CONFIG_JSON.parent.mkdir(parents=True, exist_ok=True)
        pr._CONFIG_JSON.write_text(content, encoding="utf-8")
    assert pr.get_active_setting() is None
    assert (_name(), pr.active_source()) == ("alpha", "branch")


def test_get_active_setting_returns_the_raw_string(projects):
    pr.set_active_setting("not-registered")
    assert pr.get_active_setting() == "not-registered"


def test_manifest_key_is_loaded(projects):
    assert pr.load_projects()["gamma"]["manifest"] == "tools/simplex.yaml"
    assert pr.load_projects()["alpha"]["manifest"] is None


# ── hooks pin their session ──────────────────────────────────────────────────

def _feed(monkeypatch, body):
    raw = json.dumps(body).encode()
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(raw), isatty=lambda: False))


@pytest.mark.parametrize("hook", ["protocol_gate", "memory_recall", "pretooluse_gate"])
def test_the_three_prompt_and_tool_hooks_pin_their_session(projects, monkeypatch, capsys, hook):
    """Each hook pins first thing in main(); the payloads below return early,
    after the pin, so nothing else in the hook runs."""
    pinned = []
    monkeypatch.setattr(pr, "use_session", lambda sid: pinned.append(sid))
    if hook == "protocol_gate":
        from memory import protocol_gate as mod
        body = {"session_id": "p/1", "prompt": "<task-notification><task-id>x</task-id>"}
    elif hook == "memory_recall":
        from memory import memory_recall as mod
        monkeypatch.setattr(sys, "argv", ["memory_recall.py"])
        body = {"session_id": "p/1", "prompt": "hi"}
    else:
        from tickets import pretooluse_gate as mod
        body = {"session_id": "p/1", "tool_name": "Read"}
    _feed(monkeypatch, body)
    assert mod.main() == 0
    assert pinned == ["p_1"]


# ── how the resolver loads hook_state (R13) ──────────────────────────────────

def test_resolver_reuses_the_loaded_hook_state():
    assert pr._hook_state() is hook_state


def test_resolver_never_loads_the_memory_package_in_a_hook():
    """Script mode, as the protocol gate runs: the resolver takes the gate's own
    top-level hook_state and never runs memory/__init__.py, which loads the
    search and embedding stack (about 0.4 s per prompt)."""
    import os
    import subprocess
    from pathlib import Path
    memory_dir = Path(pr.__file__).resolve().parent / "memory"
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import protocol_gate as g; "
            "h = g.project_resolver._hook_state(); "
            "print(h is g.hook_state, 'memory' in sys.modules, h.__name__)")
    env = {k: v for k, v in os.environ.items() if k not in ("SIMPLEX_PROJECT", "CLAUDE_ENV_FILE")}
    out = subprocess.run([sys.executable, "-c", code, str(memory_dir)], capture_output=True, text=True,
                         encoding="utf-8", env=env, timeout=60)
    assert out.stdout.split() == ["True", "False", "hook_state"], out.stderr
