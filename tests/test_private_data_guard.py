"""Private data guard contract (SIMP-D2-220): a tool call that names a private folder of a
registered project (projects.yaml `private_paths`) is DENIED before it runs, so the user's
data never enters the conversation; every other call passes with no output. A crash in the
decision fails open with the degraded marker. Every path below is a string or a fake under
a temp folder: nothing is read from a real project."""
import contextlib
import io
import json
import shutil
import sqlite3
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

import private_data_guard as guard
import project_resolver
from memory import hook_state

AGENT_SKILLS = Path(guard.__file__).resolve().parent
ROOT = "H:\\projects\\alpha"
FOLDER = "H:\\projects\\alpha\\data"


@pytest.fixture
def env(monkeypatch):
    """One project `alpha` at ROOT with `data` private; the hook's cwd is elsewhere unless given."""
    state = {"projects": [{"name": "alpha", "path": ROOT, "private_paths": "data"}]}
    monkeypatch.setattr(guard, "_registered_projects", lambda: state["projects"])

    def run(tool, tool_input, cwd="H:\\elsewhere", payload=None):
        body = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": tool,
                "tool_input": tool_input, "cwd": cwd, **(payload or {})}
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(body).encode())))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = guard.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    return SimpleNamespace(run=run, state=state)


def _events():
    if not Path(hook_state.DB_PATH).exists():
        return []
    con = sqlite3.connect(hook_state.DB_PATH)
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='private_data_guard'").fetchall()
    con.close()
    return rows


def _assert_denied(result, tool):
    rc, out = result
    assert rc == 0
    marker = (f"[private-data-guard: refused {tool} - it names {Path(ROOT) / 'data'}, a private folder of "
              f"project alpha (projects.yaml private_paths). Work on fake data instead; the user's data "
              f"never enters the conversation.]")
    assert out == {"systemMessage": marker, "hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": marker}}


