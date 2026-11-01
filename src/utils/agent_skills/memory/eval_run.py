"""
Tool: Eval Run — this checkout's memory code on copies of another checkout's data (SIMP-D1-188)
Purpose: The comparison of today's recall with the memory split's runs the
         split's code on the data of the checkout the user works in, and that
         code would migrate a live memory.db it opened. So it never opens that
         checkout's files: `prepare` copies them into a run folder, and
         `split-copy` and `exec` run this checkout's code with every path it
         reads pointed at those copies.

Usage:
    python eval_run.py prepare --main CHECKOUT --run RUN_DIR
    python eval_run.py split-copy --from MIGRATED_COPY --to RUN_DIR/new-split
    python eval_run.py exec --run RUN_DIR -- recall_eval <recall_eval arguments>
    python eval_run.py exec --run RUN_DIR -- recall_timing <recall_timing arguments>

prepare reads CHECKOUT and writes RUN_DIR only. Into RUN_DIR/main-copy/ it
copies projects.yaml and database/config.json (plain copies) and
database/hooks.db, database/conversation_history.db, database/tickets.db and
database/memory/memory.db (the sqlite3 backup API, the source opened
mode=ro; each copy out of WAL mode); it records CHECKOUT and its git branch in
RUN_DIR/prepare.json. Into RUN_DIR/memory/ it writes old.db (the memory.db
copy as it is, for the code that reads it as it is), old-notree.db (old.db
with its memory tree tables emptied: the state the migration that made them
leaves, before any node), new.db and new-notree.db (copies of those two
migrated to this checkout's schema by this checkout's code). It prints every
path with its sha256, and the live memory.db's row count and newest
updated_at before and after; when they changed it stops with exit 1.

split-copy runs memory_split's steps 3 to 5 (copy, split, check:
memory_split.copy_split_check) on a copy inside a run folder into a new
folder inside it (--to; the stores land in --to/stores/, the form
use_db(folder) reads): no backup, no merge into a tracked store, nothing
installed or archived.

exec runs recall_eval.main or recall_timing.main with the arguments after
`--`, after pointing this checkout's code at RUN_DIR/main-copy/: _common's
REPO_ROOT, DATABASE_DIR and MEMORY_DIR, project_resolver's repo root,
projects.yaml, config.json, its implicit simplex_mind entry and its branch
(the one prepare recorded; no git runs), memory_db's MEMORY_DIR and DB_PATH,
hook_state's and conversation_db's DB_PATH (every module spelling), and every
other module-level path of this checkout's code under its own database/ or
logs/ folder or at its projects.yaml. It stops when any loaded module still
holds a path inside CHECKOUT outside RUN_DIR. Every memory store argument
(--db, --tree-db, --id-map) must be inside RUN_DIR; recall_timing's
--code-root must be this checkout. split-copy points the code the same way.

Exit codes: 0 done, 1 refused or stopped, 2 usage.
"""

import argparse
import importlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1]
CODE_ROOT = Path(__file__).resolve().parents[4]
if str(SKILLS) not in sys.path:
    sys.path.insert(0, str(SKILLS))

COPY_DIR = "main-copy"
MEMORY_COPIES = "memory"
RECORD = "prepare.json"
# (path under the checkout, how it is copied, required)
COPIED = (("projects.yaml", "plain", True), ("database/config.json", "plain", False),
          ("database/hooks.db", "sqlite", False), ("database/conversation_history.db", "sqlite", False),
          ("database/tickets.db", "sqlite", False), ("database/memory/memory.db", "sqlite", True))
LIVE_MEMORY = "database/memory/memory.db"
TREE_TABLES = ("memory_node_links", "node_keywords", "memory_nodes")   # emptied in that order
TOOLS = ("recall_eval", "recall_timing")
STORE_FLAGS = {"recall_eval": ("--db", "--tree-db", "--id-map"), "recall_timing": ("--db",)}
# Every flag of the two tools that takes a path (read or written); the tools' parsers take no
# abbreviated flag (allow_abbrev=False), so these are the only spellings.
PATH_FLAGS = {"recall_eval": ("--sample", "--db", "--tree-db", "--id-map", "--pool", "--judged", "--check", "--out",
                              "--out-dir"),
              "recall_timing": ("--code-root", "--sample", "--db", "--out")}
