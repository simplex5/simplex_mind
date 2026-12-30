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
    # Claude Code also sets CLAUDE_PID (its own process id) for shell commands and hooks;
    # the SessionStart trace reads it (SIMP-D2-211). Tests that need it set it themselves.
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    # A Hermes terminal sets HERMES_SESSION_ID; the resolver then answers from that
    # session's record alone (SIMP-D1-260). Tests that need it set it themselves.
    monkeypatch.delenv("HERMES_SESSION_ID", raising=False)
    # Antigravity CLI sets ANTIGRAVITY_CONVERSATION_ID (and subagents also get
    # ANTIGRAVITY_ROOT_CONVERSATION_ID); hook_state and project_resolver read
    # them, so tests must never inherit the host conversation ids (SIMP-D2-285, SIMP-D1-341).
    monkeypatch.delenv("ANTIGRAVITY_CONVERSATION_ID", raising=False)
    monkeypatch.delenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", raising=False)
    monkeypatch.delenv("ANTIGRAVITY_LS_ADDRESS", raising=False)
    monkeypatch.delenv("ANTIGRAVITY_CSRF_TOKEN", raising=False)
    monkeypatch.delenv("ANTIGRAVITY_TRAJECTORY_ID", raising=False)
    monkeypatch.delenv("ANTIGRAVITY_SOURCE_METADATA", raising=False)
    # Isolate HERMES_HOME so no test ever reads ~/.hermes (SIMP-D1-319).
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "isolated-hermes"))
    # The active-project setting, its shell export and the session pin (SIMP-D1-121):
    # a machine with active_project set in its live database/config.json, or a shell
    # that exports SIMPLEX_PROJECT, must run the suite exactly as CI does. Every other
    # inherited SIMPLEX_* variable goes too: the project relay hands hooks its whole
    # environment, and a SIMPLEX_MIND_ROOT exported for simplex_dashboard failed
    # test_input_and_environment's exact env check (SIMP-D2-204).
    for name in [n for n in os.environ if n.startswith("SIMPLEX_")]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    monkeypatch.setattr(project_resolver, "_CONFIG_JSON", tmp_path / "isolated-config" / "config.json")
    monkeypatch.setattr(project_resolver, "_session_id", None)
    monkeypatch.setattr(project_resolver, "_stamp_cache", ...)
    monkeypatch.setattr(project_resolver, "_warned", set())
    monkeypatch.setattr(project_resolver, "_no_stamp_logged", False)
    monkeypatch.setattr(project_resolver, "_no_hermes_logged", False)
    monkeypatch.setattr(project_resolver, "_no_agy_logged", False)
    # Memory ids embed the machine id (SIMP-D1-180): every test mints under T9,
    # whatever this machine's projects.yaml says or whether it has one (CI has
    # none). fake_projects resets the cache and reads T9 from its own yaml.
    monkeypatch.setattr(project_resolver, "_machine_cache", "T9")
    # conversation_history.db too (SIMP-D1-079): conversation_ingest and conversation_read
    # import the bare `conversation_db`, a second module object with its own DB_PATH, and a
    # test that redirects only one of the two writes to the live database.
    from conversation import conversation_db, conversation_ingest  # noqa: F401 (loads the bare twin)
    for mod in (conversation_db, sys.modules.get("conversation_db")):
        if mod is not None:
            monkeypatch.setattr(mod, "DB_PATH", tmp_path / "isolated-conversation_history.db")
    import file_index
    for mod in (
        file_index,
        sys.modules.get("utils.agent_skills.file_index"),
        sys.modules.get("src.utils.agent_skills.file_index"),
    ):
        if mod is not None:
            monkeypatch.setattr(mod, "DB_PATH", tmp_path / "isolated-file_index.db")
    monkeypatch.setattr(memory_db, "DB_PATH", tmp_path / "isolated-memory.db")
    monkeypatch.setattr(memory_db, "_schema_ready", False)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "isolated-hooks.db")
    # Never walk /proc (or Win32 Toolhelp32) to a live outer interactive `agy`
    # tab during function tests (SIMP-D1-348); _isolate_session_env sets
    # SIMPLEX_AGY_NO_TAB=1 for session fixtures, while _isolate_live_dbs strips
    # all SIMPLEX_* vars so project_relay exact-env tests stay clean.
    monkeypatch.setattr(hook_state, "_find_agy_ancestor", lambda: None)
    # The project relay's live paths (SIMP-D2-177): the fast stamp read (the same temp
    # hooks.db), the generation record, the relay's own config.json read (the same temp
    # config.json) and the state folders it creates under database/relay-state/.
    from project_relay import claude_code, core, fastcheck, generated
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(tmp_path / "isolated-hooks.db"))
    monkeypatch.setattr(generated, "GENERATED_JSON", tmp_path / "isolated-generated.json")
    monkeypatch.setattr(claude_code, "CONFIG_JSON", str(tmp_path / "isolated-config" / "config.json"))
    monkeypatch.setattr(core, "STATE_ROOT", tmp_path / "isolated-relay-state")
    # The generator's outputs (SIMP-D2-179): .claude/agents|skills, .mcp.json and
    # settings.local.json under a temp brain folder, ~/.claude.json and ~/.claude/skills
    # under a temp home; its record is generated.GENERATED_JSON above.
    from project_relay import generator
    monkeypatch.setattr(generator, "BRAIN_ROOT", tmp_path / "isolated-brain")
    monkeypatch.setattr(generator, "HOME", tmp_path / "isolated-home")
    for name in ("memory_db", "hook_state"):
        mod = sys.modules.get(name)
        if mod is not None and mod is not memory_db and mod is not hook_state:
            monkeypatch.setattr(mod, "DB_PATH", tmp_path / f"isolated-{name}.db", raising=False)
            if hasattr(mod, "_schema_ready"):
                monkeypatch.setattr(mod, "_schema_ready", False)
            if name == "hook_state" and hasattr(mod, "_find_agy_ancestor"):
                monkeypatch.setattr(mod, "_find_agy_ancestor", lambda: None)
    if os.environ.get(SCOPED_SWITCH) == "1":
        _require_scoped_connections(monkeypatch)


