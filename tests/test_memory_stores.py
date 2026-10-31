"""Memory stores, one SQLite file per scope (SIMP-D1-180, piece 3a):
project_resolver.get_memory_db_path, the two layouts memory_db detects
(combined: one file holds every scope; split: one file per scope), use_db on a
file or a folder, the store API (store_path, stores, store_files, read_scopes,
locate_entry) and every lookup, merge and move across stores. Every path is
under tmp_path; conftest pins the machine id to T9."""
import sqlite3

import pytest

import project_resolver
from memory import memory_db


def _yaml(root, projects):
    """projects.yaml under `root` with `projects` {name: (path, prefix)}; the
    resolver points at it and at `root` as the brain."""
    lines = ["machine: T9", "projects:"]
    for name, (path, prefix) in projects.items():
        lines += [f"  {name}:", f"    path: {path}", f"    ticket_prefix: {prefix}"]
    (root / "projects.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return root / "projects.yaml"


@pytest.fixture
def brain(tmp_path, monkeypatch):
    """A temp brain root with alpha (folder present), beta (folder present)
    and gamma (folder missing: another machine's path) registered."""
    root = tmp_path / "brain"
    (root / "database" / "memory").mkdir(parents=True)
    alpha, beta = tmp_path / "alpha", tmp_path / "beta"
    alpha.mkdir()
    beta.mkdir()
    yaml_path = _yaml(root, {"alpha": (alpha, "ALPH"), "beta": (beta, "BETA"),
                             "gamma": (tmp_path / "nowhere" / "gamma", "GAMM")})
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(project_resolver, "_REPO_ROOT", root)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    monkeypatch.setattr(project_resolver, "_machine_cache", ...)
    monkeypatch.setattr(project_resolver, "_branch_cache", "develop")
    return {"root": root, "alpha": alpha, "beta": beta, "gamma": tmp_path / "nowhere" / "gamma",
            "mem_dir": root / "database" / "memory"}


@pytest.fixture
def live_split(brain, monkeypatch):
    """memory_db as on a machine after piece 4: MEMORY_DIR/memory.db is gone,
    so every store is at the resolver's path."""
    monkeypatch.setattr(memory_db, "MEMORY_DIR", brain["mem_dir"])
    monkeypatch.setattr(memory_db, "DB_PATH", brain["mem_dir"] / "memory.db")
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    return brain


@pytest.fixture
def folder(brain, tmp_path, monkeypatch):
    """memory_db in the split layout inside a temp folder (as use_db(folder))."""
    path = tmp_path / "stores"
    path.mkdir()
    monkeypatch.setattr(memory_db, "DB_PATH", path)
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    return path


def _files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def _rows(path, sql, params=()):
    conn = sqlite3.connect(path)
    try:
        return [tuple(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


# --- where each store lives -------------------------------------------------

def test_memory_db_path_for_each_kind_of_scope(brain, tmp_path):
    before = _files(tmp_path)
    root = brain["root"]
    assert project_resolver.get_memory_db_path("alpha") == brain["alpha"] / "database" / "memory.db"
    assert project_resolver.get_memory_db_path("gamma") == brain["gamma"] / "database" / "memory.db"
    assert project_resolver.get_memory_db_path("simplex_mind") == root / "database" / "memory.db"
    assert project_resolver.get_memory_db_path("you") == root / "database" / "memory" / "you.db"
    assert project_resolver.get_memory_db_path("omega-2") == root / "database" / "memory" / "scopes" / "omega-2.db"
    assert project_resolver.get_memory_scopes_dir() == root / "database" / "memory" / "scopes"
    for bad in ("", "  ", None, "../escape", "a/b", ".hidden"):
        with pytest.raises(ValueError):
            project_resolver.get_memory_db_path(bad)
    assert _files(tmp_path) == before          # nothing created, not even a folder
    assert not (root / "database" / "memory" / "scopes").exists()


def test_a_registered_simplex_mind_uses_its_projects_yaml_path(brain, tmp_path, monkeypatch):
    other = tmp_path / "brain-elsewhere"
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", _yaml(brain["root"], {"simplex_mind": (other, "SIMP")}))
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    assert project_resolver.get_memory_db_path("simplex_mind") == other / "database" / "memory.db"


# --- the two layouts ----------------------------------------------------------

def _old_file(path, rows):
    """The old combined file at `path` with the memory_entries table and `rows` rows."""
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE memory_entries (id TEXT PRIMARY KEY, content TEXT)")
    conn.executemany("INSERT INTO memory_entries VALUES (?, ?)", [(f"SIMP-M-T9-{i:03d}", "x") for i in range(rows)])
    conn.commit()
    conn.close()


def test_a_stray_empty_old_file_does_not_switch_the_split_layout_back(live_split):
    """Review finding 1: a sqlite3.connect on the absent combined file (memory_recall._touch) leaves a
    0-byte file; it, a table-less file and an empty table all keep the split layout, read-only."""
    old = live_split["mem_dir"] / "memory.db"
    assert memory_db.add_entry("a split fact that must stay visible", scope="simplex_mind")["success"]
    sqlite3.connect(old).close()                                     # the stray 0-byte file
    assert old.stat().st_size == 0 and memory_db.layout() == memory_db.SPLIT
    assert old.stat().st_size == 0                                   # the check created nothing in it
    assert memory_db.list_entries(project_scope="*")["total"] == 1
    conn = sqlite3.connect(old)
    conn.execute("CREATE TABLE other (x)")
    conn.commit()
    conn.close()
    assert memory_db.layout() == memory_db.SPLIT                     # no memory_entries table
    old.unlink()
    _old_file(old, 0)
    assert memory_db.layout() == memory_db.SPLIT                     # the table, no row
    assert _rows(old, "PRAGMA user_version") == [(0,)]               # never opened for writing or migrated
    old.unlink()
    _old_file(old, 1)
    assert memory_db.layout() == memory_db.COMBINED


def test_live_layout_is_combined_while_the_old_file_exists_and_split_once_it_is_gone(live_split):
    old = live_split["mem_dir"] / "memory.db"
    _old_file(old, 1)
    assert memory_db.layout() == memory_db.COMBINED
    assert memory_db.store_path("alpha") == memory_db.store_path("you") == old
    old.unlink()
    assert memory_db.layout() == memory_db.SPLIT
    assert memory_db.store_path("alpha") == live_split["alpha"] / "database" / "memory.db"
    assert memory_db.store_path("simplex_mind") == live_split["root"] / "database" / "memory.db"
    assert memory_db.store_path("global") == memory_db.store_path("simplex_mind")   # the name before v8
    assert memory_db.store_path("you") == live_split["mem_dir"] / "you.db"
    assert memory_db.store_path("omega") == live_split["mem_dir"] / "scopes" / "omega.db"
    assert memory_db.node_store("alpha/fab/jigs") == memory_db.store_path("alpha")
    for bad in (None, "", "*", "auto"):
        with pytest.raises(ValueError):
            memory_db.store_path(bad)
    assert not old.exists() and not (live_split["alpha"] / "database").exists()


def test_any_other_file_is_combined_and_a_folder_is_split(tmp_path, monkeypatch):
    path = tmp_path / "fixture.db"                       # not the live default: combined even before it exists
    monkeypatch.setattr(memory_db, "DB_PATH", path)
    assert memory_db.layout() == memory_db.COMBINED
    memory_db.get_connection().close()
    assert path.is_file() and memory_db.store_files() == [path]
    monkeypatch.setattr(memory_db, "DB_PATH", tmp_path)
    assert memory_db.layout() == memory_db.SPLIT
    assert memory_db.store_path("alpha") == tmp_path / "alpha.db"


def test_use_db_on_a_file_and_on_a_folder(brain, tmp_path, monkeypatch):
    live = tmp_path / "live.db"
    monkeypatch.setattr(memory_db, "DB_PATH", live)
    memory_db.add_entry("the live fact", scope="alpha")
    copy = tmp_path / "copy.db"
    sqlite3.connect(copy).close()
    with memory_db.use_db(copy):
        assert memory_db.layout() == memory_db.COMBINED and memory_db.store_path("alpha") == copy
        memory_db.add_entry("a fact in the copy", scope="alpha")
    stores = tmp_path / "copies"
    stores.mkdir()
    with memory_db.use_db(stores) as active:
        assert active == stores and memory_db.copy_in_use() == stores
        assert memory_db.layout() == memory_db.SPLIT and memory_db._schema_ready == set()
        assert memory_db.store_path("alpha") == stores / "alpha.db"
        memory_db.add_entry("a fact in the folder", scope="alpha")
        with pytest.raises(RuntimeError, match="needs a scope"):
            memory_db.get_connection()
    assert memory_db.DB_PATH == live and memory_db.copy_in_use() is None
    assert _rows(live, "SELECT content FROM memory_entries") == [("the live fact",)]
    assert _rows(copy, "SELECT content FROM memory_entries") == [("a fact in the copy",)]
    assert _rows(stores / "alpha.db", "SELECT content FROM memory_entries") == [("a fact in the folder",)]
    assert [p.name for p in stores.glob("*.db")] == ["alpha.db"]


def test_use_db_refuses_a_missing_folder_and_a_folder_of_live_stores(live_split, tmp_path):
    with pytest.raises(ValueError, match="no database file"):
        with memory_db.use_db(tmp_path / "missing"):
            pass
    assert not (tmp_path / "missing").exists()
    for live in (live_split["mem_dir"], live_split["root"] / "database", live_split["alpha"] / "database"):
        live.mkdir(parents=True, exist_ok=True)
        with pytest.raises(ValueError, match="live memory stores"):
            with memory_db.use_db(live):
                pass


# --- the store API ------------------------------------------------------------

def test_stores_in_the_combined_layout_list_each_scope_on_one_file(brain, tmp_path, monkeypatch):
    path = tmp_path / "one.db"
    monkeypatch.setattr(memory_db, "DB_PATH", path)
    assert memory_db.stores() == [] and memory_db.store_files() == []
    for scope in ("omega", "alpha", "you", "simplex_mind"):
        memory_db.add_entry(f"a fact of {scope} for the store list", scope=scope)
    assert memory_db.stores() == [("you", path), ("simplex_mind", path), ("alpha", path), ("omega", path)]
    assert memory_db.store_files() == [path]
    assert list(memory_db.read_scopes(None, "SELECT COUNT(*) FROM memory_entries"))[0][0] == 4   # read once


def test_stores_in_the_split_layout_skip_a_missing_project_folder(live_split):
    root = live_split["root"]
    assert memory_db.stores() == []
    assert memory_db.stores(existing_only=False) == [
        ("you", root / "database" / "memory" / "you.db"), ("simplex_mind", root / "database" / "memory.db"),
        ("alpha", live_split["alpha"] / "database" / "memory.db"),
        ("beta", live_split["beta"] / "database" / "memory.db")]          # gamma's folder is missing
    for scope in ("beta", "omega", "you"):
        assert memory_db.add_entry(f"a fact of {scope} for the split list", scope=scope)["success"]
    assert memory_db.stores() == [("you", root / "database" / "memory" / "you.db"),
                                  ("beta", live_split["beta"] / "database" / "memory.db"),
                                  ("omega", root / "database" / "memory" / "scopes" / "omega.db")]
    assert memory_db.store_files() == [path for _, path in memory_db.stores()]


def test_a_write_creates_its_store_and_never_a_missing_project_folder(live_split):
    r = memory_db.add_entry("gamma lives on another machine", scope="gamma")
    assert r["success"] is False and "does not exist" in r["error"] and str(live_split["gamma"]) in r["error"]
    assert not live_split["gamma"].exists() and not live_split["gamma"].parent.exists()
    with pytest.raises(FileNotFoundError):
        memory_db.get_connection("gamma", create=True)
    assert not (live_split["alpha"] / "database").exists()
    r = memory_db.add_entry("alpha keeps its jigs in bay two", scope="alpha")
    assert r["success"] and r["entry"]["id"] == "ALPH-M-T9-001"
    assert (live_split["alpha"] / "database" / "memory.db").is_file()
    assert memory_db.supersede_entry(r["entry"]["id"], content="gamma took the jigs", scope="gamma")[
        "success"] is False
    assert not live_split["gamma"].exists()


def test_get_connection_in_the_split_layout(folder):
    with pytest.raises(RuntimeError, match="needs a scope"):
        memory_db.get_connection()
    with pytest.raises(FileNotFoundError, match="no memory store for scope 'alpha'"):
        memory_db.get_connection("alpha")
    assert list(folder.iterdir()) == []                       # a read path creates nothing
    assert memory_db.list_entries(project_scope="*") == {"success": True, "entries": [], "total": 0,
                                                         "limit": 100, "offset": 0}
    assert memory_db.search_entries("anything", project_scope="*")["count"] == 0
    assert memory_db.get_recent(project_scope="*")["count"] == 0
    assert memory_db.get_stats()["stats"]["total_active"] == 0
    assert memory_db.get_daily_log("2026-10-31")["success"] is False
    assert memory_db.resolve_id(1) is None and memory_db.find_similar_entries("one two three four five six") == []
    assert list(memory_db.read_scopes(["alpha", "you"], "SELECT * FROM memory_entries")) == []
    assert list(folder.iterdir()) == []
    memory_db.get_connection("alpha", create=True).close()
    assert (folder / "alpha.db").is_file()


def test_per_file_migrations_bring_two_stores_at_different_versions_to_the_last(folder):
    from _common import run_migrations
    old = sqlite3.connect(folder / "alpha.db")
    old.row_factory = sqlite3.Row
    run_migrations(old, memory_db.MIGRATIONS[:6])
    old.execute("INSERT INTO memory_entries (type, content, content_hash, scope) "
                "VALUES ('fact', 'an alpha fact at v6', 'h1', 'alpha')")
    old.commit()
    old.close()
    newer = sqlite3.connect(folder / "you.db")
    newer.row_factory = sqlite3.Row
    run_migrations(newer, memory_db.MIGRATIONS[:7])
    newer.commit()
    newer.close()
    last = memory_db.MIGRATIONS[-1][0]
    assert memory_db.get_entry(1)["entry"]["id"] == "ALPH-M-T9-001"     # the v6 row, found by its old id
    for name in ("alpha.db", "you.db"):
        assert _rows(folder / name, "PRAGMA user_version") == [(last,)], name
    assert {str((folder / n).resolve()) for n in ("alpha.db", "you.db")} <= memory_db._schema_ready


# --- prefixes: no two stores mint the same id ---------------------------------

def test_an_unregistered_scope_clashing_with_a_registered_prefix_gets_an_x(brain, monkeypatch):
    assert memory_db.memory_prefix("simp") == "SIMPX"
    assert memory_db.memory_prefix("User") == "USERX"
    assert memory_db.memory_prefix("alph") == "ALPHX"               # alpha is registered as ALPH
    assert memory_db.memory_prefix("al-ph!") == "ALPHX"
    assert memory_db.memory_prefix("alpha") == "ALPH" and memory_db.memory_prefix("beta") == "BETA"
    assert memory_db.memory_prefix("omega") == "OMEGA"
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", _yaml(brain["root"], {
        "alpha": (brain["alpha"], "ALPH"), "xtra": (brain["beta"], "SIMPX")}))
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    assert memory_db.memory_prefix("simp") == "SIMPXX"              # SIMPX is taken too


