"""Shared fixtures: isolate every test from the real projects.yaml, git branch,
and live databases. No test may touch database/ or the user's projects."""
import os
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src" / "utils" / "agent_skills"))
sys.path.insert(0, str(REPO_ROOT / "src"))  # simplex_cli, importable uninstalled

import project_resolver  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_live_dbs(tmp_path, monkeypatch):
    """Every test runs against temp memory.db / hooks.db / conversation_history.db
    paths (SIMP-D2-113).
    A test that reaches the live DBs through an unstubbed code path creates them
    on a bare checkout, and doctor then classifies the CI checkout as lost-config
    instead of fresh-clone. Both module spellings are redirected: `memory.hook_state`
    (package import) and `hook_state` (the top-level fallback ticket_db uses)."""
    from memory import memory_db, hook_state
    # Claude Code sets this in its Bash tool; memory_write's recall-miss detection
    # keys on it, so a run inside a session must not differ from CI (SIMP-L3-030).
    # Tests that need it set it themselves.
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    # The active-project setting, its shell export and the session pin (SIMP-D1-121):
    # a machine with active_project set in its live database/config.json, or a shell
    # that exports SIMPLEX_PROJECT, must run the suite exactly as CI does.
    monkeypatch.delenv("SIMPLEX_PROJECT", raising=False)
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    monkeypatch.setattr(project_resolver, "_CONFIG_JSON", tmp_path / "isolated-config" / "config.json")
    monkeypatch.setattr(project_resolver, "_session_id", None)
    monkeypatch.setattr(project_resolver, "_stamp_cache", ...)
    monkeypatch.setattr(project_resolver, "_warned", set())
    monkeypatch.setattr(project_resolver, "_no_stamp_logged", False)
    # conversation_history.db too (SIMP-D1-079): conversation_ingest and conversation_read
    # import the bare `conversation_db`, a second module object with its own DB_PATH, and a
    # test that redirects only one of the two writes to the live database.
    from conversation import conversation_db, conversation_ingest  # noqa: F401 (loads the bare twin)
    for mod in (conversation_db, sys.modules.get("conversation_db")):
        if mod is not None:
            monkeypatch.setattr(mod, "DB_PATH", tmp_path / "isolated-conversation_history.db")
    monkeypatch.setattr(memory_db, "DB_PATH", tmp_path / "isolated-memory.db")
    monkeypatch.setattr(memory_db, "_schema_ready", False)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "isolated-hooks.db")
    for name in ("memory_db", "hook_state"):
        mod = sys.modules.get(name)
        if mod is not None and mod is not memory_db and mod is not hook_state:
            monkeypatch.setattr(mod, "DB_PATH", tmp_path / f"isolated-{name}.db", raising=False)
            if hasattr(mod, "_schema_ready"):
                monkeypatch.setattr(mod, "_schema_ready", False)


@pytest.fixture(scope="session", autouse=True)
def _no_fsmonitor_daemons():
    """Every git the suite runs sees core.fsmonitor=false (SIMP-D2-129). With it
    on in a system/global gitconfig, each temp repo a test creates starts a
    detached fsmonitor daemon that outlives the repo: 1,406 (~5.3 GB) on D2 by
    2026-09-25. GIT_CONFIG_COUNT entries beat every config file, and subprocesses
    inherit os.environ; an already-set count is appended to, not replaced."""
    mp = pytest.MonkeyPatch()
    n = int(os.environ.get("GIT_CONFIG_COUNT", "0") or 0)
    mp.setenv(f"GIT_CONFIG_KEY_{n}", "core.fsmonitor")
    mp.setenv(f"GIT_CONFIG_VALUE_{n}", "false")
    mp.setenv("GIT_CONFIG_COUNT", str(n + 1))
    yield
    mp.undo()


def _live_db_files():
    return sorted(str(p.relative_to(REPO_ROOT)) for p in (REPO_ROOT / "database").rglob("*.db"))


@pytest.fixture(scope="session", autouse=True)
def _no_new_live_dbs():
    """Fail the run if any test created a database file under database/ (SIMP-D2-113).
    Existing files are fine (a developer checkout has them); a NEW one is a leak that
    only shows on a bare checkout — CI's doctor step."""
    before = _live_db_files()
    yield
    leaked = sorted(set(_live_db_files()) - set(before))
    assert not leaked, f"tests created live database files: {leaked}"


@pytest.fixture
def fake_projects(tmp_path, monkeypatch):
    """Point project_resolver at a temp projects.yaml with one project (+ machine id)
    and a temp 'repo root' so the brain-DB fallback lands in tmp too."""
    proj_dir = tmp_path / "proj_alpha"
    (proj_dir / "database").mkdir(parents=True)
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {proj_dir}
            ref_file: CLAUDE.md.ref
            ticket_prefix: ALPH
            branch: alpha-branch
    """))
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(project_resolver, "_REPO_ROOT", tmp_path)
    # Reset process-lifetime caches
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    monkeypatch.setattr(project_resolver, "_machine_cache", ...)
    monkeypatch.setattr(project_resolver, "_branch_cache", ...)
    return {"root": tmp_path, "proj_dir": proj_dir, "yaml": yaml_path}


@pytest.fixture
def on_branch(monkeypatch):
    """Force the resolver's view of the current git branch."""
    def _set(branch):
        monkeypatch.setattr(project_resolver, "_branch_cache", branch)
    return _set


@pytest.fixture
def fake_repo(tmp_path):
    """Build a temp brain-repo root with selectable state, for doctor/digest
    tests. Returns a builder: fake_repo(config=..., dbs=..., projects_yaml=...)."""
    import sqlite3

    def _build(config=None, dbs=(), projects_yaml=False):
        root = tmp_path / "brain"
        (root / "database" / "memory").mkdir(parents=True, exist_ok=True)
        if config is not None:
            (root / "database" / "config.json").write_text(
                __import__("json").dumps(config), encoding="utf-8")
        for db in dbs:  # relative paths like "database/memory/memory.db"
            path = root / db
            path.parent.mkdir(parents=True, exist_ok=True)
            sqlite3.connect(path).close()  # valid empty sqlite file
        if projects_yaml:
            (root / "projects.yaml").write_text("machine: T9\nprojects:\n", encoding="utf-8")
        return root

    return _build


@pytest.fixture
def mem_db(tmp_path, monkeypatch):
    """Point memory_db at a temp database file."""
    from memory import memory_db
    monkeypatch.setattr(memory_db, "DB_PATH", tmp_path / "memory.db")
    monkeypatch.setattr(memory_db, "_schema_ready", False)
    return memory_db