# SIMP-D1-180 piece 3b: with TEST_MEMORY_NEEDS_SCOPE=1 the whole suite runs
# under the split layout's rule for every caller outside memory_db (and outside
# the tests' own fixtures): memory_db.get_connection() with no scope raises
# RuntimeError, as it does in the split layout, in either layout. A module
# that still opens memory without naming a store fails its tests.
SCOPED_SWITCH = "TEST_MEMORY_NEEDS_SCOPE"
_TESTS_DIR = Path(__file__).resolve().parent


def _require_scoped_connections(monkeypatch):
    memory_dbs = [m for name, m in list(sys.modules.items())
                  if m is not None and (name == "memory_db" or name.endswith(".memory_db"))
                  and hasattr(m, "get_connection") and hasattr(m, "read_scopes")]
    own = {Path(m.__file__).resolve() for m in memory_dbs}
    originals = {id(m.get_connection): m.get_connection for m in memory_dbs}

    def strict_for(real):
        def get_connection(scope=None, create=False):
            if scope is None:
                caller = Path(sys._getframe(1).f_code.co_filename).resolve()
                if caller not in own and _TESTS_DIR not in caller.parents:
                    raise RuntimeError(f"{SCOPED_SWITCH}: memory_db.get_connection() without a scope from {caller}")
            return real(scope, create)
        return get_connection

    for name, mod in list(sys.modules.items()):
        real = getattr(mod, "get_connection", None) if mod is not None else None
        if real is not None and id(real) in originals:
            monkeypatch.setattr(mod, "get_connection", strict_for(originals[id(real)]))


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