def test_ids_in_two_stores_do_not_collide(folder):
    a = memory_db.add_entry("a fact of the simp scope", scope="simp")["entry"]["id"]
    b = memory_db.add_entry("a fact of the brain", scope="simplex_mind")["entry"]["id"]
    assert (a, b) == ("SIMPX-M-T9-001", "SIMP-M-T9-001")
    assert memory_db.get_entry(a)["entry"]["content"] == "a fact of the simp scope"
    assert memory_db.get_entry(b)["entry"]["content"] == "a fact of the brain"


# --- lookups and merges across stores -----------------------------------------

def test_ids_resolve_in_their_store_prefix_first(folder):
    alpha = memory_db.add_entry("alpha keeps its jigs in bay two", scope="alpha")["entry"]["id"]
    you = memory_db.add_entry("the user reads tables first", scope="you")["entry"]["id"]
    assert memory_db._candidate_files(alpha)[0] == folder / "alpha.db"
    assert memory_db._candidate_files(you.lower())[0] == folder / "you.db"
    assert memory_db.resolve_id(alpha.lower()) == alpha
    assert memory_db.locate_entry(you) == {"id": you, "scope": "you", "store": folder / "you.db"}
    assert memory_db.locate_entry("ALPH-M-T9-404") is None


def test_listing_search_and_stats_merge_every_store(folder):
    memory_db.add_entry("alpha welding rule", scope="alpha", importance=4)
    memory_db.add_entry("you welding rule", scope="you", importance=9)
    memory_db.add_entry("brain welding rule", scope="simplex_mind", importance=6)
    memory_db.add_entry("beta welding rule", scope="beta", importance=7)
    listed = memory_db.list_entries(project_scope="*")
    assert [e["content"].split()[0] for e in listed["entries"]] == ["you", "beta", "brain", "alpha"]
    assert listed["total"] == 4
    page = memory_db.list_entries(project_scope="*", limit=2, offset=1)
    assert [e["content"].split()[0] for e in page["entries"]] == ["beta", "brain"] and page["total"] == 4
    seen = memory_db.list_entries(project_scope="alpha")
    assert [e["content"].split()[0] for e in seen["entries"]] == ["you", "alpha"] and seen["total"] == 2
    found = memory_db.search_entries("welding", project_scope="*", limit=3)
    assert [e["content"].split()[0] for e in found["entries"]] == ["you", "beta", "brain"]
    # the search is logged once, in the store of its first hit
    assert _rows(folder / "you.db", "SELECT query FROM memory_access_log WHERE access_type = 'search'") == [
        ("welding",)]
    assert _rows(folder / "beta.db", "SELECT COUNT(*) FROM memory_access_log WHERE access_type = 'search'") == [
        (0,)]
    stats = memory_db.get_stats()["stats"]
    assert (stats["total_active"], stats["by_type"], stats["daily_logs"]) == (4, {"fact": 4}, 0)
    needs = memory_db.get_entries_without_embeddings(limit=3)["entries"]
    assert [e["content"].split()[0] for e in needs] == ["you", "beta", "brain"]
    assert set(needs[0]) == {"id", "content", "type"}
    assert sorted(r["scope"] for r in memory_db.read_scopes(["alpha", "you", "omega"],
                                                            "SELECT scope FROM memory_entries")) == ["alpha", "you"]
    assert len(list(memory_db.read_scopes(["*"], "SELECT id FROM memory_entries"))) == 4


