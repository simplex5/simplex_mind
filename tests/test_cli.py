"""simplex CLI dispatcher contract (SIMP-D2-023): every mapped subcommand
reaches its module, --help exits 0, unknown commands exit 2; project use
writes the local active_project setting and never runs git checkout
(SIMP-D1-121)."""
import json
import os
import shlex
import subprocess
import sys
import types
from pathlib import Path

import pytest

import project_resolver
from project_relay import changeover
from simplex_cli import cli

_REAL_REFUSAL = changeover.refusal


def test_no_args_prints_usage(capsys):
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert "simplex ticket create" in out
    assert "simplex project use" in out


def test_every_mapped_subcommand_help_exits_0():
    for words, (module, _injected) in cli.COMMANDS.items():
        if module == "memory.session_digest":
            continue  # digest has no argparse — --help would run a real digest
        rc = cli.main(list(words) + ["--help"])
        assert rc == 0, f"--help failed for: {' '.join(words)}"


def test_unknown_command_exits_2(capsys):
    assert cli.main(["frobnicate"]) == 2
    assert "unknown command" in capsys.readouterr().err


def test_unknown_project_subcommand_exits_2(capsys):
    assert cli.main(["project", "destroy"]) == 2


def test_argv_restored_after_dispatch():
    before = list(sys.argv)
    cli.main(["status", "--help"])
    assert sys.argv == before


def test_injected_args_reach_module(monkeypatch):
    seen = {}
    fake = types.ModuleType("conversation.conversation_read")

    def fake_main():
        seen["argv"] = sys.argv[1:]
        return 0
    fake.main = fake_main
    monkeypatch.setitem(sys.modules, "conversation.conversation_read", fake)
    rc = cli.main(["history", "search", "--query", "x"])
    assert rc == 0
    assert seen["argv"] == ["--action", "search", "--query", "x"]


def test_memory_miss_and_explain_eval_reach_their_modules(monkeypatch):
    """SIMP-L3-030: `simplex memory miss` -> recall_miss; `simplex memory explain
    --eval` -> memory_recall with --explain injected before --eval."""
    assert cli.COMMANDS[("memory", "miss")] == ("memory.recall_miss", [])
    seen = {}
    for name in ("memory.recall_miss", "memory.memory_recall"):
        fake = types.ModuleType(name)

        def fake_main(name=name):
            seen[name] = sys.argv[1:]
            return 0
        fake.main = fake_main
        monkeypatch.setitem(sys.modules, name, fake)
    assert cli.main(["memory", "miss", "163", "--prompt-id", "4"]) == 0
    assert cli.main(["memory", "explain", "--eval"]) == 0
    assert seen == {"memory.recall_miss": ["163", "--prompt-id", "4"],
                    "memory.memory_recall": ["--explain", "--eval"]}


def test_memory_tree_reaches_its_module(monkeypatch):
    """SIMP-L3-031: `simplex memory tree <sub>` -> memory_tree_cli, the
    subcommand passed through as the first argument."""
    assert cli.COMMANDS[("memory", "tree")] == ("memory.memory_tree_cli", [])
    seen = {}
    fake = types.ModuleType("memory.memory_tree_cli")

    def fake_main():
        seen["argv"] = sys.argv[1:]
        return 0
    fake.main = fake_main
    monkeypatch.setitem(sys.modules, "memory.memory_tree_cli", fake)
    assert cli.main(["memory", "tree", "show", "global", "--members"]) == 0
    assert seen["argv"] == ["show", "global", "--members"]


def test_memory_audit_and_set_importance_reach_their_modules(monkeypatch):
    """SIMP-D2-285: `simplex memory audit <sub>` -> memory_audit;
    `simplex memory set-importance` -> memory_set_importance."""
    assert cli.COMMANDS[("memory", "audit")] == ("memory.memory_audit", [])
    assert cli.COMMANDS[("memory", "set-importance")] == ("memory.memory_set_importance", [])
    seen = {}
    for name in ("memory.memory_audit", "memory.memory_set_importance"):
        fake = types.ModuleType(name)

        def fake_main(name=name):
            seen[name] = sys.argv[1:]
            return 0
        fake.main = fake_main
        monkeypatch.setitem(sys.modules, name, fake)
    assert cli.main(["memory", "audit", "next", "5", "--sort", "oldest"]) == 0
    assert cli.main(["memory", "set-importance", "SIMP-M-T9-001", "8", "--reason", "core rule"]) == 0
    assert seen == {
        "memory.memory_audit": ["next", "5", "--sort", "oldest"],
        "memory.memory_set_importance": ["SIMP-M-T9-001", "8", "--reason", "core rule"],
    }


def test_checklist_marks_reaches_its_module(monkeypatch):
    """SIMP-D1-110: `simplex checklist marks <results.json>` -> checklist_marks,
    the arguments passed through unchanged."""
    assert cli.COMMANDS[("checklist", "marks")] == ("checklist_marks", [])
    seen = {}
    fake = types.ModuleType("checklist_marks")

    def fake_main():
        seen["argv"] = sys.argv[1:]
        return 0
    fake.main = fake_main
    monkeypatch.setitem(sys.modules, "checklist_marks", fake)
    assert cli.main(["checklist", "marks", "results.json", "--dry-run"]) == 0
    assert seen["argv"] == ["results.json", "--dry-run"]


@pytest.fixture
def no_checkout(monkeypatch):
    """Fail the test on any git checkout; every other subprocess runs as usual."""
    real_run = subprocess.run

    def guarded(cmd, *a, **kw):
        if isinstance(cmd, (list, tuple)) and "checkout" in cmd:
            pytest.fail(f"project use ran {cmd}")
        return real_run(cmd, *a, **kw)
    monkeypatch.setattr(subprocess, "run", guarded)


@pytest.fixture(autouse=True)
def _changeover_goes_on(monkeypatch):
    """The changeover check reads the brain repo's branches; these tests are about
    the command, so it goes on unless a test puts the real one back."""
    monkeypatch.setattr(changeover, "refusal", lambda project, repo=None: None)


def _config():
    return project_resolver._CONFIG_JSON


NO_MANIFEST = "OK alpha has no manifest (simplex.yaml): nothing to generate\n"
# SIMP-D2-211: what a successful run says about open tabs, outside and inside a session
OUTSIDE = ("OK new sessions start on alpha; open sessions keep their project - to switch one, run this inside "
           "it (! simplex project use alpha), then /clear\n")
INSIDE = ("OK this session's tab: alpha after /clear; other open sessions keep their project; new sessions "
          "start on alpha\n")
NO_PROJECT = "new sessions start with no project (branch mode: the brain's branch picks the project)"
OUTSIDE_CLEAR = (f"OK {NO_PROJECT}; open sessions keep their project - to switch one, run this inside it "
                 "(! simplex project use --clear), then /clear\n")
INSIDE_CLEAR = f"OK this session's tab: no project after /clear; other open sessions keep their project; {NO_PROJECT}\n"


def test_project_use_writes_the_setting_and_never_checks_out(fake_projects, on_branch, no_checkout, capsys):
    on_branch("develop")
    _config().parent.mkdir(parents=True)
    _config().write_text(json.dumps({"onboarding_complete": True}), encoding="utf-8")
    assert cli.main(["project", "use", "alpha"]) == 0
    out = capsys.readouterr().out
    assert out == OUTSIDE + NO_MANIFEST
    assert json.loads(_config().read_text(encoding="utf-8")) == {
        "onboarding_complete": True, "active_project": "alpha"}


def test_project_use_same_name_says_already(fake_projects, on_branch, no_checkout, capsys):
    on_branch("develop")
    project_resolver.set_active_setting("alpha")
    before = _config().read_bytes()
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == "OK active_project already alpha\n" + OUTSIDE + NO_MANIFEST
    assert _config().read_bytes() == before


