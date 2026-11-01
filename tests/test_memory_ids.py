"""Text memory ids (SIMP-D1-180, piece 1a): memory.db v7 keys entries by
<PREFIX>-M-<MACHINE>-NNN, keeps the integer id each row had before as old_id,
and every function that takes an id resolves both forms. conftest pins the
machine id to T9."""
import json
import sqlite3
import sys

import pytest

import project_resolver
from _common import run_migrations
from memory import memory_db, memory_read, memory_restore, memory_retire


def _v6_file(path, entries, links=(), log=()):
    """A memory.db at user_version 6 built by the shipped migrations 1-6.
    entries: (old id, scope, tags list or None, content[, superseded_by old id]);
    links: (old entry id, node path); log: (old memory id or None, access type)."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    assert run_migrations(conn, memory_db.MIGRATIONS[:6]) == 6
    for old, scope, tags, content, *rest in entries:
        conn.execute(
            "INSERT INTO memory_entries (id, type, content, content_hash, importance, tags, context, scope, "
            "embedding, authored_at) VALUES (?, 'fact', ?, ?, 6, ?, ?, ?, ?, '2026-01-02 03:04:05')",
            (old, content, f"h{old}", json.dumps(tags) if tags else None, f"ctx {old}", scope,
             bytes([old % 256])))
        if rest and rest[0] is not None:
            conn.execute("UPDATE memory_entries SET is_active = 0, superseded_by = ? WHERE id = ?", (rest[0], old))
    for old, path in links:
        node = conn.execute("SELECT id FROM memory_nodes WHERE path = ?", (path,)).fetchone()
        if node is None:
            scope = path.split("/")[0]
            conn.execute("INSERT INTO memory_nodes (path, scope, name) VALUES (?, ?, ?)", (path, scope, path))
            node = conn.execute("SELECT id FROM memory_nodes WHERE path = ?", (path,)).fetchone()
        conn.execute("INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')",
                     (old, node[0]))
    for old, kind in log:
        conn.execute("INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, ?)", (old, kind))
    conn.commit()
    conn.close()


def _open(monkeypatch, path, upto=None):
    """get_connection on `path`; `upto` stops the migrations there (the v7
    tests check v7 alone: v8 then moves the 'global' rows, SIMP-D1-180)."""
    monkeypatch.setattr(memory_db, "DB_PATH", path)
    monkeypatch.setattr(memory_db, "_schema_ready", False)
    if upto is not None:
        monkeypatch.setattr(memory_db, "MIGRATIONS", [m for m in memory_db.MIGRATIONS if m[0] <= upto])
    return memory_db.get_connection()


def _schema(conn):
    return sorted(tuple(r) for r in conn.execute("SELECT type, name, tbl_name, sql FROM sqlite_master"))


def _all(conn, sql):
    return [tuple(r) for r in conn.execute(sql)]


ENTRIES = [
    (1, "global", None, "first global fact"),
    (2, "alpha", ["project:alpha"], "alpha fact one"),
    (3, "global", None, "superseded global fact", 5),
    (4, "global", ["kind:you"], "the user prefers short answers"),
    (5, "global", None, "successor global fact"),
    (7, "beta-x 2", None, "unregistered scope fact"),
    (10, "alpha", None, "alpha fact two"),
]


@pytest.fixture
def v6(tmp_path, fake_projects):
    path = tmp_path / "v6.db"
    _v6_file(path, ENTRIES, links=[(1, "global/tools"), (10, "alpha/fab"), (5, "global/tools")],
             log=[(1, "read"), (10, "update"), (None, "search")])
    return path


def test_migration_7_mints_ids_per_prefix_in_old_id_order(v6, monkeypatch):
    raw = sqlite3.connect(v6)
    before = _all(raw, "SELECT type, content, content_hash, importance, tags, context, scope, embedding, "
                       "authored_at, created_at, is_active FROM memory_entries ORDER BY id")
    raw.close()
    conn = _open(monkeypatch, v6, upto=7)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 7
        assert _all(conn, "SELECT old_id, id FROM memory_entries ORDER BY rowid") == [
            (1, "SIMP-M-T9-001"), (2, "ALPH-M-T9-001"), (3, "SIMP-M-T9-002"), (4, "USER-M-T9-001"),
            (5, "SIMP-M-T9-003"), (7, "BETAX2-M-T9-001"), (10, "ALPH-M-T9-002")]
        # every other value kept, row for row
        assert _all(conn, "SELECT type, content, content_hash, importance, tags, context, scope, embedding, "
                          "authored_at, created_at, is_active FROM memory_entries ORDER BY rowid") == before
        assert _all(conn, "SELECT id, superseded_by FROM memory_entries WHERE superseded_by IS NOT NULL") == [
            ("SIMP-M-T9-002", "SIMP-M-T9-003")]
        assert _all(conn, "SELECT l.entry_id, n.path FROM memory_node_links l JOIN memory_nodes n "
                          "ON n.id = l.node_id ORDER BY l.rowid") == [
            ("SIMP-M-T9-001", "global/tools"), ("ALPH-M-T9-002", "alpha/fab"), ("SIMP-M-T9-003", "global/tools")]
        assert _all(conn, "SELECT id, memory_id, access_type FROM memory_access_log ORDER BY id") == [
            (1, "SIMP-M-T9-001", "read"), (2, "ALPH-M-T9-002", "update"), (3, None, "search")]
        assert dict(_all(conn, "SELECT prefix, next_num FROM memory_counter")) == {
            "SIMP": 4, "ALPH": 3, "USER": 2, "BETAX2": 2}
        types = {(t, r[1]): r[2] for t in ("memory_entries", "memory_node_links", "memory_access_log")
                 for r in conn.execute(f"PRAGMA table_info({t})")}
        assert types[("memory_entries", "id")] == "TEXT"
        assert types[("memory_entries", "old_id")] == "INTEGER"
        assert types[("memory_entries", "superseded_by")] == "TEXT"
        assert types[("memory_node_links", "entry_id")] == "TEXT"
        assert types[("memory_access_log", "memory_id")] == "TEXT"
        indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
        assert {"idx_memory_type", "idx_memory_source", "idx_memory_created", "idx_memory_active",
                "idx_memory_importance", "idx_memory_scope", "idx_memory_superseded_by",
                "idx_memory_node_links_node"} <= indexes
        # the foreign keys still point at the live parent (the SIMP-D1-064 trap)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        for child in ("memory_node_links", "memory_access_log"):
            (sql,) = conn.execute("SELECT sql FROM sqlite_master WHERE name = ?", (child,)).fetchone()
            assert "REFERENCES memory_entries(id)" in sql and "_v7" not in sql and "_old" not in sql
        assert not [r for r in conn.execute("SELECT name FROM sqlite_master WHERE name LIKE '%_v7'")]
        # a second run changes nothing
        schema, rows = _schema(conn), _all(conn, "SELECT * FROM memory_entries ORDER BY rowid")
        memory_db._migration_7_text_ids(conn)
        assert _schema(conn) == schema
        assert _all(conn, "SELECT * FROM memory_entries ORDER BY rowid") == rows
    finally:
        conn.close()
    monkeypatch.setattr(memory_db, "_schema_ready", False)
    conn = memory_db.get_connection()   # and a fresh open after it: same
    try:
        assert _schema(conn) == schema
        assert _all(conn, "SELECT * FROM memory_entries ORDER BY rowid") == rows
    finally:
        conn.close()


def test_migration_7_drops_links_to_missing_entries(tmp_path, monkeypatch):
    path = tmp_path / "dangling.db"
    _v6_file(path, [(1, "global", None, "only fact")], links=[(1, "global/a"), (99, "global/a")],
             log=[(99, "read")])
    conn = _open(monkeypatch, path)
    try:
        assert _all(conn, "SELECT entry_id FROM memory_node_links") == [("SIMP-M-T9-001",)]
        assert _all(conn, "SELECT memory_id FROM memory_access_log") == [(None,)]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()


def test_migration_7_is_one_transaction(v6, monkeypatch):
    """A failure mid-way leaves the v6 file exactly as it was; the next open migrates it."""
    raw = sqlite3.connect(v6)
    schema, rows = _schema(raw), _all(raw, "SELECT * FROM memory_entries ORDER BY id")
    raw.close()
    real = memory_db.memory_prefix
    calls = []

    def flaky(scope, tags=None):
        calls.append(scope)
        if len(calls) == 4:
            raise RuntimeError("crash mid-migration")
        return real(scope, tags)
    monkeypatch.setattr(memory_db, "memory_prefix", flaky)
    with pytest.raises(RuntimeError, match="crash mid-migration"):
        _open(monkeypatch, v6, upto=7)
    raw = sqlite3.connect(v6)
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 6
    assert _schema(raw) == schema and _all(raw, "SELECT * FROM memory_entries ORDER BY id") == rows
    raw.close()
    monkeypatch.setattr(memory_db, "memory_prefix", real)
    conn = _open(monkeypatch, v6, upto=7)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 7
        assert conn.execute("SELECT id FROM memory_entries WHERE old_id = 10").fetchone()[0] == "ALPH-M-T9-002"
    finally:
        conn.close()


def test_a_second_process_migrating_first_is_not_migrated_again(v6, monkeypatch):
    """Two processes open the v6 file at once: both pass the guard, the other
    one takes the write lock first. This one must find id TEXT under the lock
    and mint nothing."""
    real_backup = memory_db._backup_before_v7

    def other_process_wins(conn):
        real_backup(conn)
        monkeypatch.setattr(memory_db, "_backup_before_v7", real_backup)
        other = sqlite3.connect(v6)
        other.row_factory = sqlite3.Row
        memory_db._migration_7_text_ids(other)
        other.close()
    monkeypatch.setattr(memory_db, "_backup_before_v7", other_process_wins)
    conn = _open(monkeypatch, v6)
    try:
        assert _all(conn, "SELECT old_id, id FROM memory_entries WHERE old_id IN (1, 10) ORDER BY rowid") == [
            (1, "SIMP-M-T9-001"), (10, "ALPH-M-T9-002")]
        assert dict(_all(conn, "SELECT prefix, next_num FROM memory_counter")) == {
            "SIMP": 4, "ALPH": 3, "USER": 2, "BETAX2": 2}
    finally:
        conn.close()


def test_migration_7_frozen_literal_sql():
    import inspect
    src = inspect.getsource(memory_db._migration_7_text_ids)
    assert "f'''" not in src and 'f"""' not in src and "format(" not in src
    assert 'f"' not in src and "f'" not in src


