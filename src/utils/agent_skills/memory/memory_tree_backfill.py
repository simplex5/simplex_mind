"""
Tool: Memory Tree Backfill (SIMP-L3-032, epic SIMP-L3-028)
Purpose: File a machine's existing memories into the empty memory tree, once:
         draft() writes a reviewable draft file in which every active memory
         sits under one node; apply() checks the edited file, takes a backup
         and loads it.

Library only — the CLI is memory_tree_cli.py (`simplex memory tree draft` /
`apply`). No memory may be lost (memory #212): draft() writes nothing to any
database; apply() only adds nodes, keywords and links (memory_entries is never
written); every active memory ends up linked or is listed by id with a reason.

Draft (memory #217, R12-R15): each memory stays in its own scope's tree (R8).
Level 1 comes from the ticket subjects of the tickets in its tags (the epic's
subject when the ticket has none); the rest is placed by meaning: a memory
close to a subject node's centroid joins it, the remainder is clustered
(average linkage over cosine), singletons join the nearest group or
'<scope>/unsorted'. A level-1 group over DRAFT_SPLIT is split once more.

maintain() (SIMP-D1-147) is the weekly upkeep the memory sweep runs and
`simplex memory tree maintain` runs by hand: the first build through draft()
and apply() once memory_tree.TREE_BUILD_READY, then file and grow.
"""

import contextlib
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from . import memory_db, memory_tree
    from .memory_recall import _cosine
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import memory_db
    import memory_tree
    from memory_recall import _cosine

try:
    from .. import backup_db, project_resolver
    from .._common import MEMORY_DIR, connect_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import backup_db
    import project_resolver
    from _common import MEMORY_DIR, connect_db

DRAFT_JOIN = 0.75        # average-linkage cosine at which two groups merge
DRAFT_ATTACH = 0.80      # cosine of a memory to a group's centroid at which it joins that group
DRAFT_SPLIT = 12         # a level-1 group larger than this is split
DRAFT_JOIN_L2 = 0.85     # ...at this join threshold
DRAFT_MIN_CHILD = 3      # a subgroup this size or larger becomes a child node
DRAFT_NAME_TERMS = 2     # terms in an auto-named cluster's slug
DRAFT_SHOW_TERMS = 8     # terms on a node's 'terms:' line in the draft file
UNSORTED = "unsorted"
DRAFT_VERSION = 1
TREE_TABLES = ("memory_nodes", "node_keywords", "memory_node_links")   # migration v6
HEAD_CHARS = 90          # the head of each memory in its review comment

TICKET_ID = re.compile(r"^[A-Z][A-Z0-9]*-[A-Z0-9]+-\d+$")
# Characters YAML does not accept raw (PyYAML's reader), plus the three it
# reads as line breaks inside a quoted scalar.
_YAML_UNSAFE = re.compile("[^\x09\x0A\x0D\x20-\x7E\xA0-‧‪-퟿-�\U00010000-\U0010FFFF]")


# --- small helpers ----------------------------------------------------------

