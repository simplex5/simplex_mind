"""A live server per test: port 0 on 127.0.0.1, in a thread, with a temporary data/ and web/dist.

A test never touches the repo's data/ or web/dist.
"""

import http.client
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

import pytest

from server import routes  # noqa: F401 - registers /api/health and /api/projects
from server.__main__ import build_server, parse_args
from server.app import DashboardServer

SECRET = "SECRET-OUTSIDE-DIST"


@dataclass
class Response:
    status: int
    headers: http.client.HTTPMessage
    body: bytes

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")


class Live:
    def __init__(self, server: DashboardServer, data_dir: Path, dist_dir: Path):
        self.server = server
        self.data_dir = data_dir
        self.dist_dir = dist_dir
        self.secret = SECRET  # the content of every file planted outside dist

    @property
    def port(self) -> int:
        return self.server.port

    @property
    def token(self) -> str:
        return self.server.token

    def request(self, method: str, path: str, headers: dict | None = None, body: bytes | None = None,
                token: bool = True) -> Response:
        """Send `path` raw (no normalising), Host 127.0.0.1:<port> unless headers name one.

        token=True adds `X-SM-Token: <token>` unless headers already carry an X-SM-Token (any case).
        """
        hdrs = dict(headers or {})
        if token and not any(k.lower() == "x-sm-token" for k in hdrs):
            hdrs["X-SM-Token"] = self.token
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=hdrs)
            res = conn.getresponse()
            return Response(res.status, res.headers, res.read())
        finally:
            conn.close()


def make_dist(root: Path) -> Path:
    """A fake build under root/web/dist, with secret files beside and above it."""
    dist = root / "web" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!DOCTYPE html><div id=root></div>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (dist / "assets" / "app.css").write_text("body{}")
    (dist / "assets" / "font.woff2").write_bytes(b"wOF2")
    (dist / "assets" / "mark.svg").write_text("<svg/>")
    (root / "web" / "CLAUDE.md.ref").write_text(SECRET)
    (root / "CLAUDE.md.ref").write_text(SECRET)
    (root / "secret").write_text(SECRET)
    return dist


@pytest.fixture
def start(tmp_path):
    """start(argv=None, dist=True) -> Live; every server started is shut down after the test."""
    started: list[DashboardServer] = []

    def _start(argv: list[str] | None = None, dist: bool = True) -> Live:
        data_dir = tmp_path / "data"
        dist_dir = make_dist(tmp_path) if dist and not (tmp_path / "web").exists() else tmp_path / "web" / "dist"
        server = build_server(parse_args(["--port", "0", *(argv or [])]), data_dir=data_dir, dist_dir=dist_dir)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        started.append(server)
        return Live(server, data_dir, dist_dir)

    yield _start
    for server in started:
        server.shutdown()
        server.server_close()


@pytest.fixture
def live(start) -> Live:
    return start()


# -- a temporary brain (DASH-D1-003): the brain's code, imported from the real simplex_mind
# checkout through server/brain.py (read only), with every data path it would use pointed
# into tmp. No test reaches the live projects.yaml, a live tickets.db, memory.db or hooks.db.

BRAIN_MODULES = ("project_resolver", "checklist_audit", "tickets.ticket_db", "memory.memory_db",
                 "memory.hook_state", "memory.memory_tree", "memory.memory_recall", "memory.session_digest",
                 "agent_usage")
# Module objects that hold a live database path, under every name the brain loads them by. The bare
# names are imported lazily by brain code (ticket_db._log_closure_guard runs `import hook_state`,
# memory_tree._conversation_modules() `import conversation_db`), so the fixture loads them first and
# redirects them with the rest; a later lazy import then finds the redirected module in sys.modules.
# agent_usage (server/spend.py) reads conversation_history.db through `conversation.conversation_db`.
DB_MODULES = {"memory.memory_db": "memory/memory.db", "memory_db": "memory/memory.db",
              "memory.hook_state": "hooks.db", "hook_state": "hooks.db",
              "conversation_db": "conversation_history.db", "conversation.conversation_db": "conversation_history.db"}