@pytest.fixture(params=["combined", "split"])
def mem_db(request, tmp_path, monkeypatch):
    """memory_db on a temp file, or on a temp folder of one store per scope
    (split layout, SIMP-D1-180): ids mint the same way in both, each store
    with its own counter."""
    path = tmp_path / "memory.db"
    if request.param == "split":
        path = tmp_path / "stores"
        path.mkdir()
    monkeypatch.setattr(memory_db, "DB_PATH", path)
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    return memory_db


# --- prefix rules ---

def test_prefix_rules(fake_projects):
    assert memory_db.memory_prefix("global") == "SIMP"
    assert memory_db.memory_prefix("global", ["SIMP-D1-180"]) == "SIMP"
    assert memory_db.memory_prefix("global", ["x", "kind:you"]) == "USER"
    assert memory_db.memory_prefix("global", json.dumps(["kind:you"])) == "USER"   # the stored JSON text
    assert memory_db.memory_prefix("alpha", ["kind:you"]) == "ALPH"                # registered: its ticket prefix
    assert memory_db.memory_prefix("beta-x 2") == "BETAX2"                         # unregistered, never SIMP
    assert memory_db.memory_prefix("simplex_mind") == "SIMP"                       # the brain's scope (v8)
    assert memory_db.memory_prefix("you") == "USER"
    assert memory_db.memory_prefix("simplex_mind", ["kind:you"]) == "SIMP"         # the scope decides, not the tag
    assert memory_db.memory_prefix("--- _") == "MEM"                               # nothing left


