"""
Tool: Memory Tree (SIMP-L3-028, store: SIMP-L3-031)
Purpose: A tree of context nodes in memory.db that memories hang under. Each
         node has a path ('<scope>/<context>/<sub-context>'), a display name, a
         description, an embedding and abstraction keywords; memories are
         linked to nodes (a memory can sit under several).

Library only — the CLI is memory_tree_cli.py (`simplex memory tree`), the
memory_write --path filing goes through link(), a write without --path through
file_auto() (SIMP-D1-147). Every function returns a dict
{"success": ..., ...} like memory_db's, except the term helpers,
nearest_nodes(), and the situation and walk functions recall uses
(SIMP-L3-033: situation(), walk()). Nothing is deleted: a merged node is
deactivated, its links and keywords moved (R11).

Rules (memory #215, R6-R11):
- Paths: segments match SEGMENT, joined by '/'. The first segment is the
  scope, 'you', 'simplex_mind' or a project registered in projects.yaml,
  spelled as registered (SCOPE_SEGMENT, so 'My_Project' works); the scope
  root's path is the scope itself, created on first use. At most MAX_DEPTH
  levels below the root.
- Scope (R8, SIMP-D1-180): a memory links under a node of its own scope
  only; nodes move and merge within one scope only.
- Keywords (R6): one row per (node, term, source); rebuild_keywords()
  replaces the 'name'/'description'/'member' rows and keeps 'miss'/'manual'.
  Readers take MAX(weight) per (node, term).
"""

import difflib
import json
import math
import re
import sqlite3
import sys
from collections import Counter
from dataclasses import InitVar, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from . import hook_state, memory_db
    from . import memory_recall as _recall
    from .memory_recall import BRAIN_NOISE, STOPWORDS, _cosine, content_tokens
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hook_state
    import memory_db
    import memory_recall as _recall
    from memory_recall import BRAIN_NOISE, STOPWORDS, _cosine, content_tokens
try:
    from .._common import connect_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import connect_db

SEGMENT = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")              # every segment below the scope
SCOPE_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")     # the scope: 'you', 'simplex_mind' or a project name
MAX_DEPTH = 3              # levels below the scope root: '<scope>/a/b/c' is the deepest path
SIBLING_SIMILARITY = 0.8   # difflib ratio of slug or name at which a new sibling is refused
KW_NAME = 1.0              # weight of a term of the node's name
KW_DESC = 0.7              # ...of its description
KW_MEMBER_MAX = 0.6        # ...of the most distinctive term of its linked memories
MEMBER_TERMS = 12          # member terms kept per node
MIN_TERM_CHARS = 3         # shorter terms are dropped by terms_of()
SUGGEST_MIN_SCORE = 0.6    # nearest_nodes() drops nodes scoring below this
LINK_SOURCES = ('write', 'backfill', 'miss', 'manual')
DERIVED_SOURCES = ('name', 'description', 'member')   # rebuilt; 'miss'/'manual' survive
# The first automatic build of a machine's tree (memory_tree_backfill.maintain,
# SIMP-D1-147) waited for the recall scoring battery's chosen settings
# (SIMP-D1-098): they are the default since SIMP-D1-172 (SIMP-D1-092 step 4),
# so every machine builds its first tree on its next weekly upkeep.
TREE_BUILD_READY = True


# --- terms ------------------------------------------------------------------

