"""
Tool: Memory Database Manager
Purpose: SQLite CRUD operations for persistent memory entries with embedding support

Architecture:
- Markdown files for human-readable memory (MEMORY.md, daily logs)
- SQLite for structured storage and vector search: one store file per scope
  (project_resolver.get_memory_db_path), or one combined file holding every
  scope (the live memory.db until it is split, fixtures, copies); layout()
  says which (SIMP-D1-180)
- Embeddings stored as BLOBs for semantic search

Usage:
    python src/utils/agent_skills/memory/memory_db.py --action add --type fact --content "Important fact"
    python src/utils/agent_skills/memory/memory_db.py --action add --type preference --content "Dark mode enabled" --source user
    python src/utils/agent_skills/memory/memory_db.py --action search --query "preferences"
    python src/utils/agent_skills/memory/memory_db.py --action list [--type fact|preference|event|insight]
    python src/utils/agent_skills/memory/memory_db.py --action get --id SIMP-M-D1-005
    python src/utils/agent_skills/memory/memory_db.py --action delete --id SIMP-M-D1-005
    python src/utils/agent_skills/memory/memory_db.py --action stats
    python src/utils/agent_skills/memory/memory_db.py --action recent --hours 24

Dependencies:
    - sqlite3 (stdlib)
    - json (stdlib)

Output:
    JSON result with success status and data
"""

import sys
import json
import sqlite3
import argparse
import hashlib
import re
import subprocess
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any, Union

try:
    from .._common import MEMORY_DIR, row_to_dict as _base_row_to_dict, run_migrations, connect_db
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import MEMORY_DIR, row_to_dict as _base_row_to_dict, run_migrations, connect_db

# Database path
DB_PATH = MEMORY_DIR / "memory.db"

# Valid memory types
VALID_TYPES = ['fact', 'preference', 'event', 'insight', 'task', 'relationship', 'decision']

# Valid sources
VALID_SOURCES = ['user', 'inferred', 'session', 'external', 'system']


def _migrate_type_constraint(conn):
    """v2: rebuild memory_entries so the type CHECK constraint includes 'decision'.
    Internally guarded — no-op when the table is absent or already migrated."""
    cursor = conn.cursor()
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='memory_entries'")
    row = cursor.fetchone()
    if not row:
        return  # Table doesn't exist yet, will be created with correct constraint
    table_sql = row[0]
    if "'decision'" in table_sql:
        return  # Already migrated

    # Frozen literal DDL (SIMP-D2-040): this migration has shipped — building
    # it from the mutable VALID_TYPES constant meant editing the constant
    # silently rewrote history (migration 2 exists because that already
    # happened once). Never interpolate constants into shipped migrations.
    cursor.execute('ALTER TABLE memory_entries RENAME TO memory_entries_old')
    cursor.execute('''
        CREATE TABLE memory_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL CHECK(type IN ('fact', 'preference', 'event', 'insight', 'task', 'relationship', 'decision')),
            content TEXT NOT NULL,
            content_hash TEXT UNIQUE,
            source TEXT DEFAULT 'session' CHECK(source IN ('user', 'inferred', 'session', 'external', 'system')),
            confidence REAL DEFAULT 1.0,
            importance INTEGER DEFAULT 5 CHECK(importance BETWEEN 1 AND 10),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            last_accessed DATETIME,
            access_count INTEGER DEFAULT 0,
            embedding BLOB,
            embedding_model TEXT,
            tags TEXT,
            context TEXT,
            expires_at DATETIME,
            is_active INTEGER DEFAULT 1
        )
    ''')
    cursor.execute('''
        INSERT INTO memory_entries
        SELECT * FROM memory_entries_old
    ''')
    cursor.execute('DROP TABLE memory_entries_old')
    conn.commit()


# Schema/migration runs once per file per process (SIMP-D1-180): the resolved
# path of every file migrated so far. A value that is not a set (False or True
# left by an older caller or a test's monkeypatch) reads as an empty set.
_schema_ready: set = set()


def _open(path: Path):
    """A connection to one memory file, its migrations applied once per file
    per process (again when the file did not exist before this open)."""
    global _schema_ready
    if not isinstance(_schema_ready, set):
        _schema_ready = set()
    path = Path(path)
    existed = path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect_db(str(path))
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        # WAL: the protocol_gate hook reads this DB on every prompt while the live
        # session writes. Rollback journal made every prompt a lock-collision dice
        # roll — degraded gate markers, worst case a lost memory write after the
        # busy timeout. Readers and writers never block each other under WAL.
        # conversation_db has run WAL on this disk since day one. (SIMP-D2-035)
        conn.execute("PRAGMA journal_mode=WAL")

        key = str(path.resolve())
        if existed and key in _schema_ready:
            return conn

        run_migrations(conn, MIGRATIONS)
        _schema_ready.add(key)
        return conn
    except BaseException:
        conn.close()          # a failed open never leaves its connection behind (F39)
        raise


def get_connection(scope: Optional[str] = None, create: bool = False):
    """A connection to the memory store of `scope`, migrations applied once
    per file (SIMP-D1-180).

    Combined layout (layout()): every scope, and no scope, opens the one file
    DB_PATH, created when missing, as before the split.
    Split layout: `scope` is required (RuntimeError without one, so a caller
    not yet moved onto the stores fails loudly instead of reading the wrong
    file). A store that does not exist yet raises FileNotFoundError unless
    `create` (the write paths pass it): its folder is made then, except a
    registered project's own folder, which must exist."""
    if layout() == COMBINED:
        return _open(Path(DB_PATH))
    if scope is None:
        raise RuntimeError("memory is split into one store per scope: get_connection needs a scope "
                           "(memory_db.stores() lists them, read_scopes() reads several)")
    path = store_path(scope)
    if not path.is_file():
        if not create:
            raise FileNotFoundError(f"no memory store for scope '{scope}' at {path}")
        _check_store_folder(scope, path)
        conn = _open(path)
        _warn_if_not_ignored(path, scope)
        return conn
    return _open(path)


def _warn_if_not_ignored(path: Path, scope: Optional[str] = None) -> None:
    """After a write created a store file: one WARN line on stderr when the
    file sits in a git repository that does not ignore it (git check-ignore),
    so a 'git add -A' there would commit its memories. The write goes on;
    nothing in the repository is changed. Silent outside a repository, when
    git is missing or on any error, and for a commit_db project's store,
    which its repository tracks by design (F67)."""
    try:
        if scope is not None and _resolver().commits_db(_store_scope(scope)):
            return
        cwd = str(Path(path).parent)
        ignored = subprocess.run(["git", "check-ignore", "-q", Path(path).name], cwd=cwd, capture_output=True,
                                 timeout=5)
        if ignored.returncode != 1:          # 0: ignored; 128: no repository (or git failed)
            return
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=5)
        repo = str(Path(top.stdout.strip())) if top.returncode == 0 else cwd   # native, as on the store path
        print(f"WARN memory store {path} is not git-ignored in the repository {repo}: a 'git add -A' there "
              f"would commit its memories (add it to that repository's .gitignore)", file=sys.stderr)
    except Exception:
        pass


# --- stores: one memory file per scope (SIMP-D1-180) ---

COMBINED = "combined"   # one file holds every scope: the live memory.db until piece 4 splits it, fixtures, copies
SPLIT = "split"         # one file per scope (project_resolver.get_memory_db_path, or <folder>/<scope>.db)


def layout() -> str:
    """COMBINED or SPLIT. DB_PATH a folder (use_db(folder)): split, every
    store at <folder>/<scope>.db. DB_PATH the live default
    MEMORY_DIR / "memory.db": combined only while that file holds memory
    rows (_holds_memories; a missing, empty or table-less file is not one),
    split (the resolver's paths) otherwise. Any other DB_PATH (use_db(file),
    a test's file): combined on it."""
    path = Path(DB_PATH)
    if path.is_dir():
        return SPLIT
    if path.resolve() == (MEMORY_DIR / "memory.db").resolve() and not _holds_memories(path):
        return SPLIT
    return COMBINED


# Resolved paths of live combined files seen holding memories (they stay combined).
_combined_seen: set = set()


def _holds_memories(path: Path) -> bool:
    """True when the live combined file is a real memory database: a
    memory_entries table with at least one row. A missing, empty (0 bytes)
    or table-less file, or one with no row, is not (SIMP-D1-180: a stray
    sqlite3.connect on the absent file must not turn the split layout back to
    combined). Read-only, never creates the file. A file that cannot be read
    (locked, not a database) counts as one, so its error shows on open
    instead of the memories silently moving. A positive answer is kept for
    the process while the file is there."""
    key = str(Path(path).resolve())
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False
    except OSError:
        return True           # its folder cannot be entered: counts as one, the open shows the error
    if key in _combined_seen:
        return True
    try:
        conn = connect_db(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
        try:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_entries'"
                            ).fetchone() is None:
                return False
            held = conn.execute("SELECT 1 FROM memory_entries LIMIT 1").fetchone() is not None
        finally:
            conn.close()
    except sqlite3.Error:
        held = True
    if held:
        _combined_seen.add(key)
    return held


def _store_exists(path) -> bool:
    """Path.is_file() for a store file, True when that cannot be told (its
    folder cannot be entered: PermissionError, any OSError, F31). Such a store
    is listed like a present one, so a reader's open of it fails, is skipped
    by the readers that skip an unreadable store (the hooks, get_recent) and
    named where they name one; never a crash of the store listing itself."""
    try:
        return Path(path).is_file()
    except OSError:
        return True


def _store_folder() -> Optional[Path]:
    """The folder of use_db(folder), None for the live stores."""
    path = Path(DB_PATH)
    return path if path.is_dir() else None


def _store_scope(scope) -> str:
    """A scope as a store name: 'global' (the name before migration 8) is
    simplex_mind's store; None, '', 'auto' and '*' name no store."""
    if not isinstance(scope, str) or scope.strip() in ('', 'auto', '*'):
        raise ValueError(f"no memory store for scope {scope!r}: a scope name is required")
    scope = scope.strip()
    return BRAIN_SCOPE if scope == 'global' else scope


def store_path(scope: str) -> Path:
    """The file of `scope`'s memory store in the current layout: DB_PATH
    combined; <folder>/<scope>.db under use_db(folder); else
    project_resolver.get_memory_db_path. Creates nothing. ValueError for no
    scope, '*', 'auto', or a name that cannot be a file."""
    scope = _store_scope(scope)
    if layout() == COMBINED:
        return Path(DB_PATH)
    folder = _store_folder()
    if folder is not None:
        if not _resolver()._PROJECT_NAME_RE.fullmatch(scope):
            raise ValueError(f"scope {scope!r} cannot name a memory store file")
        return folder / f"{scope}.db"
    return _resolver().get_memory_db_path(scope)


def node_store(path: str) -> Path:
    """The store file holding the tree node at `path`: its root segment is its scope."""
    return store_path((path or "").strip().strip("/").split("/")[0])


def _registered_project(scope: str) -> bool:
    """True for a project registered in projects.yaml other than the brain."""
    return scope not in (BRAIN_SCOPE, YOU_SCOPE) and scope in _resolver().load_projects()


def synced_store(scope) -> bool:
    """True when `scope`'s store is shared between computers through git: a
    commit_db project's own database/memory.db in the split layout's live
    paths (project_resolver.commits_db). Never under use_db or combined."""
    try:
        return (layout() == SPLIT and _store_folder() is None
                and bool(_resolver().commits_db(_store_scope(scope))))
    except Exception:
        return False


def quiet_store(path) -> bool:
    """True for the store of a commit_db project other than the session's
    own (review minor 5, SIMP-D1-180): a read there (recall showing a memory,
    a search, get_entry) leaves no access count and no access-log row, so a
    session that only reads another project's memories does not change a
    file that project's git repository tracks. False on any error."""
    try:
        if layout() != SPLIT or _store_folder() is not None:
            return False
        session = _session_scope('auto')
        return any(name != session and _resolver().commits_db(name) and _same_file(store_path(name), path)
                   for name in _resolver().load_projects())
    except Exception:
        return False


def leaving_synced_store(old_scope, new_scope) -> Optional[str]:
    """The refusal text when a memory would leave a commit_db project's
    store for a store that is not synced (SIMP-D1-180, review finding 2): the
    merge driver reads a row gone from one computer's store as removed, so the
    other computer would lose it on its next pull while the new copy stays on
    this computer only. None when the move keeps it on both computers (into
    another synced store, or from a store that is not synced)."""
    if not synced_store(old_scope) or synced_store(new_scope):
        return None
    project = _store_scope(old_scope)
    return (f"the store of commit_db project '{project}' is shared with your other computers through git; "
            f"taking a memory out of it into scope '{new_scope}' (a store that is not shared) would remove it "
            f"from the other computers' stores on their next pull. To keep it on both computers, write the new "
            f"fact in the project's own scope (--scope {project})")


def _check_store_folder(scope: str, path: Path) -> None:
    """Before a store is created: a registered project's folder (the parent of
    its database/ folder) must exist; a store is never created for a project
    whose folder is missing (another machine's path, a deleted folder)."""
    if _store_folder() is None and _registered_project(scope) and not path.parent.parent.is_dir():
        raise FileNotFoundError(f"the folder of project '{scope}' ({path.parent.parent}) does not exist; "
                                f"its memory store is not created")


def _scope_order(names) -> List[str]:
    """'you', 'simplex_mind', the registered projects in projects.yaml order,
    then every other scope by name."""
    names = list(dict.fromkeys(names))
    registered = [p for p in _resolver().load_projects() if p not in (YOU_SCOPE, BRAIN_SCOPE)]
    head = [s for s in [YOU_SCOPE, BRAIN_SCOPE] + registered if s in names]
    return head + sorted(s for s in names if s not in head)


def stores(existing_only: bool = True) -> List[tuple]:
    """Every store to read, as (scope, path), you first, then simplex_mind,
    the registered projects and the rest by name.

    Combined: one entry per scope present in the file (its memories and tree
    nodes), all with the same path; [] when the file does not exist. Use
    store_files() to open each file once.
    Split: 'you', 'simplex_mind', every registered project and every other
    store file found (under use_db(folder) the folder's *.db, else
    project_resolver.get_memory_scopes_dir()). A registered project whose
    folder is missing is skipped. existing_only: only stores whose file
    exists; otherwise also the ones a write would create."""
    if layout() == COMBINED:
        path = Path(DB_PATH)
        if not path.is_file():
            return []
        conn = _open(path)
        try:
            names = [r[0] for r in conn.execute(
                "SELECT scope FROM memory_entries UNION SELECT scope FROM memory_nodes").fetchall() if r[0]]
        finally:
            conn.close()
        return [(name, path) for name in _scope_order(names)]
    folder = _store_folder()
    found = []
    for name in _scope_order([YOU_SCOPE, BRAIN_SCOPE] + list(_resolver().load_projects())):
        try:
            path = store_path(name)
        except ValueError:
            continue
        try:
            missing = folder is None and _registered_project(name) and not path.parent.parent.is_dir()
        except OSError:
            missing = False        # cannot be told: listed, its open says why (F31)
        if missing:
            continue
        if existing_only and not _store_exists(path):
            continue
        found.append((name, path))
    names = {name for name, _ in found}
    extra = folder if folder is not None else _resolver().get_memory_scopes_dir()
    try:
        extra_files = sorted(extra.glob("*.db")) if extra.is_dir() else []
    except OSError:
        extra_files = []           # a scopes folder that cannot be read lists nothing (F31)
    if extra_files:
        for path in extra_files:
            if path.stem not in names and _store_exists(path):
                found.append((path.stem, path))
                names.add(path.stem)
    return found


