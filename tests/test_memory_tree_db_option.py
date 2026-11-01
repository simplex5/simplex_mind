"""The memory tree tools on a copy of memory.db (SIMP-D1-098): memory_db.use_db
swaps every loaded memory_db module onto the copy and back, and `simplex memory
tree show | keywords | draft | apply --db COPY` run inside it. The "live"
database here is the conftest's temp DB_PATH; the copy is made from it with
backup_db.backup_one. Embeddings are stubbed — no model is loaded."""
import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest
import yaml


@pytest.fixture
def tree_env(mem_db, fake_projects, monkeypatch, tmp_path):
    """A live temp memory.db with one 'alpha' memory, its copy under snap/,
    empty fixture ticket DBs, a stubbed embedding backend, MEMORY_DIR moved to
    tmp, and backup_all made to fail the test if anything calls it."""
    import backup_db
    import project_resolver
    from memory import embed_memory, memory_tree_backfill
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    dbs = {"alpha": tmp_path / "alpha-tickets.db", "simplex_mind": tmp_path / "brain-tickets.db"}
    for path in dbs.values():
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, subject TEXT, epic TEXT)")
        conn.commit()
        conn.close()
    monkeypatch.setattr(project_resolver, "get_ticket_db_path", lambda target=None: dbs[target])
    monkeypatch.setattr(memory_tree_backfill, "MEMORY_DIR", tmp_path / "memdir")

    def no_backup_all(dest=None, echo=False):
        raise AssertionError("backup_all must not run on a --db copy")
    monkeypatch.setattr(backup_db, "backup_all", no_backup_all)

    mem_db.add_entry("weld bracket fillet size", entry_type="fact", importance=5, scope="alpha")
    copy = tmp_path / "snap" / "copy.db"
    backup_db.backup_one(Path(mem_db.DB_PATH), copy)
    return {"db": mem_db, "live": Path(mem_db.DB_PATH), "copy": copy, "tmp": tmp_path}


def _count(path, sql):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql).fetchone()[0]
    finally:
        conn.close()


@pytest.fixture
def bare_memory_db(monkeypatch, tmp_path):
    """A second module object for memory_db, loaded as the bare `memory_db`
    the way a script fallback import loads it. sys.path and the modules its
    fallback import loads are put back afterwards."""
    from memory import memory_db
    monkeypatch.setattr(sys, "path", list(sys.path))
    loaded = set(sys.modules)
    spec = importlib.util.spec_from_file_location("memory_db", memory_db.__file__)
    bare = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "memory_db", bare)
    spec.loader.exec_module(bare)
    monkeypatch.setattr(bare, "DB_PATH", tmp_path / "bare-live.db")
    monkeypatch.setattr(bare, "_schema_ready", {"bare-ready"})
    assert bare is not memory_db
    yield bare
    for name in set(sys.modules) - loaded - {"memory_db"}:
        del sys.modules[name]


# --- use_db -----------------------------------------------------------------

def test_use_db_swaps_and_restores_both_module_objects(tree_env, bare_memory_db):
    db, live, copy = tree_env["db"], tree_env["live"], tree_env["copy"]
    ready = {"ready"}
    db._schema_ready = ready
    bare_ready = bare_memory_db._schema_ready
    bare_live = bare_memory_db.DB_PATH
    with db.use_db(copy) as active:
        assert active == copy
        for mod in (db, bare_memory_db):
            assert mod.DB_PATH == copy
            assert mod._schema_ready == set()      # per-file migrations reset (SIMP-D1-180)
            assert mod.copy_in_use() == copy
        # a write through either module lands in the copy
        conn = bare_memory_db.get_connection()
        try:
            conn.execute("UPDATE memory_entries SET importance = 9")
            conn.commit()
        finally:
            conn.close()
    assert db.DB_PATH == live and bare_memory_db.DB_PATH == bare_live
    assert db._schema_ready is ready and bare_memory_db._schema_ready is bare_ready
    assert db.copy_in_use() is None and bare_memory_db.copy_in_use() is None
    assert _count(copy, "SELECT MAX(importance) FROM memory_entries") == 9
    assert _count(live, "SELECT MAX(importance) FROM memory_entries") == 5
    assert not Path(bare_live).exists()


def test_use_db_restores_after_an_exception(tree_env, bare_memory_db):
    db, live, copy = tree_env["db"], tree_env["live"], tree_env["copy"]
    bare_live = bare_memory_db.DB_PATH
    with pytest.raises(RuntimeError, match="boom"):
        with db.use_db(copy):
            assert db.DB_PATH == copy and bare_memory_db.DB_PATH == copy
            raise RuntimeError("boom")
    assert db.DB_PATH == live and bare_memory_db.DB_PATH == bare_live
    assert db.copy_in_use() is None and bare_memory_db.copy_in_use() is None