def test_new_entries_mint_by_scope(mem_db, fake_projects):
    assert mem_db.add_entry("a global fact", scope="global")["entry"]["id"] == "SIMP-M-T9-001"
    assert mem_db.add_entry("about you", scope="global", tags=["kind:you"])["entry"]["id"] == "USER-M-T9-001"
    assert mem_db.add_entry("an alpha fact", scope="alpha")["entry"]["id"] == "ALPH-M-T9-001"
    r = mem_db.add_entry("another global fact", scope="global")
    assert r["entry"]["id"] == "SIMP-M-T9-002" and r["entry"]["old_id"] is None
    assert r["message"] == "Memory entry created with ID SIMP-M-T9-002"
    dup = mem_db.add_entry("another global fact", scope="global")
    assert dup["success"] is False and dup["existing_id"] == "SIMP-M-T9-002"
    s = mem_db.supersede_entry("SIMP-M-T9-002", content="the replacement global fact", scope="global")
    assert s["entry"]["id"] == "SIMP-M-T9-003" and s["superseded"] == "SIMP-M-T9-002"
    assert s["message"] == "Memory entry created with ID SIMP-M-T9-003, superseding SIMP-M-T9-002"
    assert s["entry"]["context"] == "supersedes SIMP-M-T9-002"


def test_minting_continues_past_999(mem_db):
    conn = mem_db.get_connection("simplex_mind", create=True)
    conn.execute("INSERT INTO memory_counter (prefix, next_num) VALUES ('SIMP', 999)")
    conn.commit()
    conn.close()
    assert mem_db.add_entry("number nine nine nine", scope="global")["entry"]["id"] == "SIMP-M-T9-999"
    assert mem_db.add_entry("number one thousand", scope="global")["entry"]["id"] == "SIMP-M-T9-1000"


def test_no_machine_id_raises_the_guidance_and_writes_nothing(mem_db, monkeypatch):
    monkeypatch.setattr(project_resolver, "_machine_cache", None)
    conn = mem_db.get_connection("simplex_mind", create=True)   # an empty file migrates with no machine id
    assert conn.execute("PRAGMA user_version").fetchone()[0] == mem_db.MIGRATIONS[-1][0]
    conn.close()
    with pytest.raises(RuntimeError, match="machine: <ID>` key to projects.yaml"):
        mem_db.add_entry("needs a machine", scope="global")
    conn = mem_db.get_connection("simplex_mind")
    assert conn.execute("SELECT COUNT(*) FROM memory_entries").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM memory_counter").fetchone()[0] == 0
    conn.close()


