"""
Tool: Memory Split — the live combined memory file into one store per scope (SIMP-D1-180, piece 4)
Purpose: `simplex memory split`, the one command that converts
         database/memory/memory.db (every scope in one file) into the split
         layout (one store file per scope, at project_resolver.get_memory_db_path's
         paths): copy, split, check, install, archive.

Steps, in order (each stops the run with a named reason):
  1. Refuse: the layout is already split; a target store already holds
     memory rows (except a commit_db project's tracked store, which step 5
     merges into); a registered project that has memories has no folder; a
     scope that cannot name a store file; the old file fails integrity_check.
  2. Back up every persistent database (backup_db, as `simplex backup`).
  3. Copy the old file with the sqlite3 backup API to
     database/memory/split-work/<UTC>/combined.db and migrate the copy to the
     current schema (the live file is never migrated here).
  4. Split the copy into <work>/stores/<scope>.db (memory_db.use_db(folder)):
     entries with every column, their access-log rows, their scope's tree
     (nodes by path, keywords, links remapped to the store's node ids),
     memory_counter per store; daily_logs into simplex_mind's store. A link
     between a memory and a node of another scope is dropped (migration 8's
     and the scope move's rule) and counted.
  5. Check the work folder: counts, ids and content, old ids, supersede
     pointers, links, access log, tree, integrity and foreign keys. A
     commit_db project's tracked store that already holds memory rows (the
     other computer's, pulled through git) is copied into the work folder and
     the scope's new store merged into the copy with project_db_git's merge
     (two-way, an empty base); the result passes its own checks (every
     memory of both, old ids, supersede pointers, tree, access log, counters,
     integrity) and is what step 7 installs (ruling memory #704).
  6. List the git repositories that would show a new store file.
  7. (--apply) Stop when the old file, or a tracked store merged into, changed
     since the copy; else copy each store into place with the backup API.
  8. (--apply) Move the old file (and -wal/-shm, after a checkpoint) to
     database/memory/archive/<UTC>-memory.db. Moving it is what flips the
     layout; nothing is deleted, the work folder is kept.
  9. (--apply) A fresh process opens the live layout and repeats the counts
     check against the archive.
A failure while installing or archiving moves the stores already placed into
<work>/rolled-back/ (a tracked store merged into gets its copy from step 5
back in place) and leaves the old file where it is, so the layout stays
combined. Once the old file has moved (step 8) nothing is rolled back: an
interruption after it finishes the run (F45).

Usage:
    python src/utils/agent_skills/memory/memory_split.py           # dry run: steps 1-6, nothing at a live path
    python src/utils/agent_skills/memory/memory_split.py --apply   # steps 1-9
    simplex memory split [--apply] [--json]

Exit codes: 0 done (dry run checked, or installed and checked), 1 refused,
stopped or failed.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

try:
    from . import memory_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import memory_db

try:
    from .._common import MEMORY_DIR as CODE_MEMORY_DIR, connect_db, real_db_path
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import MEMORY_DIR as CODE_MEMORY_DIR, connect_db, real_db_path

try:
    from .. import backup_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import backup_db

try:
    from .. import project_db_git
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import project_db_git

STAMP_FORMAT = "%Y%m%d-%H%M%SZ"     # backup_db's snapshot names
WORK_DIR = "split-work"
ARCHIVE_DIR = "archive"
# Every table a memory file holds at the current schema; a copy with any other is not split (nothing is left behind).
KNOWN_TABLES = {"memory_entries", "memory_access_log", "memory_nodes", "node_keywords", "memory_node_links",
                "memory_counter", "daily_logs", "sqlite_sequence", "sqlite_stat1", "sqlite_stat4"}
_ID_RE = re.compile(r"^(.+)-M-[A-Za-z0-9]+-(\d+)$")


class SplitStop(Exception):
    """The run stops here: `step` names where, the message why."""

    def __init__(self, step: str, reason: str):
        super().__init__(reason)
        self.step = step


def _live_file() -> Path:
    """The old combined file: memory_db's live default."""
    return Path(memory_db.MEMORY_DIR) / "memory.db"