def test_use_db_refuses_the_live_database_naming_both_paths(tree_env):
    db, live = tree_env["db"], tree_env["live"]
    # another spelling of the same file is still the live database
    other = live.parent / "." / live.name
    with pytest.raises(ValueError) as err:
        with db.use_db(other):
            pass
    assert str(other) in str(err.value) and str(live) in str(err.value)
    assert db.DB_PATH == live and db.copy_in_use() is None


def test_use_db_refuses_a_path_that_does_not_exist_and_creates_none(tree_env):
    db, live, tmp = tree_env["db"], tree_env["live"], tree_env["tmp"]
    missing = tmp / "nowhere" / "copy.db"
    with pytest.raises(ValueError, match="no database file"):
        with db.use_db(missing):
            pass
    assert not missing.exists() and not missing.parent.exists()
    assert db.DB_PATH == live


# --- the CLI ----------------------------------------------------------------

def test_show_with_db_reads_the_copys_nodes(tree_env, capsys):
    from memory import memory_tree, memory_tree_cli
    db, copy = tree_env["db"], tree_env["copy"]
    with db.use_db(copy):
        assert memory_tree.add_node("alpha/copy-only", description="welding notes")["success"]
    assert memory_tree.add_node("alpha/live-only", description="paint notes")["success"]
    assert memory_tree_cli.main(["show", "alpha", "--db", str(copy)]) == 0
    out = capsys.readouterr().out
    assert "alpha/copy-only" in out and "alpha/live-only" not in out
    assert memory_tree_cli.main(["keywords", "alpha/copy-only", "--db", str(copy)]) == 0
    assert "weld" in capsys.readouterr().out
    assert memory_tree_cli.main(["show", "alpha"]) == 0         # without --db: the live tree
    out = capsys.readouterr().out
    assert "alpha/live-only" in out and "alpha/copy-only" not in out
    assert db.DB_PATH == tree_env["live"]


def test_apply_with_db_writes_the_copy_and_backs_up_only_it(tree_env, capsys):
    from memory import memory_tree_backfill, memory_tree_cli
    db, live, copy = tree_env["db"], tree_env["live"], tree_env["copy"]
    with db.use_db(copy):
        result = memory_tree_backfill.draft(tree_env["tmp"] / "draft.yaml")
    assert result["success"], result
    data = yaml.safe_load(Path(result["path"]).read_text(encoding="utf-8"))
    for node in data["nodes"]:
        node["description"] = f"what {node['name']} holds"
    edited = tree_env["tmp"] / "edited.yaml"
    edited.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    assert memory_tree_cli.main(["apply", str(edited), "--db", str(copy)]) == 0
    out = capsys.readouterr().out.splitlines()
    backups = sorted(copy.parent.glob("copy.pre-apply-*.db"))
    assert len(backups) == 1
    assert out[0] == f"OK backup {backups[0]}"
    assert out[-1] == "placed 1 of 1 active memories"
    assert _count(copy, "SELECT COUNT(*) FROM memory_nodes WHERE path = 'alpha/unsorted'") == 1
    assert _count(live, "SELECT COUNT(*) FROM memory_nodes") == 0
    # the backup was taken before any node was added
    assert _count(backups[0], "SELECT COUNT(*) FROM memory_nodes") == 0
    assert db.DB_PATH == live


def test_draft_with_db_writes_its_default_file_beside_the_copy(tree_env, capsys):
    from memory import memory_tree_cli
    copy = tree_env["copy"]
    assert memory_tree_cli.main(["draft", "--db", str(copy)]) == 0
    drafts = list(copy.parent.glob("memory_tree_draft-*.yaml"))
    assert len(drafts) == 1
    assert capsys.readouterr().out.splitlines()[0].startswith(f"OK draft written to {drafts[0]}: ")
    assert not (tree_env["tmp"] / "memdir").exists()
    # --out still wins
    out = tree_env["tmp"] / "elsewhere.yaml"
    assert memory_tree_cli.main(["draft", "--db", str(copy), "--out", str(out)]) == 0
    assert out.is_file() and len(list(copy.parent.glob("memory_tree_draft-*.yaml"))) == 1


@pytest.mark.parametrize("command", [["show"], ["keywords", "alpha"], ["draft"], ["apply", "x.yaml"]])
def test_db_pointing_at_the_live_database_exits_2(tree_env, capsys, command):
    from memory import memory_tree_cli
    live = tree_env["live"]
    assert memory_tree_cli.main(command + ["--db", str(live)]) == 2
    out = capsys.readouterr().out
    assert out.startswith("ERROR ") and str(live) in out
    assert tree_env["db"].DB_PATH == live


def test_db_pointing_at_a_missing_file_exits_2(tree_env, capsys):
    from memory import memory_tree_cli
    missing = tree_env["tmp"] / "no-such.db"
    assert memory_tree_cli.main(["show", "--db", str(missing)]) == 2
    assert capsys.readouterr().out.startswith("ERROR no database file at ")
    assert not missing.exists()