TREE_NAME = re.compile(r"[a-z0-9]+")
LABELLED = re.compile(r"[A-Za-z0-9_-]+")      # the NAME of --tree-db NAME=PATH, the LABEL of merge --pool LABEL=PATH
REBASED_DIRS = ("database", "logs")


def _inside(path, folder) -> bool:
    path, folder = Path(path).resolve(), Path(folder).resolve()
    return path == folder or folder in path.parents


def _sha256(path: Path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _backup(src: Path, dst: Path) -> None:
    """The sqlite3 backup API, the source opened mode=ro (backup_db.backup_one);
    the copy out of WAL mode, so a read-only open leaves nothing beside it."""
    import backup_db
    backup_db.backup_one(src, dst)
    con = sqlite3.connect(str(dst))
    try:
        con.execute("PRAGMA journal_mode=DELETE")
    finally:
        con.close()


def _live_stats(path: Path) -> tuple:
    """(row count, newest updated_at) of a memory.db, read-only."""
    con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    try:
        return tuple(con.execute("SELECT COUNT(*), MAX(updated_at) FROM memory_entries").fetchone())
    finally:
        con.close()


def _branch(checkout: Path):
    """The checkout's git branch (read-only), None when git gives none."""
    try:
        res = subprocess.run(["git", "-C", str(checkout), "branch", "--show-current"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return (res.stdout.strip() or None) if res.returncode == 0 else None


def _empty_tree(path: Path) -> None:
    """Empty the memory tree tables of a copy: the state migration 6 leaves
    them in, before any node is added."""
    con = sqlite3.connect(str(path))
    try:
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for table in TREE_TABLES:
            if table in have:
                con.execute(f"DELETE FROM {table}")
        con.commit()
    finally:
        con.close()


def _modules_here() -> list:
    """(name, module) of every loaded module whose file is this checkout's code."""
    src = CODE_ROOT / "src"
    out = []
    for name, mod in list(sys.modules.items()):
        source = getattr(mod, "__file__", None) if mod is not None else None
        if source and _inside(source, src):
            out.append((name, mod))
    return out


def _spellings(stem: str) -> list:
    """Every loaded module object of this checkout named `stem` ('memory_db' and
    'memory.memory_db' are two objects, each with its own constants)."""
    found = []
    for name, mod in _modules_here():
        if (name == stem or name.endswith("." + stem)) and mod not in found:
            found.append(mod)
    return found


def _path_value(value):
    """A module-level value as a Path when it is one or an absolute path string, else None."""
    if isinstance(value, Path):
        return value
    if isinstance(value, str) and 0 < len(value) < 4096 and "\n" not in value and os.path.isabs(value):
        return Path(value)
    return None


def paths_inside(folder: Path, but=None) -> list:
    """['module.attr = path'] of every module-level path of this checkout's code
    inside `folder` (outside `but`)."""
    out = []
    for name, mod in _modules_here():
        for attr, value in list(vars(mod).items()):
            path = _path_value(value)
            if path is None or not path.is_absolute():
                continue
            try:
                if _inside(path, folder) and not (but is not None and _inside(path, but)):
                    out.append(f"{name}.{attr} = {path}")
            except (OSError, ValueError):
                continue
    return sorted(set(out))


class PathsLeft(RuntimeError):
    """A loaded module still holds a path inside the checkout prepare copied."""


@contextmanager
def repointed(run: Path, preload=()):
    """While open, this checkout's code reads RUN_DIR/main-copy/ where it would
    read its own checkout (the list in the module docstring); every value is
    put back on exit. The modules named in `preload` (the tool exec runs) are
    imported once _common points at the copy and before the paths are
    checked. Raises PathsLeft when a loaded module still holds a path inside
    the checkout prepare copied, outside the run folder."""
    run = Path(run).resolve()
    record = json.loads((run / RECORD).read_text(encoding="utf-8"))
    main = Path(record["main"])
    base = run / COPY_DIR
    saved = []

    def put(obj, attr, value):
        saved.append((obj, attr, getattr(obj, attr)))
        setattr(obj, attr, value)

    try:
        import _common
        put(_common, "REPO_ROOT", base)
        put(_common, "DATABASE_DIR", base / "database")
        put(_common, "MEMORY_DIR", base / "database" / "memory")
        import project_resolver  # noqa: F401 (the bare module memory_db's _resolver imports)
        from memory import hook_state, memory_db, memory_tree  # noqa: F401
        memory_tree._conversation_modules()   # the bare conversation modules, loaded before they are repointed
        for name in preload:
            importlib.import_module(name)
        for mod in _spellings("project_resolver"):
            put(mod, "_REPO_ROOT", base)
            put(mod, "_PROJECTS_YAML", base / "projects.yaml")
            put(mod, "_CONFIG_JSON", base / "database" / "config.json")
            put(mod, "_SIMPLEX_MIND_ENTRY", {**mod._SIMPLEX_MIND_ENTRY, "path": str(base)})
            put(mod, "_branch_cache", record.get("branch"))     # no git runs in the copy
            for cache in ("_projects_cache",):
                put(mod, cache, None)
            for cache in ("_machine_cache", "_stamp_cache"):
                put(mod, cache, ...)
        for mod in _spellings("memory_db"):
            put(mod, "MEMORY_DIR", base / "database" / "memory")
            put(mod, "DB_PATH", base / "database" / "memory" / "memory.db")
            put(mod, "_schema_ready", set() if isinstance(mod._schema_ready, set) else False)
            put(mod, "_combined_seen", set())
        for mod in _spellings("hook_state"):
            put(mod, "DB_PATH", base / "database" / "hooks.db")
        for mod in _spellings("conversation_db"):
            put(mod, "DB_PATH", base / "database" / "conversation_history.db")
        # Every other path of this checkout's code that is its root (a module's own copy of REPO_ROOT), under
        # its database/ or logs/ folder (the distiller's state, the sweep's, the generation record ...) or at
        # its projects.yaml: onto the copy's.
        root = CODE_ROOT.resolve()
        own = [root / d for d in REBASED_DIRS]
        for _, mod in _modules_here():
            if mod is sys.modules.get(__name__):
                continue          # this tool's own CODE_ROOT is where the code is, not data
            for attr, value in list(vars(mod).items()):
                path = _path_value(value)
                if path is None or not path.is_absolute():
                    continue
                path = path.resolve()
                if path == root or path == root / "projects.yaml" or any(_inside(path, d) for d in own):
                    moved = base / path.relative_to(root)
                    put(mod, attr, moved if isinstance(value, Path) else str(moved))
        left = paths_inside(main, but=run)
        if left:
            raise PathsLeft(f"{len(left)} path(s) of the loaded code still point inside {main}: "
                            + "; ".join(left[:5]))
        yield base
    finally:
        for obj, attr, value in reversed(saved):
            setattr(obj, attr, value)


def _migrate(path: Path) -> None:
    """A copy to this checkout's schema, by its own migrations (recall_battery.bring_copy_to_current)."""
    from memory import memory_db, recall_battery
    with memory_db.use_db(path):
        recall_battery.bring_copy_to_current()


def cmd_prepare(main: Path, run: Path) -> int:
    main, run = Path(main).resolve(), Path(run).resolve()
    live = main / LIVE_MEMORY
    if not live.is_file():
        print(f"ERROR no {LIVE_MEMORY} in {main}: prepare copies a checkout whose memory is one combined file")
        return 1
    if _inside(run, main / "database") or run == main or _inside(main, run):
        print(f"ERROR --run {run} is {main}, inside its database/ folder or holds it; give a folder of its own")
        return 1
    if run.exists() and any(run.iterdir()):
        print(f"ERROR --run {run} already holds files; prepare fills a new folder")
        return 1
    for rel, _, required in COPIED:
        if required and not (main / rel).is_file():
            print(f"ERROR no {rel} in {main}")
            return 1
    before = _live_stats(live)
    copied = {}
    base = run / COPY_DIR
    for rel, how, _ in COPIED:
        src, dst = main / rel, base / rel
        if not src.is_file():
            print(f"skipped {rel}: not in {main}")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if how == "plain":
            shutil.copyfile(src, dst)
        else:
            _backup(src, dst)
        copied[rel] = _sha256(dst)
        print(f"copied {src} -> {dst} (sha256 {copied[rel]})")
    record = {"version": 1, "kind": "eval-run", "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "main": main.as_posix(), "branch": _branch(main), "copied": copied}
    (run / RECORD).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    mem = run / MEMORY_COPIES
    mem.mkdir(parents=True)
    old, old_notree, new, new_notree = (mem / n for n in ("old.db", "old-notree.db", "new.db", "new-notree.db"))
    _backup(base / LIVE_MEMORY, old)
    _backup(old, old_notree)
    _empty_tree(old_notree)
    try:
        with repointed(run, preload=("memory.recall_battery",)):
            _backup(old, new)
            _migrate(new)
            _backup(old_notree, new_notree)
            _migrate(new_notree)
    except (PathsLeft, RuntimeError, ValueError, sqlite3.Error) as e:
        print(f"ERROR migrating the copies: {type(e).__name__}: {e}")
        return 1
    for path in (old, old_notree, new, new_notree):
        print(f"{path} (sha256 {_sha256(path)})")
    after = _live_stats(live)
    print(f"live {live}: before {before[0]} rows, newest updated_at {before[1]}")
    print(f"live {live}: after  {after[0]} rows, newest updated_at {after[1]}"
          + (" (unchanged)" if after == before else " (CHANGED)"))
    if after != before:
        print(f"ERROR the live memory.db changed while the copies were made (a write from a running session?); "
              f"remove {run} and run prepare again")
        return 1
    print(f"OK run folder ready: {run}")
    return 0


def _run_of(folder: Path):
    """The run folder `folder` is in: the nearest folder above it with a RECORD."""
    for parent in Path(folder).resolve().parents:
        if (parent / RECORD).is_file():
            return parent
    return None


def cmd_split_copy(source: Path, to: Path) -> int:
    run = _run_of(to)
    if run is None:
        print(f"ERROR --to {to} is not inside a run folder (no {RECORD} above it); run prepare first")
        return 1
    if not _inside(source, run):
        print(f"ERROR --from {source} is not inside the run folder {run}")
        return 1
    try:
        with repointed(run, preload=("memory.memory_split",)):
            from memory import memory_split
            result = memory_split.copy_split_check(Path(source), Path(to))
    except Exception as e:      # SplitStop, sqlite3.Error, OSError, ValueError, RuntimeError
        print(f"ERROR split-copy: {type(e).__name__}: {e}")
        return 1
    for row in result["table"]:
        print(" ".join(f"{k}={v}" for k, v in row.items()))
    if result["failure"]:
        print(f"ERROR check {result['failure']}")
        return 1
    for store in sorted(Path(result["stores"]).glob("*.db")):
        print(f"{store} (sha256 {_sha256(store)})")
    print(f"OK split into {result['stores']} (use it as a folder of stores)")
    return 0


def store_args(tool: str, argv: list) -> list:
    """The memory store paths among a tool's arguments (STORE_FLAGS); a
    --tree-db NAME=PATH gives its PATH, as recall_eval.tree_copies reads it."""
    out = []
    flags = STORE_FLAGS[tool]
    for i, token in enumerate(argv):
        flag, sep, value = token.partition("=")
        if flag not in flags:
            continue
        if not sep:
            if i + 1 >= len(argv):
                continue
            value = argv[i + 1]
        if flag == "--tree-db":
            name, eq, path = value.partition("=")
            if eq and TREE_NAME.fullmatch(name) and not Path(name).is_file():
                value = path
        out.append(value)
    return out


def _looks_like_path(text: str) -> bool:
    return os.path.isabs(text) or "/" in text or os.sep in text or text.startswith("~")


def path_args(tool: str, argv: list) -> list:
    """Every argument that names a path: the value of a PATH_FLAGS flag (as
    given, and the PATH of a NAME=PATH or LABEL=PATH value), and any other
    token or value that looks like one (absolute, a separator, ~)."""
    out = []
    for i, token in enumerate(argv):
        flag, sep, value = token.partition("=")
        if token.startswith("--") and not sep:
            continue                          # its value is the next token, seen on its own turn
        if token.startswith("--"):
            known = flag in PATH_FLAGS[tool]
        else:
            value = token
            known = i > 0 and argv[i - 1] in PATH_FLAGS[tool]
        name, eq, after = value.partition("=")
        candidate = after if eq and LABELLED.fullmatch(name) else value     # NAME=PATH, LABEL=PATH: the PATH
        if candidate and (known or _looks_like_path(candidate)):
            out.append(candidate)
    return list(dict.fromkeys(out))


def cmd_exec(run: Path, argv: list) -> int:
    run = Path(run).resolve()
    if not (run / RECORD).is_file():
        print(f"ERROR {run} is not a run folder (no {RECORD}); run prepare first")
        return 1
    if not argv or argv[0] not in TOOLS:
        print(f"ERROR exec runs {' or '.join(TOOLS)}: give its name first after --", file=sys.stderr)
        return 2
    tool, rest = argv[0], list(argv[1:])
    main = Path(json.loads((run / RECORD).read_text(encoding="utf-8"))["main"])
    # Nothing exec runs may open the checkout prepare copied: every path argument inside it is refused unless it
    # is inside the run folder (a store, a sample, an --out, an --out-dir alike).
    for value in path_args(tool, rest):
        target = Path(value).expanduser()
        if _inside(target, main) and not _inside(target, run):
            print(f"ERROR {value} is inside {main} and outside the run folder {run}; exec never opens the checkout "
                  f"prepare copied")
            return 1
    outside = [p for p in store_args(tool, rest) if not _inside(p, run)]
    if outside:
        print(f"ERROR memory store {outside[0]} is not inside the run folder {run}; exec reads copies there only")
        return 1
    if tool == "recall_timing":
        roots = [rest[i + 1] for i, t in enumerate(rest[:-1]) if t == "--code-root"] + \
                [t.partition("=")[2] for t in rest if t.startswith("--code-root=")]
        if any(Path(r).resolve() != CODE_ROOT.resolve() for r in roots):
            print(f"ERROR exec times this checkout's code only: --code-root {CODE_ROOT}")
            return 1
    try:
        with repointed(run, preload=(f"memory.{tool}",)):
            return importlib.import_module(f"memory.{tool}").main(rest)
    except PathsLeft as e:
        print(f"ERROR {e}")
        return 1


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    tail = []
    if "--" in argv:
        at = argv.index("--")
        argv, tail = argv[:at], argv[at + 1:]
    ap = argparse.ArgumentParser(allow_abbrev=False, description="This checkout's memory code on copies of another checkout's data "
                                             "(SIMP-D1-188)")
    sub = ap.add_subparsers(dest="command")
    p = sub.add_parser("prepare", allow_abbrev=False, help="copy a checkout's data into a run folder and make the memory copies")
    p.add_argument("--main", type=Path, required=True, help="the checkout whose data is copied (read only)")
    p.add_argument("--run", type=Path, required=True, help="the run folder (new or empty)")
    p = sub.add_parser("split-copy", allow_abbrev=False, help="memory_split's copy, split and check on a copy in a run folder")
    p.add_argument("--from", dest="source", type=Path, required=True, help="a memory.db copy inside the run folder")
    p.add_argument("--to", type=Path, required=True, help="a new folder inside the run folder")
    p = sub.add_parser("exec", allow_abbrev=False, help="recall_eval or recall_timing on the run folder's copies (arguments after --)")
    p.add_argument("--run", type=Path, required=True, help="the run folder prepare made")
    args = ap.parse_args(argv)
    if args.command is None:
        ap.print_usage(sys.stderr)
        print("error: a subcommand is required (prepare, split-copy, exec)", file=sys.stderr)
        return 2
    if args.command != "exec" and tail:
        print("error: arguments after -- go with exec only", file=sys.stderr)
        return 2
    if args.command == "prepare":
        return cmd_prepare(args.main, args.run)
    if args.command == "split-copy":
        return cmd_split_copy(args.source, args.to)
    return cmd_exec(args.run, tail)


if __name__ == "__main__":
    sys.exit(main())