def store_files(existing_only: bool = True) -> List[Path]:
    """The distinct store files, in stores() order: open each once. Combined:
    [DB_PATH] (when it exists, with existing_only)."""
    if layout() == COMBINED:
        path = Path(DB_PATH)
        return [path] if _store_exists(path) or not existing_only else []
    files: List[Path] = []
    for _, path in stores(existing_only):
        if path not in files:
            files.append(path)
    return files


def _read_files(scopes=None) -> List[Path]:
    """The files a read of `scopes` (scope names; None or a '*' among them:
    every store; 'auto' the session's scope) opens. Combined: [DB_PATH],
    opened (and created when missing) as before the split. Split: the
    existing stores of those scopes, each once."""
    if layout() == COMBINED:
        return [Path(DB_PATH)]
    if scopes is None:
        return store_files()
    scopes = [_session_scope(s) if s in (None, 'auto') else s for s in scopes]
    if '*' in scopes:
        return store_files()
    files: List[Path] = []
    for scope in scopes:
        try:
            path = store_path(scope)
        except ValueError:
            continue
        if _store_exists(path) and path not in files:
            files.append(path)
    return files


def _rows_per_file(scopes, sql: str, params=(), skipped: Optional[list] = None) -> List[tuple]:
    """[(path, rows)] of `sql` run on each file _read_files(scopes) gives;
    every connection is closed before this returns. With a `skipped` list,
    in the split layout a store that cannot be opened or read is left out
    and (path, error text) appended to it instead of raising (the
    SessionStart digest, SIMP-D1-180); the combined file's error is raised."""
    out = []
    split = skipped is not None and layout() == SPLIT
    for path in _read_files(scopes):
        try:
            conn = _open(path)
        except (sqlite3.Error, OSError) as e:
            if not split:
                raise
            skipped.append((path, f"{type(e).__name__}: {e}"))
            continue
        try:
            out.append((path, conn.execute(sql, tuple(params)).fetchall()))
        except sqlite3.Error as e:
            if not split:
                raise
            skipped.append((path, f"{type(e).__name__}: {e}"))
        finally:
            conn.close()
    return out


def read_scopes(scopes, sql: str, params=()):
    """Yield every row `sql` returns from the store of each scope in `scopes`
    (an iterable of scope names, e.g. visible_scopes(...); None: every
    store), each store file read once. The caller's SQL carries its own
    filter (scope_predicate applies per file). A store that does not exist
    yields nothing. Rows are sqlite3.Row; each connection is closed before
    its rows are yielded."""
    for _, rows in _rows_per_file(scopes, sql, params):
        yield from rows


def _scope_of_prefix(prefix: str) -> Optional[str]:
    """The scope a memory id's first segment points to: SIMP simplex_mind,
    USER you, a registered project's ticket prefix that project; None for
    any other (an unregistered scope, an X-suffixed prefix)."""
    prefix = (prefix or "").upper()
    if prefix == "SIMP":
        return BRAIN_SCOPE
    if prefix == "USER":
        return YOU_SCOPE
    return _resolver().infer_project_from_prefix(prefix + "-")


def _candidate_files(value) -> List[Path]:
    """Split layout: the store files to look for an id in, the store its
    prefix points to first (a text id), then every other store. An integer
    id (before v7) is looked for in every store (_open_old_number)."""
    files = store_files()
    text = value.strip().lstrip("#").strip() if isinstance(value, str) else ""
    if "-M-" in text.upper():
        scope = _scope_of_prefix(text.split("-", 1)[0])
        if scope:
            try:
                first = store_path(scope)
            except ValueError:
                first = None
            if first in files:
                files.remove(first)
                files.insert(0, first)
    return files


def _open_entry(value):
    """(conn, text id, store path) for the memory `value` names (any form
    resolve_id accepts), the connection open on the store that holds it.
    Combined: the one file's connection, the id None when there is no such
    row. Split: (None, None, None) when no store holds it."""
    if layout() == COMBINED:
        conn = get_connection()
        try:
            return conn, _resolve_on(conn, value), Path(DB_PATH)
        except Exception:
            conn.close()
            raise
    if _old_number(value) is not None:
        return _open_old_number(value)
    for path in _candidate_files(value):
        conn = _open(path)
        try:
            entry_id = _resolve_on(conn, value)
        except Exception:
            conn.close()
            raise
        if entry_id is not None:
            return conn, entry_id, path
        conn.close()
    return None, None, None


def _old_number(value) -> Optional[int]:
    """The integer of an id from before v7 (471, "471", "#471"), else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        text = text[1:].strip() if text.startswith("#") else text
        if text.isascii() and text.isdigit():
            return int(text)
    return None


def from_this_computer(entry_id) -> bool:
    """True when a text memory id carries this computer's machine segment
    (<PREFIX>-M-<machine>-NNN), or when no machine id is configured (every
    row then counts as this computer's)."""
    machine = (_resolver().get_machine_id() or "").upper()
    return not machine or f"-M-{machine}-" in str(entry_id or "").upper()


def _open_old_number(value):
    """_open_entry for an id from before v7 in the split layout (ruling
    memory #703, F66): a commit_db store also holds the other computer's
    rows, whose old numbers were counted apart from this computer's, so the
    row whose id carries this computer's machine segment wins, wherever it
    is; else the first store that holds the number."""
    first = None
    for path in store_files():
        conn = _open(path)
        try:
            entry_id = _resolve_on(conn, value)
        except Exception:
            conn.close()
            raise
        if entry_id is None:
            conn.close()
            continue
        if from_this_computer(entry_id):
            if first is not None:
                first[0].close()
            return conn, entry_id, path
        if first is None:
            first = (conn, entry_id, path)
        else:
            conn.close()
    return first if first is not None else (None, None, None)


def locate_entry(value) -> Optional[Dict[str, Any]]:
    """{"id", "scope", "store"} of the memory `value` names (any form
    resolve_id accepts), found in its store: the one its prefix points to
    first, then every other. None when no store holds it."""
    conn, entry_id, path = _open_entry(value)
    try:
        if entry_id is None:
            return None
        row = conn.execute("SELECT scope FROM memory_entries WHERE id = ?", (entry_id,)).fetchone()
        return {"id": entry_id, "scope": row[0], "store": Path(path)}
    finally:
        if conn is not None:
            conn.close()


def _same_file(a, b) -> bool:
    return Path(a).resolve() == Path(b).resolve()


# The copy use_db() has swapped in, None on the live database (SIMP-D1-098).
_copy_path = None


def _loaded_modules() -> list:
    """Every loaded module object that is this file: the package module and the
    bare `memory_db` are two objects, each with its own DB_PATH."""
    me = Path(__file__).resolve()
    mods = []
    for name, mod in list(sys.modules.items()):
        if mod is None or not (name == "memory_db" or name.endswith(".memory_db")):
            continue
        source = getattr(mod, "__file__", None)
        if source and Path(source).resolve() == me and mod not in mods:
            mods.append(mod)
    return mods


def copy_in_use() -> Optional[Path]:
    """The copy use_db() points this process at, or None on the live database."""
    return _copy_path


def _live_store_paths() -> List[Path]:
    """Every file that is or would be a live memory store: the old combined
    MEMORY_DIR/memory.db, the store of 'you', 'simplex_mind' and each
    registered project at the resolver's path (existing or not), and each
    file under the scopes/ folder."""
    resolver = _resolver()
    paths = [MEMORY_DIR / "memory.db"]
    for scope in [YOU_SCOPE, BRAIN_SCOPE] + list(resolver.load_projects()):
        try:
            paths.append(resolver.get_memory_db_path(scope))
        except ValueError:
            continue
    for folder in (resolver.get_memory_scopes_dir(), MEMORY_DIR / "scopes"):
        if folder.is_dir():
            paths.extend(sorted(folder.glob("*.db")))
    return paths


def live_store_refusal(path, folder: bool = False) -> str:
    """Why an output at `path` (a report, a snapshot, a draft, a backup) may
    not be written, "" when it may (SIMP-D1-180). Refused, in either layout:
    a live memory store path (_live_store_paths: existing or not yet
    written), a path inside one (making it would turn the store's path into a
    folder), and a folder that holds one. With `folder` (an output folder its
    tool fills with new names) an existing folder that holds a store is
    allowed: only creating it could take the store's place."""
    target = Path(path).resolve()
    for live in _live_store_paths():
        live = Path(live).resolve()
        if target == live:
            return f"is the live memory database ({live})"
        if live in target.parents:
            return f"is inside the path of the live memory database ({live})"
        if target in live.parents and not (folder and target.is_dir()):
            return f"is a folder that holds the live memory database ({live})"
    return ""


def _live_store_folders() -> List[Path]:
    """Folders that hold live memory stores: database/memory/ (the combined
    file, you.db), database/ (simplex_mind's store), the scopes/ folder, and
    each registered project's database/ folder."""
    resolver = _resolver()
    folders = [MEMORY_DIR, MEMORY_DIR.parent, MEMORY_DIR / "scopes", resolver.get_memory_scopes_dir()]
    for scope in [YOU_SCOPE, BRAIN_SCOPE] + list(resolver.load_projects()):
        try:
            folders.append(resolver.get_memory_db_path(scope).parent)
        except ValueError:
            continue
    return folders


@contextmanager
def use_db(path):
    """While open, every reader and writer of memory.db in the process uses
    `path`, a copy of it (SIMP-D1-098). A file is the combined layout on that
    file; a folder is the split layout inside it, every store at
    <folder>/<scope>.db (SIMP-D1-180). DB_PATH is swapped on every loaded
    memory_db module object and _schema_ready reset so the copy gets its
    migrations; both are restored on exit, also on an exception. Refuses, with
    a ValueError, the live database, a folder of live stores and a path that
    does not exist: a copy is made first, never created empty."""
    path = Path(path)
    mods = _loaded_modules()
    for mod in mods:
        live = Path(mod.DB_PATH)
        if path.resolve() == live.resolve():
            raise ValueError(f"{path} is the live memory database ({live}); use_db needs a copy")
    stores_live = [Path(p).resolve() for p in _live_store_paths()]
    if path.is_dir():
        here = path.resolve()
        for live in [Path(f).resolve() for f in _live_store_folders()] + [p.parent for p in stores_live]:
            if live == here or here in live.parents:
                raise ValueError(f"{path} is or holds a folder of live memory stores ({live}); "
                                 f"use_db needs a folder of copies")
    elif path.resolve() in stores_live:
        raise ValueError(f"{path} is a live memory store; use_db needs a copy")
    elif not path.is_file():
        raise ValueError(f"no database file at {path}; make the copy first, use_db never creates one "
                         f"(the live database is {Path(DB_PATH)})")
    saved = [(mod, mod.DB_PATH, mod._schema_ready, mod._copy_path) for mod in mods]
    try:
        for mod in mods:
            mod.DB_PATH = path
            mod._schema_ready = set()
            mod._copy_path = path
        yield path
    finally:
        for mod, db_path, ready, copy in saved:
            mod.DB_PATH = db_path
            mod._schema_ready = ready
            mod._copy_path = copy


def _migration_1_base_schema(conn):
    """v1: base schema. Idempotent — pre-versioning DBs replay this as a no-op.
    DDL is frozen literal SQL (SIMP-D2-040) — never built from mutable constants."""
    cursor = conn.cursor()

    # Main memory entries table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS memory_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL CHECK(type IN ('fact', 'preference', 'event', 'insight', 'task', 'relationship', 'decision')),
            content TEXT NOT NULL,
            content_hash TEXT UNIQUE,
            source TEXT DEFAULT 'session' CHECK(source IN ('user', 'inferred', 'session', 'external', 'system')),
            confidence REAL DEFAULT 1.0,
            importance INTEGER DEFAULT 5 CHECK(importance BETWEEN 1 AND 10),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            last_accessed DATETIME,
            access_count INTEGER DEFAULT 0,
            embedding BLOB,
            embedding_model TEXT,
            tags TEXT,
            context TEXT,
            expires_at DATETIME,
            is_active INTEGER DEFAULT 1
        )
    ''')

    # Daily logs table (syncs with database/memory/logs/*.md files)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS daily_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date DATE NOT NULL UNIQUE,
            summary TEXT,
            raw_log TEXT,
            key_events TEXT,
            entry_count INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Memory access history for analytics
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS memory_access_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            memory_id INTEGER,
            access_type TEXT CHECK(access_type IN ('read', 'search', 'update', 'reference')),
            query TEXT,
            accessed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            session_id TEXT,
            FOREIGN KEY (memory_id) REFERENCES memory_entries(id)
        )
    ''')

    # Indexes for performance
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_type ON memory_entries(type)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_source ON memory_entries(source)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_created ON memory_entries(created_at)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_active ON memory_entries(is_active)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_importance ON memory_entries(importance)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_daily_logs_date ON daily_logs(date)')

    conn.commit()


