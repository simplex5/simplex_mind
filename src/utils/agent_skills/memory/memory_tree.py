"""
Tool: Memory Tree (SIMP-L3-028, store: SIMP-L3-031)
Purpose: A tree of context nodes in memory.db that memories hang under. Each
         node has a path ('<scope>/<context>/<sub-context>'), a display name, a
         description, an embedding and abstraction keywords; memories are
         linked to nodes (a memory can sit under several).

Library only — the CLI is memory_tree_cli.py (`simplex memory tree`), the
memory_write --path filing goes through link(). Every function returns a dict
{"success": ..., ...} like memory_db's, except the term helpers and
nearest_nodes(). Nothing is deleted: a merged node is deactivated, its links
and keywords moved (R11).

Rules (memory #215, R6-R11):
- Paths: segments match SEGMENT, joined by '/'. The first segment is the
  scope, 'global' or a project registered in projects.yaml, spelled as
  registered (SCOPE_SEGMENT, so 'My_Project' works); the scope root's
  path is the scope itself, created on first use. At most MAX_DEPTH levels
  below the root.
- Scope (R8): a memory links under a node of its own scope, or anywhere when
  it is global; nodes move and merge within one scope only.
- Keywords (R6): one row per (node, term, source); rebuild_keywords()
  replaces the 'name'/'description'/'member' rows and keeps 'miss'/'manual'.
  Readers take MAX(weight) per (node, term).
"""

import difflib
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from . import memory_db
    from .memory_recall import BRAIN_NOISE, STOPWORDS, _cosine, content_tokens
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import memory_db
    from memory_recall import BRAIN_NOISE, STOPWORDS, _cosine, content_tokens

SEGMENT = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")              # every segment below the scope
SCOPE_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")     # the scope: 'global' or a project name as registered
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
    """'global' plus every project registered in projects.yaml."""
    try:
        from .. import project_resolver
    except ImportError:
        import project_resolver
    return ['global'] + sorted(project_resolver.load_projects())


def parse_path(path: str) -> Tuple[Optional[List[str]], Optional[str]]:
    """(segments, None) for a valid node path, (None, error) otherwise."""
    text = (path or "").strip().strip("/")
    if not text:
        return None, "empty node path"
    segments = text.split("/")
    if not SCOPE_SEGMENT.match(segments[0]):
        return None, (f"invalid scope segment '{segments[0]}' in '{text}': 'global' or a project name "
                      f"as registered in projects.yaml")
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

def _member_terms(conn, node_id: int, scope: str) -> List[Tuple[str, float]]:
    """The MEMBER_TERMS most distinctive terms of the node's active linked
    memories: tf (over all their contents) x smoothed idf (over every active
    memory of the node's scope plus global), as (term, weight), the best at
    KW_MEMBER_MAX."""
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
    pred_sql, pred_params = memory_db.scope_predicate(scope)
    pool = [r[0] or "" for r in conn.execute(f"SELECT content FROM memory_entries WHERE {pred_sql}", pred_params)]
    df = Counter()
    for content in pool:
        df.update(set(terms_of(content)))
    n = len(pool)
    scored = [(term, count * (math.log((1 + n) / (1 + df[term])) + 1)) for term, count in tf.items()]
    scored.sort(key=lambda s: (-s[1], s[0]))
    scored = scored[:MEMBER_TERMS]
    best = scored[0][1]
    return [(term, round(KW_MEMBER_MAX * score / best, 4)) for term, score in scored]


def rebuild_keywords(node_id: int, conn=None) -> Dict[str, Any]:
    """Replace the node's 'name', 'description' and 'member' keyword rows
    ('miss'/'manual' rows are kept): name terms at KW_NAME, description terms
    at KW_DESC, member terms from _member_terms(). A term in several sources
    keeps one row per source. With `conn` the caller commits."""
    own = conn is None
    if own:
        conn = memory_db.get_connection()
    try:
        node = conn.execute("SELECT * FROM memory_nodes WHERE id = ?", (node_id,)).fetchone()
        if node is None:
            return {"success": False, "error": f"node id {node_id} not found"}
        marks = ",".join("?" * len(DERIVED_SOURCES))
        conn.execute(f"DELETE FROM node_keywords WHERE node_id = ? AND source IN ({marks})",
                     (node_id, *DERIVED_SOURCES))
        rows = [(term, KW_NAME, 'name') for term in sorted(set(terms_of(node["name"])))]
        rows += [(term, KW_DESC, 'description') for term in sorted(set(terms_of(node["description"] or "")))]
        rows += [(term, weight, 'member') for term, weight in _member_terms(conn, node_id, node["scope"])]
        conn.executemany("INSERT INTO node_keywords (node_id, term, weight, source) VALUES (?, ?, ?, ?)",
                         [(node_id, term, weight, source) for term, weight, source in rows])
        if own:
            conn.commit()
        return {"success": True, "node_id": node_id, "keywords": _keyword_count(conn, node_id)}
    finally:
        if own:
            conn.close()