def _ro(path) -> sqlite3.Connection:
    con = connect_db(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime(STAMP_FORMAT)


def _free(path: Path) -> Path:
    """`path`, or `path` with -2, -3 ... added when it is taken (two runs in one second)."""
    n, candidate = 1, path
    while candidate.exists() or Path(f"{candidate}-wal").exists():
        n += 1
        candidate = path.with_name(f"{path.name}-{n}")
    return candidate


def _tables(con) -> set:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _cols(con, table: str) -> list:
    return [r[1] for r in con.execute(f"PRAGMA table_info({table})")]


def _scope_of(scope, tags) -> str:
    """A row's scope as the split files it: 'global' (a file before migration 8) as migration 8 sorts it."""
    return memory_db._split_global(tags) if scope == "global" else scope


def _target(scope: str) -> Path:
    """The live store file of `scope`: project_resolver.get_memory_db_path."""
    return Path(memory_db._resolver().get_memory_db_path(scope))


def _has_entries(path) -> bool:
    con = _ro(path)
    try:
        if "memory_entries" not in _tables(con):
            return False
        return con.execute("SELECT 1 FROM memory_entries LIMIT 1").fetchone() is not None
    finally:
        con.close()


def _tracked(scope: str) -> bool:
    """A commit_db project: its store at the resolver's path is the one its
    git repository tracks (project_db_git setup), so it can arrive holding
    the other computer's memories before this computer converts."""
    return bool(memory_db._resolver().commits_db(scope))


# --- step 1: refusals ---------------------------------------------------------

def old_scopes(path) -> dict:
    """{scope: {"entries": n, "nodes": m}} of a combined file, read-only;
    'global' rows and nodes counted where migration 8 puts them."""
    out: dict = {}
    con = _ro(path)
    try:
        tables = _tables(con)
        for scope, tags in con.execute("SELECT scope, tags FROM memory_entries"):
            out.setdefault(_scope_of(scope, tags), {"entries": 0, "nodes": 0})["entries"] += 1
        if "memory_nodes" in tables:
            for (scope,) in con.execute("SELECT scope FROM memory_nodes"):
                scope = memory_db.BRAIN_SCOPE if scope == "global" else scope
                out.setdefault(scope, {"entries": 0, "nodes": 0})["nodes"] += 1
    finally:
        con.close()
    return out


def refusals(live: Path) -> list:
    """Step 1: every reason the conversion is refused, [] when it may run."""
    # A linked memory.db (a worktree's link to another checkout's file): the
    # stores and the archive land in this checkout, the file it points at
    # would move away from its own (SIMP-D2-236). Nothing is read through it.
    real = real_db_path(live)
    if Path(live).is_symlink() or os.path.normcase(real) != os.path.normcase(
            os.path.join(real_db_path(Path(live).parent), Path(live).name)):
        return [f"{live} is a link to {real}; run the split in the checkout that owns that file"]
    if not memory_db._holds_memories(live):
        return [f"memory is already split: {live} holds no memories, there is nothing to convert"]
    try:
        con = _ro(live)
        try:
            integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            con.close()
        if integrity != "ok":
            return [f"{live} fails PRAGMA integrity_check ({integrity!r}); restore it from a simplex backup first"]
        scopes = old_scopes(live)
    except sqlite3.Error as e:
        return [f"{live} cannot be read ({type(e).__name__}: {e})"]
    found = []
    targets = []
    for scope in memory_db._scope_order(list(scopes) + [memory_db.BRAIN_SCOPE]):
        held = scopes.get(scope, {"entries": 0, "nodes": 0})
        try:
            target = _target(scope)
        except ValueError as e:
            found.append(f"scope '{scope}' ({held['entries']} memories) cannot name a store file: {e}")
            continue
        if memory_db._registered_project(scope) and not target.parent.parent.is_dir():
            found.append(f"project '{scope}' has {held['entries']} memories and {held['nodes']} tree nodes, but its "
                         f"folder {target.parent.parent} (projects.yaml) does not exist: its store would land where "
                         f"no read looks. Fix its path in projects.yaml or restore the folder, then run it again")
            continue
        targets.append((scope, target))
    # Two stores minting one prefix would mint the same ids, each from its own counter (F42).
    by_prefix: dict = {}
    for scope, _ in targets:
        by_prefix.setdefault(memory_db.memory_prefix(scope), []).append(scope)
    for prefix, same in by_prefix.items():
        if len(same) > 1:
            found.append(f"scopes {', '.join(repr(s) for s in same)} would each mint memory ids with the prefix "
                         f"{prefix} in their own store, so the same id could be minted twice; register one of "
                         f"them in projects.yaml with its own ticket_prefix (simplex project add <name> --path "
                         f"<dir> --prefix <PFX>), then run it again")
    # Two scopes whose stores are one file: installing the second would replace the first (F44).
    by_file: dict = {}
    for scope, target in targets:
        by_file.setdefault(str(Path(target).resolve()), []).append(scope)
    for path, same in by_file.items():
        if len(same) > 1:
            found.append(f"scopes {', '.join(repr(s) for s in same)} would share one store file ({path}): "
                         f"give each project its own path in projects.yaml, then run it again")
    for scope, target in targets:
        try:
            if memory_db._store_exists(target) and _has_entries(target):
                if _tracked(scope):
                    continue          # the other computer's rows, pulled through git: merged into (step 5)
                found.append(f"the store of scope '{scope}' already exists with memory rows: {target}")
        except sqlite3.Error as e:
            found.append(f"the store of scope '{scope}' at {target} exists and cannot be read ({e})")
    return found


# --- step 3: the copy ---------------------------------------------------------

def fingerprint(path) -> dict:
    """What a write to a memory file changes: entry count, active count,
    latest update and creation, and the row counts of the access log, the
    tree and the daily logs. Read-only."""
    con = _ro(path)
    try:
        def one(sql):
            try:
                return list(con.execute(sql).fetchone())
            except sqlite3.Error:
                return None
        return {
            "entries": one("SELECT COUNT(*), SUM(is_active), MAX(updated_at), MAX(created_at) FROM memory_entries"),
            "access_log": one("SELECT COUNT(*) FROM memory_access_log"),
            "links": one("SELECT COUNT(*) FROM memory_node_links"),
            "nodes": one("SELECT COUNT(*), MAX(updated_at) FROM memory_nodes"),
            "keywords": one("SELECT COUNT(*) FROM node_keywords"),
            "daily_logs": one("SELECT COUNT(*), MAX(updated_at) FROM daily_logs"),
        }
    finally:
        con.close()


def copy_live(live: Path, work: Path):
    """Step 3: (copy path, fingerprint of the copy as taken). The sqlite3
    backup API copies the live file (backup_db.backup_one); the copy is then
    brought to the current schema by memory_db's own open (use_db on it)."""
    copy = work / "combined.db"
    backup_db.backup_one(live, copy)
    taken = fingerprint(copy)
    with memory_db.use_db(copy):
        memory_db.get_connection(memory_db.BRAIN_SCOPE).close()   # combined: the copy, migrated
    return copy, taken


# --- step 4: the split --------------------------------------------------------

def _id_number(entry_id: str):
    """(prefix, number) of a text memory id, None for any other text."""
    m = _ID_RE.match(entry_id or "")
    return (m.group(1), int(m.group(2))) if m else None


def split_copy(copy: Path, stores_dir: Path) -> dict:
    """Step 4: the copy into one store per scope in `stores_dir`. A link
    between a memory and a node of another scope is dropped; on a built tree
    an active memory it leaves with no link is linked under its own
    '<scope>/unsorted' (source 'backfill', the node and its root added when
    missing), and the keywords of every node whose members changed are
    rebuilt: migration 8's rule (memory #685). Returns {"scopes": [scope, ...]
    in store order, "dropped_links": n, "refiled": {scope: [entry ids]},
    "added_nodes": {scope: n}, "touched": {scope: {node paths whose keywords
    were rebuilt}}}."""
    src = _ro(copy)
    try:
        unknown = sorted(_tables(src) - KNOWN_TABLES)
        if unknown:
            raise SplitStop("split", f"the copy holds tables the split does not know: {', '.join(unknown)}")
        entries = src.execute("SELECT * FROM memory_entries ORDER BY rowid").fetchall()
        entry_cols = _cols(src, "memory_entries")
        nodes = src.execute("SELECT * FROM memory_nodes ORDER BY id").fetchall()
        node_cols = [c for c in _cols(src, "memory_nodes") if c != "id"]
        keywords = src.execute("SELECT * FROM node_keywords ORDER BY rowid").fetchall()
        keyword_cols = _cols(src, "node_keywords")
        links = src.execute("SELECT * FROM memory_node_links ORDER BY rowid").fetchall()
        link_cols = _cols(src, "memory_node_links")
        log = src.execute("SELECT * FROM memory_access_log ORDER BY id").fetchall()
        log_cols = _cols(src, "memory_access_log")
        daily = src.execute("SELECT * FROM daily_logs ORDER BY id").fetchall()
        daily_cols = _cols(src, "daily_logs")
        counter = {r[0]: r[1] for r in src.execute("SELECT prefix, next_num FROM memory_counter")}
    finally:
        src.close()

    scope_of = {r["id"]: r["scope"] for r in entries}
    node_scope = {r["id"]: r["scope"] for r in nodes}
    highest: dict = {}
    for r in entries:
        parsed = _id_number(r["id"])
        if parsed:
            highest[parsed[0]] = max(highest.get(parsed[0], 0), parsed[1])
    scopes = memory_db._scope_order([r["scope"] for r in entries] + [r["scope"] for r in nodes]
                                    + [memory_db.BRAIN_SCOPE])
    node_path = {r["id"]: r["path"] for r in nodes}
    crossing = [r for r in links if scope_of.get(r["entry_id"]) != node_scope.get(r["node_id"])]
    kept = {r["entry_id"] for r in links if scope_of.get(r["entry_id"]) == node_scope.get(r["node_id"])}
    built = any(r["is_active"] and r["parent_path"] is not None for r in nodes)
    active = {r["id"] for r in entries if r["is_active"]}
    lost = [e for e in dict.fromkeys(r["entry_id"] for r in crossing) if e in active and e not in kept] if built else []
    touched = {s: set() for s in scopes}
    for r in crossing:
        if r["node_id"] in node_scope:
            touched[node_scope[r["node_id"]]].add(node_path[r["node_id"]])
    refiled = {s: [] for s in scopes}
    added_nodes = {s: 0 for s in scopes}

    def insert(conn, table, cols, values):
        conn.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", values)

    stores_dir.mkdir(parents=True, exist_ok=True)
    with memory_db.use_db(stores_dir):
        for scope in scopes:
            try:
                conn = memory_db.get_connection(scope, create=True)
            except (ValueError, FileNotFoundError) as e:
                raise SplitStop("split", f"no store for scope '{scope}': {e}")
            try:
                conn.execute("BEGIN IMMEDIATE")
                mine = [r for r in entries if r["scope"] == scope]
                for r in mine:
                    insert(conn, "memory_entries", entry_cols, [r[c] for c in entry_cols])
                node_map = {}
                for r in nodes:
                    if r["scope"] == scope:
                        cur = conn.execute(f"INSERT INTO memory_nodes ({', '.join(node_cols)}) VALUES "
                                           f"({', '.join('?' * len(node_cols))})", [r[c] for c in node_cols])
                        node_map[r["id"]] = cur.lastrowid
                for r in keywords:
                    if r["node_id"] in node_map:
                        insert(conn, "node_keywords", keyword_cols,
                               [node_map[r["node_id"]] if c == "node_id" else r[c] for c in keyword_cols])
                for r in links:
                    if r["node_id"] in node_map and scope_of.get(r["entry_id"]) == scope:
                        insert(conn, "memory_node_links", link_cols,
                               [node_map[r["node_id"]] if c == "node_id" else r[c] for c in link_cols])
                for entry_id in (e for e in lost if scope_of[e] == scope):
                    node_id, added = memory_db._v8_ensure_unsorted(conn, scope)
                    added_nodes[scope] += len(added)
                    for new_id in added:
                        touched[scope].add(conn.execute("SELECT path FROM memory_nodes WHERE id = ?",
                                                        (new_id,)).fetchone()[0])
                    if node_id is None:          # '<scope>/unsorted' is a deactivated node: nothing is filed
                        continue
                    conn.execute("INSERT OR IGNORE INTO memory_node_links (entry_id, node_id, source) "
                                 "VALUES (?, ?, 'backfill')", (entry_id, node_id))
                    refiled[scope].append(entry_id)
                    touched[scope].add(f"{scope}/unsorted")
                for r in log:
                    home = scope_of.get(r["memory_id"], memory_db.BRAIN_SCOPE)   # no memory: simplex_mind's store
                    if home == scope:
                        insert(conn, "memory_access_log", log_cols, [r[c] for c in log_cols])
                if scope == memory_db.BRAIN_SCOPE:
                    for r in daily:
                        insert(conn, "daily_logs", daily_cols, [r[c] for c in daily_cols])
                # The counter: every prefix used in this store, and the one this store mints, at least one past the
                # highest number of that prefix in any store, and never below the copy's own counter.
                prefixes = {p for p in (_id_number(r["id"]) for r in mine) if p}
                prefixes = {p[0] for p in prefixes} | {memory_db.memory_prefix(scope)}
                for prefix in sorted(prefixes):
                    if prefix in counter or prefix in highest:
                        conn.execute("INSERT OR REPLACE INTO memory_counter (prefix, next_num) VALUES (?, ?)",
                                     (prefix, max(counter.get(prefix, 1), highest.get(prefix, 0) + 1)))
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        for scope in scopes:                     # keywords of the nodes whose members changed, in their own store
            if not touched[scope]:
                continue
            conn = memory_db.get_connection(scope)
            try:
                paths = sorted(touched[scope])
                ids = [r[0] for r in conn.execute(
                    f"SELECT id FROM memory_nodes WHERE path IN ({', '.join('?' * len(paths))})", paths)]
                memory_db._rebuild_on(conn, ids)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
    return {"scopes": scopes, "dropped_links": len(crossing), "refiled": refiled, "added_nodes": added_nodes,
            "touched": touched}


# --- step 5: the checks -------------------------------------------------------

def _row_hash(row) -> str:
    return hashlib.sha256(repr(tuple(row)).encode("utf-8")).hexdigest()


def check_split(copy: Path, stores_dir: Path, split: dict) -> dict:
    """Step 5 on the work folder: {"table": [row per scope], "failure":
    None or "<check>: <reason>"}. The checks run in order and stop at the
    first failure; the table always has every scope's counts. `split` is
    split_copy's result: the links and nodes it re-filed under unsorted are
    expected on top of the copy's, and keywords are compared on the nodes
    whose keywords it did not rebuild."""
    scopes, refiled, touched = split["scopes"], split["refiled"], split["touched"]
    src = _ro(copy)
    try:
        entries = src.execute("SELECT * FROM memory_entries ORDER BY rowid").fetchall()
        entry_cols = _cols(src, "memory_entries")
        expect = {s: {"active": 0, "inactive": 0, "links": 0, "nodes": 0, "keywords": 0, "access_log": 0}
                  for s in scopes}
        for r in entries:
            expect[r["scope"]]["active" if r["is_active"] else "inactive"] += 1
        for scope in scopes:
            expect[scope]["nodes"] += split["added_nodes"][scope]
            expect[scope]["links"] += len(refiled[scope])
        for (scope,) in src.execute("SELECT scope FROM memory_nodes"):
            expect[scope]["nodes"] += 1
        for scope, path in src.execute("SELECT n.scope, n.path FROM node_keywords k JOIN memory_nodes n "
                                       "ON n.id = k.node_id"):
            if path not in touched[scope]:
                expect[scope]["keywords"] += 1
        for (scope,) in src.execute("SELECT e.scope FROM memory_node_links l JOIN memory_entries e ON e.id = "
                                    "l.entry_id JOIN memory_nodes n ON n.id = l.node_id WHERE e.scope = n.scope"):
            expect[scope]["links"] += 1
        scope_of = {r["id"]: r["scope"] for r in entries}
        for (memory_id,) in src.execute("SELECT memory_id FROM memory_access_log"):
            expect[scope_of.get(memory_id, memory_db.BRAIN_SCOPE)]["access_log"] += 1
        (daily_count,) = src.execute("SELECT COUNT(*) FROM daily_logs").fetchone()
        pointers = {}
        for r in entries:
            if r["superseded_by"] is not None:
                pointers[r["id"]] = (r["superseded_by"], memory_db._resolve_on(src, r["superseded_by"]))
    finally:
        src.close()

    with memory_db.use_db(stores_dir):
        files = {scope: memory_db.store_path(scope) for scope in scopes}
        got, store_rows, old_ids, bad_links, health, daily_got = {}, {}, {}, {}, {}, 0
        for scope, path in files.items():
            con = _ro(path)
            try:
                g = {"active": 0, "inactive": 0}
                others = 0
                for s, active, n in con.execute("SELECT scope, is_active, COUNT(*) FROM memory_entries "
                                                "GROUP BY scope, is_active"):
                    if s != scope:
                        others += n
                    else:
                        g["active" if active else "inactive"] += n
                g["others"] = others
                g["links"] = con.execute("SELECT COUNT(*) FROM memory_node_links").fetchone()[0]
                g["nodes"] = con.execute("SELECT COUNT(*) FROM memory_nodes").fetchone()[0]
                g["keywords"] = sum(1 for (path,) in con.execute(
                    "SELECT n.path FROM node_keywords k JOIN memory_nodes n ON n.id = k.node_id")
                    if path not in touched[scope])
                g["unfiled"] = [e for e in refiled[scope] if con.execute(
                    "SELECT 1 FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
                    "WHERE l.entry_id = ? AND n.path = ?", (e, f"{scope}/unsorted")).fetchone() is None]
                g["access_log"] = con.execute("SELECT COUNT(*) FROM memory_access_log").fetchone()[0]
                got[scope] = g
                bad_links[scope] = con.execute(
                    "SELECT COUNT(*) FROM memory_node_links l LEFT JOIN memory_nodes n ON n.id = l.node_id "
                    "LEFT JOIN memory_entries e ON e.id = l.entry_id "
                    "WHERE n.id IS NULL OR e.id IS NULL OR n.scope != ? OR e.scope != ?", (scope, scope)
                ).fetchone()[0]
                store_rows[scope] = {r[0]: _row_hash(r[1:]) for r in con.execute(
                    f"SELECT id, {', '.join(entry_cols)} FROM memory_entries")}
                for (old,) in con.execute("SELECT old_id FROM memory_entries WHERE old_id IS NOT NULL"):
                    old_ids.setdefault(old, []).append(scope)
                health[scope] = (con.execute("PRAGMA integrity_check").fetchone()[0],
                                 len(con.execute("PRAGMA foreign_key_check").fetchall()))
                if scope == memory_db.BRAIN_SCOPE:
                    daily_got = con.execute("SELECT COUNT(*) FROM daily_logs").fetchone()[0]
            finally:
                con.close()

        failed: dict = {}

        def first_failure():
            for scope in scopes:
                e, g = expect[scope], got[scope]
                if g["others"]:
                    failed[scope] = "counts"
                    return f"counts: the store of '{scope}' holds {g['others']} row(s) of another scope"
                if (e["active"], e["inactive"]) != (g["active"], g["inactive"]):
                    failed[scope] = "counts"
                    return (f"counts: scope '{scope}' has {e['active']} active and {e['inactive']} inactive in the "
                            f"copy, {g['active']} and {g['inactive']} in its store")
            for r in entries:
                found = memory_db.locate_entry(r["id"])
                if found is None or found["scope"] != r["scope"] or \
                        Path(found["store"]).resolve() != files[r["scope"]].resolve():
                    failed[r["scope"]] = "ids"
                    return f"ids: {r['id']} (scope '{r['scope']}') is not found in the store of its scope"
                if store_rows[r["scope"]].get(r["id"]) != _row_hash([r[c] for c in entry_cols]):
                    failed[r["scope"]] = "ids"
                    return f"ids: {r['id']} differs between the copy and its store"
            for old, where in sorted(old_ids.items()):
                if len(where) > 1:
                    failed[where[0]] = "old ids"
                    return f"old ids: #{old} is in more than one store ({', '.join(where)})"
            for r in entries:
                if r["old_id"] is not None and memory_db.resolve_id(r["old_id"]) != r["id"]:
                    failed[r["scope"]] = "old ids"
                    return f"old ids: #{r['old_id']} no longer resolves to {r['id']}"
            for entry_id, (pointer, target) in pointers.items():
                if memory_db.resolve_id(pointer) != target:
                    failed[scope_of[entry_id]] = "supersede"
                    return f"supersede: {entry_id} points at {pointer}, which does not resolve as in the copy"
            for scope in scopes:
                e, g = expect[scope], got[scope]
                if g["unfiled"]:
                    failed[scope] = "links"
                    return f"links: {g['unfiled'][0]} is not under {scope}/unsorted after its link was dropped"
                if bad_links[scope]:
                    failed[scope] = "links"
                    return f"links: {bad_links[scope]} link(s) in the store of '{scope}' point outside its scope"
                if e["links"] != g["links"]:
                    failed[scope] = "links"
                    return f"links: scope '{scope}' has {e['links']} in the copy, {g['links']} in its store"
                if (e["nodes"], e["keywords"]) != (g["nodes"], g["keywords"]):
                    failed[scope] = "tree"
                    return (f"tree: scope '{scope}' has {e['nodes']} nodes and {e['keywords']} keywords in the copy, "
                            f"{g['nodes']} and {g['keywords']} in its store")
                if e["access_log"] != g["access_log"]:
                    failed[scope] = "access log"
                    return (f"access log: scope '{scope}' has {e['access_log']} rows in the copy, "
                            f"{g['access_log']} in its store")
            if daily_count != daily_got:
                failed[memory_db.BRAIN_SCOPE] = "daily logs"
                return f"daily logs: {daily_count} in the copy, {daily_got} in the simplex_mind store"
            for scope in scopes:
                integrity, fk = health[scope]
                if integrity != "ok" or fk:
                    failed[scope] = "integrity"
                    return (f"integrity: the store of '{scope}' says integrity_check {integrity!r}, "
                            f"{fk} foreign-key violation(s)")
            return None

        failure = first_failure()

    table = [{"scope": s, "store": str(_target(s)), "active": got[s]["active"], "inactive": got[s]["inactive"],
              "links": got[s]["links"], "nodes": got[s]["nodes"], "refiled": len(refiled[s]),
              "result": f"FAIL ({failed[s]})" if s in failed else ("stopped" if failure else "ok")}
             for s in scopes]
    return {"table": table, "failure": failure}


# --- step 5, a tracked store that already holds memories: the merge ------------

def merge_targets(scopes) -> list:
    """[(scope, live store)] of each scope whose store is a commit_db
    project's tracked store that already holds memory rows."""
    out = []
    for scope in scopes:
        if not _tracked(scope):
            continue
        target = _target(scope)
        if memory_db._store_exists(target) and _has_entries(target):
            out.append((scope, target))
    return out


def merge_tracked(scope: str, target: Path, split_store: Path, work: Path) -> dict:
    """The scope's new store merged into a copy of its tracked store: the
    tracked store copied with the backup API to <work>/tracked/<scope>.db
    (also what a roll back puts back), then project_db_git's merge with an
    empty base (two-way) on a further copy, its result checked by the driver
    (integrity, foreign keys) and kept at <work>/merged/<scope>.db. Nothing at
    a live path is written. Returns {"scope", "store", "tracked", "merged",
    "fingerprint" (of the tracked store as copied)}."""
    tracked = work / "tracked" / f"{scope}.db"
    backup_db.backup_one(target, tracked)
    taken = fingerprint(tracked)
    merged = work / "merged" / f"{scope}.db"
    merged.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="simplex-split-merge-") as tmp:
            tmp = Path(tmp)
            theirs = tmp / "split.db"
            backup_db.backup_one(split_store, theirs)
            kind, base, result, theirs = project_db_git._prepare(None, tracked, theirs, tmp)
            if kind != project_db_git.MEMORY:
                raise project_db_git.MergeError(f"{target} is a {kind} database, not a memory store")
            project_db_git._merge_into(result, base, theirs, kind)
            project_db_git._verify(result)
            shutil.copyfile(result, merged)
    except project_db_git.MergeError as e:
        raise SplitStop("merge", f"the store of '{scope}' ({target}) could not be merged: "
                                 f"{str(e).replace(project_db_git._RETRY, 'run it again')}")
    return {"scope": scope, "store": str(target), "tracked": tracked, "merged": merged, "fingerprint": taken}


