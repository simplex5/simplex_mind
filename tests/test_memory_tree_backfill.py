"""Memory tree backfill (SIMP-L3-032, epic SIMP-L3-028): `simplex memory tree
draft` proposes a tree placing every active memory, `apply` checks the edited
file, backs up and loads it, memory_tree.link_many links in bulk. Every test
runs on a temp memory.db with a fake projects.yaml (scopes 'simplex_mind', 'you', 'alpha'),
fixture ticket DBs routed by monkeypatching project_resolver, hand-made
embedding vectors and a stubbed embedding backend — no model is loaded."""
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path

import pytest
import yaml


@pytest.fixture
def bf(mem_db, fake_projects, monkeypatch, tmp_path):
    """The backfill module on a temp memory.db; tickets.db fixtures for the
    'alpha' project (prefix ALPH) and the brain (SIMP); backup stubbed."""
    import backup_db
    import project_resolver
    from memory import embed_memory, memory_tree, memory_tree_backfill
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    dbs = {"alpha": tmp_path / "alpha-tickets.db", "simplex_mind": tmp_path / "brain-tickets.db"}
    for path in dbs.values():
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, subject TEXT, epic TEXT)")
        conn.commit()
        conn.close()
    monkeypatch.setattr(project_resolver, "get_ticket_db_path", lambda target=None: dbs[target])
    backups = []

    def fake_backup(dest=None, echo=False):
        backups.append("backup")
        return tmp_path / "backups" / "stamp"
    monkeypatch.setattr(backup_db, "backup_all", fake_backup)
    memory_tree_backfill.db = mem_db
    memory_tree_backfill.tree = memory_tree
    memory_tree_backfill.ticket_dbs = dbs
    memory_tree_backfill.backups = backups
    memory_tree_backfill.tmp = tmp_path
    return memory_tree_backfill


def _ticket(bf, project, ticket_id, subject=None, epic=None):
    conn = sqlite3.connect(bf.ticket_dbs[project])
    conn.execute("INSERT INTO tickets (id, subject, epic) VALUES (?, ?, ?)", (ticket_id, subject, epic))
    conn.commit()
    conn.close()


def _mem(bf, content, vec=None, scope="alpha", tags=None, entry_type="fact", importance=5):
    eid = bf.db.add_entry(content, entry_type=entry_type, importance=importance, scope=scope,
                          tags=tags)["entry"]["id"]
    if vec is not None:
        from memory import embed_memory
        conn = bf.db.get_connection()
        conn.execute("UPDATE memory_entries SET embedding = ?, embedding_model = 'hand' WHERE id = ?",
                     (embed_memory.embedding_to_bytes(vec), eid))
        conn.commit()
        conn.close()
    return eid


def _rows(db, sql, params=()):
    conn = db.get_connection()
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


def _draft(bf, name="draft.yaml", **kw):
    out = bf.tmp / name
    result = bf.draft(out, **kw)
    assert result["success"], result
    return result, yaml.safe_load(out.read_text(encoding="utf-8"))


def _members(data):
    return {n["path"]: n["memories"] for n in data["nodes"]}


def _placed(data):
    return {m for n in data["nodes"] for m in n["memories"]}


# --- draft: level 1 ---------------------------------------------------------

def test_subjects_seed_level_one(bf):
    _ticket(bf, "alpha", "ALPH-T9-001", subject="Mob Combat")
    _ticket(bf, "alpha", "ALPH-T9-003", subject="fabrication")
    _ticket(bf, "alpha", "ALPH-T9-002", epic="ALPH-T9-003")       # no subject: its epic's
    _ticket(bf, "simplex_mind", "SIMP-T9-010", subject="memory-tree")
    a = _mem(bf, "chase stalls when the mob turns", tags=["ALPH-T9-001"])
    b = _mem(bf, "baffle bends in the press brake", tags=["ALPH-T9-002"])
    # most common subject wins: fabrication twice, mob combat once
    c = _mem(bf, "sheet order for the shop", tags=["ALPH-T9-001", "ALPH-T9-002", "ALPH-T9-003", "x"])
    d = _mem(bf, "tie goes to the alphabetically first", tags=["ALPH-T9-001", "ALPH-T9-003"])
    # a missing ticket, an unknown prefix and a non-ticket tag are skipped silently
    e = _mem(bf, "nothing resolves for this one", tags=["ALPH-T9-099", "ZZZ-T9-001", "project:alpha"])
    g = _mem(bf, "the brain's tree design", scope="simplex_mind", tags=["SIMP-T9-010"])
    _, data = _draft(bf)
    members = _members(data)
    assert members["alpha/mob-combat"] == [a]
    assert members["alpha/fabrication"] == [b, c, d]
    assert members["alpha/unsorted"] == [e]
    assert members["simplex_mind/memory-tree"] == [g]
    seeds = {n["path"]: n["seed"] for n in data["nodes"]}
    assert seeds["alpha/mob-combat"] == "subject mob-combat"
    assert seeds["alpha/unsorted"] == "unsorted"
    names = {n["path"]: n["name"] for n in data["nodes"]}
    assert names["alpha/mob-combat"] == "mob combat"
    assert all(n["description"] == "" for n in data["nodes"])


def test_pool_memory_attaches_to_a_subject_by_centroid(bf):
    _ticket(bf, "alpha", "ALPH-T9-001", subject="paint")
    s1 = _mem(bf, "primer coat before paint", vec=[1, 0, 0, 0], tags=["ALPH-T9-001"])
    s2 = _mem(bf, "paint booth airflow", vec=[0.98, 0.2, 0, 0], tags=["ALPH-T9-001"])
    near = _mem(bf, "drying time of the topcoat", vec=[0.9, 0.1, 0, 0])
    far = _mem(bf, "cable harness routing", vec=[0, 0, 1, 0])
    _, data = _draft(bf)
    members = _members(data)
    assert members["alpha/paint"] == [s1, s2, near]
    assert members["alpha/unsorted"] == [far]


def test_clustering_joins_similar_and_keeps_dissimilar_apart(bf):
    w1 = _mem(bf, "weld bracket fillet size", vec=[0, 1, 0, 0])
    w2 = _mem(bf, "weld bracket preheat", vec=[0, 0.99, 0.1, 0])
    h1 = _mem(bf, "harness connector pinout", vec=[0, 0, 0, 1])
    h2 = _mem(bf, "harness connector crimp", vec=[0.1, 0, 0, 0.99])
    lone = _mem(bf, "office wifi password rotation", vec=[1, 0, 0, 0])
    _, data = _draft(bf)
    clusters = [set(n["memories"]) for n in data["nodes"] if n["seed"] == "cluster"]
    assert sorted(clusters, key=min) == [{w1, w2}, {h1, h2}]
    assert _members(data)["alpha/unsorted"] == [lone]
    weld = next(n for n in data["nodes"] if set(n["memories"]) == {w1, w2})
    assert weld["path"] == "alpha/bracket-weld"          # the two most distinctive terms, ties alphabetical
    assert weld["name"] == "bracket weld"
    assert weld["terms"].startswith("bracket, weld")


def test_singleton_joins_the_nearest_group_or_unsorted(bf):
    a = _mem(bf, "alpha memory one", vec=[1, 0, 0, 0])
    b = _mem(bf, "alpha memory two", vec=[0.96, 0.28, 0, 0])
    # average linkage to {a, b} is 0.87 (< join 0.95), the centroid cosine 0.88 (>= DRAFT_ATTACH)
    c = _mem(bf, "alpha memory three", vec=[0.8, 0.6, 0, 0])
    d = _mem(bf, "alpha memory four", vec=[0, 0, 1, 0])
    _, data = _draft(bf, join=0.95)
    groups = [n["memories"] for n in data["nodes"] if n["seed"] == "cluster"]
    assert groups == [[a, b, c]]
    assert _members(data)["alpha/unsorted"] == [d]


def test_a_large_group_is_split_into_children(bf, monkeypatch):
    monkeypatch.setattr(bf, "DRAFT_SPLIT", 4)
    _ticket(bf, "alpha", "ALPH-T9-001", subject="shop")
    t = ["ALPH-T9-001"]
    p = [_mem(bf, f"paint primer step {w}", vec=v, tags=t)
         for w, v in (("one", [1, 0, 0, 0]), ("two", [0.99, 0.1, 0, 0]), ("three", [0.98, 0, 0.1, 0]))]
    w = [_mem(bf, f"weld bracket step {x}", vec=v, tags=t)
         for x, v in (("one", [0, 1, 0, 0]), ("two", [0.1, 0.99, 0, 0]), ("three", [0, 0.98, 0.1, 0]))]
    odd = _mem(bf, "label printer ribbon", vec=[0, 0, 0, 1], tags=t)
    bare = _mem(bf, "no embedding but the shop subject", tags=t)
    _, data = _draft(bf)
    members = _members(data)
    assert members["alpha/shop"] == [odd, bare]           # the rest stays on the level-1 node
    assert members["alpha/shop/paint-primer"] == p
    assert members["alpha/shop/bracket-weld"] == w
    paths = [n["path"] for n in data["nodes"]]
    assert paths.index("alpha/shop") < paths.index("alpha/shop/bracket-weld")
    assert all(path.count("/") <= 2 for path in paths)


def test_a_subgroup_below_min_child_stays_on_the_parent(bf, monkeypatch):
    monkeypatch.setattr(bf, "DRAFT_SPLIT", 3)
    _ticket(bf, "alpha", "ALPH-T9-001", subject="shop")
    ids = [_mem(bf, f"paint memory {n}", vec=v, tags=["ALPH-T9-001"])
           for n, v in (("a", [1, 0, 0, 0]), ("b", [0.99, 0.1, 0, 0]), ("c", [0, 1, 0, 0]), ("d", [0, 0, 1, 0]))]
    _, data = _draft(bf)
    assert _members(data) == {"alpha/shop": ids}


def test_auto_slug_takes_the_next_terms_on_a_collision(bf):
    siblings = bf._Siblings()
    terms = ["paint", "primer", "coat", "booth"]
    assert bf._auto_slug(terms, siblings, "alpha") == "paint-primer"
    # taken: the next pair of terms that clears memory_tree's sibling rule, not 'paint-primer-2'
    assert bf._auto_slug(terms, siblings, "alpha") == "paint-coat"
    assert bf._auto_slug(terms, siblings, "alpha") == "paint-booth"
    # no pair clears: the first pair grown by its terms until it clears both ways — never
    # 'paint-primer-2', which apply refuses beside 'paint-primer' (SIMP-D1-172)
    assert bf._auto_slug(["paint", "primer"], siblings, "alpha") == "paint-primer-paint-primer"
    assert bf._auto_slug(["paint", "primer", "booth"], siblings, "alpha") == "primer-booth"
    # another parent's names are not siblings
    assert bf._auto_slug(["paint", "primer"], siblings, "alpha/shop") == "paint-primer"
    assert bf._auto_slug(["Größe", "x_y"], siblings, "alpha") == "gr-e-x-y"
    assert bf._auto_slug([], siblings, "alpha") == "cluster"
    slugs = [r[0].rsplit("/", 1)[-1] for r in siblings.conn.execute("SELECT path FROM memory_nodes")]
    assert all(bf.tree.SEGMENT.match(slug) for slug in slugs)
    siblings.close()


