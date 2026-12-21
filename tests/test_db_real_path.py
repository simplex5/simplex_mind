"""Every brain database is opened by its real path (SIMP-D2-236).

On Windows SQLite names a database's -wal and -shm from the path it is given:
a write through a symlink keeps its own -wal beside the link. _common's
real_db_path / connect_db resolve the path first; a static check holds every
connect in src/ and scripts/ to them."""
import ast
import os
import sqlite3
from pathlib import Path

import pytest

import _common
from _common import connect_db, real_db_path, real_db_uri
from project_relay import fastcheck

ROOT = Path(__file__).resolve().parents[1]

MARKER = "# db-real-path"


def _link(link: Path, target: Path) -> Path:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"cannot make a symlink here ({type(e).__name__}: {e})")
    return link


def _db(path: Path, value: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.execute("CREATE TABLE t (v TEXT)")
    con.execute("INSERT INTO t VALUES (?)", (value,))
    con.commit()
    con.close()
    return path


def _file_of(con) -> str:
    return next(r[2] for r in con.execute("PRAGMA database_list") if r[1] == "main")


def _real(path) -> str:
    return os.path.realpath(str(path))


# ── real_db_path ────────────────────────────────────────────────────────────

def test_real_db_path_resolves_a_str_and_a_path(tmp_path):
    db = tmp_path / "a.db"
    assert real_db_path(str(db)) == _real(db)
    assert real_db_path(db) == _real(db)
    assert isinstance(real_db_path(db), str)


@pytest.mark.parametrize("value", [":memory:", "", "file:a.db?mode=ro", "FILE:a.db", None, 3, b"a.db"])
def test_real_db_path_passes_through_what_is_not_a_file_path(value):
    assert real_db_path(value) == value


def test_real_db_path_follows_a_dangling_link_to_where_its_file_would_be(tmp_path):
    real = tmp_path / "main" / "gone.db"
    real.parent.mkdir()
    link = _link(tmp_path / "worktree" / "gone.db", real)
    assert not link.exists()
    assert real_db_path(link) == _real(real)


def test_real_db_path_follows_a_link(tmp_path):
    real = _db(tmp_path / "main" / "tickets.db")
    link = _link(tmp_path / "worktree" / "tickets.db", real)
    assert real_db_path(link) == _real(real)
    assert real_db_path(str(link)) == _real(real)


# ── real_db_uri ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("uri", ["file::memory:", "file::memory:?cache=shared", "file:mem1?mode=memory&cache=shared",
                                 "file:x?vfs=memdb", "file:", "file:?mode=ro", "file://otherhost/x.db?mode=ro"])
def test_real_db_uri_passes_memory_empty_and_remote_through(uri):
    assert real_db_uri(uri) == uri


def test_real_db_uri_keeps_the_query_exactly(tmp_path):
    db = tmp_path / "a.db"
    out = real_db_uri(f"file:{db.as_posix()}?mode=ro&cache=private")
    assert out.endswith("?mode=ro&cache=private")
    assert out.startswith("file:") and not out.startswith("file://")


@pytest.mark.skipif(os.name != "nt", reason="the drive-letter URI shapes are Windows paths")
def test_real_db_uri_reads_every_windows_shape_as_one_file(tmp_path):
    db = tmp_path / "a.db"
    want = "file:" + _real(db).replace("\\", "/") + "?mode=ro"
    assert real_db_uri(db.as_uri() + "?mode=ro") == want                          # file:///H:/...
    assert real_db_uri(f"file:{db.as_posix()}?mode=ro") == want                    # file:H:/...
    assert real_db_uri("file:" + str(db).replace("\\", "/") + "?mode=ro") == want  # a hand-built one
    assert real_db_uri(f"file://localhost/{db.as_posix()}?mode=ro") == want


# Every URI shape the brain builds, in a folder whose name a URI must escape
# (a space, a % that is no escape): the resolved URI opens the file the raw
# one opens.
_SHAPES = {
    "as_uri": lambda p: p.as_uri() + "?mode=ro",
    "resolve_as_uri": lambda p: p.resolve().as_uri() + "?mode=ro",
    "as_posix": lambda p: f"file:{p.as_posix()}?mode=ro",
    "as_posix_rw": lambda p: f"file:{p.as_posix()}?mode=rw",
    "plain_uri_flag": lambda p: str(p),
    "fastcheck_sqlite_uri": lambda p: fastcheck.sqlite_uri(str(p)),
}


@pytest.mark.parametrize("shape", sorted(_SHAPES))
def test_connect_db_opens_the_file_the_raw_uri_opens(tmp_path, shape):
    db = _db(tmp_path / "a b%zz,1" / "one two.db", value="the right file")
    uri = _SHAPES[shape](db)
    raw = sqlite3.connect(uri, uri=True)
    try:
        want = _file_of(raw)
        assert raw.execute("SELECT v FROM t").fetchall() == [("the right file",)]
    finally:
        raw.close()
    con = connect_db(uri, uri=True)
    try:
        assert _real(_file_of(con)) == _real(want)
        assert con.execute("SELECT v FROM t").fetchall() == [("the right file",)]
    finally:
        con.close()