def test_project_use_off_develop_warns_and_still_writes(fake_projects, on_branch, no_checkout, capsys):
    on_branch("alpha-branch")
    assert cli.main(["project", "use", "alpha"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0] + "\n" == OUTSIDE
    assert ("WARN the brain is on branch alpha-branch; the setting overrides that branch's project. "
            "The project layer expects develop: git checkout develop") in out
    assert project_resolver.get_active_setting() == "alpha"


def test_project_use_on_develop_prints_no_warn(fake_projects, on_branch, no_checkout, capsys):
    on_branch("develop")
    assert cli.main(["project", "use", "alpha"]) == 0
    assert "WARN" not in capsys.readouterr().out


def test_project_use_clear_removes_the_setting_and_keeps_other_keys(fake_projects, no_checkout, capsys):
    _config().parent.mkdir(parents=True)
    _config().write_text(json.dumps({"onboarding_complete": True, "active_project": "alpha"}),
                         encoding="utf-8")
    assert cli.main(["project", "use", "--clear"]) == 0
    assert capsys.readouterr().out == OUTSIDE_CLEAR
    assert json.loads(_config().read_text(encoding="utf-8")) == {"onboarding_complete": True}


def test_project_use_clear_with_no_setting(fake_projects, no_checkout, capsys):
    assert cli.main(["project", "use", "--clear"]) == 0
    assert capsys.readouterr().out == "OK no active_project set — already branch mode\n" + OUTSIDE_CLEAR
    assert not _config().exists()   # a missing config.json is not created
    _config().parent.mkdir(parents=True)
    # compact JSON, which a rewrite would reformat to indent=2 (F7)
    _config().write_text(json.dumps({"onboarding_complete": True, "private_names": ["x"]}), encoding="utf-8")
    before = _config().read_bytes()
    os.utime(_config(), (1_600_000_000, 1_600_000_000))
    assert cli.main(["project", "use", "--clear"]) == 0
    assert capsys.readouterr().out == "OK no active_project set — already branch mode\n" + OUTSIDE_CLEAR
    assert _config().read_bytes() == before
    assert _config().stat().st_mtime == 1_600_000_000


@pytest.mark.parametrize("args", [[], ["alpha", "--clear"], ["--clear", "alpha"], ["alpha", "beta"]])
def test_project_use_usage_errors_exit_2(fake_projects, no_checkout, capsys, args):
    assert cli.main(["project", "use", *args]) == 2
    assert capsys.readouterr().err == "usage: simplex project use <name> | --clear\n"
    assert not _config().exists()


def _seed_config():
    _config().parent.mkdir(parents=True)
    _config().write_text(json.dumps({"onboarding_complete": True}), encoding="utf-8")
    return _config().read_bytes()


def test_project_use_refuses_the_implicit_brain(fake_projects, no_checkout, capsys):
    before = _seed_config()
    assert cli.main(["project", "use", "simplex_mind"]) == 1
    assert capsys.readouterr().err == ("ERROR simplex_mind is the brain, not a project — use "
                                       "simplex project use --clear for no project\n")
    assert _config().read_bytes() == before


def test_project_use_refuses_a_registered_non_slug(fake_projects, no_checkout, capsys):
    with open(fake_projects["yaml"], "a", encoding="utf-8") as f:
        f.write("  bad+name:\n    path: /nowhere\n    branch: bad-branch\n")
    project_resolver._projects_cache = None
    assert project_resolver.get_project("bad+name")   # registered, so not "unknown"
    before = _seed_config()
    assert cli.main(["project", "use", "bad+name"]) == 1
    assert capsys.readouterr().err == ("ERROR project name 'bad+name' must be a slug (letters, digits, "
                                       ". _ -) to be exported as SIMPLEX_PROJECT\n")
    assert _config().read_bytes() == before


def test_project_use_unknown_leaves_config_untouched(fake_projects, no_checkout, capsys):
    before = _seed_config()
    assert cli.main(["project", "use", "nope"]) == 1
    assert capsys.readouterr().err == "ERROR unknown project 'nope' — not registered in projects.yaml\n"
    assert _config().read_bytes() == before


@pytest.mark.parametrize("args", [["alpha"], ["--clear"]])
def test_project_use_unparseable_config_is_refused_byte_identical(fake_projects, on_branch, no_checkout,
                                                                  capsys, args):
    on_branch("develop")
    _config().parent.mkdir(parents=True)
    _config().write_bytes(b'{"onboarding_complete": true,, \n')
    before = _config().read_bytes()
    assert cli.main(["project", "use", *args]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("ERROR database/config.json cannot be read (")
    assert captured.err.endswith("); the setting was not written\n")
    assert captured.out == ""
    assert _config().read_bytes() == before


# ── SIMP-D2-179: project use runs the changeover check and the generator ─────

ROLE = "---\nname: builder\ndescription: Builds things.\n---\nBuild it.\n"


def _manifest(fake_projects, text="version: 1\nroles: [roles/builder.md]\n"):
    proj = fake_projects["proj_dir"]
    (proj / "roles").mkdir(exist_ok=True)
    (proj / "roles" / "builder.md").write_text(ROLE, encoding="utf-8")
    (proj / "simplex.yaml").write_text(text, encoding="utf-8")


def _agent():
    from project_relay import generator
    return generator.BRAIN_ROOT / ".claude" / "agents" / "alpha--builder.md"


def _record():
    from project_relay import generated
    return generated.GENERATED_JSON


def _brain_with_branch(tmp_path):
    """A temp brain repo on develop whose alpha-branch carries an agent file."""
    repo = tmp_path / "changeover-brain"
    repo.mkdir()

    def git(*args):
        subprocess.run(["git", "-C", str(repo), "-c", "core.fsmonitor=false", *args], check=True,
                       capture_output=True)
    git("init", "-q", "-b", "develop")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (repo / "README").write_text("x\n", encoding="utf-8")
    git("add", "README")
    git("commit", "-q", "-m", "base")
    git("branch", "alpha-branch")
    git("symbolic-ref", "HEAD", "refs/heads/alpha-branch")
    (repo / ".claude" / "agents").mkdir(parents=True)
    (repo / ".claude" / "agents" / "old.md").write_text("old\n", encoding="utf-8")
    git("add", ".claude/agents/old.md")
    git("commit", "-q", "-m", "agent")
    git("symbolic-ref", "HEAD", "refs/heads/develop")
    return repo


def test_project_use_refused_by_the_changeover_changes_nothing(fake_projects, on_branch, no_checkout,
                                                              capsys, monkeypatch, tmp_path):
    from project_relay import changeover, generator
    monkeypatch.setattr(changeover, "refusal", _REAL_REFUSAL)     # the real check, against a temp brain repo
    monkeypatch.setattr(changeover, "BRAIN_ROOT", _brain_with_branch(tmp_path))
    on_branch("develop")
    before = _seed_config()
    assert cli.main(["project", "use", "alpha"]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("ERROR project alpha cannot be switched on yet: its brain branch alpha-branch "
                                   "carries more than its systems.md section - agents: .claude/agents/old.md. ")
    assert captured.out == ""
    assert _config().read_bytes() == before
    assert not _record().exists() and not generator.BRAIN_ROOT.exists()


def test_project_use_with_a_manifest_error_changes_nothing(fake_projects, on_branch, no_checkout, capsys):
    from project_relay import generator
    on_branch("develop")
    _manifest(fake_projects, "version: 1\nroles: [roles/builder.md]\nbogus: 1\n")
    before = _seed_config()
    assert cli.main(["project", "use", "alpha"]) == 1
    captured = capsys.readouterr()
    assert captured.err == "ERROR manifest of alpha: unknown key bogus; nothing was changed\n"
    assert captured.out == ""
    assert _config().read_bytes() == before
    assert not _record().exists() and not generator.BRAIN_ROOT.exists()


def test_project_use_generates_then_writes_the_setting(fake_projects, on_branch, no_checkout, capsys):
    on_branch("develop")
    _manifest(fake_projects)
    _seed_config()
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == (
        OUTSIDE + "OK generated for alpha: 1 agent(s), 0 skill(s), 0 MCP server(s), 0 plugin(s)\n")
    assert project_resolver.get_active_setting() == "alpha"
    assert "name: alpha--builder" in _agent().read_text(encoding="utf-8")
    assert json.loads(_record().read_text(encoding="utf-8"))["generated"]["alpha"]["project"] == "alpha"


def test_project_use_of_the_active_project_regenerates(fake_projects, on_branch, no_checkout, capsys):
    on_branch("develop")
    _manifest(fake_projects)
    assert cli.main(["project", "use", "alpha"]) == 0
    _agent().write_text("edited by hand\n", encoding="utf-8")
    config = _config().read_bytes()
    capsys.readouterr()
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == ("OK active_project already alpha; generated files refreshed: "
                                       "1 agent(s), 0 skill(s), 0 MCP server(s), 0 plugin(s) — start a new "
                                       "session (/clear or a fresh session) for them to take effect\n" + OUTSIDE)
    assert "name: alpha--builder" in _agent().read_text(encoding="utf-8")
    assert _config().read_bytes() == config


def test_project_use_after_the_manifest_is_gone_says_its_files_were_removed(fake_projects, on_branch,
                                                                             no_checkout, capsys):
    """F12: the active project again, its manifest deleted: use() removes what it
    generated earlier, and the user is told to start a new session."""
    on_branch("develop")
    _manifest(fake_projects)
    assert cli.main(["project", "use", "alpha"]) == 0
    assert _agent().is_file()
    (fake_projects["proj_dir"] / "simplex.yaml").unlink()
    capsys.readouterr()
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == (
        "OK active_project already alpha\n" + OUTSIDE +
        "OK removed the generated files of alpha — start a new session (/clear or a fresh session)\n" + NO_MANIFEST)
    assert not _agent().exists()
    assert cli.main(["project", "use", "alpha"]) == 0          # nothing left to remove: no such line
    assert capsys.readouterr().out == "OK active_project already alpha\n" + OUTSIDE + NO_MANIFEST


@pytest.mark.parametrize("already", [False, True])
def test_project_use_with_an_unreadable_record_afterwards_never_says_no_manifest(
        fake_projects, on_branch, no_checkout, capsys, monkeypatch, already):
    """The manifest decides "has no manifest", not the record read back after use()."""
    from project_relay import generator
    on_branch("develop")
    _manifest(fake_projects)
    if already:
        project_resolver.set_active_setting("alpha")

    def unreadable():
        raise generator.GeneratorError("database/generated.json is damaged (unreadable: OSError); …")
    real_use = generator.use

    def use_then_break(*a, **kw):
        out = real_use(*a, **kw)
        monkeypatch.setattr(generator, "read_record", unreadable)
        return out
    monkeypatch.setattr(generator, "use", use_then_break)
    assert cli.main(["project", "use", "alpha"]) == 0
    out = capsys.readouterr().out
    assert "has no manifest" not in out
    assert out.startswith("WARN the generation record cannot be read back (database/generated.json is damaged "
                          "(unreadable: OSError); …); the counts are unavailable\n")
    if already:
        assert out.endswith("OK active_project already alpha; generated files refreshed — start a new session "
                            "(/clear or a fresh session) for them to take effect\n" + OUTSIDE)
    else:
        assert out.endswith(OUTSIDE + "OK generated for alpha\n")
    assert _agent().is_file()


CLEARED = OUTSIDE_CLEAR
NOTE = ("NOTE generated files remain for alpha for the sessions still using them; leave them. Only right before a "
        "git checkout of a brain branch, and on the user's word: simplex project clean --all\n")


def test_project_use_clear_clears_only_the_setting_and_notes_what_remains(fake_projects, on_branch, no_checkout,
                                                                         capsys):
    """C12a ruling R1: --clear leaves every generated file for the sessions using them."""
    on_branch("develop")
    _manifest(fake_projects)
    _seed_config()
    assert cli.main(["project", "use", "alpha"]) == 0
    record = _record().read_bytes()
    capsys.readouterr()
    assert cli.main(["project", "use", "--clear"]) == 0
    assert capsys.readouterr().out == CLEARED + NOTE
    assert _agent().is_file() and _record().read_bytes() == record
    assert json.loads(_config().read_text(encoding="utf-8")) == {"onboarding_complete": True}
    assert cli.main(["project", "use", "--clear"]) == 0          # no setting, files still there
    assert capsys.readouterr().out == "OK no active_project set — already branch mode\n" + OUTSIDE_CLEAR + NOTE
    assert cli.main(["project", "clean", "--all"]) == 0
    assert capsys.readouterr().out == "OK removed the generated files of alpha\n"
    assert not _agent().exists()
    assert cli.main(["project", "use", "--clear"]) == 0          # nothing remains: no NOTE
    assert capsys.readouterr().out == "OK no active_project set — already branch mode\n" + OUTSIDE_CLEAR


def test_project_use_clear_names_no_project_that_generated_nothing(fake_projects, on_branch, no_checkout, capsys):
    on_branch("develop")
    _manifest(fake_projects, "version: 1\n")                     # a manifest that declares nothing
    _seed_config()
    assert cli.main(["project", "use", "alpha"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "use", "--clear"]) == 0
    assert capsys.readouterr().out == CLEARED


def test_project_clean_name_and_all(fake_projects, on_branch, no_checkout, capsys):
    on_branch("develop")
    _manifest(fake_projects)
    assert cli.main(["project", "clean", "--all"]) == 0
    assert capsys.readouterr().out == "OK nothing generated\n"
    assert cli.main(["project", "clean", "alpha"]) == 0
    assert capsys.readouterr().out == "OK alpha has nothing generated\n"
    assert cli.main(["project", "use", "alpha"]) == 0
    setting = _config().read_bytes()
    capsys.readouterr()
    assert cli.main(["project", "clean", "nope"]) == 0
    assert capsys.readouterr().out == "OK nope has nothing generated\n"
    assert _agent().is_file()
    assert cli.main(["project", "clean", "alpha"]) == 0
    assert capsys.readouterr().out == "OK removed the generated files of alpha\n"
    assert not _agent().exists()
    assert _config().read_bytes() == setting                     # clean never touches the setting


def test_project_clean_confirmed_prints_the_24_hour_warn_first(fake_projects, on_branch, no_checkout, capsys):
    from memory import hook_state
    on_branch("develop")
    _manifest(fake_projects)
    assert cli.main(["project", "use", "alpha"]) == 0
    started = hook_state.stamp_session_start("s1", project="alpha")
    capsys.readouterr()
    assert cli.main(["project", "clean", "--all", "--user-confirmed", "-yes, clean it"]) == 0
    assert capsys.readouterr().out == (
        f"WARN a session of alpha was active in the last 24 hours (last seen {started} UTC); it loses alpha's "
        "agents and skills until simplex project use alpha runs again\n"
        'OK removed the generated files of alpha (user confirmed: "-yes, clean it")\n')
    assert not _agent().exists()


def test_project_clean_with_no_recent_session_needs_no_flag(fake_projects, on_branch, no_checkout, capsys):
    on_branch("develop")
    _manifest(fake_projects)
    assert cli.main(["project", "use", "alpha"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "clean", "--user-confirmed", "ok", "alpha"]) == 0     # the flag: only the suffix
    assert capsys.readouterr().out == 'OK removed the generated files of alpha (user confirmed: "ok")\n'
    assert cli.main(["project", "clean", "--all", "--user-confirmed", "ok"]) == 0
    assert capsys.readouterr().out == "OK nothing generated\n"


def test_project_clean_refuses_when_hooks_db_cannot_be_read(fake_projects, on_branch, no_checkout, capsys,
                                                            monkeypatch, tmp_path):
    from project_relay import fastcheck
    on_branch("develop")
    _manifest(fake_projects)
    assert cli.main(["project", "use", "alpha"]) == 0
    record = _record().read_bytes()
    bad = tmp_path / "bad-hooks.db"
    bad.write_bytes(b"not a database" * 100)
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(bad))
    capsys.readouterr()
    assert cli.main(["project", "clean", "alpha"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("REFUSED nothing was removed: hooks.db cannot be read (DatabaseError: ")
    assert out[0].endswith("); whether a session of alpha is running is not known")
    assert out[1:] == [
        "To leave a project, simplex project use --clear (or simplex project use <name>) is enough: generated files "
        "stay for the sessions using them",
        "Clean only right before a git checkout of a brain branch, and only on the user's word: "
        'simplex project clean alpha --user-confirmed "<the user\'s words>"']
    assert _agent().is_file() and _record().read_bytes() == record


def test_project_clean_refuses_while_a_session_of_the_project_was_active(fake_projects, on_branch, no_checkout,
                                                                          capsys):
    """SIMP-D1-259: clean removed a project's files from a tab still using it; now it refuses."""
    from memory import hook_state
    from project_relay import generator
    on_branch("develop")
    _manifest(fake_projects)
    assert cli.main(["project", "use", "alpha"]) == 0
    record, agent = _record().read_bytes(), _agent().read_bytes()
    started = hook_state.stamp_session_start("s1", project="alpha")
    capsys.readouterr()
    for args, again in ((["--all"], "--all"), (["alpha"], "alpha")):
        assert cli.main(["project", "clean", *args]) == 1
        assert capsys.readouterr().out == (
            f"REFUSED nothing was removed: a session of alpha was active in the last 24 hours (last seen {started} "
            "UTC); it would lose alpha's agents and skills\n"
            "To leave a project, simplex project use --clear (or simplex project use <name>) is enough: generated "
            "files stay for the sessions using them\n"
            "Clean only right before a git checkout of a brain branch, and only on the user's word: "
            f"simplex project clean {again} --user-confirmed \"<the user's words>\"\n")
        assert _record().read_bytes() == record and _agent().read_bytes() == agent
        assert not generator.lock_path().exists()
    stamp = hook_state.stamp_session_start("s2", project="beta")     # beta is in use but generated nothing
    assert stamp
    assert cli.main(["project", "clean", "beta"]) == 0
    assert capsys.readouterr().out == "OK beta has nothing generated\n"
    assert _record().read_bytes() == record


@pytest.mark.parametrize("args", [[], ["--all", "alpha"], ["alpha", "beta"], ["--all", "--all"], ["--bogus"],
                                  ["--all", "--user-confirmed"], ["--all", "--user-confirmed", ""],
                                  ["--all", "--user-confirmed", "  "], ["alpha", "--user-confirmed", "a",
                                                                        "--user-confirmed", "b"],
                                  ["--user-confirmed", "yes"], ["alpha", "--user-confirmed", "--all"],
                                  ["--all", "--user-confirmed", "--user-confirmed", "x"]])
def test_project_clean_usage_errors_exit_2(fake_projects, no_checkout, capsys, args):
    assert cli.main(["project", "clean", *args]) == 2
    assert capsys.readouterr().err == ("usage: simplex project clean <name> | --all "
                                       "[--user-confirmed \"<the user's words>\"]\n")


def test_project_clean_refused_by_a_held_lock_or_a_damaged_record(fake_projects, on_branch, no_checkout, capsys):
    from project_relay import generator
    on_branch("develop")
    _manifest(fake_projects)
    assert cli.main(["project", "use", "alpha"]) == 0
    capsys.readouterr()
    generator.lock_path().write_text(json.dumps({"pid": os.getpid(), "started": "2026-10-21T10:00:00+00:00"}),
                                     encoding="utf-8")
    assert cli.main(["project", "clean", "alpha"]) == 1
    err = capsys.readouterr().err
    assert err.startswith(f"ERROR another simplex project use or clean is running: {generator.lock_path()} is "
                          f"held by process {os.getpid()}, started 2026-10-21T10:00:00+00:00; ")
    assert err.endswith("; nothing was changed\n") and _agent().is_file()
    generator.lock_path().unlink()
    _record().write_text("{not json", encoding="utf-8")
    assert cli.main(["project", "clean", "--all"]) == 1
    assert capsys.readouterr().err.startswith("ERROR database/generated.json is damaged (not valid JSON); ")
    assert _agent().is_file()


def test_usage_names_project_clean_and_the_way_back(capsys):
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert ("  simplex project use --clear  clear the setting only (inside a session: this tab has no project "
            "after /clear); this is all leaving a project needs\n") in out
    assert ("  simplex project use <name>   set the project new sessions start on (database/config.json), and "
            "this tab's after /clear when run inside a session; generate its agents, skills and MCP "
            "servers\n") in out
    assert ("  simplex project clean <name> | --all [--user-confirmed \"<words>\"]   remove one project's or every "
            "project's generated files, only right before a git checkout of a brain branch and on the user's word; "
            "refused while a session of the project was active in the last 24 hours unless --user-confirmed gives "
            "the user's words\n") in out


def test_project_use_with_a_failing_setting_write_rolls_the_files_back(fake_projects, on_branch, no_checkout,
                                                                       capsys, monkeypatch):
    on_branch("develop")
    _manifest(fake_projects)
    before = _seed_config()

    def broken(name):
        raise OSError("disk full")
    monkeypatch.setattr(project_resolver, "set_active_setting", broken)
    assert cli.main(["project", "use", "alpha"]) == 1
    captured = capsys.readouterr()
    assert captured.err == "ERROR database/config.json cannot be read (disk full); the setting was not written\n"
    assert captured.out == ""
    assert not _agent().exists() and not _record().exists()
    assert _config().read_bytes() == before


def test_project_use_clear_with_a_damaged_record_still_clears_the_setting(fake_projects, no_checkout, capsys):
    """C12a ruling: the setting does not depend on the record; a WARN replaces the NOTE."""
    _config().parent.mkdir(parents=True)
    _config().write_text(json.dumps({"onboarding_complete": True, "active_project": "alpha"}), encoding="utf-8")
    _record().write_text("{not json", encoding="utf-8")
    assert cli.main(["project", "use", "--clear"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == CLEARED + (
        "WARN database/generated.json is damaged (not valid JSON); the setting was cleared but which generated "
        "files remain is unknown: run simplex doctor\n")
    assert json.loads(_config().read_text(encoding="utf-8")) == {"onboarding_complete": True}
    assert _record().read_text(encoding="utf-8") == "{not json"          # the record is left as it is


def test_project_list_marks_active(fake_projects, on_branch, capsys):
    on_branch("alpha-branch")
    assert cli.main(["project", "list"]) == 0
    out = capsys.readouterr().out
    assert "* alpha" in out
    assert "simplex_mind" in out
    lines = out.splitlines()
    assert lines[0] == "active_project: none (branch mode) - the setting: a new session starts on it"
    assert lines[1] == "* = this tab's project: alpha"


def test_project_list_header_names_the_setting_and_stars_it(fake_projects, on_branch, capsys):
    on_branch("develop")
    project_resolver.set_active_setting("alpha")
    assert cli.main(["project", "list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "active_project: alpha - the setting: a new session starts on it"
    assert lines[1] == "* = this tab's project: alpha"
    assert any(line.startswith("* alpha") for line in lines[2:])


def test_project_list_labels_a_tab_whose_project_differs_from_the_setting(
        fake_projects, on_branch, capsys, monkeypatch):
    """SIMP-D2-213: the setting names alpha, this tab's own project is simplex_mind."""
    on_branch("develop")
    project_resolver.set_active_setting("alpha")
    monkeypatch.setattr(project_resolver, "get_active_project",
                        lambda *a, **k: {"name": "simplex_mind"})
    assert cli.main(["project", "list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "active_project: alpha - the setting: a new session starts on it"
    assert lines[1] == "* = this tab's project: simplex_mind"
    starred = [line for line in lines[2:] if line.startswith("*")]
    assert len(starred) == 1 and starred[0].startswith("* simplex_mind")


def test_project_list_says_none_when_this_tab_has_no_project(
        fake_projects, on_branch, capsys, monkeypatch):
    on_branch("develop")
    monkeypatch.setattr(project_resolver, "get_active_project", lambda *a, **k: None)
    assert cli.main(["project", "list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[1] == "* = this tab's project: none"
    assert not any(line.startswith("* ") for line in lines[2:])


@pytest.mark.parametrize("setting", ["nope", "simplex_mind"])
def test_project_list_header_marks_an_invalid_setting_ignored(fake_projects, on_branch, capsys, setting):
    """R15: an unregistered, non-slug or implicit-brain setting is shown as ignored;
    the star stays on the branch's project."""
    on_branch("alpha-branch")
    project_resolver.set_active_setting(setting)
    assert cli.main(["project", "list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"active_project: {setting} (ignored: not a registered project or not a slug)"
    assert any(line.startswith("* alpha") for line in lines[1:])


# ── simplex project add (plan step C13a, SIMP-D1-139) ─────────────────────────

_ADD_HEAD = """\
# Local config: gitignored, never committed.
machine: T9
projects:
  alpha:            # the first project
    path: {alpha}
    ref_file: CLAUDE.md.ref
    ticket_prefix: ALPH
    branch: alpha-branch

  # beta is parked
  beta:
    path: {beta}
    ticket_prefix: Beta
    branch: beta
"""
_ADD_TAIL = """\
# a note after the block
editor: vim
"""


@pytest.fixture
def add_env(fake_projects, tmp_path, monkeypatch):
    """projects.yaml with comments, two entries and a key after the block; an
    empty project folder `gamma`; git never looks above tmp_path; ~ is tmp_path."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    head = _ADD_HEAD.format(alpha=fake_projects["proj_dir"], beta=tmp_path / "beta")
    fake_projects["yaml"].write_bytes((head + _ADD_TAIL).encode("utf-8"))
    gamma = tmp_path / "gamma"
    gamma.mkdir()
    return {"yaml": fake_projects["yaml"], "head": head, "gamma": gamma, "alpha": fake_projects["proj_dir"]}


def _entry(path, ref="AGENTS.md.ref", name="gamma", prefix="GAMA"):
    return f"  {name}:\n    path: {path}\n    ref_file: {ref}\n    ticket_prefix: {prefix}\n"


def _tree(folder):
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*")) if folder.exists() else None


def _git_init(folder):
    subprocess.run(["git", "-C", str(folder), "-c", "init.defaultBranch=trunk", "init", "-q"], check=True,
                   capture_output=True)


def test_project_add_appends_a_branchless_entry_keeping_every_other_byte(add_env, no_checkout, capsys):
    gamma = add_env["gamma"]
    assert cli.main(["project", "add", "gamma", "--path", str(gamma), "--prefix", "GAMA"]) == 0
    assert add_env["yaml"].read_bytes() == (add_env["head"] + _entry(gamma) + _ADD_TAIL).encode("utf-8")
    cfg = project_resolver.load_projects(refresh=True)["gamma"]
    assert (cfg["path"], cfg["ref_file"], cfg["ticket_prefix"], cfg["branch"]) == (
        str(gamma), "AGENTS.md.ref", "GAMA", None)
    assert project_resolver.load_projects()["alpha"]["branch"] == "alpha-branch"
    assert capsys.readouterr().out == (
        f"OK wrote {add_env['yaml']}: added gamma (path, ref_file, ticket_prefix; no branch)\n"
        f"OK wrote {gamma / 'AGENTS.md.ref'}\n"
        f"OK wrote {gamma / 'simplex-systems.md'}\n"
        f"OK wrote {gamma / 'database' / 'tickets.db'}\n"
        f"WARN {gamma} is not a git repo\n"
        "Next: simplex project use gamma (inside a session: ! simplex project use gamma, then /clear; or start "
        "a fresh session after it)\n")


def test_project_add_creates_the_project_files(add_env, no_checkout, capsys):
    import sqlite3
    gamma = add_env["gamma"]
    assert cli.main(["project", "add", "gamma", "--path", str(gamma), "--prefix", "GAMA",
                     "--ref-file", "AGENTS.ref"]) == 0
    ref = (gamma / "AGENTS.ref").read_text(encoding="utf-8")
    assert ref.startswith("# gamma: project reference\n\n")
    assert "46,080 bytes and 800 lines" in ref
    assert "docs/code-map.md" in ref
    assert f"- Path: {gamma}\n- Ticket prefix: GAMA\n" in ref
    assert "- Working branch: not a git repo\n" in ref
    assert "- Pushing: the user's\n" in ref   # the fixed form the push guard reads (SIMP-D2-191)
    import push_guard
    assert push_guard.pushing_rule({"path": str(gamma), "ref_file": "AGENTS.ref"}) == (
        push_guard.PUSHING_USERS, "the user's")
    assert "## Claude Code only: subagent delegation\n" in ref
    # the sized agents of SIMP-D1-200: the old unsized names no longer exist
    assert "`project-implementer-<size>` agent and its review to\n`code-reviewer-<size>`" in ref
    assert "`project-implementer` agent" not in ref
    assert (gamma / "simplex-systems.md").read_text(encoding="utf-8").startswith("# Systems: gamma\n")
    with sqlite3.connect(gamma / "database" / "tickets.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM tickets").fetchone() == (0,)
    assert project_resolver.load_projects(refresh=True)["gamma"]["ref_file"] == "AGENTS.ref"


def test_project_add_keeps_an_existing_ref_file_untouched(add_env, no_checkout, capsys):
    gamma = add_env["gamma"]
    (gamma / "AGENTS.md.ref").write_bytes(b"my own rules\r\n")
    assert cli.main(["project", "add", "gamma", "--path", str(gamma), "--prefix", "GAMA"]) == 0
    assert (gamma / "AGENTS.md.ref").read_bytes() == b"my own rules\r\n"
    out = capsys.readouterr().out
    assert f"OK kept {gamma / 'AGENTS.md.ref'}\n" in out
    assert f"OK wrote {gamma / 'simplex-systems.md'}\n" in out


def test_project_add_auto_detects_legacy_claude_ref_file(add_env, no_checkout, capsys):
    gamma = add_env["gamma"]
    (gamma / "CLAUDE.md.ref").write_bytes(b"legacy rules\r\n")
    assert cli.main(["project", "add", "gamma", "--path", str(gamma), "--prefix", "GAMA"]) == 0
    assert (gamma / "CLAUDE.md.ref").read_bytes() == b"legacy rules\r\n"
    assert not (gamma / "AGENTS.md.ref").exists()
    assert project_resolver.load_projects(refresh=True)["gamma"]["ref_file"] == "CLAUDE.md.ref"
    out = capsys.readouterr().out
    assert f"OK kept {gamma / 'CLAUDE.md.ref'}\n" in out


def test_project_add_prefers_agents_ref_when_both_exist(add_env, no_checkout, capsys):
    gamma = add_env["gamma"]
    (gamma / "CLAUDE.md.ref").write_text("legacy\n", encoding="utf-8")
    (gamma / "AGENTS.md.ref").write_text("new\n", encoding="utf-8")
    assert cli.main(["project", "add", "gamma", "--path", str(gamma), "--prefix", "GAMA"]) == 0
    assert project_resolver.load_projects(refresh=True)["gamma"]["ref_file"] == "AGENTS.md.ref"
    assert f"OK kept {gamma / 'AGENTS.md.ref'}\n" in capsys.readouterr().out


def test_project_add_turns_a_bootstrap_empty_block_into_a_block(fake_projects, tmp_path, no_checkout, capsys):
    gamma = tmp_path / "gamma"
    gamma.mkdir()
    fake_projects["yaml"].write_bytes(b"# Local config\nmachine: T9\nprojects: {}\n")
    assert cli.main(["project", "add", "gamma", "--path", str(gamma), "--prefix", "GAMA"]) == 0
    assert fake_projects["yaml"].read_bytes() == (
        "# Local config\nmachine: T9\nprojects:\n" + _entry(gamma)).encode("utf-8")
    assert project_resolver.get_project("gamma")["ticket_prefix"] == "GAMA"


@pytest.mark.parametrize("argv, error", [
    (["alpha", "--path", "{gamma}", "--prefix", "GAMA"], "ERROR project 'alpha' is already registered"),
    (["gamma", "--path", "{gamma}", "--prefix", "BETA"], "ERROR ticket prefix BETA is already used by beta (Beta)"),
    (["gamma", "--path", "{gamma}", "--prefix", "SIMP"], "ERROR ticket prefix SIMP is already used by simplex_mind"),
    (["gamma", "--path", "~/proj_alpha", "--prefix", "GAMA"],
     "ERROR path ~/proj_alpha is already registered as alpha"),
    (["gamma", "--path", "{gamma}", "--prefix", "GA"], "ERROR ticket prefix 'GA' must be 3 to 5 uppercase"),
    (["gamma", "--path", "{gamma}", "--prefix", "GAMMAS"], "ERROR ticket prefix 'GAMMAS' must be 3 to 5"),
    (["gamma", "--path", "{gamma}", "--prefix", "GAM1"], "ERROR ticket prefix 'GAM1' must be 3 to 5"),
    (["bad/name", "--path", "{gamma}", "--prefix", "GAMA"], "ERROR project name 'bad/name' must be a slug"),
    (["gamma", "--path", "{gamma}/nowhere", "--prefix", "GAMA"], "is not an existing directory"),
    (["simplex_mind", "--path", "{gamma}", "--prefix", "GAMA"], "ERROR simplex_mind is the brain, not a project"),
    (["gamma", "--path", "{gamma}", "--prefix", "GAMA", "--ref-file", "docs/REF.md"],
     "ERROR --ref-file 'docs/REF.md' must be a plain file name"),
    (["gamma", "--path", "{gamma}", "--prefix", "GAMA", "--ref-file", ".."],
     "ERROR --ref-file '..' must be a plain file name"),
    (["Alpha", "--path", "{gamma}", "--prefix", "GAMA"],
     "ERROR project 'Alpha' differs only in letter case from the registered 'alpha'"),
    (["gamma", "--path", "{gamma}", "--prefix", "GAMA", "--ref-file", "simplex-systems.md"],
     "ERROR --ref-file 'simplex-systems.md' would make the ref file and the systems file one file"),
    (["gamma", "--path", "{gamma}", "--prefix", "GAMA", "--ref-file", "Simplex-Systems.MD"],
     "ERROR --ref-file 'Simplex-Systems.MD' would make the ref file and the systems file one file"),
])
def test_project_add_refusals_write_nothing(add_env, no_checkout, capsys, argv, error):
    gamma, alpha = add_env["gamma"], add_env["alpha"]
    before = add_env["yaml"].read_bytes()
    trees = (_tree(gamma), _tree(alpha))
    argv = [a.replace("{gamma}", str(gamma)) for a in argv]
    assert cli.main(["project", "add", *argv]) == 1
    captured = capsys.readouterr()
    assert error in captured.err.replace(str(gamma), "{gamma}")
    assert captured.out == ""
    assert add_env["yaml"].read_bytes() == before
    assert (_tree(gamma), _tree(alpha)) == trees


def test_project_add_puts_projects_yaml_back_when_it_does_not_read_back(fake_projects, tmp_path, no_checkout,
                                                                        capsys):
    """Entries indented by four spaces: the 2-space entry breaks the YAML, so the
    file's previous bytes are restored and no project file is written."""
    gamma = tmp_path / "gamma"
    gamma.mkdir()
    text = f"machine: T9\nprojects:\n    alpha:\n        path: {fake_projects['proj_dir']}\n".encode("utf-8")
    fake_projects["yaml"].write_bytes(text)
    assert cli.main(["project", "add", "gamma", "--path", str(gamma), "--prefix", "GAMA"]) == 1
    assert "its previous contents were put back" in capsys.readouterr().err
    assert fake_projects["yaml"].read_bytes() == text
    assert _tree(gamma) == []


def test_project_add_in_a_git_repo_names_the_commit_and_the_missing_ignore(add_env, no_checkout, capsys):
    gamma = add_env["gamma"]
    _git_init(gamma)
    assert cli.main(["project", "add", "gamma", "--path", str(gamma), "--prefix", "GAMA"]) == 0
    out = capsys.readouterr().out
    assert "- Working branch: trunk\n" in (gamma / "AGENTS.md.ref").read_text(encoding="utf-8")
    assert "is not a git repo" not in out
    assert (f"WARN {gamma}'s git does not ignore database/tickets.db: add database/ to its .gitignore\n") in out
    where = shlex.quote(str(gamma))
    assert (f"git -C {where} add AGENTS.md.ref simplex-systems.md && "
            f"git -C {where} commit -m \"docs: simplex_mind project files\"\n") in out
    assert out.endswith("Next: simplex project use gamma (inside a session: ! simplex project use gamma, then "
                        "/clear; or start a fresh session after it)\n")


def test_project_add_in_a_repo_that_ignores_database_names_only_the_files_it_wrote(add_env, no_checkout, capsys):
    gamma = add_env["gamma"]
    _git_init(gamma)
    (gamma / ".gitignore").write_text("database/\n", encoding="utf-8")
    (gamma / "AGENTS.md.ref").write_text("mine\n", encoding="utf-8")
    assert cli.main(["project", "add", "gamma", "--path", str(gamma), "--prefix", "GAMA"]) == 0
    out = capsys.readouterr().out
    assert "does not ignore" not in out
    where = shlex.quote(str(gamma))
    assert (f"git -C {where} add simplex-systems.md && git -C {where} commit -m "
            "\"docs: simplex_mind project files\"\n") in out


def test_project_add_writes_a_relative_path_as_absolute_and_its_files_beside_it(add_env, no_checkout, capsys,
                                                                               monkeypatch):
    """`--path .` from inside the project folder: projects.yaml names the folder
    absolutely, so the resolver (reading from the brain folder) finds the project's
    files there and never the brain's own."""
    gamma, brain = add_env["gamma"], project_resolver._REPO_ROOT
    monkeypatch.chdir(gamma)
    assert cli.main(["project", "add", "gamma", "--path", ".", "--prefix", "GAMA"]) == 0
    monkeypatch.chdir(brain)
    written = [line for line in add_env["yaml"].read_text(encoding="utf-8").splitlines()
               if line.startswith("    path: ") and "proj_alpha" not in line and "beta" not in line]
    assert len(written) == 1 and Path(written[0][len("    path: "):]).is_absolute()
    cfg = project_resolver.load_projects(refresh=True)["gamma"]
    assert Path(cfg["path"]).resolve() == gamma.resolve()
    assert project_resolver.get_ticket_db_path("gamma").resolve() == (gamma / "database" / "tickets.db").resolve()
    assert (gamma / "AGENTS.md.ref").is_file() and (gamma / "database" / "tickets.db").is_file()
    assert not (brain / "AGENTS.md.ref").exists() and not (brain / "database" / "tickets.db").exists()
    assert f"- Path: {written[0][len('    path: '):]}\n" in (gamma / "AGENTS.md.ref").read_text(encoding="utf-8")


def test_project_add_keeps_a_tilde_path_as_typed(add_env, no_checkout, capsys):
    gamma = add_env["gamma"]                        # HOME is tmp_path, so ~/gamma is this folder
    assert cli.main(["project", "add", "gamma", "--path", "~/gamma", "--prefix", "GAMA"]) == 0
    assert add_env["yaml"].read_bytes() == (add_env["head"] + _entry("~/gamma") + _ADD_TAIL).encode("utf-8")
    assert Path(project_resolver.load_projects(refresh=True)["gamma"]["path"]).resolve() == gamma.resolve()
    assert (gamma / "simplex-systems.md").is_file() and (gamma / "database" / "tickets.db").is_file()
    assert "- Path: ~/gamma\n" in (gamma / "AGENTS.md.ref").read_text(encoding="utf-8")


def test_project_add_quotes_a_value_yaml_would_read_as_another_type(add_env, no_checkout, capsys):
    gamma = add_env["gamma"]
    assert cli.main(["project", "add", "on", "--path", str(gamma), "--prefix", "YES"]) == 0
    text = add_env["yaml"].read_text(encoding="utf-8")
    assert "\n  'on':\n" in text and "\n    ticket_prefix: 'YES'\n" in text
    assert project_resolver.load_projects(refresh=True)["on"]["ticket_prefix"] == "YES"


def test_project_add_usage_errors_exit_2(add_env, no_checkout, capsys):
    assert cli.main(["project", "add", "gamma", "--path", str(add_env["gamma"])]) == 2
    assert "usage: simplex project add <name> --path <dir> --prefix <PFX>" in capsys.readouterr().err
    assert _tree(add_env["gamma"]) == []


# ── SIMP-D2-104: piped output is UTF-8 regardless of the shell ───────────────


class _Stream:
    def __init__(self, encoding):
        self.encoding = encoding
        self.calls = []

    def reconfigure(self, **kw):
        self.calls.append(kw)
        self.encoding = kw["encoding"]


def test_force_utf8_reconfigures_cp1252_streams_only(monkeypatch):
    out, err = _Stream("cp1252"), _Stream("utf-8")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    cli._force_utf8()
    assert out.calls == [{"encoding": "utf-8", "errors": "replace"}]
    assert err.calls == []  # already UTF-8: untouched


def test_force_utf8_tolerates_streams_without_reconfigure(monkeypatch):
    monkeypatch.setattr(sys, "stdout", types.SimpleNamespace(encoding="cp1252"))
    cli._force_utf8()  # must not raise, must not touch the stream
    assert sys.stdout.encoding == "cp1252"


# ── SIMP-D2-211 piece 3: project use inside a session writes that tab's waiting switch ─

def _switch(pid="4321"):
    from memory import hook_state
    return hook_state.read_process_record(pid)


def test_project_use_inside_a_session_writes_this_tabs_switch(fake_projects, on_branch, no_checkout, capsys,
                                                             monkeypatch):
    on_branch("develop")
    monkeypatch.setenv("CLAUDE_PID", "4321")
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == INSIDE + NO_MANIFEST
    assert _switch() == ("ok", {"pending": "alpha"})
    assert project_resolver.get_active_setting() == "alpha"     # new sessions still start on it


def test_project_use_outside_a_session_writes_no_switch(fake_projects, on_branch, no_checkout, capsys):
    from memory import hook_state
    on_branch("develop")
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == OUTSIDE + NO_MANIFEST
    conn = hook_state.get_connection()
    try:
        assert conn.execute("SELECT COUNT(*) FROM hook_session_state WHERE hook = 'process'").fetchone()[0] == 0
    finally:
        conn.close()


def test_project_use_of_the_setting_already_on_it_still_writes_the_switch(fake_projects, on_branch, no_checkout,
                                                                          capsys, monkeypatch):
    """Another tab may have set it: this tab still moves at its /clear."""
    from memory import hook_state
    on_branch("develop")
    project_resolver.set_active_setting("alpha")
    assert hook_state.set_process_current("4321", "beta", keep_pending=False)
    monkeypatch.setenv("CLAUDE_PID", "4321")
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == "OK active_project already alpha\n" + INSIDE + NO_MANIFEST
    assert _switch() == ("ok", {"current": "beta", "pending": "alpha"})


def test_project_use_clear_inside_a_session_writes_a_switch_to_no_project(fake_projects, no_checkout, capsys,
                                                                          monkeypatch):
    from memory import hook_state
    project_resolver.set_active_setting("alpha")
    assert hook_state.set_process_current("4321", "alpha", keep_pending=False)
    monkeypatch.setenv("CLAUDE_PID", "4321")
    assert cli.main(["project", "use", "--clear"]) == 0
    assert capsys.readouterr().out == INSIDE_CLEAR
    assert _switch() == ("ok", {"current": "alpha", "pending": ""})
    assert project_resolver.get_active_setting() is None
    assert hook_state.set_process_pending("4321", "alpha")
    assert cli.main(["project", "use", "--clear"]) == 0          # no setting left: still this tab's switch
    assert capsys.readouterr().out == "OK no active_project set — already branch mode\n" + INSIDE_CLEAR
    assert _switch() == ("ok", {"current": "alpha", "pending": ""})


@pytest.mark.parametrize("args", [["nope"], ["simplex_mind"], ["alpha", "beta"], ["--clear", "alpha"]])
def test_a_refused_project_use_writes_no_switch(fake_projects, on_branch, no_checkout, capsys, monkeypatch, args):
    on_branch("develop")
    monkeypatch.setenv("CLAUDE_PID", "4321")
    assert cli.main(["project", "use", *args]) != 0
    assert "this session's tab" not in capsys.readouterr().out
    assert _switch() == ("none", {})


def test_a_project_use_refused_by_the_changeover_or_the_config_writes_no_switch(fake_projects, on_branch,
                                                                                no_checkout, capsys,
                                                                                monkeypatch):
    on_branch("develop")
    monkeypatch.setenv("CLAUDE_PID", "4321")
    monkeypatch.setattr(changeover, "refusal", lambda project, repo=None: "project alpha cannot be switched on")
    assert cli.main(["project", "use", "alpha"]) == 1
    assert _switch() == ("none", {})
    monkeypatch.setattr(changeover, "refusal", lambda project, repo=None: None)
    _config().parent.mkdir(parents=True)
    _config().write_bytes(b'{"onboarding_complete": true,, \n')
    for args in (["alpha"], ["--clear"]):
        assert cli.main(["project", "use", *args]) == 1
        assert _switch() == ("none", {})


@pytest.mark.parametrize("args,first", [
    (["alpha"], "OK new sessions start on alpha\n"),
    (["--clear"], f"OK {NO_PROJECT}\n"),
])
def test_a_switch_that_cannot_be_recorded_warns_and_keeps_exit_0(fake_projects, on_branch, no_checkout, capsys,
                                                                 monkeypatch, args, first):
    from memory import hook_state
    on_branch("develop")
    if args == ["--clear"]:
        project_resolver.set_active_setting("alpha")
    monkeypatch.setenv("CLAUDE_PID", "4321")
    hits = []

    def broken(pid, pending):
        hits.append((pid, pending))
        return False
    monkeypatch.setattr(hook_state, "set_process_pending", broken)
    assert cli.main(["project", "use", *args]) == 0
    out = capsys.readouterr().out
    assert out.startswith(first + "WARN this tab's switch could not be recorded in database/hooks.db; the tab "
                          "keeps its project at /clear - run simplex doctor\n")
    assert "this session's tab" not in out
    assert hits == [("4321", "alpha" if args == ["alpha"] else "")]
    assert project_resolver.get_active_setting() == ("alpha" if args == ["alpha"] else None)


# ── SIMP-D1-260 piece 2: project use inside a Hermes session switches that session only ─

HERMES_USE = "OK this Hermes session: alpha now; the shared setting and other sessions are unchanged\n"
HERMES_CLEAR = ("OK this Hermes session: no project now (the simplex_mind brain); the shared setting and other "
                "sessions are unchanged\n")
HERMES_CHILD = ("ERROR this is a delegated Hermes session; it uses its parent's project and cannot switch "
                "(run simplex project use in the parent session)\n")


def _hermes_env(monkeypatch, sid="local-abc"):
    monkeypatch.setenv("HERMES_SESSION_ID", sid)
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)


def _ref_file(fake_projects, lines=3):
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    ref.write_text("".join(f"rule {n}\n" for n in range(lines)), encoding="utf-8")
    return ref


def _note(ref):
    return f"NOTE read {ref.resolve().as_posix()} before going on: it is this session's project instructions\n"


def _hermes_row(sid="local-abc"):
    from memory import hook_state
    status, record = hook_state.read_hermes_record(sid)
    return status, {k: v for k, v in record.items() if k != "at"}


def _ref_row(sid="local-abc"):
    """The session's ref-file row without its switch time, which must be a UTC time of now."""
    from datetime import datetime, timedelta, timezone
    from memory import hook_state
    row = hook_state.get_state(hook_state.REF_FILE_HOOK, sid)
    if isinstance(row, dict) and "switched_at" in row:
        at = datetime.strptime(row.pop("switched_at"), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        assert abs(datetime.now(timezone.utc) - at) < timedelta(minutes=1)
    return row


def test_hermes_project_use_switches_this_session_only(fake_projects, on_branch, no_checkout, capsys, monkeypatch):
    on_branch("develop")
    _hermes_env(monkeypatch)
    ref = _ref_file(fake_projects)
    _config().parent.mkdir(parents=True)
    _config().write_text(json.dumps({"onboarding_complete": True}), encoding="utf-8")
    before = _config().read_bytes()
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == HERMES_USE + _note(ref) + NO_MANIFEST
    assert _hermes_row() == ("ok", {"project": "alpha", "by": "use"})
    assert _config().read_bytes() == before                      # the shared setting is untouched
    assert _ref_row() == {"mode": "read", "path": ref.as_posix(), "lines": 3, "reason": "switch",
                          "project": "alpha"}
    assert project_resolver.get_active_project()["name"] == "alpha"            # the next tool in this terminal
    assert project_resolver.get_ticket_db_path() == fake_projects["proj_dir"] / "database" / "tickets.db"
    assert cli.main(["project", "list"]) == 0
    out = capsys.readouterr().out
    assert "active_project: none (branch mode)" in out and "\n* alpha  (branch alpha-branch" in out


def test_hermes_project_use_runs_the_generator_and_never_creates_config(fake_projects, on_branch, no_checkout,
                                                                        capsys, monkeypatch):
    on_branch("develop")
    _hermes_env(monkeypatch)
    _manifest(fake_projects)
    ref = _ref_file(fake_projects, lines=1)
    assert cli.main(["project", "use", "alpha"]) == 0
    out = capsys.readouterr().out
    assert out == HERMES_USE + _note(ref) + ("OK generated for alpha: 1 agent(s), 0 skill(s), 0 MCP server(s), "
                                             "0 plugin(s)\n")
    assert _agent().is_file() and _record().is_file()
    assert not _config().exists()
    assert _ref_row()["lines"] == 1


def test_hermes_project_use_of_a_project_without_a_readable_ref_file_warns(fake_projects, on_branch, no_checkout,
                                                                         capsys, monkeypatch):
    on_branch("develop")
    _hermes_env(monkeypatch)
    from memory import hook_state
    hook_state.set_state(hook_state.REF_FILE_HOOK, "local-abc", {"mode": "read", "path": "/old.ref", "lines": 9})
    assert cli.main(["project", "use", "alpha"]) == 0
    ref = (fake_projects["proj_dir"] / "CLAUDE.md.ref").as_posix()
    assert capsys.readouterr().out == (HERMES_USE + f"WARN {ref} cannot be read (FileNotFoundError): this session "
                                       "has no project instructions - run simplex doctor\n" + NO_MANIFEST)
    assert _ref_row() == {"mode": "none", "reason": "switch"}    # no demand for the old file remains


def test_hermes_project_use_clear_switches_this_session_to_no_project(fake_projects, on_branch, no_checkout,
                                                                      capsys, monkeypatch):
    on_branch("develop")
    _hermes_env(monkeypatch)
    _manifest(fake_projects)
    _ref_file(fake_projects)
    project_resolver.set_active_setting("alpha")
    before = _config().read_bytes()
    assert cli.main(["project", "use", "alpha"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "use", "--clear"]) == 0
    assert capsys.readouterr().out == HERMES_CLEAR + NOTE
    assert _hermes_row() == ("ok", {"project": "", "by": "clear"})
    assert _ref_row() == {"mode": "none", "reason": "switch"}
    assert _config().read_bytes() == before and project_resolver.get_active_setting() == "alpha"
    assert project_resolver.get_active_project() is None        # the setting names alpha; this session has none
    assert _agent().is_file()                                    # generated files stay


def test_hermes_project_use_of_the_sessions_project_says_already(fake_projects, on_branch, no_checkout, capsys,
                                                                 monkeypatch):
    from memory import hook_state
    on_branch("develop")
    _hermes_env(monkeypatch)
    assert hook_state.set_hermes_project("local-abc", "alpha", "start")
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == ("OK this Hermes session is already on alpha; the shared setting and other "
                                       "sessions are unchanged\n" + NO_MANIFEST)
    assert _hermes_row() == ("ok", {"project": "alpha", "by": "start"})     # not rewritten
    assert _ref_row() is None


@pytest.mark.parametrize("args", [["alpha"], ["--clear"]])
def test_a_delegated_hermes_child_cannot_switch(fake_projects, on_branch, no_checkout, capsys, monkeypatch, args):
    from memory import hook_state
    on_branch("develop")
    _hermes_env(monkeypatch, "child-1")
    _manifest(fake_projects)
    assert hook_state.set_hermes_project("parent-1", "", "start")
    assert hook_state.set_hermes_follow("child-1", "parent-1")
    assert cli.main(["project", "use", *args]) == 1
    captured = capsys.readouterr()
    assert captured.err == HERMES_CHILD and captured.out == ""
    assert _hermes_row("child-1") == ("ok", {"follow": "parent-1", "by": "child"})
    assert _hermes_row("parent-1") == ("ok", {"project": "", "by": "start"})
    assert _ref_row("child-1") is None
    assert not _agent().exists() and not _record().exists() and not _config().exists()


def test_a_failed_hermes_record_write_rolls_the_files_back(fake_projects, on_branch, no_checkout, capsys,
                                                           monkeypatch):
    from memory import hook_state
    on_branch("develop")
    _hermes_env(monkeypatch)
    _manifest(fake_projects)
    monkeypatch.setattr(hook_state, "set_hermes_project", lambda sid, project, by: False)
    for args in (["alpha"], ["--clear"]):
        assert cli.main(["project", "use", *args]) == 1
        captured = capsys.readouterr()
        assert captured.err == ("ERROR this Hermes session's project could not be written to database/hooks.db; "
                                "nothing was changed - run simplex doctor\n")
        assert captured.out == ""
        assert not _agent().exists() and not _record().exists() and not _config().exists()
        assert _ref_row() is None


def test_hermes_project_use_does_not_need_a_readable_config(fake_projects, on_branch, no_checkout, capsys,
                                                            monkeypatch):
    """The setting is not touched on the Hermes path, so a damaged config.json does not stop a switch."""
    on_branch("develop")
    _hermes_env(monkeypatch)
    _config().parent.mkdir(parents=True)
    _config().write_bytes(b'{"onboarding_complete": true,, \n')
    before = _config().read_bytes()
    for args, first in ((["alpha"], HERMES_USE), (["--clear"], HERMES_CLEAR)):
        assert cli.main(["project", "use", *args]) == 0
        assert capsys.readouterr().out.startswith(first)
    assert _config().read_bytes() == before


@pytest.mark.parametrize("var", ["CLAUDE_PID", "CLAUDE_CODE_SESSION_ID"])
def test_project_use_in_claude_code_ignores_hermes_session_id(fake_projects, on_branch, no_checkout, capsys,
                                                              monkeypatch, var):
    on_branch("develop")
    monkeypatch.setenv("HERMES_SESSION_ID", "local-abc")
    monkeypatch.setenv(var, "4321")
    assert cli.main(["project", "use", "alpha"]) == 0
    out = capsys.readouterr().out
    assert out == (INSIDE if var == "CLAUDE_PID" else OUTSIDE) + NO_MANIFEST
    assert project_resolver.get_active_setting() == "alpha"
    from memory import hook_state
    assert not hook_state.hermes_row_exists("local-abc") and _ref_row() is None
    assert cli.main(["project", "use", "--clear"]) == 0
    assert project_resolver.get_active_setting() is None and not hook_state.hermes_row_exists("local-abc")


def test_clean_refuses_while_this_hermes_session_is_on_the_project(fake_projects, on_branch, no_checkout, capsys,
                                                                   monkeypatch):
    """Through the real writers: a Hermes switch holds the project's files; its --clear lets clean go ahead."""
    on_branch("develop")
    _hermes_env(monkeypatch)
    _manifest(fake_projects)
    assert cli.main(["project", "use", "alpha"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "use", "alpha"]) == 0          # already on it: the files are refreshed
    assert capsys.readouterr().out == (
        "OK this Hermes session is already on alpha; generated files refreshed: 1 agent(s), 0 skill(s), "
        "0 MCP server(s), 0 plugin(s); the shared setting and other sessions are unchanged\n")
    assert cli.main(["project", "clean", "alpha"]) == 1
    assert capsys.readouterr().out.startswith("REFUSED nothing was removed: a session of alpha was active in the "
                                              "last 24 hours")
    assert _agent().is_file()
    assert cli.main(["project", "use", "--clear"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "clean", "alpha"]) == 0
    assert capsys.readouterr().out == "OK removed the generated files of alpha\n"
    assert not _agent().exists()


def test_counts_deduplicates_claude_antigravity_and_hermes_agents_and_skills(
        fake_projects, on_branch, no_checkout, capsys):
    """SIMP-D1-319: `_counts` deduplicates both agent stems and skill folder names across
    Claude, Antigravity, and Hermes outputs."""
    record = {
        "files": {
            ".claude/agents/alpha--builder.md": "h1",
            ".agents/agents/alpha--builder.md": "h2",
            ".hermes/agents/alpha--builder.md": "h3",
        },
        "dirs": {
            ".claude/skills/alpha--deploy": "d1",
            ".hermes/skills/alpha--deploy": "d2",
        },
        "mcp_json": {"servers": {"cad": {}}},
        "settings_local": {"enabledPlugins": ["p1"]},
    }
    assert cli._counts(record) == "1 agent(s), 1 skill(s), 1 MCP server(s), 1 plugin(s)"

    # End-to-end with `simplex project use alpha` when .hermes/model_map.json exists
    from project_relay import generator
    brain = generator.BRAIN_ROOT
    (brain / ".hermes").mkdir(parents=True, exist_ok=True)
    (brain / ".hermes" / "model_map.json").write_text(
        json.dumps({
            "version": 1,
            "brain_roles": {},
            "project_default_rules": {
                "opus_or_fable_high": {"provider": "google-ai-ultra", "model": "gemini-4-hydrogen", "reasoning_effort": "high"},
                "opus_or_fable_medium": {"provider": "google-ai-ultra", "model": "gemini-4-hydrogen", "reasoning_effort": "medium"},
                "sonnet_high": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "high"},
                "sonnet_medium": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "medium"},
                "haiku_high": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "high"},
                "haiku_low": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "low"},
                "default": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "medium"},
            },
        }),
        encoding="utf-8",
    )
    proc_dir = fake_projects["proj_dir"] / "procs" / "deploy"
    proc_dir.mkdir(parents=True, exist_ok=True)
    (proc_dir / "SKILL.md").write_text("---\nname: deploy\ndescription: Deploy.\n---\nDeploy.\n", encoding="utf-8")
    _manifest(fake_projects, "version: 1\nroles: [roles/builder.md]\nprocedures: [procs/deploy]\n")
    on_branch("develop")
    assert cli.main(["project", "use", "alpha"]) == 0
    out = capsys.readouterr().out
    assert "OK generated for alpha: 1 agent(s), 1 skill(s), 0 MCP server(s), 0 plugin(s)" in out
    assert (brain / ".claude/skills/alpha--deploy/SKILL.md").is_file()
    assert (brain / ".hermes/skills/alpha--deploy/SKILL.md").is_file()


# ── SIMP-D1-341 piece 2: project use inside an Antigravity session switches that session only ─

AGY_USE = "OK this Antigravity session: alpha now; the shared setting and other sessions are unchanged\n"
AGY_CLEAR = ("OK this Antigravity session: no project now (the simplex_mind brain); the shared setting and other "
             "sessions are unchanged\n")
AGY_CHILD = ("ERROR this is a delegated Antigravity session; it uses its parent's project and cannot switch "
             "(run simplex project use in the parent session)\n")


def _agy_env(monkeypatch, sid="agy-tab-1", root=None):
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", sid)
    if root is None:
        monkeypatch.delenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", raising=False)
    else:
        monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", root)
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv("HERMES_SESSION_ID", raising=False)


def _agy_row(sid="agy-tab-1"):
    from memory import hook_state
    status, record = hook_state.read_agy_record(sid)
    return status, {k: v for k, v in record.items() if k != "at"}


def test_agy_project_use_switches_this_session_only(fake_projects, on_branch, no_checkout, capsys, monkeypatch):
    on_branch("develop")
    _agy_env(monkeypatch)
    ref = _ref_file(fake_projects)
    _config().parent.mkdir(parents=True)
    _config().write_text(json.dumps({"onboarding_complete": True}), encoding="utf-8")
    before = _config().read_bytes()
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == AGY_USE + _note(ref) + NO_MANIFEST
    assert _agy_row() == ("ok", {"project": "alpha", "by": "use"})
    assert _config().read_bytes() == before                      # the shared setting is untouched
    assert _ref_row("agy-tab-1") == {"mode": "read", "path": ref.as_posix(), "lines": 3, "reason": "switch",
                                     "project": "alpha"}
    assert project_resolver.get_active_project()["name"] == "alpha"            # the next tool in this terminal
    assert project_resolver.get_ticket_db_path() == fake_projects["proj_dir"] / "database" / "tickets.db"
    assert cli.main(["project", "list"]) == 0
    out = capsys.readouterr().out
    assert "active_project: none (branch mode)" in out and "\n* alpha  (branch alpha-branch" in out


def test_agy_project_use_runs_the_generator_and_never_creates_config(fake_projects, on_branch, no_checkout,
                                                                     capsys, monkeypatch):
    on_branch("develop")
    _agy_env(monkeypatch)
    _manifest(fake_projects)
    ref = _ref_file(fake_projects, lines=1)
    assert cli.main(["project", "use", "alpha"]) == 0
    out = capsys.readouterr().out
    assert out == AGY_USE + _note(ref) + ("OK generated for alpha: 1 agent(s), 0 skill(s), 0 MCP server(s), "
                                          "0 plugin(s)\n")
    assert _agent().is_file() and _record().is_file()
    assert not _config().exists()
    assert _ref_row("agy-tab-1")["lines"] == 1


def test_agy_project_use_of_a_project_without_a_readable_ref_file_warns(fake_projects, on_branch, no_checkout,
                                                                      capsys, monkeypatch):
    on_branch("develop")
    _agy_env(monkeypatch)
    from memory import hook_state
    hook_state.set_state(hook_state.REF_FILE_HOOK, "agy-tab-1", {"mode": "read", "path": "/old.ref", "lines": 9})
    assert cli.main(["project", "use", "alpha"]) == 0
    ref = (fake_projects["proj_dir"] / "CLAUDE.md.ref").as_posix()
    assert capsys.readouterr().out == (AGY_USE + f"WARN {ref} cannot be read (FileNotFoundError): this session "
                                       "has no project instructions - run simplex doctor\n" + NO_MANIFEST)
    assert _ref_row("agy-tab-1") == {"mode": "none", "reason": "switch"}


def test_agy_project_use_clear_switches_this_session_to_no_project(fake_projects, on_branch, no_checkout,
                                                                   capsys, monkeypatch):
    on_branch("develop")
    _agy_env(monkeypatch)
    _manifest(fake_projects)
    _ref_file(fake_projects)
    project_resolver.set_active_setting("alpha")
    before = _config().read_bytes()
    assert cli.main(["project", "use", "alpha"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "use", "--clear"]) == 0
    assert capsys.readouterr().out == AGY_CLEAR + NOTE
    assert _agy_row() == ("ok", {"project": "", "by": "clear"})
    assert _ref_row("agy-tab-1") == {"mode": "none", "reason": "switch"}
    assert _config().read_bytes() == before and project_resolver.get_active_setting() == "alpha"
    assert project_resolver.get_active_project() is None        # setting names alpha; this tab has none
    assert _agent().is_file()                                    # generated files stay


def test_agy_project_use_of_the_sessions_project_says_already(fake_projects, on_branch, no_checkout, capsys,
                                                              monkeypatch):
    from memory import hook_state
    on_branch("develop")
    _agy_env(monkeypatch)
    assert hook_state.set_agy_project("agy-tab-1", "alpha", "start")
    assert cli.main(["project", "use", "alpha"]) == 0
    assert capsys.readouterr().out == ("OK this Antigravity session is already on alpha; the shared setting and other "
                                       "sessions are unchanged\n" + NO_MANIFEST)
    assert _agy_row() == ("ok", {"project": "alpha", "by": "start"})       # not rewritten
    assert _ref_row("agy-tab-1") is None


@pytest.mark.parametrize("args", [["alpha"], ["--clear"]])
@pytest.mark.parametrize("via", ["follow_row", "root_env"])
def test_a_delegated_agy_child_cannot_switch(fake_projects, on_branch, no_checkout, capsys, monkeypatch, args, via):
    from memory import hook_state
    on_branch("develop")
    _manifest(fake_projects)
    assert hook_state.set_agy_project("parent-1", "", "start")
    if via == "follow_row":
        _agy_env(monkeypatch, "child-1")
        assert hook_state.set_agy_follow("child-1", "parent-1")
    else:
        _agy_env(monkeypatch, "child-1", root="parent-1")
    assert cli.main(["project", "use", *args]) == 1
    captured = capsys.readouterr()
    assert captured.err == AGY_CHILD and captured.out == ""
    if via == "follow_row":
        assert _agy_row("child-1") == ("ok", {"follow": "parent-1", "by": "child"})
    else:
        assert _agy_row("child-1") == ("none", {})
    assert _agy_row("parent-1") == ("ok", {"project": "", "by": "start"})
    assert _ref_row("child-1") is None
    assert not _agent().exists() and not _record().exists() and not _config().exists()


def test_a_failed_agy_record_write_rolls_the_files_back(fake_projects, on_branch, no_checkout, capsys,
                                                        monkeypatch):
    from memory import hook_state
    on_branch("develop")
    _agy_env(monkeypatch)
    _manifest(fake_projects)
    monkeypatch.setattr(hook_state, "set_agy_project", lambda sid, project, by: False)
    for args in (["alpha"], ["--clear"]):
        assert cli.main(["project", "use", *args]) == 1
        captured = capsys.readouterr()
        assert captured.err == ("ERROR this Antigravity session's project could not be written to database/hooks.db; "
                                "nothing was changed - run simplex doctor\n")
        assert captured.out == ""
        assert not _agent().exists() and not _record().exists() and not _config().exists()
        assert _ref_row("agy-tab-1") is None


def test_agy_project_use_does_not_need_a_readable_config(fake_projects, on_branch, no_checkout, capsys,
                                                         monkeypatch):
    """The setting is not touched on the Antigravity path, so a damaged config.json does not stop a switch."""
    on_branch("develop")
    _agy_env(monkeypatch)
    _config().parent.mkdir(parents=True)
    _config().write_bytes(b'{"onboarding_complete": true,, \n')
    before = _config().read_bytes()
    for args, first in ((["alpha"], AGY_USE), (["--clear"], AGY_CLEAR)):
        assert cli.main(["project", "use", *args]) == 0
        assert capsys.readouterr().out.startswith(first)
    assert _config().read_bytes() == before


@pytest.mark.parametrize("var", ["CLAUDE_PID", "CLAUDE_CODE_SESSION_ID", "HERMES_SESSION_ID"])
def test_project_use_in_claude_code_or_hermes_ignores_agy_conversation_id(fake_projects, on_branch, no_checkout,
                                                                          capsys, monkeypatch, var):
    on_branch("develop")
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "agy-tab-1")
    monkeypatch.setenv(var, "4321" if var != "HERMES_SESSION_ID" else "h-tab-1")
    assert cli.main(["project", "use", "alpha"]) == 0
    out = capsys.readouterr().out
    from memory import hook_state
    if var == "HERMES_SESSION_ID":
        assert out.startswith(HERMES_USE)
        assert hook_state.read_hermes_record("h-tab-1")[1]["project"] == "alpha"
        assert not hook_state.agy_row_exists("agy-tab-1")
    else:
        assert out == (INSIDE if var == "CLAUDE_PID" else OUTSIDE) + NO_MANIFEST
        assert project_resolver.get_active_setting() == "alpha"
        assert not hook_state.agy_row_exists("agy-tab-1") and _ref_row("agy-tab-1") is None
    assert cli.main(["project", "use", "--clear"]) == 0
    assert not hook_state.agy_row_exists("agy-tab-1")


def test_clean_refuses_while_this_agy_session_is_on_the_project(fake_projects, on_branch, no_checkout, capsys,
                                                                monkeypatch):
    """Through the real writers: an Antigravity switch holds the project's files; its --clear lets clean go ahead."""
    on_branch("develop")
    _agy_env(monkeypatch)
    _manifest(fake_projects)
    assert cli.main(["project", "use", "alpha"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "use", "alpha"]) == 0          # already on it: the files are refreshed
    assert capsys.readouterr().out == (
        "OK this Antigravity session is already on alpha; generated files refreshed: 1 agent(s), 0 skill(s), "
        "0 MCP server(s), 0 plugin(s); the shared setting and other sessions are unchanged\n")
    assert cli.main(["project", "clean", "alpha"]) == 1
    assert capsys.readouterr().out.startswith("REFUSED nothing was removed: a session of alpha was active in the "
                                              "last 24 hours")
    assert _agent().is_file()
    assert cli.main(["project", "use", "--clear"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "clean", "alpha"]) == 0
    assert capsys.readouterr().out == "OK removed the generated files of alpha\n"
    assert not _agent().exists()
