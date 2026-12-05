"""The startup check of the brain (DASH-D1-072): server/brain_check.py and `python -m server` refusing a
brain that lacks what the server uses.

A fake brain (an agent_skills tree of stub modules in tmp) is checked with sys.path and sys.modules
put back after each test, so its stubs never shadow the real brain for other tests. The drift test reads
the server's own code with ast and holds REQUIRED to it. The live brain is only imported, never written.
"""

import ast
import importlib
import sys
from pathlib import Path

import pytest

from server import __main__ as server_main
from server import brain, brain_check

SERVER = Path(__file__).resolve().parents[1]

# -- the drift scan
#
# It follows brain modules through the server's code: a name bound by `import x` / `from pkg import x`
# of a brain module, a name assigned what a call returns when that function returns a brain module
# (the loaders in routes/common.py, spend.agent_usage, paths._modules, and any function returning
# what one of them returned), a tuple of them unpacked or indexed, and a parameter given one at a call
# of a server function (`project_or_404(fresh_resolver(), name)` makes project_or_404's `pr` the
# resolver). Every attribute read on such a value is a use (one only assigned is not: setting a module
# attribute needs nothing of the brain), and `from pkg.mod import name` is a
# use of mod.name. It cannot see a module kept in a container or on an object (`self.x = tdb`), passed
# through *args/**kwargs or a callback's parameter, reached by getattr() with a string, or what a brain
# function or class returns; it reads `from mod import name` of a single-file brain module as a module
# `mod.name`, and binds each name once per function. Brain modules reached through the brain's own code,
# where the scan does not go, are named here (a test holds the attribute table to the live brain):
ATTRIBUTE_MODULES = {("agent_usage", "conversation_db"): "conversation.conversation_db",
                     ("agent_usage", "hook_state"): "memory.hook_state"}
RETURNS = {("memory.memory_tree", "_conversation_modules"):
           ("conversation.conversation_ingest", "conversation.conversation_db")}   # (ingester, db), bare copies


def _is_brain(top: str) -> bool:
    """A module the server imports that is neither the server's own nor the standard library's."""
    return top != "server" and top not in sys.stdlib_module_names and top != "__future__"


class _Func:
    def __init__(self, module: str, node, parent):
        self.module, self.node, self.parent = module, node, parent
        self.env: dict[str, object] = {}       # name -> brain module (dotted) or tuple of them
        self.returns: object = None
        params = node.args if node is not None else None
        self.params = [a.arg for a in (params.posonlyargs + params.args)] if params else []
        self.kwonly = {a.arg for a in params.kwonlyargs} if params else set()


def _own_nodes(body):
    """The nodes of a body, not entering nested function or class definitions (lambdas are entered)."""
    stack = list(reversed(body))
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