def rebuild_for_entry(entry_id: int) -> Dict[str, Any]:
    """Rebuild the keywords of every node memory `entry_id` is linked under
    (memory_db calls it after a retire, restore, supersede or content edit,
    SIMP-L3-031 F1). A no-op without links or without the tree tables."""
    conn = memory_db.get_connection()
    try:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_node_links'").fetchone() \
                is None:
            return {"success": True, "nodes": []}
        nodes = [r[0] for r in conn.execute(
            "SELECT node_id FROM memory_node_links WHERE entry_id = ? ORDER BY node_id", (entry_id,))]
    finally:
        conn.close()
    return rebuild_nodes(nodes)


def rebuild_nodes(node_ids: List[int]) -> Dict[str, Any]:
    """Rebuild the keywords of each node in `node_ids` in one transaction
    (memory_db's hard delete calls it once the entry's links are gone)."""
    nodes = sorted(set(node_ids))
    if not nodes:
        return {"success": True, "nodes": []}
    conn = memory_db.get_connection()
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
    conn = memory_db.get_connection()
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
    conn = memory_db.get_connection()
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
    conn = memory_db.get_connection()
    try:
        node = _get_node(conn, path)
        if node is None:
            return {"success": False, "error": f"no active node '{path}'"}
        if node["parent_path"] is None:
            return {"success": False, "error": f"{path} is a scope root and cannot be moved"}
        parent = _get_node(conn, new_parent_path)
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
    conn = memory_db.get_connection()
    try:
        src, dst = _get_node(conn, src_path), _get_node(conn, dst_path)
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
        conn = memory_db.get_connection()
    try:
        node = _get_node(conn, path)
        if node is None:
            return f"no active node '{path}'"
        entry_scope = entry_scope or 'global'
        if entry_scope != node["scope"] and entry_scope != 'global':
            return (f"refused: the memory's scope is {entry_scope}, {path} is in scope {node['scope']}; "
                    f"a memory links under its own scope's nodes, or anywhere when global")
        return None
    finally:
        if own:
            conn.close()


def link(entry_id: int, path: str, source: str = "manual") -> Dict[str, Any]:
    """Hang memory `entry_id` under the node at `path`. The entry must exist
    and be active; scope rule (R8): the entry's scope equals the node's, or
    the entry is global. A duplicate link is a no-op success with
    existing=True. Rebuilds the node's member keywords."""
    if source not in LINK_SOURCES:
        return {"success": False, "error": f"invalid link source '{source}': one of {', '.join(LINK_SOURCES)}"}
    conn = memory_db.get_connection()
    try:
        entry = conn.execute("SELECT id, scope, is_active FROM memory_entries WHERE id = ?", (entry_id,)).fetchone()
        if entry is None:
            return {"success": False, "error": f"memory entry {entry_id} not found"}
        if not entry["is_active"]:
            return {"success": False, "error": f"memory entry {entry_id} is inactive (retired or superseded)"}
        error = check_link(entry["scope"], path, conn=conn)
        if error:
            return {"success": False, "error": error}
        path = path.strip().strip("/")
        node = _get_node(conn, path)
        cur = conn.execute("INSERT OR IGNORE INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, ?)",
                           (entry_id, node["id"], source))
        if cur.rowcount == 0:
            return {"success": True, "existing": True, "entry_id": entry_id, "path": path,
                    "message": f"memory #{entry_id} already under {path}"}
        rebuild_keywords(node["id"], conn=conn)
        conn.commit()
        return {"success": True, "existing": False, "entry_id": entry_id, "path": path, "source": source,
                "message": f"memory #{entry_id} linked under {path}"}
    finally:
        conn.close()


def link_many(pairs: List[Tuple[int, str]], source: str = "backfill") -> Dict[str, Any]:
    """Hang many (entry_id, path) pairs in one transaction (the backfill,
    SIMP-L3-032). Each pair is checked as link() checks it; a refused pair is
    reported and does not block the others; a duplicate is counted as
    existing. Each node that gained a link has its keywords rebuilt once, after
    every insert (link() rebuilds per link, which re-reads the whole scope)."""
    if source not in LINK_SOURCES:
        return {"success": False, "error": f"invalid link source '{source}': one of {', '.join(LINK_SOURCES)}"}
    conn = memory_db.get_connection()
    try:
        added, existing, refusals = 0, 0, []
        nodes: Dict[int, str] = {}
        touched = set()
        for entry_id, path in pairs:
            entry = conn.execute("SELECT id, scope, is_active FROM memory_entries WHERE id = ?",
                                 (entry_id,)).fetchone()
            if entry is None:
                error = f"memory entry {entry_id} not found"
            elif not entry["is_active"]:
                error = f"memory entry {entry_id} is inactive (retired or superseded)"
            else:
                error = check_link(entry["scope"], path, conn=conn)
            if error:
                refusals.append({"entry_id": entry_id, "path": path, "error": error})
                continue
            node = _get_node(conn, path.strip().strip("/"))
            nodes[node["id"]] = node["path"]
            cur = conn.execute("INSERT OR IGNORE INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, ?)",
                               (entry_id, node["id"], source))
            if cur.rowcount == 0:
                existing += 1
            else:
                added += 1
                touched.add(node["id"])
        for node_id in sorted(touched):
            rebuild_keywords(node_id, conn=conn)
        conn.commit()
        return {"success": True, "added": added, "existing": existing, "refused": len(refusals),
                "refusals": refusals, "nodes": sorted(nodes.values()),
                "rebuilt": sorted(nodes[n] for n in touched)}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def unlink(entry_id: int, path: str) -> Dict[str, Any]:
    """Take memory `entry_id` out from under the node at `path`. Unlinking the
    last link is allowed: an unfiled memory still reaches recall through the
    flat channel. Rebuilds the node's member keywords."""
    _, error = parse_path(path)
    if error:
        return {"success": False, "error": error}
    path = path.strip().strip("/")
    conn = memory_db.get_connection()
    try:
        node = _get_node(conn, path)
        if node is None:
            return {"success": False, "error": f"no active node '{path}'"}
        cur = conn.execute("DELETE FROM memory_node_links WHERE entry_id = ? AND node_id = ?", (entry_id, node["id"]))
        if cur.rowcount == 0:
            conn.rollback()
            return {"success": False, "error": f"memory #{entry_id} is not linked under {path}"}
        rebuild_keywords(node["id"], conn=conn)
        conn.commit()
        return {"success": True, "entry_id": entry_id, "path": path,
                "message": f"memory #{entry_id} unlinked from {path}"}
    finally:
        conn.close()