def _ro_connect(path: Path) -> sqlite3.Connection:
    """A read-only connection: never creates or writes the file."""
    conn = connect_db(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _has_memory_files() -> bool:
    """True when a memory file exists where memory_db points (the combined
    file, or at least one store of the split layout, SIMP-D1-180)."""
    return bool(memory_tree.store_files())


def _memory_conn(write: bool = False) -> sqlite3.Connection:
    """The one connection the backfill reads every memory and the whole tree
    through. Combined layout: the file itself, read-only, or with `write`
    memory_db's connection (which migrates it). Split layout (SIMP-D1-180):
    a read-only union of every store (memory_tree.read_only_union, opened
    with _ro_connect), each store migrated first with `write`. Writes always
    go through memory_tree's path-based functions, never this connection."""
    if memory_db.layout() == memory_db.COMBINED:
        if write:
            return memory_db.get_connection(memory_db.BRAIN_SCOPE)   # every scope opens the one file
        return _ro_connect(Path(memory_db.DB_PATH))
    if write:
        for _ in memory_db.read_scopes(None, "SELECT 1"):          # each store opened once: migrated
            pass
    return memory_tree.read_only_union(connect=_ro_connect)


def _q(text: str) -> str:
    """A YAML double-quoted scalar for any string (JSON escapes are YAML
    escapes); characters YAML refuses raw are written as \\u escapes."""
    out = json.dumps(text, ensure_ascii=False)
    return _YAML_UNSAFE.sub(lambda m: "\\u%04x" % ord(m.group(0)) if ord(m.group(0)) <= 0xFFFF
                            else "\\U%08x" % ord(m.group(0)), out)


def _head(content: str) -> str:
    """One line of the memory for its review comment."""
    line = _YAML_UNSAFE.sub(" ", " ".join((content or "").split()))
    return line[:HEAD_CHARS]


def slugify(text: str) -> str:
    """Lowercase, every run outside [a-z0-9] -> '-', trimmed of '-'."""
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def _centroid(vectors: List[List[float]]) -> Optional[List[float]]:
    if not vectors:
        return None
    n = len(vectors)
    return [sum(col) / n for col in zip(*vectors)]


def _tickets_of(tags: Optional[str]) -> List[str]:
    """The ticket ids among a memory's tags (a JSON list)."""
    try:
        values = json.loads(tags) if tags else []
    except (ValueError, TypeError):
        values = re.split(r"[,\s]+", tags or "")
    if not isinstance(values, list):
        return []
    return [v.strip() for v in values if isinstance(v, str) and TICKET_ID.match(v.strip())]


class _Subjects:
    """Ticket subject lookup across the ticket DBs, read-only and cached. A
    missing DB, ticket or subject is None; no DB is ever created."""

    def __init__(self):
        self.conns: Dict[str, Optional[sqlite3.Connection]] = {}
        self.cache: Dict[str, Optional[str]] = {}
        self.facts: Dict[str, Optional[Dict[str, str]]] = {}

    def _conn(self, ticket_id: str) -> Optional[sqlite3.Connection]:
        project = project_resolver.infer_project_from_prefix(ticket_id)
        if not project:
            return None
        try:
            path = Path(project_resolver.get_ticket_db_path(project))
        except Exception:
            return None
        key = str(path)
        if key not in self.conns:
            conn = None
            if path.is_file():
                try:
                    conn = _ro_connect(path)
                except sqlite3.Error:
                    conn = None
            self.conns[key] = conn
        return self.conns[key]

    def subject(self, ticket_id: str) -> Optional[str]:
        if ticket_id not in self.cache:
            self.cache[ticket_id] = self._lookup(ticket_id)
        return self.cache[ticket_id]

    def _lookup(self, ticket_id: str) -> Optional[str]:
        conn = self._conn(ticket_id)
        if conn is None:
            return None
        try:
            row = conn.execute("SELECT subject, epic FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
            if row is None:
                return None
            if (row["subject"] or "").strip():
                return row["subject"].strip()
            if row["epic"]:
                epic = conn.execute("SELECT subject FROM tickets WHERE id = ?", (row["epic"],)).fetchone()
                if epic is not None and (epic["subject"] or "").strip():
                    return epic["subject"].strip()
        except sqlite3.Error:
            return None
        return None

    def ticket(self, ticket_id: str) -> Optional[Dict[str, str]]:
        """{title, subject, epic} of the ticket ('' when empty or the column
        is absent) from the tickets.db its prefix routes to; None when the
        prefix, the DB or the row is missing."""
        if ticket_id not in self.facts:
            self.facts[ticket_id] = self._ticket(ticket_id)
        return self.facts[ticket_id]

    def _ticket(self, ticket_id: str) -> Optional[Dict[str, str]]:
        conn = self._conn(ticket_id)
        if conn is None:
            return None
        try:
            have = {r[1] for r in conn.execute("PRAGMA table_info(tickets)")}
            cols = ", ".join(c if c in have else f"NULL AS {c}" for c in ("title", "subject", "epic"))
            row = conn.execute(f"SELECT {cols} FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        except sqlite3.Error:
            return None
        if row is None:
            return None
        return {k: (row[k] or "").strip() for k in ("title", "subject", "epic")}

    def close(self):
        for conn in self.conns.values():
            if conn is not None:
                conn.close()


def _memory_subject(tickets: List[str], subjects: _Subjects) -> Optional[str]:
    """The most common subject slug over the memory's tickets, ties to the
    alphabetically first; None when none of them has one."""
    counts = Counter()
    for ticket_id in tickets:
        slug = slugify(subjects.subject(ticket_id) or "")
        if slug:
            counts[slug] += 1
    if not counts:
        return None
    return min(counts, key=lambda s: (-counts[s], s))


# --- clustering -------------------------------------------------------------

def cluster(ids: List[str], vectors: Dict[str, List[float]], join: float) -> List[List[str]]:
    """Average-linkage agglomerative clustering over cosine: merge the most
    similar pair of groups while its similarity >= join (ties: the pair whose
    first member comes first). `ids` come oldest first (rowid order, the
    order of the ids before v7); members keep that order within a group and
    groups are ordered by their first member. Ids are never compared.
    Deterministic for the same input."""
    pos = {m: i for i, m in enumerate(ids)}
    groups: Dict[int, List[str]] = {i: [m] for i, m in enumerate(ids)}
    sim: Dict[Tuple[int, int], float] = {}
    keys = sorted(groups)
    for x, a in enumerate(keys):
        for b in keys[x + 1:]:
            sim[(a, b)] = _cosine(vectors[groups[a][0]], vectors[groups[b][0]])
    while len(groups) > 1:
        best, best_key = None, None
        for (a, b), s in sim.items():
            low, high = sorted((pos[groups[a][0]], pos[groups[b][0]]))
            key = (-s, low, high)
            if best_key is None or key < best_key:
                best, best_key = (a, b), key
        if best is None or -best_key[0] < join:
            break
        a, b = best
        size_a, size_b = len(groups[a]), len(groups[b])
        for c in groups:
            if c in (a, b):
                continue
            s_ac = sim.pop((min(a, c), max(a, c)))
            s_bc = sim.pop((min(b, c), max(b, c)))
            sim[(min(a, c), max(a, c))] = (size_a * s_ac + size_b * s_bc) / (size_a + size_b)
        del sim[(a, b)]
        groups[a] = sorted(groups[a] + groups[b], key=pos.__getitem__)
        del groups[b]
    return sorted(groups.values(), key=lambda g: pos[g[0]])


# --- terms ------------------------------------------------------------------

class _TermScorer:
    """memory_tree._member_terms over an in-memory copy of the active
    memories, so a draft node's terms are scored exactly as a real node's
    member keywords will be — without a node or a link in memory.db."""

    def __init__(self, rows: List[sqlite3.Row]):
        self.conn = connect_db(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("CREATE TABLE memory_entries (id TEXT PRIMARY KEY, content TEXT, scope TEXT, "
                          "is_active INTEGER, expires_at DATETIME)")
        self.conn.execute("CREATE TABLE memory_node_links (entry_id TEXT, node_id INTEGER)")
        self.conn.executemany("INSERT INTO memory_entries VALUES (?, ?, ?, 1, ?)",
                              [(r["id"], r["content"], r["scope"] or memory_db.BRAIN_SCOPE, r["expires_at"]) for r in rows])

    def terms(self, members: List[str], scope: str) -> List[str]:
        self.conn.execute("DELETE FROM memory_node_links")
        self.conn.executemany("INSERT INTO memory_node_links VALUES (?, 1)", [(m,) for m in members])
        return [term for term, _ in memory_tree._member_terms(self.conn, 1, scope)]

    def close(self):
        self.conn.close()


class _Siblings:
    """The draft's node names on an in-memory copy of memory_nodes, so a new
    slug is tested by memory_tree's own sibling rule — the one apply runs."""

    def __init__(self):
        self.conn = connect_db(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("CREATE TABLE memory_nodes (path TEXT, parent_path TEXT, name TEXT, is_active INTEGER)")

    def add(self, parent: str, slug: str):
        path = f"{parent}/{slug}"
        self.conn.execute("INSERT INTO memory_nodes VALUES (?, ?, ?, 1)",
                          (path, parent, memory_tree._default_name(path)))

    def free(self, parent: str, slug: str) -> bool:
        return self.conn.execute("SELECT 1 FROM memory_nodes WHERE path = ?",
                                 (f"{parent}/{slug}",)).fetchone() is None

    def clears(self, parent: str, slug: str) -> bool:
        path = f"{parent}/{slug}"
        return self.free(parent, slug) and memory_tree._similar_sibling(
            self.conn, parent, path, memory_tree._default_name(path)) is None

    def clears_both(self, parent: str, slug: str) -> bool:
        """clears() both ways: the slug against every sibling and every
        sibling against the slug, since apply checks a pair in file order and
        difflib's ratio is not symmetric."""
        if not self.clears(parent, slug):
            return False
        alone = _Siblings()
        try:
            alone.add(parent, slug)
            rows = self.conn.execute("SELECT path FROM memory_nodes WHERE parent_path = ?", (parent,)).fetchall()
            return all(alone.clears(parent, r["path"].rsplit("/", 1)[-1]) for r in rows)
        finally:
            alone.close()

    def remove(self, parent: str, slug: str):
        self.conn.execute("DELETE FROM memory_nodes WHERE path = ?", (f"{parent}/{slug}",))

    def count(self, parent: str) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM memory_nodes WHERE parent_path = ?", (parent,)).fetchone()[0]

    def close(self):
        self.conn.close()


def _slug_parts(terms: List[str]) -> List[str]:
    """The distinct non-empty slugs of `terms`, in order."""
    parts = []
    for term in terms:
        part = slugify(term)
        if part and part not in parts:
            parts.append(part)
    return parts


def _slug_candidates(parts: List[str]) -> List[str]:
    """Every DRAFT_NAME_TERMS-term slug of `parts` in order, the first term
    kept as long as possible ('cluster' when too few terms survive)."""
    if len(parts) >= DRAFT_NAME_TERMS:
        return ["-".join(c) for c in combinations(parts, DRAFT_NAME_TERMS)]
    return ["-".join(parts) or "cluster"]


def _auto_slug(terms: List[str], siblings: _Siblings, parent: str, subject: Optional[str] = None) -> str:
    """The draft's one namer (SIMP-D1-172): DRAFT_NAME_TERMS terms joined by
    '-' ('cluster' when no term survives), added under `parent`. When that
    slug is taken or too similar to a sibling either way round (apply checks a
    pair in file order), the next pairs of distinctive terms are tried (the
    first term kept as long as possible), then, for a renamed subject node,
    the subject with one of its terms. When none clears, the first pair (the
    subject with its first term) gets the further terms appended in turn until
    it clears. That always ends: a slug more than 1.5 times as long as a
    sibling stays below a SIBLING_SIMILARITY of 0.8 against it, whatever they
    share — so apply never refuses a name the draft chose."""
    parts = _slug_parts(terms)
    candidates = _slug_candidates(parts)
    if subject:
        candidates += [f"{subject}-{part}" for part in parts if part != subject]
    chosen = next((slug for slug in candidates if siblings.clears_both(parent, slug)), None)
    if chosen is None:
        if subject:
            chosen, used = "-".join([subject] + parts[:1]), 1
        else:
            chosen, used = candidates[0], DRAFT_NAME_TERMS
        tail = (parts[used:] + parts) or ["node"]
        n = 0
        while not siblings.clears_both(parent, chosen):
            chosen = f"{chosen}-{tail[n % len(tail)]}"
            n += 1
    siblings.add(parent, chosen)
    return chosen


def _subject_slugs(scope: str, subjects: Dict[str, List[str]], scorer: _TermScorer) -> Tuple[Dict[str, str], _Siblings]:
    """{subject: slug} for one scope's subject nodes, and the siblings with
    them and '<scope>/unsorted' added. A subject whose slug is too similar to
    another subject's or to 'unsorted' (either way round) is renamed from its
    own members' most distinctive terms by _auto_slug, in slug order; the
    others keep their slug. Nothing in the result fails apply's sibling check."""
    siblings = _Siblings()
    names = sorted(set(subjects) | {UNSORTED})
    for slug in names:
        siblings.add(scope, slug)
    colliding = []
    for slug in names:
        if slug == UNSORTED:
            continue
        siblings.remove(scope, slug)
        if not siblings.clears_both(scope, slug):
            colliding.append(slug)
        siblings.add(scope, slug)
    for slug in colliding:
        siblings.remove(scope, slug)
    renamed = {slug: slug for slug in subjects}
    for slug in colliding:
        renamed[slug] = _auto_slug(scorer.terms(subjects[slug], scope), siblings, scope, subject=slug)
    return renamed, siblings


# --- draft ------------------------------------------------------------------

def _tree_node_count(conn) -> int:
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_nodes'").fetchone() is None:
        return 0
    return conn.execute("SELECT COUNT(*) FROM memory_nodes WHERE is_active = 1 AND parent_path IS NOT NULL"
                        ).fetchone()[0]


def _vectors(rows: List[sqlite3.Row]) -> Dict[str, List[float]]:
    """id -> embedding for the rows whose embedding has the most common
    length (the others count as having none), in the rows' order."""
    embed_memory = memory_tree._embedding_module()
    decoded = {}
    for r in rows:
        if r["embedding"]:
            try:
                decoded[r["id"]] = embed_memory.bytes_to_embedding(r["embedding"])
            except Exception:
                continue
    if not decoded:
        return {}
    lengths = Counter(len(v) for v in decoded.values())
    size = max(lengths, key=lambda n: (lengths[n], n))
    return {i: v for i, v in decoded.items() if len(v) == size and size > 0}


def _best_group(vector: List[float], centroids: Dict[Any, Optional[List[float]]],
                order) -> Tuple[Optional[Any], float]:
    best, score = None, -2.0
    for key in sorted(centroids, key=order):
        c = centroids[key]
        if c is None:
            continue
        s = _cosine(vector, c)
        if s > score:
            best, score = key, s
    return best, score


def _draft_scope(scope: str, members: List[sqlite3.Row], subject_of: Dict[str, Optional[str]],
                 vectors: Dict[str, List[float]], join: float, scorer: _TermScorer) -> List[Dict[str, Any]]:
    """The nodes of one scope's tree: [{path, name, seed, terms, memories}].
    `members` come oldest first; every list of ids keeps that order."""
    rank = {r["id"]: n for n, r in enumerate(members)}

    def oldest_first(ids):
        return sorted(ids, key=rank.__getitem__)

    subjects: Dict[str, List[str]] = {}
    pool = []
    for r in members:
        slug = subject_of.get(r["id"])
        if slug:
            subjects.setdefault(slug, []).append(r["id"])
        else:
            pool.append(r["id"])

    def centroid(ids):
        return _centroid([vectors[i] for i in ids if i in vectors])

    # Attach: a pool memory close to a subject node's centroid joins it.
    seeds = {slug: centroid(ids) for slug, ids in subjects.items()}
    rest = []
    for mid in pool:
        if mid in vectors:
            slug, score = _best_group(vectors[mid], seeds, order=lambda s: s)
            if slug is not None and score >= DRAFT_ATTACH:
                subjects[slug].append(mid)
                continue
        rest.append(mid)

    # Cluster what is left; singletons join the nearest group or unsorted.
    embedded = [m for m in rest if m in vectors]
    unsorted = [m for m in rest if m not in vectors]
    groups = cluster(embedded, vectors, join)
    clusters = [g for g in groups if len(g) >= 2]
    singles = [g[0] for g in groups if len(g) == 1]
    targets: Dict[Tuple[int, Any], Optional[List[float]]] = {}   # (0, slug) or (1, cluster number)
    for slug, ids in subjects.items():
        targets[(0, slug)] = centroid(ids)
    for n, g in enumerate(clusters):
        targets[(1, n)] = centroid(g)
    for mid in singles:
        key, score = _best_group(vectors[mid], targets, order=lambda k: k)
        if key is not None and score >= DRAFT_ATTACH:
            (subjects[key[1]] if key[0] == 0 else clusters[key[1]]).append(mid)
        else:
            unsorted.append(mid)
    if unsorted and UNSORTED in subjects:      # a subject spelled 'unsorted' is the same path
        subjects[UNSORTED] += unsorted
        unsorted = []

    slugs, siblings = _subject_slugs(scope, subjects, scorer)
    level1 = [{"slug": slugs[slug], "seed": f"subject {slug}", "ids": oldest_first(ids)}
              for slug, ids in subjects.items()]
    for g in sorted((oldest_first(g) for g in clusters), key=lambda g: rank[g[0]]):
        level1.append({"slug": _auto_slug(scorer.terms(g, scope), siblings, scope), "seed": "cluster", "ids": g})
    nodes = []
    for group in level1:
        path = f"{scope}/{group['slug']}"
        direct = list(group["ids"])
        children = []
        if len(group["ids"]) > DRAFT_SPLIT:
            sub = cluster([m for m in group["ids"] if m in vectors], vectors, DRAFT_JOIN_L2)
            for g in sub:
                if len(g) >= DRAFT_MIN_CHILD:
                    slug = _auto_slug(scorer.terms(g, scope), siblings, path)
                    children.append({"path": f"{path}/{slug}", "seed": "cluster", "ids": g})
                    direct = [m for m in direct if m not in g]
        nodes.append({"path": path, "seed": group["seed"], "ids": direct, "terms_of": group["ids"]})
        for child in children:
            nodes.append({"path": child["path"], "seed": "cluster", "ids": child["ids"], "terms_of": child["ids"]})
    if unsorted:
        ids = oldest_first(unsorted)
        nodes.append({"path": f"{scope}/{UNSORTED}", "seed": UNSORTED, "ids": ids, "terms_of": ids})
    siblings.close()
    out = []
    for node in nodes:
        out.append({"path": node["path"], "name": node["path"].rsplit("/", 1)[-1].replace("-", " "),
                    "seed": node["seed"],
                    "terms": scorer.terms(node["terms_of"], scope)[:DRAFT_SHOW_TERMS],
                    "memories": oldest_first(node["ids"])})
    return out


def _render(nodes: List[Dict[str, Any]], unplaced: List[Dict[str, Any]], rows: Dict[str, sqlite3.Row],
            active: int, max_id: str, drafted_at: str) -> str:
    lines = [
        "# Memory tree draft (SIMP-L3-032). Edit names, descriptions and placement, then:",
        "#   simplex memory tree apply <this file> --dry-run",
        "# Every node needs a description before apply. A memory may be listed under several nodes.",
        f"version: {DRAFT_VERSION}",
        f"drafted_at: {_q(drafted_at)}",
        f"active_memories: {active}",
        f"max_entry_id: {_q(max_id)}",
        "nodes:" if nodes else "nodes: []",
    ]
    for node in nodes:
        lines += [f"  - path: {_q(node['path'])}",
                  f"    name: {_q(node['name'])}",
                  '    description: ""',
                  f"    seed: {_q(node['seed'])}",
                  f"    terms: {_q(', '.join(node['terms']))}",
                  "    memories:" if node["memories"] else "    memories: []"]
        for mid in node["memories"]:
            r = rows[mid]
            lines.append(f"      - {mid}   # [{r['type']} {r['importance']}] {_head(r['content'])}")
    lines.append("unplaced:" if unplaced else "unplaced: []")
    for item in unplaced:
        lines += [f"  - id: {_q(item['id'])}", f"    reason: {_q(item['reason'])}"]
    return "\n".join(lines) + "\n"


def draft(out_path: Optional[Path] = None, join: float = DRAFT_JOIN) -> Dict[str, Any]:
    """Write a draft tree file placing every active memory under one node
    (see the module docstring). Reads memory.db and the ticket DBs read-only;
    writes only the file. Refused when the tree already has a node below a
    scope root."""
    db_path = Path(memory_db.DB_PATH)
    if not _has_memory_files():
        return {"success": False, "error": f"no memory database at {db_path}"}
    conn = _memory_conn()
    try:
        existing = _tree_node_count(conn)
        if existing:
            return {"success": False,
                    "error": (f"the tree already has {existing} node(s); draft is for an empty tree — "
                              f"use simplex memory tree show")}
        rows = conn.execute("SELECT id, type, importance, content, scope, tags, embedding, expires_at "
                            "FROM memory_entries WHERE is_active = 1 ORDER BY rowid").fetchall()
        # The newest memory when drafted ("" with none): apply reads what came after it (_written_after).
        newest = conn.execute("SELECT id FROM memory_entries ORDER BY rowid DESC LIMIT 1").fetchone()
        max_id = newest[0] if newest else ""
    finally:
        conn.close()

    scopes = memory_tree.known_scopes()
    vectors = _vectors(rows)
    by_scope: Dict[str, List[sqlite3.Row]] = {}
    unplaced = []
    for r in rows:
        scope = r["scope"] or memory_db.BRAIN_SCOPE
        if scope not in scopes:
            unplaced.append({"id": r["id"], "reason": f"scope '{scope}' is not a registered scope"})
            continue
        by_scope.setdefault(scope, []).append(r)

    subjects = _Subjects()
    try:
        subject_of = {r["id"]: _memory_subject(_tickets_of(r["tags"]), subjects) for r in rows}
    finally:
        subjects.close()

    scorer = _TermScorer(rows)
    try:
        nodes = []
        for scope in sorted(by_scope):
            nodes += _draft_scope(scope, by_scope[scope], subject_of, vectors, join, scorer)
    finally:
        scorer.close()
    nodes.sort(key=lambda n: n["path"].split("/"))

    drafted_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if out_path is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
        copy = memory_db.copy_in_use()     # on a copy (--db) the draft goes beside it (SIMP-D1-098), into a folder copy
        out_path = (memory_tree.memory_home() if copy is not None else MEMORY_DIR) / f"memory_tree_draft-{stamp}.yaml"
    out_path = Path(out_path)
    refused = memory_db.live_store_refusal(out_path)      # every live memory store, either layout (SIMP-D1-180)
    if refused:
        return {"success": False, "error": f"--out {out_path} {refused}; the draft goes to another file"}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = _render(nodes, unplaced, {r["id"]: r for r in rows}, len(rows), max_id, drafted_at)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    placed = len({m for n in nodes for m in n["memories"]})
    return {"success": True, "path": str(out_path), "nodes": len(nodes), "placed": placed,
            "active": len(rows), "unplaced": unplaced}


# --- apply ------------------------------------------------------------------

def _load(path: Path) -> Tuple[Optional[dict], List[str]]:
    import yaml
    try:
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except OSError as e:
        return None, [f"cannot read {path}: {e}"]
    except yaml.YAMLError as e:
        return None, [f"{path} is not valid YAML: {' '.join(str(e).split())}"]
    if not isinstance(data, dict):
        return None, ["the file is not a mapping (version, nodes, unplaced)"]
    errors = []
    if data.get("version") != DRAFT_VERSION:
        errors.append(f"version is {data.get('version')!r}, expected {DRAFT_VERSION}")
    nodes = data.get("nodes")
    if not isinstance(nodes, list):
        errors.append("'nodes' is not a list")
    return data, errors


def _check_ids(where: str, memories, path: str, scope: Optional[str], keep: bool, entries: dict,
               conn, errors: List[str]) -> List[str]:
    """The usable ids of one node's `memories`, as stored text ids (a draft
    from before v7 lists old integer ids: memory_db's resolver maps them);
    every problem appended to
    `errors`: not an id, unknown, inactive, or refused by the scope rule (R8) —
    memory_tree.check_link for a node already in the tree (`keep`), the same
    rule against `scope` for a new one; no scope check when `scope` is None
    (the path names no scope)."""
    if memories is None:
        memories = []
    if not isinstance(memories, list):
        errors.append(f"{where}: memories is not a list")
        return []
    ids = []
    for given in memories:
        if isinstance(given, bool) or not isinstance(given, (int, str)):
            errors.append(f"{where}: {given!r} is not a memory id")
            continue
        mid = memory_db._resolve_on(conn, given)
        entry = entries.get(mid)
        if entry is None:
            errors.append(f"{where}: memory {given} does not exist")
            continue
        if not entry["is_active"]:
            errors.append(f"{where}: memory {mid} is inactive (retired or superseded)")
            continue
        entry_scope = entry["scope"] or memory_db.BRAIN_SCOPE
        if keep:
            error = memory_tree.check_link(entry_scope, path, conn=conn)
        elif scope is not None and entry_scope != scope:
            error = (f"refused: the memory's scope is {entry_scope}, {path} is in scope {scope}; "
                     f"a memory links under its own scope's nodes only")
        else:
            error = None
        if error:
            errors.append(f"{where}: memory {mid}: {error}")
        elif mid not in ids:
            ids.append(mid)
    return ids


def _check(data: dict, conn) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Phase 1: every problem in the file (nothing is written). Returns the
    usable nodes [{path, name, description, memories, keep}] and the errors."""
    errors: List[str] = []
    db_nodes = {r["path"]: r for r in conn.execute("SELECT path, scope, parent_path, name, is_active "
                                                   "FROM memory_nodes")}
    entries = {r["id"]: r for r in conn.execute("SELECT id, scope, is_active FROM memory_entries")}
    # The sibling rule runs on an in-memory copy of the active nodes, the file's
    # nodes added one by one, so file-vs-DB and file-vs-file pairs both go
    # through memory_tree's own check.
    siblings = connect_db(":memory:")
    siblings.row_factory = sqlite3.Row
    siblings.execute("CREATE TABLE memory_nodes (path TEXT, parent_path TEXT, name TEXT, is_active INTEGER)")
    siblings.executemany("INSERT INTO memory_nodes VALUES (?, ?, ?, 1)",
                         [(r["path"], r["parent_path"], r["name"]) for r in db_nodes.values() if r["is_active"]])
    seen: Dict[str, int] = {}
    empty: List[str] = []
    nodes = []
    for n, raw in enumerate(data.get("nodes") or [], 1):
        where = f"node {n}"
        if not isinstance(raw, dict):
            errors.append(f"{where} is not a mapping")
            continue
        missing = [k for k in ("path", "name", "description", "memories") if k not in raw]
        path = str(raw.get("path") or "").strip().strip("/")
        segments, broken = None, None
        if missing:
            where = f"{where} ({raw.get('path', 'no path')})"
            broken = f"{where} lacks {', '.join(missing)}"
        else:
            where = f"node {n} ({path})"
            segments, error = memory_tree.parse_path(path)
            if error:
                broken = f"{where}: {error}"
            elif len(segments) == 1:
                broken = f"{where}: a scope root is created implicitly; list only nodes below it"
            elif path in seen:
                broken = f"{where}: path listed twice (also node {seen[path]})"
        if broken:
            # The node is refused, but its ids are still checked in this pass:
            # against the path's scope when its first segment names one.
            errors.append(broken)
            head = path.split("/", 1)[0]
            _check_ids(where, raw.get("memories"), path, head if head in memory_tree.known_scopes() else None,
                       False, entries, conn, errors)
            continue
        seen[path] = n
        name = str(raw["name"] or "").strip() or memory_tree._default_name(path)
        description = str(raw["description"] or "").strip()
        if not description:
            empty.append(path)
        in_db = db_nodes.get(path)
        keep = bool(in_db and in_db["is_active"])
        if in_db is not None and not keep:
            errors.append(f"{where}: exists deactivated (merged) in the tree; choose another path")
        parent = "/".join(segments[:-1])
        if len(segments) > 2 and parent not in seen:
            parent_row = db_nodes.get(parent)
            if parent_row is None or not parent_row["is_active"]:
                later = any(str((x or {}).get("path", "")).strip().strip("/") == parent
                            for x in data["nodes"][n:] if isinstance(x, dict))
                errors.append(f"{where}: parent {parent} " + ("is listed after it" if later else
                              "is neither in the file nor an active node in the tree"))
        if not keep:
            similar = memory_tree._similar_sibling(siblings, parent, path, name)
            if similar:
                sib, ratio = similar
                errors.append(f"{where}: \"{name}\" is too similar to sibling {sib['path']} "
                              f"(\"{sib['name']}\", similarity {ratio:.2f})")
            siblings.execute("INSERT INTO memory_nodes VALUES (?, ?, ?, 1)", (path, parent, name))
        ids = _check_ids(where, raw["memories"], path, segments[0], keep, entries, conn, errors)
        nodes.append({"path": path, "name": name, "description": description, "memories": ids, "keep": keep})
    siblings.close()
    if empty:
        errors.append(f"{len(empty)} node(s) have no description: {', '.join(empty)}")
    return nodes, errors


def _written_after(conn, newest) -> Optional[set]:
    """Ids of the memories written after a draft whose newest memory was
    `newest` (its max_entry_id): a text id -> the rows after it in rowid
    order; "" (drafted on an empty database) -> every row; an integer (a
    draft from before v7, its largest id) -> the rows with a larger old id
    or none (minted since v7). None when that cannot be told (no key, or
    the newest row is gone)."""
    if isinstance(newest, bool) or not isinstance(newest, (int, str)):
        return None
    if isinstance(newest, int):
        sql, params = "SELECT id FROM memory_entries WHERE old_id IS NULL OR old_id > ?", (newest,)
    elif newest == "":
        sql, params = "SELECT id FROM memory_entries", ()
    else:
        row = conn.execute("SELECT rowid FROM memory_entries WHERE id = ?", (newest,)).fetchone()
        if row is None:
            return None
        sql, params = "SELECT id FROM memory_entries WHERE rowid > ?", (row[0],)
    return {r[0] for r in conn.execute(sql, params)}


def _unplaced(conn, placed: set, data: dict) -> Tuple[List[str], List[Dict[str, Any]]]:
    """(active ids, [{id, reason}] for every active memory not in `placed`)."""
    active = [r[0] for r in conn.execute("SELECT id FROM memory_entries WHERE is_active = 1 ORDER BY rowid")]
    given = {}
    for item in data.get("unplaced") or []:
        if isinstance(item, dict) and isinstance(item.get("id"), (int, str)) and item.get("reason"):
            mid = memory_db._resolve_on(conn, item["id"])
            if mid is not None:
                given[mid] = str(item["reason"])
    after = _written_after(conn, data.get("max_entry_id"))
    out = []
    for mid in active:
        if mid in placed:
            continue
        if mid in given:
            reason = given[mid]
        elif after is not None and mid in after:
            reason = "not in the draft file (written after the draft)"
        else:
            reason = "not listed under any node"
        out.append({"id": mid, "reason": reason})
    return active, out


def _linked(conn) -> set:
    """Active memories already linked under an active node."""
    return {r[0] for r in conn.execute(
        "SELECT DISTINCT l.entry_id FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
        "JOIN memory_entries e ON e.id = l.entry_id WHERE n.is_active = 1 AND e.is_active = 1")}


def apply(path, dry_run: bool = False) -> Dict[str, Any]:
    """Check the draft file whole (phase 1, nothing written; every problem is
    listed), then — unless dry_run — back up every database (under
    memory_db.use_db only the copy), add the nodes in file order (an active
    node already at a path is kept) and link the memories in bulk with source
    'backfill'. memory_entries is never written."""
    path = Path(path)
    data, errors = _load(path)
    if data is None or errors:
        return {"success": False, "path": str(path), "errors": errors,
                "error": f"{len(errors)} problem(s) in {path}"}
    if dry_run:
        # A dry run writes nothing: read-only, so no migration and no WAL switch.
        db_path = Path(memory_db.DB_PATH)
        if not _has_memory_files():
            return {"success": False, "path": str(path), "error": f"no memory database at {db_path}"}
        conn = _memory_conn()
        absent = [t for t in TREE_TABLES if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone() is None]
        if absent:
            conn.close()
            return {"success": False, "path": str(path),
                    "error": (f"{db_path} has no memory tree tables ({', '.join(absent)}): the database must be "
                              f"at migration v6 — run any simplex memory command once, then the dry run")}
        if "old_id" not in {r[1] for r in conn.execute("PRAGMA table_info(memory_entries)")}:
            conn.close()
            return {"success": False, "path": str(path),
                    "error": (f"{db_path} still has integer memory ids: the database must be at migration v7 "
                              f"(text ids) — run any simplex memory command once, then the dry run")}
    else:
        conn = _memory_conn(write=True)
    try:
        nodes, errors = _check(data, conn)
        if errors:
            return {"success": False, "path": str(path), "errors": errors,
                    "error": f"{len(errors)} problem(s) in {path}"}
        placed = {m for n in nodes for m in n["memories"]} | _linked(conn)
        active, unplaced = _unplaced(conn, placed, data)
    finally:
        conn.close()
    plan = [{"path": n["path"], "name": n["name"], "status": "keep" if n["keep"] else "add",
             "memories": len(n["memories"])} for n in nodes]
    result = {"success": True, "path": str(path), "dry_run": dry_run, "nodes": plan,
              "placed": len(active) - len(unplaced), "active": len(active), "unplaced": unplaced}
    if dry_run:
        return result

    try:
        copy = memory_db.copy_in_use()
        if copy is None:
            backup = backup_db.backup_all()
        elif Path(copy).is_dir():
            # A folder copy of the stores (SIMP-D1-180): each file to a sibling folder.
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
            backup = copy.with_name(f"{copy.name}.pre-apply-{stamp}")
            for store in sorted(Path(copy).glob("*.db")):
                backup_db.backup_one(store, backup / store.name)
        else:
            # On a copy (--db) only that file is backed up, to a sibling; the
            # live databases are not this run's to copy (SIMP-D1-098).
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
            backup = copy.with_name(f"{copy.stem}.pre-apply-{stamp}.db")
            backup_db.backup_one(copy, backup)
    except Exception as e:
        return {"success": False, "path": str(path), "error": f"backup failed, nothing written: {e}"}
    result["backup"] = str(backup)
    done = []
    for node, step in zip(nodes, plan):
        if node["keep"]:
            step["status"] = "kept"
        else:
            added = memory_tree.add_node(node["path"], description=node["description"], name=node["name"])
            if not added["success"]:
                return {"success": False, "path": str(path), "backup": str(backup), "nodes": done,
                        "error": (f"node {node['path']}: {added['error']} — stopped after {len(done)} node(s) "
                                  f"(backup {backup}); re-run apply to complete")}
            step["status"] = "added"
            step["embedding"] = added["embedding"]
        done.append(step)
    pairs = [(mid, n["path"]) for n in nodes for mid in n["memories"]]
    links = memory_tree.link_many(pairs, source="backfill")
    if not links["success"]:
        return {"success": False, "path": str(path), "backup": str(backup), "nodes": done,
                "error": f"{links['error']} (backup {backup})"}
    result["links"] = links
    for step in done:
        step["keywords"] = len(memory_tree.keywords(step["path"]).get("keywords", []))
    conn = _memory_conn(write=True)
    try:
        active, unplaced = _unplaced(conn, _linked(conn), data)
    finally:
        conn.close()
    refused = {r["entry_id"]: r["error"] for r in links["refusals"]}
    for item in unplaced:
        if item["id"] in refused:
            item["reason"] = f"link refused: {refused[item['id']]}"
    result.update(placed=len(active) - len(unplaced), active=len(active), unplaced=unplaced)
    return result


# --- addressed tree (SIMP-D1-161) -------------------------------------------
#
# A second way to build the tree, on a copy only, for the recall benchmark: a
# node is the address a memory came from (scope / subject / ticket), not a
# cluster of alike meaning. Rulings R1-R4 (memory #517): a parent's member
# terms aggregate its subtree (R1); a ticket is looked up where its prefix
# routes, a ticket not found still gets a node (R2); the path sits under the
# memory's own scope (R3); a copy that already holds a tree is refused (R4).
# A ticket subject that slugs to the unsorted node's own slug gets SUBJECT_UNSORTED
# instead, so its tickets never merge into the node the walk never lights.

SUBJECT_UNSORTED = f"{UNSORTED}-subject"
HALF_BUILT = "start again from a fresh copy of memory.db"

def _ticket_address(scope: str, ticket_id: str, tickets: _Subjects
                    ) -> List[Tuple[str, str, Optional[str]]]:
    """The nodes from the scope root down to the ticket's node, each
    (path, name, description): <scope>/<subject>/<ticket> when the ticket has
    a subject, <scope>/<epic>/<ticket> when it has an epic only, else
    <scope>/<ticket>. A ticket that is itself an epic sits at <scope>/<ticket>,
    the same node its children hang under. A subject slugged 'unsorted' becomes
    SUBJECT_UNSORTED."""
    facts = tickets.ticket(ticket_id)
    leaf = slugify(ticket_id)
    title = (facts or {}).get("title") or None
    subject = slugify((facts or {}).get("subject") or "")
    if subject == UNSORTED:
        subject = SUBJECT_UNSORTED
    epic = (facts or {}).get("epic") or ""
    if subject:
        return [(f"{scope}/{subject}", subject, None), (f"{scope}/{subject}/{leaf}", ticket_id, title)]
    if epic and slugify(epic) and slugify(epic) != leaf:
        epic_title = (tickets.ticket(epic) or {}).get("title") or None
        top = f"{scope}/{slugify(epic)}"
        return [(top, epic, epic_title), (f"{top}/{leaf}", ticket_id, title)]
    return [(f"{scope}/{leaf}", ticket_id, title)]


def build_addressed(db_path) -> Dict[str, Any]:
    """Build the addressed tree on `db_path`, a copy of memory.db (the live
    database is refused, as `--db` refuses it, and so is a copy that already
    holds a tree, R4). Every active memory links (source 'backfill') under
    the node of each ticket id in its tags, or under '<scope>/unsorted' when
    it has none; nodes come from memory_tree.add_node (allow_similar: the
    addresses are unique by construction), then every created node's member
    keywords are rebuilt over its subtree, children first (R1). Ticket DBs
    are read only. A memory of an unregistered scope is left out and listed
    under `unplaced`."""
    db_path = Path(db_path)
    with contextlib.ExitStack() as stack:
        try:
            stack.enter_context(memory_db.use_db(db_path))
        except ValueError as e:
            return {"success": False, "error": str(e)}
        return _build_addressed(db_path)


def _build_addressed(db_path: Path) -> Dict[str, Any]:
    conn = _memory_conn()
    try:
        existing = _tree_node_count(conn)
    finally:
        conn.close()
    if existing:
        return {"success": False,
                "error": (f"{db_path} already holds a tree ({existing} node(s) below a scope root); "
                          f"start from a copy with no tree (a copy a failed build left half-built is refused "
                          f"too: {HALF_BUILT})")}
    conn = _memory_conn(write=True)      # migrates the copy to the tree tables
    try:
        rows = conn.execute("SELECT id, scope, tags FROM memory_entries WHERE is_active = 1 "
                            "ORDER BY rowid").fetchall()
    finally:
        conn.close()

    scopes = memory_tree.known_scopes()
    nodes: Dict[str, Tuple[str, Optional[str]]] = {}     # path -> (name, description); the first wins
    pairs: List[Tuple[str, str]] = []
    unplaced, not_found = [], set()
    tickets = _Subjects()
    try:
        for r in rows:
            scope = r["scope"] or memory_db.BRAIN_SCOPE
            if scope not in scopes:
                unplaced.append({"id": r["id"], "reason": f"scope '{scope}' is not a registered scope"})
                continue
            ids = list(dict.fromkeys(_tickets_of(r["tags"])))
            if not ids:
                path = f"{scope}/{UNSORTED}"
                nodes.setdefault(path, (UNSORTED, memory_tree.UNSORTED_DESCRIPTION))
                pairs.append((r["id"], path))
                continue
            for ticket_id in ids:
                if tickets.ticket(ticket_id) is None:
                    not_found.add(ticket_id)
                address = _ticket_address(scope, ticket_id, tickets)
                for path, name, description in address:
                    nodes.setdefault(path, (name, description))
                pairs.append((r["id"], address[-1][0]))
    finally:
        tickets.close()

    created = []
    for path in sorted(nodes, key=lambda p: (p.count("/"), p)):     # parents first
        name, description = nodes[path]
        added = memory_tree.add_node(path, description=description, name=name, allow_similar=True)
        if not added["success"]:
            return {"success": False,
                    "error": (f"node {path}: {added['error']} (stopped after {len(created)} node(s)); {db_path} "
                              f"is now half-built and will be refused: {HALF_BUILT}")}
        created.append(path)
    links = memory_tree.link_many(pairs, source="backfill")
    if not links["success"]:
        return {"success": False, "error": (f"{links['error']}; {db_path} is now half-built and will be refused: "
                                            f"{HALF_BUILT}")}
    # Node ids are per store (SIMP-D1-180): each store's created nodes rebuilt on its own connection.
    by_store: Dict[Path, List[str]] = {}
    for path in created:
        by_store.setdefault(Path(memory_db.node_store(path)), []).append(path)
    for paths in by_store.values():
        conn = memory_db.get_connection(memory_tree._scope_of(paths[0]))
        try:
            ids = {r["path"]: r["id"] for r in conn.execute("SELECT id, path FROM memory_nodes")}
            for path in sorted(paths, key=lambda p: (-p.count("/"), ids[p])):     # children before parents
                memory_tree.rebuild_keywords(ids[path], conn=conn, descendants=True)
            conn.commit()
        finally:
            conn.close()

    refused = {(x["entry_id"], x["path"]) for x in links["refusals"]}
    linked = [(mid, path) for mid, path in pairs if (mid, path) not in refused]
    per_scope: Dict[str, Dict[str, Any]] = {}
    for path in nodes:
        per_scope.setdefault(path.split("/", 1)[0], {"nodes": 0, "memories": set(), "unsorted": set()})["nodes"] += 1
    ticketed, unsorted = set(), set()
    for mid, path in linked:
        scope = per_scope[path.split("/", 1)[0]]
        scope["memories"].add(mid)
        if memory_tree.is_unsorted(path):
            scope["unsorted"].add(mid)
            unsorted.add(mid)
        else:
            ticketed.add(mid)
    return {"success": True, "path": str(db_path), "nodes": len(created), "ticketed": len(ticketed),
            "unsorted": len(unsorted), "active": len(rows), "links": len(linked),
            "scopes": {s: {"nodes": v["nodes"], "memories": len(v["memories"]), "unsorted": len(v["unsorted"])}
                       for s, v in sorted(per_scope.items())},
            "not_found": sorted(not_found), "refusals": links["refusals"], "unplaced": unplaced}


# --- maintain (SIMP-D1-147) -------------------------------------------------
#
# The weekly upkeep, run inside memory_sweep.py (R2) and by `simplex memory tree
# maintain`: build the first tree once TREE_BUILD_READY, file every memory left
# unplaced through memory_tree.file_auto (R3, the one filing rule), and grow new
# level-1 nodes out of each scope's unsorted node. Links use the existing
# sources (R1). Each step is guarded: one that fails is reported in `errors`
# and the others still run; maintain never raises.

# Read as "the first build <reason>", the words doctor uses for an unbuilt tree.
WAITING_REASON = "is switched off (memory_tree.TREE_BUILD_READY)"
AUTO_DESCRIPTION = "Memories about {terms}."     # an automatic node's description, from its terms
AUTO_DESCRIPTION_EMPTY = "Memories grouped by the weekly memory tree upkeep."
# The upkeep adds no group on its own (SIMP-L3-090, user decision 2026-12-07): its names come from
# word statistics ('ai-infra/count-stage') and every later write would have to choose among them. The
# grow step only reports the groups of alike memories waiting in unsorted ("waiting"); an agent
# proposes a name to the user and adds the group on their word. True restores the old behaviour.
GROW_ADDS_NODES = False


def _auto_description(terms: List[str], unsorted: bool = False) -> str:
    """The description of a node the upkeep makes (the draft leaves it for a
    reviewer; apply refuses a node without one)."""
    if unsorted:
        return memory_tree.UNSORTED_DESCRIPTION
    return AUTO_DESCRIPTION.format(terms=", ".join(terms)) if terms else AUTO_DESCRIPTION_EMPTY


def _describe(path: Path) -> None:
    """Fill every empty description of a draft file in place, from the node's
    terms (unsorted: memory_tree.UNSORTED_DESCRIPTION)."""
    import yaml
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    nodes = list((yaml.safe_load(text) or {}).get("nodes") or [])
    lines, k = [], 0
    for line in text.split("\n"):
        if line == '    description: ""' and k < len(nodes):
            node = nodes[k]
            k += 1
            terms = [t.strip() for t in str(node.get("terms") or "").split(",") if t.strip()]
            line = f"    description: {_q(_auto_description(terms, node.get('seed') == UNSORTED))}"
        lines.append(line)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))


def _active_count(conn) -> int:
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_entries'").fetchone() is None:
        return 0
    return conn.execute("SELECT COUNT(*) FROM memory_entries WHERE is_active = 1").fetchone()[0]


def tree_state_path() -> Path:
    """memory_tree.tree_state_path(): the upkeep's state file beside memory.db."""
    return memory_tree.tree_state_path()


def load_tree_state() -> Dict[str, Any]:
    """memory_tree.load_tree_state(): {} when missing or unreadable."""
    return memory_tree.load_tree_state()


def _save_tree_state(state: Dict[str, Any]) -> None:
    path = tree_state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(state, indent=2) + "\n")


def _set_build(build: Optional[Dict[str, Any]]) -> None:
    state = load_tree_state()
    if build is None:
        state.pop("build", None)
    else:
        state["build"] = build
    _save_tree_state(state)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _apply_error(applied: Dict[str, Any]) -> str:
    details = applied.get("errors") or []
    return f"build: {applied['error']}" + (f" ({'; '.join(details[:3])})" if details else "")


def _build_done(dry_run: bool, result: Dict[str, Any], applied: Dict[str, Any], draft_path: str) -> None:
    result["build"] = "built"
    result["nodes"] = len(applied["nodes"])
    result["placed"] = applied["placed"]
    if not dry_run:
        result["draft"] = draft_path
        result["backup"] = applied.get("backup")


_NODE_LINE = re.compile(r'^  - path: (".*")$')
# A member line: '      - ALPH-M-D1-012   # ...', or '      - 12   # ...' in a draft from before v7.
_MEMBER_LINE = re.compile(r"^      - ([A-Z0-9]+-M-[A-Z0-9]+-\d+|\d+)(?=\s|$)", re.IGNORECASE)


def _refresh_draft(src: Path, dst: Path, conn) -> Tuple[List[str], List[str]]:
    """Copy a recorded draft to `dst` (it may be `src`) without what apply
    would now refuse: a node whose scope projects.yaml no longer registers
    (with its memories), and the ids of memories retired, superseded or
    deleted since it was drafted, or whose scope no longer fits their node
    (R8). Returns (ids dropped, as stored text ids where they resolve, node
    paths dropped). A memory written since
    is not in it; the file step files it once the build is complete."""
    entries = {r["id"]: r for r in conn.execute("SELECT id, scope, is_active FROM memory_entries")}
    known = set(memory_tree.known_scopes())
    lines, dropped, gone_nodes, scope, skipping = [], [], [], None, False
    for line in Path(src).read_text(encoding="utf-8").split("\n"):
        node = _NODE_LINE.match(line)
        if node:
            path = json.loads(node.group(1))
            scope = path.split("/", 1)[0]
            skipping = scope not in known
            if skipping:
                gone_nodes.append(path)
                continue
        elif line.startswith("unplaced:"):
            scope, skipping = None, False
        elif skipping and line.startswith("    "):
            member = _MEMBER_LINE.match(line)
            if member:
                dropped.append(memory_db._resolve_on(conn, member.group(1)) or member.group(1))
            continue
        member = _MEMBER_LINE.match(line) if scope is not None else None
        if member:
            mid = memory_db._resolve_on(conn, member.group(1))
            entry = entries.get(mid)
            if entry is None or not entry["is_active"] or (entry["scope"] or memory_db.BRAIN_SCOPE) != scope:
                dropped.append(mid or member.group(1))
                continue
        lines.append(line)
    if not any(_NODE_LINE.match(line) for line in lines):
        lines = ["nodes: []" if line == "nodes:" else line for line in lines]
    with open(dst, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    return sorted(set(dropped)), gone_nodes


def _discard_build(build: Dict[str, Any]) -> None:
    """Forget a first build that cannot be finished: its record and its draft."""
    if build.get("draft"):
        Path(str(build["draft"])).unlink(missing_ok=True)
    _set_build(None)


def _resume_build(dry_run: bool, result: Dict[str, Any], build: Dict[str, Any], nodes: int) -> bool:
    """Finish a first build that stopped partway: its recorded draft, brought
    up to date with memory.db (_refresh_draft), applied again (apply keeps the
    nodes already added). When it still cannot be applied: with nodes in the
    tree it stays in progress (the reason in errors); with none beyond the
    roots, nothing of it was written, so it is discarded and a fresh build
    starts in the same run (the reason in "restarted"). True once the tree is
    built, so the file and grow steps may run."""
    result["resumed"] = True
    draft_path = str(build.get("draft") or "")
    result["draft"] = draft_path or None
    if not draft_path or not Path(draft_path).is_file():
        reason = f"the interrupted build's draft {draft_path or '(none recorded)'} is gone"
        applied = {"success": False, "error": reason}
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "draft.yaml" if dry_run else Path(draft_path)
            conn = _memory_conn()
            try:
                result["dropped"], result["dropped_nodes"] = _refresh_draft(Path(draft_path), target, conn)
            finally:
                conn.close()
            applied = apply(target, dry_run=dry_run)
    if applied["success"]:
        _build_done(dry_run, result, applied, draft_path)
        if not dry_run:
            _set_build(dict(build, status="complete", finished_at=_now()))
        return not dry_run
    if nodes:
        result["build"] = "error"
        result["errors"].append(_apply_error(applied))
        return False
    result["restarted"] = _apply_error(applied)[len("build: "):]
    result["resumed"] = False
    result["draft"] = None
    result.pop("dropped", None)
    result.pop("dropped_nodes", None)
    if not dry_run:
        _discard_build(build)
    if not memory_tree.TREE_BUILD_READY:
        result["build"] = "waiting"
        result["reason"] = WAITING_REASON
        return False
    return _fresh_build(dry_run, result)


def _build_step(dry_run: bool, result: Dict[str, Any]) -> bool:
    """Build the tree when it has no node below a scope root and memory.db has
    active memories (_fresh_build). A build that stopped partway is resumed
    first (_resume_build); until it completes the tree counts as unbuilt.
    True when the tree is built afterwards, so the file and grow steps may
    run."""
    if not _has_memory_files():
        result["build"] = "empty"
        return False
    build = load_tree_state().get("build") or {}
    conn = _memory_conn()
    try:
        active = _active_count(conn)
        nodes = _tree_node_count(conn)
    finally:
        conn.close()
    result["active"] = active
    if build.get("status") == "in_progress":
        return _resume_build(dry_run, result, build, nodes)
    if nodes:
        result["build"] = "exists"
        return True
    if not active:
        result["build"] = "empty"
        return False
    if not memory_tree.TREE_BUILD_READY:
        result["build"] = "waiting"
        result["reason"] = WAITING_REASON
        return False
    return _fresh_build(dry_run, result)


def _fresh_build(dry_run: bool, result: Dict[str, Any]) -> bool:
    """Draft (beside memory.db), fill the descriptions, record the build as
    in progress, apply (which checks, backs up and only adds), record it
    complete. A refusal that wrote nothing removes its draft and its record
    (the next upkeep drafts afresh). A dry run drafts into a temp folder and
    applies with dry_run."""
    if dry_run:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            drafted = draft(Path(tmp) / "memory_tree_draft.yaml")
            applied = drafted
            if drafted["success"]:
                _describe(Path(drafted["path"]))
                applied = apply(drafted["path"], dry_run=True)
        if not applied["success"]:
            result["build"] = "error"
            result["errors"].append(_apply_error(applied))
            return False
        _build_done(True, result, applied, drafted["path"])
        return False
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    drafted = draft(memory_tree.memory_home() / f"memory_tree_draft-{stamp}.yaml")
    if not drafted["success"]:
        result["build"] = "error"
        result["errors"].append(_apply_error(drafted))
        return False
    _describe(Path(drafted["path"]))
    record = {"draft": drafted["path"], "status": "in_progress", "started_at": _now()}
    _set_build(record)            # before apply: a build cut short is resumed next time
    applied = apply(drafted["path"])
    if not applied["success"]:
        result["build"] = "error"
        result["errors"].append(_apply_error(applied))
        conn = _memory_conn()
        try:
            wrote = _tree_node_count(conn) > 0
        finally:
            conn.close()
        if not wrote:             # refused before writing: no draft left behind, no build to resume
            Path(drafted["path"]).unlink(missing_ok=True)
            _set_build(None)
        else:
            result["draft"] = drafted["path"]
        return False
    _build_done(False, result, applied, drafted["path"])
    _set_build(dict(record, status="complete", finished_at=_now()))
    return True


def _file_step(dry_run: bool, result: Dict[str, Any]) -> None:
    """Every active memory linked under no active node goes through
    memory_tree.file_auto (R3). A memory whose scope is not a registered
    scope (a project removed from projects.yaml) cannot be filed: it is
    counted under 'unregistered', by scope."""
    conn = _memory_conn()
    try:
        rows = conn.execute(
            "SELECT e.id, e.content, e.scope FROM memory_entries e WHERE e.is_active = 1 AND NOT EXISTS "
            "(SELECT 1 FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
            "WHERE l.entry_id = e.id AND n.is_active = 1) ORDER BY e.rowid").fetchall()
    finally:
        conn.close()
    known = set(memory_tree.known_scopes())
    filable = []
    for r in rows:
        scope = r["scope"] or memory_db.BRAIN_SCOPE
        if scope in known:
            filable.append(r)
        else:
            result["unregistered"][scope] = result["unregistered"].get(scope, 0) + 1
    if dry_run:
        result["filed"] = len(filable)
        return
    for r in filable:
        # The memory's own scope only (the rule of every write since SIMP-D1-180).
        scope = r["scope"] or memory_db.BRAIN_SCOPE
        if memory_tree.file_auto(r["id"], r["content"] or "", scope, scopes=[scope]) is None:
            result["unfiled"] += 1
        else:
            result["filed"] += 1


def _grow_slugs(terms: List[str], siblings: _Siblings, parent: str) -> List[Tuple[str, bool]]:
    """The slugs a grown node tries, in order, as (slug, allow_similar): the
    draft's term pairs (_slug_candidates), then the first 3 and 4 terms, each
    kept only when it clears memory_tree's sibling rule; last the first pair
    with the first free '-2', '-3' suffix, added with allow_similar so that no
    group stays in unsorted for want of a name (SIMP-D1-147 R; the draft itself
    never uses a suffix, SIMP-D1-172)."""
    parts = _slug_parts(terms)
    candidates = _slug_candidates(parts)
    for n in (3, 4):
        longer = "-".join(parts[:n])
        if len(parts) >= n and longer not in candidates:
            candidates.append(longer)
    tries = [(slug, False) for slug in candidates if siblings.clears(parent, slug)]
    base = candidates[0]
    fallback = next(f"{base}-{n}" for n in range(2, siblings.count(parent) + 3) if siblings.free(parent, f"{base}-{n}"))
    return tries + [(fallback, True)]


def _grow_step(dry_run: bool, result: Dict[str, Any]) -> None:
    """Cluster each scope's unsorted node's members (cluster() at DRAFT_JOIN
    over their stored embeddings). Each group of DRAFT_MIN_CHILD or more is
    reported in result["waiting"] as {"scope", "memories": [ids], "terms"}
    and nothing is written: no node is added and no memory moves
    (GROW_ADDS_NODES False, SIMP-L3-090). With GROW_ADDS_NODES True such a
    group becomes
    a new level-1 node named as the draft names one, and its members move
    there with the source their unsorted link had. Memories with no embedding
    stay. The unsorted node of a scope projects.yaml no longer registers is
    left as it is (no node can be added there), named in "skipped_unsorted"."""
    conn = _memory_conn()
    try:
        known = set(memory_tree.known_scopes())
        holders = []
        for r in conn.execute("SELECT id, path, scope FROM memory_nodes WHERE is_active = 1 "
                              "AND parent_path IS NOT NULL ORDER BY path"):
            if not memory_tree.is_unsorted(r["path"]):
                continue
            if r["scope"] in known:
                holders.append(r)
            else:
                result["skipped_unsorted"].append(r["path"])
        if not holders:
            return
        everyone = conn.execute("SELECT id, content, scope, expires_at FROM memory_entries "
                                "WHERE is_active = 1 ORDER BY rowid").fetchall()
        plans = []
        for holder in holders:
            members = conn.execute(
                "SELECT e.id, e.embedding, l.source FROM memory_node_links l "
                "JOIN memory_entries e ON e.id = l.entry_id WHERE l.node_id = ? AND e.is_active = 1 "
                "ORDER BY e.rowid", (holder["id"],)).fetchall()
            vectors = _vectors(members)
            groups = [g for g in cluster(list(vectors), vectors, DRAFT_JOIN) if len(g) >= DRAFT_MIN_CHILD]
            if groups:
                siblings = conn.execute("SELECT path, parent_path, name, is_active FROM memory_nodes "
                                        "WHERE parent_path = ?", (holder["scope"],)).fetchall()
                plans.append((holder, groups, {m["id"]: m["source"] for m in members}, siblings))
    finally:
        conn.close()
    if not plans:
        return
    scorer = _TermScorer(everyone)
    try:
        for holder, groups, sources, existing in plans:
            scope = holder["scope"]
            siblings = _Siblings()
            siblings.conn.executemany("INSERT INTO memory_nodes VALUES (?, ?, ?, ?)",
                                      [(r["path"], r["parent_path"], r["name"], r["is_active"]) for r in existing])
            try:
                for group in groups:
                    terms = scorer.terms(group, scope)
                    if not GROW_ADDS_NODES:
                        result["waiting"].append({"scope": scope, "memories": list(group),
                                                  "terms": terms[:DRAFT_SHOW_TERMS]})
                        continue
                    tries = _grow_slugs(terms, siblings, scope)
                    if dry_run:
                        siblings.add(scope, tries[0][0])
                        result["grown"].append(f"{scope}/{tries[0][0]}")
                        result["moved"] += len(group)
                        continue
                    for slug, allow_similar in tries:
                        path = f"{scope}/{slug}"
                        added = memory_tree.add_node(path, description=_auto_description(terms[:DRAFT_SHOW_TERMS]),
                                                     name=memory_tree._default_name(path), allow_similar=allow_similar)
                        if added["success"] or not added.get("similar"):
                            break
                    if not added["success"]:
                        result["errors"].append(f"grow: {added['error']}")
                        continue
                    siblings.add(scope, slug)
                    result["grown"].append(path)
                    by_source: Dict[str, List[Tuple[str, str]]] = {}
                    for mid in group:
                        source = sources.get(mid)
                        by_source.setdefault(source if source in memory_tree.LINK_SOURCES else "write",
                                             []).append((mid, path))
                    linked = set()
                    for source, pairs in sorted(by_source.items()):
                        links = memory_tree.link_many(pairs, source=source)
                        if not links["success"]:
                            result["errors"].append(f"grow: {links['error']}")
                            continue
                        refused = {r["entry_id"] for r in links.get("refusals", [])}
                        for r in links.get("refusals", []):
                            result["errors"].append(f"grow: memory {r['entry_id']} under {path}: {r['error']}")
                        linked |= {mid for mid, _ in pairs if mid not in refused}
                    # Linked under the new node first, then out of unsorted: a
                    # failure on the way never leaves a memory with no place.
                    for mid in [m for m in group if m in linked]:
                        res = memory_tree.unlink(mid, holder["path"])
                        if res["success"]:
                            result["moved"] += 1
                        else:
                            result["errors"].append(f"grow: {res['error']}")
            finally:
                siblings.close()
    finally:
        scorer.close()


def _maintain_summary(result: Dict[str, Any]) -> str:
    dry = result["dry_run"]
    build = result["build"]
    if build == "empty":
        text = "no memories yet: nothing to build or file"
    elif build == "waiting":
        text = f"not built: {result.get('active', 0)} active memories; the first build {WAITING_REASON}"
    elif build == "error" and "filed" not in result.get("ran", ()):
        text = (f"first build incomplete (draft {result['draft']}): the next upkeep finishes it"
                if result.get("draft") else "not built")
        if result.get("restarted"):
            text += f" (started over: {result['restarted']})"
    else:
        parts = []
        if build == "built":
            verb = ("would finish the interrupted build:" if dry else "finished the interrupted build:") \
                if result.get("resumed") else ("would build" if dry else "built")
            parts.append(f"{verb} {result['nodes']} node(s), "
                         f"{result['placed']} of {result['active']} active memories placed"
                         + (f" (backup {result['backup']})" if result.get("backup") else "")
                         + (f", {len(result['dropped'])} id(s) no longer filable dropped from the draft"
                            if result.get("dropped") else "")
                         + (f", {len(result['dropped_nodes'])} node(s) of unregistered scope(s) dropped"
                            if result.get("dropped_nodes") else "")
                         + (f" (started over: {result['restarted']})" if result.get("restarted") else ""))
        if "filed" in result.get("ran", ()):
            unregistered = result["unregistered"]
            parts.append(f"{'would file' if dry else 'filed'} {result['filed']}"
                         + (f", {result['unfiled']} not filed" if result["unfiled"] else "")
                         + (f", {sum(unregistered.values())} in unregistered scope(s) ({', '.join(sorted(unregistered))})"
                            if unregistered else ""))
        if "grown" in result.get("ran", ()) and not GROW_ADDS_NODES:
            waiting: Dict[str, List[int]] = {}
            for group in result["waiting"]:
                waiting.setdefault(group["scope"], []).append(len(group["memories"]))
            parts.append(f"{len(result['waiting'])} group(s) of alike memories in unsorted wait for a name"
                         + (" (" + "; ".join(f"{scope}: {' + '.join(str(n) for n in sizes)} memories"
                                             for scope, sizes in sorted(waiting.items())) + ")" if waiting else "")
                         + (f" ({', '.join(result['skipped_unsorted'])} of unregistered scope(s) left as is)"
                            if result["skipped_unsorted"] else ""))
        elif "grown" in result.get("ran", ()):
            grown = result["grown"]
            parts.append(f"{'would grow' if dry else 'grew'} {len(grown)} node(s)"
                         + (f" ({', '.join(grown)})" if grown else "")
                         + f", {'would move' if dry else 'moved'} {result['moved']} from unsorted"
                         + (f" ({', '.join(result['skipped_unsorted'])} of unregistered scope(s) left as is)"
                            if result["skipped_unsorted"] else ""))
        text = "; ".join(parts) or "tree exists"
    errors = result["errors"]
    if errors:
        text += f"; {len(errors)} error(s): {errors[0]}" + (" ..." if len(errors) > 1 else "")
    if dry:
        text += " (dry run, nothing written)"
    return text


def maintain(dry_run: bool = False) -> Dict[str, Any]:
    """The weekly memory tree upkeep (SIMP-D1-147): build, file, grow (see
    above). dry_run computes and reports, writing nothing. Never raises.
    {"success", "dry_run", "build": "built"|"waiting"|"exists"|"empty"|"error",
     "filed", "unfiled", "unregistered": {scope: n}, "grown": [paths], "moved",
     "waiting": [{"scope", "memories": [ids], "terms"}] (the groups of alike
     memories in unsorted that wait for a name; "grown" and "moved" stay empty
     unless GROW_ADDS_NODES), "skipped_unsorted": [paths], "errors": [...], "summary"};
    a build adds "nodes", "placed" and (not a dry run) "draft" and "backup",
    a resumed build "resumed", "dropped" (ids taken out of its stale
    draft) and "dropped_nodes" (nodes of unregistered scopes), a build started over "restarted" (why), waiting adds "reason". A real run records
    {at, summary, error} as "tree_maintain" in tree_state_path()."""
    result: Dict[str, Any] = {"success": True, "dry_run": dry_run, "build": "error", "filed": 0, "unfiled": 0,
                              "unregistered": {}, "grown": [], "moved": 0, "waiting": [], "skipped_unsorted": [], "errors": [],
                              "ran": []}
    try:
        built = _build_step(dry_run, result)
    except Exception as e:
        result["build"] = "error"
        result["errors"].append(f"build: {type(e).__name__}: {e}")
        try:
            # A build cut short by the raise is still in progress: the tree is
            # not built until its next upkeep completes it.
            conn = _memory_conn()
            try:
                build = load_tree_state().get("build") or {}
                if build.get("status") == "in_progress":
                    result["draft"] = build.get("draft")
                built = _tree_node_count(conn) > 0 and build.get("status") != "in_progress"
            finally:
                conn.close()
        except Exception:
            built = False
    if built:
        for name, step in (("filed", _file_step), ("grown", _grow_step)):
            result["ran"].append(name)
            try:
                step(dry_run, result)
            except Exception as e:
                result["errors"].append(f"{'file' if name == 'filed' else 'grow'}: {type(e).__name__}: {e}")
    result["success"] = not result["errors"]
    result["summary"] = _maintain_summary(result)
    del result["ran"]
    if not dry_run:
        # Every real run records itself, whoever calls it (the weekly sweep,
        # simplex memory tree maintain, bootstrap): doctor reads this.
        try:
            state = load_tree_state()
            error = "; ".join(result["errors"]) or None
            state["tree_maintain"] = {"at": _now(), "summary": result["summary"],
                                      "error": error[:300] if error else None}
            _save_tree_state(state)
        except Exception as e:
            result["errors"].append(f"record: {type(e).__name__}: {e}")
            result["success"] = False
    return result