def test_daily_logs_live_in_the_simplex_mind_store(folder):
    assert memory_db.add_daily_log("2026-10-31", "a summary", "the raw log")["success"]
    assert [p.name for p in folder.glob("*.db")] == ["simplex_mind.db"]
    assert memory_db.get_daily_log("2026-10-31")["log"]["summary"] == "a summary"
    assert memory_db.get_stats()["stats"]["daily_logs"] == 1


def test_supersede_across_stores_writes_each_row_in_its_own_file(folder):
    old = memory_db.add_entry("alpha paints the jigs red", scope="alpha")["entry"]["id"]
    r = memory_db.supersede_entry(old, content="the user wants the jigs painted blue", scope="you")
    assert r["success"], r
    new = r["entry"]["id"]
    assert new.startswith("USER-") and r["superseded"] == old
    assert _rows(folder / "you.db", "SELECT id, scope, context FROM memory_entries") == [
        (new, "you", f"supersedes {old}")]
    assert _rows(folder / "alpha.db", "SELECT id, is_active, superseded_by FROM memory_entries") == [(old, 0, new)]
    chain = memory_db.entry_chain(new)
    assert [e["id"] for e in chain["predecessors"]] == [old]
    third = memory_db.supersede_entry(new, content="alpha paints the jigs green again", scope="alpha")
    assert third["success"] and third["entry"]["id"] == "ALPH-M-T9-002"
    chain = memory_db.entry_chain(new)
    assert ([e["id"] for e in chain["predecessors"]], [e["id"] for e in chain["successors"]]) == (
        [old], ["ALPH-M-T9-002"])
    assert [e["id"] for e in memory_db.entry_chain(old)["successors"]] == [new, "ALPH-M-T9-002"]