def links_of(entry_id: int) -> List[str]:
    """Paths of the active nodes memory `entry_id` hangs under."""
    conn = memory_db.get_connection()
    try:
        return [r[0] for r in conn.execute(
            "SELECT n.path FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
            "WHERE l.entry_id = ? AND n.is_active = 1 ORDER BY n.path", (entry_id,))]
    finally:
        conn.close()


# --- reading ----------------------------------------------------------------

def _members(conn, node_id: int) -> list:
    return [dict(r) for r in conn.execute(
        "SELECT e.id, e.type, e.importance, e.content FROM memory_node_links l "
        "JOIN memory_entries e ON e.id = l.entry_id WHERE l.node_id = ? AND e.is_active = 1 ORDER BY e.id",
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
    current scope's root and global's; a scope with no root yet shows
    nothing."""
    if path is None:
        current = memory_db.resolve_scope(None) or 'global'
        tops = [current] + ([] if current == 'global' else ['global'])
    else:
        segments, error = parse_path(path)
        if error:
            return {"success": False, "error": error}
        tops = ["/".join(segments)]
    conn = memory_db.get_connection()
    try:
        roots = []
        for top in tops:
            row = _get_node(conn, top)
            if row is None:
                if "/" in top:
                    return {"success": False, "error": f"no active node '{top}'"}
                continue
            roots.append(_build(conn, row, members))
        nodes, links = _count(roots)
        return {"success": True, "roots": roots, "nodes": nodes, "links": links}
    finally:
        conn.close()


def _linkable_scopes(scope: str) -> List[str]:
    """The node scopes a memory of `scope` may link under (R8): its own
    project's; for a global memory, global's plus the active project's (none
    on the brain branches)."""
    scope = scope or 'global'
    if scope != 'global':
        return [scope]
    active = memory_db.resolve_scope(None) or 'global'
    return ['global'] + ([] if active == 'global' else [active])


def nearest_nodes(text: str, scope: str, limit: int = 3) -> List[Tuple[str, float]]:
    """Active nodes a memory of `scope` may link under (_linkable_scopes)
    ranked against `text`: the cosine of the text's embedding and the node's
    when both exist, else the share of the text's terms_of found in the
    node's keywords. [(path, score)], best first, scores below
    SUGGEST_MIN_SCORE left out; [] when those scopes have no nodes (the text
    is then never embedded)."""
    scopes = _linkable_scopes(scope)
    conn = memory_db.get_connection()
    try:
        rows = conn.execute("SELECT id, path, embedding FROM memory_nodes WHERE is_active = 1 "
                            f"AND scope IN ({','.join('?' * len(scopes))})", scopes).fetchall()
        if not rows:
            return []
        node_terms: Dict[int, set] = {}
        for r in conn.execute("SELECT node_id, term FROM node_keywords"):
            node_terms.setdefault(r["node_id"], set()).add(r["term"])
    finally:
        conn.close()
    terms = set(terms_of(text))
    vector = None
    if any(r["embedding"] for r in rows):
        vector, _ = _embed(text)
    scored = []
    for r in rows:
        score = 0.0
        if vector is not None and r["embedding"]:
            node_vector = _embedding_module().bytes_to_embedding(r["embedding"])
            if len(node_vector) == len(vector):
                score = _cosine(vector, node_vector)
            elif terms:
                score = len(terms & node_terms.get(r["id"], set())) / len(terms)
        elif terms:
            score = len(terms & node_terms.get(r["id"], set())) / len(terms)
        if score >= SUGGEST_MIN_SCORE:
            scored.append((r["path"], round(score, 3)))
    scored.sort(key=lambda s: (-s[1], s[0]))
    return scored[:limit]
