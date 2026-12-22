"""Push guard PreToolUse hook contract (SIMP-D2-053): DENIES agent-driven
`git push` of any simplex_mind branch outside {master, develop} — the family's
first denying hook. Zero ask rows: every ambiguity after a brain-push is
established denies, with a hand-run remediation in the message. Pushes into a
registered project repo follow its ref file's `- Pushing:` line and are never a
force-push or a delete (SIMP-D2-191); other folders and non-push commands stay
silent; the guard fails open on its own errors (degraded marker, no decision)."""
import io
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

import push_guard
from memory import hook_state


# ---------------------------------------------------------------- pure parser

def test_split_segments_operators_newlines_and_quotes():
    assert push_guard.split_segments("a && b; c | d\ne") == ["a", "b", "c", "d", "e"]
    # quoted operators do not split
    segs = push_guard.split_segments('echo "a && b; c" && git status')
    assert segs == ['echo "a && b; c"', "git status"]


def test_effective_dirs_tracks_cd_and_powershell_synonyms(tmp_path):
    segs = push_guard.split_segments("cd /proj && git push; Set-Location /other; git push")
    pairs = push_guard.effective_dirs(segs, str(tmp_path))
    assert pairs[0] == ("cd /proj", str(tmp_path))
    assert pairs[1][1].replace("\\", "/").endswith("/proj")
    assert pairs[3][1].replace("\\", "/").endswith("/other")


def test_parse_push_ignores_non_push_commands():
    assert push_guard.parse_push("git status") is None
    assert push_guard.parse_push("echo git push") is None  # 'git' not command head after echo... still parsed?
    assert push_guard.parse_push("ls -la") is None


def test_parse_push_finds_push_mid_segment():
    parsed = push_guard.parse_push("if ($?) { git push origin animal-town }")
    assert parsed is not None
    assert parsed.remote == "origin"
    assert "animal-town" in parsed.refspecs


def test_parse_push_consumes_arg_taking_flags():
    parsed = push_guard.parse_push("git push -o ci.skip origin master")
    assert parsed.remote == "origin" and parsed.refspecs == ["master"]
    parsed = push_guard.parse_push("git push --push-option=ci.skip origin master")
    assert parsed.remote == "origin" and parsed.refspecs == ["master"]


def test_parse_push_unknown_double_dash_flag_marks_ambiguity():
    parsed = push_guard.parse_push("git push --weird-flag value origin animal-town")
    assert parsed.ambiguous


def test_parse_push_extracts_c_path_and_modes():
    parsed = push_guard.parse_push("git -C /somewhere push --mirror")
    assert parsed.c_path == "/somewhere" and parsed.mirror
    parsed = push_guard.parse_push("git push --delete origin topic")
    assert parsed.delete and parsed.refspecs == ["topic"]
    parsed = push_guard.parse_push("git push --tags origin")
    assert parsed.tags and not parsed.refspecs


# ------------------------------------------------------------ integration env

@pytest.fixture
def guard_env(tmp_path, monkeypatch):
    """Temp brain root + temp hooks.db + fake current-branch lookup."""
    brain = tmp_path / "brainroot"
    (brain / "sub").mkdir(parents=True)
    project = tmp_path / "project_repo"
    project.mkdir()
    monkeypatch.setattr(push_guard, "_REPO_ROOT", brain)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")

    branch_box = {"value": "animal-town"}
    monkeypatch.setattr(push_guard, "_current_branch", lambda d: branch_box["value"])
    projects = []   # what projects.yaml registers: never the live file
    monkeypatch.setattr(push_guard, "_registered_projects", lambda: list(projects))

    def run(command, session_id="s1", tool_name="Bash", cwd=None, raw=None):
        payload = raw if raw is not None else json.dumps({
            "session_id": session_id,
            "tool_name": tool_name,
            "tool_input": {"command": command},
            "cwd": str(cwd or brain),
        }).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = push_guard.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    return SimpleNamespace(run=run, brain=brain, project=project, tmp=tmp_path,
                           branch=branch_box, projects=projects)