def test_no_machine_id_leaves_a_v6_file_with_rows_unmigrated(v6, monkeypatch):
    monkeypatch.setattr(project_resolver, "_machine_cache", None)
    with pytest.raises(RuntimeError, match="No machine id configured"):
        _open(monkeypatch, v6)
    raw = sqlite3.connect(v6)
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 6
    raw.close()


# --- one resolver ---

MIGRATED = [(470, "global", None, "the port is 8080"), (471, "global", None, "X is broken on Windows"),
            (472, "alpha", None, "alpha keeps its jigs in bay two")]


@pytest.fixture
def migrated_one_file(tmp_path, monkeypatch, fake_projects):
    path = tmp_path / "old.db"
    _v6_file(path, MIGRATED)
    _open(monkeypatch, path).close()
    return memory_db


@pytest.fixture(params=["combined", "split"])
def migrated(request, tmp_path, monkeypatch, fake_projects):
    """The three pre-v7 rows in one file, or in two stores (split layout,
    SIMP-D1-180): simplex_mind.db with 470 and 471, alpha.db with 472. Each
    store mints its own ids, so both give the same text ids, and an old
    integer id is found in whichever store holds it."""
    if request.param == "combined":
        path = tmp_path / "old.db"
        _v6_file(path, MIGRATED)
        _open(monkeypatch, path).close()
        return memory_db
    folder = tmp_path / "stores"
    folder.mkdir()
    _v6_file(folder / "simplex_mind.db", MIGRATED[:2])
    _v6_file(folder / "alpha.db", MIGRATED[2:])
    monkeypatch.setattr(memory_db, "DB_PATH", folder)
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    return memory_db


def test_resolve_id_forms(migrated):
    assert migrated.resolve_id("SIMP-M-T9-002") == "SIMP-M-T9-002"
    assert migrated.resolve_id("simp-m-t9-002") == "SIMP-M-T9-002"
    assert migrated.resolve_id(" SIMP-M-T9-002 ") == "SIMP-M-T9-002"
    assert migrated.resolve_id(471) == "SIMP-M-T9-002"
    assert migrated.resolve_id("471") == "SIMP-M-T9-002"
    assert migrated.resolve_id("#471") == "SIMP-M-T9-002"
    assert migrated.resolve_id(472) == "ALPH-M-T9-001"
    for unknown in ("SIMP-M-T9-404", 404, "#404", "abc", "", "#", "-471", "4 71", "٤٧١", 471.0, True, None):
        assert migrated.resolve_id(unknown) is None, unknown


def test_old_integer_ids_still_work_and_return_text_ids(migrated):
    got = migrated.get_entry(471)
    assert got["success"] and got["entry"]["id"] == "SIMP-M-T9-002" and got["entry"]["old_id"] == 471
    r = migrated.retire_entry("#471", reason="fixed")
    assert r["success"] and r["entry"]["id"] == "SIMP-M-T9-002"
    assert r["message"] == "Memory entry SIMP-M-T9-002 retired: fixed"
    r = migrated.restore_entry(471, reason="still broken")
    assert r["success"] and r["entry"]["id"] == "SIMP-M-T9-002"
    s = migrated.supersede_entry("470", content="the port is 9090", scope="global")
    assert s["success"] and s["superseded"] == "SIMP-M-T9-001" and s["entry"]["id"] == "SIMP-M-T9-003"
    assert migrated.entry_chain(470)["successors"][0]["id"] == "SIMP-M-T9-003"
    assert migrated.update_entry(472, importance=9)["entry"]["id"] == "ALPH-M-T9-001"
    assert migrated.store_embedding("#472", b"\x01", model="m")["success"]
    assert migrated.delete_entry(472)["success"]
    assert migrated.get_entry("ALPH-M-T9-001")["entry"]["is_active"] == 0


def test_unresolvable_ids_fail_naming_the_value(migrated):
    for call in (lambda v: migrated.get_entry(v), lambda v: migrated.retire_entry(v, "r"),
                 lambda v: migrated.restore_entry(v, "r"), lambda v: migrated.supersede_entry(v, content="new x"),
                 lambda v: migrated.entry_chain(v), lambda v: migrated.update_entry(v, importance=2),
                 lambda v: migrated.delete_entry(v), lambda v: migrated.store_embedding(v, b"\x00")):
        for value in (404, "SIMP-M-T9-404", "garbage"):
            r = call(value)
            assert r == {"success": False, "error": f"Memory entry {value} not found"}