def test_grow_slugs_try_the_pairs_then_longer_then_the_suffix(bf):
    """maintain's growth names exactly as before SIMP-D1-172 (its candidates come
    from the draft's _slug_candidates; only its own last try keeps a '-2' suffix,
    added with allow_similar)."""
    siblings = bf._Siblings()
    terms = ["paint", "primer", "coat", "booth"]
    assert bf._grow_slugs(terms, siblings, "alpha") == [
        ("paint-primer", False), ("paint-coat", False), ("paint-booth", False), ("primer-coat", False),
        ("primer-booth", False), ("coat-booth", False), ("paint-primer-coat", False),
        ("paint-primer-coat-booth", False), ("paint-primer-2", True)]
    siblings.add("alpha", "paint-primer")
    siblings.add("alpha", "paint-coat")
    assert bf._grow_slugs(terms, siblings, "alpha") == [
        ("paint-booth", False), ("primer-coat", False), ("primer-booth", False), ("coat-booth", False),
        ("paint-primer-coat-booth", False), ("paint-primer-2", True)]
    assert bf._grow_slugs(["paint"], siblings, "alpha") == [("paint", False), ("paint-2", True)]
    assert bf._grow_slugs([], siblings, "alpha") == [("cluster", False), ("cluster-2", True)]
    siblings.close()


def test_clusters_sharing_their_top_terms_get_siblings_apply_accepts(bf):
    """Two clusters whose two most distinctive terms are the same: the second
    is named from its next terms, and apply --dry-run (descriptions filled)
    refuses nothing — the '-2' suffix would have been a near-duplicate."""
    from memory import memory_tree_cli
    rep = "paint primer paint primer paint primer"
    coat = [_mem(bf, f"{rep} coat sanding", vec=[1, 0, 0, 0]), _mem(bf, f"{rep} coat drying", vec=[0.99, 0.1, 0, 0])]
    booth = [_mem(bf, f"{rep} booth airflow", vec=[0, 1, 0, 0]), _mem(bf, f"{rep} booth filter", vec=[0.1, 0.99, 0, 0])]
    _, data = _draft(bf)
    members = _members(data)
    assert members["alpha/paint-primer"] == coat
    second = next(p for p, ids in members.items() if ids == booth)
    assert second == "alpha/paint-booth"
    for node in data["nodes"]:
        node["description"] = f"what {node['name']} holds"
    path = _write(bf, data)
    r = bf.apply(path, dry_run=True)
    assert r["success"], r
    assert memory_tree_cli.main(["apply", str(path), "--dry-run"]) == 0


def _sibling_clashes(bf, data):
    """Every pair of siblings (same parent, any level) apply's sibling rule
    refuses, either way round."""
    clashes = []
    for a in data["nodes"]:
        for b in data["nodes"]:
            parent = b["path"].rsplit("/", 1)[0]
            if a is b or a["path"].rsplit("/", 1)[0] != parent:
                continue
            conn = sqlite3.connect(":memory:")
            conn.row_factory = sqlite3.Row
            conn.execute("CREATE TABLE memory_nodes (path TEXT, parent_path TEXT, name TEXT, is_active INTEGER)")
            conn.execute("INSERT INTO memory_nodes VALUES (?, ?, ?, 1)", (b["path"], parent, b["name"]))
            if bf.tree._similar_sibling(conn, parent, a["path"], a["name"]):
                clashes.append((a["path"], b["path"]))
            conn.close()
    return clashes


def _dashboard_subjects(bf):
    """Three subjects whose slugs apply finds too similar (dashboard-v1/v2/v3),
    each with members of their own content."""
    for n in (1, 2, 3):
        _ticket(bf, "alpha", f"ALPH-T9-00{n}", subject=f"dashboard-v{n}")
    v1 = [_mem(bf, "server routes serve the read api", tags=["ALPH-T9-001"]),
          _mem(bf, "server read api pages", tags=["ALPH-T9-001"])]
    v2 = [_mem(bf, "issues capture a screenshot per step", tags=["ALPH-T9-002"]),
          _mem(bf, "issues capture filter controls", tags=["ALPH-T9-002"])]
    v3 = [_mem(bf, "rounds review profile board", tags=["ALPH-T9-003"]),
          _mem(bf, "rounds profile save", tags=["ALPH-T9-003"])]
    return v1, v2, v3


def test_colliding_subjects_are_renamed_from_their_terms_and_apply_refuses_none(bf, capsys):
    """SIMP-D1-172: dashboard-v1/v2/v3 reduce to near-identical names; each is
    renamed from its own members' terms, keeps its subject as the seed, and
    apply (dry run and real) refuses nothing."""
    from memory import memory_tree_cli
    groups = _dashboard_subjects(bf)
    _, data = _draft(bf)
    by_seed = {n["seed"]: n for n in data["nodes"]}
    slugs = []
    for n, ids in enumerate(groups, 1):
        node = by_seed[f"subject dashboard-v{n}"]
        assert node["memories"] == ids
        slugs.append(node["path"].split("/", 1)[1])
    assert slugs == ["api-read", "capture-issue", "profile-round"]
    assert _sibling_clashes(bf, data) == []
    path, _ = _described(bf)
    r = bf.apply(path, dry_run=True)
    assert r["success"], r
    assert memory_tree_cli.main(["apply", str(path), "--dry-run"]) == 0
    r = bf.apply(path)
    assert r["success"], r
    assert {s["status"] for s in r["nodes"]} == {"added"}
    nodes = {row["path"] for row in _rows(bf.db, "SELECT path FROM memory_nodes WHERE is_active = 1")}
    assert {f"alpha/{slug}" for slug in slugs} <= nodes
    assert r["unplaced"] == [] and r["placed"] == r["active"] == 6


def test_subjects_that_do_not_collide_keep_their_slugs(bf):
    """No subject is renamed when no pair reaches the sibling rule: the slugs
    are the subjects', as before SIMP-D1-172."""
    _ticket(bf, "alpha", "ALPH-T9-001", subject="dashboard")
    _ticket(bf, "alpha", "ALPH-T9-002", subject="dashboard-integration")
    _ticket(bf, "alpha", "ALPH-T9-003", subject="paint")
    a = _mem(bf, "server routes serve the read api", tags=["ALPH-T9-001"])
    b = _mem(bf, "push to the origin of the brain", tags=["ALPH-T9-002"])
    c = _mem(bf, "primer coat before paint", tags=["ALPH-T9-003"])
    _, data = _draft(bf)
    members = _members(data)
    assert (members["alpha/dashboard"], members["alpha/dashboard-integration"], members["alpha/paint"]) == ([a], [b], [c])
    assert _sibling_clashes(bf, data) == []


def test_colliding_subjects_with_the_same_terms_still_get_names_apply_accepts(bf):
    """Four colliding subjects whose members say the same thing (one term pair
    for all), and one that clashes with 'unsorted': the pair, then the subject
    with a term, then the subject grown by its terms — never a set of siblings
    apply refuses."""
    words = ["ivory", "jade", "khaki", "lilac"]
    same = []
    for n in range(1, 5):
        _ticket(bf, "alpha", f"ALPH-T9-00{n}", subject=f"dashboard-v{n}")
        same.append(_mem(bf, f"note {words[n - 1]}", tags=[f"ALPH-T9-00{n}"]))
    conn = bf.db.get_connection()        # the same content four times, past the duplicate guard
    conn.executemany("UPDATE memory_entries SET content = 'paint primer' WHERE id = ?", [(m,) for m in same])
    conn.commit()
    conn.close()
    _ticket(bf, "alpha", "ALPH-T9-009", subject="unsorted-1")
    _mem(bf, "harness connector", tags=["ALPH-T9-009"])
    _mem(bf, "a memory that lands in unsorted")
    _, data = _draft(bf)
    seeds = {n["seed"]: n["path"].split("/", 1)[1] for n in data["nodes"]}
    assert seeds["subject dashboard-v1"] == "paint-primer"
    assert seeds["subject dashboard-v2"] == "dashboard-v2-paint"
    assert seeds["subject dashboard-v3"] == "dashboard-v3-primer"
    assert seeds["subject dashboard-v4"] == "dashboard-v4-paint-primer-paint"
    assert seeds["subject unsorted-1"] == "connector-harness"
    assert "unsorted" in seeds
    assert len(set(seeds.values())) == len(seeds) == 6
    assert all(bf.tree.SEGMENT.match(slug) for slug in seeds.values())
    assert _sibling_clashes(bf, data) == []
    path, _ = _described(bf)
    r = bf.apply(path, dry_run=True)
    assert r["success"], r


def _same_content(bf, ids, content):
    """Give the memories `ids` the same content, past the duplicate guard."""
    conn = bf.db.get_connection()
    conn.executemany("UPDATE memory_entries SET content = ? WHERE id = ?", [(content, m) for m in ids])
    conn.commit()
    conn.close()