_LOG_COLS = ("memory_id", "access_type", "query", "accessed_at", "session_id")
_KEPT_COLS = ("content", "type", "scope", "importance", "source", "created_at", "authored_at")


def _store_view(path) -> dict:
    """What check_merged compares of one memory store, read-only."""
    con = _ro(path)
    try:
        entries = {r["id"]: dict(r) for r in con.execute("SELECT * FROM memory_entries")}
        nodes = {r[0] for r in con.execute("SELECT path FROM memory_nodes")}
        links = {tuple(r) for r in con.execute("SELECT l.entry_id, n.path FROM memory_node_links l "
                                               "JOIN memory_nodes n ON n.id = l.node_id")}
        log = {tuple(r) for r in con.execute(f"SELECT {', '.join(_LOG_COLS)} FROM memory_access_log")}
        counter = dict(con.execute("SELECT prefix, next_num FROM memory_counter").fetchall())
        health = (con.execute("PRAGMA integrity_check").fetchone()[0],
                  len(con.execute("PRAGMA foreign_key_check").fetchall()))
    finally:
        con.close()
    return {"entries": entries, "nodes": nodes, "links": links, "log": log, "counter": counter, "health": health}


def check_merged(merge: dict, split_store: Path) -> dict:
    """Every check on a merged store, against its two sides (the tracked
    store as copied, the scope's new store from the split): {"failure": None
    or "<check>: <reason>", "counts": {"active", "inactive", "links",
    "nodes"} of the result, "old_ids_cleared": n}. The merge's own rules are
    expected (memory #689): tags unioned, reads the higher, a duplicate text
    closed on one row, a shared old id kept on the row whose id sorts first."""
    scope = merge["scope"]
    ours, theirs, got = _store_view(merge["tracked"]), _store_view(split_store), _store_view(merge["merged"])
    m = got["entries"]
    counts = {"active": sum(1 for r in m.values() if r["is_active"]),
              "inactive": sum(1 for r in m.values() if not r["is_active"]),
              "links": len(got["links"]), "nodes": len(got["nodes"])}
    cleared = 0

    def failure():
        nonlocal cleared
        if got["health"] != ("ok", 0):
            return f"integrity: the merged store says integrity_check {got['health'][0]!r}, " \
                   f"{got['health'][1]} foreign-key violation(s)"
        want = set(ours["entries"]) | set(theirs["entries"])
        if set(m) != want:
            lost, extra = sorted(want - set(m)), sorted(set(m) - want)
            return f"ids: the merged store lacks {lost[:3]} and adds {extra[:3]}"
        for side in (theirs, ours):
            for entry_id, row in side["entries"].items():
                both = entry_id in ours["entries"] and entry_id in theirs["entries"]
                for col in _KEPT_COLS:
                    allowed = {ours["entries"][entry_id][col], theirs["entries"][entry_id][col]} if both \
                        else {row[col]}
                    if m[entry_id][col] not in allowed:
                        return f"ids: {entry_id} has another {col} in the merged store than in either side"
                if row["superseded_by"] is not None and m[entry_id]["superseded_by"] != row["superseded_by"]:
                    return f"supersede: {entry_id} no longer points at {row['superseded_by']}"
                old = row["old_id"]
                if old is not None and m[entry_id]["old_id"] != old:
                    holders = [i for i, r in m.items() if r["old_id"] == old]
                    if len(holders) != 1 or holders[0] > entry_id:
                        return f"old ids: #{old} of {entry_id} is held by {holders or 'no memory'} in the merged store"
                    cleared += 1
        if not (ours["nodes"] | theirs["nodes"]) <= got["nodes"]:
            return f"tree: nodes {sorted((ours['nodes'] | theirs['nodes']) - got['nodes'])[:3]} are missing"
        if not (ours["links"] | theirs["links"]) <= got["links"]:
            return f"links: {sorted((ours['links'] | theirs['links']) - got['links'])[:3]} are missing"
        if got["log"] != ours["log"] | theirs["log"]:
            return (f"access log: {len(got['log'])} distinct rows in the merged store, "
                    f"{len(ours['log'] | theirs['log'])} in its two sides")
        for prefix in set(ours["counter"]) | set(theirs["counter"]):
            if got["counter"].get(prefix, 0) < max(ours["counter"].get(prefix, 0), theirs["counter"].get(prefix, 0)):
                return f"counter: {prefix} went back in the merged store"
        return None

    found = failure()
    return {"failure": f"{found} (scope '{scope}')" if found else None, "counts": counts,
            "old_ids_cleared": cleared}