def test_clis_take_both_forms(migrated_one_file, capsys, monkeypatch):
    assert memory_retire.main(["471", "--reason", "fixed"]) == 0
    assert capsys.readouterr().out == "OK retired SIMP-M-T9-002: fixed\n"
    assert memory_restore.main(["simp-m-t9-002", "--reason", "back"]) == 0
    assert capsys.readouterr().out == "OK restored SIMP-M-T9-002: back\n"
    assert memory_retire.main(["#404", "--reason", "x"]) == 1
    assert capsys.readouterr().out == "ERROR Memory entry #404 not found\n"
    monkeypatch.setattr("sys.argv", ["memory_db.py", "--action", "get", "--id", "#470"])
    memory_db.main()
    out = capsys.readouterr().out
    assert out.startswith("OK Success") and '"id": "SIMP-M-T9-001"' in out


def test_chain_view_shows_text_ids_and_the_old_number(migrated_one_file):
    new = migrated_one_file.supersede_entry(471, content="X was fixed on Windows", scope="global")["entry"]["id"]
    text = memory_read.describe_entry("#471")
    assert text.startswith("SIMP-M-T9-002 (was #471) [fact, importance 6, scope simplex_mind, authored 2026-01-02, "
                           "superseded]")                                 # F68: as search's state says
    assert f"  superseded by {new} (authored " in text and "(was #" not in text.split("superseded by")[1]
    text = memory_read.describe_entry(new)
    assert text.startswith(f"{new} [fact")
    assert "  supersedes SIMP-M-T9-002 (was #471) (authored 2026-01-02): X is broken on Windows" in text
    assert memory_read.describe_entry(404) == "ERROR Memory entry 404 not found"


def test_memory_write_supersedes_an_old_id(migrated_one_file, monkeypatch, capsys):
    from memory import memory_write
    monkeypatch.setattr(memory_write, "_memory_tree", None)
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "simplex_mind",
                                     "--content", "the port moved to 9090", "--supersedes", "#470"])
    memory_write.main()
    out = capsys.readouterr().out
    assert out.startswith("OK Memory entry created with ID SIMP-M-T9-003, superseding SIMP-M-T9-001")


# --- live-path backup ---

def _live_layout(tmp_path, monkeypatch):
    mem_dir = tmp_path / "database" / "memory"
    mem_dir.mkdir(parents=True)
    monkeypatch.setattr(memory_db, "MEMORY_DIR", mem_dir)
    live = mem_dir / "memory.db"
    monkeypatch.setattr(memory_db, "DB_PATH", live)
    monkeypatch.setattr(memory_db, "_schema_ready", False)
    return live, tmp_path / "database" / "backups"


def test_live_default_path_is_backed_up_before_v7(tmp_path, monkeypatch, capsys):
    live, backups = _live_layout(tmp_path, monkeypatch)
    _v6_file(live, [(1, "global", None, "a fact on the live file"), (2, "global", None, "another")])
    memory_db.get_connection().close()
    [copy] = list(backups.glob("*-pre-memory-v7/memory.db"))
    assert copy.parent.name[:15].replace("-", "").isdigit() and copy.parent.name[15] == "Z"
    raw = sqlite3.connect(copy)
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 6
    assert _all(raw, "SELECT id, content FROM memory_entries ORDER BY id") == [
        (1, "a fact on the live file"), (2, "another")]
    raw.close()
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and str(copy) in err
    conn = memory_db.get_connection()
    assert conn.execute("SELECT id FROM memory_entries WHERE old_id = 2").fetchone()[0] == "SIMP-M-T9-002"
    conn.close()


def test_no_backup_for_an_empty_live_file_another_path_or_a_copy(tmp_path, monkeypatch, capsys):
    live, backups = _live_layout(tmp_path, monkeypatch)
    _v6_file(live, [])
    assert memory_db.layout() == memory_db.SPLIT             # live but empty: not the combined file (SIMP-D1-180)
    other = tmp_path / "elsewhere.db"
    _v6_file(other, [(1, "global", None, "a fact elsewhere")])
    _open(monkeypatch, other).close()                        # rows, but not the live default path
    monkeypatch.setattr(memory_db, "DB_PATH", live)
    copy = tmp_path / "copy.db"
    _v6_file(copy, [(1, "global", None, "a fact in a copy")])
    with memory_db.use_db(copy):
        memory_db.get_connection().close()                   # a use_db copy
    assert not backups.exists()
    assert "backed up" not in capsys.readouterr().err