def _migration_3_scope_provenance(conn):
    """v3: project-scoped recall + provenance (SIMP-D2-037).

    Writes were already tagged 'project:<name>' (SIMP-D2-022) but every read
    path recalled globally — cross-project pollution. scope makes the project
    a real column; provenance distinguishes who wrote the entry (foreground
    agent vs the future distiller, SIMP-D2-046).

    Backfill heuristic: the first 'project:<name>' tag wins; untagged entries
    stay 'global'. Entries written during a project session about global
    matters can be rescoped later via update_entry.

    DDL is frozen literal SQL — never built from mutable constants
    (SIMP-D2-040 discipline)."""
    cursor = conn.cursor()
    cursor.execute(
        "ALTER TABLE memory_entries ADD COLUMN scope TEXT NOT NULL DEFAULT 'global'"
    )
    cursor.execute(
        "ALTER TABLE memory_entries ADD COLUMN provenance TEXT NOT NULL DEFAULT 'agent'"
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_memory_scope ON memory_entries(scope)")

    rows = cursor.execute(
        "SELECT id, tags FROM memory_entries WHERE tags IS NOT NULL"
    ).fetchall()
    for row in rows:
        try:
            tags = json.loads(row['tags'])
        except (ValueError, TypeError):
            continue
        for tag in tags or []:
            if isinstance(tag, str) and tag.startswith('project:') and tag[8:]:
                cursor.execute(
                    'UPDATE memory_entries SET scope = ? WHERE id = ?',
                    (tag[8:], row['id'])
                )
                break
    conn.commit()


def _migration_4_supersede_authored(conn):
    """v4: supersede links + authorship date (SIMP-D2-093, MemPalace adoption).

    superseded_by — id of the entry that replaced this one; the old row is
    closed (is_active = 0, expires_at = the supersede instant) in the same
    transaction, so every reader's scope_predicate already excludes it and
    the chain stays walkable. expires_at is reused as the validity end
    ("valid_to") rather than adding a second boundary column.
    authored_at — when the fact was decided, as opposed to created_at, when
    it was filed; distiller approvals of old sessions carry the session date.
    Backfilled from created_at. Guarded ALTERs keep a crash mid-migration
    re-runnable. DDL is frozen literal SQL (SIMP-D2-040)."""
    cursor = conn.cursor()
    cols = {r[1] for r in cursor.execute("PRAGMA table_info(memory_entries)").fetchall()}
    if "superseded_by" not in cols:
        cursor.execute("ALTER TABLE memory_entries ADD COLUMN superseded_by INTEGER")
    if "authored_at" not in cols:
        cursor.execute("ALTER TABLE memory_entries ADD COLUMN authored_at DATETIME")
    cursor.execute("UPDATE memory_entries SET authored_at = created_at WHERE authored_at IS NULL")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_memory_superseded_by ON memory_entries(superseded_by)")
    conn.commit()


def _migration_5_repair_access_log_fk(conn):
    """v5: repair memory_access_log's foreign key (SIMP-D1-064).

    Migration 2 renames memory_entries to memory_entries_old before rebuilding
    it. SQLite >= 3.26 rewrites child-table FK references on RENAME, so on
    every DB that ran migration 2 the access log ended up REFERENCES
    "memory_entries_old" — a table the same migration then drops. Every row
    fails PRAGMA foreign_key_check (doctor db-integrity FAIL). Rebuild the
    table from the frozen v1 DDL, rows preserved, in one transaction; guarded
    no-op on healthy DBs. The rebuild creates the new table under a temporary
    name and renames it — nothing references memory_access_log, so that
    RENAME cannot repeat the defect. DDL is frozen literal SQL (SIMP-D2-040)."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='memory_access_log'").fetchone()
    if not row or "memory_entries_old" not in row[0]:
        return
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("DROP TABLE IF EXISTS memory_access_log_repair")
        conn.execute('''
            CREATE TABLE memory_access_log_repair (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_id INTEGER,
                access_type TEXT CHECK(access_type IN ('read', 'search', 'update', 'reference')),
                query TEXT,
                accessed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                session_id TEXT,
                FOREIGN KEY (memory_id) REFERENCES memory_entries(id)
            )
        ''')
        conn.execute('''
            INSERT INTO memory_access_log_repair (id, memory_id, access_type, query, accessed_at, session_id)
            SELECT id, memory_id, access_type, query, accessed_at, session_id FROM memory_access_log
        ''')
        conn.execute("DROP TABLE memory_access_log")
        conn.execute("ALTER TABLE memory_access_log_repair RENAME TO memory_access_log")
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _migration_6_memory_tree(conn):
    """v6: the memory tree (SIMP-L3-028, piece SIMP-L3-031).

    memory_nodes — context nodes. path is '<scope>/<context>/<sub-context>',
    its first segment the scope ('global' or a project name); a scope root's
    path is the scope itself and its parent_path NULL. name is the display
    name, embedding the vector of '<name>. <description>'. Deactivated, never
    deleted (a merged node keeps its row with is_active = 0).
    node_keywords — abstraction terms per node, one row per (node, term,
    source): 'miss'/'manual' rows survive a rebuild of the derived
    'name'/'description'/'member' rows, and readers take MAX(weight) per
    (node, term).
    memory_node_links — which memory hangs under which node; a memory can sit
    under several. memory_entries is untouched: the migration only adds
    tables and indexes. Idempotent (IF NOT EXISTS). DDL is frozen literal
    SQL (SIMP-D2-040)."""
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS memory_nodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT NOT NULL UNIQUE,
            scope TEXT NOT NULL,
            parent_path TEXT,
            name TEXT NOT NULL,
            description TEXT,
            embedding BLOB,
            embedding_model TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS node_keywords (
            node_id INTEGER NOT NULL REFERENCES memory_nodes(id),
            term TEXT NOT NULL,
            weight REAL NOT NULL DEFAULT 1.0,
            source TEXT NOT NULL CHECK (source IN ('name', 'description', 'member', 'miss', 'manual')),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (node_id, term, source)
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS memory_node_links (
            entry_id INTEGER NOT NULL REFERENCES memory_entries(id),
            node_id INTEGER NOT NULL REFERENCES memory_nodes(id),
            source TEXT NOT NULL CHECK (source IN ('write', 'backfill', 'miss', 'manual')),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (entry_id, node_id)
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_nodes_scope_parent ON memory_nodes(scope, parent_path)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_node_keywords_term ON node_keywords(term)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_node_links_node ON memory_node_links(node_id)')
    conn.commit()


_V7_FINGERPRINT = "SELECT COUNT(*), MAX(id), MAX(updated_at) FROM memory_entries"


def _has_v7_backup(backups: Path, fingerprint) -> bool:
    """True when a *-pre-memory-v7 copy already holds this state of the file:
    the same row count, highest id and latest update. A migration that keeps
    failing (in every hook, on every prompt) then copies the file once, while
    a file that changed since its last copy gets a new one. An unreadable
    copy does not count."""
    for copy in sorted(backups.glob("*-pre-memory-v7/memory.db")):
        try:
            other = connect_db(f"{copy.resolve().as_uri()}?mode=ro", uri=True)
            try:
                if tuple(other.execute(_V7_FINGERPRINT).fetchone()) == tuple(fingerprint):
                    return True
            finally:
                other.close()
        except sqlite3.Error:
            continue
    return False


def _backup_before_v7(conn) -> None:
    """The safety copy migration 7 takes of the live default database
    (MEMORY_DIR / "memory.db", no use_db copy in use) when it holds rows:
    the sqlite3 backup API into
    <MEMORY_DIR.parent>/backups/<UTC %Y%m%d-%H%M%SZ>-pre-memory-v7/memory.db,
    one stderr line naming it. Taken once per state of the file
    (_has_v7_backup). Test paths and copies are not backed up. A failed
    backup raises: the rebuild never runs on the live file without it."""
    if _copy_path is not None:
        return
    files = [r[2] for r in conn.execute("PRAGMA database_list").fetchall() if r[1] == "main"]
    if not files or not files[0]:
        return
    live = MEMORY_DIR / "memory.db"
    if not live.exists() or Path(files[0]).resolve() != live.resolve():
        return
    if conn.execute("SELECT 1 FROM memory_entries LIMIT 1").fetchone() is None:
        return
    backups = MEMORY_DIR.parent / "backups"
    if _has_v7_backup(backups, conn.execute(_V7_FINGERPRINT).fetchone()):
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    dest = backups / f"{stamp}-pre-memory-v7" / "memory.db"
    dest.parent.mkdir(parents=True, exist_ok=True)
    conn.commit()
    target = connect_db(str(dest))
    try:
        conn.backup(target)
    finally:
        target.close()
    print(f"NOTE memory.db backed up to {dest} before migration 7 (text memory ids)", file=sys.stderr)


def _migration_7_text_ids(conn):
    """v7: ticket-style text ids, <PREFIX>-M-<MACHINE>-NNN (SIMP-D1-180).

    memory_entries is rebuilt with id TEXT PRIMARY KEY, old_id INTEGER UNIQUE
    (the integer id a row had before v7; NULL for rows minted after) and
    superseded_by TEXT. Existing rows get ids minted in ascending old id order,
    one counter per prefix in memory_counter, and are inserted in that order so
    rowid order equals the old id order. superseded_by, memory_node_links.entry_id
    and memory_access_log.memory_id are rewritten through the same mapping
    (both columns become TEXT). A link to an entry that no longer exists is
    dropped and an access-log row pointing at one keeps a NULL memory_id: both
    already failed foreign_key_check. A superseded_by that points at a missing
    row keeps its old number as text. memory_nodes and node_keywords are
    untouched (node ids stay integer).

    Foreign keys (see _migration_5_repair_access_log_fk): the parent is never
    renamed while a child references it. The new tables are built under _v7
    names with their children referencing memory_entries(id), the old three
    are dropped, then the _v7 tables are renamed; nothing references a _v7
    name, so no RENAME rewrites a child's DDL. One transaction; a re-run after
    a crash finds id TEXT and returns. The live default file is backed up
    first (_backup_before_v7). Minting needs a machine id only when the file
    holds rows. DDL is frozen literal SQL (SIMP-D2-040)."""
    id_type = [r[2] for r in conn.execute("PRAGMA table_info(memory_entries)").fetchall() if r[1] == "id"]
    if not id_type or id_type[0].upper() == "TEXT":
        return
    # Rows need a machine id to be minted: refuse before the backup, so a
    # machine without one copies nothing on each of its failed opens.
    if (conn.execute("SELECT 1 FROM memory_entries LIMIT 1").fetchone() is not None
            and not _resolver().get_machine_id()):
        raise RuntimeError(MACHINE_ID_GUIDANCE)
    _backup_before_v7(conn)
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        # Checked again under the write lock: a second process that opened the
        # old file at the same moment waits here, then finds it migrated.
        id_type = [r[2] for r in conn.execute("PRAGMA table_info(memory_entries)").fetchall() if r[1] == "id"]
        if id_type[0].upper() == "TEXT":
            conn.rollback()
            return
        conn.execute("DROP TABLE IF EXISTS memory_entries_v7")
        conn.execute("DROP TABLE IF EXISTS memory_node_links_v7")
        conn.execute("DROP TABLE IF EXISTS memory_access_log_v7")
        conn.execute('''
            CREATE TABLE IF NOT EXISTS memory_counter (
                prefix TEXT PRIMARY KEY,
                next_num INTEGER NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE memory_entries_v7 (
                id TEXT PRIMARY KEY NOT NULL,
                type TEXT NOT NULL CHECK(type IN ('fact', 'preference', 'event', 'insight', 'task', 'relationship', 'decision')),
                content TEXT NOT NULL,
                content_hash TEXT UNIQUE,
                source TEXT DEFAULT 'session' CHECK(source IN ('user', 'inferred', 'session', 'external', 'system')),
                confidence REAL DEFAULT 1.0,
                importance INTEGER DEFAULT 5 CHECK(importance BETWEEN 1 AND 10),
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_accessed DATETIME,
                access_count INTEGER DEFAULT 0,
                embedding BLOB,
                embedding_model TEXT,
                tags TEXT,
                context TEXT,
                expires_at DATETIME,
                is_active INTEGER DEFAULT 1,
                scope TEXT NOT NULL DEFAULT 'global',
                provenance TEXT NOT NULL DEFAULT 'agent',
                superseded_by TEXT,
                authored_at DATETIME,
                old_id INTEGER UNIQUE
            )
        ''')
        conn.execute('''
            CREATE TABLE memory_node_links_v7 (
                entry_id TEXT NOT NULL REFERENCES memory_entries(id),
                node_id INTEGER NOT NULL REFERENCES memory_nodes(id),
                source TEXT NOT NULL CHECK (source IN ('write', 'backfill', 'miss', 'manual')),
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (entry_id, node_id)
            )
        ''')
        conn.execute('''
            CREATE TABLE memory_access_log_v7 (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_id TEXT,
                access_type TEXT CHECK(access_type IN ('read', 'search', 'update', 'reference')),
                query TEXT,
                accessed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                session_id TEXT,
                FOREIGN KEY (memory_id) REFERENCES memory_entries(id)
            )
        ''')
        rows = [dict(r) for r in conn.execute("SELECT * FROM memory_entries ORDER BY id").fetchall()]
        mapping = {}
        for row in rows:
            mapping[row["id"]] = _mint_id(conn, memory_prefix(row.get("scope"), row.get("tags")))
        for row in rows:
            sup = row.get("superseded_by")
            if sup is not None:
                sup = mapping.get(sup, str(sup))
            conn.execute('''
                INSERT INTO memory_entries_v7
                (id, type, content, content_hash, source, confidence, importance, created_at, updated_at,
                 last_accessed, access_count, embedding, embedding_model, tags, context, expires_at, is_active,
                 scope, provenance, superseded_by, authored_at, old_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (mapping[row["id"]], row["type"], row["content"], row["content_hash"], row["source"],
                  row["confidence"], row["importance"], row["created_at"], row["updated_at"],
                  row["last_accessed"], row["access_count"], row["embedding"], row["embedding_model"],
                  row["tags"], row["context"], row["expires_at"], row["is_active"], row["scope"],
                  row["provenance"], sup, row["authored_at"], row["id"]))
        for link in conn.execute(
                "SELECT entry_id, node_id, source, created_at FROM memory_node_links ORDER BY rowid").fetchall():
            if link[0] in mapping:
                conn.execute("INSERT INTO memory_node_links_v7 (entry_id, node_id, source, created_at) "
                             "VALUES (?, ?, ?, ?)", (mapping[link[0]], link[1], link[2], link[3]))
        for log in conn.execute("SELECT id, memory_id, access_type, query, accessed_at, session_id "
                                "FROM memory_access_log ORDER BY id").fetchall():
            conn.execute("INSERT INTO memory_access_log_v7 (id, memory_id, access_type, query, accessed_at, "
                         "session_id) VALUES (?, ?, ?, ?, ?, ?)",
                         (log[0], mapping.get(log[1]), log[2], log[3], log[4], log[5]))
        conn.execute("DROP TABLE memory_node_links")
        conn.execute("DROP TABLE memory_access_log")
        conn.execute("DROP TABLE memory_entries")
        conn.execute("ALTER TABLE memory_entries_v7 RENAME TO memory_entries")
        conn.execute("ALTER TABLE memory_node_links_v7 RENAME TO memory_node_links")
        conn.execute("ALTER TABLE memory_access_log_v7 RENAME TO memory_access_log")
        conn.execute('CREATE INDEX IF NOT EXISTS idx_memory_type ON memory_entries(type)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_memory_source ON memory_entries(source)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_memory_created ON memory_entries(created_at)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_memory_active ON memory_entries(is_active)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_memory_importance ON memory_entries(importance)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_memory_scope ON memory_entries(scope)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_memory_superseded_by ON memory_entries(superseded_by)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_memory_node_links_node ON memory_node_links(node_id)')
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _v8_ensure_unsorted(conn, scope: str):
    """Migration 8's '<scope>/unsorted' node id, the scope root and the node
    added when missing (as memory_tree.file_auto adds them: the root named
    after the scope, the unsorted node with the unsorted description); None
    when the path is held by a deactivated node. Returns (node id, added ids)."""
    added = []
    if conn.execute("SELECT 1 FROM memory_nodes WHERE path = ?", (scope,)).fetchone() is None:
        cur = conn.execute("INSERT INTO memory_nodes (path, scope, parent_path, name) VALUES (?, ?, NULL, ?)",
                           (scope, scope, scope))
        added.append(cur.lastrowid)
    path = f"{scope}/unsorted"
    row = conn.execute("SELECT id, is_active FROM memory_nodes WHERE path = ?", (path,)).fetchone()
    if row is None:
        cur = conn.execute("INSERT INTO memory_nodes (path, scope, parent_path, name, description) "
                           "VALUES (?, ?, ?, 'unsorted', 'Holds memories that no group fits yet.')",
                           (path, scope, scope))
        added.append(cur.lastrowid)
        return cur.lastrowid, added
    return (row[0] if row[1] else None), added


def _migration_8_split_global(conn):
    """v8: the 'global' scope splits into 'you' and 'simplex_mind' (SIMP-D1-180).

    memory_entries: a 'global' row tagged kind:you becomes 'you', every other
    'global' row (active or not, kind:brain or untagged) 'simplex_mind'. Ids
    and tags are unchanged. The tree: the 'global' root and every node below
    it become 'simplex_mind' and 'simplex_mind/...' (path, parent_path,
    scope; node ids unchanged; the root's default name 'global' becomes
    'simplex_mind' and its embedding of that name is cleared). On a built
    tree (an active node below a scope root) a 'you' root and 'you/unsorted'
    are added. Links: a memory hangs only under its own scope's nodes now. A
    link to a node of another scope is removed. On a built tree an active
    memory left with no link by that is linked under its own
    '<scope>/unsorted' (source 'backfill', the node and its root added when
    missing), and so is every active 'you' memory with no link. No other node
    is built: the weekly upkeep grows them out of unsorted. The keywords of
    every node whose members changed, of each added node and of the renamed
    root are rebuilt as memory_db._refresh_tree_nodes rebuilds them
    (memory_tree.rebuild_keywords), on this connection; a failure there is
    rolled back to before the rebuild and leaves the keywords as they were.

    One transaction, frozen literal SQL. Re-runnable: a second run finds no
    'global' row, no 'global' node and no cross-scope link, and changes
    nothing. A 'simplex_mind' node path already taken refuses the migration
    (RuntimeError) before anything is written."""
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        rows = conn.execute("SELECT id, tags FROM memory_entries WHERE scope = 'global'").fetchall()
        for entry_id, tags in rows:
            scope = "you" if "kind:you" in _tag_list(tags) else "simplex_mind"
            conn.execute("UPDATE memory_entries SET scope = ? WHERE id = ?", (scope, entry_id))

        nodes = conn.execute("SELECT id, path, parent_path FROM memory_nodes WHERE scope = 'global' "
                             "ORDER BY path").fetchall()
        renamed = [(node_id, "simplex_mind" + path[len("global"):],
                    None if parent is None else "simplex_mind" + parent[len("global"):])
                   for node_id, path, parent in nodes]
        for _, new_path, _ in renamed:
            if conn.execute("SELECT 1 FROM memory_nodes WHERE path = ?", (new_path,)).fetchone() is not None:
                raise RuntimeError(f"memory.db migration 8: node path {new_path} already exists; the "
                                   f"'global' tree cannot be renamed to 'simplex_mind'")
        for node_id, new_path, new_parent in renamed:
            conn.execute("UPDATE memory_nodes SET path = ?, parent_path = ?, scope = 'simplex_mind', "
                         "updated_at = CURRENT_TIMESTAMP WHERE id = ?", (new_path, new_parent, node_id))
        touched = set()
        root = conn.execute("SELECT id FROM memory_nodes WHERE path = 'simplex_mind' AND name = 'global'").fetchone()
        if root is not None:
            conn.execute("UPDATE memory_nodes SET name = 'simplex_mind', embedding = NULL, embedding_model = NULL "
                         "WHERE id = ?", (root[0],))
            touched.add(root[0])

        built = conn.execute("SELECT 1 FROM memory_nodes WHERE is_active = 1 AND parent_path IS NOT NULL "
                             "LIMIT 1").fetchone() is not None
        unsorted = {}
        if built:
            unsorted["you"], added = _v8_ensure_unsorted(conn, "you")
            touched.update(added)

        crossing = conn.execute(
            "SELECT l.entry_id, l.node_id, e.scope FROM memory_node_links l "
            "JOIN memory_nodes n ON n.id = l.node_id JOIN memory_entries e ON e.id = l.entry_id "
            "WHERE n.scope != e.scope ORDER BY e.rowid, l.node_id").fetchall()
        lost = {}
        for entry_id, node_id, scope in crossing:
            conn.execute("DELETE FROM memory_node_links WHERE entry_id = ? AND node_id = ?", (entry_id, node_id))
            touched.add(node_id)
            lost[entry_id] = scope
        refile = []
        if built:   # an unbuilt tree files nothing: memory_tree.file_auto's rule
            refile = list(lost.items())
            refile += [(r[0], "you") for r in conn.execute(
                "SELECT id FROM memory_entries WHERE scope = 'you' ORDER BY rowid").fetchall()
                if r[0] not in lost]
        for entry_id, scope in refile:
            if conn.execute("SELECT 1 FROM memory_entries WHERE id = ? AND is_active = 1",
                            (entry_id,)).fetchone() is None:
                continue
            if conn.execute("SELECT 1 FROM memory_node_links WHERE entry_id = ? LIMIT 1",
                            (entry_id,)).fetchone() is not None:
                continue
            if scope not in unsorted:
                unsorted[scope], added = _v8_ensure_unsorted(conn, scope)
                touched.update(added)
            if unsorted[scope] is None:
                continue
            conn.execute("INSERT OR IGNORE INTO memory_node_links (entry_id, node_id, source) "
                         "VALUES (?, ?, 'backfill')", (entry_id, unsorted[scope]))
            touched.add(unsorted[scope])

        if touched:
            conn.execute("SAVEPOINT v8_keywords")
            factory = conn.row_factory
            conn.row_factory = sqlite3.Row
            try:
                try:
                    from . import memory_tree
                except ImportError:
                    import memory_tree
                for node_id in sorted(touched):
                    memory_tree.rebuild_keywords(node_id, conn=conn)
                conn.execute("RELEASE v8_keywords")
            except Exception as e:
                conn.execute("ROLLBACK TO v8_keywords")
                conn.execute("RELEASE v8_keywords")
                # The move itself stands; only the keywords stay as they were (F16).
                print(f"WARN memory migration 8: rebuilding the keywords of {len(touched)} tree node(s) failed "
                      f"({type(e).__name__}: {e}); their keywords are stale until `simplex memory tree "
                      f"maintain` runs", file=sys.stderr)
            finally:
                conn.row_factory = factory
        conn.commit()
    except Exception:
        conn.rollback()
        raise


MIGRATIONS = [
    (1, _migration_1_base_schema),
    (2, _migrate_type_constraint),
    (3, _migration_3_scope_provenance),
    (4, _migration_4_supersede_authored),
    (5, _migration_5_repair_access_log_fk),
    (6, _migration_6_memory_tree),
    (7, _migration_7_text_ids),
    (8, _migration_8_split_global),
]


# --- text memory ids (SIMP-D1-180) ---

MACHINE_ID_GUIDANCE = (
    "No machine id configured — add a top-level `machine: <ID>` key to "
    "projects.yaml (e.g. `machine: L1` for laptop 1, `machine: D1` for "
    "desktop 1). Memory IDs embed it so machines never mint colliding IDs."
)


def _resolver():
    try:
        from .. import project_resolver
    except ImportError:
        import project_resolver
    return project_resolver


def _tag_list(tags) -> List[str]:
    """Tags as a list of stripped strings, from a list or the stored JSON text."""
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except ValueError:
            return []
    if not isinstance(tags, (list, tuple)):
        return []
    return [t.strip() for t in tags if isinstance(t, str)]


def _split_global(tags) -> str:
    """Where a 'global' entry goes since migration 8 (SIMP-D1-180): 'you'
    when its tags hold kind:you, else 'simplex_mind'."""
    return YOU_SCOPE if "kind:you" in _tag_list(tags) else BRAIN_SCOPE


def memory_prefix(scope: Optional[str], tags=None) -> str:
    """The first segment of a memory id (SIMP-D1-180): scope 'you' gives
    USER, 'simplex_mind' SIMP; 'global' (a row read before migration 8) gives
    USER when the tags hold kind:you, else SIMP; a project registered in
    projects.yaml gives its ticket prefix; any other scope gives itself
    upper-cased with everything but A-Z and 0-9 removed, MEM when nothing is
    left. Registration is read from projects.yaml itself (load_projects), so
    an unregistered name never falls back to the brain's SIMP. An
    unregistered scope whose prefix equals SIMP, USER or the ticket prefix of
    a project registered on this machine gets an X added until it differs
    ('simp' -> SIMPX): ids minted in its own store cannot then collide with
    another store's (SIMP-D1-180)."""
    scope = (scope or "global").strip()
    if scope == "you":
        return "USER"
    if scope == "simplex_mind":
        return "SIMP"
    if scope == "global":
        return "USER" if "kind:you" in _tag_list(tags) else "SIMP"

    def clean(text):
        return "".join(ch for ch in str(text or "").upper() if ch.isascii() and ch.isalnum())
    projects = _resolver().load_projects()
    proj = projects.get(scope)
    if proj:
        prefix = clean(proj.get("ticket_prefix"))
        if prefix:
            return prefix
    prefix = "".join(ch for ch in scope.upper() if "A" <= ch <= "Z" or "0" <= ch <= "9") or "MEM"
    taken = {"SIMP", "USER"} | {clean(p.get("ticket_prefix")) for name, p in projects.items() if name != scope}
    while prefix in taken:
        prefix += "X"
    return prefix


def _mint_id(conn, prefix: str) -> str:
    """Next <PREFIX>-M-<MACHINE>-NNN on an open connection, inside the caller's
    transaction: NNN zero-padded to 3 digits and continuing past 999, one
    counter per prefix. Raises RuntimeError with MACHINE_ID_GUIDANCE when
    projects.yaml has no machine id."""
    machine = _resolver().get_machine_id()
    if not machine:
        raise RuntimeError(MACHINE_ID_GUIDANCE)
    conn.execute("INSERT OR IGNORE INTO memory_counter (prefix, next_num) VALUES (?, 1)", (prefix,))
    conn.execute("UPDATE memory_counter SET next_num = next_num + 1 WHERE prefix = ?", (prefix,))
    num = conn.execute("SELECT next_num - 1 FROM memory_counter WHERE prefix = ?", (prefix,)).fetchone()[0]
    return f"{prefix}-M-{machine}-{num:03d}"


def _resolve_on(conn, value) -> Optional[str]:
    """resolve_id on an open connection."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        old = value
    elif isinstance(value, str):
        text = value.strip()
        if text.startswith("#"):
            text = text[1:].strip()
        if "-M-" in text.upper():
            row = conn.execute("SELECT id FROM memory_entries WHERE id = ?", (text.upper(),)).fetchone()
            return row[0] if row else None
        if not (text.isascii() and text.isdigit()):
            return None
        old = int(text)
    else:
        return None
    row = conn.execute("SELECT id FROM memory_entries WHERE old_id = ?", (old,)).fetchone()
    return row[0] if row else None


def resolve_id(value) -> Optional[str]:
    """The stored text id an id given by a person or a caller names: a text id
    in any letter case returns the stored id when the row exists; 471, "471"
    and "#471" return the id of the row whose old_id is 471 (an id from
    before v7). Anything else, or no such row, returns None. Split layout:
    the store the id's prefix points to is searched first, then every other
    store; an old integer id in every store, a row whose id carries this
    computer's machine segment first (ruling memory #703)."""
    conn, entry_id, _ = _open_entry(value)
    if conn is not None:
        conn.close()
    return entry_id


def normalize_datetime(value: Optional[str]) -> Optional[str]:
    """Coerce a user/ISO date into the DB's CURRENT_TIMESTAMP shape
    ('YYYY-MM-DD HH:MM:SS', UTC) so string comparisons against created_at
    stay valid. Accepts 'YYYY-MM-DD' (midnight), 'YYYY-MM-DD HH:MM:SS' and
    ISO-8601 with 'T' / trailing 'Z'. Returns None for None; raises
    ValueError for anything else."""
    if value is None:
        return None
    s = str(value).strip()
    if s.endswith("Z"):
        s = s[:-1]
    s = s.replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    raise ValueError(f"unrecognised date {value!r} — use YYYY-MM-DD or YYYY-MM-DD HH:MM:SS")


BRAIN_SCOPE = 'simplex_mind'   # the session's scope with no project active (SIMP-D1-180)
YOU_SCOPE = 'you'               # rules about how the user works, seen from every scope


def _default_scope() -> str:
    """Resolve 'auto' scope: the active project's name, or 'simplex_mind' on
    the brain branches (no project active). A resolver failure fails open to
    '*' (unfiltered) — availability beats precision for recall."""
    try:
        try:
            from ..project_resolver import get_active_project
        except ImportError:
            from project_resolver import get_active_project
        active = get_active_project()
        return active['name'] if active else BRAIN_SCOPE
    except Exception:
        return '*'


def _session_scope(scope: Optional[str]) -> str:
    """A scope value as the session's scope: None and 'auto' resolve
    (_default_scope, '*' on a resolver failure); 'global', the name before
    migration 8, reads as 'simplex_mind'; anything else passes through."""
    if scope in (None, 'auto'):
        scope = _default_scope()
    return BRAIN_SCOPE if scope == 'global' else scope


def visible_scopes(scope: Optional[str]) -> Optional[tuple]:
    """The scopes an entry of `scope` (or a session in it) sees: itself plus
    'you'; 'you' alone for 'you'; None (every scope) for '*'. 'auto', None and
    'global' as _session_scope reads them."""
    scope = _session_scope(scope)
    if scope == '*':
        return None
    return (YOU_SCOPE,) if scope == YOU_SCOPE else (scope, YOU_SCOPE)


def scope_predicate(project_scope: str = 'auto', include_inactive: bool = False):
    """The one active-memory predicate every read path shares (SIMP-D2-037):
    active + unexpired + scope-visible. Returns (sql_fragment, params).

    project_scope values (visible_scopes):
        'auto'   — the session's scope (the active project, else
                   'simplex_mind') plus 'you'; the listing default
        '<name>' — that scope's entries plus 'you' ('simplex_mind' too)
        'you'    — 'you' entries only
        'global' — read as 'simplex_mind' (the name before migration 8)
        '*'      — no scope filter (--all-projects)
    include_inactive (SIMP-D1-183: a search that looks deeper) keeps the
    scope part and drops the active and expiry tests, so replaced, retired
    and expired entries match too (entry_state says which each is).
    Centralizing this is what fixed expiry being honored by list but ignored
    by every search path."""
    parts = [] if include_inactive else [
        'is_active = 1 AND (expires_at IS NULL OR expires_at > datetime("now"))']
    scopes = visible_scopes(project_scope)
    params = []
    if scopes is not None:
        parts.append(f"scope IN ({', '.join('?' * len(scopes))})")
        params = list(scopes)
    return (' AND '.join(parts) or '1 = 1'), params


_RETIRED_NOTE = re.compile(r'retired \d{4}-\d{2}-\d{2}: ')
_RESTORED_NOTE = re.compile(r'restored \d{4}-\d{2}-\d{2}: ')


def entry_state(row) -> str:
    """What a memory row is (SIMP-D1-183), in this order: 'superseded' when
    superseded_by is set; 'retired' when is_active = 0; 'expired' when
    expires_at is past (the string comparison scope_predicate's SQL makes
    against datetime("now")); else 'active'. Retire and supersede both also
    set expires_at, so the order decides. row: a dict or sqlite3.Row with
    those columns; a missing column reads as unset."""
    row = row if isinstance(row, dict) else dict(row)
    if row.get('superseded_by'):
        return 'superseded'
    if row.get('is_active', 1) == 0:
        return 'retired'
    expires = row.get('expires_at')
    if expires is not None and str(expires) <= datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'):
        return 'expired'
    return 'active'


def retired_note(context: Optional[str]) -> Optional[str]:
    """The 'retired <date>: <reason>' part retire_entry appended to a
    context: the last one, to the end of the context; None when there is
    none or a 'restored <date>:' note follows it."""
    found = list(_RETIRED_NOTE.finditer(context or ''))
    if not found:
        return None
    start = found[-1].start()
    if any(m.start() > start for m in _RESTORED_NOTE.finditer(context)):
        return None
    return context[start:].strip() or None


def state_fields(row) -> Dict[str, Any]:
    """The keys a search result carries when it also searched inactive
    entries (SIMP-D1-183): 'state' (entry_state), plus 'superseded_by' for a
    superseded row and 'retired_note' (retired_note, or None) for a retired one."""
    row = row if isinstance(row, dict) else dict(row)
    state = entry_state(row)
    fields: Dict[str, Any] = {"state": state}
    if state == 'superseded':
        fields["superseded_by"] = row.get('superseded_by')
    elif state == 'retired':
        fields["retired_note"] = retired_note(row.get('context'))
    return fields


def scope_is_near(scope: Optional[str], current: Optional[str], cfg=None, named=()) -> bool:
    """True when a memory of `scope` is near the session scope `current`
    (review fix 4, SIMP-D1-180): the current scope, 'you', or a scope in
    `named` while cfg.name_boost is on; every scope when current is '*'.
    Recall's unsorted tier admits a memory that is not near only on its
    weighted score (memory_recall.analyse). Same readings as scope_weight."""
    current = _session_scope(current)
    if current == '*':
        return True
    scope = BRAIN_SCOPE if scope == 'global' else scope
    if scope in (current, YOU_SCOPE):
        return True
    try:
        from . import memory_tree
    except ImportError:
        import memory_tree
    return bool(memory_tree.resolve_config(cfg).name_boost and scope in named)


def scope_weight(scope: Optional[str], current: Optional[str], cfg=None, named=()) -> float:
    """The factor recall and search put on a memory of `scope` seen from the
    session scope `current` (SIMP-D1-180: current project > you > other
    projects): 1.0 for the current scope, and for a scope in `named`
    (memory_tree.named_scopes: the user named it) while cfg.name_boost is on;
    cfg.root_you for 'you'; cfg.root_other for any other (cfg a
    memory_tree.RecallConfig, None = LIVE, as memory_tree.walk_roots weighs
    the tree roots). `current` '*' weighs every scope 1.0; 'auto', None and
    'global' as _session_scope reads them, and so is a 'global' `scope`."""
    current = _session_scope(current)
    if current == '*':
        return 1.0
    scope = BRAIN_SCOPE if scope == 'global' else scope
    if scope == current:
        return 1.0
    try:
        from . import memory_tree
    except ImportError:
        import memory_tree
    cfg = memory_tree.resolve_config(cfg)
    if scope == YOU_SCOPE:
        return cfg.root_you
    return 1.0 if cfg.name_boost and scope in named else cfg.root_other


def row_to_dict(row) -> Optional[Dict]:
    """Convert sqlite3.Row to dictionary. Unlike the shared base helper, this
    one strips the raw embedding blob from output — memory rows are shown to
    humans/agents and a multi-KB binary field would drown the useful columns."""
    d = _base_row_to_dict(row)
    if d and d.get('embedding'):
        d['has_embedding'] = True
        del d['embedding']
    return d


def compute_content_hash(content: str) -> str:
    """Compute hash of content for deduplication."""
    return hashlib.sha256(content.strip().lower().encode()).hexdigest()[:16]


def add_entry(
    content: str,
    entry_type: str = 'fact',
    source: str = 'session',
    confidence: float = 1.0,
    importance: int = 5,
    tags: Optional[List[str]] = None,
    context: Optional[str] = None,
    expires_at: Optional[str] = None,
    scope: Optional[str] = None,
    provenance: str = 'agent',
    authored_at: Optional[str] = None
) -> Dict[str, Any]:
    """
    Add a new memory entry.

    Args:
        content: The memory content
        entry_type: Type of memory (fact, preference, event, insight, task, relationship)
        source: Source of memory (user, inferred, session, external, system)
        confidence: Confidence score 0-1
        importance: Importance level 1-10
        tags: Optional list of tags
        context: Optional context about when/why this was learned
        expires_at: Optional expiration datetime
        scope: a project name, 'simplex_mind' or 'you'. None resolves from
               the active project, else 'simplex_mind' (SIMP-D2-037,
               SIMP-D1-180) — pass 'you' explicitly for a rule about how the
               user works, true everywhere. 'global' (an old caller, a
               distiller candidate queued before migration 8) is stored as
               migration 8 sorts it: 'you' with the tag kind:you, else
               'simplex_mind'.
        provenance: who wrote this ('agent', 'user', 'distiller', ...)
        authored_at: when the fact was decided (SIMP-D2-093); None = now,
               the same instant as created_at. Any shape normalize_datetime
               accepts.

    The entry is written in its scope's store (SIMP-D1-180), created when it
    does not exist yet; a registered project whose folder is missing is
    refused.

    Returns:
        dict with success status and entry data
    """
    fields = dict(content=content, entry_type=entry_type, source=source, confidence=confidence,
                  importance=importance, tags=tags, context=context, expires_at=expires_at, scope=scope,
                  provenance=provenance, authored_at=authored_at)
    conn, error = _store_for_insert(fields)
    if error:
        return error
    try:
        return _insert_entry(conn, commit=True, **fields)
    finally:
        conn.close()


def _target_scope(scope, tags) -> Optional[str]:
    """The scope an entry is stored in: resolve_scope, then 'global' as
    migration 8 sorts it. None for a value that is no scope."""
    scope = resolve_scope(scope)
    if not isinstance(scope, str) or not scope.strip():
        return None
    scope = scope.strip()
    return _split_global(tags) if scope == 'global' else scope


def _store_for_insert(fields: Dict[str, Any]):
    """(connection, None) on the store the new entry belongs in, or (None,
    error dict) when the entry is refused before any store is opened. The
    combined layout opens its one file as before (_insert_entry then reports
    any invalid field)."""
    if layout() == COMBINED:
        return get_connection(), None
    error = _invalid_fields(fields.get('entry_type', 'fact'), fields.get('source', 'session'),
                            fields.get('importance', 5), fields.get('confidence', 1.0), fields.get('authored_at'))
    if error:
        return None, error
    scope = _target_scope(fields.get('scope'), fields.get('tags'))
    if scope is None:
        return None, {"success": False,
                      "error": f"Invalid scope {fields.get('scope')!r} — a project name, 'simplex_mind' or 'you'"}
    try:
        return get_connection(scope, create=True), None
    except (ValueError, FileNotFoundError) as e:
        return None, {"success": False, "error": str(e)}


def _invalid_fields(entry_type, source, importance, confidence, authored_at) -> Optional[Dict[str, Any]]:
    """The error dict _insert_entry returns for an invalid field, else None."""
    if entry_type not in VALID_TYPES:
        hint = " ('note' entries are log-only — use memory_write.py)" if entry_type == 'note' else ""
        return {"success": False, "error": f"Invalid type. Must be one of: {VALID_TYPES}{hint}"}
    if source not in VALID_SOURCES:
        return {"success": False, "error": f"Invalid source. Must be one of: {VALID_SOURCES}"}
    if not isinstance(importance, int) or not 1 <= importance <= 10:
        return {"success": False, "error": f"Invalid importance {importance!r} — must be an integer 1-10"}
    if not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        return {"success": False, "error": f"Invalid confidence {confidence!r} — must be a number 0-1"}
    try:
        normalize_datetime(authored_at)
    except ValueError as e:
        return {"success": False, "error": f"Invalid authored_at: {e}"}
    return None


def _insert_entry(conn, content: str, entry_type: str = 'fact', source: str = 'session',
                  confidence: float = 1.0, importance: int = 5, tags: Optional[List[str]] = None,
                  context: Optional[str] = None, expires_at: Optional[str] = None,
                  scope: Optional[str] = None, provenance: str = 'agent',
                  authored_at: Optional[str] = None, commit: bool = True) -> Dict[str, Any]:
    """Validate + insert on an open connection. add_entry() wraps it with its
    own connection; supersede_entry() reuses it inside one transaction so the
    insert and the close of the old row commit or roll back together."""
    error = _invalid_fields(entry_type, source, importance, confidence, authored_at)
    if error:
        return error
    authored_at = normalize_datetime(authored_at)

    content_hash = compute_content_hash(content)
    cursor = conn.cursor()

    # Check for duplicate
    cursor.execute('SELECT * FROM memory_entries WHERE content_hash = ?', (content_hash,))
    existing = cursor.fetchone()
    if existing:
        # content_hash is UNIQUE: identical text can never be a second row, so the
        # caller is told what the row on file is (SIMP-D4-008).
        return {
            "success": False,
            "error": "Duplicate content already exists",
            "existing_id": existing['id'],
            "existing_content": existing['content'],
            "existing_state": entry_state(existing),
            "existing_superseded_by": existing['superseded_by'],
            "existing_scope": existing['scope'],
        }

    tags_json = json.dumps(tags) if tags else None

    scope = resolve_scope(scope)
    if not isinstance(scope, str) or not scope.strip():
        return {"success": False, "error": f"Invalid scope {scope!r} — a project name, 'simplex_mind' or 'you'"}
    if scope.strip() == 'global':
        scope = _split_global(tags)
    if not isinstance(provenance, str) or not provenance.strip():
        return {"success": False, "error": f"Invalid provenance {provenance!r}"}

    # The id is minted in the insert's transaction (SIMP-D1-180): a failed
    # insert rolls the counter back with it.
    entry_id = _mint_id(conn, memory_prefix(scope.strip(), tags))

    # authored_at defaults to the row's own created_at: CURRENT_TIMESTAMP is
    # evaluated once per statement, so both columns get the same instant.
    cursor.execute('''
        INSERT INTO memory_entries
        (id, type, content, content_hash, source, confidence, importance, tags, context, expires_at, scope,
         provenance, authored_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))
    ''', (entry_id, entry_type, content, content_hash, source, confidence, importance, tags_json, context,
          expires_at, scope.strip(), provenance.strip(), authored_at))

    if commit:
        conn.commit()

    # Fetch the created entry
    cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
    entry = row_to_dict(cursor.fetchone())

    return {"success": True, "entry": entry, "message": f"Memory entry created with ID {entry_id}"}


def resolve_scope(scope: Optional[str]) -> Optional[str]:
    """None -> the active project's name (else 'simplex_mind'); the
    resolver's failure wildcard '*' is never stored. Explicit values pass
    through."""
    if scope is None:
        scope = _default_scope()
        if scope == '*':
            scope = BRAIN_SCOPE
    return scope


def _memory_tree():
    try:
        from . import memory_tree
    except ImportError:
        import memory_tree
    return memory_tree


def _refresh_tree_keywords(entry_id: str, store: Optional[Path] = None) -> None:
    """Rebuild the keywords of every memory-tree node the entry hangs under
    (SIMP-L3-031 F1): retiring, restoring, superseding or editing an entry
    changes which terms its nodes draw from it. Called after the change has
    committed. Lazy import (memory_tree imports this module); a no-op when the
    entry has no links or the tree tables do not exist; never raises, so the
    caller's result never changes. Split layout: on `store`, the file that
    holds the entry and its scope's tree."""
    try:
        if layout() == COMBINED or store is None:
            _memory_tree().rebuild_for_entry(entry_id)
            return
        conn = _open(store)
        try:
            _rebuild_on(conn, [n['id'] for n in _linked_nodes(conn, entry_id)])
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


def _refresh_tree_nodes(node_ids: List[int], store: Optional[Path] = None) -> None:
    """Rebuild the keywords of these memory-tree nodes (a hard delete has
    already removed the entry's links, so the entry no longer leads to them).
    Same lazy import, never raises; split layout: the nodes of `store`."""
    if not node_ids:
        return
    try:
        if layout() == COMBINED or store is None:
            _memory_tree().rebuild_nodes(node_ids)
            return
        conn = _open(store)
        try:
            _rebuild_on(conn, node_ids)
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


def _rebuild_on(conn, node_ids) -> None:
    """memory_tree.rebuild_keywords for each node, on an open connection; the caller commits."""
    tree = _memory_tree()
    for node_id in sorted(set(node_ids)):
        tree.rebuild_keywords(node_id, conn=conn)


def _linked_nodes(conn, entry_id: str, active_only: bool = False) -> list:
    """(id, path, scope) of the memory-tree nodes the entry hangs under; []
    when the tree tables do not exist."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_node_links'").fetchone() is None:
        return []
    sql = ("SELECT n.id, n.path, n.scope FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
           "WHERE l.entry_id = ?" + (" AND n.is_active = 1" if active_only else "") + " ORDER BY n.path")
    return conn.execute(sql, (entry_id,)).fetchall()


def supersede_entry(old_id: Union[str, int], **new_entry) -> Dict[str, Any]:
    """Replace one entry with another at a single instant (SIMP-D2-093;
    MemPalace's KG supersede()). One transaction: insert the successor, then
    close the predecessor — is_active = 0, expires_at = now (its validity
    end), superseded_by = the new id — so scope_predicate() hides it on every
    read path while entry_chain() can still walk it. The successor's context
    records 'supersedes <old id>'. old_id is any form resolve_id accepts.

    The successor is written in new_entry's scope, or in the predecessor's
    when none is given (review fix 2, SIMP-D1-180). Across scopes it is the
    same (user ruling 2026-10-31): the predecessor keeps the superseded_by
    pointer (a text id names its scope, so the pointer can be followed when
    scopes live in separate files), and the message names both scopes.
    Refused when old_id is missing, inactive or already superseded. A
    refusal writes nothing.

    When the two scopes have separate stores (split layout) two files cannot
    share a transaction: the successor is written and committed in its store
    first, then the predecessor is closed in its own. If that second step
    fails, the successor stays, the error names both ids and nothing is
    deleted."""
    given = old_id
    conn, old_id, old_store = _open_entry(given)
    if old_id is None:
        if conn is not None:
            conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (old_id,))
        old = cursor.fetchone()
        if not old:
            return {"success": False, "error": f"Memory entry {given} not found"}
        old = dict(old)
        if old.get('superseded_by'):
            return {"success": False,
                    "error": f"Memory entry {old_id} is already superseded by {old['superseded_by']}"}
        if not old.get('is_active'):
            return {"success": False, "error": f"Memory entry {old_id} is inactive (retired) — nothing to supersede"}

        old_scope = old.get('scope')
        # No scope given: the successor stays where the fact was (review fix 2).
        new_scope = old_scope if new_entry.get('scope') is None else new_entry['scope']
        if new_scope == 'global':
            new_scope = _split_global(new_entry.get('tags'))
        new_entry['scope'] = new_scope

        marker = f"supersedes {old_id}"
        ctx = new_entry.get('context')
        new_entry['context'] = f"{ctx}; {marker}" if ctx else marker

        if layout() == SPLIT:
            target = _target_scope(new_scope, new_entry.get('tags'))
            try:
                new_store = store_path(target) if target else old_store
            except ValueError as e:
                return {"success": False, "error": str(e)}
            if not _same_file(new_store, old_store):
                refusal = leaving_synced_store(old_scope, new_scope)
                if refusal:
                    return {"success": False, "error": f"Refused: {old_id} is not superseded and nothing was "
                                                       f"written: {refusal}"}
                return _supersede_across(conn, old_id, old_scope, Path(old_store), new_scope, new_entry)

        conn.execute("BEGIN IMMEDIATE")
        res = _insert_entry(conn, commit=False, **new_entry)
        if not res.get('success'):
            conn.rollback()
            return res
        new_id = res['entry']['id']
        cursor.execute('''
            UPDATE memory_entries
            SET is_active = 0, expires_at = CURRENT_TIMESTAMP, superseded_by = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (new_id, old_id))
        cursor.execute('INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, ?)',
                       (old_id, 'update'))
        conn.commit()
        res['superseded'] = old_id
        res['message'] = _supersede_message(new_id, old_id, old_scope, new_scope)
        _refresh_tree_keywords(old_id, old_store)
        return res
    finally:
        conn.close()


def _supersede_message(new_id: str, old_id: str, old_scope, new_scope) -> str:
    if new_scope == old_scope:
        return f"Memory entry created with ID {new_id}, superseding {old_id}"
    return (f"Memory entry created with ID {new_id}, superseding {old_id} (scope {old_scope}) "
            f"by {new_id} (scope {new_scope})")


def _supersede_across(conn, old_id: str, old_scope, old_store: Path, new_scope, new_entry) -> Dict[str, Any]:
    """supersede_entry between two stores: the successor is written and
    committed in its store, then the predecessor, still active and not
    superseded, is closed in its own store on `conn`."""
    fields = dict(new_entry)
    target, error = _store_for_insert(fields)
    if error:
        return error
    try:
        target.execute("BEGIN IMMEDIATE")
        res = _insert_entry(target, commit=False, **fields)
        if not res.get('success'):
            target.rollback()
            return res
        target.commit()
    finally:
        target.close()
    new_id = res['entry']['id']
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute('''
            UPDATE memory_entries
            SET is_active = 0, expires_at = CURRENT_TIMESTAMP, superseded_by = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND is_active = 1 AND superseded_by IS NULL
        ''', (new_id, old_id))
        if cur.rowcount != 1:
            raise RuntimeError(f"{old_id} was retired or superseded meanwhile")
        conn.execute('INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, ?)', (old_id, 'update'))
        conn.commit()
    except Exception as e:
        conn.rollback()
        return {"success": False, "entry": res['entry'], "superseded": None,
                "error": (f"Memory entry {new_id} was written in scope {new_scope}, but closing {old_id} "
                          f"(scope {old_scope}, {old_store}) failed: {e}. {new_id} stays and nothing was "
                          f"deleted; {old_id} is still active")}
    res['superseded'] = old_id
    res['message'] = _supersede_message(new_id, old_id, old_scope, new_scope)
    _refresh_tree_keywords(old_id, old_store)
    return res


def retire_entry(entry_id: Union[str, int], reason: str) -> Dict[str, Any]:
    """Close an entry without a successor (SIMP-D2-093; MemPalace's KG
    invalidate()): is_active = 0, expires_at = now, and the reason appended
    to context as 'retired <date>: <reason>' so the row explains itself in
    the admin view. Refused when the entry is missing or already inactive."""
    reason = (reason or "").strip()
    if not reason:
        return {"success": False, "error": "A --reason is required to retire an entry"}
    given = entry_id
    conn, entry_id, store = _open_entry(given)
    if entry_id is None:
        if conn is not None:
            conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
        row = cursor.fetchone()
        if not row:
            return {"success": False, "error": f"Memory entry {given} not found"}
        row = dict(row)
        if not row.get('is_active'):
            return {"success": False, "error": f"Memory entry {entry_id} is already inactive"}
        stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        note = f"retired {stamp}: {reason}"
        ctx = row.get('context')
        new_ctx = f"{ctx}; {note}" if ctx else note
        cursor.execute('''
            UPDATE memory_entries
            SET is_active = 0, expires_at = CURRENT_TIMESTAMP, context = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (new_ctx, entry_id))
        cursor.execute('INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, ?)',
                       (entry_id, 'update'))
        conn.commit()
        cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
        result = {"success": True, "entry": row_to_dict(cursor.fetchone()),
                  "message": f"Memory entry {entry_id} retired: {reason}"}
        _refresh_tree_keywords(entry_id, store)
        return result
    finally:
        conn.close()


def _entry_is_active(entry_id) -> bool:
    """True when the memory `entry_id` names exists, in any store, and is active
    (entry_state 'active'). A missing row reads as not active. No access logged."""
    conn, resolved, _ = _open_entry(entry_id)
    if resolved is None:
        if conn is not None:
            conn.close()
        return False
    try:
        row = conn.execute('SELECT * FROM memory_entries WHERE id = ?', (resolved,)).fetchone()
        return row is not None and entry_state(row) == 'active'
    finally:
        conn.close()


def duplicate_refusal(dup: Dict[str, Any]) -> Optional[str]:
    """The refusal for a write whose text is identical to a row that is not
    active (SIMP-D4-008), naming the exit that works; None when the row on file
    is active (the fact is already recorded, nothing is refused). dup: the
    'Duplicate content already exists' result of add_entry/_insert_entry."""
    eid, state = dup.get('existing_id'), dup.get('existing_state')
    if state in (None, 'active'):
        return None
    head = (f"Refused: identical text is already on file as {eid} ({state}), and two entries "
            f"cannot hold the same text, so --allow-duplicate does not apply; nothing was written. ")
    successor = dup.get('existing_superseded_by')
    if successor and _entry_is_active(successor):
        return head + (f"{eid} was superseded by {successor}. To make it current again: "
                       f"simplex memory retire {successor} --reason \"...\", then "
                       f"simplex memory restore {eid} --reason \"...\"")
    return head + f"Bring it back with: simplex memory restore {eid} --reason \"...\""


def restore_entry(entry_id: Union[str, int], reason: str) -> Dict[str, Any]:
    """Reverse a retirement (SIMP-D2-103): is_active = 1, expires_at cleared,
    'restored <date>: <reason>' appended to context. The safety net that makes
    approving weekly sweep candidates low-stakes. Refused when the entry is
    missing, still active, or superseded by a successor that is still active —
    that successor IS the current truth; retire it first. A predecessor whose
    successor is no longer active is restored as a plain active row
    (superseded_by cleared, the history in context; SIMP-D4-008)."""
    reason = (reason or "").strip()
    if not reason:
        return {"success": False, "error": "A --reason is required to restore an entry"}
    given = entry_id
    conn, entry_id, store = _open_entry(given)
    if entry_id is None:
        if conn is not None:
            conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
        row = cursor.fetchone()
        if not row:
            return {"success": False, "error": f"Memory entry {given} not found"}
        row = dict(row)
        if row.get('is_active'):
            return {"success": False, "error": f"Memory entry {entry_id} is already active"}
        successor = row.get('superseded_by')
        if successor and _entry_is_active(successor):
            return {"success": False,
                    "error": (f"Memory entry {entry_id} was superseded by {successor} — "
                              f"the successor is the current truth. To bring {entry_id} back, "
                              f"retire the successor first: simplex memory retire {successor} "
                              f"--reason \"...\", then restore {entry_id}.")}
        stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        note = f"restored {stamp}: {reason}"
        if successor:
            # Its successor is no longer active (SIMP-D4-008): the predecessor is the
            # fact again, a plain active row; the context keeps the history.
            note += f" (was superseded by {successor}, no longer active)"
        ctx = row.get('context')
        new_ctx = f"{ctx}; {note}" if ctx else note
        cursor.execute('''
            UPDATE memory_entries
            SET is_active = 1, expires_at = NULL, superseded_by = NULL, context = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (new_ctx, entry_id))
        cursor.execute('INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, ?)',
                       (entry_id, 'update'))
        conn.commit()
        cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
        result = {"success": True, "entry": row_to_dict(cursor.fetchone()),
                  "message": f"Memory entry {entry_id} restored: {reason}"}
        _refresh_tree_keywords(entry_id, store)
        return result
    finally:
        conn.close()


def set_importance(entry_id: Union[str, int], importance: int,
                   reason: Optional[str] = None) -> Dict[str, Any]:
    """Update an active memory entry's importance (1-10) in place without
    touching content, content_hash, embedding, embedding_model, or tree
    keywords (SIMP-D2-285). Optional reason is appended to context as
    'importance <old>-><new> <date>: <reason>'."""
    if isinstance(importance, bool) or not isinstance(importance, int) or not (1 <= importance <= 10):
        return {"success": False, "error": "Importance must be an integer between 1 and 10"}
    given = entry_id
    conn, entry_id, _store = _open_entry(given)
    if entry_id is None:
        if conn is not None:
            conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
        row = cursor.fetchone()
        if not row:
            return {"success": False, "error": f"Memory entry {given} not found"}
        row = dict(row)
        if not row.get('is_active'):
            return {"success": False,
                    "error": f"Memory entry {entry_id} is inactive; restore it before changing importance"}
        old_importance = row['importance']
        clean_reason = reason.strip() if isinstance(reason, str) else ""
        if clean_reason:
            stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d')
            note = f"importance {old_importance}->{importance} {stamp}: {clean_reason}"
            ctx = row.get('context')
            new_ctx = f"{ctx}; {note}" if ctx else note
            cursor.execute('''
                UPDATE memory_entries
                SET importance = ?, context = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (importance, new_ctx, entry_id))
        else:
            cursor.execute('''
                UPDATE memory_entries
                SET importance = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (importance, entry_id))
        cursor.execute('INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, ?)',
                       (entry_id, 'update'))
        conn.commit()
        cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
        updated_row = cursor.fetchone()
        return {
            "success": True,
            "entry": row_to_dict(updated_row),
            "old_importance": old_importance,
            "importance": importance,
            "message": f"Memory entry {entry_id} importance updated: {old_importance} -> {importance}",
        }
    finally:
        conn.close()


DUP_MIN_TOKENS = 6   # fewer content tokens cannot be judged by overlap (SIMP-D2-083; raised 4->6 by SIMP-D2-098 after a 4-word entry scored 100%)
SNIPPET_CHARS = 100  # guard messages quote the hit up to here, cut on a word boundary (SIMP-D2-101)


def _snippet(content: Optional[str], limit: int = SNIPPET_CHARS) -> str:
    """Whitespace-normalised head of an entry, never cut mid-word: the last
    full word before `limit` plus an ellipsis when anything was dropped."""
    text = " ".join((content or "").split())
    if len(text) <= limit:
        return text
    cut = text.rfind(" ", 0, limit)
    if cut <= 0:
        cut = limit
    return text[:cut].rstrip() + "…"


def find_similar_entries(content: str, min_coverage: float = 0.6, limit: int = 3) -> List[Dict[str, Any]]:
    """Active entries that already contain most of this content's words
    (SIMP-D2-094; MemPalace check_duplicate adopted). Score = coverage: the
    share of the candidate's content tokens (stopwords removed) present in one
    existing entry — absolute, not rank-relative, so it cannot flag the best
    of a pool of strangers (SIMP-D2-083). Scans ALL active rows regardless of
    scope and reports each hit's scope; the caller decides what a hit in
    another scope means. Returns [{id, coverage, scope, snippet,
    signal_tokens}] sorted by coverage, best first; [] when the content has
    fewer than DUP_MIN_TOKENS tokens. Never raises — [] on any failure."""
    try:
        try:
            from .memory_recall import content_tokens
            from .hybrid_search import tokenize
        except ImportError:
            from memory_recall import content_tokens
            from hybrid_search import tokenize
        q = set(content_tokens(content or ""))
        if len(q) < DUP_MIN_TOKENS:
            return []
        per_file = _rows_per_file(
            None, "SELECT rowid, id, content, scope, created_at FROM memory_entries WHERE is_active = 1")
        many = len(per_file) > 1
        hits = []
        for index, (_, rows) in enumerate(per_file):
            for r in rows:
                cov = len(q & set(tokenize(r["content"] or ""))) / len(q)
                if cov >= min_coverage:
                    # Ties go to the older entry: rowid order is filing order in
                    # one file; across stores created_at decides (SIMP-D1-180).
                    order = ((r["created_at"] or "") if many else "", index, r["rowid"])
                    hits.append((order, {"id": r["id"], "coverage": round(cov, 3),
                                         "scope": r["scope"] or BRAIN_SCOPE, "snippet": _snippet(r["content"]),
                                         "signal_tokens": len(q)}))
        hits.sort(key=lambda h: (-h[1]["coverage"], h[0]))
        return [h for _, h in hits][:limit]
    except Exception:
        return []


def _row_of(entry_id) -> Optional[Dict[str, Any]]:
    """The raw row (a dict) of the memory `entry_id` names, from its store; None when none holds it."""
    conn, found, _ = _open_entry(entry_id)
    try:
        if found is None:
            return None
        return dict(conn.execute('SELECT * FROM memory_entries WHERE id = ?', (found,)).fetchone())
    finally:
        if conn is not None:
            conn.close()


def _predecessor_of(entry_id: str) -> Optional[Dict[str, Any]]:
    """The row whose superseded_by is `entry_id`, from any store (the first
    store holding one, the first such row by filing order in it)."""
    for _, rows in _rows_per_file(None, 'SELECT * FROM memory_entries WHERE superseded_by = ? ORDER BY rowid LIMIT 1',
                                  (entry_id,)):
        if rows:
            return dict(rows[0])
    return None


def entry_chain(entry_id: Union[str, int]) -> Dict[str, Any]:
    """The supersede lineage around one entry: predecessors (entries whose
    superseded_by leads here, oldest first) and successors (following this
    entry's superseded_by links, nearest first). The pointers are followed
    across stores (SIMP-D1-180)."""
    given = entry_id
    row = _row_of(given)
    if not row:
        return {"success": False, "error": f"Memory entry {given} not found"}
    entry = row_to_dict(row)
    entry_id = row['id']
    seen = {entry_id}
    predecessors = []
    cur = entry_id
    while True:
        prev = _predecessor_of(cur)
        if not prev or prev['id'] in seen:
            break
        seen.add(prev['id'])
        predecessors.insert(0, row_to_dict(prev))
        cur = prev['id']
    successors = []
    nxt = entry.get('superseded_by')
    while nxt and nxt not in seen:
        s = _row_of(nxt)
        if not s:
            break
        seen.add(nxt)
        successors.append(row_to_dict(s))
        nxt = s['superseded_by']
    return {"success": True, "entry": entry, "predecessors": predecessors, "successors": successors}


def get_entry(entry_id: Union[str, int]) -> Dict[str, Any]:
    """Get a single memory entry by ID (any form resolve_id accepts) and record access."""
    given = entry_id
    conn, entry_id, path = _open_entry(given)
    if entry_id is None:
        if conn is not None:
            conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
    entry = row_to_dict(cursor.fetchone())

    if not entry:
        conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}
    if quiet_store(path):            # another commit_db project's tracked store: no bookkeeping (minor 5)
        conn.close()
        return {"success": True, "entry": entry}

    # Update access tracking
    cursor.execute('''
        UPDATE memory_entries
        SET last_accessed = CURRENT_TIMESTAMP, access_count = access_count + 1
        WHERE id = ?
    ''', (entry_id,))

    # Log access
    cursor.execute(
        'INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, ?)',
        (entry_id, 'read')
    )

    conn.commit()
    conn.close()

    return {"success": True, "entry": entry}


def list_entries(
    entry_type: Optional[str] = None,
    source: Optional[str] = None,
    active_only: bool = True,
    limit: int = 100,
    offset: int = 0,
    min_importance: int = 1,
    project_scope: str = 'auto'
) -> Dict[str, Any]:
    """
    List memory entries with optional filters.

    Args:
        entry_type: Filter by type
        source: Filter by source
        active_only: Only show active entries (also applies scope + expiry —
                     False is the unfiltered admin view)
        limit: Max results
        offset: Pagination offset
        min_importance: Minimum importance level
        project_scope: see scope_predicate() — 'auto' scopes to the
                       session's scope + 'you'; '*' disables (SIMP-D2-037)

    Returns:
        dict with entries array
    """
    conditions = []
    params = []

    if entry_type:
        if entry_type not in VALID_TYPES:
            return {"success": False, "error": f"Invalid type. Must be one of: {VALID_TYPES}"}
        conditions.append('type = ?')
        params.append(entry_type)

    if source:
        if source not in VALID_SOURCES:
            return {"success": False, "error": f"Invalid source. Must be one of: {VALID_SOURCES}"}
        conditions.append('source = ?')
        params.append(source)

    scopes = None
    if active_only:
        pred_sql, pred_params = scope_predicate(project_scope)
        conditions.append(pred_sql)
        params.extend(pred_params)
        scopes = visible_scopes(project_scope)

    conditions.append('importance >= ?')
    params.append(min_importance)

    where_clause = ' AND '.join(conditions) if conditions else '1=1'

    # Each store gives its first offset + limit rows; the merge keeps the
    # order a single file's ORDER BY gives (SIMP-D1-180).
    per_file = _rows_per_file(scopes, f'''
        SELECT * FROM memory_entries
        WHERE {where_clause}
        ORDER BY importance DESC, created_at DESC
        LIMIT ?
    ''', params + [-1 if limit < 0 else limit + max(offset, 0)])
    rows = _merged(per_file, lambda r: (r['importance'], r['created_at'] or ''))
    rows = rows[max(offset, 0):] if limit < 0 else rows[max(offset, 0):max(offset, 0) + limit]
    entries = [row_to_dict(row) for row in rows]

    # Get total count
    total = sum(rows[0]['count'] for _, rows in _rows_per_file(
        scopes, f'SELECT COUNT(*) as count FROM memory_entries WHERE {where_clause}', params))

    return {"success": True, "entries": entries, "total": total, "limit": limit, "offset": offset}


def _merged(per_file, key, reverse: bool = True) -> list:
    """The rows of every file in one list ordered by `key` (descending by
    default). The sort is stable, so one file's rows keep the order its SQL
    gave them: a single store reads exactly as before the split."""
    rows = [row for _, file_rows in per_file for row in file_rows]
    if len(per_file) > 1:
        rows.sort(key=key, reverse=reverse)
    return rows


def search_entries(
    query: str,
    entry_type: Optional[str] = None,
    limit: int = 20,
    project_scope: str = 'auto'
) -> Dict[str, Any]:
    """
    Search memory entries by text (basic full-text search).
    For semantic search, use semantic_search.py which uses embeddings.

    Args:
        query: Search query
        entry_type: Optional type filter
        limit: Max results
        project_scope: see scope_predicate() (SIMP-D2-037)

    Returns:
        dict with matching entries
    """
    # Simple LIKE search (for basic text matching). Escape LIKE wildcards so
    # snake_case and %-containing queries match literally — unescaped, '_' is
    # any-one-char and '%' any-run, so "memory_write" also matched
    # "memoryXwrite" and a query containing '%' matched everything. (SIMP-D2-034)
    escaped = query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    search_pattern = f'%{escaped}%'

    pred_sql, pred_params = scope_predicate(project_scope)
    scopes = visible_scopes(project_scope)

    if entry_type:
        per_file = _rows_per_file(scopes, f'''
            SELECT * FROM memory_entries
            WHERE {pred_sql}
            AND type = ?
            AND (content LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\' OR context LIKE ? ESCAPE '\\')
            ORDER BY importance DESC, created_at DESC
            LIMIT ?
        ''', (*pred_params, entry_type, search_pattern, search_pattern, search_pattern, limit))
    else:
        per_file = _rows_per_file(scopes, f'''
            SELECT * FROM memory_entries
            WHERE {pred_sql}
            AND (content LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\' OR context LIKE ? ESCAPE '\\')
            ORDER BY importance DESC, created_at DESC
            LIMIT ?
        ''', (*pred_params, search_pattern, search_pattern, search_pattern, limit))

    rows = _merged(per_file, lambda r: (r['importance'], r['created_at'] or ''))
    if limit >= 0:
        rows = rows[:limit]
    entries = [row_to_dict(row) for row in rows]

    # Log the search once (not one row per hit — that just bloats the log),
    # in the store of the first hit; with none, in the first store read.
    log_in = next((path for path, file_rows in per_file if entries and any(
        r['id'] == entries[0]['id'] for r in file_rows)), per_file[0][0] if per_file else None)
    if log_in is not None and not quiet_store(log_in):     # never in another commit_db project's store (minor 5)
        conn = _open(log_in)
        try:
            conn.execute(
                'INSERT INTO memory_access_log (memory_id, access_type, query) VALUES (?, ?, ?)',
                (entries[0]['id'] if entries else None, 'search', query)
            )
            conn.commit()
        finally:
            conn.close()

    return {"success": True, "entries": entries, "query": query, "count": len(entries)}


def update_entry(entry_id: Union[str, int], **kwargs) -> Dict[str, Any]:
    """
    Update a memory entry.

    Args:
        entry_id: Entry ID to update
        **kwargs: Fields to update

    A scope change whose new scope has another store (split layout,
    SIMP-D1-180) moves the row there: inserted in the new store, then
    deleted from the old one, in that order, with its id, tags, access log
    rows and its links under nodes of the new scope's tree; links into the
    old scope's tree are dropped and, on a built tree, the row is filed under
    '<new scope>/unsorted'. The result's "moved" says so. The scope rule is
    checked first, as in one file: an entry still under an active node of
    another scope is refused.

    Returns:
        dict with updated entry
    """
    allowed_fields = ['content', 'type', 'source', 'confidence', 'importance', 'tags', 'context',
                      'expires_at', 'is_active', 'scope', 'provenance']

    given = entry_id
    conn, entry_id, store = _open_entry(given)
    if entry_id is None:
        if conn is not None:
            conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
    current = cursor.fetchone()
    if not current:
        conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}

    # Scope rule of the memory tree (R8, SIMP-L3-031 F7; SIMP-D1-180): an
    # entry sits only under its own scope's nodes. A scope change that would
    # break it for a node the entry hangs under is refused. 'global' is
    # stored as migration 8 sorts it (add_entry).
    if kwargs.get('scope') == 'global':
        kwargs['scope'] = _split_global(kwargs.get('tags', current['tags']))
    new_scope = kwargs.get('scope')
    if 'scope' in kwargs:
        clash = [n['path'] for n in _linked_nodes(conn, entry_id, active_only=True) if n['scope'] != new_scope]
        if clash:
            conn.close()
            return {"success": False,
                    "error": (f"Refused: memory entry {entry_id} hangs under {', '.join(clash)}, outside scope "
                              f"'{new_scope}' — an entry may only sit under its own scope's nodes. "
                              f"Unlink it first (simplex memory tree unlink {entry_id} <path>).")}

    updates = []
    values = []
    changes: Dict[str, Any] = {}

    for field, value in kwargs.items():
        if field in allowed_fields:
            if field == 'type' and value not in VALID_TYPES:
                conn.close()
                return {"success": False, "error": f"Invalid type. Must be one of: {VALID_TYPES}"}
            if field == 'source' and value not in VALID_SOURCES:
                conn.close()
                return {"success": False, "error": f"Invalid source. Must be one of: {VALID_SOURCES}"}
            if field == 'tags' and isinstance(value, list):
                value = json.dumps(value)
            if field == 'content':
                # Update content hash too
                updates.append('content_hash = ?')
                values.append(compute_content_hash(value))
                changes['content_hash'] = compute_content_hash(value)
                # The stored vector still describes the OLD text — clear it so
                # semantic search can't rank new content by the old meaning;
                # the next embed pass recomputes it. (SIMP-D2-034)
                updates.append('embedding = NULL')
                updates.append('embedding_model = NULL')
                changes['embedding'] = None
                changes['embedding_model'] = None
            updates.append(f'{field} = ?')
            values.append(value)
            changes[field] = value

    if not updates:
        conn.close()
        return {"success": False, "error": "No valid fields to update"}

    if 'scope' in kwargs and layout() == SPLIT:
        try:
            target = store_path(new_scope)
        except ValueError as e:
            conn.close()
            return {"success": False, "error": str(e)}
        if not _same_file(target, store):
            refusal = leaving_synced_store(current['scope'], new_scope)
            if refusal:
                conn.close()
                return {"success": False, "error": f"Refused: memory entry {entry_id} stays where it is: {refusal}"}
            try:
                return _move_entry(conn, store, dict(current), changes, new_scope, target)
            finally:
                conn.close()

    updates.append('updated_at = CURRENT_TIMESTAMP')
    values.append(entry_id)

    cursor.execute(f'UPDATE memory_entries SET {", ".join(updates)} WHERE id = ?', values)
    conn.commit()

    # Log update
    cursor.execute(
        'INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, ?)',
        (entry_id, 'update')
    )
    conn.commit()

    # Fetch updated entry
    cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
    entry = row_to_dict(cursor.fetchone())

    conn.close()

    if 'content' in kwargs or 'is_active' in kwargs or 'scope' in kwargs:
        _refresh_tree_keywords(entry_id, store)

    return {"success": True, "entry": entry, "message": f"Memory entry {entry_id} updated"}


def _tree_built_anywhere() -> bool:
    """memory_tree.tree_built over every store: an active node below a scope
    root in any of them, and no first build half done."""
    try:
        if _memory_tree().build_in_progress():
            return False
    except Exception:
        return False
    return any(rows for _, rows in _rows_per_file(
        None, "SELECT 1 FROM memory_nodes WHERE is_active = 1 AND parent_path IS NOT NULL LIMIT 1"))


def _move_entry(conn, store: Path, row: Dict[str, Any], changes: Dict[str, Any], new_scope: str,
                target: Path) -> Dict[str, Any]:
    """update_entry's scope change between two stores (SIMP-D1-180): the row,
    with `changes` applied, its access log rows and its links under nodes of
    `new_scope` (found by path in the target store) are inserted in `target`,
    then deleted from `store` (`conn`). Links into other scopes' trees are
    dropped (the old scope's nodes rebuild their keywords); an active row
    left with no link is filed under '<new scope>/unsorted' when the tree is
    built and the scope registered, as memory_tree.file_auto files."""
    entry_id = row['id']
    old_scope = row['scope']
    moved = dict(row)
    moved.update(changes)
    moved['updated_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    links = [dict(r) for r in conn.execute(
        "SELECT l.node_id, l.source, l.created_at, n.path, n.scope FROM memory_node_links l "
        "JOIN memory_nodes n ON n.id = l.node_id WHERE l.entry_id = ? ORDER BY n.path", (entry_id,)).fetchall()]
    log = conn.execute("SELECT access_type, query, accessed_at, session_id FROM memory_access_log "
                       "WHERE memory_id = ? ORDER BY id", (entry_id,)).fetchall()
    try:
        dest = get_connection(new_scope, create=True)
    except (ValueError, FileNotFoundError) as e:
        return {"success": False, "error": str(e)}
    carried, dropped, filed, cleared_old_id = [], [], None, None
    try:
        dest.execute("BEGIN IMMEDIATE")
        if dest.execute("SELECT 1 FROM memory_entries WHERE id = ? OR content_hash = ?",
                        (entry_id, moved.get('content_hash'))).fetchone() is not None:
            dest.rollback()
            return {"success": False,
                    "error": f"Refused: the store of scope '{new_scope}' ({target}) already holds {entry_id} "
                             f"or the same content; nothing was moved"}
        # Two computers' old numbers meet in a commit_db store: the old id stays with the row already there
        # and is cleared on the moved one, as the merge driver settles it (F25).
        if moved.get('old_id') is not None and dest.execute(
                "SELECT 1 FROM memory_entries WHERE old_id = ?", (moved['old_id'],)).fetchone() is not None:
            cleared_old_id, moved['old_id'] = moved['old_id'], None
        cols = list(moved)
        dest.execute(f"INSERT INTO memory_entries ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     [moved[c] for c in cols])
        dest.executemany("INSERT INTO memory_access_log (memory_id, access_type, query, accessed_at, session_id) "
                         "VALUES (?, ?, ?, ?, ?)", [(entry_id, *tuple(r)) for r in log])
        dest.execute("INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, 'update')", (entry_id,))
        touched = set()
        for link in links:
            node = None
            if link['scope'] == new_scope:
                node = dest.execute("SELECT id FROM memory_nodes WHERE path = ?", (link['path'],)).fetchone()
            if node is None:
                dropped.append(link['path'])
                continue
            dest.execute("INSERT OR IGNORE INTO memory_node_links (entry_id, node_id, source, created_at) "
                         "VALUES (?, ?, ?, ?)", (entry_id, node[0], link['source'], link['created_at']))
            carried.append(link['path'])
            touched.add(node[0])
        if (moved.get('is_active') and not carried and new_scope in _memory_tree().known_scopes()
                and _tree_built_anywhere()):
            node_id, added = _v8_ensure_unsorted(dest, new_scope)
            touched.update(added)
            if node_id is not None:
                dest.execute("INSERT OR IGNORE INTO memory_node_links (entry_id, node_id, source) "
                             "VALUES (?, ?, 'write')", (entry_id, node_id))
                touched.add(node_id)
                filed = f"{new_scope}/unsorted"
        _rebuild_on(dest, touched)
        dest.commit()
    except Exception:
        dest.rollback()
        raise
    finally:
        dest.close()

    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM memory_node_links WHERE entry_id = ?", (entry_id,))
        conn.execute("DELETE FROM memory_access_log WHERE memory_id = ?", (entry_id,))
        conn.execute("DELETE FROM memory_entries WHERE id = ?", (entry_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        return {"success": False,
                "error": (f"Memory entry {entry_id} was copied to the store of scope '{new_scope}' ({target}), "
                          f"but deleting it from scope '{old_scope}' ({store}) failed: {e}. It is in both "
                          f"stores now; nothing was deleted")}
    _refresh_tree_nodes([link['node_id'] for link in links], store)

    entry = _row_of(entry_id)
    return {"success": True, "entry": row_to_dict(entry) if entry else None,
            "moved": {"from": old_scope, "to": new_scope, "store": str(target), "links": carried,
                      "dropped_links": dropped, "filed": filed, "old_id_cleared": cleared_old_id},
            "message": (f"Memory entry {entry_id} updated and moved from scope '{old_scope}' to '{new_scope}' "
                        f"({target})" + (f"; its old id #{cleared_old_id} stays with the memory that already holds "
                                         f"it there" if cleared_old_id is not None else ""))}


def delete_entry(entry_id: Union[str, int], soft_delete: bool = True) -> Dict[str, Any]:
    """
    Delete a memory entry.

    Args:
        entry_id: Entry ID to delete
        soft_delete: If True, just mark as inactive. If False, permanently delete.

    Returns:
        dict with success status
    """
    given = entry_id
    conn, entry_id, store = _open_entry(given)
    if entry_id is None:
        if conn is not None:
            conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM memory_entries WHERE id = ?', (entry_id,))
    if not cursor.fetchone():
        conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}

    nodes = []
    if soft_delete:
        cursor.execute('UPDATE memory_entries SET is_active = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?', (entry_id,))
        message = f"Memory entry {entry_id} marked as inactive"
    else:
        # Its memory-tree links go in the same transaction: a dangling link
        # fails PRAGMA foreign_key_check (SIMP-L3-031 F6).
        nodes = [n['id'] for n in _linked_nodes(conn, entry_id)]
        if nodes:
            cursor.execute('DELETE FROM memory_node_links WHERE entry_id = ?', (entry_id,))
        cursor.execute('DELETE FROM memory_access_log WHERE memory_id = ?', (entry_id,))
        cursor.execute('DELETE FROM memory_entries WHERE id = ?', (entry_id,))
        message = f"Memory entry {entry_id} permanently deleted"

    conn.commit()
    conn.close()

    if soft_delete:
        _refresh_tree_keywords(entry_id, store)
    else:
        _refresh_tree_nodes(nodes, store)

    return {"success": True, "message": message}


def get_recent(hours: int = 24, entry_type: Optional[str] = None,
               project_scope: str = 'auto') -> Dict[str, Any]:
    """Get memory entries from the last N hours (scoped — SIMP-D2-037)."""
    # created_at is written by CURRENT_TIMESTAMP: UTC, 'YYYY-MM-DD HH:MM:SS'.
    # The cutoff must use the same clock and format for string comparison.
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime('%Y-%m-%d %H:%M:%S')

    pred_sql, pred_params = scope_predicate(project_scope)
    scopes = visible_scopes(project_scope)
    skipped: list = []     # split layout: an unreadable store is left out, the others still read

    # Recency means when the fact was decided, not when it was filed
    # (SIMP-D2-093): a distiller approval of an old session must not look new.
    if entry_type:
        per_file = _rows_per_file(scopes, f'''
            SELECT * FROM memory_entries
            WHERE {pred_sql} AND type = ? AND COALESCE(authored_at, created_at) >= ?
            ORDER BY COALESCE(authored_at, created_at) DESC
        ''', (*pred_params, entry_type, cutoff), skipped=skipped)
    else:
        per_file = _rows_per_file(scopes, f'''
            SELECT * FROM memory_entries
            WHERE {pred_sql} AND COALESCE(authored_at, created_at) >= ?
            ORDER BY COALESCE(authored_at, created_at) DESC
        ''', (*pred_params, cutoff), skipped=skipped)

    entries = [row_to_dict(row) for row in _merged(
        per_file, lambda r: r['authored_at'] or r['created_at'] or '')]

    result = {"success": True, "entries": entries, "count": len(entries), "hours": hours}
    if skipped:
        result["skipped"] = [{"store": str(path), "error": error} for path, error in skipped]
    return result


def get_stats() -> Dict[str, Any]:
    """Get memory statistics, summed over every store."""
    def total(sql):
        return sum(rows[0][0] for _, rows in _rows_per_file(None, sql))

    def counts(sql):
        out: Dict[str, int] = {}
        for _, rows in _rows_per_file(None, sql):
            for row in rows:
                out[row[0]] = out.get(row[0], 0) + row[1]
        return out

    # Count by type, by source
    by_type = counts('SELECT type, COUNT(*) as count FROM memory_entries WHERE is_active = 1 GROUP BY type')
    by_source = counts('SELECT source, COUNT(*) as count FROM memory_entries WHERE is_active = 1 GROUP BY source')

    # Total counts
    total_active = total('SELECT COUNT(*) as total FROM memory_entries WHERE is_active = 1')
    total_inactive = total('SELECT COUNT(*) as total FROM memory_entries WHERE is_active = 0')

    # Entries with embeddings
    with_embeddings = total('SELECT COUNT(*) as count FROM memory_entries WHERE embedding IS NOT NULL AND is_active = 1')

    # Most accessed
    most_accessed = [row_to_dict(row) for row in _merged(_rows_per_file(None, '''
        SELECT id, content, access_count
        FROM memory_entries
        WHERE is_active = 1
        ORDER BY access_count DESC
        LIMIT 5
    '''), lambda r: r['access_count'] or 0)[:5]]

    # Daily log count: the logs live in simplex_mind's store
    daily_log_count = sum(rows[0][0] for _, rows in _rows_per_file([BRAIN_SCOPE], 'SELECT COUNT(*) FROM daily_logs'))

    return {
        "success": True,
        "stats": {
            "total_active": total_active,
            "total_inactive": total_inactive,
            "by_type": by_type,
            "by_source": by_source,
            "with_embeddings": with_embeddings,
            "daily_logs": daily_log_count,
            "most_accessed": most_accessed
        }
    }


def add_daily_log(date: str, summary: str, raw_log: str, key_events: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Add or update a daily log entry, in simplex_mind's store.

    Args:
        date: Date string (YYYY-MM-DD)
        summary: Summary of the day
        raw_log: Full log content
        key_events: List of key events

    Returns:
        dict with success status
    """
    conn = get_connection(BRAIN_SCOPE, create=True)
    cursor = conn.cursor()

    key_events_json = json.dumps(key_events) if key_events else None

    # Upsert
    cursor.execute('''
        INSERT INTO daily_logs (date, summary, raw_log, key_events, entry_count)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(date) DO UPDATE SET
            summary = excluded.summary,
            raw_log = excluded.raw_log,
            key_events = excluded.key_events,
            entry_count = entry_count + 1,
            updated_at = CURRENT_TIMESTAMP
    ''', (date, summary, raw_log, key_events_json, 1))

    conn.commit()

    cursor.execute('SELECT * FROM daily_logs WHERE date = ?', (date,))
    log = row_to_dict(cursor.fetchone())

    conn.close()

    return {"success": True, "log": log, "message": f"Daily log for {date} saved"}


def get_daily_log(date: str) -> Dict[str, Any]:
    """Get a daily log by date (simplex_mind's store)."""
    log = None
    for _, rows in _rows_per_file([BRAIN_SCOPE], 'SELECT * FROM daily_logs WHERE date = ?', (date,)):
        log = log or row_to_dict(rows[0] if rows else None)

    if not log:
        return {"success": False, "error": f"No daily log found for {date}"}

    return {"success": True, "log": log}


def store_embedding(entry_id: Union[str, int], embedding: bytes, model: str = 'text-embedding-3-small') -> Dict[str, Any]:
    """
    Store an embedding for a memory entry.
    Called by embed_memory.py after generating embeddings.

    Args:
        entry_id: Memory entry ID
        embedding: Embedding bytes
        model: Model used to generate embedding

    Returns:
        dict with success status
    """
    given = entry_id
    conn, entry_id, _ = _open_entry(given)
    if entry_id is None:
        if conn is not None:
            conn.close()
        return {"success": False, "error": f"Memory entry {given} not found"}
    cursor = conn.cursor()

    cursor.execute('''
        UPDATE memory_entries
        SET embedding = ?, embedding_model = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (embedding, model, entry_id))

    conn.commit()
    conn.close()

    return {"success": True, "message": f"Embedding stored for entry {entry_id}"}


def get_entries_without_embeddings(limit: int = 50) -> Dict[str, Any]:
    """Get entries that don't have embeddings yet, from every store."""
    per_file = _rows_per_file(None, '''
        SELECT id, content, type, importance, created_at
        FROM memory_entries
        WHERE embedding IS NULL AND is_active = 1
        ORDER BY importance DESC, created_at DESC
        LIMIT ?
    ''', (limit,))
    rows = _merged(per_file, lambda r: (r['importance'], r['created_at'] or ''))
    if limit >= 0:
        rows = rows[:limit]
    entries = [{"id": r["id"], "content": r["content"], "type": r["type"]} for r in rows]

    return {"success": True, "entries": entries, "count": len(entries)}


def main():
    parser = argparse.ArgumentParser(description='Memory Database Manager')
    parser.add_argument('--action', required=True,
                       choices=['add', 'get', 'list', 'search', 'update', 'delete',
                               'recent', 'stats', 'add-log', 'get-log', 'needs-embedding'],
                       help='Action to perform')
    parser.add_argument('--id', help='Entry ID: a text id (SIMP-M-D1-012) or an id from before v7 (471, #471)')
    parser.add_argument('--content', help='Memory content')
    parser.add_argument('--type', help='Memory type (fact, preference, event, insight, task, relationship)')
    parser.add_argument('--source', default=None, help='Source (user, inferred, session, external, system)')
    parser.add_argument('--confidence', type=float, default=1.0, help='Confidence score 0-1')
    parser.add_argument('--importance', type=int, default=None,
                       help='Importance level 1-10 (add default: 5; update: unchanged unless given)')
    parser.add_argument('--tags', help='Comma-separated tags')
    parser.add_argument('--context', help='Context about when/why this was learned')
    parser.add_argument('--query', help='Search query')
    parser.add_argument('--hours', type=int, default=24, help='Hours for recent entries')
    parser.add_argument('--date', help='Date for daily log (YYYY-MM-DD)')
    parser.add_argument('--summary', help='Summary for daily log')
    parser.add_argument('--raw-log', help='Raw log content')
    parser.add_argument('--limit', type=int, default=100, help='Limit for list')
    parser.add_argument('--offset', type=int, default=0, help='Offset for list')
    parser.add_argument('--hard-delete', action='store_true', help='Permanently delete instead of soft delete')

    args = parser.parse_args()

    result = None

    if args.action == 'add':
        if not args.content:
            print("Error: --content required for add action")
            sys.exit(1)
        tags = args.tags.split(',') if args.tags else None
        result = add_entry(
            content=args.content,
            entry_type=args.type or 'fact',
            source=args.source or 'session',
            confidence=args.confidence,
            importance=args.importance if args.importance is not None else 5,
            tags=tags,
            context=args.context
        )

    elif args.action == 'get':
        if not args.id:
            print("Error: --id required for get action")
            sys.exit(1)
        result = get_entry(args.id)

    elif args.action == 'list':
        result = list_entries(
            entry_type=args.type,
            source=args.source,
            limit=args.limit,
            offset=args.offset
        )

    elif args.action == 'search':
        if not args.query:
            print("Error: --query required for search action")
            sys.exit(1)
        result = search_entries(args.query, entry_type=args.type, limit=args.limit)

    elif args.action == 'update':
        if not args.id:
            print("Error: --id required for update action")
            sys.exit(1)
        kwargs = {}
        if args.content:
            kwargs['content'] = args.content
        if args.type:
            kwargs['type'] = args.type
        if args.source:
            kwargs['source'] = args.source
        if args.tags:
            kwargs['tags'] = args.tags.split(',')
        if args.context:
            kwargs['context'] = args.context
        if args.importance is not None:
            kwargs['importance'] = args.importance
        result = update_entry(args.id, **kwargs)

    elif args.action == 'delete':
        if not args.id:
            print("Error: --id required for delete action")
            sys.exit(1)
        result = delete_entry(args.id, soft_delete=not args.hard_delete)

    elif args.action == 'recent':
        result = get_recent(hours=args.hours, entry_type=args.type)

    elif args.action == 'stats':
        result = get_stats()

    elif args.action == 'add-log':
        if not args.date or not args.summary:
            print("Error: --date and --summary required for add-log action")
            sys.exit(1)
        result = add_daily_log(
            date=args.date,
            summary=args.summary,
            raw_log=args.raw_log or args.summary
        )

    elif args.action == 'get-log':
        if not args.date:
            print("Error: --date required for get-log action")
            sys.exit(1)
        result = get_daily_log(args.date)

    elif args.action == 'needs-embedding':
        result = get_entries_without_embeddings(limit=args.limit)

    if result:
        if result.get('success'):
            print(f"OK {result.get('message', 'Success')}")
        else:
            print(f"ERROR {result.get('error')}")
            sys.exit(1)

        print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