def _events(tmp):
    con = sqlite3.connect(tmp / "hooks.db")
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT outcome, reason FROM hook_events WHERE hook='push_guard'").fetchall()
    con.close()
    return [(r["outcome"], r["reason"]) for r in rows]


def _is_deny(out):
    return (out is not None
            and out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny")


# ------------------------------------------------------------------ deny rows

def test_deny_explicit_project_branch(guard_env):
    rc, out = guard_env.run("git push origin animal-town")
    assert rc == 0 and _is_deny(out)
    assert "[push-guard: denied" in out["systemMessage"]
    assert "run it yourself in a terminal" in out["hookSpecificOutput"]["permissionDecisionReason"]
    assert ("fired", "ref-not-allowed") in _events(guard_env.tmp)


def test_deny_bare_push_on_project_branch(guard_env):
    rc, out = guard_env.run("git push")
    assert _is_deny(out)


def test_deny_head_push_on_project_branch(guard_env):
    rc, out = guard_env.run("git push origin HEAD")
    assert _is_deny(out)


def test_deny_cross_publish_src_outside_set(guard_env):
    rc, out = guard_env.run("git push origin animal-town:develop")
    assert _is_deny(out)


def test_deny_delete_protected(guard_env):
    for cmd in ("git push --delete origin master",
                "git push origin :develop",
                "git push --delete origin main"):
        rc, out = guard_env.run(cmd)
        assert _is_deny(out), cmd


def test_deny_force_to_protected(guard_env):
    guard_env.branch["value"] = "develop"
    rc, out = guard_env.run("git push --force origin develop")
    assert _is_deny(out)
    rc, out = guard_env.run("git push origin +develop")
    assert _is_deny(out)
    # SIMP-D2-191: the `=<ref>` form and --force-if-includes are force too (the first was allowed before)
    for cmd in ("git push --force-with-lease=develop origin develop", "git push --force-if-includes origin develop"):
        rc, out = guard_env.run(cmd)
        assert _is_deny(out), cmd
    assert ("fired", "force-to-protected") in _events(guard_env.tmp)


def test_deny_all_and_mirror(guard_env):
    for cmd in ("git push --all origin", "git push --mirror origin"):
        rc, out = guard_env.run(cmd)
        assert _is_deny(out), cmd


def test_deny_second_remote_and_url(guard_env):
    for cmd in ("git push upstream master",
                "git push git@github.com:x/y.git master"):
        rc, out = guard_env.run(cmd)
        assert _is_deny(out), cmd
        assert ("fired", "remote-not-origin") in _events(guard_env.tmp)


def test_deny_unresolvable_branch(guard_env):
    guard_env.branch["value"] = None
    rc, out = guard_env.run("git push")
    assert _is_deny(out)
    assert ("fired", "branch-unresolvable") in _events(guard_env.tmp)


def test_deny_parse_ambiguity(guard_env):
    rc, out = guard_env.run("git push --weird-flag value origin animal-town")
    assert _is_deny(out)
    assert ("fired", "parse-ambiguity") in _events(guard_env.tmp)


def test_deny_git_c_into_brain_from_outside(guard_env):
    rc, out = guard_env.run(f'git -C "{guard_env.brain}" push origin animal-town',
                            cwd=guard_env.tmp)
    assert _is_deny(out)


def test_deny_mid_segment_powershell(guard_env):
    rc, out = guard_env.run("if ($?) { git push origin animal-town }",
                            tool_name="PowerShell")
    assert _is_deny(out)


def test_deny_newline_separated(guard_env):
    rc, out = guard_env.run("echo hi\ngit push origin animal-town")
    assert _is_deny(out)


def test_tag_by_name_denies_documented_false_positive(guard_env):
    rc, out = guard_env.run("git push origin v1.2.0")
    assert _is_deny(out)


# ----------------------------------------------------------------- allow rows

def test_allow_master_develop_refs(guard_env):
    for cmd in ("git push origin master", "git push origin develop",
                "git push origin master develop",
                "git push origin master:refs/heads/master",
                "git push origin develop:develop"):
        rc, out = guard_env.run(cmd)
        assert rc == 0 and out is None, cmd


def test_allow_bare_push_on_master(guard_env):
    guard_env.branch["value"] = "master"
    rc, out = guard_env.run("git push")
    assert out is None
    rc, out = guard_env.run("git push origin HEAD")
    assert out is None


def test_allow_project_repo_push(guard_env):
    rc, out = guard_env.run("git push origin any-branch", cwd=guard_env.project)
    assert out is None
    assert ("skipped", "outside-brain") in _events(guard_env.tmp)


def test_allow_cd_project_chain_from_brain(guard_env):
    rc, out = guard_env.run(f'cd "{guard_env.project}" && git push origin main')
    assert out is None


def test_allow_git_c_project_from_brain(guard_env):
    rc, out = guard_env.run(f'git -C "{guard_env.project}" push origin main')
    assert out is None


def test_allow_subdir_of_brain_still_guarded(guard_env):
    rc, out = guard_env.run("git push origin animal-town", cwd=guard_env.brain / "sub")
    assert _is_deny(out)


def test_allow_tags_only(guard_env):
    rc, out = guard_env.run("git push --tags origin")
    assert out is None


def test_allow_delete_unprotected_with_marker(guard_env):
    rc, out = guard_env.run("git push --delete origin develop-hermes-influence")
    assert rc == 0 and out is not None
    assert "permissionDecision" not in json.dumps(out)
    assert "[push-guard: allowed delete" in out["systemMessage"]
    assert ("allowed-delete", "remediation-path") in _events(guard_env.tmp)


def test_monitor_command_is_gated_like_a_shell_tool(guard_env):
    """SIMP-D2-148: Monitor carries a shell `command` and sat outside the guard."""
    rc, out = guard_env.run("git push origin animal-town && tail -f deploy.log", tool_name="Monitor")
    assert rc == 0 and _is_deny(out)
    assert ("fired", "ref-not-allowed") in _events(guard_env.tmp)
    rc, out = guard_env.run("tail -f deploy.log | grep --line-buffered ERROR", tool_name="Monitor")
    assert out is None
    # the ws form has no command at all
    raw = json.dumps({"session_id": "s1", "tool_name": "Monitor", "cwd": str(guard_env.brain),
                      "tool_input": {"ws": {"url": "wss://events.example.com"}, "description": "x"}}).encode()
    rc, out = guard_env.run("", raw=raw)
    assert rc == 0 and out is None


def test_non_push_and_ungated_tool_silent(guard_env):
    rc, out = guard_env.run("git status && ls")
    assert out is None
    rc, out = guard_env.run("git push origin animal-town", tool_name="Edit")
    assert out is None
    assert ("skipped", "ungated-tool") in _events(guard_env.tmp)


# -------------------------------------------------------------- failure modes

def test_malformed_stdin_fails_open(guard_env):
    rc, out = guard_env.run(None, raw=b"total garbage")
    assert rc == 0 and out is None


def test_guard_crash_degrades_visibly_without_decision(guard_env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("splat")
    monkeypatch.setattr(push_guard, "split_segments", boom)
    rc, out = guard_env.run("git push origin animal-town")
    assert rc == 0
    assert "[push-guard degraded:" in out["systemMessage"]
    assert "permissionDecision" not in json.dumps(out)
    assert ("degraded", "RuntimeError") in _events(guard_env.tmp)


def test_dry_run_treated_identically(guard_env):
    rc, out = guard_env.run("git push --dry-run origin animal-town")
    assert _is_deny(out)


# ------------------------------------------------------------------ doctor

def test_doctor_requires_push_guard_registration(tmp_path):
    import doctor
    root = tmp_path / "root"
    (root / ".claude").mkdir(parents=True)
    hooks = {"hooks": {"PreToolUse": [{"hooks": [
        {"command": "... session_digest.py ..."},
        {"command": "... protocol_gate.py ..."}, {"command": "... conversation_ingest.py ..."},
        {"command": "... pretooluse_gate.py ..."}, {"command": "... memory_recall.py ..."},
        {"command": "... evidence_capture.py ..."}, {"command": "... verification_stop.py ..."},
        {"command": "... agent_guard.py ..."}, {"command": "... pip_guard.py ..."},
        {"command": "... rm_guard.py ..."}, {"command": "... doctor_stop.py ..."},
        {"command": "... private_data_guard.py ..."}, {"command": "... rule_guard.py ..."},
        {"command": "... quick_loop_guard.py ..."}]}]}}
    (root / ".claude" / "settings.json").write_text(json.dumps(hooks), encoding="utf-8")
    result = doctor.check_hooks(root)
    assert result["level"] == doctor.FAIL and "push_guard.py" in result["detail"]

    hooks["hooks"]["PreToolUse"][0]["hooks"].append({"command": "... push_guard.py ..."})
    (root / ".claude" / "settings.json").write_text(json.dumps(hooks), encoding="utf-8")
    result = doctor.check_hooks(root)
    assert result["level"] == doctor.OK and "push-guard" in result["detail"]


# ------------------------------------------------ shell redirects (SIMP-D2-076)

def _decide_at(tmp_path, cmd, branch="develop"):
    parsed = push_guard.parse_push(cmd)
    return push_guard.decide(parsed, str(tmp_path), tmp_path, lambda d: branch)


def test_redirect_2_to_1_is_not_a_refspec(tmp_path):
    parsed = push_guard.parse_push("git push origin develop 2>&1")
    assert parsed.refspecs == ["develop"]
    assert _decide_at(tmp_path, "git push origin develop 2>&1")[0] == "allow"


def test_redirect_to_file_consumes_its_operand(tmp_path):
    for cmd in ("git push origin develop > out.txt",
                "git push origin develop >out.txt",
                "git push origin develop 2> err.log",
                "git push origin develop >> log.txt",
                "git push origin develop *>&1",          # PowerShell
                "git push origin develop &> all.log"):
        parsed = push_guard.parse_push(cmd)
        assert parsed.refspecs == ["develop"], cmd
        assert _decide_at(tmp_path, cmd)[0] == "allow", cmd


def test_redirect_does_not_hide_a_bad_branch(tmp_path):
    kind, reason, subject = _decide_at(tmp_path, "git push origin animal-town 2>&1")
    assert (kind, reason, subject) == ("deny", "ref-not-allowed", "animal-town")


def test_redirect_only_push_resolves_current_branch(tmp_path):
    parsed = push_guard.parse_push("git push origin 2>&1")
    assert parsed.remote == "origin" and parsed.refspecs == []
    assert _decide_at(tmp_path, "git push origin 2>&1", branch="develop")[0] == "allow"
    assert _decide_at(tmp_path, "git push origin 2>&1", branch="animal-town")[0] == "deny"


# ------------------------------------------- ~ and $HOME (SIMP-L3-063)

@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    return home


@pytest.mark.parametrize("target,rest", [("~", ()), ("~/x/y", ("x", "y")), ("$HOME", ()),
                                         ("$HOME/x", ("x",)), ("${HOME}/x", ("x",))])
def test_cd_home_forms_resolve_to_the_real_home(fake_home, tmp_path, target, rest):
    pairs = push_guard.effective_dirs(push_guard.split_segments(f"cd {target} && git push"), str(tmp_path))
    assert pairs[1][1] == str(fake_home) + "".join("/" + part for part in rest)


def test_home_lookalikes_are_left_alone(fake_home, tmp_path):
    for target in ("~other/x", "$HOMEDIR/x", "a~b"):
        pairs = push_guard.effective_dirs(push_guard.split_segments(f"cd {target} && git push"), str(tmp_path))
        assert pairs[1][1].startswith(str(tmp_path)) and not pairs[1][1].startswith(str(fake_home)), target


@pytest.mark.parametrize("cmd", ["git -C ~/brainroot push origin animal-town",
                                 "git -C $HOME/brainroot push origin animal-town",
                                 "git -C ${HOME}/brainroot push origin animal-town",
                                 "cd ~/brainroot && git push origin animal-town",
                                 "cd $HOME/brainroot && git push origin animal-town"])
def test_brain_reached_through_home_is_guarded(guard_env, fake_home, monkeypatch, cmd):
    """Before SIMP-L3-063 these resolved to <cwd>/~/brainroot and were skipped."""
    brain = fake_home / "brainroot"
    brain.mkdir()
    monkeypatch.setattr(push_guard, "_REPO_ROOT", brain)
    rc, out = guard_env.run(cmd, cwd=guard_env.tmp)
    assert _is_deny(out), cmd
    assert ("fired", "ref-not-allowed") in _events(guard_env.tmp)


def test_git_c_home_alone_is_the_home(fake_home, tmp_path):
    parsed = push_guard.parse_push("git -C ~ push origin animal-town")
    kind, reason, _ = push_guard.decide(parsed, str(tmp_path), fake_home, lambda d: "animal-town")
    assert (kind, reason) == ("deny", "ref-not-allowed")


# ------------------------------------- registered project repos (SIMP-D2-191)

ALLOWED_LINE = "- Pushing: allowed after the user says yes"


def _register(env, line=ALLOWED_LINE, name="widget", path=None, ref_file="CLAUDE.md.ref"):
    """Register a project in the fake projects.yaml; its ref file holds `line`
    (None: a ref file without one; ref_file None: no ref file at all)."""
    path = path or env.project
    path.mkdir(parents=True, exist_ok=True)
    if ref_file:
        body = "## Git\n- Working branch: main\n" + (f"{line}\n" if line is not None else "")
        (path / ref_file).write_text(body, encoding="utf-8")
    env.projects.append({"name": name, "path": str(path), "ref_file": ref_file})
    return path


def _reason_of(out):
    return out["hookSpecificOutput"]["permissionDecisionReason"]


def test_project_allowed_line_allows_a_plain_push(guard_env):
    _register(guard_env)
    for cmd in ("git push origin main", "git push", "git push origin feature/x", "git push --tags origin"):
        rc, out = guard_env.run(cmd, cwd=guard_env.project)
        assert rc == 0 and out is None, cmd
    assert ("skipped", "project-push-allowed:widget") in _events(guard_env.tmp)


def test_project_allowed_line_is_read_case_insensitively_before_the_bracket(guard_env):
    _register(guard_env, line="-   pushing:   ALLOWED after the user  says yes (origin is ours)  ")
    rc, out = guard_env.run("git push origin main", cwd=guard_env.project)
    assert out is None


@pytest.mark.parametrize("line,reason,said", [
    (None, "project-push-users:widget", "its ref file has no `- Pushing:` line"),
    ("- Pushing: the user's", "project-push-users:widget", "its ref file's Pushing line says the user's"),
    ("- Pushing is the user's.", "project-push-users:widget", "no `- Pushing:` line"),   # the old free form
    ("- Pushing: allowed", "project-push-users:widget", "says allowed"),                  # not the fixed form
    ("- Pushing: never (no remote)", "project-push-never:widget", "says never (no remote)"),
])
def test_project_push_denied_unless_the_line_allows_it(guard_env, line, reason, said):
    _register(guard_env, line=line)
    rc, out = guard_env.run("git push origin main", cwd=guard_env.project)
    assert rc == 0 and _is_deny(out)
    text = _reason_of(out)
    assert "widget" in text and said in text
    assert ("fired", reason) in _events(guard_env.tmp)
    if reason.startswith("project-push-users"):
        assert f"ask the user to push: git -C {guard_env.project.resolve().as_posix()} push origin main" in text
    assert "[push-guard: denied — " in out["systemMessage"]


def test_project_without_a_ref_file_is_the_users(guard_env):
    _register(guard_env, ref_file=None)
    rc, out = guard_env.run("git push", cwd=guard_env.project)
    assert _is_deny(out)
    assert "push origin animal-town" in _reason_of(out)   # the current branch names the way out
    assert ("fired", "project-push-users:widget") in _events(guard_env.tmp)


@pytest.mark.parametrize("cmd", ["git push -f origin main", "git push --force origin main",
                                 "git push --force-with-lease origin main",
                                 "git push --force-with-lease=main origin main",
                                 "git push --force-if-includes origin main",
                                 "git push origin +main", "git push origin +HEAD:main",
                                 "git push --mirror origin"])
def test_project_force_push_denied_even_when_allowed(guard_env, cmd):
    _register(guard_env)
    rc, out = guard_env.run(cmd, cwd=guard_env.project)
    assert _is_deny(out), cmd
    assert "force-push of widget is never an agent's" in _reason_of(out)
    assert ("fired", "project-force:widget") in _events(guard_env.tmp)


@pytest.mark.parametrize("cmd", ["git push --delete origin topic", "git push -d origin topic",
                                 "git push origin :topic", "git push origin :refs/tags/v1",
                                 "git push --prune origin main"])
def test_project_delete_denied_even_when_allowed(guard_env, cmd):
    _register(guard_env)
    rc, out = guard_env.run(cmd, cwd=guard_env.project)
    assert _is_deny(out), cmd
    assert "deleting a branch or tag of widget is never an agent's" in _reason_of(out)
    assert ("fired", "project-delete:widget") in _events(guard_env.tmp)


@pytest.mark.parametrize("cmd,remote", [("git push upstream main", "upstream"),
                                        ("git push git@github.com:someone/widget.git main",
                                         "git@github.com:someone/widget.git"),
                                        ("git push https://example.com/widget.git main",
                                         "https://example.com/widget.git"),
                                        ("git push ../elsewhere.git main", "../elsewhere.git")])
def test_project_push_to_a_remote_other_than_origin_denied_even_when_allowed(guard_env, cmd, remote):
    _register(guard_env)
    rc, out = guard_env.run(cmd, cwd=guard_env.project)
    assert _is_deny(out), cmd
    assert "an agent pushes a project only to its own origin" in _reason_of(out)
    assert f"'{remote}'" in _reason_of(out)
    assert ("fired", "project-remote:widget") in _events(guard_env.tmp)


def test_project_push_all_denied_even_when_allowed(guard_env):
    _register(guard_env)
    rc, out = guard_env.run("git push --all origin", cwd=guard_env.project)
    assert _is_deny(out)
    assert "never --all" in _reason_of(out)
    assert "push the branch: git -C " in _reason_of(out)
    assert ("fired", "project-all:widget") in _events(guard_env.tmp)
    rc, out = guard_env.run("git push --tags origin", cwd=guard_env.project)   # --tags alone stays allowed
    assert out is None


def test_project_unknown_flag_denies(guard_env):
    _register(guard_env)
    rc, out = guard_env.run("git push --weird-flag value origin main", cwd=guard_env.project)
    assert _is_deny(out)
    assert ("fired", "project-parse-ambiguity:widget") in _events(guard_env.tmp)


def test_project_reached_by_cd_and_git_c_from_the_brain(guard_env):
    _register(guard_env, line=None)
    sub = guard_env.project / "src"
    sub.mkdir()
    for cmd in (f'cd "{guard_env.project}" && git push origin main',
                f'git -C "{guard_env.project}" push origin main',
                f'git -C "{sub}" push origin main'):
        rc, out = guard_env.run(cmd)                     # cwd: the brain
        assert _is_deny(out), cmd
        assert "pushing widget is the user's" in _reason_of(out)


def test_project_reached_through_home(guard_env, fake_home):
    _register(guard_env, line=None, path=fake_home / "projects" / "widget")
    for cmd in ("git -C ~/projects/widget push origin main",
                "git -C $HOME/projects/widget push origin main",
                "cd ~/projects/widget && git push origin main",
                "cd $HOME/projects/widget && git push -f origin main"):
        rc, out = guard_env.run(cmd, cwd=guard_env.tmp)
        assert _is_deny(out), cmd
    assert ("fired", "project-force:widget") in _events(guard_env.tmp)


def test_project_path_written_with_tilde_in_projects_yaml(guard_env, fake_home):
    path = fake_home / "projects" / "widget"
    _register(guard_env, line=None, path=path)
    guard_env.projects[-1]["path"] = "~/projects/widget"
    rc, out = guard_env.run("git push origin main", cwd=path)
    assert _is_deny(out)


def test_unregistered_folder_is_still_skipped(guard_env):
    _register(guard_env)
    other = guard_env.tmp / "elsewhere"
    other.mkdir()
    rc, out = guard_env.run("git push -f origin main", cwd=other)
    assert out is None
    assert ("skipped", "outside-brain") in _events(guard_env.tmp)


def test_brain_entry_never_gets_the_project_rules(guard_env):
    """projects.yaml may register the brain itself; its rules stay the brain's."""
    _register(guard_env, name="simplex_mind", path=guard_env.brain)
    _register(guard_env, name="brain-again", path=guard_env.brain)
    rc, out = guard_env.run("git push origin animal-town")
    assert _is_deny(out)
    assert ("fired", "ref-not-allowed") in _events(guard_env.tmp)
    rc, out = guard_env.run("git push origin develop")
    assert out is None


def test_nested_projects_take_the_deepest(guard_env):
    _register(guard_env, line=None, name="outer", path=guard_env.tmp / "outer")
    inner = _register(guard_env, name="inner", path=guard_env.tmp / "outer" / "inner")
    rc, out = guard_env.run("git push origin main", cwd=inner)
    assert out is None
    assert ("skipped", "project-push-allowed:inner") in _events(guard_env.tmp)


@pytest.mark.parametrize("written,windows,expected", [
    ("/h/projects/x", True, "h:/projects/x"), ("/cygdrive/h/projects/x", True, "h:/projects/x"),
    ("/H", True, "H:/"), ("/proj", True, "/proj"), ("/hh/x", True, "/hh/x"), ("h/x", True, "h/x"),
    ("/h/projects/x", False, "/h/projects/x"), ("/cygdrive/h/x", False, "/cygdrive/h/x"),
])
def test_git_bash_drive_paths_are_drive_paths_on_windows_only(monkeypatch, written, windows, expected):
    monkeypatch.setattr(push_guard, "_WINDOWS", windows)
    assert push_guard._shell_path(written) == expected


def _git_bash_forms(path):
    """`/c/Users/…` and `/cygdrive/c/Users/…` for a Windows path."""
    p = path.resolve()
    rest = p.as_posix()[len(p.drive) + 1:]
    return f"/{p.drive[0].lower()}/{rest}", f"/cygdrive/{p.drive[0].lower()}/{rest}"


@pytest.mark.skipif(sys.platform != "win32", reason="Git Bash drive paths exist on Windows only")
def test_project_reached_through_a_git_bash_drive_path(guard_env):
    """Review of SIMP-D2-191: `cd /h/projects/X && git push -f` resolved to H:/h/projects/X and was skipped."""
    _register(guard_env)
    for form in _git_bash_forms(guard_env.project):
        for cmd, reason in ((f"cd {form} && git push -f origin main", "project-force:widget"),
                            (f"git -C {form} push --delete origin topic", "project-delete:widget"),
                            (f"git -C {form} push upstream main", "project-remote:widget")):
            rc, out = guard_env.run(cmd, cwd=guard_env.tmp)
            assert _is_deny(out), cmd
            assert ("fired", reason) in _events(guard_env.tmp)
        # The allowed push is read as the project's, not skipped as outside the brain (both return None).
        allowed = ("skipped", "project-push-allowed:widget")
        before = _events(guard_env.tmp).count(allowed)
        rc, out = guard_env.run(f"git -C {form} push origin main", cwd=guard_env.tmp)
        assert out is None
        assert _events(guard_env.tmp).count(allowed) == before + 1, form


@pytest.mark.skipif(sys.platform != "win32", reason="Git Bash drive paths exist on Windows only")
def test_brain_reached_through_a_git_bash_drive_path(guard_env):
    for form in _git_bash_forms(guard_env.brain):
        for cmd in (f"cd {form} && git push origin animal-town", f"git -C {form} push origin animal-town"):
            rc, out = guard_env.run(cmd, cwd=guard_env.tmp)
            assert _is_deny(out), cmd


def test_repo_flag_is_the_remote():
    assert push_guard.parse_push("git push --repo upstream").remote == "upstream"
    assert push_guard.parse_push("git push --repo=upstream").remote == "upstream"
    assert push_guard.parse_push("git push --repo=origin").remote is None
    parsed = push_guard.parse_push("git push --repo=upstream origin develop")   # never a way round
    assert parsed.remote == "upstream" and parsed.refspecs == ["develop"]


def test_brain_push_with_a_repo_flag_other_than_origin_denied(guard_env):
    """Before the review of SIMP-D2-191 `--repo=upstream` was skipped as an option and the push allowed."""
    guard_env.branch["value"] = "develop"
    for cmd in ("git push --repo=upstream", "git push --repo upstream", "git push --repo=upstream origin develop"):
        rc, out = guard_env.run(cmd)
        assert _is_deny(out), cmd
    assert ("fired", "remote-not-origin") in _events(guard_env.tmp)
    rc, out = guard_env.run("git push --repo=origin")
    assert out is None


def test_project_push_with_a_repo_flag_other_than_origin_denied(guard_env):
    _register(guard_env)
    for cmd in ("git push --repo=upstream", "git push --repo upstream"):
        rc, out = guard_env.run(cmd, cwd=guard_env.project)
        assert _is_deny(out), cmd
        assert "'upstream'" in _reason_of(out)
    assert ("fired", "project-remote:widget") in _events(guard_env.tmp)
    rc, out = guard_env.run("git push --repo=origin", cwd=guard_env.project)
    assert out is None


def test_pushing_rule_values(tmp_path):
    def rule(text):
        (tmp_path / "r.md").write_text(text, encoding="utf-8")
        return push_guard.pushing_rule({"path": str(tmp_path), "ref_file": "r.md"})
    assert rule("- Pushing: allowed after the user says yes\n") == (
        push_guard.PUSHING_ALLOWED, "allowed after the user says yes")
    assert rule("- Pushing: Never (origin is not ours)\n") == (push_guard.PUSHING_NEVER, "Never (origin is not ours)")
    assert rule("- Pushing: the user’s\n")[0] == push_guard.PUSHING_USERS
    assert rule("nothing here\n") == (push_guard.PUSHING_USERS, None)
    assert push_guard.pushing_rule({"path": str(tmp_path), "ref_file": "missing.md"}) == (
        push_guard.PUSHING_USERS, None)
    assert push_guard.pushing_rule({"path": str(tmp_path), "ref_file": None}) == (push_guard.PUSHING_USERS, None)