def test_failed_opens_without_a_machine_id_write_no_backup(tmp_path, monkeypatch, capsys):
    """Fix round 1: the machine id is checked before the backup, so a machine
    without one copies nothing on each failed open (every hook, every prompt)."""
    live, backups = _live_layout(tmp_path, monkeypatch)
    _v6_file(live, [(1, "global", None, "a fact on the live file")])
    monkeypatch.setattr(project_resolver, "_machine_cache", None)
    for _ in range(3):
        monkeypatch.setattr(memory_db, "_schema_ready", False)
        with pytest.raises(RuntimeError, match="No machine id configured"):
            memory_db.get_connection()
    assert not backups.exists()
    assert "backed up" not in capsys.readouterr().err


def test_repeated_failed_migrations_back_up_once_until_the_file_changes(tmp_path, monkeypatch, capsys):
    live, backups = _live_layout(tmp_path, monkeypatch)
    _v6_file(live, [(1, "global", None, "a fact on the live file")])

    def broken(scope, tags=None):
        raise RuntimeError("rebuild failed")
    monkeypatch.setattr(memory_db, "memory_prefix", broken)
    stamps = iter(["2026-10-31 04:01:15", "2026-10-31 04:01:16", "2026-10-31 04:01:17", "2026-10-31 04:01:18"])

    class Clock(memory_db.datetime):
        @classmethod
        def now(cls, tz=None):
            return memory_db.datetime.fromisoformat(next(stamps)).replace(tzinfo=tz)
    monkeypatch.setattr(memory_db, "datetime", Clock)

    def open_fails():
        monkeypatch.setattr(memory_db, "_schema_ready", False)
        with pytest.raises(RuntimeError, match="rebuild failed"):
            memory_db.get_connection()
    for _ in range(3):
        open_fails()
    assert [p.parent.name for p in backups.glob("*-pre-memory-v7/memory.db")] == ["20261031-040115Z-pre-memory-v7"]
    assert capsys.readouterr().err.count("backed up") == 1
    raw = sqlite3.connect(live)      # the file changes (old code wrote to it): its new state gets its own copy
    raw.execute("INSERT INTO memory_entries (type, content, content_hash) VALUES ('fact', 'written later', 'h9')")
    raw.commit()
    raw.close()
    open_fails()
    open_fails()
    assert sorted(p.parent.name for p in backups.glob("*-pre-memory-v7/memory.db")) == [
        "20261031-040115Z-pre-memory-v7", "20261031-040116Z-pre-memory-v7"]


# --- migration 8: 'global' splits into 'you' and 'simplex_mind' (SIMP-D1-180, piece 2) ---

V8_ENTRIES = [
    (1, "global", None, "the brain digest is byte stable"),                 # untagged -> simplex_mind
    (2, "alpha", ["project:alpha"], "alpha keeps clamps in bay two"),
    (3, "global", ["kind:brain"], "the old gate rule", 5),                  # superseded (inactive) -> simplex_mind
    (4, "global", ["kind:you"], "the user prefers short answers"),         # -> you
    (5, "global", ["kind:brain"], "the new gate rule"),
    (6, "global", ["kind:you"], "the user once wanted long answers"),      # retired below -> you
    (8, "global", ["kind:you"], "the user reads tables before prose"),     # never filed -> you/unsorted
    (10, "alpha", None, "alpha paints the fab jigs blue"),
]
# (path, parent) of the v6 tree; the global root keeps its default name 'global'
V8_NODES = [("global", None), ("global/tools", "global"), ("global/tools/clamps", "global/tools"),
            ("alpha", None), ("alpha/fab", "alpha")]
V8_LINKS = [(1, "global/tools"), (1, "alpha/fab"),          # brain memory: keeps global/tools, loses alpha/fab
            (4, "global/tools"), (4, "alpha/fab"),          # a you memory under two other scopes' nodes
            (5, "alpha/fab"),                               # brain memory under alpha only -> simplex_mind/unsorted
            (2, "global/tools"),                            # a project memory under a brain node -> alpha/unsorted
            (10, "alpha/fab"), (3, "global/tools")]         # 3 is inactive: unlinked from nothing (same scope)


def _v8_source(path, nodes=V8_NODES, links=V8_LINKS):
    _v6_file(path, V8_ENTRIES)
    conn = sqlite3.connect(path)
    conn.execute("UPDATE memory_entries SET is_active = 0, context = 'retired 2026-01-03: stale' WHERE id = 6")
    for node_path, parent in nodes:
        conn.execute("INSERT INTO memory_nodes (path, scope, parent_path, name) VALUES (?, ?, ?, ?)",
                     (node_path, node_path.split("/")[0], parent, node_path.rsplit("/", 1)[-1]))
    for old, node_path in links:
        conn.execute("INSERT INTO memory_node_links (entry_id, node_id, source) SELECT ?, id, 'manual' "
                     "FROM memory_nodes WHERE path = ?", (old, node_path))
    conn.commit()
    conn.close()