def test_connect_db_opens_an_as_uri_path_holding_hash_and_escapes(tmp_path):
    """as_uri() escapes # and %; the rebuilt URI must escape them again, or
    SQLite would cut the path at the # or decode the %."""
    db = _db(tmp_path / "x#1 %41" / "a.db", value="the right file")
    con = connect_db(db.as_uri() + "?mode=ro", uri=True)
    try:
        assert _real(_file_of(con)) == _real(db)
        assert con.execute("SELECT v FROM t").fetchall() == [("the right file",)]
    finally:
        con.close()


def test_connect_db_keeps_read_only(tmp_path):
    db = _db(tmp_path / "a.db")
    con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            con.execute("INSERT INTO t VALUES ('no')")
    finally:
        con.close()


def test_connect_db_opens_memory_and_passes_keywords(tmp_path):
    con = connect_db(":memory:", isolation_level=None)
    try:
        assert con.isolation_level is None
        assert _file_of(con) == ""
    finally:
        con.close()
    shared = connect_db("file::memory:?cache=shared", uri=True)
    try:
        assert _file_of(shared) == ""
    finally:
        shared.close()


def test_connect_db_on_a_plain_path_and_a_path_object(tmp_path):
    db = _db(tmp_path / "a.db")
    for target in (str(db), db):
        con = connect_db(target, timeout=1)
        try:
            assert _real(_file_of(con)) == _real(db)
        finally:
            con.close()


def test_connect_db_reaches_a_patched_sqlite3_connect(tmp_path, monkeypatch):
    seen = []
    real = sqlite3.connect

    def spy(database, *a, **kw):
        seen.append(database)
        return real(database, *a, **kw)
    monkeypatch.setattr(sqlite3, "connect", spy)
    connect_db(tmp_path / "a.db").close()
    assert seen == [_real(tmp_path / "a.db")]


def test_connect_db_through_a_link_uri_opens_the_real_file(tmp_path):
    real = _db(tmp_path / "main" / "tickets.db")
    link = _link(tmp_path / "worktree" / "tickets.db", real)
    for uri in (link.as_uri() + "?mode=ro", f"file:{link.as_posix()}?mode=ro"):
        con = connect_db(uri, uri=True)
        try:
            assert _real(_file_of(con)) == _real(real)
            assert os.path.normcase(_file_of(con)) != os.path.normcase(str(link))
        finally:
            con.close()


# ── The reported failure: a write through a link ────────────────────────────

def test_a_write_through_a_link_keeps_its_wal_beside_the_real_file(tmp_path):
    real = _db(tmp_path / "main" / "tickets.db", value="before")
    link = _link(tmp_path / "worktree" / "tickets.db", real)
    writer = connect_db(link)
    try:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO t VALUES ('through the link')")
        writer.commit()
        assert Path(f"{real}-wal").exists()
        assert not Path(f"{link}-wal").exists()
        assert not Path(f"{link}-shm").exists()
        reader = sqlite3.connect(str(real))
        try:
            assert reader.execute("SELECT v FROM t ORDER BY rowid").fetchall() == [("before",),
                                                                                  ("through the link",)]
        finally:
            reader.close()
    finally:
        writer.close()
    assert link.is_symlink()


# ── Static check: no bare connect in src/ or scripts/ ───────────────────────

def _helper_lines() -> range:
    """The lines of _common.connect_db, the one place a bare connect belongs."""
    path = Path(_common.__file__)
    tree = ast.parse(path.read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "connect_db")
    return range(fn.lineno, fn.end_lineno + 1)