DENY = [
    ("Read", {"file_path": "H:\\projects\\alpha\\data\\cards.db"}, None),
    ("Read", {"file_path": "H:/projects/alpha/data"}, None),
    ("Grep", {"pattern": "x", "path": "/h/projects/alpha/data"}, None),
    ("Grep", {"pattern": "x", "path": ROOT, "glob": "data/*.csv"}, None),
    ("Glob", {"path": ROOT, "pattern": "data/**"}, None),
    ("Glob", {"pattern": "data/*.csv"}, ROOT),
    ("Glob", {"pattern": "H:/projects/alpha/data/*"}, None),
    ("Write", {"file_path": "H:\\projects\\alpha\\data\\new.csv", "content": "x"}, None),
    ("Edit", {"file_path": "H:/projects/alpha/data/sub/a.csv", "old_string": "a", "new_string": "b"}, None),
    ("MultiEdit", {"file_path": "H:/projects/alpha/data/a.csv", "edits": []}, None),
    ("NotebookEdit", {"notebook_path": "H:/projects/alpha/data/n.ipynb", "new_source": ""}, None),
    ("Read", {"file_path": "H:/projects/alpha/app/../data/cards.db"}, None),
    ("Read", {"file_path": "data/cards.db"}, ROOT),
    ("Read", {"file_path": "..\\data\\cards.db"}, ROOT + "\\app"),
    ("Bash", {"command": "cat /h/projects/alpha/data/x.csv"}, None),
    ("Bash", {"command": "cd /h/projects/alpha && ls data"}, None),
    ("Bash", {"command": "ls /h/projects/alpha/data"}, None),
    ("Bash", {"command": 'cat "/h/projects/alpha/data"/x.csv'}, None),
    ("Bash", {"command": "ls /cygdrive/h/projects/alpha/data | head"}, None),
    ("Bash", {"command": "ls ./data"}, ROOT),
    ("Bash", {"command": "ls data/x.csv"}, ROOT),
    ("Bash", {"command": "cat <data/x.csv"}, ROOT),
    ("Monitor", {"command": "tail -f /h/projects/alpha/data/log.txt"}, None),
    ("PowerShell", {"command": "Get-Content H:\\projects\\alpha\\data\\a.csv"}, None),
    ("PowerShell", {"command": "Set-Location H:\\projects\\alpha; Get-Content .\\data\\a.csv"}, None),
    ("PowerShell", {"command": "Set-Location -Path H:\\projects\\alpha; Get-Content data\\a.csv"}, None),
    # a doubled backslash, as inside a Python string literal
    ("Bash", {"command": "python -c \"open('H:\\\\projects\\\\alpha\\\\data\\\\cards.db')\""}, None),
    # a search run from inside the folder, with a pattern that has no literal head
    ("Glob", {"pattern": "*.csv"}, FOLDER),
    ("Grep", {"pattern": "x", "glob": "*.csv"}, FOLDER),
    # fix round 1: shell words, quoting honoured, resolved against every directory the command runs in
    ("Bash", {"command": "ls data"}, ROOT),
    ("Bash", {"command": 'ls "data"'}, ROOT),
    ("Bash", {"command": "cat 'data/x.csv'"}, ROOT),
    ("Bash", {"command": "pytest -k data"}, ROOT),  # a bare word equal to the folder: accepted over-refusal
    ("Bash", {"command": "cat ../alpha/data/x"}, "H:\\projects\\brain"),
    ("Bash", {"command": "cat alpha/data/x"}, "H:\\projects"),
    ("Bash", {"command": "cat /h/projects/alpha/./data/x"}, None),
    ("Bash", {"command": "ls /h/projects/alpha/data*"}, None),
    ("Bash", {"command": "ls da*"}, ROOT),
    ("Bash", {"command": "ls alpha/da*"}, "H:\\projects"),
    ("Bash", {"command": "cd data"}, ROOT),
    ("Bash", {"command": "cd sub && cat ../data/x"}, ROOT),
    ("Bash", {"command": "tar czf out.tgz --directory=data ."}, ROOT),
    ("Bash", {"command": "cat <<EOF\nsee data/x.csv\nEOF"}, ROOT),  # a heredoc body: accepted, errs safe
    ("Bash", {"command": "git commit -m \"moved H:\\projects\\alpha\\data\""}, None),  # accepted (I2)
    ("PowerShell", {"command": "Get-ChildItem H:\\projects\\alpha\\data,H:\\x"}, None),
    # fix round 2: no comment handling, so a `#` can never hide what follows it
    ("Bash", {"command": "grep '#' data/x.csv"}, ROOT),
    ("Bash", {"command": 'git commit -m "#12 fix" && cat data/x.csv'}, ROOT),
    ("Bash", {"command": "echo hi # note\n\ncat data/x.csv"}, ROOT),
    ("Bash", {"command": "make build  # data stays encrypted"}, ROOT),  # a comment's words: accepted, errs safe
    # the unbalanced-quote fallback strips quotes from each word's ends
    ("Bash", {"command": 'cat "data/x.csv" # it\'s'}, ROOT),
    ("Bash", {"command": 'cat "data/x.csv'}, ROOT),
    # accepted limits: an empty glob head read from the root, the comma split inside quotes
    ("Bash", {"command": "find . -path '*/tests/*'"}, ROOT),
    ("Bash", {"command": 'git commit -m "fix cards,data"'}, ROOT),
]


@pytest.mark.parametrize("tool,tool_input,cwd", DENY)
def test_a_call_naming_the_private_folder_is_denied(env, tool, tool_input, cwd):
    _assert_denied(env.run(tool, tool_input, cwd or "H:\\elsewhere"), tool)


def test_a_denial_is_logged(env):
    env.run("Bash", {"command": "cat /h/projects/alpha/data/x.csv"})
    assert _events() == [("fired", "Bash")]