def _tree_state(conn):
    return (_all(conn, "SELECT id, scope, tags, is_active FROM memory_entries ORDER BY rowid"),
            _all(conn, "SELECT id, path, scope, parent_path, name, is_active, embedding FROM memory_nodes ORDER BY id"),
            _all(conn, "SELECT entry_id, node_id, source FROM memory_node_links ORDER BY entry_id, node_id"),
            _all(conn, "SELECT node_id, term, weight, source FROM node_keywords ORDER BY node_id, term, source"))


def _links(conn):
    out = {}
    for old, node_path in _all(conn, "SELECT e.old_id, n.path FROM memory_node_links l JOIN memory_entries e "
                                     "ON e.id = l.entry_id JOIN memory_nodes n ON n.id = l.node_id "
                                     "ORDER BY e.old_id, n.path"):
        out.setdefault(old, []).append(node_path)
    return out


def test_migration_8_splits_global_rows_by_their_tag(tmp_path, monkeypatch, fake_projects):
    path = tmp_path / "v6.db"
    _v8_source(path)
    raw = sqlite3.connect(path)
    node_ids = dict(_all(raw, "SELECT path, id FROM memory_nodes"))
    raw.close()
    conn = _open(monkeypatch, path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 8
        assert _all(conn, "SELECT old_id, id, scope, is_active FROM memory_entries ORDER BY rowid") == [
            (1, "SIMP-M-T9-001", "simplex_mind", 1), (2, "ALPH-M-T9-001", "alpha", 1),
            (3, "SIMP-M-T9-002", "simplex_mind", 0), (4, "USER-M-T9-001", "you", 1),
            (5, "SIMP-M-T9-003", "simplex_mind", 1), (6, "USER-M-T9-002", "you", 0),
            (8, "USER-M-T9-003", "you", 1), (10, "ALPH-M-T9-002", "alpha", 1)]
        # tags untouched: no project:<name> added or changed
        assert _all(conn, "SELECT old_id, tags FROM memory_entries WHERE old_id IN (2, 4)") == [
            (2, '["project:alpha"]'), (4, '["kind:you"]')]
        # the global tree is the simplex_mind tree; node ids kept; the root's default name follows
        nodes = {r[0]: r[1:] for r in _all(conn, "SELECT path, id, scope, parent_path, name FROM memory_nodes")}
        assert nodes["simplex_mind"] == (node_ids["global"], "simplex_mind", None, "simplex_mind")
        assert nodes["simplex_mind/tools"] == (node_ids["global/tools"], "simplex_mind", "simplex_mind", "tools")
        assert nodes["simplex_mind/tools/clamps"] == (node_ids["global/tools/clamps"], "simplex_mind",
                                                      "simplex_mind/tools", "clamps")
        assert not [p for p in nodes if p.split("/")[0] == "global"]
        # a you root and its unsorted node; unsorted nodes where a memory needed one
        assert nodes["you"][1:] == ("you", None, "you")
        assert nodes["you/unsorted"][1:] == ("you", "you", "unsorted")
        assert nodes["simplex_mind/unsorted"][1:] == ("simplex_mind", "simplex_mind", "unsorted")
        assert nodes["alpha/unsorted"][1:] == ("alpha", "alpha", "unsorted")
        assert conn.execute("SELECT description FROM memory_nodes WHERE path = 'you/unsorted'").fetchone()[0] == (
            "Holds memories that no group fits yet.")
        # every link under the memory's own scope; re-filed ones from the backfill
        assert _links(conn) == {1: ["simplex_mind/tools"], 2: ["alpha/unsorted"], 3: ["simplex_mind/tools"],
                                4: ["you/unsorted"], 5: ["simplex_mind/unsorted"], 8: ["you/unsorted"],
                                10: ["alpha/fab"]}
        assert _all(conn, "SELECT e.old_id, l.source FROM memory_node_links l JOIN memory_entries e "
                          "ON e.id = l.entry_id WHERE l.source = 'backfill' ORDER BY e.old_id") == [
            (2, "backfill"), (4, "backfill"), (5, "backfill"), (8, "backfill")]
        # keywords of the nodes whose members changed are rebuilt from their members now
        terms = {p: {r[0] for r in conn.execute(
            "SELECT k.term FROM node_keywords k JOIN memory_nodes n ON n.id = k.node_id "
            "WHERE n.path = ? AND k.source = 'member'", (p,))} for p in ("you/unsorted", "alpha/fab")}
        from memory.memory_tree import terms_of
        assert set(terms_of("short answers tables")) <= terms["you/unsorted"]
        assert set(terms_of("answers")).isdisjoint(terms["alpha/fab"]) and set(terms_of("paints")) <= terms["alpha/fab"]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        # a second run changes nothing
        before = _tree_state(conn)
        memory_db._migration_8_split_global(conn)
        assert _tree_state(conn) == before
    finally:
        conn.close()


def test_migration_8_on_an_unbuilt_tree_adds_no_node(tmp_path, monkeypatch, fake_projects):
    """Only scope roots (or no tree): the scopes move, nothing is filed (file_auto's rule) and no
    'you' node is added, so tree_built() stays False and the weekly upkeep still builds the tree."""
    path = tmp_path / "v6.db"
    _v8_source(path, nodes=[("global", None), ("alpha", None)], links=[(1, "global"), (4, "global")])
    conn = _open(monkeypatch, path)
    try:
        assert _all(conn, "SELECT path, scope, name FROM memory_nodes ORDER BY path") == [
            ("alpha", "alpha", "alpha"), ("simplex_mind", "simplex_mind", "simplex_mind")]
        assert _links(conn) == {1: ["simplex_mind"]}   # 4 (you) left the brain root and is not re-filed
        assert dict(_all(conn, "SELECT old_id, scope FROM memory_entries WHERE old_id IN (1, 4)")) == {
            1: "simplex_mind", 4: "you"}
    finally:
        conn.close()
    from memory import memory_tree
    assert memory_tree.tree_built() is False


def test_migration_8_warns_when_the_keyword_rebuild_fails(tmp_path, monkeypatch, fake_projects, capsys):
    """F16: the scope moves stand when rebuilding the touched nodes' keywords fails, and one WARN on stderr
    names the repair instead of the failure passing in silence."""
    from memory import memory_tree

    def broken(node_id, conn=None):
        raise RuntimeError("keyword table locked")
    for mod in {memory_tree, sys.modules.get("memory_tree")} - {None}:
        monkeypatch.setattr(mod, "rebuild_keywords", broken)
    path = tmp_path / "v6.db"
    _v8_source(path)
    conn = _open(monkeypatch, path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 8
        assert _all(conn, "SELECT old_id, scope FROM memory_entries WHERE old_id IN (1, 4)") == [
            (1, "simplex_mind"), (4, "you")]
    finally:
        conn.close()
    err = capsys.readouterr().err
    assert "WARN memory migration 8: rebuilding the keywords of" in err
    assert "RuntimeError: keyword table locked" in err and "`simplex memory tree maintain`" in err


def test_migration_8_refuses_a_taken_simplex_mind_path_and_writes_nothing(tmp_path, monkeypatch, fake_projects):
    path = tmp_path / "v6.db"
    _v8_source(path, nodes=V8_NODES + [("simplex_mind", None)], links=[])
    monkeypatch.setattr(memory_db, "MIGRATIONS", [m for m in memory_db.MIGRATIONS if m[0] <= 7])
    _open(monkeypatch, path).close()
    raw = sqlite3.connect(path)
    before = _tree_state(raw)
    with pytest.raises(RuntimeError, match="node path simplex_mind already exists"):
        memory_db._migration_8_split_global(raw)
    assert _tree_state(raw) == before
    raw.close()


def test_migration_8_is_frozen_literal_sql():
    import inspect
    src = "".join(inspect.getsource(fn).split('"""')[2]   # the code after each docstring
                  for fn in (memory_db._migration_8_split_global, memory_db._v8_ensure_unsorted))
    assert "f'''" not in src and 'f"""' not in src and "format(" not in src
    assert "execute(f" not in src
    for name in ("BRAIN_SCOPE", "YOU_SCOPE", "_split_global(", "UNSORTED"):   # no mutable constant
        assert name not in src, name


def test_migration_8_keeps_a_superseded_by_pointer_that_now_crosses_scopes(tmp_path, monkeypatch, fake_projects):
    """A former global row superseded by a project's row (the live file has two into one project): the
    pointer stays, and entry_chain and memory_read follow it across the scopes (user ruling 2026-10-31)."""
    path = tmp_path / "v6.db"
    _v6_file(path, [(1, "global", None, "the old brain rule", 2), (2, "alpha", None, "the alpha rule now"),
                    (3, "global", ["kind:you"], "the user wanted x", 4), (4, "alpha", None, "alpha does y")])
    conn = _open(monkeypatch, path)
    try:
        assert _all(conn, "SELECT old_id, scope, is_active, superseded_by FROM memory_entries ORDER BY rowid") == [
            (1, "simplex_mind", 0, "ALPH-M-T9-001"), (2, "alpha", 1, None),
            (3, "you", 0, "ALPH-M-T9-002"), (4, "alpha", 1, None)]
    finally:
        conn.close()
    assert [e["id"] for e in memory_db.entry_chain("SIMP-M-T9-001")["successors"]] == ["ALPH-M-T9-001"]
    assert "  superseded by ALPH-M-T9-001 (was #2) (authored " in memory_read.describe_entry("SIMP-M-T9-001")
    assert "  supersedes SIMP-M-T9-001 (was #1) (authored " in memory_read.describe_entry("ALPH-M-T9-001")