def test_a_failed_close_after_a_cross_store_supersede_keeps_the_successor_and_names_both(folder, monkeypatch):
    old = memory_db.add_entry("alpha stores jigs in bay two", scope="alpha")["entry"]["id"]
    real = memory_db._insert_entry

    def insert_then_retire(conn, **fields):
        res = real(conn, **fields)
        memory_db.retire_entry(old, "retired meanwhile by another session")   # the predecessor changes under us
        return res
    monkeypatch.setattr(memory_db, "_insert_entry", insert_then_retire)
    r = memory_db.supersede_entry(old, content="the user keeps jigs in bay three", scope="you")
    monkeypatch.setattr(memory_db, "_insert_entry", real)
    new = r["entry"]["id"]
    assert r["success"] is False and old in r["error"] and new in r["error"] and "nothing was" in r["error"]
    assert _rows(folder / "you.db", "SELECT id, is_active FROM memory_entries") == [(new, 1)]
    assert _rows(folder / "alpha.db", "SELECT id, superseded_by FROM memory_entries") == [(old, None)]


def test_supersede_within_one_store_is_still_one_transaction(folder):
    old = memory_db.add_entry("alpha rule one", scope="alpha")["entry"]["id"]
    dup = memory_db.add_entry("alpha rule two", scope="alpha")["entry"]["id"]
    r = memory_db.supersede_entry(old, content="alpha rule two", scope="alpha")    # duplicate: refused
    assert r["success"] is False and r["existing_id"] == dup
    assert _rows(folder / "alpha.db", "SELECT id, is_active FROM memory_entries ORDER BY rowid") == [
        (old, 1), (dup, 1)]