DB_FILES = {"/memory/memory_db.py": "memory/memory.db", "/memory/hook_state.py": "hooks.db",
            "/conversation/conversation_db.py": "conversation_history.db"}


def _git(cwd: Path, *args: str) -> str:
    import subprocess
    res = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "user.name=t", "-c", "user.email=t@t",
                          "-c", "commit.gpgsign=false", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return res.stdout.strip()


@dataclass
class TmpBrain:
    root: Path                 # stands in for the simplex_mind checkout: projects.yaml, database/
    projects_yaml: Path
    modules: dict              # import name -> module, as the routes import them

    def git(self, cwd: Path, *args: str) -> str:
        return _git(cwd, *args)


@pytest.fixture
def tmp_brain(tmp_path, monkeypatch) -> TmpBrain:
    """tmp_brain.root holds projects.yaml (empty: the test writes its projects there) and database/.

    The root is a git repo on branch `alpha-branch`, so get_active_project() runs its real git
    call. memory_db.DB_PATH, hook_state.DB_PATH, conversation_db.DB_PATH, the digest's two queue
    files and the brain's own tickets.db all land under root/database/, on every copy of each module
    (DB_MODULES names them, bare and package spellings, loaded here before brain code can).
    """
    import importlib
    import sys

    from server import brain
    brain.ensure_importable()
    modules = {name: importlib.import_module(name) for name in BRAIN_MODULES}
    monkeypatch.syspath_prepend(str(brain.AGENT_SKILLS / "memory"))   # the folder ticket_db adds for its import
    for bare in ("hook_state", "memory_db"):
        importlib.import_module(bare)
    modules["memory.memory_tree"]._conversation_modules()             # the brain's own route to conversation_db
    root = tmp_path / "brain"
    (root / "database" / "memory").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "alpha-branch")
    projects_yaml = root / "projects.yaml"
    projects_yaml.write_text("machine: T9\nprojects: {}\n")

    pr = modules["project_resolver"]
    for key in ("HERMES_SESSION_ID", "CLAUDE_PID", "CLAUDE_CODE_SESSION_ID",
                "ANTIGRAVITY_CONVERSATION_ID", "SIMPLEX_PROJECT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(pr, "_PROJECTS_YAML", projects_yaml)
    monkeypatch.setattr(pr, "_REPO_ROOT", root)
    monkeypatch.setattr(pr, "_SIMPLEX_MIND_ENTRY", {**pr._SIMPLEX_MIND_ENTRY, "path": str(root)})
    monkeypatch.setattr(pr, "_projects_cache", None)
    monkeypatch.setattr(pr, "_machine_cache", ...)
    monkeypatch.setattr(pr, "_branch_cache", ...)
    monkeypatch.setattr(pr, "_session_id", None)
    monkeypatch.setattr(pr, "_stamp_cache", ...)
    monkeypatch.setattr(pr, "_no_stamp_logged", False)
    monkeypatch.setattr(pr, "_no_hermes_logged", False)
    # every loaded copy of a module holding a database path, whatever name it was loaded by
    for mod in list(sys.modules.values()):
        source = (getattr(mod, "__file__", None) or "").replace("\\", "/")
        rel = next((db for suffix, db in DB_FILES.items() if source.endswith(suffix)), None)
        if rel is None:
            continue
        monkeypatch.setattr(mod, "DB_PATH", root / "database" / rel)
        if hasattr(mod, "_schema_ready"):
            monkeypatch.setattr(mod, "_schema_ready", False)
    sd = modules["memory.session_digest"]
    monkeypatch.setattr(sd, "DISTILLER_STATE", root / "database" / "memory" / "distiller_state.json")
    monkeypatch.setattr(sd, "SWEEP_STATE", root / "database" / "memory" / "memory_sweep_state.json")
    # the tree embeds node names through a model; tests need no embedding
    monkeypatch.setattr(modules["memory.memory_tree"], "_embed", lambda text: (None, None))

    # the guard: every path the brain will touch is inside tmp, by name and by file
    for name, rel in DB_MODULES.items():
        assert name in sys.modules, f"{name} not loaded, so a lazy import would get a live DB_PATH"
        assert Path(sys.modules[name].DB_PATH) == root / "database" / rel, (name, sys.modules[name].DB_PATH)
    for mod in list(sys.modules.values()):
        source = (getattr(mod, "__file__", None) or "").replace("\\", "/")
        if source.endswith(tuple(DB_FILES)):
            assert Path(mod.DB_PATH).is_relative_to(tmp_path), (mod, mod.DB_PATH)
    assert Path(pr.get_ticket_db_path("simplex_mind")).is_relative_to(tmp_path)
    assert Path(pr.get_ticket_db_path(None)).is_relative_to(tmp_path)
    assert Path(sd.DISTILLER_STATE).is_relative_to(tmp_path) and Path(sd.SWEEP_STATE).is_relative_to(tmp_path)
    return TmpBrain(root=root, projects_yaml=projects_yaml, modules=modules)


# -- the two memory layouts (SIMP-D1-180): one combined memory.db (tmp_brain's own), or one store per
# scope. The split layout is the brain's use_db(<folder>): every store is <folder>/<scope>.db, made by
# the brain's own writes, and every loaded memory_db module object points there until the test ends.

@pytest.fixture
def split_memory(tmp_brain, tmp_path) -> Path:
    mdb = tmp_brain.modules["memory.memory_db"]
    folder = tmp_path / "stores"
    folder.mkdir()
    with mdb.use_db(folder):
        assert mdb.layout() == mdb.SPLIT
        for name in ("memory.memory_db", "memory_db"):
            assert Path(sys.modules[name].DB_PATH) == folder, name
        yield folder


@pytest.fixture(params=["combined", "split"])
def memory_layout(request, tmp_brain) -> str:
    """Run the test in both memory layouts; "split" switches split_memory on before the world is built."""
    if request.param == "split":
        request.getfixturevalue("split_memory")
    return request.param



# -- tests known to fail on Windows (SIMP-D2-242; user decision 2026-12-05, SIMP-D2-241): the brain's pytest runs
# these tests on every OS, so `simplex ci` on Windows would be red. Each one listed in windows_known_failures.txt is
# an expected failure on Windows only: [strict] ones must fail (one that passes fails the run until it is taken off
# the list), [flaky] ones may pass or fail. Ids are matched from `server/tests/` on, whichever config ran pytest.

KNOWN_FAILURES = Path(__file__).with_name("windows_known_failures.txt")


def known_failures(path: Path = KNOWN_FAILURES) -> dict[str, bool]:
    """{test id from server/tests/ on: strict} from the list file; comments and blank lines skipped."""
    known, strict = {}, None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line in ("[strict]", "[flaky]"):
            strict = line == "[strict]"
            continue
        if strict is None:
            raise ValueError(f"{path}: '{line}' sits before any [strict] or [flaky] heading")
        known[line] = strict
    return known


def _short_id(nodeid: str) -> str:
    nodeid = nodeid.replace("\\", "/")
    return nodeid[nodeid.index("server/tests/"):] if "server/tests/" in nodeid else nodeid


def pytest_collection_modifyitems(config, items):
    if sys.platform != "win32":
        return
    known = known_failures()
    for item in items:
        strict = known.get(_short_id(item.nodeid))
        if strict is not None:
            item.add_marker(pytest.mark.xfail(
                strict=strict, reason=f"known to fail on Windows ({'strict' if strict else 'flaky'}), SIMP-D2-242"))
