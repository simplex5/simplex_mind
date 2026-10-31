"""Text memory ids (SIMP-D1-180, piece 1a): memory.db v7 keys entries by
<PREFIX>-M-<MACHINE>-NNN, keeps the integer id each row had before as old_id,
and every function that takes an id resolves both forms. conftest pins the
machine id to T9."""
import json
import sqlite3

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


def _open(monkeypatch, path):
    monkeypatch.setattr(memory_db, "DB_PATH", path)
    monkeypatch.setattr(memory_db, "_schema_ready", False)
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
    conn = _open(monkeypatch, v6)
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
        _open(monkeypatch, v6)
    raw = sqlite3.connect(v6)
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 6
    assert _schema(raw) == schema and _all(raw, "SELECT * FROM memory_entries ORDER BY id") == rows
    raw.close()
    monkeypatch.setattr(memory_db, "memory_prefix", real)
    conn = _open(monkeypatch, v6)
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


# --- prefix rules ---

def test_prefix_rules(fake_projects):
    assert memory_db.memory_prefix("global") == "SIMP"
    assert memory_db.memory_prefix("global", ["SIMP-D1-180"]) == "SIMP"
    assert memory_db.memory_prefix("global", ["x", "kind:you"]) == "USER"
    assert memory_db.memory_prefix("global", json.dumps(["kind:you"])) == "USER"   # the stored JSON text
    assert memory_db.memory_prefix("alpha", ["kind:you"]) == "ALPH"                # registered: its ticket prefix
    assert memory_db.memory_prefix("beta-x 2") == "BETAX2"                         # unregistered, never SIMP
    assert memory_db.memory_prefix("simplex_mind") == "SIMPLEXMIND"                # not in projects.yaml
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
    conn = mem_db.get_connection()
    conn.execute("INSERT INTO memory_counter (prefix, next_num) VALUES ('SIMP', 999)")
    conn.commit()
    conn.close()
    assert mem_db.add_entry("number nine nine nine", scope="global")["entry"]["id"] == "SIMP-M-T9-999"
    assert mem_db.add_entry("number one thousand", scope="global")["entry"]["id"] == "SIMP-M-T9-1000"


def test_no_machine_id_raises_the_guidance_and_writes_nothing(mem_db, monkeypatch):
    monkeypatch.setattr(project_resolver, "_machine_cache", None)
    conn = mem_db.get_connection()   # an empty file migrates with no machine id
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 7
    conn.close()
    with pytest.raises(RuntimeError, match="machine: <ID>` key to projects.yaml"):
        mem_db.add_entry("needs a machine", scope="global")
    conn = mem_db.get_connection()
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

@pytest.fixture
def migrated(tmp_path, monkeypatch, fake_projects):
    path = tmp_path / "old.db"
    _v6_file(path, [(470, "global", None, "the port is 8080"), (471, "global", None, "X is broken on Windows"),
                    (472, "alpha", None, "alpha keeps its jigs in bay two")])
    _open(monkeypatch, path).close()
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


def test_clis_take_both_forms(migrated, capsys, monkeypatch):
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


def test_chain_view_shows_text_ids_and_the_old_number(migrated):
    new = migrated.supersede_entry(471, content="X was fixed on Windows", scope="global")["entry"]["id"]
    text = memory_read.describe_entry("#471")
    assert text.startswith("SIMP-M-T9-002 (was #471) [fact, importance 6, scope global, authored 2026-01-02, retired]")
    assert f"  superseded by {new} (authored " in text and "(was #" not in text.split("superseded by")[1]
    text = memory_read.describe_entry(new)
    assert text.startswith(f"{new} [fact")
    assert "  supersedes SIMP-M-T9-002 (was #471) (authored 2026-01-02): X is broken on Windows" in text
    assert memory_read.describe_entry(404) == "ERROR Memory entry 404 not found"


def test_memory_write_supersedes_an_old_id(migrated, monkeypatch, capsys):
    from memory import memory_write
    monkeypatch.setattr(memory_write, "_memory_tree", None)
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "global",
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
    memory_db.get_connection().close()                       # live but empty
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