def test_clusters_with_one_term_pair_get_names_apply_accepts(bf, monkeypatch):
    """Three level-1 clusters, and three children of a split subject, whose
    members say the same thing: before SIMP-D1-172 the second and third took
    '<pair>-2' / '<pair>-3', which apply refuses beside '<pair>'; now each is
    the pair grown by its terms until it clears, and the draft applies cleanly."""
    monkeypatch.setattr(bf, "DRAFT_SPLIT", 5)
    monkeypatch.setattr(bf, "DRAFT_MIN_CHILD", 2)
    axes = ([1, 0, 0, 0, 0, 0, 0], [0, 1, 0, 0, 0, 0, 0], [0, 0, 1, 0, 0, 0, 0])
    level1 = []
    for n, axis in enumerate(axes):
        near = [x + (0.1 if i == 6 else 0) for i, x in enumerate(axis)]
        level1.append([_mem(bf, f"level one cluster {w} {n}", vec=v) for w, v in (("first", axis), ("second", near))])
    _same_content(bf, [m for g in level1 for m in g], "paint primer")
    _ticket(bf, "alpha", "ALPH-T9-001", subject="shop")
    child_axes = ([0, 0, 0, 1, 0, 0, 0], [0, 0, 0, 0, 1, 0, 0], [0, 0, 0, 0, 0, 1, 0])
    children = []
    for n, axis in enumerate(child_axes):
        near = [x + (0.1 if i == 6 else 0) for i, x in enumerate(axis)]
        children.append([_mem(bf, f"shop child {w} {n}", vec=v, tags=["ALPH-T9-001"])
                         for w, v in (("first", axis), ("second", near))])
    _same_content(bf, [m for g in children for m in g], "weld bracket")
    _, data = _draft(bf)
    members = _members(data)
    by_ids = {tuple(ids): path for path, ids in members.items()}
    names = [by_ids[tuple(g)] for g in level1]
    assert names == ["alpha/paint-primer", "alpha/paint-primer-paint-primer",
                     "alpha/paint-primer-paint-primer-paint-primer"]
    kids = [by_ids[tuple(g)] for g in children]
    assert all(k.startswith("alpha/shop/") for k in kids) and len(set(kids)) == 3
    assert kids[0] == "alpha/shop/bracket-weld"
    assert not any(path.endswith(("-2", "-3")) for path in members)
    assert all(bf.tree.SEGMENT.match(seg) for path in members for seg in path.split("/")[1:])
    assert _sibling_clashes(bf, data) == []
    path, _ = _described(bf)
    r = bf.apply(path, dry_run=True)
    assert r["success"], r
    r = bf.apply(path)
    assert r["success"], r
    assert r["unplaced"] == [] and r["placed"] == r["active"] == 12


def test_a_draft_with_renamed_subjects_is_deterministic(bf):
    _dashboard_subjects(bf)
    _draft(bf, "one.yaml")
    _draft(bf, "two.yaml")
    one, two = ([line for line in (bf.tmp / name).read_text(encoding="utf-8").splitlines()
                 if not line.startswith("drafted_at:")] for name in ("one.yaml", "two.yaml"))
    assert one == two and any('"alpha/api-read"' in line for line in one)


def test_unknown_scope_goes_to_unplaced_with_its_reason(bf):
    kept = _mem(bf, "an alpha memory")
    stray = _mem(bf, "a memory of an unregistered scope", scope="project")
    result, data = _draft(bf)
    assert data["unplaced"] == [{"id": stray, "reason": "scope 'project' is not a registered scope"}]
    assert result["unplaced"] == data["unplaced"]
    assert _placed(data) == {kept}
    assert (result["placed"], result["active"]) == (1, 2)


def test_every_active_memory_is_placed_or_unplaced_and_inactive_ones_never_appear(bf):
    ids = [_mem(bf, f"memory number {n}", vec=[1, n / 10, 0, 0] if n % 2 else None) for n in range(6)]
    ids.append(_mem(bf, "a global fact", scope="simplex_mind"))
    ids.append(_mem(bf, "an unregistered one", scope="beta"))
    retired = _mem(bf, "retired later", vec=[1, 0, 0, 0])
    assert bf.db.retire_entry(retired, "gone")["success"]
    old = _mem(bf, "superseded later", vec=[1, 0, 0, 0])
    new = bf.db.supersede_entry(old, content="the replacement", scope="alpha")["entry"]["id"]
    ids.append(new)
    result, data = _draft(bf)
    placed, unplaced = _placed(data), {u["id"] for u in data["unplaced"]}
    assert placed | unplaced == set(ids) and not placed & unplaced
    assert retired not in placed | unplaced and old not in placed | unplaced
    assert data["active_memories"] == len(ids) == result["active"]
    assert data["max_entry_id"] == new


def test_draft_is_deterministic(bf):
    _ticket(bf, "alpha", "ALPH-T9-001", subject="paint")
    for n in range(8):
        _mem(bf, f"memory {n} about topic {n % 3}", vec=[1, n % 3, (n * 7) % 5, 1],
             tags=["ALPH-T9-001"] if n == 0 else None)
    _, first = _draft(bf, "one.yaml")
    _, second = _draft(bf, "two.yaml")
    one = [line for line in (bf.tmp / "one.yaml").read_text(encoding="utf-8").splitlines()
           if not line.startswith("drafted_at:")]
    two = [line for line in (bf.tmp / "two.yaml").read_text(encoding="utf-8").splitlines()
           if not line.startswith("drafted_at:")]
    assert one == two and len(one) > 10


def test_draft_refuses_a_tree_with_nodes(bf):
    _mem(bf, "an alpha memory")
    assert bf.tree.add_node("alpha")["success"]                 # a scope root alone is still empty
    assert bf.draft(bf.tmp / "a.yaml")["success"]
    assert bf.tree.add_node("alpha/paint")["success"]
    r = bf.draft(bf.tmp / "b.yaml")
    assert r["success"] is False
    assert r["error"] == ("the tree already has 1 node(s); draft is for an empty tree — "
                          "use simplex memory tree show")
    assert not (bf.tmp / "b.yaml").exists()


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_draft_writes_no_database(bf):
    """memory.db and both ticket DBs byte-identical after a draft (the check
    this piece chose over row counts: it also catches a schema or pragma write)."""
    _ticket(bf, "alpha", "ALPH-T9-001", subject="paint")
    _ticket(bf, "simplex_mind", "SIMP-T9-001", subject="brain")
    _mem(bf, "alpha memory", vec=[1, 0, 0, 0], tags=["ALPH-T9-001"])
    _mem(bf, "global memory", scope="simplex_mind", tags=["SIMP-T9-001"])
    files = [bf.db.DB_PATH, *bf.ticket_dbs.values()]
    before = [_digest(p) for p in files]
    _draft(bf)
    assert [_digest(p) for p in files] == before


def test_draft_file_round_trips_awkward_content(bf):
    content = 'He said "no": #3 isn\'t done\nsecond line: with a colon   and \x07 bell'
    eid = _mem(bf, content, entry_type="decision", importance=8)
    odd = _mem(bf, "unregistered scope with quotes", scope='be"ta: #x')
    _, data = _draft(bf)
    assert _members(data)["alpha/unsorted"] == [eid]
    assert data["unplaced"] == [{"id": odd, "reason": "scope 'be\"ta: #x' is not a registered scope"}]
    text = (bf.tmp / "draft.yaml").read_text(encoding="utf-8")
    line = next(t for t in text.splitlines() if t.strip().startswith(f"- {eid} "))
    assert line.startswith(f"      - {eid}   # [decision 8] He said \"no\": #3 isn't done second line")


def test_draft_default_path_is_under_the_memory_dir(bf, monkeypatch):
    monkeypatch.setattr(bf, "MEMORY_DIR", bf.tmp / "memdir")
    _mem(bf, "an alpha memory")
    r = bf.draft()
    assert r["success"]
    path = Path(r["path"])
    assert path.parent == bf.tmp / "memdir" and path.name.startswith("memory_tree_draft-")
    assert path.suffix == ".yaml"


# --- apply ------------------------------------------------------------------

def _write(bf, data, name="edited.yaml"):
    path = bf.tmp / name
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def _described(bf, name="edited.yaml"):
    """A real draft with every node described."""
    _, data = _draft(bf)
    for node in data["nodes"]:
        node["description"] = f"what {node['name']} holds"
    return _write(bf, data, name), data


def _tree_state(bf):
    return (_rows(bf.db, "SELECT * FROM memory_nodes ORDER BY id"),
            _rows(bf.db, "SELECT * FROM memory_node_links ORDER BY entry_id, node_id"),
            _rows(bf.db, "SELECT * FROM node_keywords ORDER BY node_id, term, source"))


def _entries(bf):
    return _rows(bf.db, "SELECT * FROM memory_entries ORDER BY id")


def test_apply_refuses_listing_every_problem_and_writes_nothing(bf):
    a = _mem(bf, "alpha memory")
    g = _mem(bf, "global memory", scope="simplex_mind")
    gone = _mem(bf, "retired memory")
    bf.db.retire_entry(gone, "gone")
    assert bf.tree.add_node("alpha/paint", description="paint")["success"]
    node = {"name": "", "description": "fine", "memories": []}
    data = {"version": 1, "max_entry_id": gone, "nodes": [
        dict(node, path="alpha/no-desc", description="  "),
        dict(node, path="alpha/Bad_Path"),
        dict(node, path="alpha/a/b/c/d"),
        dict(node, path="alpha/dup"),
        dict(node, path="alpha/dup"),
        dict(node, path="alpha/paints"),                     # near-duplicate of the tree's alpha/paint
        dict(node, path="alpha/fabrication"),
        dict(node, path="alpha/fabrications"),               # near-duplicate of a file sibling
        dict(node, path="alpha/ids", memories=[999, gone, a]),
        dict(node, path="simplex_mind/shared", memories=[a, g]),   # an alpha memory under a brain node
    ]}
    path = _write(bf, data)
    before = _tree_state(bf)
    r = bf.apply(path)
    assert r["success"] is False
    errors = r["errors"]
    expected = [
        "node 2 (alpha/Bad_Path): invalid path segment 'Bad_Path'",
        "node 3 (alpha/a/b/c/d): 'alpha/a/b/c/d' is 4 levels below its root 'alpha': at most 3",
        "node 5 (alpha/dup): path listed twice (also node 4)",
        "node 6 (alpha/paints): \"paints\" is too similar to sibling alpha/paint",
        "node 8 (alpha/fabrications): \"fabrications\" is too similar to sibling alpha/fabrication",
        "node 9 (alpha/ids): memory 999 does not exist",
        f"node 9 (alpha/ids): memory {gone} is inactive (retired or superseded)",
        f"node 10 (simplex_mind/shared): memory {a}: refused: the memory's scope is alpha, simplex_mind/shared is in scope simplex_mind",
        "1 node(s) have no description: alpha/no-desc",
    ]
    for want in expected:
        assert any(e.startswith(want) for e in errors), (want, errors)
    assert len(errors) == len(expected)
    assert r["error"] == f"{len(expected)} problem(s) in {path}"
    assert bf.backups == []
    assert _tree_state(bf) == before