def normalize_term(word: str) -> str:
    """One shared normal form for keyword terms (R9): lowercase, a possessive
    's stripped, then light stemming — 'ies' -> 'y', 'sses' -> 'ss', a trailing
    'es' after s/x/z/ch/sh dropped, else a trailing 's' dropped (not 'ss'),
    then 'ing'/'ed' dropped when 4+ letters remain. baffles -> baffle,
    fabricated -> fabricat, fabrication -> fabrication."""
    w = (word or "").strip().lower()
    for possessive in ("'s", "’s"):
        if w.endswith(possessive):
            w = w[:-2]
            break
    if w.endswith("ies") and len(w) > 3:
        w = w[:-3] + "y"
    elif w.endswith("sses"):
        w = w[:-2]
    elif w.endswith("es") and w[:-2].endswith(("s", "x", "z", "ch", "sh")):
        w = w[:-2]
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 1:
        w = w[:-1]
    for suffix in ("ing", "ed"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 4:
            w = w[:-len(suffix)]
            break
    return w


def terms_of(text: str) -> List[str]:
    """The tokens of `text` through memory_recall's tokenizer path
    (content_tokens: tokenize minus STOPWORDS), minus BRAIN_NOISE and pure
    digits, each normalize_term-ed; terms under MIN_TERM_CHARS, and terms the
    stemming turned into a stopword or noise word ('needs' -> 'need'), dropped.
    Repeats are kept (term frequency counts them)."""
    out = []
    for token in content_tokens(text or ""):
        if token.isdigit() or token in BRAIN_NOISE:
            continue
        term = normalize_term(token)
        if len(term) >= MIN_TERM_CHARS and term not in BRAIN_NOISE and term not in STOPWORDS:
            out.append(term)
    return out


# --- paths ------------------------------------------------------------------

def known_scopes() -> List[str]:
    """'simplex_mind' and 'you' (SIMP-D1-180) plus every project registered
    in projects.yaml."""
    try:
        from .. import project_resolver
    except ImportError:
        import project_resolver
    fixed = [memory_db.BRAIN_SCOPE, memory_db.YOU_SCOPE]
    return fixed + sorted(p for p in project_resolver.load_projects() if p not in fixed)


def parse_path(path: str) -> Tuple[Optional[List[str]], Optional[str]]:
    """(segments, None) for a valid node path, (None, error) otherwise."""
    text = (path or "").strip().strip("/")
    if not text:
        return None, "empty node path"
    segments = text.split("/")
    if not SCOPE_SEGMENT.match(segments[0]):
        return None, (f"invalid scope segment '{segments[0]}' in '{text}': 'you', 'simplex_mind' or a "
                      f"project name as registered in projects.yaml")
    for seg in segments[1:]:
        if not SEGMENT.match(seg):
            return None, (f"invalid path segment '{seg}' in '{text}': segments are lowercase letters "
                          f"and digits, words joined by single hyphens")
    scopes = known_scopes()
    if segments[0] not in scopes:
        return None, f"unknown scope '{segments[0]}' in '{text}': known scopes are {', '.join(scopes)}"
    if len(segments) - 1 > MAX_DEPTH:
        return None, (f"'{text}' is {len(segments) - 1} levels below its root '{segments[0]}': "
                      f"at most {MAX_DEPTH} are allowed")
    return segments, None


def _depth(path: str) -> int:
    return path.count("/")


def _parent_of(path: str) -> Optional[str]:
    return path.rsplit("/", 1)[0] if "/" in path else None


def _default_name(path: str) -> str:
    return path.rsplit("/", 1)[-1].replace("-", " ")


# --- stores (SIMP-D1-180) ---------------------------------------------------
#
# A node and every memory linked under it share one store (R8: a memory links
# under its own scope's nodes only), so each node function opens the store of
# its path's scope. Node ids are integers per file: one is never used without
# the connection of its store.

def _scope_of(path: str) -> str:
    """The scope a node path starts with (its root segment)."""
    return (path or "").strip().strip("/").split("/")[0]


def _open_store(scope: str, create: bool = False):
    """A connection to `scope`'s memory store (memory_db.get_connection; the
    one file in the combined layout); None when that store does not exist yet
    and `create` is False (it then holds no node and no memory)."""
    try:
        return memory_db.get_connection(scope, create=create)
    except FileNotFoundError:
        if create:
            raise
        return None


def _node_at(path: str):
    """The active node row at `path` from its store, or None."""
    conn = _open_store(_scope_of(path))
    if conn is None:
        return None
    try:
        return _get_node(conn, path)
    finally:
        conn.close()


def _entry_row(given, conn=None):
    """(stored id, {id, scope, is_active}) of the memory `given` names (any
    form memory_db.resolve_id takes): looked for on `conn` first (the store
    of the node it is to link under), then in every store (memory_db's
    locate_entry); (given, None) when no store holds it."""
    if conn is not None:
        entry_id = memory_db._resolve_on(conn, given)
        # An old number held here by the other computer's row (a commit_db store) is this computer's only
        # when no store has one of this computer's rows under it (ruling memory #703).
        if entry_id is not None and memory_db._old_number(given) is not None \
                and not memory_db.from_this_computer(entry_id):
            loc = memory_db.locate_entry(given)
            if loc is not None and loc["id"] != entry_id:
                entry_id = None
        if entry_id is not None:
            row = conn.execute("SELECT id, scope, is_active FROM memory_entries WHERE id = ?",
                               (entry_id,)).fetchone()
            if row is not None:
                return entry_id, dict(row)
    loc = memory_db.locate_entry(given)
    if loc is None:
        return given, None
    rows = list(memory_db.read_scopes([loc["scope"] or memory_db.BRAIN_SCOPE],
                                      "SELECT id, scope, is_active FROM memory_entries WHERE id = ?", (loc["id"],)))
    return loc["id"], (dict(rows[0]) if rows else None)


def store_files(scopes=None) -> List[Path]:
    """The memory files that exist among those a read of `scopes` opens
    (scope names; None every store; memory_db's layout decides): the one
    file in the combined layout, each scope's own store in the split one.
    Read-only callers open them with _read_only."""
    return [p for p in memory_db._read_files(None if scopes is None else list(scopes)) if memory_db._store_exists(p)]


def _scopes_by_file(scopes) -> List[Tuple[Path, List[str]]]:
    """[(file, the scopes of `scopes` it is the store of)] for the stores that
    exist, in the order first named; the combined file is every scope's."""
    out: Dict[Path, List[str]] = {}
    for scope in scopes:
        try:
            path = memory_db.store_path(scope)
        except ValueError:
            continue
        if memory_db._store_exists(path):
            out.setdefault(Path(path), []).append(scope)
    return list(out.items())


def memory_home() -> Path:
    """The folder the memory files of this process live in, for the files
    kept beside them (the upkeep's state, a draft): database/memory/ on the
    live database, a copy's folder under memory_db.use_db (the folder itself
    for a folder of stores), a test file's folder otherwise."""
    path = Path(memory_db.DB_PATH)
    return path if path.is_dir() else path.parent


UNION_TABLES = ("memory_entries", "memory_nodes", "node_keywords", "memory_node_links")


def read_only_union(files: Optional[List[Path]] = None, connect=None) -> sqlite3.Connection:
    """One read-only view of several memory files (the split layout's stores,
    or a folder copy of them): an in-memory database holding a copy of their
    memory_entries, memory_nodes, node_keywords and memory_node_links rows,
    for the tools that read the whole tree at once (the backfill, the battery,
    the eval). Memories of several files in created_at order (stable: a
    file's own rowid order within one time), so ORDER BY rowid reads oldest
    first across files; node
    ids renumbered and their keywords and links with them, a path held by two
    files kept from the first (stores() order). Columns are the union of the
    files' columns, a missing one NULL. `files`: None every existing store;
    `connect`: the read-only opener (default _read_only). Never writes a file."""
    files = store_files() if files is None else [Path(f) for f in files]
    connect = connect or _read_only
    columns: Dict[str, List[str]] = {}
    data: Dict[str, List[Tuple[int, Dict[str, Any]]]] = {t: [] for t in UNION_TABLES}
    for idx, path in enumerate(files):
        con = connect(path)
        try:
            con.row_factory = sqlite3.Row
            names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            for table in UNION_TABLES:
                if table not in names:
                    continue
                cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
                known = columns.setdefault(table, [])
                known += [c for c in cols if c not in known]
                order = " ORDER BY rowid" if table in ("memory_entries", "memory_nodes") else ""
                data[table] += [(idx, dict(r)) for r in con.execute(f"SELECT * FROM {table}{order}")]
        finally:
            con.close()
    out = connect_db(":memory:")
    out.row_factory = sqlite3.Row
    node_ids: Dict[Tuple[int, Any], int] = {}
    paths = set()
    for table in UNION_TABLES:
        if table not in columns:
            continue
        cols = columns[table]
        names = ", ".join(f'"{c}"' for c in cols)
        out.execute(f"CREATE TABLE {table} ({names})")
        rows = data[table]
        if table == "memory_entries":
            rows = sorted(rows, key=lambda r: str(r[1].get("created_at") or "")) if len(files) > 1 else rows
        elif table == "memory_nodes":
            kept = []
            for idx, row in rows:
                if row.get("path") in paths:
                    continue
                paths.add(row.get("path"))
                node_ids[(idx, row.get("id"))] = len(kept) + 1
                kept.append((idx, dict(row, id=len(kept) + 1)))
            rows = kept
        else:
            rows = [(idx, dict(row, node_id=node_ids[(idx, row.get("node_id"))])) for idx, row in rows
                    if (idx, row.get("node_id")) in node_ids]
        out.executemany(f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' * len(cols))})",
                        [tuple(row.get(c) for c in cols) for _, row in rows])
    out.commit()
    return out


def folder_stores(folder) -> List[Path]:
    """The store files of a folder copy (use_db(folder): <folder>/<scope>.db),
    'you' and 'simplex_mind' first, the rest by name."""
    files = {p.stem: p for p in Path(folder).glob("*.db") if p.is_file()}
    head = [s for s in (memory_db.YOU_SCOPE, memory_db.BRAIN_SCOPE) if s in files]
    return [files[s] for s in head] + [files[s] for s in sorted(files) if s not in head]


def read_only_db(path=None) -> sqlite3.Connection:
    """A read-only connection to the memories at `path`: a file (a combined
    copy) opened mode=ro; a folder copy of the stores (SIMP-D1-180) as
    read_only_union of its files. None: where memory_db points (its combined
    file, else the union of every store). Never creates or writes a file."""
    if path is None:
        if memory_db.layout() == memory_db.COMBINED:
            return _read_only(memory_db.DB_PATH)
        return read_only_union()
    if Path(path).is_dir():
        return read_only_union(folder_stores(path))
    return _read_only(path)


# --- rows -------------------------------------------------------------------

def _node_dict(row) -> Optional[Dict[str, Any]]:
    """A memory_nodes row without its embedding blob (memory_db.row_to_dict)."""
    return memory_db.row_to_dict(row)


def _get_node(conn, path: str, active_only: bool = True):
    sql = "SELECT * FROM memory_nodes WHERE path = ?" + (" AND is_active = 1" if active_only else "")
    return conn.execute(sql, (path,)).fetchone()


def _keyword_count(conn, node_id: int) -> int:
    return conn.execute("SELECT COUNT(DISTINCT term) FROM node_keywords WHERE node_id = ?",
                        (node_id,)).fetchone()[0]


def _node_keywords(conn, node_id: int) -> List[Dict[str, Any]]:
    """One row per term: MAX(weight) over its sources, highest weight first."""
    rows = conn.execute(
        "SELECT term, MAX(weight) AS weight, GROUP_CONCAT(source) AS sources FROM node_keywords "
        "WHERE node_id = ? GROUP BY term ORDER BY weight DESC, term", (node_id,)).fetchall()
    return [{"term": r["term"], "weight": round(r["weight"], 4),
             "sources": sorted(set((r["sources"] or "").split(",")))} for r in rows]


def _ensure_root(conn, scope: str):
    """The scope root row, created on first use (name = the scope, no description)."""
    row = _get_node(conn, scope, active_only=False)
    if row is None:
        conn.execute("INSERT INTO memory_nodes (path, scope, parent_path, name) VALUES (?, ?, NULL, ?)",
                     (scope, scope, scope))
        row = _get_node(conn, scope, active_only=False)
        rebuild_keywords(row["id"], conn=conn)
    return row


# --- embedding --------------------------------------------------------------

def _embedding_module():
    try:
        from . import embed_memory
    except ImportError:
        import embed_memory
    return embed_memory


def _embed(text: str) -> Tuple[Optional[List[float]], Optional[str]]:
    """(vector, model) through embed_memory.generate_embedding, or (None, None)
    when the backend fails or is unavailable. Never raises."""
    try:
        res = _embedding_module().generate_embedding(text)
        if res.get("success") and res.get("embedding"):
            return list(res["embedding"]), res.get("model")
    except Exception:
        pass
    return None, None


def _node_text(name: str, description: Optional[str]) -> str:
    return f"{name}. {description}" if description else name


def _refresh_embedding(conn, node_id: int) -> str:
    """Embed '<name>. <description>' and store it; returns the model name or
    'unavailable' (the columns are left NULL)."""
    row = conn.execute("SELECT name, description FROM memory_nodes WHERE id = ?", (node_id,)).fetchone()
    vector, model = _embed(_node_text(row["name"], row["description"]))
    if vector is None:
        conn.execute("UPDATE memory_nodes SET embedding = NULL, embedding_model = NULL WHERE id = ?", (node_id,))
        return "unavailable"
    blob = _embedding_module().embedding_to_bytes(vector)
    conn.execute("UPDATE memory_nodes SET embedding = ?, embedding_model = ? WHERE id = ?",
                 (blob, model, node_id))
    return model or "unavailable"


# --- keywords ---------------------------------------------------------------

def _member_terms(conn, node_id: int, scope: str, descendants: bool = False) -> List[Tuple[str, float]]:
    """The MEMBER_TERMS most distinctive terms of the node's active linked
    memories: tf (over all their contents) x smoothed idf (over every active
    memory the node's scope sees, memory_db.scope_predicate), as (term, weight), the best at
    KW_MEMBER_MAX. With `descendants` the members are the active memories
    linked under the node or any active node below it, each counted once
    (prefix aggregation of the addressed tree, SIMP-D1-161 R1)."""
    if descendants:
        path = conn.execute("SELECT path FROM memory_nodes WHERE id = ?", (node_id,)).fetchone()[0]
        ids = {node_id} | {r["id"] for r in _subtree(conn, path, active_only=True)}
        marks = ",".join("?" * len(ids))
        members = [r[0] or "" for r in conn.execute(
            "SELECT e.content FROM memory_entries e WHERE e.is_active = 1 AND e.id IN "
            f"(SELECT entry_id FROM memory_node_links WHERE node_id IN ({marks}))", sorted(ids))]
    else:
        members = [r[0] or "" for r in conn.execute(
            "SELECT e.content FROM memory_node_links l JOIN memory_entries e ON e.id = l.entry_id "
            "WHERE l.node_id = ? AND e.is_active = 1", (node_id,))]
    if not members:
        return []
    tf = Counter()
    for content in members:
        tf.update(terms_of(content))
    if not tf:
        return []
    pool = _idf_pool(conn, scope)
    df = Counter()
    for content in pool:
        df.update(set(terms_of(content)))
    n = len(pool)
    scored = [(term, count * (math.log((1 + n) / (1 + df[term])) + 1)) for term, count in tf.items()]
    scored.sort(key=lambda s: (-s[1], s[0]))
    scored = scored[:MEMBER_TERMS]
    best = scored[0][1]
    return [(term, round(KW_MEMBER_MAX * score / best, 4)) for term, score in scored]


def _conn_file(conn) -> Optional[Path]:
    """The file a connection has open as 'main', None for an in-memory one."""
    try:
        name = conn.execute("PRAGMA database_list").fetchone()[2]
    except (sqlite3.Error, TypeError, IndexError):
        return None
    return Path(name) if name else None


def _idf_pool(conn, scope: str) -> List[str]:
    """The contents of every active memory a node of `scope` sees
    (memory_db.scope_predicate, visible_scopes): read from `conn` (its
    store, the caller's transaction included) and, in the split layout, from
    every other store of those scopes, so a project node's pool still holds
    the 'you' memories the combined file gave it (SIMP-D1-180). An in-memory
    connection (the draft's scorer, a read-only union) is the pool itself."""
    pred_sql, pred_params = memory_db.scope_predicate(scope)
    sql = f"SELECT content FROM memory_entries WHERE {pred_sql}"
    pool = [r[0] or "" for r in conn.execute(sql, pred_params)]
    own = _conn_file(conn)
    if own is None or memory_db.layout() != memory_db.SPLIT:
        return pool
    for path in store_files(memory_db.visible_scopes(scope)):
        if memory_db._same_file(path, own):
            continue
        try:
            con = _read_only(path)
            try:
                pool += [r[0] or "" for r in con.execute(sql, pred_params)]
            finally:
                con.close()
        except sqlite3.Error:
            continue          # a store that cannot be read (F31) leaves the pool, not the rebuild
    return pool


def rebuild_keywords(node_id: int, conn=None, descendants: bool = False) -> Dict[str, Any]:
    """Replace the node's 'name', 'description' and 'member' keyword rows
    ('miss'/'manual' rows are kept): name terms at KW_NAME, description terms
    at KW_DESC, member terms from _member_terms() (over the node's subtree
    with `descendants`, opt-in: only the addressed tree's build passes it).
    A term in several sources keeps one row per source. With `conn` the
    caller commits. A node id is a number within one store: `conn` is that
    store's connection; without one only the combined layout's one file
    can be meant (the split layout refuses)."""
    own = conn is None
    if own:
        if memory_db.layout() == memory_db.SPLIT:
            return {"success": False, "error": f"node id {node_id}: node ids are per store in the split "
                                               f"layout; pass the store's connection"}
        conn = memory_db.get_connection(memory_db.BRAIN_SCOPE)   # combined: every scope opens the one file
    try:
        node = conn.execute("SELECT * FROM memory_nodes WHERE id = ?", (node_id,)).fetchone()
        if node is None:
            return {"success": False, "error": f"node id {node_id} not found"}
        marks = ",".join("?" * len(DERIVED_SOURCES))
        conn.execute(f"DELETE FROM node_keywords WHERE node_id = ? AND source IN ({marks})",
                     (node_id, *DERIVED_SOURCES))
        rows = [(term, KW_NAME, 'name') for term in sorted(set(terms_of(node["name"])))]
        rows += [(term, KW_DESC, 'description') for term in sorted(set(terms_of(node["description"] or "")))]
        rows += [(term, weight, 'member')
                 for term, weight in _member_terms(conn, node_id, node["scope"], descendants=descendants)]
        conn.executemany("INSERT INTO node_keywords (node_id, term, weight, source) VALUES (?, ?, ?, ?)",
                         [(node_id, term, weight, source) for term, weight, source in rows])
        if own:
            conn.commit()
        return {"success": True, "node_id": node_id, "keywords": _keyword_count(conn, node_id)}
    finally:
        if own:
            conn.close()


def rebuild_for_entry(entry_id: str) -> Dict[str, Any]:
    """Rebuild the keywords of every node memory `entry_id` is linked under
    (memory_db calls it after a retire, restore, supersede or content edit,
    SIMP-L3-031 F1), in the store that holds the memory. A no-op without
    links, without the tree tables or when no store holds it."""
    loc = memory_db.locate_entry(entry_id)
    if loc is None:
        return {"success": True, "nodes": []}
    conn = memory_db.get_connection(loc["scope"] or memory_db.BRAIN_SCOPE)
    try:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_node_links'").fetchone() \
                is None:
            return {"success": True, "nodes": []}
        nodes = [r[0] for r in conn.execute(
            "SELECT node_id FROM memory_node_links WHERE entry_id = ? ORDER BY node_id", (loc["id"],))]
    finally:
        conn.close()
    return rebuild_nodes(nodes, scope=loc["scope"])


def rebuild_nodes(node_ids: List[int], scope: Optional[str] = None) -> Dict[str, Any]:
    """Rebuild the keywords of each node in `node_ids` in one transaction
    (memory_db's hard delete calls it once the entry's links are gone). The
    ids are those of `scope`'s store (None: the combined layout's one file)."""
    nodes = sorted(set(node_ids))
    if not nodes:
        return {"success": True, "nodes": []}
    conn = memory_db.get_connection(scope or memory_db.BRAIN_SCOPE)
    try:
        for node_id in nodes:
            rebuild_keywords(node_id, conn=conn)
        conn.commit()
        return {"success": True, "nodes": nodes}
    finally:
        conn.close()


def keywords(path: str) -> Dict[str, Any]:
    """The node's terms, one per term with MAX(weight) and its sources."""
    _, error = parse_path(path)
    if error:
        return {"success": False, "error": error}
    path = path.strip().strip("/")
    conn = _open_store(_scope_of(path))
    if conn is None:
        return {"success": False, "error": f"no active node '{path}'"}
    try:
        node = _get_node(conn, path)
        if node is None:
            return {"success": False, "error": f"no active node '{path}'"}
        return {"success": True, "path": path, "keywords": _node_keywords(conn, node["id"])}
    finally:
        conn.close()


# --- nodes ------------------------------------------------------------------

def _similar_sibling(conn, parent: str, path: str, name: str) -> Optional[Tuple[Any, float]]:
    """The active sibling under `parent` most similar to the new node by slug
    or name, when its ratio reaches SIBLING_SIMILARITY."""
    slug = path.rsplit("/", 1)[-1]
    best = None
    for sib in conn.execute("SELECT * FROM memory_nodes WHERE parent_path = ? AND is_active = 1", (parent,)):
        ratio = max(difflib.SequenceMatcher(None, slug, sib["path"].rsplit("/", 1)[-1]).ratio(),
                    difflib.SequenceMatcher(None, name.lower(), (sib["name"] or "").lower()).ratio())
        if ratio >= SIBLING_SIMILARITY and (best is None or ratio > best[1]):
            best = (sib, ratio)
    return best


def add_node(path: str, description: Optional[str] = None, name: Optional[str] = None,
             allow_similar: bool = False) -> Dict[str, Any]:
    """Add a context node. The parent must exist (the scope root is created
    implicitly). name defaults to the last segment with '-' -> ' '. Refused:
    an existing path, and an active sibling whose slug or name reaches
    SIBLING_SIMILARITY unless allow_similar. Builds keywords and embedding."""
    segments, error = parse_path(path)
    if error:
        return {"success": False, "error": error}
    path = "/".join(segments)
    name = (name or "").strip() or _default_name(path)
    description = (description or "").strip() or None
    parent = _parent_of(path)
    try:
        conn = _open_store(segments[0], create=True)   # the node's store: its scope's (SIMP-D1-180)
    except FileNotFoundError as e:
        return {"success": False, "error": f"cannot add {path}: {e}"}
    try:
        existing = _get_node(conn, path, active_only=False)
        if existing is not None:
            if existing["is_active"]:
                return {"success": False, "error": f"node {path} already exists"}
            return {"success": False, "error": f"node {path} already exists, deactivated (merged); "
                                               f"choose another path"}
        if parent is not None:
            _ensure_root(conn, segments[0])
            if _get_node(conn, parent) is None:
                conn.rollback()
                return {"success": False, "error": f"parent node {parent} does not exist: add it first"}
            similar = _similar_sibling(conn, parent, path, name)
            if similar and not allow_similar:
                sib, ratio = similar
                conn.rollback()
                return {"success": False,
                        "error": (f"cannot add {path} (\"{name}\"): too similar to existing sibling "
                                  f"{sib['path']} (\"{sib['name']}\", similarity {ratio:.2f}); "
                                  f"pass --allow-similar to add it anyway"),
                        "similar": sib["path"]}
        conn.execute("INSERT INTO memory_nodes (path, scope, parent_path, name, description) VALUES (?, ?, ?, ?, ?)",
                     (path, segments[0], parent, name, description))
        node_id = _get_node(conn, path)["id"]
        rebuild_keywords(node_id, conn=conn)
        conn.commit()
        model = _refresh_embedding(conn, node_id)
        conn.commit()
        node = _node_dict(_get_node(conn, path))
        count = _keyword_count(conn, node_id)
        return {"success": True, "node": node, "keywords": count, "embedding": model,
                "message": f"node {path} added (\"{name}\", {count} keywords, embedding {model})"}
    finally:
        conn.close()


def _subtree(conn, path: str, active_only: bool = False) -> list:
    """The node at `path` and every node below it."""
    sql = "SELECT * FROM memory_nodes WHERE (path = ? OR substr(path, 1, ?) = ?)"
    if active_only:
        sql += " AND is_active = 1"
    return conn.execute(sql + " ORDER BY path", (path, len(path) + 1, path + "/")).fetchall()


def _inside(path: str, ancestor: str) -> bool:
    return path == ancestor or path.startswith(ancestor + "/")


def _repath(conn, old: str, new: str, new_parent: str) -> int:
    """Rewrite the paths of `old`'s whole subtree to start with `new`, the
    node's parent_path to new_parent. Returns the number of nodes re-pathed."""
    rows = _subtree(conn, old)
    for r in rows:
        moved = new + r["path"][len(old):]
        parent = new_parent if r["path"] == old else new + r["parent_path"][len(old):]
        conn.execute("UPDATE memory_nodes SET path = ?, parent_path = ?, updated_at = CURRENT_TIMESTAMP "
                     "WHERE id = ?", (moved, parent, r["id"]))
    return len(rows)


def _check_room(conn, src: str, new_parent: str) -> Optional[str]:
    """Error when `src`'s subtree cannot sit under new_parent: the new path is
    taken, or its deepest descendant would pass MAX_DEPTH."""
    new = f"{new_parent}/{src.rsplit('/', 1)[-1]}"
    if _subtree(conn, new):
        return f"{new} already exists"
    rows = _subtree(conn, src)
    deepest = max(rows, key=lambda r: _depth(r["path"]))
    depth = _depth(new_parent) + 1 + _depth(deepest["path"]) - _depth(src)
    if depth > MAX_DEPTH:
        return (f"{deepest['path']} would be {depth} levels below its root (at most {MAX_DEPTH})")
    return None


def move_node(path: str, new_parent_path: str) -> Dict[str, Any]:
    """Re-parent a node and rewrite the paths of its whole subtree. Refused
    across scopes (R8), into its own subtree, or beyond MAX_DEPTH for its
    deepest descendant. Links follow by node id."""
    for p in (path, new_parent_path):
        _, error = parse_path(p)
        if error:
            return {"success": False, "error": error}
    path, new_parent_path = path.strip().strip("/"), new_parent_path.strip().strip("/")
    conn = _open_store(_scope_of(path))
    if conn is None:
        return {"success": False, "error": f"no active node '{path}'"}
    try:
        node = _get_node(conn, path)
        if node is None:
            return {"success": False, "error": f"no active node '{path}'"}
        if node["parent_path"] is None:
            return {"success": False, "error": f"{path} is a scope root and cannot be moved"}
        # Another scope's node lives in another store (the scope rule refuses it below).
        parent = _get_node(conn, new_parent_path) if _scope_of(new_parent_path) == node["scope"] \
            else _node_at(new_parent_path)
        if parent is None:
            return {"success": False, "error": f"no active node '{new_parent_path}'"}
        if parent["scope"] != node["scope"]:
            return {"success": False, "error": (f"refused: {path} is in scope {node['scope']}, {new_parent_path} "
                                                f"in scope {parent['scope']}; nodes move within one scope")}
        if _inside(new_parent_path, path):
            return {"success": False, "error": f"refused: {new_parent_path} is inside {path}'s own subtree"}
        if node["parent_path"] == new_parent_path:
            return {"success": False, "error": f"{path} is already under {new_parent_path}"}
        error = _check_room(conn, path, new_parent_path)
        if error:
            return {"success": False, "error": f"refused: {error}"}
        new = f"{new_parent_path}/{path.rsplit('/', 1)[-1]}"
        count = _repath(conn, path, new, new_parent_path)
        conn.commit()
        return {"success": True, "old": path, "new": new, "repathed": count,
                "message": f"node {path} moved to {new} ({count} node(s) re-pathed)"}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def merge_node(src_path: str, dst_path: str) -> Dict[str, Any]:
    """Fold src into dst, same scope only (R8): src's links move to dst
    (those dst already has stay on src), its 'miss'/'manual' keywords too,
    its active children are re-parented under dst (depth-checked), src is
    deactivated (R11: nothing is deleted) and dst's keywords rebuilt.
    Refused when dst is inside src's subtree."""
    for p in (src_path, dst_path):
        _, error = parse_path(p)
        if error:
            return {"success": False, "error": error}
    src_path, dst_path = src_path.strip().strip("/"), dst_path.strip().strip("/")
    conn = _open_store(_scope_of(src_path))
    if conn is None:
        return {"success": False, "error": f"no active node '{src_path}'"}
    try:
        src = _get_node(conn, src_path)
        # Another scope's node lives in another store (the scope rule refuses it below).
        dst = _get_node(conn, dst_path) if _scope_of(dst_path) == _scope_of(src_path) else _node_at(dst_path)
        for p, row in ((src_path, src), (dst_path, dst)):
            if row is None:
                return {"success": False, "error": f"no active node '{p}'"}
        if src["scope"] != dst["scope"]:
            return {"success": False, "error": (f"refused: {src_path} is in scope {src['scope']}, {dst_path} "
                                                f"in scope {dst['scope']}; nodes merge within one scope")}
        if _inside(dst_path, src_path):
            return {"success": False, "error": f"refused: {dst_path} is inside {src_path}'s own subtree"}
        children = conn.execute("SELECT * FROM memory_nodes WHERE parent_path = ? AND is_active = 1 ORDER BY path",
                                (src_path,)).fetchall()
        for child in children:
            error = _check_room(conn, child["path"], dst_path)
            if error:
                return {"success": False, "error": f"refused: child {child['path']}: {error}"}

        have = {r[0] for r in conn.execute("SELECT entry_id FROM memory_node_links WHERE node_id = ?", (dst["id"],))}
        moving = [r[0] for r in conn.execute("SELECT entry_id FROM memory_node_links WHERE node_id = ?", (src["id"],))
                  if r[0] not in have]
        for entry_id in moving:
            conn.execute("UPDATE memory_node_links SET node_id = ? WHERE node_id = ? AND entry_id = ?",
                         (dst["id"], src["id"], entry_id))
        for kw in conn.execute("SELECT * FROM node_keywords WHERE node_id = ? AND source IN ('miss', 'manual')",
                               (src["id"],)).fetchall():
            twin = conn.execute("SELECT weight FROM node_keywords WHERE node_id = ? AND term = ? AND source = ?",
                                (dst["id"], kw["term"], kw["source"])).fetchone()
            if twin is None:
                conn.execute("UPDATE node_keywords SET node_id = ? WHERE node_id = ? AND term = ? AND source = ?",
                             (dst["id"], src["id"], kw["term"], kw["source"]))
            elif kw["weight"] > twin["weight"]:
                conn.execute("UPDATE node_keywords SET weight = ? WHERE node_id = ? AND term = ? AND source = ?",
                             (kw["weight"], dst["id"], kw["term"], kw["source"]))
        for child in children:
            _repath(conn, child["path"], f"{dst_path}/{child['path'].rsplit('/', 1)[-1]}", dst_path)
        conn.execute("UPDATE memory_nodes SET is_active = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                     (src["id"],))
        rebuild_keywords(dst["id"], conn=conn)
        rebuild_keywords(src["id"], conn=conn)
        conn.commit()
        return {"success": True, "src": src_path, "dst": dst_path, "links": len(moving),
                "children": len(children),
                "message": (f"node {src_path} merged into {dst_path} ({len(moving)} link(s), {len(children)} "
                            f"child node(s) moved; {src_path} deactivated)")}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# --- links ------------------------------------------------------------------

def check_link(entry_scope: str, path: str, conn=None) -> Optional[str]:
    """Error when a memory of `entry_scope` cannot link under `path`: the path
    is invalid, no active node has it, or the scope rule (R8) refuses. None
    when it can. memory_write checks every --path with it before the write."""
    _, error = parse_path(path)
    if error:
        return error
    path = path.strip().strip("/")
    own = conn is None
    if own:
        conn = _open_store(_scope_of(path))
        if conn is None:
            return f"no active node '{path}'"
    try:
        node = _get_node(conn, path)
        if node is None:
            return f"no active node '{path}'"
        entry_scope = entry_scope or memory_db.BRAIN_SCOPE
        if entry_scope != node["scope"]:
            return (f"refused: the memory's scope is {entry_scope}, {path} is in scope {node['scope']}; "
                    f"a memory links under its own scope's nodes only")
        return None
    finally:
        if own:
            conn.close()


def link(entry_id, path: str, source: str = "manual") -> Dict[str, Any]:
    """Hang memory `entry_id` under the node at `path`. The entry must exist
    and be active; scope rule (R8): the entry's scope equals the node's
    (SIMP-D1-180). A duplicate link is a no-op success with
    existing=True. Rebuilds the node's member keywords. `entry_id` is a text
    id or an id from before v7 (memory_db.resolve_id); entry_id in the
    result is the stored text id."""
    if source not in LINK_SOURCES:
        return {"success": False, "error": f"invalid link source '{source}': one of {', '.join(LINK_SOURCES)}"}
    given = entry_id
    entry_id, entry = _entry_row(given)
    if entry is None:
        return {"success": False, "error": f"memory entry {given} not found"}
    if not entry["is_active"]:
        return {"success": False, "error": f"memory entry {entry_id} is inactive (retired or superseded)"}
    # The memory's store holds its scope's nodes: a node of another scope is
    # checked in its own store, where check_link refuses it (R8).
    conn = memory_db.get_connection(entry["scope"] or memory_db.BRAIN_SCOPE)
    try:
        same = memory_db.layout() == memory_db.COMBINED or _scope_of(path) == (entry["scope"] or memory_db.BRAIN_SCOPE)
        error = check_link(entry["scope"], path, conn=conn if same else None)
        if error:
            return {"success": False, "error": error}
        path = path.strip().strip("/")
        node = _get_node(conn, path)
        cur = conn.execute("INSERT OR IGNORE INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, ?)",
                           (entry_id, node["id"], source))
        if cur.rowcount == 0:
            return {"success": True, "existing": True, "entry_id": entry_id, "path": path,
                    "message": f"memory {entry_id} already under {path}"}
        rebuild_keywords(node["id"], conn=conn)
        conn.commit()
        return {"success": True, "existing": False, "entry_id": entry_id, "path": path, "source": source,
                "message": f"memory {entry_id} linked under {path}"}
    finally:
        conn.close()


def link_many(pairs: List[Tuple[str, str]], source: str = "backfill") -> Dict[str, Any]:
    """Hang many (entry_id, path) pairs in one transaction (the backfill,
    SIMP-L3-032). Each id is resolved as link() resolves it (a draft file may
    hold ids from before v7). Each pair is checked as link() checks it; a refused pair is
    reported and does not block the others; a duplicate is counted as
    existing. Each node that gained a link has its keywords rebuilt once, after
    every insert (link() rebuilds per link, which re-reads the whole scope)."""
    if source not in LINK_SOURCES:
        return {"success": False, "error": f"invalid link source '{source}': one of {', '.join(LINK_SOURCES)}"}
    # One connection per store, opened when a pair first needs it (the
    # combined layout's one file for every pair); node ids are per store.
    conns: Dict[Path, Any] = {}

    def store_conn(path: str):
        segments, error = parse_path(path)
        if error:
            return None
        try:
            file = Path(memory_db.store_path(segments[0]))
        except ValueError:
            return None
        if file not in conns:
            conns[file] = _open_store(segments[0])
        return conns[file]

    try:
        added, existing, refusals = 0, 0, []
        nodes: Dict[Tuple[int, int], str] = {}
        touched: Dict[int, set] = {}
        for given, path in pairs:
            conn = store_conn(path)
            entry_id, entry = _entry_row(given, conn)
            if entry is None:
                error = f"memory entry {entry_id} not found"
            elif not entry["is_active"]:
                error = f"memory entry {entry_id} is inactive (retired or superseded)"
            elif conn is None:
                error = check_link(entry["scope"], path)
            else:
                error = check_link(entry["scope"], path, conn=conn)
            if error:
                refusals.append({"entry_id": entry_id, "path": path, "error": error})
                continue
            node = _get_node(conn, path.strip().strip("/"))
            nodes[(id(conn), node["id"])] = node["path"]
            cur = conn.execute("INSERT OR IGNORE INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, ?)",
                               (entry_id, node["id"], source))
            if cur.rowcount == 0:
                existing += 1
            else:
                added += 1
                touched.setdefault(id(conn), set()).add(node["id"])
        for conn in conns.values():
            if conn is None:
                continue
            for node_id in sorted(touched.get(id(conn), ())):
                rebuild_keywords(node_id, conn=conn)
            conn.commit()
        return {"success": True, "added": added, "existing": existing, "refused": len(refusals),
                "refusals": refusals, "nodes": sorted(nodes.values()),
                "rebuilt": sorted(nodes[(c, n)] for c, ids in touched.items() for n in ids)}
    except Exception:
        for conn in conns.values():
            if conn is not None:
                conn.rollback()
        raise
    finally:
        for conn in conns.values():
            if conn is not None:
                conn.close()


def unlink(entry_id, path: str) -> Dict[str, Any]:
    """Take memory `entry_id` (resolved as link() resolves it) out from
    under the node at `path`. Unlinking the
    last link is allowed: an unfiled memory still reaches recall through the
    flat channel. Rebuilds the node's member keywords."""
    _, error = parse_path(path)
    if error:
        return {"success": False, "error": error}
    path = path.strip().strip("/")
    conn = _open_store(_scope_of(path))
    if conn is None:
        return {"success": False, "error": f"no active node '{path}'"}
    try:
        node = _get_node(conn, path)
        if node is None:
            return {"success": False, "error": f"no active node '{path}'"}
        given, entry_id = entry_id, memory_db._resolve_on(conn, entry_id) or entry_id
        if memory_db._old_number(given) is not None and not memory_db.from_this_computer(entry_id):
            loc = memory_db.locate_entry(given)      # this computer's row first (ruling memory #703)
            entry_id = loc["id"] if loc is not None else entry_id
        cur = conn.execute("DELETE FROM memory_node_links WHERE entry_id = ? AND node_id = ?", (entry_id, node["id"]))
        if cur.rowcount == 0:
            conn.rollback()
            return {"success": False, "error": f"memory {entry_id} is not linked under {path}"}
        rebuild_keywords(node["id"], conn=conn)
        conn.commit()
        return {"success": True, "entry_id": entry_id, "path": path,
                "message": f"memory {entry_id} unlinked from {path}"}
    finally:
        conn.close()


def links_of(entry_id) -> List[str]:
    """Paths of the active nodes memory `entry_id` (resolved as link()
    resolves it) hangs under, read in the store that holds it."""
    loc = memory_db.locate_entry(entry_id)
    if loc is None:
        return []
    conn = memory_db.get_connection(loc["scope"] or memory_db.BRAIN_SCOPE)
    try:
        entry_id = loc["id"]
        return [r[0] for r in conn.execute(
            "SELECT n.path FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
            "WHERE l.entry_id = ? AND n.is_active = 1 ORDER BY n.path", (entry_id,))]
    finally:
        conn.close()


# --- reading ----------------------------------------------------------------

def _members(conn, node_id: int) -> list:
    return [dict(r) for r in conn.execute(
        "SELECT e.id, e.type, e.importance, e.content FROM memory_node_links l "
        "JOIN memory_entries e ON e.id = l.entry_id WHERE l.node_id = ? AND e.is_active = 1 ORDER BY e.rowid",
        (node_id,))]


def _build(conn, row, members: bool) -> Dict[str, Any]:
    node = _node_dict(row)
    linked = _members(conn, row["id"])
    node["depth"] = _depth(row["path"])
    node["memories"] = len(linked)
    node["keywords"] = _node_keywords(conn, row["id"])
    if members:
        node["members"] = linked
    node["children"] = [_build(conn, child, members) for child in conn.execute(
        "SELECT * FROM memory_nodes WHERE parent_path = ? AND is_active = 1 ORDER BY path", (row["path"],))]
    return node


def _count(nodes: list) -> Tuple[int, int]:
    n, m = 0, 0
    for node in nodes:
        cn, cm = _count(node["children"])
        n, m = n + 1 + cn, m + node["memories"] + cm
    return n, m


def get_tree(path: Optional[str] = None, members: bool = False) -> Dict[str, Any]:
    """Active nodes with their children, active-memory link counts and
    keywords (members=True adds the linked memories). path=None shows the
    current scope's root and the 'you' root; a scope with no root yet shows
    nothing."""
    if path is None:
        current = memory_db.resolve_scope(None) or memory_db.BRAIN_SCOPE
        tops = [current] + ([] if current == memory_db.YOU_SCOPE else [memory_db.YOU_SCOPE])
    else:
        segments, error = parse_path(path)
        if error:
            return {"success": False, "error": error}
        tops = ["/".join(segments)]
    roots = []
    for top in tops:
        conn = _open_store(_scope_of(top))     # each top in its own scope's store
        try:
            row = _get_node(conn, top) if conn is not None else None
            if row is None:
                if "/" in top:
                    return {"success": False, "error": f"no active node '{top}'"}
                continue
            roots.append(_build(conn, row, members))
        finally:
            if conn is not None:
                conn.close()
    nodes, links = _count(roots)
    return {"success": True, "roots": roots, "nodes": nodes, "links": links}


def tree_status(db_path=None) -> Dict[str, Any]:
    """Whether this machine's tree is built (SIMP-L3-044 item 1), read-only:
    every file is opened with mode=ro, never created, migrated or given tables.
    db_path: one memory file, or a list of them (the split layout's stores,
    SIMP-D1-180: their counts added up); None the files memory_db points at
    (the combined file, else every existing store). Keys:
      exists  memory.db is there
      tables  the v6 tree tables are there
      active  active memories
      nodes   active nodes other than the scope roots
      placed  active memories linked to at least one active node, the scope
              roots and each scope's `unsorted` node included: placed is
              not "sorted"; nodes, unlike placed, leaves the roots out
      unsorted  active memories linked under a scope's `unsorted` node
      unplaced_scopes  {scope: count} of the active memories not placed
      built   False only when the tree needs building: at least one active
              memory and no node other than the scope roots (missing tree
              tables count as no node). Zero active memories, or no
              memory.db at all, is built=True: a fresh clone grows its tree
              through memory_write --path.
    With several files, exists and tables hold when they hold in every
    existing file (exists: at least one). {"success": False, "error": ...}
    when a file cannot be read."""
    if db_path is None:
        db_path = Path(memory_db.DB_PATH) if memory_db.layout() == memory_db.COMBINED else store_files()
    if not isinstance(db_path, (list, tuple)):
        return _file_tree_status(Path(db_path))
    total = {"success": True, "exists": False, "tables": False,
             "active": 0, "nodes": 0, "placed": 0, "unsorted": 0, "unplaced_scopes": {}, "built": True}
    found = [_file_tree_status(Path(p)) for p in db_path if memory_db._store_exists(p)]
    for status in found:
        if not status["success"]:
            return status
        for key in ("active", "nodes", "placed", "unsorted"):
            total[key] += status[key]
        for scope, n in status["unplaced_scopes"].items():
            total["unplaced_scopes"][scope] = total["unplaced_scopes"].get(scope, 0) + n
    total["exists"] = bool(found)
    total["tables"] = bool(found) and all(s["tables"] for s in found)
    total["unplaced_scopes"] = dict(sorted(total["unplaced_scopes"].items()))
    total["built"] = total["active"] == 0 or total["nodes"] > 0
    return total


def _file_tree_status(db: Path) -> Dict[str, Any]:
    """tree_status of one memory file."""
    status = {"success": True, "exists": memory_db._store_exists(db), "tables": False,
              "active": 0, "nodes": 0, "placed": 0, "unsorted": 0, "unplaced_scopes": {}, "built": True}
    if not status["exists"]:
        return status
    try:
        con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if "memory_entries" in names:
                status["active"] = con.execute(
                    "SELECT COUNT(*) FROM memory_entries WHERE is_active = 1").fetchone()[0]
            status["tables"] = {"memory_nodes", "memory_node_links"} <= names
            if status["tables"]:
                status["nodes"] = con.execute(
                    "SELECT COUNT(*) FROM memory_nodes WHERE is_active = 1 AND parent_path IS NOT NULL"
                ).fetchone()[0]
                if "memory_entries" in names:
                    status["placed"] = con.execute(
                        "SELECT COUNT(DISTINCT l.entry_id) FROM memory_node_links l "
                        "JOIN memory_nodes n ON n.id = l.node_id JOIN memory_entries e ON e.id = l.entry_id "
                        "WHERE n.is_active = 1 AND e.is_active = 1").fetchone()[0]
                    status["unsorted"] = con.execute(
                        "SELECT COUNT(DISTINCT l.entry_id) FROM memory_node_links l "
                        "JOIN memory_nodes n ON n.id = l.node_id JOIN memory_entries e ON e.id = l.entry_id "
                        "WHERE n.is_active = 1 AND e.is_active = 1 AND n.path = n.scope || '/' || ?",
                        (UNSORTED,)).fetchone()[0]
                    has_scope = "scope" in {r[1] for r in con.execute("PRAGMA table_info(memory_entries)")}
                    scope_sql = "COALESCE(e.scope, 'global')" if has_scope else "'global'"
                    status["unplaced_scopes"] = dict(con.execute(
                        f"SELECT {scope_sql} AS s, COUNT(*) FROM memory_entries e WHERE e.is_active = 1 AND NOT EXISTS "
                        "(SELECT 1 FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
                        "WHERE l.entry_id = e.id AND n.is_active = 1) GROUP BY s ORDER BY s").fetchall())
        finally:
            con.close()
    except sqlite3.Error as e:
        return {"success": False, "error": str(e)}
    status["built"] = status["active"] == 0 or status["nodes"] > 0
    return status


def _linkable_scopes(scope: str) -> List[str]:
    """The node scopes a memory of `scope` may link under (R8): its own
    only (SIMP-D1-180)."""
    return [scope or memory_db.BRAIN_SCOPE]


def nearest_nodes(text: str, scope: str, limit: int = 3,
                  scopes: Optional[List[str]] = None) -> List[Tuple[str, float]]:
    """Active nodes a memory of `scope` may link under (_linkable_scopes, or
    the node scopes given in `scopes`) ranked against `text`: the cosine of
    the text's embedding and the node's when both exist, else the share of
    the text's terms_of found in the node's keywords. [(path, score)], best
    first, scores below SUGGEST_MIN_SCORE and every unsorted node left out;
    [] when those scopes have no nodes (the text is then never embedded)."""
    scopes = list(scopes) if scopes else _linkable_scopes(scope)
    rows, node_terms = [], {}     # node ids are per store: keyed (file, id)
    for file, in_file in _scopes_by_file(scopes):
        conn = _open_store(in_file[0])
        if conn is None:
            continue
        try:
            rows += [(file, r) for r in conn.execute(
                "SELECT id, path, embedding FROM memory_nodes WHERE is_active = 1 "
                f"AND scope IN ({','.join('?' * len(in_file))})", in_file).fetchall()]
            for r in conn.execute("SELECT node_id, term FROM node_keywords"):
                node_terms.setdefault((file, r["node_id"]), set()).add(r["term"])
        finally:
            conn.close()
    if not rows:
        return []
    terms = set(terms_of(text))
    vector = None
    if any(r["embedding"] for _, r in rows):
        vector, _ = _embed(text)
    scored = []
    for file, r in rows:
        if is_unsorted(r["path"]):
            continue   # the backfill's holding node is never a filing suggestion (SIMP-L3-033)
        score = 0.0
        if vector is not None and r["embedding"]:
            node_vector = _embedding_module().bytes_to_embedding(r["embedding"])
            if len(node_vector) == len(vector):
                score = _cosine(vector, node_vector)
            elif terms:
                score = len(terms & node_terms.get((file, r["id"]), set())) / len(terms)
        elif terms:
            score = len(terms & node_terms.get((file, r["id"]), set())) / len(terms)
        if score >= SUGGEST_MIN_SCORE:
            scored.append((r["path"], round(score, 3)))
    scored.sort(key=lambda s: (-s[1], s[0]))
    return scored[:limit]


UNSORTED_DESCRIPTION = "Holds memories that no group fits yet."


def has_nodes(scope: str) -> bool:
    """True when the tree is built for a memory of `scope`: an active node
    below a scope root in any scope it may link under (_linkable_scopes)."""
    scopes = _linkable_scopes(scope)
    return any(memory_db.read_scopes(scopes, "SELECT 1 FROM memory_nodes WHERE is_active = 1 AND parent_path IS NOT "
                                     f"NULL AND scope IN ({','.join('?' * len(scopes))}) LIMIT 1", scopes))


TREE_STATE_NAME = "memory_tree_state.json"   # beside memory.db: the upkeep's own record (SIMP-D1-147)


def tree_state_path() -> Path:
    """The tree upkeep's state file, beside the memory files (memory_home():
    database/memory/ on the live database; inside a copy's folder under
    use_db(folder), beside a test's or a copy's memory.db otherwise):
    {"tree_maintain": {at, summary, error}  the last real upkeep run,
     "build": {draft, status, started_at, finished_at}  the first build}."""
    return memory_home() / TREE_STATE_NAME


def load_tree_state() -> Dict[str, Any]:
    """The state file's contents; {} when it is missing or unreadable."""
    try:
        data = json.loads(tree_state_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def build_in_progress() -> bool:
    """True while the first build is recorded as started and not complete
    (memory_tree_backfill.maintain): the nodes so far are not a tree yet."""
    build = load_tree_state().get("build")
    return isinstance(build, dict) and build.get("status") == "in_progress"


def tree_built() -> bool:
    """True when this machine's tree is built: an active node below a scope
    root in any scope (SIMP-D1-147), and no first build half done
    (build_in_progress: nothing is filed into a half-built tree)."""
    if build_in_progress():
        return False
    return any(memory_db.read_scopes(None, "SELECT 1 FROM memory_nodes WHERE is_active = 1 "
                                           "AND parent_path IS NOT NULL LIMIT 1"))


def file_auto(entry_id: str, content: str, scope: str,
              scopes: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
    """File a memory with no --path in the tree (SIMP-D1-147, R1/R3): under
    the best node below a scope root nearest_nodes() finds (SUGGEST_MIN_SCORE
    or more; a root is never a target), else
    under its own scope's '<scope>/unsorted' node, added when missing (with
    the scope's root: a project registered after the first build is filed
    too). Links use source 'write'. {"path", "score"}; score is None for
    unsorted. None, nothing linked: the tree is not built on this machine
    (tree_built: no node yet, or the first build is half done; the first
    build is the weekly job's), the memory's scope is
    not a registered scope (no node can take it; quietly), or a link failed
    (a WARN on stderr). `scopes` narrows the node scopes searched (the weekly
    upkeep passes the memory's own); None = _linkable_scopes, the memory's
    own scope (SIMP-D1-180). Never raises."""
    scope = scope or memory_db.BRAIN_SCOPE
    try:
        if not tree_built() or scope not in known_scopes():
            return None
        linkable = list(scopes) if scopes else _linkable_scopes(scope)
        # A scope root is no filing target: recall reads a root-linked memory
        # as unplaced. One more than the roots that can rank keeps a non-root.
        ranked = nearest_nodes(content, scope, limit=len(linkable) + 1, scopes=linkable)
        hit = [(p, s) for p, s in ranked if _depth(p) > 0][:1]
        if hit:
            path, score = hit[0]
        else:
            path, score = f"{scope}/{UNSORTED}", None
            if _node_at(path) is None:
                added = add_node(path, description=UNSORTED_DESCRIPTION, allow_similar=True)
                if not added.get("success"):
                    print(f"WARN auto-filing {entry_id}: adding {path} failed: {added.get('error')}",
                          file=sys.stderr)
                    return None
        res = link(entry_id, path, source="write")
        if not res.get("success"):
            print(f"WARN auto-filing {entry_id} under {path} failed: {res.get('error')}", file=sys.stderr)
            return None
        return {"path": res["path"], "score": score}
    except Exception as e:
        print(f"WARN auto-filing {entry_id} failed: {e}", file=sys.stderr)
        return None


# --- the situation (SIMP-L3-033) --------------------------------------------
#
# Recall walks the tree with the keywords of the situation, not the prompt
# alone: on 2026-10-15 memory #163 (the baffles are fabricated) was not shown
# for a prompt that shared no word with it while the turns around it were
# about the baffles.

TICKET_ID = re.compile(r"^[A-Z][A-Z0-9]*-[A-Z0-9]+-\d+$")
_WORD_TOKEN = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
W_PROMPT = 1.0                 # situation weight of the prompt's terms
W_TURNS = (0.6, 0.4, 0.25)     # ...of the 1st, 2nd, 3rd most recent turn before it
W_TICKET = 0.5                 # ...of the title and subject of each ticket in play
SESSION_TICKETS = 5            # tickets touched this session taken as in play (live only)
TERMS_PER_SOURCE = 8           # a turn or a ticket gives only its most specific terms (R22); the prompt gives all
PROMPT_MATCH_CHARS = 200       # a turn this alike to the prompt is the prompt itself


def ticket_ids_in(text: str) -> List[str]:
    """The ticket ids among the word tokens of `text`, in order, each once."""
    out = []
    for token in _WORD_TOKEN.findall(text or ""):
        if TICKET_ID.match(token) and token not in out:
            out.append(token)
    return out


def _name_pattern(scope: str):
    """A scope name as a whole word in any letter case; each '_' or '-' in it
    also matches a space ('simplex mind', 'app test2')."""
    parts = [re.escape(p) for p in re.split(r"[_-]", scope) if p]
    return re.compile(r"(?<![A-Za-z0-9_])" + r"[ _-]".join(parts) + r"(?![A-Za-z0-9_])", re.IGNORECASE)


NAME_MIN_CHARS = 4   # a shorter scope name ('r1') is ordinary text ("ruling R1"): named only by ticket id


def _nameable(scope: str) -> bool:
    """True when `scope` can be named by its name: NAME_MIN_CHARS or more
    letters and digits (review fix 3, SIMP-D1-180)."""
    return sum(ch.isalnum() for ch in scope) >= NAME_MIN_CHARS


def named_scopes(texts) -> Tuple[str, ...]:
    """The scopes the user names in `texts` (the prompt and the last turns,
    SIMP-D1-180, user ruling 2026-10-31), by name: every scope with an active
    root node (_root_scopes) and a name of NAME_MIN_CHARS letters and digits
    or more (_nameable) whose name appears as a whole word (_name_pattern),
    and the project of every ticket id in the texts (ticket_ids_in, through
    project_resolver.infer_project_from_prefix; an unregistered prefix gives
    nothing). 'you' is never named. The current scope may be among them; it
    changes nothing. Read-only; () on any failure."""
    text = " ".join(t for t in (texts or ()) if isinstance(t, str))
    if not text.strip():
        return ()
    try:
        found = {s for s in _root_scopes() if s != memory_db.YOU_SCOPE and _nameable(s)
                 and _name_pattern(s).search(text)}
        try:
            from .. import project_resolver
        except ImportError:
            import project_resolver
        for tid in ticket_ids_in(text):
            name = project_resolver.infer_project_from_prefix(tid)
            if name and name != memory_db.YOU_SCOPE:
                found.add(name)
        return tuple(sorted(found))
    except Exception:
        return ()


def _conversation_modules():
    """(conversation_ingest, conversation_db) by the import route recall_miss
    uses: the bare modules from the conversation folder."""
    conv_dir = str(Path(__file__).resolve().parents[1] / "conversation")
    if conv_dir not in sys.path:
        sys.path.insert(0, conv_dir)
    import conversation_db
    import conversation_ingest
    return conversation_ingest, conversation_db


def _turn(role: str, text: str, timestamp) -> Optional[Dict[str, str]]:
    """A turn, or None: empty text, a harness row (conversation_db.is_harness_row)
    and a task notification (hook_state.is_task_notification) are not turns."""
    if not text or not text.strip():
        return None
    if role == "user":
        _, cdb = _conversation_modules()
        if cdb.is_harness_row(text) or hook_state.is_task_notification(text):
            return None
    return {"role": role, "text": text, "timestamp": str(timestamp or "")}


def record_turn(rec) -> Optional[Dict[str, str]]:
    """The turn a transcript record is, or None. A turn is one user prompt
    text or the joined text blocks of one assistant record, the same rows
    conversation_ingest stores as kind 'text' (queued prompts included): tool
    calls and tool results carry no text block, subagent records are skipped."""
    if not isinstance(rec, dict) or rec.get("isSidechain"):
        return None
    ingest, _ = _conversation_modules()
    kind = rec.get("type")
    if kind == "attachment":
        return _turn("user", ingest._queued_human_prompt(rec), rec.get("timestamp"))
    if kind not in ("user", "assistant"):
        return None
    message = rec.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return _turn(kind, ingest.extract_text(content), rec.get("timestamp"))


def _utc(value):
    """A transcript/history ISO time ('...Z') or a hooks.db time
    ('YYYY-MM-DD HH:MM:SS', UTC) as an aware datetime; None when unreadable."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00").replace(" ", "T", 1))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _same_text(a: str, b: str) -> bool:
    a, b = " ".join((a or "").split()), " ".join((b or "").split())
    n = min(PROMPT_MATCH_CHARS, len(a), len(b))
    return n > 0 and a[:n] == b[:n]


def _last_turns(turns: List[Dict[str, str]], prompt: str, limit: int) -> List[str]:
    """The texts of the newest `limit` turns (`turns` newest first), the
    prompt's own record left out when it is already among them."""
    if turns and turns[0]["role"] == "user" and _same_text(turns[0]["text"], prompt):
        turns = turns[1:]
    return [t["text"] for t in turns[:limit]]


def _turn_limit(limit: Optional[int], cfg) -> int:
    """`limit`, or one turn per weight of the config's w_turns when None."""
    return len(resolve_config(cfg).w_turns) if limit is None else limit


def live_turns(transcript_path, prompt: str = "", limit: Optional[int] = None, cfg=None) -> List[str]:
    """The texts of the last `limit` turns before the prompt, newest first,
    read from the tail of the session transcript (hook_state.transcript_tail_records);
    limit None = len(cfg.w_turns)."""
    limit = _turn_limit(limit, cfg)
    turns = []
    for rec in hook_state.transcript_tail_records(transcript_path):
        turn = record_turn(rec)
        if turn is not None:
            turns.append(turn)
            if len(turns) > limit:
                break
    return _last_turns(turns, prompt, limit)


TRANSCRIPT_CACHE_FILES = 4    # transcripts the replay keeps parsed at once
_TRANSCRIPT_CACHE: Dict[Tuple[str, int, float], List[Dict[str, str]]] = {}


def _transcript_turns(path: Path) -> List[Dict[str, str]]:
    """Every turn of a transcript file in file order; cached per file state
    (the replay reads one session's transcript for many rows)."""
    stat = path.stat()
    key = (str(path), stat.st_size, stat.st_mtime)
    if key not in _TRANSCRIPT_CACHE:
        turns = []
        with open(path, "rb") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                turn = record_turn(rec)
                if turn is not None:
                    turns.append(turn)
        if len(_TRANSCRIPT_CACHE) >= TRANSCRIPT_CACHE_FILES:
            _TRANSCRIPT_CACHE.pop(next(iter(_TRANSCRIPT_CACHE)))
        _TRANSCRIPT_CACHE[key] = turns
    return _TRANSCRIPT_CACHE[key]


def _before(turns, before, prompt: str, limit: int) -> List[str]:
    """_last_turns over the turns stamped before `before`, newest first."""
    at = _utc(before)
    if at is None:
        return []
    kept = [t for t in turns if (_utc(t["timestamp"]) or at) < at][::-1]
    kept.sort(key=lambda t: _utc(t["timestamp"]), reverse=True)   # stable: equal times stay newest first
    return _last_turns(kept, prompt, limit)


def transcript_turns_before(transcript_path, before, prompt: str = "", limit: Optional[int] = None,
                            cfg=None) -> List[str]:
    """The texts of the last `limit` turns stamped before `before` in a
    transcript file, newest first; [] when the file is gone or unreadable;
    limit None = len(cfg.w_turns)."""
    limit = _turn_limit(limit, cfg)
    if not transcript_path:
        return []
    path = Path(str(transcript_path)).expanduser()
    try:
        turns = _transcript_turns(path)
    except OSError:
        return []
    return _before(turns, before, prompt, limit)


def history_turns_before(session_id: str, before, prompt: str = "", limit: Optional[int] = None,
                         cfg=None) -> List[str]:
    """The same turns from conversation_history.db: the session's stored text
    rows before `before`, opened read-only; [] when the DB or the session is
    missing; limit None = len(cfg.w_turns)."""
    limit = _turn_limit(limit, cfg)
    if not session_id:
        return []
    _, cdb = _conversation_modules()
    db = Path(cdb.DB_PATH)
    if not db.exists():
        return []
    con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        con.row_factory = sqlite3.Row
        rows = cdb.get_session_messages(con, session_id)
    finally:
        con.close()
    turns = []
    for r in rows:
        if (r.get("kind") or "text") != "text" or r.get("role") not in ("user", "assistant"):
            continue
        turn = _turn(r["role"], r.get("content"), r.get("timestamp"))
        if turn is not None:
            turns.append(turn)
    return _before(turns, before, prompt, limit)


def ticket_facts(ids: List[str]) -> List[Dict[str, Any]]:
    """{id, title, subject} of each ticket id, read-only from its own
    tickets.db (prefix -> project, else the routed DB); a missing DB or ticket
    is skipped and no DB is ever created."""
    try:
        from .. import project_resolver
    except ImportError:
        import project_resolver
    out, conns = [], {}
    try:
        for ticket_id in ids:
            try:
                project = project_resolver.infer_project_from_prefix(ticket_id)
                path = Path(project_resolver.get_ticket_db_path(project))
            except Exception:
                continue
            key = str(path)
            if key not in conns:
                conns[key] = None
                if path.is_file():
                    try:
                        conns[key] = connect_db(f"file:{path.as_posix()}?mode=ro", uri=True)
                    except sqlite3.Error:
                        pass
            con = conns[key]
            if con is None:
                continue
            try:
                have = {r[1] for r in con.execute("PRAGMA table_info(tickets)")}
                subject = "subject" if "subject" in have else "NULL"
                row = con.execute(f"SELECT id, title, {subject} FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
            except sqlite3.Error:
                continue
            if row is not None:
                out.append({"id": row[0], "title": row[1] or "", "subject": row[2] or ""})
    finally:
        for con in conns.values():
            if con is not None:
                con.close()
    return out


def situation(prompt: str, turns=(), tickets=(), specificity: Optional[Dict[str, float]] = None,
              cfg=None) -> List[List[Any]]:
    """The weighted terms of a situation, [[term, weight, source], ...],
    heaviest first: the prompt's at W_PROMPT ('prompt'), the turns' at
    W_TURNS ('turn1' newest), each ticket's title and subject at W_TICKET
    ('ticket:<id>'). Terms come from terms_of (the one normaliser, R9); a term
    in several sources keeps its highest weight, never a sum.
    R22: the prompt gives all its terms, each turn and each ticket only its
    TERMS_PER_SOURCE most specific ones, ranked by occurrences in the source x
    `specificity` (term -> idf over node keywords, term_specificity()), so a
    word the turn keeps returning to beats a rare word it mentions once; a
    term no node carries ranks last, ties go to the more frequent, then the
    earlier term. One long reply can no longer outweigh the prompt. The
    weights and the cap come from `cfg` (None = LIVE; terms_per_source None:
    no cap)."""
    cfg = resolve_config(cfg)
    best: Dict[str, Tuple[float, str]] = {}
    spec = specificity or {}

    def add(text, weight, source, cap=None):
        found = terms_of(text)
        counts = Counter(found)
        order = {t: i for i, t in reversed(list(enumerate(found)))}
        chosen = sorted(counts, key=lambda t: (-counts[t] * spec.get(t, 0.0), -counts[t], order[t]))
        for term in (chosen if cap is None else chosen[:cap]):
            if term not in best or weight > best[term][0]:
                best[term] = (weight, source)

    add(prompt, cfg.w_prompt, "prompt")
    for i, text in enumerate(list(turns)[:len(cfg.w_turns)]):
        add(text, cfg.w_turns[i], f"turn{i + 1}", cfg.terms_per_source)
    for t in tickets:
        add(f"{t.get('title') or ''} {(t.get('subject') or '').replace('-', ' ')}", cfg.w_ticket,
            f"ticket:{t['id']}", cfg.terms_per_source)
    return sorted(([term, weight, source] for term, (weight, source) in best.items()),
                  key=lambda r: (-r[1], r[0]))


def term_specificity(scope: Optional[str] = None, roots: Optional[List[Tuple[str, float]]] = None
                     ) -> Dict[str, float]:
    """{term: ln(1 + N / df)} over the active nodes of the walked scopes (the
    walk's idf, R6: every source counts); {} without a tree. Read-only."""
    roots = roots if roots is not None else walk_roots(scope)
    nodes, keywords, _ = _tree_rows(roots, links=False)
    df = Counter()
    for node_terms in keywords.values():
        df.update(node_terms)
    return {t: math.log(1 + len(nodes) / c) for t, c in df.items()}


def situation_from_terms(stored) -> Optional[List[List[Any]]]:
    """Weighted terms stored in a recall_log row, or None when the row holds
    the old plain-string list (or nothing usable)."""
    if not isinstance(stored, list) or not stored:
        return None
    out = []
    for item in stored:
        if not (isinstance(item, list) and len(item) == 3 and isinstance(item[0], str)
                and isinstance(item[1], (int, float))):
            return None
        out.append([item[0], float(item[1]), str(item[2])])
    return out


# --- the activation walk (SIMP-L3-033) ---------------------------------------
#
# Strength flows from the scope roots down the tree: a child keeps INHERIT of
# its parent's strength for free and earns the rest by its own match against
# the situation, relative to max(its best sibling's match, OWN_FULL) (R17), so
# a situation that matches nothing lights level 1 at INHERIT and no deeper.
# A node's own match saturates in [0, 1] (R23); a memory under a lit node is
# scored mainly by the strength of the path that reaches it, its own words
# against the situation only adjusting it (memory #226, replacing R24).
# TERM_MAX, SHOW_FLOOR and UNSORTED_GATE come from the recall comparison of 150
# real messages judged by Sonnet medium, Opus low and Opus high (SIMP-D1-172,
# memory #537): the battery's V3 at floor 0.55 was the only system that reached
# a needed memory more often than the old recall under every judge (needed-hit
# rate +0.27, +0.27, +0.15) at about 0.5 more off-topic memories per message.
# The old live setting (TERM_MAX 0.5, floors 0.9) is kept frozen as the
# battery's V4. Some node lights at full strength on nearly every prompt, so a
# memory there scores TEXT_BASE x imp before its words: at 0.55 that alone
# admitted it (path-only admission, SIMP-D1-172 F3), and one ordinary word the
# node carries ('clear', 'layer') lit it fully. Since SIMP-D1-173 (the
# battery's V6) a node's keyword match grows with the number of situation
# terms it carries up to NODE_MIN_TERMS, a memory carrying the situation's
# words wins back that lighting in step with text^RESTORE_POWER (so one
# specific word still reaches a memory that matches it; and a memory carrying
# only the lighting word wins it all back when the pool carries no other of
# the situation's words, since text counts only those: the known limit of
# ruling memory #554), and a memory's score
# falls in step with its own words below MIN_TEXT of the situation (a ramp to
# 0, no cutoff: memory #360, ruling memory #548), whatever its path. Replayed
# on the comparison's 150 messages against their judges' ratings: about 0.3-0.4
# fewer off-topic memories per message at about the same needed-hit rate, an
# in-sample point value (the values were chosen on that same sample), not yet
# confirmed on a fresh one (SIMP-D1-173).

ROOT_PROJECT = 1.0     # strength of the current scope's root
ROOT_YOU = 0.7         # ...of the 'you' root (rules about how the user works; SIMP-D1-180)
ROOT_OTHER = 0.6       # ...of every other scope's root (other projects; user ruling 2026-10-31, SIMP-D1-180)
NAME_BOOST = True      # a scope named in the prompt or the last turns counts as the current one (SIMP-D1-180)
INHERIT = 0.3          # share of the parent's strength a child keeps without matching
TRICKLE = 0.05         # children below this strength are not followed
OWN_FULL = 0.8         # an own match (0-1, R23) at or above this earns the full share
TERM_MAX = 1.0         # one matched term gives at most this much own match (R27); 1.0 = no cap: one strong term lights a node fully
W_MEANING = 0.5        # weight of the situation embedding's meaning match
COS_BASE = 0.60        # cosine at which meaning starts counting
TEXT_BASE = 0.7        # share of a memory's score its path gives; its own words adjust the rest (memory #226)
IMP_STEP = 0.05        # memory score per importance point above or below 6: a near-tie breaker
SHOW_FLOOR = 0.55      # a sorted memory is admitted at this score; > ROOT_PROJECT x INHERIT x 1.0 x imp(10) = 0.36,
                       # but < TEXT_BASE x imp(6) = 0.7: under a fully lit node, words past MIN_TEXT do not gate admission
UNSORTED_GATE = 0.55   # the unsorted tier opens when the best sorted score is below this: no sorted memory admitted
NODE_MIN_TERMS = 3     # a node's keyword match counts in full from this many matched situation terms; one term gives a third
MIN_TEXT = 0.1         # a memory's score x min(1, text / MIN_TEXT): falls to 0 as its own words' share of the situation does
RESTORE_POWER = 1.5    # a memory's strength regains text^this of the lighting NODE_MIN_TERMS took from its node
ARCHIVE_GATE = 0.5     # the archive tier opens below this (piece 4b; unused until then)
UNSORTED = "unsorted"  # last segment of each scope's level-1 holding node (memory #221)

OWN_MATCHES = ("capped", "sum")
TEXT_MODES = ("situation", "prompt")
UNSORTED_POOLS = ("whole", "subpool")


@dataclass(frozen=True)
class RecallConfig:
    """Every recall scoring choice in one value (SIMP-D1-098), so the same
    recall can run under several settings side by side in one process. Each
    default is today's module constant here or in memory_recall, and each
    switch defaults to today's formula; LIVE = RecallConfig().

    Switches:
    - own_match: 'capped' (a node's own match is _saturate of per-term parts,
      each at most term_max, with w_meaning x meaning) or 'sum' (round 1: the
      plain sum of weight x specificity x keyword weight plus w_meaning x
      meaning, uncapped);
    - text_mode: 'situation' (text_match over every situation term) or
      'prompt' (only the terms whose source is the prompt);
    - unsorted_pool: 'whole' (analyse() over the whole pool, the unsorted
      tier's rows taken, R25) or 'subpool' (round 1: analyse() over the
      unsorted and unfiled memories only);
    - admit_needs_prompt: when True a sorted memory is admitted only when its
      words include a prompt term or the prompt embedding's cosine against its
      own reaches min_cosine.
    terms_per_source None gives every term of a turn or ticket; max_per_node
    None lifts the per-node cap. node_min_terms 1 and min_text 0.0 are the
    walk before SIMP-D1-173: a node's keyword match is scaled by min(1,
    matched terms / node_min_terms), and a memory's score by min(1, text /
    min_text) (1 when min_text is 0); restore_power 0.0 (or node_min_terms
    1) gives a memory no lighting back: above 0, a memory's strength is its
    node's strength plus text^restore_power x what breadth took from it (the
    node's strength in a flow without breadth, minus its strength)."""
    # the situation
    w_prompt: float = W_PROMPT
    w_turns: Tuple[float, ...] = W_TURNS
    w_ticket: float = W_TICKET
    terms_per_source: Optional[int] = TERMS_PER_SOURCE
    # the walk
    root_project: float = ROOT_PROJECT
    root_you: float = ROOT_YOU
    root_other: float = ROOT_OTHER
    name_boost: bool = NAME_BOOST
    inherit: float = INHERIT
    trickle: float = TRICKLE
    own_full: float = OWN_FULL
    term_max: float = TERM_MAX
    w_meaning: float = W_MEANING
    cos_base: float = COS_BASE
    text_base: float = TEXT_BASE
    imp_step: float = IMP_STEP
    show_floor: float = SHOW_FLOOR
    unsorted_gate: float = UNSORTED_GATE
    node_min_terms: int = NODE_MIN_TERMS
    min_text: float = MIN_TEXT
    restore_power: float = RESTORE_POWER
    # the selection and the flat match (memory_recall)
    max_entries: int = _recall.MAX_ENTRIES
    max_chars: int = _recall.MAX_CHARS
    max_per_node: Optional[int] = _recall.MAX_PER_NODE
    min_bm25: float = _recall.MIN_BM25
    strong_bm25: float = _recall.STRONG_BM25
    min_hits: int = _recall.MIN_HITS
    min_coverage: float = _recall.MIN_COVERAGE
    strong_coverage: float = _recall.STRONG_COVERAGE
    min_embed_tokens: int = _recall.MIN_EMBED_TOKENS
    noise_df_share: float = _recall.NOISE_DF_SHARE
    noise_df_min_pool: int = _recall.NOISE_DF_MIN_POOL
    min_cosine: float = _recall.MIN_COSINE
    min_combined: float = _recall.MIN_COMBINED
    # formula switches
    own_match: str = "capped"
    text_mode: str = "situation"
    unsorted_pool: str = "whole"
    admit_needs_prompt: bool = False
    # The name of root_you before SIMP-D1-180: a setting that still says root_global sets root_you.
    root_global: InitVar[Optional[float]] = None

    def __post_init__(self, root_global):
        if root_global is not None:
            object.__setattr__(self, "root_you", root_global)
        for name, allowed in (("own_match", OWN_MATCHES), ("text_mode", TEXT_MODES),
                              ("unsorted_pool", UNSORTED_POOLS)):
            if getattr(self, name) not in allowed:
                raise ValueError(f"RecallConfig.{name} {getattr(self, name)!r}: one of {', '.join(allowed)}")
        if self.node_min_terms < 1:
            raise ValueError(f"RecallConfig.node_min_terms {self.node_min_terms!r}: 1 or more")
        if self.restore_power < 0:
            raise ValueError(f"RecallConfig.restore_power {self.restore_power!r}: 0 or more")


LIVE = RecallConfig()

# The numeric fields read back by resolve_config(): field name = constant name, lowercased.
_TREE_FIELDS = ("w_prompt", "w_turns", "w_ticket", "terms_per_source", "root_project", "root_you",
                "root_other", "name_boost",
                "inherit", "trickle", "own_full", "term_max", "w_meaning", "cos_base", "text_base",
                "imp_step", "show_floor", "unsorted_gate", "node_min_terms", "min_text", "restore_power")
_RECALL_FIELDS = ("max_entries", "max_chars", "max_per_node", "min_bm25", "strong_bm25", "min_hits",
                  "min_coverage", "strong_coverage", "min_embed_tokens", "noise_df_share",
                  "noise_df_min_pool", "min_cosine", "min_combined")


def resolve_config(cfg: Optional[RecallConfig] = None) -> RecallConfig:
    """`cfg`, or LIVE when None. The default path reads the module constants
    again, so a constant patched since import (a test's monkeypatch of
    SHOW_FLOOR, or of memory_recall's MAX_ENTRIES) still takes effect."""
    if cfg is not None:
        return cfg
    changed = {}
    for module, names in ((sys.modules[__name__], _TREE_FIELDS), (_recall, _RECALL_FIELDS)):
        for name in names:
            value = getattr(module, name.upper())
            if value != getattr(LIVE, name):
                changed[name] = value
    return replace(LIVE, **changed) if changed else LIVE


def prompt_terms(terms) -> set:
    """The situation terms whose source is the prompt; a plain string term
    counts as the prompt's (walk weighs it at w_prompt)."""
    return {item if isinstance(item, str) else item[0] for item in terms or []
            if isinstance(item, str) or (len(item) > 2 and item[2] == "prompt")}


def is_unsorted(path: str) -> bool:
    """True for a scope's level-1 unsorted node ('<scope>/unsorted')."""
    return _depth(path) == 1 and path.rsplit("/", 1)[-1] == UNSORTED


def _root_scopes() -> List[str]:
    """The scopes with an active root node, by name, over every store; []
    without a memory file or the tree tables. Read-only; a store that cannot
    be read is skipped in the split layout (the recall hook fails open)."""
    found = set()
    for path in store_files():
        try:
            con = _read_only(path)
            try:
                if con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_nodes'"
                               ).fetchone() is None:
                    continue
                found.update(r[0] for r in con.execute(
                    "SELECT path FROM memory_nodes WHERE is_active = 1 AND parent_path IS NULL"))
            finally:
                con.close()
        except sqlite3.Error:
            if memory_db.layout() == memory_db.COMBINED:
                raise
    return sorted(found)


def walk_roots(scope: Optional[str], cfg=None, named=()) -> List[Tuple[str, float]]:
    """(root path, strength), SIMP-D1-180: the current scope's root at
    root_project; with cfg.name_boost each scope in `named` (named_scopes)
    at root_project too, in the order given; the 'you' root at root_you;
    then every other scope with an active root node at root_other, by name.
    The current scope is `scope`; None, 'auto' and '*' give 'simplex_mind'
    (the session scope with no project), and 'global' (the name before
    migration 8) reads as it."""
    cfg = resolve_config(cfg)
    if not scope or scope in ('*', 'auto', 'global'):
        scope = memory_db.BRAIN_SCOPE
    roots = [(scope, cfg.root_project)]
    if cfg.name_boost:
        roots += [(s, cfg.root_project) for s in dict.fromkeys(named)
                  if s not in (scope, memory_db.YOU_SCOPE)]
    if scope != memory_db.YOU_SCOPE:
        roots.append((memory_db.YOU_SCOPE, cfg.root_you))
    taken = {r for r, _ in roots}
    return roots + [(s, cfg.root_other) for s in _root_scopes() if s not in taken]


def importance_factor(importance, cfg=None) -> float:
    return 1 + resolve_config(cfg).imp_step * ((importance or 0) - 6)


def meaning(vector, blob, cfg=None) -> float:
    """max(0, (cos - COS_BASE) / (1 - COS_BASE)) of the situation embedding
    against a node's stored one; 0 when either is missing or the sizes differ."""
    cos_base = resolve_config(cfg).cos_base
    if vector is None or not blob:
        return 0.0
    try:
        node_vector = _embedding_module().bytes_to_embedding(blob)
    except Exception:
        return 0.0
    if len(node_vector) != len(vector):
        return 0.0
    return max(0.0, (_cosine(vector, node_vector) - cos_base) / (1 - cos_base))


def path_label(path: Optional[str], names: Dict[str, str]) -> str:
    """'cad > internal baffles': the node names from the scope root down;
    'unfiled' for no path."""
    if not path:
        return "unfiled"
    segments = path.split("/")
    out = []
    for i in range(1, len(segments) + 1):
        prefix = "/".join(segments[:i])
        out.append(names.get(prefix) or (segments[0] if i == 1 else _default_name(prefix)))
    return " > ".join(out)


def _read_only(path=None):
    """A read-only connection to one memory file (default memory_db.DB_PATH):
    never creates, migrates or switches it to WAL."""
    path = Path(memory_db.DB_PATH if path is None else path)
    return connect_db(f"file:{path.as_posix()}?mode=ro", uri=True)


def _tree_rows(roots: List[Tuple[str, float]], links: bool = True):
    """(nodes, keywords, links) of the walked scopes' active nodes, read-only:
    nodes {path: row}, keywords {path: {term: MAX(weight)}} over every source
    (R6), links [(entry_id, path)] by path ([] when links=False). Each scope
    is read in its own store (SIMP-D1-180: node ids are per file, so keywords
    key on the path); a store that does not exist, has no tree tables or (in
    the split layout) cannot be read gives nothing."""
    scopes = sorted({root.split("/")[0] for root, _ in roots})
    nodes: Dict[str, Dict[str, Any]] = {}
    keywords: Dict[str, Dict[str, float]] = {}
    rows: List[Tuple[str, str]] = []
    for path, in_file in _scopes_by_file(scopes):
        marks = ",".join("?" * len(in_file))
        try:
            con = _read_only(path)
            try:
                con.row_factory = sqlite3.Row
                if con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_node_links'"
                               ).fetchone() is None:
                    continue
                here = {r["path"]: dict(r) for r in con.execute(
                    "SELECT id, path, parent_path, scope, name, embedding FROM memory_nodes "
                    f"WHERE is_active = 1 AND scope IN ({marks})", in_file)}
                paths = {n["id"]: p for p, n in here.items()}
                for r in con.execute(
                        "SELECT k.node_id, k.term, MAX(k.weight) AS weight FROM node_keywords k "
                        "JOIN memory_nodes n ON n.id = k.node_id "
                        f"WHERE n.is_active = 1 AND n.scope IN ({marks}) GROUP BY k.node_id, k.term", in_file):
                    keywords.setdefault(paths[r["node_id"]], {})[r["term"]] = r["weight"]
                if links:
                    rows += [(r["entry_id"], r["path"]) for r in con.execute(
                        "SELECT l.entry_id, n.path FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
                        f"WHERE n.is_active = 1 AND n.scope IN ({marks}) ORDER BY n.path", in_file)]
                nodes.update(here)
            finally:
                con.close()
        except sqlite3.Error:
            if memory_db.layout() == memory_db.COMBINED:
                raise
    rows.sort(key=lambda r: r[1])     # one file is already in path order (a stable sort keeps it)
    return nodes, keywords, rows


def _saturate(parts) -> float:
    """1 - prod(1 - min(1, p)): bounded in [0, 1], many weak parts never add up
    to a strong one the way a sum does (R23)."""
    rest = 1.0
    for part in parts:
        rest *= 1.0 - min(1.0, max(0.0, part))
    return 1.0 - rest


def text_match(situation_weight: Dict[str, float], entries, cfg=None) -> Dict[str, Tuple[float, List[str]]]:
    """{entry_id: (text, matched terms)} (R24): the specificity-weighted share
    of the situation's terms found in each memory's content (terms_of), each
    term weighted by its situation weight x ln(1 + N / df) over `entries` (the
    candidate pool). Left out of the share: terms no memory of the pool
    carries (they cannot tell one memory from another, and a prompt's filler
    words would otherwise sink every memory reached through the turns), and,
    in a pool of NOISE_DF_MIN_POOL or more, terms in NOISE_DF_SHARE of it or
    more (memory_recall's pool noise: 'fix' and 'first' in a pool full of them
    say nothing). The noise thresholds come from `cfg` (None = LIVE)."""
    cfg = resolve_config(cfg)
    contents = {e["id"]: set(terms_of(e.get("content") or "")) for e in entries}
    df = Counter()
    for found in contents.values():
        df.update(t for t in found if t in situation_weight)
    n = len(contents)
    noisy = n >= cfg.noise_df_min_pool
    weight = {t: situation_weight[t] * math.log(1 + n / c) for t, c in df.items()
              if not (noisy and c / n >= cfg.noise_df_share)}
    total = sum(weight.values())
    out = {}
    for entry_id, found in contents.items():
        hits = sorted((t for t in found if t in weight), key=lambda t: (-weight[t], t))
        out[entry_id] = (sum(weight[t] for t in hits) / total if total else 0.0, hits)
    return out


def walk(terms, embedding=None, scope: Optional[str] = None, entries=None,
         roots: Optional[List[Tuple[str, float]]] = None, cfg=None) -> Dict[str, Any]:
    """The activation walk: a plain function of the situation terms
    ([[term, weight, source], ...]), an optional situation embedding and the
    scope (walk_roots; `roots` overrides). Read-only on memory.db.

    Returns {lit, memories, placed, names, matched}:
    - lit: [{path, name, own, strength}] for every node the flow reached at
      TRICKLE or more, brightest first (scope roots and unsorted nodes are
      never lit). own = _saturate(min(TERM_MAX, weight x specificity x
      keyword weight) per matched term (R27) x min(1, matched terms /
      NODE_MIN_TERMS), then with W_MEANING x meaning) lies in [0, 1] (R23);
      strength is the flow under these own matches;
    - memories: {entry_id: {score, node, strength, node_strength, ramp, text,
      words}} for each
      memory of `entries` (a pool of memory dicts with id, importance,
      content; None = every active memory linked in the walked scopes) linked
      under a lit node: best strength among its lit nodes, each raised by
      text^RESTORE_POWER x (its strength in a flow without NODE_MIN_TERMS's
      breadth - its strength), so a memory carrying the situation's words
      wins back the node's full lighting (SIMP-D1-173 F3; text counts only the
      situation terms some pool memory carries, so a memory carrying just the
      one word that lit its node, when the pool carries no other of the
      situation's words, wins it all back: the known limit of ruling memory
      #554), x (TEXT_BASE +
      (1 - TEXT_BASE) x text) x importance_factor, text and words from
      text_match over the pool; the path gives TEXT_BASE of the score
      (memory #226), x min(1, text / MIN_TEXT) (a ramp, never a cutoff:
      memory #360); node_strength is the node's own strength (as in lit),
      ramp that factor;
    - placed: {entry_id: {tier, nodes}} for every memory linked in the walked
      scopes: tier 'sorted' when one link is under a node that is neither a
      root nor an unsorted node, else 'unsorted';
    - names: {path: name} of the walked nodes, for path_label;
    - matched: {term: specificity} of the situation terms some node carries.
    Every constant above is read from `cfg` (None = LIVE), and its switches
    own_match and text_mode pick the formula (RecallConfig)."""
    cfg = resolve_config(cfg)
    roots = roots if roots is not None else walk_roots(scope, cfg)
    nodes, keywords, links = _tree_rows(roots)
    situation_weight: Dict[str, float] = {}
    for item in terms or []:
        term, weight = (item, cfg.w_prompt) if isinstance(item, str) else (item[0], float(item[1]))
        if weight > situation_weight.get(term, 0.0):
            situation_weight[term] = weight

    # Specificity: idf over the walked scopes' active nodes, scaled by the
    # largest among the matched terms so it lies in (0, 1].
    df = Counter()
    for node_terms in keywords.values():
        df.update(t for t in node_terms if t in situation_weight)
    n_nodes = len(nodes)
    idf = {t: math.log(1 + n_nodes / df[t]) for t in df}
    top = max(idf.values()) if idf else 0.0
    matched = {t: (v / top if top else 0.0) for t, v in idf.items()}

    # A memory's own words can win back the lighting breadth took from its node: a second flow
    # without breadth, needed only when breadth can bite (SIMP-D1-173 F3).
    restoring = cfg.node_min_terms > 1 and cfg.restore_power > 0
    own: Dict[str, float] = {}
    own_unscaled: Dict[str, float] = {}
    for path, node in nodes.items():
        node_terms = keywords.get(path, {})
        parts = [situation_weight[t] * matched[t] * w for t, w in node_terms.items() if t in matched]
        by_meaning = cfg.w_meaning * meaning(embedding, node["embedding"], cfg)
        # One matched term alone lights a node only part of the way (SIMP-D1-173).
        breadth = min(1.0, len(parts) / cfg.node_min_terms)
        if cfg.own_match == "sum":   # round 1: uncapped, unsaturated
            own[path] = sum(parts) * breadth + by_meaning
            own_unscaled[path] = sum(parts) + by_meaning
        else:
            keyword = _saturate(min(cfg.term_max, p) for p in parts)
            own[path] = _saturate([keyword * breadth, by_meaning])
            own_unscaled[path] = _saturate([keyword, by_meaning])

    children: Dict[str, List[str]] = {}
    for path, node in nodes.items():
        if node["parent_path"] is not None and not is_unsorted(path):
            children.setdefault(node["parent_path"], []).append(path)

    def run_flow(own_of: Dict[str, float]) -> Dict[str, float]:
        reached: Dict[str, float] = {}

        def flow(parent: str, parent_strength: float) -> None:
            kids = children.get(parent, [])
            if not kids:
                return
            share_of = max(max(own_of[k] for k in kids), cfg.own_full)
            for kid in kids:
                s = parent_strength * (cfg.inherit + (1 - cfg.inherit) * own_of[kid] / share_of)
                if s < cfg.trickle or s <= reached.get(kid, 0.0):
                    continue
                reached[kid] = s
                if _depth(kid) < MAX_DEPTH:
                    flow(kid, s)

        for root, root_strength in roots:
            flow(root, root_strength)
        return reached

    strength = run_flow(own)
    unscaled = run_flow(own_unscaled) if restoring else {}

    lit = sorted(({"path": p, "name": nodes[p]["name"], "own": round(own[p], 4), "strength": round(s, 4)}
                  for p, s in strength.items()), key=lambda n: (-n["strength"], n["path"]))

    by_entry: Dict[str, List[str]] = {}
    for entry_id, path in links:
        by_entry.setdefault(entry_id, []).append(path)
    placed = {}
    for entry_id, paths in by_entry.items():
        sorted_paths = [p for p in paths if nodes[p]["parent_path"] is not None and not is_unsorted(p)]
        placed[entry_id] = {"tier": "sorted" if sorted_paths else "unsorted",
                            "nodes": sorted_paths or paths}

    if entries is None:
        entries = _linked_entries(list(by_entry), sorted({root.split("/")[0] for root, _ in roots}))
    if cfg.text_mode == "prompt":
        from_prompt = prompt_terms(terms)
        text_weight = {t: w for t, w in situation_weight.items() if t in from_prompt}
    else:
        text_weight = situation_weight
    texts = text_match(text_weight, entries, cfg)
    memories = {}
    for e in entries:
        text, words = texts.get(e["id"], (0.0, []))
        if restoring:   # strength + text^restore_power x the lighting breadth took (never less)
            back = min(1.0, text) ** cfg.restore_power
            reached = [(strength.get(p, 0.0) + back * max(0.0, unscaled.get(p, 0.0) - strength.get(p, 0.0)), p)
                       for p in by_entry.get(e["id"], []) if p in strength or p in unscaled]
        else:
            reached = [(strength[p], p) for p in by_entry.get(e["id"], []) if p in strength]
        if not reached:
            continue
        best, node = max(reached, key=lambda r: (r[0], r[1]))
        # Few own words lower the score in step, down to 0 with none (SIMP-D1-173, memory #548).
        ramp = min(1.0, text / cfg.min_text) if cfg.min_text > 0 else 1.0
        memories[e["id"]] = {"score": best * (cfg.text_base + (1 - cfg.text_base) * text)
                             * importance_factor(e.get("importance"), cfg) * ramp,
                             "node": node, "strength": best, "node_strength": strength.get(node, 0.0),
                             "ramp": ramp, "text": text, "words": words}
    return {"lit": lit, "memories": memories, "placed": placed,
            "names": {p: n["name"] for p, n in nodes.items()}, "matched": matched}


def _linked_entries(ids: List[str], scopes: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Active memories among `ids` (id, importance, content), read-only, from
    the stores of `scopes` (None every store)."""
    if not ids:
        return []
    out = []
    for path in store_files(scopes):
        try:
            con = _read_only(path)
            try:
                con.row_factory = sqlite3.Row
                out += [dict(r) for r in con.execute(
                    f"SELECT id, importance, content FROM memory_entries WHERE is_active = 1 "
                    f"AND id IN ({','.join('?' * len(ids))})", ids)]
            finally:
                con.close()
        except sqlite3.Error:
            if memory_db.layout() == memory_db.COMBINED:
                raise
    return out