PASS = [
    ("Read", {"file_path": "H:\\projects\\alpha\\app\\server.py"}, None),
    ("Read", {"file_path": "H:\\projects\\alpha\\database"}, None),
    ("Read", {"file_path": "H:\\projects\\alpha\\data_model.py"}, None),
    ("Bash", {"command": "cd /h/projects/alpha && git status"}, None),
    ("Bash", {"command": "ls app/data_model.py"}, ROOT),
    ("Bash", {"command": "ls tests/fixtures/data/x.csv"}, ROOT),
    ("Bash", {"command": "ls /h/projects/alpha/database"}, None),
    ("Bash", {"command": "ls data"}, "H:\\elsewhere"),
    ("Grep", {"pattern": "x", "path": ROOT}, None),
    ("Grep", {"pattern": "x", "path": ROOT, "glob": "*.csv"}, None),
    ("Glob", {"path": ROOT, "pattern": "**/*.py"}, None),
    ("Glob", {"path": ROOT, "pattern": "dat*/x"}, None),
    ("Glob", {"pattern": "app/**"}, ROOT),
    # fix round 1: quoted text is one word, not a path
    ("Bash", {"command": 'git commit -m "encrypt data at rest"'}, ROOT),
    ("Bash", {"command": 'git commit -m "see cd /h/projects/alpha" && echo data'}, None),
    ("Bash", {"command": "echo a#b && ls app"}, ROOT),
    ("Bash", {"command": "make build  # the app stays encrypted"}, ROOT),
    ("Bash", {"command": "ls data"}, ROOT + "\\app"),
    ("Bash", {"command": "cat ../alpha/app/x"}, "H:\\projects\\brain"),
    ("Bash", {"command": "ls src/*.py"}, ROOT),
    ("Bash", {"command": "ls *.py s*"}, ROOT),
    ("Bash", {"command": "git log --oneline https://example.com/x"}, ROOT),
    ("Bash", {"command": 'echo "unbalanced'}, ROOT),
    ("PowerShell", {"command": "Get-ChildItem H:\\projects\\alpha\\app,H:\\x"}, None),
]


@pytest.mark.parametrize("tool,tool_input,cwd", PASS)
def test_other_calls_pass_with_no_output(env, tool, tool_input, cwd):
    assert env.run(tool, tool_input, cwd or "H:\\elsewhere") == (0, None)
    assert _events() == []


@pytest.mark.parametrize("tool,tool_input", [
    ("Read", {"file_path": "H:\\projects\\alpha\\data\\cards.db"}),
    ("Bash", {"command": "cat /h/projects/alpha/data/x.csv"}),
])
def test_no_project_with_private_paths_passes_everything(env, tool, tool_input):
    env.state["projects"] = [{"name": "alpha", "path": ROOT, "private_paths": None},
                             {"name": "beta", "path": "H:\\projects\\beta"}]
    assert env.run(tool, tool_input) == (0, None)


@pytest.mark.parametrize("tool", ["Agent", "Skill", "WebFetch"])
def test_an_ungated_tool_passes(env, tool):
    assert env.run(tool, {"file_path": FOLDER}) == (0, None)


# ------------------------------------------------------------------ private_paths forms

def test_the_list_form(env):
    env.state["projects"] = [{"name": "alpha", "path": ROOT, "private_paths": ["secrets", "data"]}]
    _assert_denied(env.run("Read", {"file_path": FOLDER + "\\a.csv"}), "Read")
    assert env.run("Read", {"file_path": ROOT + "\\secrets\\k"})[1]["hookSpecificOutput"][
        "permissionDecision"] == "deny"


def test_the_comma_form(env):
    env.state["projects"] = [{"name": "alpha", "path": ROOT, "private_paths": "secrets, data,,"}]
    _assert_denied(env.run("Read", {"file_path": FOLDER + "\\a.csv"}), "Read")
    assert env.run("Read", {"file_path": ROOT + "\\secrets\\k"})[1]["hookSpecificOutput"][
        "permissionDecision"] == "deny"
    # the empty items do not make the whole project private
    assert env.run("Read", {"file_path": ROOT + "\\app\\server.py"}) == (0, None)


def test_an_absolute_item_is_taken_as_is(env):
    env.state["projects"] = [{"name": "alpha", "path": ROOT, "private_paths": ["H:\\vault"]}]
    rc, out = env.run("Read", {"file_path": "/h/vault/a.csv"})
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "it names H:\\vault, a private folder of project alpha" in out["systemMessage"]


def test_a_nested_item_is_matched_relatively(env):
    env.state["projects"] = [{"name": "alpha", "path": ROOT, "private_paths": "store/private"}]
    assert env.run("Bash", {"command": "cat store/private/a.csv"}, ROOT)[1] is not None
    assert env.run("Bash", {"command": "ls store/public"}, ROOT) == (0, None)


def test_the_home_forms_are_expanded(env, monkeypatch, tmp_path):
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    env.state["projects"] = [{"name": "alpha", "path": str(home / "proj"), "private_paths": "data"}]
    for command in ("cat ~/proj/data/a.csv", "cat $HOME/proj/data/a.csv", "cat ${HOME}/proj/data"):
        assert env.run("Bash", {"command": command})[1] is not None, command
    assert env.run("Read", {"file_path": "~/proj/data/a.csv"})[1] is not None


# ------------------------------------------------------------------ case