@pytest.fixture(scope="session", autouse=True)
def _isolate_session_env(tmp_path_factory):
    """Module/session-scoped fixtures (e.g. test_agent_bench.template) run before
    function-scoped _isolate_live_dbs, so strip live session/project env vars and
    isolate HERMES_HOME for the whole pytest session too (SIMP-D1-319)."""
    mp = pytest.MonkeyPatch()
    for key in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_PID", "HERMES_SESSION_ID",
                "ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_ROOT_CONVERSATION_ID",
                "ANTIGRAVITY_LS_ADDRESS", "ANTIGRAVITY_CSRF_TOKEN",
                "ANTIGRAVITY_TRAJECTORY_ID", "ANTIGRAVITY_SOURCE_METADATA",
                "CLAUDE_ENV_FILE"):
        mp.delenv(key, raising=False)
    for name in [n for n in os.environ if n.startswith("SIMPLEX_")]:
        mp.delenv(name, raising=False)
    mp.setenv("SIMPLEX_AGY_NO_TAB", "1")
    mp.setenv("HERMES_HOME", str(tmp_path_factory.mktemp("isolated-hermes-session")))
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


# ── SIMP-D2-177: the hooks' fast exit, run the way the hook runs ─────────────

_FAST_PROBE = """
import io, json, runpy, sys
from pathlib import Path
agent_skills, hooks_db, generated_json, hook_file, tool = sys.argv[1:6]
HEAVY = ("memory", "hook_state", "project_resolver", "yaml", "_common", "fastembed")
tried = []

class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in HEAVY:
            tried.append(name)
            raise ImportError("blocked by the probe: " + name)
        return None

sys.path.insert(0, agent_skills)
from project_relay import fastcheck, generated
fastcheck.HOOKS_DB = hooks_db
generated.GENERATED_JSON = Path(generated_json)
loaded = [m for m in HEAVY if m in sys.modules]
sys.meta_path.insert(0, Block())
sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps({
    "session_id": "probe", "hook_event_name": "PreToolUse", "tool_name": tool,
    "tool_input": {"path": "Assets/A.cs"}, "tool_response": {}}).encode()))
rc = None
try:
    runpy.run_path(hook_file, run_name="__main__")
except SystemExit as e:
    rc = e.code
except ImportError:
    rc = "blocked"
loaded += [m for m in HEAVY if m in sys.modules]
sys.stdout.write(json.dumps({"rc": rc, "loaded": loaded, "tried": tried}))
"""


def _run_fast_probe(tmp_path, hook_file, tool, stamp, record_data=None):
    """Run the hook file as the hook runs (a fresh interpreter, __main__) with
    hooks.db and the generation record in tmp_path; every import of a heavy
    module is recorded and refused, so the probe never reaches the live DBs.
    stamp: a project name, "" (a stamp without a project) or None (no hooks.db).
    record_data: the generation record's content (default: alpha's one edit tool,
    alpha not generated)."""
    import json
    import subprocess
    from memory import hook_state
    hooks_db = tmp_path / "probe-hooks.db"
    if stamp is not None:                       # the stamp written the way SessionStart writes it
        saved = hook_state.DB_PATH
        hook_state.DB_PATH = hooks_db
        try:
            hook_state.stamp_session_start("probe", "2026-10-20 10:00:00", project=stamp or None)
        finally:
            hook_state.DB_PATH = saved
    record = tmp_path / "probe-generated.json"
    if record_data is None:
        record_data = {"version": 1, "projects": {"alpha": {"edit_tools": ["mcp__Foo__write_thing"]}}}
    record.write_text(json.dumps(record_data), encoding="utf-8")
    out = subprocess.run([sys.executable, "-c", _FAST_PROBE, str(REPO_ROOT / "src" / "utils" / "agent_skills"),
                          str(hooks_db), str(record), str(hook_file), tool],
                         capture_output=True, text=True, timeout=60)
    assert out.stdout.startswith("{"), out.stdout + out.stderr
    return json.loads(out.stdout)


@pytest.fixture
def fast_probe(tmp_path):
    """fast_probe(hook_file, tool, stamp) -> {"rc", "loaded", "tried"}: the hook
    file run as __main__ in a fresh interpreter (see _run_fast_probe)."""
    return lambda hook_file, tool, stamp, record=None: _run_fast_probe(tmp_path, hook_file, tool, stamp, record)