# --- step 6: repositories -----------------------------------------------------

def repos_showing(paths) -> list:
    """Step 6: [{"repo", "path"}] for each store file inside a git repository
    that does not ignore it (git check-ignore, run from the nearest existing
    folder). Nothing in any repository is changed; silent outside one."""
    out = []
    for path in paths:
        path = Path(path)
        folder = path.parent
        while not folder.is_dir() and folder != folder.parent:
            folder = folder.parent
        try:
            rel = os.path.relpath(path, folder)
            ignored = subprocess.run(["git", "check-ignore", "-q", rel], cwd=str(folder), capture_output=True,
                                     timeout=10)
            if ignored.returncode != 1:          # 0: ignored; 128: no repository (or git failed)
                continue
            top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(folder), capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=10)
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
        # git prints the top level with forward slashes on Windows: native, like the path beside it
        out.append({"repo": str(Path(top.stdout.strip())) if top.returncode == 0 else str(folder), "path": str(path)})
    return out


# --- steps 7 and 8: install and archive ---------------------------------------

def _companions(path: Path) -> list:
    return [Path(f"{path}{suffix}") for suffix in ("", "-wal", "-shm")]


def place(source: Path, target: Path) -> None:
    """One store into its live place with the sqlite3 backup API, its folder made when missing."""
    target.parent.mkdir(parents=True, exist_ok=True)
    backup_db.backup_one(source, target)