def test_case_is_folded_on_windows_only(env, monkeypatch):
    monkeypatch.setattr(guard, "_WINDOWS", True)
    assert env.run("Read", {"file_path": "h:\\Projects\\ALPHA\\Data\\cards.db"})[1] is not None
    assert env.run("Bash", {"command": "cat /h/PROJECTS/alpha/DATA/x"})[1] is not None
    monkeypatch.setattr(guard, "_WINDOWS", False)
    assert env.run("Read", {"file_path": "h:\\Projects\\ALPHA\\Data\\cards.db"}) == (0, None)
    assert env.run("Bash", {"command": "cat /h/PROJECTS/alpha/DATA/x"}) == (0, None)


def test_the_drive_letter_is_never_case_sensitive(env, monkeypatch):
    monkeypatch.setattr(guard, "_WINDOWS", False)
    assert env.run("Read", {"file_path": "h:/projects/alpha/data/x"})[1] is not None


# ------------------------------------------------------------------ fail open

def test_a_broken_decision_is_degraded_and_exits_zero(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("forced")
    monkeypatch.setattr(guard, "evaluate", boom)
    rc, out = env.run("Read", {"file_path": FOLDER})
    assert rc == 0
    assert out == {"systemMessage": "[private-data-guard degraded: RuntimeError - run doctor.py]"}
    assert _events() == [("degraded", "RuntimeError")]


def test_a_broken_projects_read_is_degraded(env, monkeypatch):
    def boom():
        raise ValueError("bad yaml")
    monkeypatch.setattr(guard, "_registered_projects", boom)
    assert env.run("Bash", {"command": "ls"}) == (
        0, {"systemMessage": "[private-data-guard degraded: ValueError - run doctor.py]"})


@pytest.mark.parametrize("raw", [b"not json", b"[1, 2]", b""])
def test_unparseable_payload_fails_open(monkeypatch, raw):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(raw)))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert guard.main() == 0
    assert buf.getvalue() == ""


# ------------------------------------------------------------------ projects.yaml

def test_projects_yaml_carries_private_paths(tmp_path, monkeypatch):
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text(textwrap.dedent("""\
        machine: T9
        projects:
          alpha:
            path: /x/alpha
            private_paths: data, secrets
          beta:
            path: /x/beta
            private_paths:
              - data
    """), encoding="utf-8")
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    projects = project_resolver.load_projects()
    assert projects["alpha"]["private_paths"] == "data, secrets"
    assert projects["beta"]["private_paths"] == ["data"]


def test_the_fallback_parser_keeps_the_string(monkeypatch):
    monkeypatch.setattr(project_resolver, "yaml", None)
    data = project_resolver._parse_yaml("projects:\n  alpha:\n    path: /x\n    private_paths: data, keys\n")
    assert data["projects"]["alpha"]["private_paths"] == "data, keys"


def test_the_fallback_parser_reads_the_block_list(monkeypatch):
    """Without PyYAML the block list form must not switch the guard off (re-check 1, Minor 2)."""
    monkeypatch.setattr(project_resolver, "yaml", None)
    text = ("machine: T9\nprojects:\n  alpha:\n    path: /srv/alpha\n    private_paths:\n      - data\n"
            "      - 'H:\\vault'\n    ticket_prefix: ALPH\n  beta:\n    path: /srv/beta\n")
    projects = project_resolver._parse_yaml(text)["projects"]
    assert projects["alpha"] == {"path": "/srv/alpha", "private_paths": ["data", "H:\\vault"],
                                 "ticket_prefix": "ALPH"}
    assert projects["beta"] == {"path": "/srv/beta"}
    folders = guard.private_folders([{"name": "alpha", **projects["alpha"]}])
    assert [f["folder"] for f in folders] == ["/srv/alpha/data", "h:/vault"]


def test_the_fallback_parser_reads_the_inline_list(monkeypatch):
    """Without PyYAML the inline list form must not switch the guard off (review Minor 2)."""
    monkeypatch.setattr(project_resolver, "yaml", None)
    text = "projects:\n  alpha:\n    path: /srv/alpha\n    private_paths: [data, 'exports']\n"
    entry = project_resolver._parse_yaml(text)["projects"]["alpha"]
    assert entry["private_paths"] == ["data", "exports"]
    folders = guard.private_folders([{"name": "alpha", **entry}])
    assert [f["folder"] for f in folders] == ["/srv/alpha/data", "/srv/alpha/exports"]


