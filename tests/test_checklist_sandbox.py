"""make_brain_sandbox.sh (checklist-pass skill), SIMP-D1-180 review finding 3: after the memory split a sandbox
copies every memory store that exists and repoints every project path: of its projects.yaml into the sandbox,
so no pass step can read or write a live store. Runs the script on a temp brain (a copy of src/, a venv wrapper
running this interpreter); nothing outside tmp_path is read or written."""
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".claude" / "skills" / "checklist-pass" / "make_brain_sandbox.sh"

needs_bash = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash") or not shutil.which("rsync"),
                                reason="the script is bash with rsync (macOS/Linux)")


def _db(path, marker):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE marker (what TEXT)")
    con.execute("INSERT INTO marker VALUES (?)", (marker,))
    con.commit()
    con.close()


def _marker(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("SELECT what FROM marker").fetchone()[0]
    finally:
        con.close()


@pytest.fixture
def temp_brain(tmp_path):
    brain = tmp_path / "brain"
    shutil.copytree(REPO / "src", brain / "src", ignore=shutil.ignore_patterns("__pycache__"))
    skill = brain / ".claude" / "skills" / "checklist-pass"
    skill.mkdir(parents=True)
    shutil.copy2(SCRIPT, skill / SCRIPT.name)
    (brain / "venv" / "bin").mkdir(parents=True)
    wrapper = brain / "venv" / "bin" / "python"
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    stores = {"combined": brain / "database" / "memory" / "memory.db", "brain": brain / "database" / "memory.db",
              "you": brain / "database" / "memory" / "you.db",
              "omega": brain / "database" / "memory" / "scopes" / "omega.db",
              "tickets": brain / "database" / "tickets.db"}
    for name, path in stores.items():
        _db(path, name)
    alpha, dash = tmp_path / "alpha", tmp_path / "dashboard"
    _db(alpha / "database" / "memory.db", "alpha memory")
    _db(alpha / "database" / "tickets.db", "alpha tickets")
    (alpha / "CLAUDE.md.ref").write_text("# alpha ref\n", encoding="utf-8")
    _db(dash / "database" / "memory.db", "dashboard memory")
    (brain / "projects.yaml").write_text(
        "machine: T9\nprojects:\n"
        f"  alpha:\n    path: {alpha.as_posix()}\n    ticket_prefix: ALPH\n    commit_db: true\n"
        f"  simplex_dashboard:\n    path: {dash.as_posix()}\n    ticket_prefix: DASH\n"
        f"  far:\n    path: {(tmp_path / 'elsewhere' / 'far').as_posix()}\n    ticket_prefix: FAR\n"
        f"  simplex_mind:\n    path: {brain.as_posix()}\n    ticket_prefix: SIMP\n", encoding="utf-8")
    return {"brain": brain, "stores": stores, "alpha": alpha, "dash": dash, "tmp": tmp_path}


def _make(temp_brain, k="1", extra=None):
    root = temp_brain["tmp"] / "sandboxes"
    script = temp_brain["brain"] / ".claude" / "skills" / "checklist-pass" / SCRIPT.name
    env = {k: v for k, v in os.environ.items() if k not in ("SIMPLEX_PROJECT", "CLAUDE_ENV_FILE")}
    env.update(extra or {})
    env["HOME"] = str(temp_brain["tmp"] / "home")
    res = subprocess.run(["bash", str(script), k, str(root)], capture_output=True, text=True, encoding="utf-8",
                         errors="replace", env=env, timeout=300)
    return res, root.resolve() / f"sb{k}"


@needs_bash
def test_the_sandbox_copies_every_memory_store_and_no_path_points_outside_it(temp_brain):
    live = {p: p.read_bytes() for p in list(temp_brain["stores"].values())
            + [temp_brain["alpha"] / "database" / "memory.db"]}
    res, sb = _make(temp_brain)
    assert res.returncode == 0, res.stdout + res.stderr
    assert f"sandbox 1 ready: {sb}" in res.stdout
    br = sb / "brain"
    for name, path in temp_brain["stores"].items():
        assert _marker(br / path.relative_to(temp_brain["brain"])) == name
    alpha = sb / "projects" / "alpha"
    assert _marker(alpha / "database" / "memory.db") == "alpha memory"
    assert _marker(alpha / "database" / "tickets.db") == "alpha tickets"
    assert (alpha / "CLAUDE.md.ref").read_text(encoding="utf-8") == "# alpha ref\n"
    paths = [line.split("path:", 1)[1].strip() for line in (br / "projects.yaml").read_text(encoding="utf-8").splitlines()
             if line.strip().startswith("path:")]
    assert len(paths) == 4
    outside = [p for p in paths if not os.path.realpath(p).startswith(str(sb) + os.sep)]
    assert outside == []
    assert dict(zip(("alpha", "simplex_dashboard", "far", "simplex_mind"), paths)) == {
        "alpha": alpha.as_posix(), "simplex_dashboard": (sb / "no-dashboard").as_posix(),
        "far": (sb / "projects" / "far").as_posix(), "simplex_mind": br.as_posix()}
    assert not (sb / "no-dashboard").exists()
    # the copy's own resolver names no store outside the sandbox
    probe = ("import sys; sys.path.insert(0, 'src/utils/agent_skills'); import project_resolver as r; "
             "print('\\n'.join(str(r.get_memory_db_path(n)) for n in ['you', 'simplex_mind', 'omega'] "
             "+ list(r.load_projects())))")
    out = subprocess.run([str(br / "venv" / "bin" / "python"), "-c", probe], cwd=br, capture_output=True, text=True,
                         encoding="utf-8", check=True).stdout.split()
    assert out and all(os.path.realpath(p).startswith(str(sb) + os.sep) for p in out), out
    assert {p: p.read_bytes() for p in live} == live                    # the live stores are only read


@needs_bash
def test_the_copys_dashboard_has_no_live_data_and_no_node_modules(temp_brain):
    """SIMP-D2-241: the runner is the brain's dashboard/ folder, so the copy carries it; its data/ (the live token
    and marks) and web/node_modules stay behind, and `simplex checklist marks` in the copy cannot reach the live
    runner."""
    dash = temp_brain["brain"] / "dashboard"
    (dash / "server").mkdir(parents=True)
    (dash / "server" / "checklist_steps.py").write_text("def steps(text):\n    return []\n", encoding="utf-8")
    (dash / "data" / "marks").mkdir(parents=True)
    (dash / "data" / "token").write_text("live-token\n", encoding="utf-8")
    (dash / "web" / "node_modules" / "pkg").mkdir(parents=True)
    (dash / "web" / "node_modules" / "pkg" / "index.js").write_text("x\n", encoding="utf-8")
    res, sb = _make(temp_brain, "3")
    assert res.returncode == 0, res.stdout + res.stderr
    copy = sb / "brain" / "dashboard"
    assert (copy / "server" / "checklist_steps.py").is_file()
    assert not (copy / "data").exists()
    assert not (copy / "web" / "node_modules").exists()
    assert (dash / "data" / "token").read_text(encoding="utf-8") == "live-token\n"
    assert "export SIMPLEX_DASHBOARD_PORT=9" in (sb / "env.sh").read_text(encoding="utf-8")


@needs_bash
def test_a_projects_yaml_shape_the_edit_misses_removes_the_sandbox(temp_brain):
    """Fail closed: a project path the line edit cannot repoint (here an inline mapping) keeps a live path, so
    the sandbox is removed instead of handed out."""
    yml = temp_brain["brain"] / "projects.yaml"
    yml.write_text(yml.read_text(encoding="utf-8") + f"  inline: {{path: {temp_brain['alpha'].as_posix()}}}\n",
                   encoding="utf-8")
    res, sb = _make(temp_brain, "2")
    assert res.returncode != 0
    assert "ERROR the copy's projects.yaml still names paths outside the sandbox: " in res.stderr, res.stderr
    assert f"{temp_brain['alpha'].as_posix()}/database/memory.db; sandbox removed" in res.stderr
    assert not sb.exists()


DROPPED = ("SIMPLEX_PROJECT", "CLAUDE_CODE_SESSION_ID", "CLAUDE_PID")


def test_the_sandbox_drops_the_tabs_variables_wherever_it_drops_simplex_project():
    """SIMP-D2-211: a sandbox step runs as in a plain terminal, not as the live tab: the
    session id would make the copy's resolver read the live session's stamp from the
    copied hooks.db, and the pid would let `simplex project use` write the live tab's
    switch. Every command that drops SIMPLEX_PROJECT drops both, and so does env.sh."""
    text = SCRIPT.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if "SIMPLEX_PROJECT" in ln and not ln.startswith("#")]
    assert len(lines) == 4
    assert "unset ANTHROPIC_API_KEY SIMPLEX_PROJECT CLAUDE_CODE_SESSION_ID CLAUDE_PID" in lines
    assert sum("env -u SIMPLEX_PROJECT -u CLAUDE_CODE_SESSION_ID -u CLAUDE_PID " in ln for ln in lines) == 3
    for doc in ("SKILL.md", "verifier-brief.md"):
        body = " ".join((SCRIPT.parent / doc).read_text(encoding="utf-8").split())
        assert "`SIMPLEX_PROJECT`, `CLAUDE_CODE_SESSION_ID` and `CLAUDE_PID`" in body, doc


@needs_bash
def test_env_sh_leaves_no_tab_variable_set(temp_brain):
    env_extra = {"CLAUDE_PID": "4321", "CLAUDE_CODE_SESSION_ID": "live-tab", "SIMPLEX_PROJECT": "alpha"}
    res, sb = _make(temp_brain, "3", env_extra)
    assert res.returncode == 0, res.stdout + res.stderr
    out = subprocess.run(["bash", "-c", f'source "{sb / "env.sh"}"; '
                          'printf "%s|%s|%s" "${CLAUDE_PID:-}" "${CLAUDE_CODE_SESSION_ID:-}" "${SIMPLEX_PROJECT:-}"'],
                         capture_output=True, text=True, env=dict(os.environ, **env_extra))
    assert out.stdout == "||"