def roll_back(placed: list, work: Path, restore=None) -> list:
    """The stores placed so far (and their -wal/-shm) moved into
    <work>/rolled-back/<scope>.db; [(from, to)] of what was moved, with
    (from, "ERROR ...") for a file that could not be moved. A scope in
    `restore` ({scope: copy}, a tracked store merged into) then gets its copy
    from before the merge back in place with the backup API, listed as
    (copy, target)."""
    moved = []
    restore = restore or {}
    back = work / "rolled-back"
    back.mkdir(parents=True, exist_ok=True)
    for scope, target in placed:
        dest = _free(back / f"{scope}.db")
        for src, dst in zip(_companions(Path(real_db_path(target))), _companions(dest)):
            if not src.exists():
                continue
            try:
                shutil.move(str(src), str(dst))
                moved.append((str(src), str(dst)))
            except OSError as e:
                moved.append((str(src), f"ERROR {type(e).__name__}: {e}"))
        if scope in restore:
            try:
                place(Path(restore[scope]), target)
                moved.append((str(restore[scope]), str(target)))
            except (OSError, sqlite3.Error) as e:
                moved.append((str(restore[scope]), f"ERROR {type(e).__name__}: {e} (copy it to {target} by hand)"))
    return moved


def archive(live: Path, state=None):
    """Step 8: checkpoint the old file, then move it with its -wal/-shm to
    <memory>/archive/<UTC>-memory.db. Returns (archive path, warnings);
    `state` (a dict) gets "dest" before the old file moves, "archive" the
    moment it has moved and "warnings" as they come, so an interruption after
    the move is known (moved_to_archive, F45). A
    failure before the old file itself has moved raises (the caller moves
    the stores back); once it has moved the layout is split, so a -wal or
    -shm that cannot follow is a warning naming it, never a raise. Every move
    is os.replace: archive/ is inside the memory folder, so a rename on one
    file system, and a rename that fails (Windows, while another process
    holds the file open) leaves nothing behind, where shutil.move would copy
    the file into archive/ before failing to delete it (F41). A symlinked
    live file: the real file and its -wal/-shm move, the link stays (SIMP-D2-236)."""
    live = Path(real_db_path(live))
    con = connect_db(str(live))
    try:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    folder = Path(memory_db.MEMORY_DIR) / ARCHIVE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    dest = _free(folder / f"{_stamp()}-memory.db")
    state = state if state is not None else {}
    warnings = state.setdefault("warnings", [])
    state["dest"] = dest              # an interrupt inside the rename is told by the files (moved_to_archive)
    os.replace(live, dest)
    state["archive"] = dest
    for src, dst in list(zip(_companions(live), _companions(dest)))[1:]:
        try:
            if src.exists():
                os.replace(src, dst)
        except OSError as e:
            warnings.append(f"{src} could not be moved beside the archive ({type(e).__name__}: {e}); move it to "
                            f"{dst} by hand")
    return dest, warnings