def test_a_broken_node_still_has_its_ids_checked(bf):
    """A node refused for its structure (bad path, scope root, duplicate path,
    missing keys) has its memory ids checked in the same pass: unknown,
    inactive, and the scope rule when the path's scope can be read."""
    a = _mem(bf, "alpha memory")
    g = _mem(bf, "global memory", scope="simplex_mind")
    gone = _mem(bf, "retired memory")
    bf.db.retire_entry(gone, "gone")
    node = {"name": "", "description": "fine"}
    path = _write(bf, {"version": 1, "nodes": [
        dict(node, path="alpha/Bad_Path", memories=[999, gone, a]),
        dict(node, path="simplex_mind", memories=[a, g]),
        dict(node, path="alpha/ok", memories=[a]),
        dict(node, path="simplex_mind/ok", memories=[g]),
        dict(node, path="simplex_mind/ok", memories=[a]),
        {"path": "alpha/no-keys", "memories": [998]},
        dict(node, path="Nope/x", memories=[997, a]),          # no scope readable: no scope check
    ]})
    before = _tree_state(bf)
    errors = bf.apply(path)["errors"]
    expected = [
        "node 1 (alpha/Bad_Path): invalid path segment 'Bad_Path'",
        "node 1 (alpha/Bad_Path): memory 999 does not exist",
        f"node 1 (alpha/Bad_Path): memory {gone} is inactive (retired or superseded)",
        "node 2 (simplex_mind): a scope root is created implicitly",
        f"node 2 (simplex_mind): memory {a}: refused: the memory's scope is alpha, simplex_mind is in scope simplex_mind",
        "node 5 (simplex_mind/ok): path listed twice (also node 4)",
        f"node 5 (simplex_mind/ok): memory {a}: refused: the memory's scope is alpha, simplex_mind/ok is in scope simplex_mind",
        "node 6 (alpha/no-keys) lacks name, description",
        "node 6 (alpha/no-keys): memory 998 does not exist",
        "node 7 (Nope/x): unknown scope 'Nope'",
        "node 7 (Nope/x): memory 997 does not exist",
    ]
    for want in expected:
        assert any(e.startswith(want) for e in errors), (want, errors)
    assert len(errors) == len(expected), errors
    assert bf.backups == [] and _tree_state(bf) == before


def test_a_draft_from_before_v7_applies_by_its_old_integer_ids(bf):
    """SIMP-D1-180: a draft file written before v7 lists memories and its
    max_entry_id as integers. Each id maps by old_id to the stored text id;
    a memory with no old id (minted since) or a larger one was written after
    the draft; an old id that no longer resolves is an unknown memory."""
    a = _mem(bf, "alpha memory one")
    b = _mem(bf, "alpha memory two")
    c = _mem(bf, "alpha memory three")
    late = _mem(bf, "written after the draft")
    conn = bf.db.get_connection()
    for eid, old in ((a, 5), (b, 6), (c, 9)):
        conn.execute("UPDATE memory_entries SET old_id = ? WHERE id = ?", (old, eid))
    conn.commit()
    conn.close()
    node = {"name": "", "description": "what alpha holds"}
    path = _write(bf, {"version": 1, "max_entry_id": 6, "nodes": [dict(node, path="alpha/one", memories=[5])],
                       "unplaced": [{"id": 6, "reason": "left out by hand"}]})
    r = bf.apply(path)
    assert r["success"], r
    assert bf.tree.links_of(a) == ["alpha/one"]
    assert r["unplaced"] == [{"id": b, "reason": "left out by hand"},
                             {"id": c, "reason": "not in the draft file (written after the draft)"},
                             {"id": late, "reason": "not in the draft file (written after the draft)"}]
    bad = _write(bf, {"version": 1, "nodes": [dict(node, path="alpha/two", memories=[7])]}, name="bad.yaml")
    assert bf.apply(bad)["errors"] == ["node 1 (alpha/two): memory 7 does not exist"]


def test_a_dry_run_on_a_v6_database_names_migration_v7(bf):
    """A dry run reads without migrating: a v6 memory.db still has integer
    ids, which the text-id checks cannot read."""
    db_path = bf.db.DB_PATH
    conn = sqlite3.connect(db_path)
    from _common import run_migrations
    assert run_migrations(conn, bf.db.MIGRATIONS[:6]) == 6
    conn.close()
    path = _write(bf, {"version": 1, "nodes": []})
    r = bf.apply(path, dry_run=True)
    assert r["success"] is False and "must be at migration v7" in r["error"]


def test_dry_run_on_a_database_below_v6_writes_nothing(bf, capsys):
    """A dry run never migrates: on a v5 memory.db it says the database must be
    at migration v6 and exits 1, the file byte-identical, no tree table made."""
    from _common import run_migrations
    from memory import memory_tree_cli
    db_path = bf.db.DB_PATH
    conn = sqlite3.connect(db_path)
    assert run_migrations(conn, bf.db.MIGRATIONS[:5]) == 5
    conn.execute("INSERT INTO memory_entries (type, content, content_hash, source, importance, scope) "
                 "VALUES ('fact', 'an alpha memory', 'h1', 'user', 5, 'alpha')")
    conn.commit()
    conn.close()
    path = _write(bf, {"version": 1, "nodes": [
        {"path": "alpha/paint", "name": "", "description": "d", "memories": [1]}]})
    before = _digest(db_path)
    r = bf.apply(path, dry_run=True)
    assert r["success"] is False
    assert "must be at migration v6" in r["error"] and "run any simplex memory command once" in r["error"]
    assert memory_tree_cli.main(["apply", str(path), "--dry-run"]) == 1
    out = capsys.readouterr().out.strip()
    assert out.startswith("ERROR ") and "migration v6" in out
    assert _digest(db_path) == before
    conn = sqlite3.connect(db_path)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
    finally:
        conn.close()
    assert not tables & set(bf.TREE_TABLES)
    assert bf.backups == []


def test_dry_run_without_a_database_creates_none(bf):
    path = _write(bf, {"version": 1, "nodes": []})
    r = bf.apply(path, dry_run=True)
    assert r == {"success": False, "path": str(path), "error": f"no memory database at {bf.db.DB_PATH}"}
    assert not Path(bf.db.DB_PATH).exists()


def test_apply_refuses_a_parent_listed_after_its_child(bf):
    _mem(bf, "alpha memory")
    node = {"name": "", "description": "d", "memories": []}
    path = _write(bf, {"version": 1, "nodes": [dict(node, path="alpha/a/b"), dict(node, path="alpha/a"),
                                                dict(node, path="alpha/x/y")]})
    r = bf.apply(path)
    assert r["errors"] == ["node 1 (alpha/a/b): parent alpha/a is listed after it",
                           "node 3 (alpha/x/y): parent alpha/x is neither in the file nor an active node in the tree"]


def test_apply_refuses_a_bad_file(bf):
    bad = bf.tmp / "bad.yaml"
    bad.write_text("version: 2\nnodes: {}\n", encoding="utf-8")
    r = bf.apply(bad)
    assert r["errors"] == ["version is 2, expected 1", "'nodes' is not a list"]
    bad.write_text("nodes: [unclosed\n", encoding="utf-8")
    assert "not valid YAML" in bf.apply(bad)["errors"][0]
    assert "cannot read" in bf.apply(bf.tmp / "missing.yaml")["errors"][0]