class Scan:
    """Brain uses in every .py under `root` (a `server` package folder), tests and caches left out."""

    def __init__(self, root: Path):
        self.root = root
        self.files: dict[str, ast.Module] = {}
        self.paths: dict[str, str] = {}
        for path in sorted(root.rglob("*.py")):
            rel = path.relative_to(root)
            if rel.parts[0] in ("tests", "__pycache__"):
                continue
            parts = ["server", *rel.with_suffix("").parts]
            if parts[-1] == "__init__":
                parts.pop()
            name = ".".join(parts)
            self.files[name] = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            self.paths[name] = str(Path("server") / rel)
        self.funcs: list[_Func] = []
        self.top: dict[str, dict[str, _Func]] = {}           # module -> top-level function name -> _Func
        self.nested: dict[int, dict[str, _Func]] = {}         # id(parent _Func) -> nested function name -> _Func
        self.module_func: dict[str, _Func] = {}               # module -> its module-level body
        self.server_modules: dict[str, dict[str, str]] = {}   # module -> local name -> server module
        self.server_names: dict[str, dict[str, tuple]] = {}   # module -> local name -> (server module, name)
        for module, tree in self.files.items():
            self._index(module, tree)
        self.uses: dict[tuple[str, str], list[str]] = {}       # read (or called, deleted, augmented)
        self.assigned: dict[tuple[str, str], list[str]] = {}   # only set: `pr._branch_cache = ...`
        self.modules: set[str] = set()
        self._solve()

    # -- indexing

    def _index(self, module: str, tree: ast.Module) -> None:
        mod_func = _Func(module, None, None)
        self.module_func[module] = mod_func
        self.funcs.append(mod_func)
        self.top[module] = {}
        aliases, names = {}, {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 \
                    and node.module.split(".")[0] == "server":
                for a in node.names:
                    target = f"{node.module}.{a.name}"
                    if target in self.files:
                        aliases[a.asname or a.name] = target
                    else:
                        names[a.asname or a.name] = (node.module, a.name)
        self.server_modules[module], self.server_names[module] = aliases, names

        def add(body, parent: _Func, table: dict):
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    f = _Func(module, node, parent)
                    self.funcs.append(f)
                    table[node.name] = f
                    self.nested[id(f)] = {}
                    add(node.body, f, self.nested[id(f)])
                elif isinstance(node, ast.ClassDef):
                    add(node.body, parent, {})   # methods: found, but not callable by a bare name
                else:   # defs under if / try / with / for blocks
                    for field in ("body", "orelse", "finalbody"):
                        sub = getattr(node, field, None)
                        if isinstance(sub, list):
                            add(sub, parent, table)
                    for handler in getattr(node, "handlers", None) or []:
                        add(handler.body, parent, table)
        add(tree.body, mod_func, self.top[module])

    def _body(self, f: _Func) -> list:
        return f.node.body if f.node is not None else self.files[f.module].body

    # -- values

    def _lookup(self, f: _Func, name: str):
        while f is not None:
            if name in f.env:
                return f.env[name]
            f = f.parent
        return None

    def _resolve(self, f: _Func, func) -> _Func | None:
        """The server function a call names: a bare name (nested, then top-level, then imported) or
        `<server module alias>.<name>`."""
        if isinstance(func, ast.Name):
            scope = f
            while scope is not None:
                found = self.nested.get(id(scope), {}).get(func.id)
                if found:
                    return found
                scope = scope.parent
            if func.id in self.top[f.module]:
                return self.top[f.module][func.id]
            target = self.server_names[f.module].get(func.id)
            if target and target[0] in self.top:
                return self.top[target[0]].get(target[1])
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            target = self.server_modules[f.module].get(func.value.id)
            if target:
                return self.top[target].get(func.attr)
        return None

    def _value(self, f: _Func, expr):
        if isinstance(expr, ast.Name):
            return self._lookup(f, expr.id)
        if isinstance(expr, ast.Attribute):
            owner = self._value(f, expr.value)
            return ATTRIBUTE_MODULES.get((owner, expr.attr)) if isinstance(owner, str) else None
        if isinstance(expr, ast.Call):
            if isinstance(expr.func, ast.Attribute):
                owner = self._value(f, expr.func.value)
                if isinstance(owner, str):
                    return RETURNS.get((owner, expr.func.attr))
            callee = self._resolve(f, expr.func)
            return callee.returns if callee else None
        if isinstance(expr, ast.Subscript):
            whole = self._value(f, expr.value)
            index = expr.slice
            if isinstance(whole, tuple) and isinstance(index, ast.Constant) and isinstance(index.value, int) \
                    and -len(whole) <= index.value < len(whole):
                return whole[index.value]
            return None
        if isinstance(expr, ast.Tuple):
            items = tuple(self._value(f, e) for e in expr.elts)
            return items if any(items) else None
        if isinstance(expr, ast.NamedExpr):
            return self._value(f, expr.value)
        return None

    @staticmethod
    def _set(table: dict, key, value) -> bool:
        if value is None or table.get(key) == value:
            return False
        table[key] = value
        return True

    def _bind(self, f: _Func, target, value) -> bool:
        if isinstance(target, ast.Name):
            return self._set(f.env, target.id, value)
        if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, tuple) and len(value) == len(target.elts):
            return any([self._bind(f, t, v) for t, v in zip(target.elts, value)])
        return False

    def _step(self, f: _Func) -> bool:
        changed = False
        for node in _own_nodes(self._body(f)):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if _is_brain(a.name.split(".")[0]):
                        local = a.asname or a.name.split(".")[0]
                        changed |= self._set(f.env, local, a.name if a.asname else a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0 \
                    and _is_brain(node.module.split(".")[0]) and "." not in node.module:
                for a in node.names:   # `from memory import memory_tree`: a module of a brain package
                    changed |= self._set(f.env, a.asname or a.name, f"{node.module}.{a.name}")
            elif isinstance(node, ast.Assign):
                if isinstance(node.value, ast.Tuple):
                    for target in node.targets:
                        if isinstance(target, ast.Tuple) and len(target.elts) == len(node.value.elts):
                            for t, e in zip(target.elts, node.value.elts):
                                changed |= self._bind(f, t, self._value(f, e))
                            continue
                        changed |= self._bind(f, target, self._value(f, node.value))
                else:
                    value = self._value(f, node.value)
                    for target in node.targets:
                        changed |= self._bind(f, target, value)
            elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
                changed |= self._bind(f, node.target, self._value(f, node.value))
            elif isinstance(node, ast.Return) and node.value is not None and f.node is not None:
                value = self._value(f, node.value)
                if value is not None and f.returns != value:
                    f.returns = value
                    changed = True
            elif isinstance(node, ast.Call):
                callee = self._resolve(f, node.func)
                if callee is None:
                    continue
                for i, arg in enumerate(node.args):
                    if isinstance(arg, ast.Starred) or i >= len(callee.params):
                        break
                    changed |= self._set(callee.env, callee.params[i], self._value(f, arg))
                for kw in node.keywords:
                    if kw.arg in callee.params or kw.arg in callee.kwonly:
                        changed |= self._set(callee.env, kw.arg, self._value(f, kw.value))
        return changed

    def _solve(self) -> None:
        for _ in range(50):
            if not any([self._step(f) for f in self.funcs]):
                break
        else:
            raise AssertionError("the drift scan did not settle")
        for f in self.funcs:
            path = self.paths[f.module]
            nodes = list(_own_nodes(self._body(f)))
            augmented = {id(n.target) for n in nodes if isinstance(n, ast.AugAssign)}   # `m.x += 1` reads m.x
            for node in nodes:
                if isinstance(node, ast.Attribute):
                    owner = self._value(f, node.value)
                    if isinstance(owner, str):
                        only_set = isinstance(node.ctx, ast.Store) and id(node) not in augmented
                        table = self.assigned if only_set else self.uses
                        table.setdefault((owner, node.attr), []).append(f"{path}:{node.lineno}")
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0 \
                        and _is_brain(node.module.split(".")[0]) and "." in node.module:
                    for a in node.names:   # `from tickets.ticket_db import x`: an attribute of a module
                        self.modules.add(node.module)
                        self.uses.setdefault((node.module, a.name), []).append(f"{path}:{node.lineno}")
            for value in f.env.values():
                for item in value if isinstance(value, tuple) else (value,):
                    if isinstance(item, str):
                        self.modules.add(item)
        self.modules |= {m for m, _ in self.uses}


# -- isolation and a fake brain

@pytest.fixture
def isolated(monkeypatch):
    """sys.path, brain.ensure_importable()'s once-flag and every brain module in sys.modules are put back
    after the test; brain modules already loaded are taken out first, so a check imports afresh."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(brain, "_done", brain._done)
    before = dict(sys.modules)

    def from_a_brain(module) -> bool:
        source = (getattr(module, "__file__", None) or "").replace("\\", "/")
        return "/src/utils/agent_skills/" in source

    for name, module in list(sys.modules.items()):
        if from_a_brain(module):
            del sys.modules[name]
    yield
    for name in list(sys.modules):
        if name not in before:
            del sys.modules[name]
    sys.modules.update(before)


def fake_brain(root: Path, skip_module: str | None = None, skip_attribute: tuple[str, str] | None = None,
               raising: str | None = None) -> Path:
    """root/src/utils/agent_skills with a stub for every REQUIRED module (`attribute = None` per attribute);
    one module left out, one attribute left out, or one module raising on import, as asked."""
    folder = root / "src" / "utils" / "agent_skills"
    folder.mkdir(parents=True)
    for name, attributes in brain_check.REQUIRED.items():
        parts = name.split(".")
        for i in range(1, len(parts)):
            package = folder.joinpath(*parts[:i])
            package.mkdir(exist_ok=True)
            (package / "__init__.py").touch()
        if name == skip_module:
            continue
        body = [f"{a} = None" for a in attributes if (name, a) != skip_attribute]
        if name == raising:
            body.insert(0, 'raise RuntimeError("boom\\nsecond line")')
        folder.joinpath(*parts[:-1], parts[-1] + ".py").write_text("\n".join(body) + "\n", encoding="utf-8")
    return folder


def git(cwd: Path, *args: str) -> str:
    import subprocess
    res = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "user.name=t", "-c", "user.email=t@t",
                          "-c", "commit.gpgsign=false", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return res.stdout.strip()


# -- check()

def test_a_brain_with_everything_has_no_problems(tmp_path, isolated):
    assert brain_check.check(fake_brain(tmp_path)) == []


def test_a_missing_module_is_one_item_naming_it(tmp_path, isolated):
    folder = fake_brain(tmp_path, skip_module="memory.memory_tree")
    assert brain_check.check(folder) == [
        "memory.memory_tree: ModuleNotFoundError: No module named 'memory.memory_tree'"]


def test_a_missing_attribute_is_module_dot_attribute(tmp_path, isolated):
    folder = fake_brain(tmp_path, skip_attribute=("tickets.ticket_db", "add_finding"))
    assert brain_check.check(folder) == ["tickets.ticket_db.add_finding"]


def test_a_module_that_raises_on_import_names_the_exception_and_its_first_line(tmp_path, isolated):
    folder = fake_brain(tmp_path, raising="agent_usage")
    assert brain_check.check(folder) == ["agent_usage: RuntimeError: boom"]


def test_a_missing_brain_folder_is_one_item(tmp_path, isolated):
    folder = tmp_path / "nowhere" / "src" / "utils" / "agent_skills"
    assert brain_check.check(folder) == [f"simplex_mind not found: {folder}"]


def test_the_check_imports_the_fake_brains_stubs(tmp_path, isolated):
    """What the check imported is the stub; the next test shows the real module is back after it."""
    folder = fake_brain(tmp_path)
    brain_check.check(folder)
    assert sys.modules["tickets.ticket_db"].__file__.startswith(str(folder))


def test_after_a_fake_check_the_real_brain_is_what_imports(tmp_path):
    # runs after the tests above in file order; the real module, not a stub, is what an import finds
    brain.ensure_importable()
    module = importlib.import_module("tickets.ticket_db")
    assert Path(module.__file__).is_relative_to(brain.AGENT_SKILLS)
    assert callable(module.add_finding)


# -- brain_identity() and message()

def test_identity_is_the_branch_and_short_commit(tmp_path):
    git(tmp_path, "init", "-q", "-b", "alpha-branch")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "one")
    short = git(tmp_path, "rev-parse", "--short", "HEAD")
    assert brain_check.brain_identity(tmp_path) == f"branch alpha-branch, commit {short}"


def test_identity_on_a_detached_head_is_detached_at_the_short_commit(tmp_path):
    git(tmp_path, "init", "-q", "-b", "alpha-branch")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "one")
    git(tmp_path, "checkout", "-q", "--detach")
    short = git(tmp_path, "rev-parse", "--short", "HEAD")
    assert git(tmp_path, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
    assert brain_check.brain_identity(tmp_path) == f"detached at {short}"


def test_identity_is_empty_outside_a_repo_and_without_git(tmp_path, monkeypatch):
    assert brain_check.brain_identity(tmp_path / "not-a-repo") == ""

    def no_git(*args, **kwargs):
        raise FileNotFoundError("git")
    monkeypatch.setattr(brain_check.subprocess, "run", no_git)
    assert brain_check.brain_identity(tmp_path) == ""


def test_message_names_the_brain_each_item_and_the_remedy(tmp_path):
    fake_brain(tmp_path)
    git(tmp_path, "init", "-q", "-b", "master")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "one")
    short = git(tmp_path, "rev-parse", "--short", "HEAD")
    text = brain_check.message(tmp_path, ["memory.memory_tree: ModuleNotFoundError: x", "tickets.ticket_db.add_finding"])
    assert text.splitlines() == [
        f"simplex_dashboard: cannot run on the simplex_mind brain at {tmp_path} (branch master, commit {short}): "
        "2 items it uses are missing",
        "  memory.memory_tree: ModuleNotFoundError: x",
        "  tickets.ticket_db.add_finding",
        f"The dashboard needs simplex_mind's develop: in {tmp_path} run git checkout develop && git pull, "
        "or with a project switched on (simplex project use <name>) keep the brain on develop."]


def test_message_without_an_identity_drops_the_parenthesis_and_a_missing_folder_says_where_the_dashboard_sits(tmp_path):
    root = tmp_path / "nowhere"
    text = brain_check.message(root, [f"simplex_mind not found: {root}/src/utils/agent_skills"])
    assert text.splitlines() == [
        f"simplex_dashboard: cannot run on the simplex_mind brain at {root}: 1 item it uses is missing",
        f"  simplex_mind not found: {root}/src/utils/agent_skills",
        "The dashboard/ folder must sit inside a simplex_mind checkout, beside its src/ folder."]


# -- python -m server

def test_main_refuses_before_the_token_or_the_port(tmp_path, monkeypatch, capsys):
    def never(*args, **kwargs):
        raise AssertionError("reached past the brain check")
    monkeypatch.setattr(brain_check, "check", lambda: ["tickets.ticket_db.add_finding"])
    monkeypatch.setattr(brain, "BRAIN_ROOT", tmp_path)
    monkeypatch.setattr(server_main, "DashboardServer", never)
    monkeypatch.setattr(server_main.auth, "load_or_create_token", never)
    monkeypatch.setattr(server_main.captures, "start_watcher", never)

    assert server_main.main(["--port", "0"]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == brain_check.message(tmp_path, ["tickets.ticket_db.add_finding"]) + "\n"
    assert err.startswith(f"simplex_dashboard: cannot run on the simplex_mind brain at {tmp_path}")


def test_main_with_a_sound_brain_goes_on_to_build_the_server(monkeypatch, capsys):
    built = []

    def build(args):
        built.append(args.port)
        raise server_main.StartError("simplex_dashboard: stopped here by the test")
    monkeypatch.setattr(brain_check, "check", lambda: [])
    monkeypatch.setattr(server_main, "build_server", build)
    assert server_main.main(["--port", "0"]) == 1
    assert built == [0]
    assert capsys.readouterr().err == "simplex_dashboard: stopped here by the test\n"


# -- the live brain (read only: it is only imported)

def test_the_live_brain_has_everything(isolated):
    assert brain_check.check() == []


def test_every_brain_module_reached_through_an_attribute_is_known_to_the_scan(isolated):
    """A REQUIRED attribute that is itself a module must be in ATTRIBUTE_MODULES, or the scan would not
    follow what the server uses on it."""
    import types
    brain.ensure_importable()
    unknown = [f"{name}.{attr}" for name, attributes in brain_check.REQUIRED.items()
               for attr in attributes
               if isinstance(getattr(importlib.import_module(name), attr), types.ModuleType)
               and (name, attr) not in ATTRIBUTE_MODULES]
    assert unknown == []


# -- the drift test

def drift(scan: Scan, required: dict) -> tuple[list[str], list[str], list[str]]:
    """(uses the table lacks, attributes it lists that the server does not read, modules it lists that the
    server never imports)."""
    unlisted = sorted(f"{module}.{attr} (used at {', '.join(where)})" for (module, attr), where in scan.uses.items()
                      if attr not in required.get(module, ()))
    unlisted += sorted(f"{module} (imported, not in REQUIRED)" for module in scan.modules - set(required))
    stale = sorted(f"{module}.{attr}" + (f" (only assigned, at {', '.join(scan.assigned[(module, attr)])})"
                                         if (module, attr) in scan.assigned else "")
                   for module, attributes in required.items() if module in scan.modules
                   for attr in attributes if (module, attr) not in scan.uses)
    never = sorted(set(required) - scan.modules)
    return unlisted, stale, never


def test_required_is_exactly_what_the_server_uses():
    unlisted, stale, never = drift(Scan(SERVER), brain_check.REQUIRED)
    assert unlisted == [], "brain uses missing from brain_check.REQUIRED:\n" + "\n".join(unlisted)
    assert stale == [], "brain_check.REQUIRED lists attributes the server does not read:\n" + "\n".join(stale)
    assert never == [], f"REQUIRED names modules the server never imports: {never}"


def test_an_attribute_the_server_only_assigns_is_neither_required_nor_drift():
    """fresh_resolver's `pr._branch_cache = ...` is the server's only touch of it: setting a module
    attribute needs nothing of the brain."""
    scan = Scan(SERVER)
    key = ("project_resolver", "_branch_cache")
    assert scan.assigned[key] == ["server/routes/common.py:137"]
    assert key not in scan.uses
    assert "_branch_cache" not in brain_check.REQUIRED["project_resolver"]
    assert not any("_branch_cache" in line for part in drift(scan, brain_check.REQUIRED) for line in part)
    # listed after all, the reverse check names it as not read
    listed = {**brain_check.REQUIRED,
              "project_resolver": (*brain_check.REQUIRED["project_resolver"], "_branch_cache")}
    assert drift(scan, listed)[1] == ["project_resolver._branch_cache (only assigned, at server/routes/common.py:137)"]


def test_the_scan_finds_known_uses_in_the_server():
    """The drift test proves nothing unless the scan finds uses that are there (one per pattern)."""
    scan = Scan(SERVER)
    for use in [("tickets.ticket_db", "add_finding"),           # ticket_db().add_finding(...)
                ("tickets.ticket_db", "append_note"),           # a parameter: _append_note(tdb, ...)
                ("memory.session_digest", "_get_resume_line"),  # session_digest()._get_resume_line()
                ("project_resolver", "get_project"),            # project_or_404(pr, ...), paths._modules()
                ("checklist_audit", "DEFAULT_TESTING_DIR"),     # _, checklist_audit = _modules()
                ("conversation.conversation_db", "USAGE_TOTAL_SQL"),  # agent_usage().conversation_db.x
                ("conversation.conversation_ingest", "_dir_key"),     # memory_tree._conversation_modules()[0]
                ("memory.hook_state", "DB_PATH"),               # au.hook_state.DB_PATH
                ("memory.memory_tree", "links_of")]:            # memory_tree().links_of(...)
        assert use in scan.uses, use


SYNTHETIC = {
    "__init__.py": "",
    "routes/__init__.py": "",
    "routes/common.py": '''
def tdb_loader():
    from tickets import ticket_db
    return ticket_db


def pr_loader():
    import project_resolver
    pr = project_resolver
    return pr
''',
    "a.py": '''
from server.routes.common import pr_loader, tdb_loader


def chained():
    tdb_loader().direct_call()


def assigned():
    tdb = tdb_loader()
    tdb.assigned = 1
    tdb.bumped += 1


def takes(pr, x):
    return pr.via_param


def passes():
    takes(pr_loader(), 1)
    takes(x=2, pr=pr_loader())


def from_import():
    from memory import memory_tree
    memory_tree.from_import
    memory_tree._conversation_modules()[0].returned
    from tickets.ticket_db import imported_name


def both():
    import checklist_audit
    import project_resolver
    return project_resolver, checklist_audit


def unpacked():
    _, ca = both()
    ca.unpacked


def through_an_attribute():
    import agent_usage
    agent_usage.conversation_db.chained
    cdb = agent_usage.conversation_db
    cdb.chained_twice


def in_a_container():
    holder = {"t": tdb_loader()}
    holder["t"].invisible
''',
    "b.py": '''
from server import a


def by_module_alias():
    a.both()[0].module_alias
''',
    "tests/test_x.py": '''
from tickets import ticket_db
ticket_db.in_a_test
''',
}


def test_the_scan_follows_each_pattern_and_misses_the_ones_it_says_it_cannot_see(tmp_path):
    root = tmp_path / "server"
    for rel, text in SYNTHETIC.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    scan = Scan(root)
    assert set(scan.uses) == {
        ("tickets.ticket_db", "direct_call"), ("tickets.ticket_db", "bumped"),
        ("project_resolver", "via_param"), ("memory.memory_tree", "from_import"),
        ("memory.memory_tree", "_conversation_modules"), ("conversation.conversation_ingest", "returned"),
        ("tickets.ticket_db", "imported_name"), ("checklist_audit", "unpacked"),
        ("agent_usage", "conversation_db"), ("conversation.conversation_db", "chained"),
        ("conversation.conversation_db", "chained_twice"), ("project_resolver", "module_alias")}
    assert set(scan.assigned) == {("tickets.ticket_db", "assigned")}  # only set: not a use
    assert ("tickets.ticket_db", "invisible") not in scan.uses       # a module kept in a container
    assert ("tickets.ticket_db", "in_a_test") not in scan.uses       # tests are not the server
    assert len(scan.uses[("project_resolver", "via_param")]) == 1    # one use site, reached by two calls