def moved_to_archive(live: Path, state: dict):
    """The archive path once the old file has moved into it (archive's
    `state`), also when an interrupt came inside the rename itself; else None."""
    if state.get("archive") is not None:
        return Path(state["archive"])
    dest = state.get("dest")
    if dest is not None and Path(dest).is_file() and not Path(live).exists():
        return Path(dest)
    return None


# --- step 9: the check afterwards ---------------------------------------------

def counts_of_file(path) -> dict:
    """{scope: [active, inactive]} of a combined file, read-only ('global' as migration 8 sorts it)."""
    out: dict = {}
    con = _ro(path)
    try:
        for scope, tags, active in con.execute("SELECT scope, tags, is_active FROM memory_entries"):
            out.setdefault(_scope_of(scope, tags), [0, 0])[0 if active else 1] += 1
    finally:
        con.close()
    return out


def counts_live() -> dict:
    """{scope: [active, inactive]} over every live store, each file read once, read-only."""
    out: dict = {}
    for path in memory_db.store_files():
        con = _ro(path)
        try:
            for scope, active, n in con.execute("SELECT scope, is_active, COUNT(*) FROM memory_entries "
                                                "GROUP BY scope, is_active"):
                out.setdefault(scope, [0, 0])[0 if active else 1] += n
        finally:
            con.close()
    return out