def test_dry_run_writes_nothing_and_prints_the_plan(bf, capsys):
    from memory import memory_tree_cli
    _mem(bf, "weld bracket fillet", vec=[0, 1, 0, 0])
    _mem(bf, "weld bracket preheat", vec=[0, 0.99, 0.1, 0])
    _mem(bf, "lonely memory", vec=[1, 0, 0, 0])
    path, data = _described(bf)
    before = _tree_state(bf)
    assert memory_tree_cli.main(["apply", str(path), "--dry-run"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == ['would add alpha/bracket-weld  "bracket weld"  2 memories',
                   'would add alpha/unsorted  "unsorted"  1 memories',
                   "would place 3 of 3 active memories"]
    assert bf.backups == [] and _tree_state(bf) == before


def test_apply_backs_up_first_then_adds_nodes_and_links(bf, monkeypatch, capsys):
    from memory import memory_tree_cli
    _ticket(bf, "alpha", "ALPH-T9-001", subject="paint")
    paint = [_mem(bf, f"paint primer coat {n}", vec=[1, n / 10, 0, 0], tags=["ALPH-T9-001"]) for n in range(3)]
    weld = [_mem(bf, "weld bracket fillet", vec=[0, 1, 0, 0]), _mem(bf, "weld bracket preheat", vec=[0, 0.99, 0.1, 0])]
    g = _mem(bf, "global tooling fact", scope="simplex_mind")
    path, data = _described(bf)
    entries_before = _entries(bf)

    events, phase, rebuilt = [], {"link": False}, Counter()
    real_add, real_rebuild, real_many = bf.tree.add_node, bf.tree.rebuild_keywords, bf.tree.link_many
    real_backup = __import__("backup_db").backup_all

    def add_node(*a, **kw):
        events.append("add_node")
        return real_add(*a, **kw)

    def rebuild(node_id, conn=None):
        if phase["link"]:
            rebuilt[node_id] += 1
        return real_rebuild(node_id, conn=conn)

    def link_many(pairs, source="backfill"):
        phase["link"] = True
        try:
            return real_many(pairs, source=source)
        finally:
            phase["link"] = False

    def backup(dest=None, echo=False):
        events.append("backup")
        return real_backup(dest, echo)
    monkeypatch.setattr(bf.tree, "add_node", add_node)
    monkeypatch.setattr(bf.tree, "rebuild_keywords", rebuild)
    monkeypatch.setattr(bf.tree, "link_many", link_many)
    monkeypatch.setattr(__import__("backup_db"), "backup_all", backup)

    assert memory_tree_cli.main(["apply", str(path)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert events[0] == "backup" and events.count("add_node") == 3
    assert out[0] == f"OK backup {bf.tmp / 'backups' / 'stamp'}"
    assert out[1].startswith('OK node alpha/bracket-weld added ("bracket weld", ')
    assert out[1].endswith(" keywords, embedding unavailable)")
    assert out[-2] == "OK 6 link(s) added, 0 already present, under 3 node(s)"
    assert out[-1] == "placed 6 of 6 active memories"

    links = _rows(bf.db, "SELECT l.entry_id, n.path, l.source FROM memory_node_links l "
                         "JOIN memory_nodes n ON n.id = l.node_id ORDER BY l.entry_id")
    assert {(r["entry_id"], r["path"]) for r in links} == (
        {(m, "alpha/paint") for m in paint} | {(m, "alpha/bracket-weld") for m in weld} | {(g, "simplex_mind/unsorted")})
    assert {r["source"] for r in links} == {"backfill"}
    nodes = {r["path"]: r for r in _rows(bf.db, "SELECT * FROM memory_nodes")}
    assert nodes["alpha/paint"]["description"] == "what paint holds"
    assert set(nodes) == {"alpha", "simplex_mind", "alpha/paint", "alpha/bracket-weld", "simplex_mind/unsorted"}
    # one rebuild per node that gained links, in link_many
    touched = {nodes[p]["id"] for p in ("alpha/paint", "alpha/bracket-weld", "simplex_mind/unsorted")}
    assert dict(rebuilt) == {n: 1 for n in touched}
    member_terms = _rows(bf.db, "SELECT term FROM node_keywords WHERE node_id = ? AND source = 'member'",
                         (nodes["alpha/paint"]["id"],))
    assert {"paint", "primer"} <= {r["term"] for r in member_terms}
    assert _entries(bf) == entries_before


def test_apply_lists_every_unplaced_memory_with_its_reason(bf, capsys):
    from memory import memory_tree_cli
    a = _mem(bf, "alpha memory one", vec=[1, 0, 0, 0])
    b = _mem(bf, "alpha memory two", vec=[0.99, 0.1, 0, 0])
    stray = _mem(bf, "unregistered scope", scope="beta")
    path, data = _described(bf)
    dropped = data["nodes"][0]["memories"].pop()           # taken out by hand
    _write(bf, data)
    late = _mem(bf, "written after the draft")
    assert memory_tree_cli.main(["apply", str(path)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert dropped == b and a in data["nodes"][0]["memories"]
    assert out[-4:] == ["placed 1 of 4 active memories",
                        f"unplaced {b}: not listed under any node",
                        f"unplaced {stray}: scope 'beta' is not a registered scope",
                        f"unplaced {late}: not in the draft file (written after the draft)"]


def test_rerun_adds_nothing_and_keeps_the_nodes(bf, capsys):
    from memory import memory_tree_cli
    _mem(bf, "weld bracket fillet", vec=[0, 1, 0, 0])
    _mem(bf, "weld bracket preheat", vec=[0, 0.99, 0.1, 0])
    path, _ = _described(bf)
    assert memory_tree_cli.main(["apply", str(path)]) == 0
    state = _tree_state(bf)
    capsys.readouterr()
    assert memory_tree_cli.main(["apply", str(path)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[1:] == ["OK node alpha/bracket-weld kept (already in the tree)",
                       "OK 0 link(s) added, 2 already present, under 1 node(s)",
                       "placed 2 of 2 active memories"]
    assert _tree_state(bf) == state
    # a node in the tree no longer refuses the dry run either
    assert memory_tree_cli.main(["apply", str(path), "--dry-run"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == 'would keep alpha/bracket-weld  "bracket weld"  2 memories'


def test_failed_backup_refuses_and_writes_nothing(bf, monkeypatch, capsys):
    import backup_db
    from memory import memory_tree_cli
    _mem(bf, "an alpha memory")
    path, _ = _described(bf)
    before = _tree_state(bf)

    def broken(dest=None, echo=False):
        raise backup_db.BackupError(bf.tmp, ["memory.db"])
    monkeypatch.setattr(backup_db, "backup_all", broken)
    assert memory_tree_cli.main(["apply", str(path)]) == 1
    assert capsys.readouterr().out.strip() == ("ERROR backup failed, nothing written: "
                                               "1 backup(s) failed: memory.db")
    assert _tree_state(bf) == before


def test_apply_check_failure_prints_each_problem(bf, capsys):
    from memory import memory_tree_cli
    _mem(bf, "an alpha memory")
    _, data = _draft(bf)
    path = _write(bf, data)                                 # descriptions still empty
    assert memory_tree_cli.main(["apply", str(path)]) == 1
    assert capsys.readouterr().out.splitlines() == [f"ERROR 1 problem(s) in {path}:",
                                                    "  1 node(s) have no description: alpha/unsorted"]


def test_draft_cli_output(bf, capsys):
    from memory import memory_tree_cli
    _mem(bf, "an alpha memory")
    stray = _mem(bf, "unregistered", scope="beta")
    out_path = bf.tmp / "cli.yaml"
    assert memory_tree_cli.main(["draft", "--out", str(out_path), "--join", "0.9"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"OK draft written to {out_path}: 1 node(s), 1 of 2 active memories placed",
        f"unplaced {stray}: scope 'beta' is not a registered scope",
        f"Next: name and describe every node, then simplex memory tree apply {out_path} --dry-run"]
    assert memory_tree_cli.main(["draft", "--out", str(out_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["active"] == 2


# --- link_many --------------------------------------------------------------

def test_link_many_refuses_per_pair_and_rebuilds_each_node_once(bf, monkeypatch):
    a1, a2 = _mem(bf, "paint primer"), _mem(bf, "paint booth")
    g = _mem(bf, "brain fact", scope="simplex_mind")
    gone = _mem(bf, "retired")
    bf.db.retire_entry(gone, "gone")
    for p in ("alpha/paint", "simplex_mind/tools"):
        assert bf.tree.add_node(p)["success"]
    assert bf.tree.link(a1, "alpha/paint")["success"]
    calls = Counter()
    real = bf.tree.rebuild_keywords

    def rebuild(node_id, conn=None):
        calls[node_id] += 1
        return real(node_id, conn=conn)
    monkeypatch.setattr(bf.tree, "rebuild_keywords", rebuild)
    r = bf.tree.link_many([(a1, "alpha/paint"), (a2, "alpha/paint"), (g, "alpha/paint"),
                           (a2, "simplex_mind/tools"), (999, "alpha/paint"), (gone, "alpha/paint"),
                           (g, "simplex_mind/tools")])
    assert r["success"]
    assert (r["added"], r["existing"], r["refused"]) == (2, 1, 4)
    # a brain memory under a project node is refused like any other cross-scope pair (SIMP-D1-180)
    assert [x["entry_id"] for x in r["refusals"]] == [g, a2, 999, gone]
    assert "the memory's scope is simplex_mind" in r["refusals"][0]["error"]
    assert "the memory's scope is alpha" in r["refusals"][1]["error"]
    assert r["nodes"] == ["alpha/paint", "simplex_mind/tools"]
    ids = {row["path"]: row["id"] for row in _rows(bf.db, "SELECT id, path FROM memory_nodes")}
    assert dict(calls) == {ids["alpha/paint"]: 1, ids["simplex_mind/tools"]: 1}
    links = {(row["entry_id"], row["source"]) for row in _rows(
        bf.db, "SELECT entry_id, source FROM memory_node_links WHERE node_id = ?", (ids["alpha/paint"],))}
    assert links == {(a1, "manual"), (a2, "backfill")}
    assert bf.tree.link_many([(a1, "alpha/paint")], source="bogus")["success"] is False


def test_an_interrupted_apply_completes_on_rerun(bf, monkeypatch, capsys):
    from memory import memory_tree_cli
    _mem(bf, "weld bracket fillet", vec=[0, 1, 0, 0])
    _mem(bf, "weld bracket preheat", vec=[0, 0.99, 0.1, 0])
    _mem(bf, "lonely memory", vec=[1, 0, 0, 0])
    path, _ = _described(bf)
    real = bf.tree.add_node
    calls = []

    def flaky(p, *a, **kw):
        calls.append(p)
        if len(calls) == 2:
            return {"success": False, "error": "disk hiccup"}
        return real(p, *a, **kw)
    monkeypatch.setattr(bf.tree, "add_node", flaky)
    assert memory_tree_cli.main(["apply", str(path)]) == 1
    assert capsys.readouterr().out.strip() == (
        f"ERROR node alpha/unsorted: disk hiccup — stopped after 1 node(s) (backup {bf.tmp / 'backups' / 'stamp'}); "
        f"re-run apply to complete")
    assert _rows(bf.db, "SELECT COUNT(*) AS n FROM memory_node_links")[0]["n"] == 0
    assert memory_tree_cli.main(["apply", str(path)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[1] == "OK node alpha/bracket-weld kept (already in the tree)"
    assert out[2].startswith('OK node alpha/unsorted added ("unsorted", ')
    assert out[3] == "OK 3 link(s) added, 0 already present, under 2 node(s)"
    assert out[-1] == "placed 3 of 3 active memories"


# --- maintain: the weekly upkeep (SIMP-D1-147) -------------------------------

@pytest.fixture
def up(bf, monkeypatch):
    """bf with the build switch off (the upkeep's draft and state file sit
    beside the temp memory.db; draft()'s own default folder moved to tmp too)
    and the grow step adding nodes as it did before SIMP-L3-090: these tests
    pin that machinery, kept behind GROW_ADDS_NODES. `report_only` is today's."""
    monkeypatch.setattr(bf, "MEMORY_DIR", bf.tmp / "memdir")
    monkeypatch.setattr(bf.tree, "TREE_BUILD_READY", False)
    monkeypatch.setattr(bf, "GROW_ADDS_NODES", True)
    return bf


@pytest.fixture
def report_only(bf, monkeypatch):
    """up as the module ships: the upkeep adds no group on its own (SIMP-L3-090)."""
    monkeypatch.setattr(bf, "MEMORY_DIR", bf.tmp / "memdir")
    monkeypatch.setattr(bf.tree, "TREE_BUILD_READY", False)
    return bf


def _counts(bf):
    return {t: _rows(bf.db, f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] for t in bf.TREE_TABLES}


def _links_of(bf, entry_id):
    return _rows(bf.db, "SELECT n.path, l.source FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
                        "WHERE l.entry_id = ? ORDER BY n.path", (entry_id,))


def _drafts(bf):
    """Draft files the upkeep left, beside memory.db or in draft()'s default folder."""
    return sorted(bf.tmp.glob("memory_tree_draft-*.yaml")) + sorted((bf.tmp / "memdir").glob("memory_tree_draft-*.yaml"))


def _state(bf):
    path = bf.tree_state_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _seed_memories(bf):
    _ticket(bf, "alpha", "ALPH-T9-001", subject="paint")
    ids = [_mem(bf, f"paint primer coat {n}", vec=[1, n / 10, 0, 0], tags=["ALPH-T9-001"]) for n in range(2)]
    ids += [_mem(bf, "weld bracket fillet", vec=[0, 1, 0, 0]), _mem(bf, "weld bracket preheat", vec=[0, 0.99, 0.1, 0])]
    ids += [_mem(bf, "office wifi password rotation"), _mem(bf, "global tooling fact", scope="simplex_mind")]
    return ids


def test_maintain_waits_on_an_empty_tree_until_the_build_is_ready(up):
    _seed_memories(up)
    before = _counts(up)
    result = up.maintain()
    assert (result["success"], result["build"], result["filed"], result["grown"], result["moved"]) == (
        True, "waiting", 0, [], 0)
    assert result["reason"] == "is switched off (memory_tree.TREE_BUILD_READY)"
    assert result["summary"] == ("not built: 6 active memories; the first build is switched off "
                                 "(memory_tree.TREE_BUILD_READY)")
    assert _counts(up) == before and up.backups == [] and _drafts(up) == []


def test_maintain_with_no_memories_does_nothing(up, monkeypatch):
    monkeypatch.setattr(up.tree, "TREE_BUILD_READY", True)
    result = up.maintain()
    assert (result["success"], result["build"]) == (True, "empty")
    assert result["summary"] == "no memories yet: nothing to build or file"
    assert not up.db.DB_PATH.exists()          # never created
    up.db.get_connection().close()             # an empty, migrated memory.db
    assert up.maintain()["build"] == "empty"
    assert up.backups == [] and _drafts(up) == []


def test_maintain_builds_the_tree_once_ready(up, monkeypatch):
    monkeypatch.setattr(up.tree, "TREE_BUILD_READY", True)
    ids = _seed_memories(up)
    result = up.maintain()
    assert (result["success"], result["build"], result["errors"]) == (True, "built", []), result
    assert up.backups == ["backup"] and result["backup"] == str(up.tmp / "backups" / "stamp")
    status = up.tree.tree_status()
    assert status["placed"] == status["active"] == len(ids) == result["placed"]
    assert result["summary"].startswith(f"built {result['nodes']} node(s), 6 of 6 active memories placed (backup ")
    nodes = _rows(up.db, "SELECT path, description FROM memory_nodes WHERE parent_path IS NOT NULL ORDER BY path")
    assert {n["path"] for n in nodes} >= {"alpha/paint", "alpha/unsorted"}
    assert all(n["description"] for n in nodes)
    described = {n["path"]: n["description"] for n in nodes}
    assert described["alpha/unsorted"] == up.tree.UNSORTED_DESCRIPTION
    assert described["alpha/paint"].startswith("Memories about ")
    assert {link["source"] for i in ids for link in _links_of(up, i)} == {"backfill"}
    # the filled draft stays as the record of the build
    assert _drafts(up) == [Path(result["draft"])]
    assert 'description: ""' not in Path(result["draft"]).read_text(encoding="utf-8")
    # the next upkeep finds it built
    again = up.maintain()
    assert (again["build"], again["filed"], up.backups) == ("exists", 0, ["backup"])


def test_maintain_on_a_built_tree_files_unlinked_memories_through_file_auto(up, monkeypatch):
    up.tree.add_node("alpha/fab", description="bracket tolerances and welding jigs")
    placed = _mem(up, "paint booth humidity")
    up.tree.link(placed, "alpha/fab", source="manual")
    near = _mem(up, "bracket tolerances for the frame jig")
    far = _mem(up, "anodized hinge pins")
    stray = _mem(up, "a memory of an unregistered project", scope="beta")
    calls = []
    real = up.tree.file_auto

    def spy(entry_id, content, scope, scopes=None):
        calls.append(entry_id)
        assert scopes == [scope]                              # the upkeep searches the memory's own scope only
        return real(entry_id, content, scope, scopes=scopes)
    monkeypatch.setattr(up.tree, "file_auto", spy)
    result = up.maintain()
    assert (result["success"], result["build"], result["filed"], result["unfiled"]) == (True, "exists", 2, 0)
    assert result["unregistered"] == {"beta": 1}             # counted apart, never sent to file_auto
    assert calls == [near, far]                              # the placed memory is not touched
    assert _links_of(up, near) == [{"path": "alpha/fab", "source": "write"}]
    assert _links_of(up, far) == [{"path": "alpha/unsorted", "source": "write"}]
    assert _links_of(up, placed) == [{"path": "alpha/fab", "source": "manual"}]
    assert _links_of(up, stray) == []
    assert result["summary"] == ("filed 2, 1 in unregistered scope(s) (beta); grew 0 node(s), "
                                 "moved 0 from unsorted")


def test_maintain_files_a_project_with_no_node_under_its_own_unsorted(up):
    """SIMP-D1-147: a project registered after the first build (no node of its
    own) gets <scope>/unsorted, its root made with it."""
    up.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    eid = _mem(up, "an alpha memory about anodized hinge pins")
    assert _rows(up.db, "SELECT path FROM memory_nodes WHERE scope = 'alpha'") == []
    result = up.maintain()
    assert (result["success"], result["filed"], result["unregistered"]) == (True, 1, {})
    assert _links_of(up, eid) == [{"path": "alpha/unsorted", "source": "write"}]
    assert {r["path"] for r in _rows(up.db, "SELECT path FROM memory_nodes WHERE scope = 'alpha'")} == {
        "alpha", "alpha/unsorted"}


def _unsorted_world(bf):
    """A built alpha tree whose unsorted node holds 3 alike memories, 2 others
    alike and one with no embedding."""
    bf.tree.add_node("alpha/paint", description="paint booth humidity")
    bf.tree.add_node("alpha/unsorted", description=bf.tree.UNSORTED_DESCRIPTION, allow_similar=True)
    weld = [_mem(bf, "weld bracket fillet size", vec=[0, 1, 0, 0]),
            _mem(bf, "weld bracket preheat", vec=[0, 0.99, 0.1, 0]),
            _mem(bf, "weld bracket grinding", vec=[0.05, 0.98, 0, 0.05])]
    pair = [_mem(bf, "harness connector pinout", vec=[0, 0, 0, 1]),
            _mem(bf, "harness connector crimp", vec=[0.1, 0, 0, 0.99])]
    bare = _mem(bf, "weld bracket notes with no embedding")
    for mid, source in zip(weld + pair + [bare], ["backfill", "write", "write", "write", "write", "write"]):
        assert bf.tree.link(mid, "alpha/unsorted", source=source)["success"]
    return weld, pair, bare


def test_grow_turns_three_alike_unsorted_memories_into_a_node(up):
    weld, pair, bare = _unsorted_world(up)
    result = up.maintain()
    assert result["success"] and result["errors"] == [], result
    assert len(result["grown"]) == 1 and result["moved"] == 3
    path = result["grown"][0]
    assert path.startswith("alpha/") and path.count("/") == 1 and path != "alpha/unsorted"
    assert "weld" in path and "bracket" in path
    node = _rows(up.db, "SELECT name, description, parent_path FROM memory_nodes WHERE path = ?", (path,))[0]
    assert node["parent_path"] == "alpha" and node["name"] == path.split("/")[1].replace("-", " ")
    assert node["description"].startswith("Memories about ")
    # moved with the source their unsorted link had
    assert [_links_of(up, m) for m in weld] == [[{"path": path, "source": "backfill"}],
                                                [{"path": path, "source": "write"}],
                                                [{"path": path, "source": "write"}]]
    # two alike are not enough; no embedding stays
    for mid in pair + [bare]:
        assert _links_of(up, mid) == [{"path": "alpha/unsorted", "source": "write"}]
    assert result["summary"] == f"filed 0; grew 1 node(s) ({path}), moved 3 from unsorted"
    # the next run finds nothing more to grow
    again = up.maintain()
    assert (again["grown"], again["moved"]) == ([], 0)


def test_grow_names_a_new_node_clear_of_its_siblings(up):
    weld, _, _ = _unsorted_world(up)
    first = up.maintain()["grown"][0]
    # three more alike memories whose top terms are the same: the name moves on
    more = [_mem(up, "weld bracket fillet size again", vec=[0, 1, 0, 0]),
            _mem(up, "weld bracket preheat again", vec=[0, 0.99, 0.1, 0]),
            _mem(up, "weld bracket grinding again", vec=[0.05, 0.98, 0, 0.05])]
    for mid in more:
        up.tree.link(mid, "alpha/unsorted", source="write")
    result = up.maintain()
    assert result["success"], result
    assert len(result["grown"]) == 1 and result["grown"][0] != first


def test_dry_run_writes_nothing_on_a_built_tree(up):
    _unsorted_world(up)
    loose = _mem(up, "anodized hinge pins")
    before = _counts(up), _rows(up.db, "SELECT * FROM memory_node_links ORDER BY entry_id, node_id")
    result = up.maintain(dry_run=True)
    assert (result["success"], result["dry_run"], result["filed"], result["moved"]) == (True, True, 1, 3)
    assert len(result["grown"]) == 1
    assert (_counts(up), _rows(up.db, "SELECT * FROM memory_node_links ORDER BY entry_id, node_id")) == before
    assert _links_of(up, loose) == []
    assert result["summary"] == (f"would file 1; would grow 1 node(s) ({result['grown'][0]}), would move 3 "
                                 "from unsorted (dry run, nothing written)")
    # the real run does what the dry run said
    real = up.maintain()
    assert (real["filed"], real["grown"], real["moved"]) == (1, result["grown"], 3)


def test_dry_run_of_a_build_writes_nothing(up, monkeypatch):
    monkeypatch.setattr(up.tree, "TREE_BUILD_READY", True)
    _seed_memories(up)
    before = _counts(up)
    result = up.maintain(dry_run=True)
    assert (result["success"], result["build"], result["placed"]) == (True, "built", 6), result
    assert "draft" not in result and "backup" not in result
    assert result["summary"].startswith("would build ") and result["summary"].endswith("(dry run, nothing written)")
    assert _counts(up) == before and up.backups == [] and _drafts(up) == []


@pytest.mark.parametrize("broken", ["_build_step", "_file_step", "_grow_step"])
def test_a_step_that_raises_is_reported_and_the_others_still_run(up, monkeypatch, broken):
    weld, _, _ = _unsorted_world(up)
    loose = _mem(up, "anodized hinge pins")

    def boom(dry_run, result):
        raise RuntimeError("disk gone")
    monkeypatch.setattr(up, broken, boom)
    result = up.maintain()
    step = {"_build_step": "build", "_file_step": "file", "_grow_step": "grow"}[broken]
    assert result["success"] is False
    assert result["errors"] == [f"{step}: RuntimeError: disk gone"]
    assert result["summary"].endswith(f"; 1 error(s): {step}: RuntimeError: disk gone")
    assert (result["filed"] == 1) is (broken != "_file_step")
    assert (result["moved"] == 3) is (broken != "_grow_step")
    assert (_links_of(up, loose) != []) is (broken != "_file_step")


def test_maintain_never_raises(up, monkeypatch):
    monkeypatch.setattr(up, "_ro_connect", lambda path: (_ for _ in ()).throw(sqlite3.OperationalError("locked")))
    _mem(up, "a memory")
    result = up.maintain()
    assert (result["success"], result["build"]) == (False, "error")
    assert result["errors"] == ["build: OperationalError: locked"]
    assert result["summary"] == "not built; 1 error(s): build: OperationalError: locked"


def test_maintain_cli_prints_the_summary_and_exits_by_success(up, monkeypatch, capsys):
    from memory import memory_tree_cli
    _unsorted_world(up)
    assert memory_tree_cli.main(["maintain", "--dry-run"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 1 and out[0].startswith("OK would file 0; would grow 1 node(s)")
    assert memory_tree_cli.main(["maintain", "--dry-run", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["success"], data["dry_run"], data["moved"]) == (True, True, 3)

    def boom(dry_run, result):
        raise RuntimeError("disk gone")
    monkeypatch.setattr(up, "_grow_step", boom)
    assert memory_tree_cli.main(["maintain"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("ERROR filed 0; grew 0 node(s), moved 0 from unsorted; 1 error(s): grow:")
    assert out[1:] == ["  grow: RuntimeError: disk gone"]
    assert memory_tree_cli.main(["maintain", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["errors"] == ["grow: RuntimeError: disk gone"]


def _alike_in_unsorted(bf, contents):
    """Three alike memories in alpha/unsorted, one per content (the same words
    in other orders: identical contents are refused)."""
    vecs = ([0, 1, 0, 0], [0, 0.99, 0.1, 0], [0.05, 0.98, 0, 0.05])
    ids = [_mem(bf, content, vec=v) for content, v in zip(contents, vecs)]
    for mid in ids:
        assert bf.tree.link(mid, "alpha/unsorted", source="write")["success"]
    return ids


def test_grow_takes_more_terms_when_every_pair_is_taken(up, monkeypatch):
    """Every two-term name is a path a merged node still holds: the first three
    terms make the name, no near-duplicate allowed."""
    up.tree.add_node("alpha/paint", description="paint booth humidity")
    up.tree.add_node("alpha/unsorted", description=up.tree.UNSORTED_DESCRIPTION, allow_similar=True)
    ids = _alike_in_unsorted(up, ["fan jig zygomorphically", "jig zygomorphically fan", "zygomorphically fan jig"])
    scorer = up._TermScorer(_rows(up.db, "SELECT id, content, scope, expires_at FROM memory_entries"))
    parts = up._slug_parts(scorer.terms(ids, "alpha"))
    scorer.close()
    assert len(parts) == 3
    for a, b in [(0, 1), (0, 2), (1, 2)]:
        path = f"alpha/{parts[a]}-{parts[b]}"
        assert up.tree.add_node(path, allow_similar=True)["success"]
        assert up.tree.merge_node(path, "alpha/paint")["success"]           # deactivated: the path stays taken
    calls = []
    real = up.tree.add_node

    def spy(path, **kw):
        calls.append((path, kw.get("allow_similar")))
        return real(path, **kw)
    monkeypatch.setattr(up.tree, "add_node", spy)
    result = up.maintain()
    assert result["success"], result
    assert result["grown"] == ["alpha/" + "-".join(parts)] and result["moved"] == 3
    assert calls == [("alpha/" + "-".join(parts), False)]
    assert all(_links_of(up, m) == [{"path": "alpha/" + "-".join(parts), "source": "write"}] for m in ids)


def test_grow_adds_a_similar_name_rather_than_leave_a_group_in_unsorted(up, monkeypatch):
    """Two terms, their name taken by an active sibling and no longer name to
    try: the draft's suffixed name is added with allow_similar."""
    up.tree.add_node("alpha/unsorted", description=up.tree.UNSORTED_DESCRIPTION, allow_similar=True)
    ids = _alike_in_unsorted(up, ["weld bracket", "bracket weld", "weld bracket weld bracket"])
    scorer = up._TermScorer(_rows(up.db, "SELECT id, content, scope, expires_at FROM memory_entries"))
    parts = up._slug_parts(scorer.terms(ids, "alpha"))
    scorer.close()
    taken = "alpha/" + "-".join(parts)
    assert len(parts) == 2 and up.tree.add_node(taken)["success"]
    calls = []
    real = up.tree.add_node

    def spy(path, **kw):
        calls.append((path, kw.get("allow_similar")))
        return real(path, **kw)
    monkeypatch.setattr(up.tree, "add_node", spy)
    result = up.maintain()
    assert result["success"], result
    assert result["grown"] == [f"{taken}-2"] and result["moved"] == 3
    assert calls == [(f"{taken}-2", True)]
    assert all(_links_of(up, m) == [{"path": f"{taken}-2", "source": "write"}] for m in ids)
    assert up.maintain(dry_run=True)["grown"] == []          # nothing left in unsorted to grow


# --- fix round 1: an interrupted first build, the run record, the CLI route ---

def _seeded_build(up, monkeypatch):
    monkeypatch.setattr(up.tree, "TREE_BUILD_READY", True)
    return _seed_memories(up)


@pytest.mark.parametrize("where", ["add_node-raises", "link_many-fails"])
def test_an_interrupted_first_build_is_resumed_not_treated_as_built(up, monkeypatch, where):
    ids = _seeded_build(up, monkeypatch)
    calls = []
    real_file_auto = up.tree.file_auto
    monkeypatch.setattr(up.tree, "file_auto", lambda *a, **k: calls.append(a) or real_file_auto(*a, **k))
    real_add, real_many = up.tree.add_node, up.tree.link_many
    added = []
    if where == "add_node-raises":
        def add_node(path, **kw):
            if added:
                raise sqlite3.OperationalError("database is locked")
            added.append(path)
            return real_add(path, **kw)
        monkeypatch.setattr(up.tree, "add_node", add_node)
    else:
        monkeypatch.setattr(up.tree, "link_many", lambda pairs, source="backfill": {"success": False,
                                                                                    "error": "disk full"})
    first = up.maintain()
    assert (first["success"], first["build"]) == (False, "error")
    assert _tree_state_nodes(up) >= 1                                 # a partial tree is left behind
    build = _state(up)["build"]
    assert build["status"] == "in_progress" and Path(build["draft"]).is_file()
    assert first["summary"].startswith(f"first build incomplete (draft {build['draft']}): the next upkeep finishes it")
    assert calls == [] and _rows(up.db, "SELECT * FROM memory_node_links") == []   # no file, no grow
    assert _state(up)["tree_maintain"]["error"]
    # a second upkeep while it still fails stays unbuilt, files nothing
    if where == "link_many-fails":
        again = up.maintain()
        assert again["build"] == "error" and again["resumed"] and calls == []
    monkeypatch.setattr(up.tree, "add_node", real_add)
    monkeypatch.setattr(up.tree, "link_many", real_many)
    done = up.maintain()
    assert (done["success"], done["build"], done["resumed"]) == (True, "built", True), done
    assert done["summary"].startswith("finished the interrupted build: ")
    status = up.tree.tree_status()
    assert status["placed"] == status["active"] == len(ids)
    assert {link["source"] for i in ids for link in _links_of(up, i)} == {"backfill"}   # the draft's placement
    assert _state(up)["build"]["status"] == "complete" and _drafts(up) == [Path(build["draft"])]
    assert up.maintain()["build"] == "exists"


def _tree_state_nodes(bf):
    return _rows(bf.db, "SELECT COUNT(*) AS n FROM memory_nodes WHERE parent_path IS NOT NULL")[0]["n"]


def test_a_refused_first_build_leaves_no_draft_and_drafts_afresh(up, monkeypatch):
    """Review minor 5: apply refused before writing anything: the draft is
    removed and no build is left to resume, so drafts do not pile up."""
    _seeded_build(up, monkeypatch)
    real_check = up._check
    monkeypatch.setattr(up, "_check", lambda data, conn: (real_check(data, conn)[0], ["a sibling is too similar"]))
    for _ in range(2):
        result = up.maintain()
        assert (result["success"], result["build"]) == (False, "error")
        assert "a sibling is too similar" in result["errors"][0]
        assert result["summary"].startswith("not built; 1 error(s): build: ")
        assert _drafts(up) == [] and "build" not in _state(up)
        assert _counts(up) == {t: 0 for t in up.TREE_TABLES}
    monkeypatch.setattr(up, "_check", real_check)
    assert up.maintain()["build"] == "built"


def test_a_raise_mid_build_counts_as_unbuilt(up, monkeypatch):
    """The except branch: a build that raised after its first node is not a
    built tree, so file and grow do not run on it."""
    _seeded_build(up, monkeypatch)
    real_add = up.tree.add_node
    state = {"n": 0}

    def add_node(path, **kw):
        state["n"] += 1
        if state["n"] == 2:
            raise RuntimeError("embedding backend crashed")
        return real_add(path, **kw)
    monkeypatch.setattr(up.tree, "add_node", add_node)
    ran = []
    monkeypatch.setattr(up, "_file_step", lambda dry_run, result: ran.append("file"))
    result = up.maintain()
    assert result["errors"] == ["build: RuntimeError: embedding backend crashed"]
    assert ran == [] and _tree_state_nodes(up) == 1
    assert result["summary"].startswith("first build incomplete (draft ")


def test_every_real_run_records_itself_and_a_dry_run_does_not(up, monkeypatch):
    from memory import memory_tree_cli
    _unsorted_world(up)
    assert up.maintain(dry_run=True)["success"] and _state(up) is None
    assert memory_tree_cli.main(["maintain"]) == 0
    upkeep = _state(up)["tree_maintain"]
    assert upkeep["error"] is None and upkeep["summary"].startswith("filed 0; grew 1 node(s)")
    monkeypatch.setattr(up, "_grow_step", lambda dry_run, result: (_ for _ in ()).throw(RuntimeError("disk gone")))
    assert memory_tree_cli.main(["maintain"]) == 1
    assert _state(up)["tree_maintain"]["error"] == "grow: RuntimeError: disk gone"


def test_simplex_memory_tree_maintain_reaches_the_upkeep(up, capsys):
    """Review: the `simplex memory tree maintain` route through the dispatcher
    (cli.py COMMANDS[("memory", "tree")]) to memory_tree_cli and maintain."""
    from simplex_cli import cli
    _unsorted_world(up)
    assert cli.main(["memory", "tree", "maintain", "--dry-run", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["success"], data["dry_run"], data["build"], data["moved"]) == (True, True, "exists", 3)


# --- fix round 2: a stale draft never wedges the build; nothing is filed into a half-built tree ---

def _interrupt_by_link_failure(up, monkeypatch):
    """A first build whose nodes are all added and whose links failed."""
    real_many = up.tree.link_many
    monkeypatch.setattr(up.tree, "link_many", lambda pairs, source="backfill": {"success": False,
                                                                                "error": "disk full"})
    assert up.maintain()["build"] == "error"
    monkeypatch.setattr(up.tree, "link_many", real_many)
    build = _state(up)["build"]
    assert build["status"] == "in_progress" and _tree_state_nodes(up) >= 1
    return build


def _draft_ids(path):
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return {m for n in data["nodes"] for m in (n["memories"] or [])}


def test_a_resume_drops_ids_retired_deleted_or_rescoped_since_the_draft(up, monkeypatch):
    ids = _seeded_build(up, monkeypatch)
    paint0, paint1, weld0, weld1, wifi, shared = ids
    build = _interrupt_by_link_failure(up, monkeypatch)
    assert {paint0, weld0, shared} <= _draft_ids(build["draft"])
    # the week between: the sweep retires one, one is deleted outright, one changes scope
    assert up.db.retire_entry(paint0, "weekly sweep")["success"]
    assert up.db.delete_entry(weld0, soft_delete=False)["success"]
    assert up.db.update_entry(shared, scope="alpha")["success"]          # its draft node is simplex_mind's
    done = up.maintain()
    assert (done["success"], done["build"], done["resumed"]) == (True, "built", True), done
    assert sorted(done["dropped"]) == sorted([paint0, weld0, shared])
    assert "3 id(s) no longer filable dropped from the draft" in done["summary"]
    assert _draft_ids(build["draft"]) & {paint0, weld0, shared} == set()   # the recorded draft is brought up to date
    assert _state(up)["build"]["status"] == "complete"
    # the build placed what it still could; the file step filed the re-scoped memory in its new scope
    for mid in (paint1, weld1, wifi):
        assert [link["source"] for link in _links_of(up, mid)] == ["backfill"]
    assert [link["path"].split("/")[0] for link in _links_of(up, shared)] == ["alpha"]
    assert done["filed"] == 1
    status = up.tree.tree_status()
    assert status["placed"] == status["active"] == 4


def test_a_dry_run_resume_leaves_the_recorded_draft_alone(up, monkeypatch):
    ids = _seeded_build(up, monkeypatch)
    build = _interrupt_by_link_failure(up, monkeypatch)
    before = Path(build["draft"]).read_text(encoding="utf-8")
    assert up.db.retire_entry(ids[0], "weekly sweep")["success"]
    result = up.maintain(dry_run=True)
    assert (result["success"], result["build"], result["dropped"]) == (True, "built", [ids[0]])
    assert result["summary"].startswith("would finish the interrupted build: ")
    assert Path(build["draft"]).read_text(encoding="utf-8") == before
    assert _state(up)["build"]["status"] == "in_progress"


@pytest.mark.parametrize("damage", ["gone", "unreadable"])
def test_an_unusable_draft_with_no_node_written_starts_over(up, monkeypatch, damage):
    """Cut short before its first node: nothing of the build is in memory.db,
    so a draft that cannot be applied is discarded and a fresh build runs."""
    ids = _seeded_build(up, monkeypatch)
    real_add = up.tree.add_node

    def refuse_first(path, **kw):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(up.tree, "add_node", refuse_first)
    assert up.maintain()["build"] == "error"
    monkeypatch.setattr(up.tree, "add_node", real_add)
    old = Path(_state(up)["build"]["draft"])
    assert _state(up)["build"]["status"] == "in_progress" and _tree_state_nodes(up) == 0
    if damage == "gone":
        old.unlink()
    else:
        old.write_text("nodes: [unclosed\n", encoding="utf-8")
    result = up.maintain()
    assert (result["success"], result["build"]) == (True, "built"), result
    assert result["restarted"] and "(started over: " in result["summary"]
    # one draft left, the fresh one (it may reuse the old name within the same second)
    assert _drafts(up) == [Path(_state(up)["build"]["draft"])]
    assert _draft_ids(_state(up)["build"]["draft"]) == set(ids)
    assert _state(up)["build"]["status"] == "complete"
    status = up.tree.tree_status()
    assert status["placed"] == status["active"] == len(ids)


def test_an_unusable_draft_with_nodes_written_stays_in_progress(up, monkeypatch):
    _seeded_build(up, monkeypatch)
    build = _interrupt_by_link_failure(up, monkeypatch)
    Path(build["draft"]).write_text("nodes: [unclosed\n", encoding="utf-8")
    result = up.maintain()
    assert (result["success"], result["build"]) == (False, "error")
    assert "restarted" not in result and _state(up)["build"]["status"] == "in_progress"
    assert result["summary"].startswith("first build incomplete (draft ")


def test_nothing_is_filed_into_a_half_built_tree(up, monkeypatch):
    """Review (piece 1's file_auto): while the first build is incomplete a new
    memory is not filed; the upkeep files it once the build completes."""
    _seeded_build(up, monkeypatch)
    _interrupt_by_link_failure(up, monkeypatch)
    assert up.tree.tree_built() is False
    late = _mem(up, "paint primer coat written during the gap")
    assert up.tree.file_auto(late, "paint primer coat written during the gap", "alpha") is None
    assert _links_of(up, late) == []
    from memory import memory_write
    r = memory_write.write_to_memory("weld bracket preheat written during the gap", scope="alpha",
                                     log_to_file=False)
    assert r["success"] and up.tree.links_of(r["db_result"]["entry"]["id"]) == []
    done = up.maintain()
    assert done["build"] == "built" and done["filed"] == 2
    assert _links_of(up, late) and up.tree.tree_built() is True


# --- final fix round: unregistered scopes in grow and resume; brain memories stay in their scope ---

def test_grow_leaves_the_unsorted_node_of_an_unregistered_scope_alone(up, monkeypatch):
    """Final review M1: a project removed from projects.yaml keeps its unsorted
    node; grow no longer tries (and fails) to add a node there every week."""
    weld, pair, bare = _unsorted_world(up)
    monkeypatch.setattr(up.tree, "known_scopes", lambda: ["simplex_mind", "you"])     # alpha removed from projects.yaml
    result = up.maintain()
    assert (result["success"], result["errors"], result["grown"], result["moved"]) == (True, [], [], 0)
    assert result["skipped_unsorted"] == ["alpha/unsorted"]
    assert result["summary"].endswith("moved 0 from unsorted (alpha/unsorted of unregistered scope(s) left as is)")
    for mid in weld + pair + [bare]:
        assert _links_of(up, mid)[0]["path"] == "alpha/unsorted"
    assert _state(up)["tree_maintain"]["error"] is None


def test_a_resume_drops_the_nodes_of_a_scope_removed_since_the_draft(up, monkeypatch):
    """Final review F11: a project removed from projects.yaml during an
    interrupted build no longer wedges the resume; its nodes and their
    memories leave the draft, the rest of the build completes."""
    ids = _seeded_build(up, monkeypatch)
    alpha_ids, shared = ids[:5], ids[5]
    build = _interrupt_by_link_failure(up, monkeypatch)
    alpha_nodes = [r["path"] for r in _rows(up.db, "SELECT path FROM memory_nodes WHERE scope = 'alpha' "
                                                   "AND parent_path IS NOT NULL")]
    assert alpha_nodes
    monkeypatch.setattr(up.tree, "known_scopes", lambda: ["simplex_mind", "you"])
    done = up.maintain()
    assert (done["success"], done["build"], done["resumed"]) == (True, "built", True), done
    assert sorted(done["dropped_nodes"]) == sorted(alpha_nodes)
    assert sorted(done["dropped"]) == sorted(alpha_ids)
    assert f"{len(alpha_nodes)} node(s) of unregistered scope(s) dropped" in done["summary"]
    assert [link["source"] for link in _links_of(up, shared)] == ["backfill"]
    assert done["unregistered"] == {"alpha": 5} and done["unfiled"] == 0
    assert _state(up)["build"]["status"] == "complete"
    data = yaml.safe_load(Path(build["draft"]).read_text(encoding="utf-8"))
    assert all(not n["path"].startswith("alpha/") for n in data["nodes"])


def test_a_resume_whose_every_node_was_dropped_still_reads(up, monkeypatch):
    _seeded_build(up, monkeypatch)
    build = _interrupt_by_link_failure(up, monkeypatch)
    conn = up._ro_connect(up.db.DB_PATH)
    try:
        assert up._refresh_draft(Path(build["draft"]), up.tmp / "copy.yaml", conn) == ([], [])   # nothing to drop
        monkeypatch.setattr(up.tree, "known_scopes", lambda: [])
        dropped, nodes = up._refresh_draft(Path(build["draft"]), up.tmp / "copy.yaml", conn)
    finally:
        conn.close()
    assert nodes and len(dropped) == 6
    data = yaml.safe_load((up.tmp / "copy.yaml").read_text(encoding="utf-8"))
    assert data["nodes"] == [] and data["version"] == up.DRAFT_VERSION


def test_the_upkeep_files_a_brain_memory_under_brain_nodes_only(up, on_branch):
    """Final review M2: the unattended file step does not file a brain memory
    under the project active when the job runs, and since SIMP-D1-180 a write
    in a session does not either (the old global exception is gone)."""
    up.tree.add_node("simplex_mind/tools", description="paint booth humidity")
    up.tree.add_node("alpha/fab", description="bracket tolerances and welding jigs")
    on_branch("alpha-branch")                                  # alpha is the active project at that hour
    unattended = _mem(up, "bracket tolerances for the frame jig", scope="simplex_mind")
    in_session = _mem(up, "bracket tolerances for the welding jig", scope="simplex_mind")
    assert up.tree.file_auto(in_session, "bracket tolerances for the welding jig",
                             "simplex_mind")["path"] == "simplex_mind/unsorted"
    result = up.maintain()
    assert (result["success"], result["filed"]) == (True, 1)
    assert _links_of(up, unattended) == [{"path": "simplex_mind/unsorted", "source": "write"}]


# --- the upkeep adds no group on its own (SIMP-L3-090) ---

def test_grow_step_only_reports_the_groups_waiting_in_unsorted(report_only, capsys):
    """Reproduces the report: the 2026-12-07 dry run on L3 would have added ai-infra/count-stage,
    estimate-qwen and top-chip by itself."""
    up = report_only
    assert up.GROW_ADDS_NODES is False
    weld, pair, bare = _unsorted_world(up)
    before = _counts(up)
    result = up.maintain()
    assert result["success"] and result["errors"] == [], result
    assert (result["grown"], result["moved"]) == ([], 0)
    assert [(g["scope"], sorted(g["memories"])) for g in result["waiting"]] == [("alpha", sorted(weld))]
    assert "weld" in result["waiting"][0]["terms"]
    assert result["summary"] == ("filed 0; 1 group(s) of alike memories in unsorted wait for a name "
                                 "(alpha: 3 memories)")
    assert "grew" not in result["summary"] and "grow" not in result["summary"]
    assert _counts(up) == before                               # no node, no link, no keyword written
    for mid in weld:
        assert [row["path"] for row in _links_of(up, mid)] == ["alpha/unsorted"]
    assert up.maintain(dry_run=True)["waiting"] == result["waiting"]   # a dry run reports the same
    from memory import memory_tree_cli
    assert memory_tree_cli.main(["maintain"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("OK filed 0; 1 group(s) of alike memories in unsorted wait for a name")
    assert out[1].startswith(f"  WAITING alpha: {' '.join(result['waiting'][0]['memories'])} (about: ")


def test_nothing_waiting_says_so(report_only):
    result = report_only.maintain()
    assert result["waiting"] == []