# --- a scope change moves the row ------------------------------------------------

def _node(path, store, parent=None, active=1):
    conn = memory_db.get_connection(store, create=True)
    try:
        cur = conn.execute("INSERT INTO memory_nodes (path, scope, parent_path, name, is_active) VALUES (?, ?, ?, ?, ?)",
                           (path, path.split("/")[0], parent, path.rsplit("/", 1)[-1], active))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def _link(entry_id, node_id, store):
    conn = memory_db.get_connection(store)
    try:
        conn.execute("INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')",
                     (entry_id, node_id))
        conn.commit()
    finally:
        conn.close()


def test_a_scope_change_moves_the_row_to_the_new_store(folder):
    _node("alpha", "alpha")
    fab = _node("alpha/fab", "alpha", "alpha")                      # an active node below a root: the tree is built
    old_node = _node("alpha/old", "alpha", "alpha", active=0)
    held = memory_db.add_entry("alpha welds the fab jigs", scope="alpha")["entry"]["id"]
    _link(held, fab, "alpha")
    moving = memory_db.add_entry("bay two holds the welding jigs", scope="alpha", tags=["x", "SIMP-D1-180"],
                                 importance=8)["entry"]["id"]
    _link(moving, old_node, "alpha")
    assert memory_db.get_entry(moving)["success"]                   # an access log row to carry
    memory_db.store_embedding(moving, b"\x01\x02", model="m")

    refused = memory_db.update_entry(held, scope="beta")            # still under alpha/fab: the scope rule
    assert refused["success"] is False and "alpha/fab" in refused["error"]

    r = memory_db.update_entry(moving, scope="beta", importance=9)
    assert r["success"], r
    assert r["moved"] == {"from": "alpha", "to": "beta", "store": str(folder / "beta.db"), "links": [],
                          "dropped_links": ["alpha/old"], "filed": "beta/unsorted"}
    assert r["entry"]["id"] == moving and r["entry"]["scope"] == "beta" and r["entry"]["importance"] == 9
    assert r["entry"]["tags"] == '["x", "SIMP-D1-180"]' and r["entry"]["has_embedding"]
    assert _rows(folder / "alpha.db", "SELECT id FROM memory_entries") == [(held,)]
    assert _rows(folder / "alpha.db", "SELECT COUNT(*) FROM memory_node_links WHERE entry_id = ?", (moving,)) == [(0,)]
    assert _rows(folder / "alpha.db", "SELECT COUNT(*) FROM memory_access_log WHERE memory_id = ?", (moving,)) == [
        (0,)]
    assert _rows(folder / "beta.db", "SELECT access_type FROM memory_access_log WHERE memory_id = ? ORDER BY id",
                 (moving,)) == [("read",), ("update",)]
    assert _rows(folder / "beta.db", "SELECT n.path, l.source FROM memory_node_links l JOIN memory_nodes n "
                                     "ON n.id = l.node_id WHERE l.entry_id = ?", (moving,)) == [
        ("beta/unsorted", "write")]
    assert _rows(folder / "beta.db", "SELECT DISTINCT term FROM node_keywords k JOIN memory_nodes n "
                                     "ON n.id = k.node_id WHERE n.path = 'beta/unsorted' AND term = 'weld'") == [
        ("weld",)]
    assert memory_db.get_entry(moving)["entry"]["scope"] == "beta"   # found by id in its new store