def after_check(archived: Path, merged=None) -> dict:
    """Run in a fresh process (step 9): the live layout as a new process sees
    it, its counts per scope against the archive; a scope merged into a
    tracked store against `merged` ({scope: [active, inactive]} of the merge's
    result). {"ok", "detail"}."""
    if memory_db.layout() != memory_db.SPLIT:
        return {"ok": False, "detail": "the live layout is still combined"}
    want, have = counts_of_file(archived), counts_live()
    want.update({scope: list(n) for scope, n in (merged or {}).items()})
    diff = [f"{s}: archive {want.get(s, [0, 0])}, live {have.get(s, [0, 0])}"
            for s in sorted(set(want) | set(have)) if want.get(s, [0, 0]) != have.get(s, [0, 0])]
    if diff:
        return {"ok": False, "detail": "counts differ (active, inactive): " + "; ".join(diff)}
    total = sum(a + i for a, i in want.values())
    also = f" and the {len(merged)} merged store(s)" if merged else ""
    return {"ok": True, "detail": f"live layout split, {total} memories in {len(want)} scope(s), counts equal to "
                                  f"the archive{also}"}


def run_after_check(archived: Path, merged=None) -> dict:
    """Step 9 in a subprocess: this file with --after-check, so the layout is
    opened fresh (memory_db caches it per process). Not run when this
    process's memory folder is not the one the code reads in a new process
    (a test that points memory_db elsewhere)."""
    if Path(memory_db.MEMORY_DIR).resolve() != Path(CODE_MEMORY_DIR).resolve():
        return {"ok": False, "detail": f"not run: {memory_db.MEMORY_DIR} is not the memory folder of this code "
                                       f"({CODE_MEMORY_DIR})"}
    try:
        res = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--after-check", str(archived),
                              "--merged-counts", json.dumps(merged or {})],
                             cwd=str(Path(CODE_MEMORY_DIR).parents[1]), capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=300)
        lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
        return json.loads(lines[-1]) if lines else {"ok": False, "detail": f"no result (exit {res.returncode}): "
                                                                            f"{res.stderr.strip()[-500:]}"}
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        return {"ok": False, "detail": f"could not run ({type(e).__name__}: {e})"}


# --- the command ----------------------------------------------------------------

def copy_split_check(source: Path, work: Path) -> dict:
    """Steps 3 to 5 on a copy, for a comparison of recall before and after the
    split (SIMP-D1-188): `source`, a memory.db copy, copied into `work` and
    migrated (copy_live), split into <work>/stores (split_copy) and checked
    (check_split). No backup, no merge into a commit_db project's tracked
    store (that reads a live store), nothing installed or archived. Returns
    {"copy", "stores", "split", "table", "failure"}; raises ValueError for a
    source that is a live store or a `work` that exists or takes a live
    store's place, SplitStop as the steps do."""
    source, work = Path(source), Path(work)
    refused = memory_db.live_store_refusal(source)
    if refused:
        raise ValueError(f"{source} {refused}; the split runs on a copy")
    refused = memory_db.live_store_refusal(work)
    if refused or work.exists():
        raise ValueError(f"{work} {refused or 'already exists'}; the split goes to a new folder")
    work.mkdir(parents=True)
    copy, _ = copy_live(source, work)
    split = split_copy(copy, work / "stores")
    checked = check_split(copy, work / "stores", split)
    return {"copy": copy, "stores": work / "stores", "split": split, "table": checked["table"],
            "failure": checked["failure"]}


def run(apply: bool, say=print) -> dict:
    """Steps 1 to 9 (1 to 6 without `apply`). Returns the outcome dict the
    command prints; `say` receives each progress line."""
    live = _live_file()
    result = {"apply": apply, "live": str(live), "outcome": None, "reason": None, "refusals": [], "backup": None,
              "work": None, "table": [], "dropped_links": 0, "refiled": 0, "repos": [], "merged": [],
              "installed": [], "rolled_back": [], "archive": None, "warnings": [], "after_check": None}

    found = refusals(live)
    if found:
        result.update(outcome="refused", reason="; ".join(found), refusals=found)
        return result

    try:
        result["backup"] = str(backup_db.backup_all(Path(memory_db.MEMORY_DIR).parent / "backups"))
    except backup_db.BackupError as e:
        result.update(outcome="stopped", reason=f"backup: {e} (snapshot {e.target})")
        return result
    say(f"backup: {result['backup']}")

    work = _free(Path(memory_db.MEMORY_DIR) / WORK_DIR / _stamp())
    work.mkdir(parents=True)
    result["work"] = str(work)
    try:
        copy, taken = copy_live(live, work)
        say(f"copy: {copy}")
        split = split_copy(copy, work / "stores")
        result["dropped_links"] = split["dropped_links"]
        result["refiled"] = sum(len(v) for v in split["refiled"].values())
        checked = check_split(copy, work / "stores", split)
    except SplitStop as e:
        result.update(outcome="stopped", reason=f"{e.step}: {e}")
        return result
    except (sqlite3.Error, OSError, ValueError, RuntimeError) as e:
        result.update(outcome="stopped", reason=f"copy and split: {type(e).__name__}: {e}")
        return result
    result["table"] = checked["table"]
    if checked["failure"]:
        result.update(outcome="stopped", reason=f"check {checked['failure']}")
        return result
    merges = {}
    try:
        for scope, target in merge_targets(row["scope"] for row in result["table"]):
            with memory_db.use_db(work / "stores"):
                split_store = memory_db.store_path(scope)
            merge = merge_tracked(scope, target, split_store, work)
            verdict = check_merged(merge, split_store)
            row = next(r for r in result["table"] if r["scope"] == scope)
            row.update(verdict["counts"], result="FAIL (merge)" if verdict["failure"] else "merged")
            merges[scope] = merge
            result["merged"].append({"scope": scope, "store": str(target), "tracked_copy": str(merge["tracked"]),
                                     "merged": str(merge["merged"]), "old_ids_cleared": verdict["old_ids_cleared"],
                                     "active": verdict["counts"]["active"], "inactive": verdict["counts"]["inactive"]})
            say(f"merge: {target} (tracked by git) with this computer's '{scope}' memories -> {merge['merged']}")
            if verdict["failure"]:
                result.update(outcome="stopped", reason=f"check merge {verdict['failure']}")
                return result
    except SplitStop as e:
        result.update(outcome="stopped", reason=f"{e.step}: {e}")
        return result
    except (sqlite3.Error, OSError, ValueError, RuntimeError) as e:
        result.update(outcome="stopped", reason=f"merge: {type(e).__name__}: {e}")
        return result
    result["repos"] = repos_showing(row["store"] for row in result["table"])
    tracked = {row["store"] for row in result["table"] if memory_db._resolver().commits_db(row["scope"])}
    for r in result["repos"]:
        r["commit_db"] = r["path"] in tracked     # its repository tracks it by design (F67)
    if not apply:
        result["outcome"] = "dry_run"
        return result

    with memory_db.use_db(work / "stores"):
        sources = [(row["scope"], merges[row["scope"]]["merged"] if row["scope"] in merges
                    else memory_db.store_path(row["scope"])) for row in result["table"]]
    if fingerprint(live) != taken:
        result.update(outcome="stopped", reason="memory changed during the split, run it again")
        return result
    placed = []
    archived_state: dict = {}
    try:
        for scope, source in sources:
            target = _target(scope)
            memory_db._check_store_folder(scope, target)
            if scope in merges and fingerprint(target) != merges[scope]["fingerprint"]:
                raise SplitStop("install", f"the store of '{scope}' ({target}) changed during the split (a pull or "
                                           f"a commit there), run it again")
            placed.append((scope, target))
            place(source, target)
            result["installed"].append({"scope": scope, "store": str(target)})
            say(f"install: {target}")
        if fingerprint(live) != taken:
            raise SplitStop("install", "memory changed during the split, run it again")
        archived, result["warnings"] = archive(live, archived_state)
        result["archive"] = str(archived)
    except BaseException as e:
        moved = moved_to_archive(live, archived_state)
        if moved is None:
            restore = {scope: merge["tracked"] for scope, merge in merges.items()}
            result["rolled_back"] = [{"from": a, "to": b} for a, b in roll_back(placed, work, restore)]
            result["installed"] = []
            reason = str(e) if isinstance(e, SplitStop) else f"{type(e).__name__}: {e}"
            result.update(outcome="install_failed", reason=f"install: {reason}; the old file is untouched and the "
                                                           f"layout stays combined")
            if not isinstance(e, Exception):
                raise
            return result
        # The old file has moved: the layout is split with every store in place, so nothing is rolled back
        # (that would leave no memories where a read looks); the run is finished (F45).
        result["archive"] = str(moved)
        result["warnings"] = list(archived_state.get("warnings") or [])
        for src, dst in list(zip(_companions(Path(real_db_path(live))), _companions(moved)))[1:]:
            if src.exists() and not any(str(src) in w for w in result["warnings"]):
                result["warnings"].append(f"{src} was not moved beside the archive; move it to {dst} by hand")
        result["warnings"].append(f"interrupted after the old file moved ({type(e).__name__}); the split is "
                                  f"finished, nothing was rolled back")
    say(f"archive: {live} -> {result['archive']}")
    for warning in result["warnings"]:
        say(f"WARN {warning}")
    result["after_check"] = run_after_check(Path(result["archive"]),
                                            {m["scope"]: [m["active"], m["inactive"]] for m in result["merged"]})
    result["outcome"] = "installed" if result["after_check"]["ok"] else "installed_check_failed"
    return result