def bare_connects(roots, common: Path, allowed: range) -> list:
    """file:line of every line with a bare sqlite3 connect call outside the
    helper that does not end with the marker."""
    out = []
    for root in roots:
        for path in sorted(Path(root).rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if "sqlite3.connect(" not in line:
                    continue
                if path.resolve() == common.resolve() and number in allowed:
                    continue
                if line.rstrip().endswith(MARKER):
                    continue
                out.append(f"{path.relative_to(root.parent)}:{number}")
    return out


def test_no_bare_sqlite_connect_in_src_or_scripts():
    found = bare_connects([ROOT / "src", ROOT / "scripts"], Path(_common.__file__), _helper_lines())
    assert found == [], (
        "a bare sqlite3.connect( opens a database by the path it is given; on Windows a write through a "
        f"symlink then keeps its -wal beside the link. Use _common.connect_db (or, in a file that must not "
        f"import _common, os.path.realpath on the line ending with '{MARKER}'): " + ", ".join(found))


def test_the_static_check_finds_a_planted_bare_connect(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "tool.py").write_text(
        "import sqlite3\n"
        "con = sqlite3.connect('a.db')\n"
        "ok = sqlite3.connect(os.path.realpath('a.db'))  " + MARKER + "\n", encoding="utf-8")
    assert bare_connects([src], Path(_common.__file__), _helper_lines()) == ["src" + os.sep + "tool.py:2"]


def test_the_helper_holds_the_only_unmarked_connect_in_common():
    lines = Path(_common.__file__).read_text(encoding="utf-8").splitlines()
    inside = [n for n in _helper_lines() if "sqlite3.connect(" in lines[n - 1]]
    assert len(inside) == 1


# ── Moves, replaces and -wal reads on a linked database ─────────────────────

def test_a_merge_result_replaces_the_real_file_and_the_link_stays(tmp_path):
    import project_db_git
    real = _db(tmp_path / "main" / "tickets.db", value="ours")
    link = _link(tmp_path / "worktree" / "tickets.db", real)
    result = _db(tmp_path / "work" / "result.db", value="merged")
    project_db_git._replace(result, link)
    assert link.is_symlink()
    assert real.read_bytes() == result.read_bytes()
    assert sorted(p.name for p in link.parent.iterdir()) == ["tickets.db"]      # no temp file beside the link


def test_wal_frames_reads_the_wal_beside_the_real_file(tmp_path):
    import project_db_git
    real = _db(tmp_path / "main" / "tickets.db")
    link = _link(tmp_path / "worktree" / "tickets.db", real)
    writer = connect_db(link)
    try:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO t VALUES ('in the wal')")
        writer.commit()
        assert project_db_git.wal_frames(link) == project_db_git.wal_frames(real) > 0
    finally:
        writer.close()


def test_a_split_refuses_a_linked_memory_db_and_moves_nothing(tmp_path, monkeypatch):
    """The stores and the archive land in the checkout the split runs in: a
    memory.db linked from another checkout is refused, never followed."""
    from memory import memory_db, memory_split
    mem = tmp_path / "worktree" / "database" / "memory"
    monkeypatch.setattr(memory_db, "MEMORY_DIR", mem)
    real = _db(tmp_path / "main" / "database" / "memory" / "memory.db", value="the old file")
    before = real.read_bytes()
    link = _link(mem / "memory.db", real)
    assert memory_split.refusals(link) == [
        f"{link} is a link to {_real(real)}; run the split in the checkout that owns that file"]
    monkeypatch.setattr(memory_split.backup_db, "backup_all",          # a refusal that slipped would stop here,
                        lambda *a, **k: pytest.fail("the split ran past its refusals"))   # before any live path
    result = memory_split.run(apply=True, say=lambda *a: None)
    assert result["outcome"] == "refused"
    assert result["refusals"] == memory_split.refusals(link)
    assert link.is_symlink() and real.read_bytes() == before
    assert sorted(p.name for p in mem.iterdir()) == ["memory.db"]               # no archive/, no work folder
    assert sorted(p.name for p in real.parent.iterdir()) == ["memory.db"]


def test_archive_checkpoints_a_wal_with_frames_into_the_archived_file(tmp_path, monkeypatch):
    """A live memory.db in WAL mode with rows only in its -wal: archive()
    checkpoints them into the file before the move, so the archive holds
    every row and no -wal or -shm is left beside the live path or the archive."""
    import shutil
    import project_db_git
    from memory import memory_db, memory_split
    mem = tmp_path / "database" / "memory"
    monkeypatch.setattr(memory_db, "MEMORY_DIR", mem)
    source = _db(tmp_path / "source" / "memory.db", value="in the file")
    writer = sqlite3.connect(str(source))
    try:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO t VALUES ('only in the wal')")
        writer.commit()
        live = mem / "memory.db"
        mem.mkdir(parents=True)
        for suffix in ("", "-wal"):                       # a closed copy that still has frames in its -wal
            shutil.copyfile(f"{source}{suffix}", f"{live}{suffix}")
    finally:
        writer.close()
    assert project_db_git.wal_frames(live) > 0
    dest, warnings = memory_split.archive(live)
    assert warnings == []
    assert not live.exists()
    assert [p for p in memory_split._companions(live) + memory_split._companions(dest)[1:] if p.exists()] == []
    con = sqlite3.connect(str(dest))
    try:
        assert con.execute("SELECT v FROM t ORDER BY rowid").fetchall() == [("in the file",), ("only in the wal",)]
    finally:
        con.close()


def test_roll_back_moves_the_real_store_and_restores_through_the_link(tmp_path):
    from memory import memory_split
    real = _db(tmp_path / "main" / "you.db", value="placed by the split")
    link = _link(tmp_path / "worktree" / "you.db", real)
    before = _db(tmp_path / "work" / "tracked" / "you.db", value="before the merge")
    moved = memory_split.roll_back([("you", link)], tmp_path / "work", {"you": before})
    rolled = tmp_path / "work" / "rolled-back" / "you.db"
    assert (_real(real), str(rolled)) in moved
    assert link.is_symlink()
    con = sqlite3.connect(str(rolled))
    try:
        assert con.execute("SELECT v FROM t").fetchall() == [("placed by the split",)]
    finally:
        con.close()
    con = sqlite3.connect(str(real))
    try:
        assert con.execute("SELECT v FROM t").fetchall() == [("before the merge",)]
    finally:
        con.close()