def test_a_scope_change_on_an_unbuilt_tree_files_nothing_and_a_same_store_change_moves_nothing(folder):
    eid = memory_db.add_entry("alpha keeps clamps in bay four", scope="alpha")["entry"]["id"]
    r = memory_db.update_entry(eid, scope="you")
    assert r["success"] and r["moved"]["filed"] is None and r["moved"]["to"] == "you"
    assert _rows(folder / "you.db", "SELECT COUNT(*) FROM memory_nodes") == [(0,)]
    r = memory_db.update_entry(eid, importance=3)
    assert r["success"] and "moved" not in r and r["entry"]["scope"] == "you"


def test_a_move_into_a_store_holding_the_same_content_is_refused(folder):
    a = memory_db.add_entry("the same words in two stores", scope="alpha")["entry"]["id"]
    memory_db.add_entry("the same words in two stores", scope="you")
    r = memory_db.update_entry(a, scope="you")
    assert r["success"] is False and "nothing was moved" in r["error"]
    assert _rows(folder / "alpha.db", "SELECT id, scope FROM memory_entries") == [(a, "alpha")]


def test_in_the_combined_layout_a_scope_change_stays_a_column_update(brain, tmp_path, monkeypatch):
    path = tmp_path / "one.db"
    monkeypatch.setattr(memory_db, "DB_PATH", path)
    eid = memory_db.add_entry("alpha keeps clamps in bay five", scope="alpha")["entry"]["id"]
    r = memory_db.update_entry(eid, scope="beta")
    assert r["success"] and "moved" not in r and r["message"] == f"Memory entry {eid} updated"
    assert _rows(path, "SELECT id, scope FROM memory_entries") == [(eid, "beta")]