def test_no_private_paths_text_skips_yaml(tmp_path, monkeypatch):
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text("projects:\n  alpha:\n    path: /x\n", encoding="utf-8")
    monkeypatch.setattr(guard, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(project_resolver, "load_projects", lambda *a, **k: pytest.fail("yaml was loaded"))
    assert guard._registered_projects() == []
    monkeypatch.setattr(guard, "_PROJECTS_YAML", tmp_path / "missing.yaml")
    assert guard._registered_projects() == []


# ------------------------------------------------------------------ the way the harness runs it

def _hook_tree(tmp_path, projects_yaml: str) -> Path:
    """The guard and what it imports, copied into a fake brain with its own projects.yaml
    and database/: run by path, the script reads and writes only there."""
    brain = tmp_path / "brain"
    skills = brain / "src" / "utils" / "agent_skills"
    (skills / "memory").mkdir(parents=True)
    (brain / "database").mkdir()
    for name in ("private_data_guard.py", "project_resolver.py", "_common.py"):
        shutil.copy(AGENT_SKILLS / name, skills / name)
    shutil.copy(AGENT_SKILLS / "memory" / "hook_state.py", skills / "memory" / "hook_state.py")
    (skills / "memory" / "__init__.py").write_text("", encoding="utf-8")
    (brain / "projects.yaml").write_text(projects_yaml, encoding="utf-8")
    return skills / "private_data_guard.py"


def _run_script(script: Path, payload: dict):
    return subprocess.run([sys.executable, str(script)], input=json.dumps(payload), capture_output=True,
                          text=True, encoding="utf-8", timeout=60)


def test_run_by_path_denies_and_passes(tmp_path):
    proj = tmp_path / "alpha"
    script = _hook_tree(tmp_path, textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {proj.as_posix()}
            private_paths: data
    """))
    base = {"session_id": "s1", "hook_event_name": "PreToolUse", "cwd": str(proj)}
    out = _run_script(script, {**base, "tool_name": "Read", "tool_input": {"file_path": str(proj / "data" / "a")}})
    assert out.returncode == 0, out.stderr
    decision = json.loads(out.stdout)
    assert decision["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert decision["systemMessage"].startswith("[private-data-guard: refused Read - it names ")
    assert "degraded" not in decision["systemMessage"]
    out = _run_script(script, {**base, "tool_name": "Bash", "tool_input": {"command": "ls ./data"}})
    assert json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    out = _run_script(script, {**base, "tool_name": "Bash", "tool_input": {"command": "git status"}})
    assert (out.returncode, out.stdout, out.stderr) == (0, "", "")
    con = sqlite3.connect(script.parents[3] / "database" / "hooks.db")
    rows = con.execute("SELECT outcome FROM hook_events WHERE hook='private_data_guard'").fetchall()
    con.close()
    assert rows == [("fired",), ("fired",)]


def test_run_by_path_with_no_private_paths_is_silent(tmp_path):
    script = _hook_tree(tmp_path, "machine: T9\nprojects:\n  alpha:\n    path: /x/alpha\n")
    out = _run_script(script, {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Read",
                               "tool_input": {"file_path": "/x/alpha/data/a"}, "cwd": "/x/alpha"})
    assert (out.returncode, out.stdout, out.stderr) == (0, "", "")
    assert not (script.parents[3] / "database" / "hooks.db").exists()


def test_doctor_requires_the_registration(tmp_path):
    import doctor
    root = tmp_path / "brainroot"
    (root / ".claude").mkdir(parents=True)
    names = ("session_digest.py protocol_gate.py conversation_ingest.py pretooluse_gate.py push_guard.py "
             "pip_guard.py rm_guard.py memory_recall.py evidence_capture.py verification_stop.py agent_guard.py "
             "doctor_stop.py rule_guard.py quick_loop_guard.py")
    settings = root / ".claude" / "settings.json"
    settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": names}]}]}}), encoding="utf-8")
    res = doctor.check_hooks(root)
    assert res["level"] == doctor.FAIL and res["detail"] == "not registered: private_data_guard.py"
    settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": names + " private_data_guard.py"}]}]}}),
                        encoding="utf-8")
    res = doctor.check_hooks(root)
    assert res["level"] == doctor.OK and "private-data-guard" in res["detail"]