def _print_table(rows) -> None:
    head = ("scope", "store", "active", "inactive", "links", "nodes", "refiled", "result")
    cells = [head] + [tuple(str(r[k]) for k in head) for r in rows]
    widths = [max(len(c[i]) for c in cells) for i in range(len(head))]
    for n, line in enumerate(cells):
        print("  " + "  ".join(v.ljust(w) for v, w in zip(line, widths)).rstrip())
        if n == 0:
            print("  " + "  ".join("-" * w for w in widths))


def report(result: dict) -> None:
    """The text output after run()."""
    if result["table"]:
        _print_table(result["table"])
    if result["dropped_links"]:
        print(f"dropped: {result['dropped_links']} tree link(s) between a memory and a node of another scope "
              f"(a memory hangs only under its own scope's nodes); {result['refiled']} memory(ies) left with no "
              f"link filed under their scope's unsorted node")
    shown = [r for r in result["repos"] if not r.get("commit_db")]
    if shown:
        print("repositories that would show the new store file (nothing there is edited; add it to that "
              "repository's .gitignore):")
        for r in shown:
            print(f"  {r['repo']}: {r['path']}")
    for r in result["repos"]:
        if r.get("commit_db"):
            print(f"tracked by design (commit_db): {r['repo']}: {r['path']}")
    for m in result["merged"]:
        print(f"merged: the {m['active'] + m['inactive']} memories of '{m['scope']}' in {m['store']} (tracked by "
              f"git: the other computer's and this computer's) are one store; its copy from before is "
              f"{m['tracked_copy']}" + (f"; {m['old_ids_cleared']} old number(s) stay with the other computer's "
                                        f"memory" if m["old_ids_cleared"] else ""))
    for r in result["rolled_back"]:
        print(f"moved back: {r['from']} -> {r['to']}")
    if result["work"]:
        print(f"work folder kept: {result['work']}")
    outcome = result["outcome"]
    if outcome == "refused":
        for reason in result["refusals"]:
            print(f"ERROR refused: {reason}")
    elif outcome in ("stopped", "install_failed"):
        print(f"ERROR stopped at {result['reason']}")
    elif outcome == "dry_run":
        print("OK dry run: every check passed; nothing was written at a live path. "
              "simplex memory split --apply installs the stores and archives the old file")
    elif outcome == "installed":
        print(f"OK split: {len(result['installed'])} store(s) installed, the old file archived at "
              f"{result['archive']}; after: {result['after_check']['detail']}")
    else:
        print(f"ERROR the stores are installed and the old file archived at {result['archive']}, but the check "
              f"afterwards failed: {result['after_check']['detail']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Convert the combined memory file into one store per scope "
                                             "(dry run by default)")
    ap.add_argument("--apply", action="store_true",
                    help="install the stores and archive the old file (default: a dry run, checks only)")
    ap.add_argument("--json", action="store_true", help="print the table and the outcome as JSON")
    ap.add_argument("--after-check", type=Path, help=argparse.SUPPRESS)
    ap.add_argument("--merged-counts", default="{}", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    if args.after_check is not None:
        print(json.dumps(after_check(args.after_check, json.loads(args.merged_counts))))
        return 0
    if not args.json:
        print("memory split: " + ("--apply" if args.apply else "dry run (nothing is written at a live path)"))
    result = run(args.apply, say=(lambda line: None) if args.json else print)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        report(result)
    return 0 if result["outcome"] in ("dry_run", "installed") else 1


if __name__ == "__main__":
    sys.exit(main())