# --- a fresh checkout starts split (ruling memory #672) -------------------------

def test_a_fresh_checkout_runs_init_and_a_memory_write_into_the_split_layout(tmp_path):
    """A copy of the brain's tools with no database/memory/memory.db: init.py
    creates simplex_mind's store (database/memory.db), never the combined
    file, and memory_write.py writes each scope into its own store."""
    import os
    import shutil
    import subprocess
    import sys
    from pathlib import Path
    repo = Path(__file__).resolve().parents[1]
    brain, proj = tmp_path / "brain", tmp_path / "alpha"
    shutil.copytree(repo / "src", brain / "src", ignore=shutil.ignore_patterns("__pycache__"))
    proj.mkdir()
    _yaml(brain, {"alpha": (proj.as_posix(), "ALPH")})
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDE_CODE_SESSION_ID", "SIMPLEX_PROJECT", "CLAUDE_ENV_FILE")}
    env["HF_HUB_OFFLINE"] = "1"
    skills = brain / "src" / "utils" / "agent_skills"

    def run(*args):
        res = subprocess.run([sys.executable, str(skills / args[0]), *args[1:]], cwd=str(brain), env=env,
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        assert res.returncode == 0, res.stdout + res.stderr
        return res.stdout

    out = run("init.py")
    assert "  create database/memory.db" in out and "database/memory/memory.db" not in out
    assert (brain / "database" / "memory.db").is_file()
    assert "  skip   database/memory.db" in run("init.py")                  # idempotent
    run("memory/memory_write.py", "--db-only", "--type", "fact", "--importance", "6", "--scope", "simplex_mind",
        "--content", "the brain digest stays byte stable for the whole session")
    run("memory/memory_write.py", "--db-only", "--type", "fact", "--importance", "6", "--scope", "alpha",
        "--content", "alpha keeps its welding jigs in bay two of the fab shop")
    assert not (brain / "database" / "memory" / "memory.db").exists()
    assert _rows(brain / "database" / "memory.db", "SELECT id, scope FROM memory_entries") == [
        ("SIMP-M-T9-001", "simplex_mind")]
    assert _rows(proj / "database" / "memory.db", "SELECT id, scope FROM memory_entries") == [
        ("ALPH-M-T9-001", "alpha")]


# --- review round 1 (memory #675) ------------------------------------------------

def test_use_db_refuses_every_live_store_of_the_split_layout(live_split, tmp_path):
    """Review finding 2: in the split layout the live stores are not DB_PATH; use_db must refuse each one
    (a file) and every folder that is or holds one, and still take a real copy."""
    for scope in ("simplex_mind", "alpha", "omega", "you"):
        assert memory_db.add_entry(f"a live fact of {scope} never to be used as a copy", scope=scope)["success"]
    root = live_split["root"]
    for live in (root / "database" / "memory.db", live_split["alpha"] / "database" / "memory.db",
                 root / "database" / "memory" / "scopes" / "omega.db", root / "database" / "memory" / "you.db"):
        assert live.is_file()
        with pytest.raises(ValueError, match="is a live memory store"):
            with memory_db.use_db(live):
                pass
    for folder in (live_split["alpha"], live_split["alpha"] / "database", root / "database" / "memory" / "scopes",
                   root, tmp_path):
        with pytest.raises(ValueError, match="live memory stores"):
            with memory_db.use_db(folder):
                pass
    copy = tmp_path / "copies" / "alpha-copy.db"
    copy.parent.mkdir()
    import shutil
    shutil.copy2(live_split["alpha"] / "database" / "memory.db", copy)
    with memory_db.use_db(copy):
        assert memory_db.list_entries(project_scope="*")["total"] == 1
    assert memory_db.DB_PATH == live_split["mem_dir"] / "memory.db"


def _git_init(folder, ignore=None):
    import subprocess
    subprocess.run(["git", "init", "-q", str(folder)], check=True, capture_output=True)
    if ignore is not None:
        (folder / ".gitignore").write_text(ignore, encoding="utf-8")


def test_a_new_store_in_a_repo_that_does_not_ignore_it_warns_once(live_split, tmp_path, capsys):
    """Review finding 5: a project store created where `git add -A` would commit it gets one WARN line
    naming the repository and the path; the write still happens and the repository is not changed."""
    _git_init(live_split["alpha"])
    _git_init(live_split["beta"], ignore="database/\n")
    r = memory_db.add_entry("alpha keeps its welding jigs in bay two", scope="alpha")
    assert r["success"]
    store = live_split["alpha"] / "database" / "memory.db"
    err = capsys.readouterr().err
    assert err.count("WARN") == 1 and str(store) in err and str(live_split["alpha"].resolve()) in err
    assert not (live_split["alpha"] / ".gitignore").exists()                      # nothing edited there
    assert memory_db.add_entry("alpha paints its jigs blue on fridays", scope="alpha")["success"]
    assert "WARN" not in capsys.readouterr().err                                   # the store exists now
    assert memory_db.add_entry("beta keeps its clamps in bay four", scope="beta")["success"]
    assert memory_db.add_entry("a fact of a scope with no repository", scope="omega")["success"]
    assert "WARN" not in capsys.readouterr().err                                   # ignored; no repository
