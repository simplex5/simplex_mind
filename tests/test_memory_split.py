"""simplex memory split (SIMP-D1-180, piece 4): the live combined memory file
into one store per scope, on a copy first (backup, copy, split, check), then
installed and archived with --apply. Every path is a temp brain root under
tmp_path with its own projects.yaml; conftest pins the machine id to T9. The
full --apply runs as a subprocess of a copy of src/ inside that temp brain, so
the check afterwards opens the temp brain's layout fresh, as it does live."""
import hashlib
import json
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
from pathlib import Path

import pytest

import backup_db
import doctor
import project_resolver
from memory import memory_db, memory_split

REPO = Path(__file__).resolve().parents[1]
MODEL = "BAAI/bge-small-en-v1.5"


def _yaml(root, projects):
    lines = ["machine: T9", "projects:"]
    for name, (path, prefix) in projects.items():
        lines += [f"  {name}:", f"    path: {Path(path).as_posix()}", f"    ticket_prefix: {prefix}"]
    (root / "projects.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return root / "projects.yaml"


def _point_resolver(monkeypatch, root, yaml_path):
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(project_resolver, "_REPO_ROOT", root)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    monkeypatch.setattr(project_resolver, "_machine_cache", ...)
    monkeypatch.setattr(project_resolver, "_branch_cache", "develop")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A temp brain with alpha (folder present), gamma (registered, folder
    missing, no memories) and beta (folder present, nothing in the fixture)."""
    root = tmp_path / "brain"
    mem = root / "database" / "memory"
    mem.mkdir(parents=True)
    alpha, beta = tmp_path / "alpha", tmp_path / "beta"
    alpha.mkdir()
    beta.mkdir()
    projects = {"alpha": (alpha, "ALPH"), "beta": (beta, "BETA"), "gamma": (tmp_path / "nowhere" / "gamma", "GAMM")}
    yaml_path = _yaml(root, projects)
    _point_resolver(monkeypatch, root, yaml_path)
    return {"root": root, "mem": mem, "old": mem / "memory.db", "alpha": alpha, "beta": beta,
            "gamma": tmp_path / "nowhere" / "gamma", "tmp": tmp_path, "projects": projects}


def _vector(seed: float) -> bytes:
    return struct.pack("384f", *[seed + i / 1000 for i in range(384)])


def _build_combined(world, monkeypatch, extra=None):
    """The fixture combined file at the live old path: several scopes (simplex_mind, you, alpha, the unregistered
    omega), a retired row, supersede chains within and across scopes, old ids, embeddings, access-log rows (one
    with no memory), daily logs and a tree with links and keywords, one link crossing scopes. Built on a temp
    file (any other path is combined) and copied in with the backup API. Returns the ids by name."""
    build = world["tmp"] / "fixture-build.db"
    ids = {}
    with monkeypatch.context() as m:
        m.setattr(memory_db, "DB_PATH", build)
        m.setattr(memory_db, "_schema_ready", set())

        def add(name, content, scope, importance=6, entry_type="fact"):
            r = memory_db.add_entry(content, entry_type=entry_type, importance=importance, scope=scope)
            assert r["success"], r
            ids[name] = r["entry"]["id"]

        add("s1", "the brain digest stays byte stable for the whole session", "simplex_mind", 8, "decision")
        add("s2", "the weekly sweep once proposed stale events for retirement", "simplex_mind")
        add("s3", "checklists live under testing in one folder per day", "simplex_mind")
        add("a1", "alpha keeps its welding jigs in bay two of the fab shop", "alpha", 8)
        add("a2", "alpha paints its welding jigs blue on fridays", "alpha")
        add("u1", "the user wants plain answers written as an outline", "you", 8, "preference")
        add("o1", "omega is a scope that no projects.yaml registers here", "omega")
        for name, scope in (extra or {}).items():
            add(name, f"{name} is a memory of the scope {scope} kept for the split", scope)
        assert memory_db.retire_entry(ids["s2"], "no longer done")["success"]
        r = memory_db.supersede_entry(ids["s3"], content="alpha keeps its day folder checklists in its own repo",
                                      scope="alpha")
        assert r["success"], r
        ids["a3"] = r["entry"]["id"]
        r = memory_db.supersede_entry(ids["a2"], content="alpha paints its welding jigs green on fridays")
        assert r["success"], r
        ids["a4"] = r["entry"]["id"]
        assert memory_db.store_embedding(ids["a1"], _vector(0.1), MODEL)["success"]
        assert memory_db.store_embedding(ids["u1"], _vector(0.2), MODEL)["success"]
        memory_db.get_entry(ids["a1"])
        memory_db.search_entries("welding", project_scope="*")
        memory_db.search_entries("nothing-matches-this-query", project_scope="*")
        memory_db.add_daily_log("2026-10-30", "a quiet day", "raw log")
        conn = memory_db.get_connection("simplex_mind")
        for n, name in enumerate(("s1", "s2", "s3", "a1", "a2", "u1", "o1"), start=101):
            conn.execute("UPDATE memory_entries SET old_id = ? WHERE id = ?", (n, ids[name]))
        node = {}
        for path, parent, active in (("simplex_mind", None, 1), ("simplex_mind/digest", "simplex_mind", 1),
                                     ("simplex_mind/old", "simplex_mind", 0), ("alpha", None, 1),
                                     ("alpha/welding", "alpha", 1), ("you", None, 1), ("you/unsorted", "you", 1)):
            cur = conn.execute("INSERT INTO memory_nodes (path, scope, parent_path, name, is_active, embedding) "
                               "VALUES (?, ?, ?, ?, ?, ?)", (path, path.split("/")[0], parent, path.split("/")[-1],
                                                             active, _vector(0.3)))
            node[path] = cur.lastrowid
        for entry, path in (("s1", "simplex_mind/digest"), ("a1", "alpha/welding"), ("a4", "alpha/welding"),
                            ("u1", "you/unsorted"), ("a1", "simplex_mind/old")):        # the last one crosses scopes
            conn.execute("INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')",
                         (ids[entry], node[path]))
        for path, term in (("alpha/welding", "welding"), ("alpha/welding", "jigs"), ("you/unsorted", "outline"),
                           ("simplex_mind/digest", "digest")):
            conn.execute("INSERT INTO node_keywords (node_id, term, source) VALUES (?, ?, 'manual')", (node[path], term))
        conn.commit()
        conn.close()
    _install_old(build, world["old"])
    return ids


def _install_old(source, old):
    src = sqlite3.connect(source)
    dst = sqlite3.connect(old)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _rows(path, sql, params=()):
    con = sqlite3.connect(path)
    try:
        return [tuple(r) for r in con.execute(sql, params)]
    finally:
        con.close()


def _targets(world):
    return {"simplex_mind": world["root"] / "database" / "memory.db", "you": world["mem"] / "you.db",
            "alpha": world["alpha"] / "database" / "memory.db", "omega": world["mem"] / "scopes" / "omega.db"}


@pytest.fixture
def live(world, monkeypatch):
    """memory_db and backup_db on the temp brain as on a machine before the split: the old file is the live one."""
    assert memory_split.memory_db is memory_db                               # the one module object the test patches
    monkeypatch.setattr(memory_db, "MEMORY_DIR", world["mem"])
    monkeypatch.setattr(memory_db, "DB_PATH", world["old"])
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    monkeypatch.setattr(backup_db, "REPO_ROOT", world["root"])
    return world


def _split(capsys, *args):
    rc = memory_split.main(list(args))
    return rc, capsys.readouterr().out


# --- the dry run --------------------------------------------------------------

def test_the_dry_run_checks_every_store_on_a_copy_and_writes_nothing_at_a_live_path(live, monkeypatch, capsys):
    ids = _build_combined(live, monkeypatch)
    before = _digest(live["old"])
    rc, out = _split(capsys)
    assert rc == 0, out
    assert "OK dry run: every check passed" in out
    assert _digest(live["old"]) == before                                     # the old file is not written
    for target in _targets(live).values():
        assert not target.exists()
    assert not (live["alpha"] / "database").exists() and not live["gamma"].exists()
    assert not (live["mem"] / "archive").exists()
    assert memory_db._holds_memories(live["old"])                            # still the combined layout
    lines = {ln.split()[0]: ln.split() for ln in out.splitlines()[1:]
             if ln.startswith("  ") and ("/" in ln or os.sep in ln)}           # native paths on Windows
    assert lines["simplex_mind"][1:] == [str(_targets(live)["simplex_mind"]), "1", "2", "1", "3", "0", "ok"]
    assert lines["alpha"][1:] == [str(_targets(live)["alpha"]), "3", "1", "2", "2", "0", "ok"]
    assert lines["you"][1:] == [str(_targets(live)["you"]), "1", "0", "1", "2", "0", "ok"]
    assert lines["omega"][1:] == [str(_targets(live)["omega"]), "1", "0", "0", "0", "0", "ok"]
    assert "gamma" not in lines and "beta" not in lines
    assert "dropped: 1 tree link(s)" in out and "0 memory(ies) left with no link" in out   # a1 keeps alpha/welding
    backups = list((live["root"] / "database" / "backups").iterdir())
    assert len(backups) == 1 and (backups[0] / "memory.db").is_file() and f"backup: {backups[0]}" in out
    work = next((live["mem"] / "split-work").iterdir())
    assert f"work folder kept: {work}" in out
    stores = work / "stores"
    assert sorted(p.name for p in stores.glob("*.db")) == ["alpha.db", "omega.db", "simplex_mind.db", "you.db"]
    # every column carried: the embedding, the old id, the cross-store supersede pointer
    assert _rows(stores / "alpha.db", "SELECT embedding, old_id FROM memory_entries WHERE id = ?", (ids["a1"],)) == [
        (_vector(0.1), 104)]
    assert _rows(stores / "simplex_mind.db", "SELECT superseded_by, is_active FROM memory_entries WHERE id = ?",
                 (ids["s3"],)) == [(ids["a3"], 0)]
    # links remapped to the store's own node ids; the access log row with no memory and the daily log in simplex_mind
    assert _rows(stores / "alpha.db", "SELECT l.entry_id, n.path FROM memory_node_links l JOIN memory_nodes n "
                                      "ON n.id = l.node_id ORDER BY l.entry_id") == [
        (ids["a1"], "alpha/welding"), (ids["a4"], "alpha/welding")]
    assert _rows(stores / "alpha.db", "SELECT COUNT(*) FROM node_keywords k JOIN memory_nodes n ON n.id = k.node_id "
                                      "WHERE n.path = 'alpha/welding'") == [(2,)]
    assert _rows(stores / "simplex_mind.db", "SELECT COUNT(*) FROM memory_access_log WHERE memory_id IS NULL") == [(1,)]
    assert _rows(stores / "simplex_mind.db", "SELECT date FROM daily_logs") == [("2026-10-30",)]
    assert _rows(stores / "alpha.db", "SELECT prefix, next_num FROM memory_counter") == [("ALPH", 5)]
    assert _rows(stores / "simplex_mind.db", "SELECT prefix, next_num FROM memory_counter") == [("SIMP", 4)]


def test_the_dry_run_json_gives_the_table_and_the_outcome(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    rc, out = _split(capsys, "--json")
    assert rc == 0
    result = json.loads(out)
    assert result["outcome"] == "dry_run" and result["apply"] is False
    assert [r["scope"] for r in result["table"]] == ["you", "simplex_mind", "alpha", "omega"]
    assert all(r["result"] == "ok" for r in result["table"]) and result["dropped_links"] == 1


def test_a_memory_whose_only_link_crossed_scopes_is_filed_under_its_own_unsorted_node(live, monkeypatch, capsys):
    """Ruling memory #685: the cross-scope link is dropped, as migration 8 drops it, and the memory it leaves with
    no link is linked under '<scope>/unsorted' (source backfill, the node added), its keywords rebuilt; the
    counts check still passes and the table counts the re-filed memory."""
    ids = _build_combined(live, monkeypatch)
    con = sqlite3.connect(live["old"])
    con.execute("DELETE FROM memory_node_links WHERE entry_id = ?", (ids["a4"],))
    con.execute("INSERT INTO memory_node_links (entry_id, node_id, source) SELECT ?, id, 'manual' FROM memory_nodes "
                "WHERE path = 'simplex_mind/digest'", (ids["a4"],))
    con.commit()
    con.close()
    rc, out = _split(capsys, "--json")
    assert rc == 0, out
    result = json.loads(out)
    alpha = next(r for r in result["table"] if r["scope"] == "alpha")
    assert (alpha["active"], alpha["links"], alpha["nodes"], alpha["refiled"], alpha["result"]) == (3, 2, 3, 1, "ok")
    assert result["dropped_links"] == 2 and result["refiled"] == 1           # a1's drop leaves alpha/welding
    store = Path(result["work"]) / "stores" / "alpha.db"
    assert _rows(store, "SELECT n.path, l.source FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
                        "WHERE l.entry_id = ?", (ids["a4"],)) == [("alpha/unsorted", "backfill")]
    assert ("green",) in _rows(store, "SELECT k.term FROM node_keywords k JOIN memory_nodes n ON n.id = k.node_id "
                                      "WHERE n.path = 'alpha/unsorted' AND k.source = 'member'")
    simplex = Path(result["work"]) / "stores" / "simplex_mind.db"
    assert _rows(simplex, "SELECT COUNT(*) FROM memory_node_links") == [(1,)]   # s1 only: nothing crosses


def test_a_check_failure_stops_the_run_with_its_named_reason(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    real = memory_split.split_copy

    def lose_a_row(copy, stores_dir):
        done = real(copy, stores_dir)
        con = sqlite3.connect(stores_dir / "omega.db")
        con.execute("DELETE FROM memory_entries")
        con.commit()
        con.close()
        return done
    monkeypatch.setattr(memory_split, "split_copy", lose_a_row)
    rc, out = _split(capsys, "--apply")
    assert rc == 1
    assert ("ERROR stopped at check counts: scope 'omega' has 1 active and 0 inactive in the copy, 0 and 0 in its "
            "store") in out
    assert not _targets(live)["simplex_mind"].exists() and live["old"].is_file()


# --- step 1: the refusals -------------------------------------------------------

def _nothing_started(world):
    assert not (world["root"] / "database" / "backups").exists()
    assert not (world["mem"] / "split-work").exists()


def test_refused_when_the_layout_is_already_split(live, capsys):
    rc, out = _split(capsys, "--apply")
    assert rc == 1 and "ERROR refused: memory is already split" in out
    assert not live["old"].exists()                                           # never created by the check
    sqlite3.connect(live["old"]).close()                                      # a stray empty file is no memories
    rc, out = _split(capsys)
    assert rc == 1 and "memory is already split" in out
    _nothing_started(live)


def test_refused_when_a_target_store_already_holds_memories(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    store = _targets(live)["alpha"]
    store.parent.mkdir()
    con = sqlite3.connect(store)
    memory_db.run_migrations(con, memory_db.MIGRATIONS)
    con.execute("INSERT INTO memory_entries (id, content, content_hash, type, scope) "
                "VALUES ('ALPH-M-T9-900', 'x', 'h', 'fact', 'alpha')")
    con.commit()
    con.close()
    rc, out = _split(capsys)
    assert rc == 1 and f"ERROR refused: the store of scope 'alpha' already exists with memory rows: {store}" in out
    _nothing_started(live)


def test_an_empty_target_store_is_not_a_refusal(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    store = _targets(live)["simplex_mind"]
    con = sqlite3.connect(store)                                              # as init.py makes it
    memory_db.run_migrations(con, memory_db.MIGRATIONS)
    con.close()
    rc, out = _split(capsys)
    assert rc == 0, out


def test_refused_when_a_registered_project_with_memories_has_no_folder(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch, extra={"g1": "gamma"})
    rc, out = _split(capsys, "--apply")
    assert rc == 1
    assert (f"ERROR refused: project 'gamma' has 1 memories and 0 tree nodes, but its folder {live['gamma']} "
            f"(projects.yaml) does not exist") in out
    assert "Fix its path in projects.yaml or restore the folder, then run it again" in out
    assert not live["gamma"].exists()
    _nothing_started(live)


def test_refused_when_a_scope_cannot_name_a_store_file(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    con = sqlite3.connect(live["old"])
    con.execute("UPDATE memory_entries SET scope = 'om/ega' WHERE scope = 'omega'")
    con.commit()
    con.close()
    rc, out = _split(capsys)
    assert rc == 1 and "ERROR refused: scope 'om/ega' (1 memories) cannot name a store file" in out
    _nothing_started(live)


def test_refused_when_the_old_file_fails_its_integrity_check(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    con = sqlite3.connect(live["old"])
    con.execute("PRAGMA journal_mode=DELETE")
    root = con.execute("SELECT rootpage FROM sqlite_master WHERE name = 'idx_memory_scope'").fetchone()[0]
    size = con.execute("PRAGMA page_size").fetchone()[0]
    con.close()
    data = bytearray(live["old"].read_bytes())
    data[(root - 1) * size + 200:root * size] = b"\x00" * (size - 200)        # an index page's cells gone
    live["old"].write_bytes(bytes(data))
    rc, out = _split(capsys)
    assert rc == 1 and "fails PRAGMA integrity_check" in out
    _nothing_started(live)


# --- steps 6 to 8 --------------------------------------------------------------

def _git_init(folder, ignore=None):
    subprocess.run(["git", "init", "-q", str(folder)], check=True, capture_output=True)
    if ignore is not None:
        (folder / ".gitignore").write_text(ignore, encoding="utf-8")


def test_the_repos_that_would_show_a_new_store_are_listed_and_left_untouched(live, monkeypatch, capsys):
    _git_init(live["alpha"])
    _git_init(live["beta"], ignore="database/\n")
    _build_combined(live, monkeypatch, extra={"b1": "beta"})
    rc, out = _split(capsys)
    assert rc == 0, out
    assert f"  {live['alpha'].resolve()}: {_targets(live)['alpha']}" in out
    assert str(live["beta"] / "database" / "memory.db") not in out.split("repositories that would show")[1]
    assert not (live["alpha"] / ".gitignore").exists()
    assert (live["beta"] / ".gitignore").read_text(encoding="utf-8") == "database/\n"
    assert subprocess.run(["git", "status", "--porcelain"], cwd=live["alpha"], capture_output=True,
                          text=True).stdout == ""


def test_apply_stops_when_memory_changed_during_the_split(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    real = memory_split.repos_showing

    def a_hook_writes(paths):
        con = sqlite3.connect(live["old"])                                    # a recall touch while the split runs
        con.execute("INSERT INTO memory_access_log (memory_id, access_type) VALUES (NULL, 'search')")
        con.commit()
        con.close()
        return real(paths)
    monkeypatch.setattr(memory_split, "repos_showing", a_hook_writes)
    rc, out = _split(capsys, "--apply")
    assert rc == 1 and "ERROR stopped at memory changed during the split, run it again" in out
    for target in _targets(live).values():
        assert not target.exists()
    assert memory_db._holds_memories(live["old"]) and not (live["mem"] / "archive").exists()


def test_a_change_after_the_stores_are_placed_moves_them_back(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    real = memory_split.place
    placed = []

    def place_then_write(source, target):
        real(source, target)
        placed.append(target)
        if len(placed) == 4:
            con = sqlite3.connect(live["old"])
            con.execute("UPDATE memory_entries SET importance = 9, updated_at = '2099-01-01 00:00:00' "
                        "WHERE scope = 'omega'")
            con.commit()
            con.close()
    monkeypatch.setattr(memory_split, "place", place_then_write)
    rc, out = _split(capsys, "--apply")
    assert rc == 1 and "memory changed during the split, run it again" in out
    assert all(not t.exists() for t in placed)
    assert memory_db._holds_memories(live["old"]) and not (live["mem"] / "archive").exists()


def test_a_failure_during_install_moves_the_placed_stores_into_the_work_folder(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    before = _digest(live["old"])
    real = memory_split.place
    calls = []

    def fail_second(source, target):
        calls.append(target)
        if len(calls) == 2:
            raise OSError("disk full")
        real(source, target)
    monkeypatch.setattr(memory_split, "place", fail_second)
    rc, out = _split(capsys, "--apply")
    assert rc == 1
    assert "ERROR stopped at install: OSError: disk full; the old file is untouched and the layout stays combined" in out
    first = calls[0]
    assert first == _targets(live)["you"] and not first.exists()
    work = next((live["mem"] / "split-work").iterdir())
    moved = work / "rolled-back" / "you.db"
    assert f"moved back: {first} -> {moved}" in out
    assert _rows(moved, "SELECT COUNT(*) FROM memory_entries") == [(1,)]     # moved, not deleted
    assert _digest(live["old"]) == before and memory_db._holds_memories(live["old"])
    assert memory_db.layout() == memory_db.COMBINED
    assert not (live["mem"] / "archive").exists()


def test_an_old_file_that_cannot_be_renamed_leaves_nothing_in_the_archive_and_moves_every_store_back(
        live, monkeypatch, capsys):
    """F41: on Windows a file another process holds open can be neither renamed nor deleted. The rename of the
    old file fails for real here (os.rename / os.replace, and os.unlink as Windows refuses it): nothing may be
    left in archive/ (shutil.move would copy the file there first), all four placed stores go to the work
    folder, and the layout stays combined."""
    _build_combined(live, monkeypatch)
    before = _digest(live["old"])
    old = live["old"].resolve()
    real = {name: getattr(os, name) for name in ("rename", "replace", "unlink")}

    def held_open(name):
        def call(src, *args, **kwargs):
            if Path(src).resolve() == old:
                raise PermissionError(13, "[WinError 32] being used by another process", str(src))
            return real[name](src, *args, **kwargs)
        return call
    for name in real:
        monkeypatch.setattr(os, name, held_open(name))
    rc, out = _split(capsys, "--apply")
    for name in real:
        monkeypatch.setattr(os, name, real[name])
    assert rc == 1 and "ERROR stopped at install: PermissionError:" in out
    assert [p.name for p in (live["mem"] / "archive").iterdir()] == []        # no stale copy for doctor to report
    assert doctor.check_memory_split_leftovers(live["root"]) == []            # the work folder is new: nothing
    assert out.count("moved back: ") == 4
    assert all(not t.exists() for t in _targets(live).values())
    work = next((live["mem"] / "split-work").iterdir())
    assert sorted(p.name for p in (work / "rolled-back").glob("*.db")) == ["alpha.db", "omega.db", "simplex_mind.db",
                                                                          "you.db"]
    assert _digest(live["old"]) == before and memory_db.layout() == memory_db.COMBINED


def test_refused_when_two_scopes_would_mint_the_same_prefix(live, monkeypatch, capsys):
    """F42: 'foo-bar' and 'foobar' are both FOOBAR; split into two stores, each counter would mint the same ids."""
    _build_combined(live, monkeypatch, extra={"f1": "foo-bar", "f2": "foobar"})
    rc, out = _split(capsys)
    assert rc == 1
    assert ("ERROR refused: scopes 'foo-bar', 'foobar' would each mint memory ids with the prefix FOOBAR in their "
            "own store") in out
    assert "register one of them in projects.yaml with its own ticket_prefix (simplex project add" in out   # F47
    assert "move one scope's memories" not in out
    _nothing_started(live)


def test_refused_when_two_scopes_would_share_one_store_file(live, monkeypatch, capsys):
    """F44: two registered projects at one path would install their stores onto one file."""
    projects = dict(live["projects"], alpha2=(live["alpha"], "ALPT"))
    _point_resolver(monkeypatch, live["root"], _yaml(live["root"], projects))
    _build_combined(live, monkeypatch, extra={"x1": "alpha2"})
    rc, out = _split(capsys)
    assert rc == 1
    assert (f"ERROR refused: scopes 'alpha', 'alpha2' would share one store file "
            f"({_targets(live)['alpha'].resolve()})") in out
    _nothing_started(live)


def test_the_cli_routes_memory_split_to_its_module():
    from simplex_cli import cli
    assert cli.COMMANDS[("memory", "split")] == ("memory.memory_split", [])


# --- the whole conversion, as the user runs it -------------------------------

def _runner(world, tmp_path):
    """A copy of src/ in the temp brain and a function running one of its tools there, as the user does."""
    brain = world["root"]
    shutil.copytree(REPO / "src", brain / "src", ignore=shutil.ignore_patterns("__pycache__"))
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDE_CODE_SESSION_ID", "SIMPLEX_PROJECT", "CLAUDE_ENV_FILE", "CLAUDE_PROJECT_DIR")}
    env.update(HF_HUB_OFFLINE="1", HOME=str(tmp_path / "home"))
    skills = brain / "src" / "utils" / "agent_skills"

    def run(*args, stdin=None):
        res = subprocess.run([sys.executable, str(skills / args[0]), *args[1:]], cwd=str(brain), env=env,
                             input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=300)
        assert res.returncode == 0, res.stdout + res.stderr
        return res.stdout
    return run, env, skills

def test_apply_installs_archives_and_the_split_layout_serves_recall_digest_and_writes(world, monkeypatch, tmp_path):
    """A copy of src/ in the temp brain: the dry run, then --apply in a subprocess, as `simplex memory split`
    runs; the layout is split afterwards, every count equal, every old id resolving; then a memory write, one
    session-start digest and one recall hook run on the split live paths."""
    ids = _build_combined(world, monkeypatch)
    brain = world["root"]
    run, env, skills = _runner(world, tmp_path)

    counts = {s: _rows(world["old"], "SELECT is_active, COUNT(*) FROM memory_entries WHERE scope = ? "
                                     "GROUP BY is_active ORDER BY is_active", (s,))
              for s in ("simplex_mind", "you", "alpha", "omega")}
    dry = run("memory/memory_split.py")
    assert "OK dry run" in dry and not _targets(world)["alpha"].exists()
    out = run("memory/memory_split.py", "--apply")
    assert "OK split: 4 store(s) installed" in out
    assert "after: live layout split, 9 memories in 4 scope(s), counts equal to the archive" in out
    assert not world["old"].exists() and not Path(f"{world['old']}-wal").exists()
    archived = list((world["mem"] / "archive").glob("*-memory.db"))
    assert len(archived) == 1 and _rows(archived[0], "SELECT COUNT(*) FROM memory_entries") == [(9,)]
    assert len(list((world["mem"] / "split-work").iterdir())) == 2              # both work folders kept
    for scope, target in _targets(world).items():
        assert _rows(target, "SELECT is_active, COUNT(*) FROM memory_entries GROUP BY is_active "
                             "ORDER BY is_active") == counts[scope], scope
    assert not world["gamma"].exists()

    # in this process, on the temp brain's live paths: split, every old id and pointer resolving
    monkeypatch.setattr(memory_db, "MEMORY_DIR", world["mem"])
    monkeypatch.setattr(memory_db, "DB_PATH", world["old"])
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    assert memory_db.layout() == memory_db.SPLIT
    for n, name in enumerate(("s1", "s2", "s3", "a1", "a2", "u1", "o1"), start=101):
        assert memory_db.resolve_id(n) == ids[name] and memory_db.resolve_id(f"#{n}") == ids[name]
    assert [e["id"] for e in memory_db.entry_chain(ids["s3"])["successors"]] == [ids["a3"]]
    assert memory_db.locate_entry(ids["a3"])["store"] == _targets(world)["alpha"]

    # the doctor sees one store per scope and the archive as INFO
    res = subprocess.run([sys.executable, str(skills / "doctor.py"), "--json"], cwd=str(brain), env=env,
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    results = {r["name"]: r for r in json.loads(res.stdout)["results"]}
    assert results["memory"]["level"] == "ok" and results["memory"]["detail"].startswith("9 entries in 4 store(s)")
    assert results["memory archive"]["level"] == "info"

    # a write, a digest and a recall on the split live paths
    run("memory/memory_write.py", "--db-only", "--type", "fact", "--importance", "8", "--scope", "simplex_mind",
        "--path", "simplex_mind/digest",   # the tree is built: the writer names the group (SIMP-L3-090)
        "--content", "the split brain keeps its welding jig notes beside the digest after the conversion")
    assert _rows(_targets(world)["simplex_mind"], "SELECT id FROM memory_entries WHERE content LIKE "
                                                  "'the split brain%'") == [("SIMP-M-T9-004",)]
    digest = run("memory/session_digest.py", stdin=json.dumps({"session_id": "after-split-1"}))
    assert "the brain digest stays byte stable" in digest
    out = run("memory/memory_recall.py", stdin=json.dumps(
        {"session_id": "after-split-1",
         "prompt": "where does the split brain keep its welding jig notes after the conversion"}))
    assert "SIMP-M-T9-004" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert not world["old"].exists()                                            # nothing made the old file again


def _v6_old_file(path):
    """The live file as it is on a machine today (F43): user_version 6, integer ids, the 'global' scope with
    kind:brain, kind:you and untagged rows, a supersede within 'global' and one from alpha into 'global', a
    built 'global' tree with a kind:you memory under it, access-log rows (one with no memory)."""
    from _common import run_migrations
    conn = sqlite3.connect(path)
    assert run_migrations(conn, memory_db.MIGRATIONS[:6]) == 6
    for old, scope, tags, content, active, sup in (
            (1, "global", ["kind:brain"], "the brain keeps one ticket database per project", 1, None),
            (2, "global", ["kind:you"], "the user wants short answers written as outlines", 1, None),
            (3, "alpha", ["project:alpha"], "alpha welds its frames in bay two", 1, None),
            (4, "global", None, "an untagged global fact that was replaced", 0, 5),
            (5, "global", ["kind:brain"], "the replacement of the untagged global fact", 1, None),
            (6, "alpha", ["project:alpha"], "alpha fact replaced by a brain fact", 0, 1)):
        conn.execute("INSERT INTO memory_entries (id, type, content, content_hash, importance, tags, scope, "
                     "is_active, superseded_by) VALUES (?, 'fact', ?, ?, 7, ?, ?, ?, ?)",
                     (old, content, f"h{old}", json.dumps(tags) if tags else None, scope, active, sup))
    node = {}
    for path, parent in (("global", None), ("global/tools", "global"), ("alpha", None), ("alpha/fab", "alpha")):
        node[path] = conn.execute("INSERT INTO memory_nodes (path, scope, parent_path, name) VALUES (?, ?, ?, ?)",
                                  (path, path.split("/")[0], parent, path.split("/")[-1])).lastrowid
    for old, path in ((1, "global/tools"), (2, "global/tools"), (3, "alpha/fab")):
        conn.execute("INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')",
                     (old, node[path]))
    for old, kind in ((1, "read"), (3, "update"), (None, "search")):
        conn.execute("INSERT INTO memory_access_log (memory_id, access_type) VALUES (?, ?)", (old, kind))
    conn.commit()
    conn.close()


def test_a_v6_live_file_with_global_rows_splits_with_every_check_passing(world, monkeypatch, tmp_path):
    """F43: the dry run and --apply on a v6 old file (integer ids, 'global' rows): the copy is migrated, the
    live file never is (the archive is still v6), every check passes, and afterwards every old id resolves in
    the store its scope went to: kind:you to you, the rest of 'global' to simplex_mind."""
    _v6_old_file(world["old"])
    before = _digest(world["old"])
    run, _, _ = _runner(world, tmp_path)
    dry = run("memory/memory_split.py")
    assert "OK dry run" in dry and _digest(world["old"]) == before
    out = run("memory/memory_split.py", "--apply")
    assert "OK split: 3 store(s) installed" in out
    assert "after: live layout split, 6 memories in 3 scope(s), counts equal to the archive" in out
    archived = next((world["mem"] / "archive").glob("*-memory.db"))
    assert _rows(archived, "PRAGMA user_version") == [(6,)]                     # the live file was never migrated
    monkeypatch.setattr(memory_db, "MEMORY_DIR", world["mem"])
    monkeypatch.setattr(memory_db, "DB_PATH", world["old"])
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    assert memory_db.layout() == memory_db.SPLIT
    where = {n: memory_db.locate_entry(n) for n in range(1, 7)}
    assert {n: (w["scope"], w["store"]) for n, w in where.items()} == {
        1: ("simplex_mind", _targets(world)["simplex_mind"]), 2: ("you", _targets(world)["you"]),
        3: ("alpha", _targets(world)["alpha"]), 4: ("simplex_mind", _targets(world)["simplex_mind"]),
        5: ("simplex_mind", _targets(world)["simplex_mind"]), 6: ("alpha", _targets(world)["alpha"])}
    assert memory_db.resolve_id("#2") == where[2]["id"] and where[2]["id"].startswith("USER-M-T9-")
    assert memory_db.get_entry(where[6]["id"])["entry"]["superseded_by"] == where[1]["id"]   # across stores
    assert _rows(_targets(world)["you"], "SELECT n.path FROM memory_node_links l JOIN memory_nodes n "
                                         "ON n.id = l.node_id") == [("you/unsorted",)]
    assert _rows(_targets(world)["simplex_mind"], "SELECT COUNT(*) FROM memory_access_log") == [(2,)]


# --- doctor -------------------------------------------------------------------

def test_doctor_reports_an_old_work_folder_and_an_archive_as_info(fake_repo):
    root = fake_repo()
    mem = root / "database" / "memory"
    assert doctor.check_memory_split_leftovers(root) == []
    old = mem / "split-work" / "20261001-120000Z"
    (old / "stores").mkdir(parents=True)
    (old / "combined.db").write_bytes(b"x" * 2048)
    new = mem / "split-work" / "29990101-000000Z"
    new.mkdir()
    (mem / "archive").mkdir()
    (mem / "archive" / "20261001-120500Z-memory.db").write_bytes(b"y" * 10)
    results = doctor.check_memory_split_leftovers(root)
    assert [(r["name"], r["level"]) for r in results] == [("memory split work", doctor.INFO),
                                                          ("memory archive", doctor.INFO)]
    assert results[0]["detail"].startswith(f"{old} (2.0 KiB)")
    assert results[1]["detail"] == (f"{mem / 'archive' / '20261001-120500Z-memory.db'} (10 bytes): archived combined "
                                    f"memory file, kept by design")
    assert doctor.LABELS[doctor.INFO] == "[INFO]"


# --- a commit_db project's tracked store already pulled (review finding 1, ruling memory #704) ---------------

D1_ALPHA = ("D1 records that alpha welds its frames in bay three", "D1 records that alpha paints its frames red",
            "D1 records that alpha keeps its spare jigs in the loft")


def _commit_db(world, monkeypatch):
    """alpha a commit_db project in the temp brain's projects.yaml."""
    path = world["root"] / "projects.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace(
        "    ticket_prefix: ALPH\n", "    ticket_prefix: ALPH\n    commit_db: true\n"), encoding="utf-8")
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    assert project_resolver.commits_db("alpha")


def _d1_alpha_store(world, monkeypatch):
    """The other computer's (D1) alpha store as a pull brings it: three alpha memories minted on D1, one with
    the old number 104 that the laptop's a1 also has, a node alpha/welding (the laptop has one too) with a link,
    a node only D1 has and an access-log row. Committed in alpha's own git repository."""
    build = world["tmp"] / "d1-alpha-build.db"
    with monkeypatch.context() as m:
        m.setattr(memory_db, "DB_PATH", build)
        m.setattr(memory_db, "_schema_ready", set())
        m.setattr(project_resolver, "_machine_cache", "D1")
        ids = [memory_db.add_entry(text, scope="alpha", importance=7)["entry"]["id"] for text in D1_ALPHA]
        memory_db.get_entry(ids[0])
        conn = memory_db.get_connection("alpha")
        conn.execute("UPDATE memory_entries SET old_id = 104 WHERE id = ?", (ids[0],))
        node = {}
        for path, parent in (("alpha", None), ("alpha/welding", "alpha"), ("alpha/loft", "alpha")):
            node[path] = conn.execute("INSERT INTO memory_nodes (path, scope, parent_path, name) VALUES (?, 'alpha', "
                                      "?, ?)", (path, parent, path.split("/")[-1])).lastrowid
        conn.execute("INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')",
                     (ids[0], node["alpha/welding"]))
        conn.execute("INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')",
                     (ids[2], node["alpha/loft"]))
        conn.commit()
        conn.close()
    assert ids == ["ALPH-M-D1-001", "ALPH-M-D1-002", "ALPH-M-D1-003"]
    store = _targets(world)["alpha"]
    store.parent.mkdir(parents=True, exist_ok=True)
    _install_old(build, store)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.fsmonitor=false"]
    subprocess.run(git + ["init", "-q", str(world["alpha"])], check=True, capture_output=True)
    subprocess.run(git + ["add", "database/memory.db"], cwd=world["alpha"], check=True, capture_output=True)
    subprocess.run(git + ["commit", "-q", "--no-verify", "-m", "pulled from D1"], cwd=world["alpha"], check=True,
                   capture_output=True)
    return ids


def _ids(path):
    return {r[0] for r in _rows(path, "SELECT id FROM memory_entries")}


def test_a_target_holding_rows_that_is_not_a_commit_db_store_is_still_refused(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    _d1_alpha_store(live, monkeypatch)                       # rows, a git repo, but alpha is not commit_db
    rc, out = _split(capsys)
    assert rc == 1 and "ERROR refused: the store of scope 'alpha' already exists with memory rows" in out


def test_the_dry_run_merges_a_pulled_commit_db_store_on_a_copy(live, monkeypatch, capsys):
    ids = _build_combined(live, monkeypatch)
    _commit_db(live, monkeypatch)
    d1 = _d1_alpha_store(live, monkeypatch)
    store = _targets(live)["alpha"]
    before = _digest(store)
    rc, out = _split(capsys, "--json")
    assert rc == 0, out
    result = json.loads(out)
    assert result["outcome"] == "dry_run"
    alpha = next(r for r in result["table"] if r["scope"] == "alpha")
    assert (alpha["active"], alpha["inactive"], alpha["result"]) == (6, 1, "merged")
    assert [r["result"] for r in result["table"] if r["scope"] != "alpha"] == ["ok", "ok", "ok"]
    [merged] = result["merged"]
    assert merged["scope"] == "alpha" and merged["old_ids_cleared"] == 1
    assert _digest(store) == before                          # nothing at a live path
    got = Path(merged["merged"])
    assert _ids(got) == set(d1) | {ids[n] for n in ("a1", "a2", "a3", "a4")}
    assert _rows(got, "SELECT id FROM memory_entries WHERE old_id = 104") == [("ALPH-M-D1-001",)]   # sorts first
    assert _rows(got, "SELECT old_id FROM memory_entries WHERE id = ?", (ids["a1"],)) == [(None,)]
    assert {r[0] for r in _rows(got, "SELECT path FROM memory_nodes")} == {"alpha", "alpha/welding", "alpha/loft"}
    assert _rows(got, "SELECT COUNT(*) FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
                      "WHERE n.path = 'alpha/welding'") == [(3,)]    # D1's link and the laptop's two
    assert [r["commit_db"] for r in result["repos"] if r["path"] == str(store)] == [True]
    rc, out = _split(capsys)
    assert f"tracked by design (commit_db): {live['alpha'].resolve()}: {store}" in out
    assert "repositories that would show the new store file" not in out
    assert "1 old number(s) stay with the other computer's memory" in out


def test_a_failed_merge_check_stops_the_run_and_names_it(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    _commit_db(live, monkeypatch)
    _d1_alpha_store(live, monkeypatch)
    real = memory_split.merge_tracked

    def lose_one(scope, target, split_store, work):
        merge = real(scope, target, split_store, work)
        con = sqlite3.connect(merge["merged"])
        con.execute("DELETE FROM memory_entries WHERE id = 'ALPH-M-D1-002'")
        con.commit()
        con.close()
        return merge
    monkeypatch.setattr(memory_split, "merge_tracked", lose_one)
    rc, out = _split(capsys, "--apply")
    assert rc == 1 and "ERROR stopped at check merge ids: the merged store lacks ['ALPH-M-D1-002']" in out
    assert _ids(_targets(live)["alpha"]) == {"ALPH-M-D1-001", "ALPH-M-D1-002", "ALPH-M-D1-003"}
    assert live["old"].is_file() and not _targets(live)["you"].exists()


def test_a_failure_during_install_puts_the_tracked_store_back_as_it_was(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    _commit_db(live, monkeypatch)
    d1 = _d1_alpha_store(live, monkeypatch)
    store = _targets(live)["alpha"]
    real = memory_split.place
    calls = []

    def fail_after_alpha(source, target):
        calls.append(target)
        if target == _targets(live)["omega"]:
            raise OSError("disk full")
        real(source, target)
    monkeypatch.setattr(memory_split, "place", fail_after_alpha)
    rc, out = _split(capsys, "--apply")
    assert rc == 1 and "ERROR stopped at install: OSError: disk full" in out
    assert store in calls and _ids(store) == set(d1)                 # D1's rows only, as pulled
    work = next((live["mem"] / "split-work").iterdir())
    assert len(_ids(work / "rolled-back" / "alpha.db")) == 7         # the merged result kept, not deleted
    assert f"moved back: {work / 'tracked' / 'alpha.db'} -> {store}" in out
    assert memory_db._holds_memories(live["old"]) and not _targets(live)["you"].exists()


def test_a_tracked_store_that_changes_during_the_split_stops_the_install(live, monkeypatch, capsys):
    _build_combined(live, monkeypatch)
    _commit_db(live, monkeypatch)
    d1 = _d1_alpha_store(live, monkeypatch)
    store = _targets(live)["alpha"]
    real = memory_split.repos_showing

    def a_pull_lands(paths):
        con = sqlite3.connect(store)
        con.execute("UPDATE memory_entries SET importance = 9, updated_at = '2099-01-01 00:00:00' "
                    "WHERE id = 'ALPH-M-D1-003'")
        con.commit()
        con.close()
        return real(paths)
    monkeypatch.setattr(memory_split, "repos_showing", a_pull_lands)
    rc, out = _split(capsys, "--apply")
    assert rc == 1 and f"the store of 'alpha' ({store}) changed during the split" in out
    assert _ids(store) == set(d1) and memory_db._holds_memories(live["old"])


def test_the_second_computer_converts_after_pulling_and_a_merge_round_trip_with_d1_loses_none(
        world, monkeypatch, tmp_path):
    """Review finding 1: the laptop (T9) still has the combined file with its own alpha memories when D1's
    alpha store arrives through git. --apply merges instead of refusing; both computers' memories are in the
    store, and the next pull on D1 (D1 wrote one more meanwhile) and back on the laptop loses none."""
    ids = _build_combined(world, monkeypatch)
    _commit_db(world, monkeypatch)
    d1 = _d1_alpha_store(world, monkeypatch)
    store = _targets(world)["alpha"]
    pushed = tmp_path / "d1-pushed.db"                       # what D1 pushed: the base of D1's next merge
    shutil.copyfile(store, pushed)
    run, _, _ = _runner(world, tmp_path)
    out = run("memory/memory_split.py", "--apply")
    assert "OK split: 4 store(s) installed" in out and "and the 1 merged store(s)" in out
    laptop = {ids[n] for n in ("a1", "a2", "a3", "a4")}
    assert _ids(store) == set(d1) | laptop
    assert not world["old"].exists()

    # D1 wrote one more alpha memory since its push, then pulls the laptop's commit: git runs the driver
    d1_now = tmp_path / "d1-now.db"
    shutil.copyfile(pushed, d1_now)
    con = sqlite3.connect(d1_now)
    con.execute("INSERT INTO memory_entries (id, content, content_hash, type, scope) VALUES ('ALPH-M-D1-004', "
                "'D1 wrote this after its push', 'h-d1-4', 'fact', 'alpha')")
    con.commit()
    con.close()
    laptop_pushed = tmp_path / "laptop-pushed.db"
    shutil.copyfile(store, laptop_pushed)
    import project_db_git
    assert project_db_git.merge(pushed, d1_now, laptop_pushed, "database/memory.db") == 0
    every = set(d1) | laptop | {"ALPH-M-D1-004"}
    assert _ids(d1_now) == every
    # and the laptop pulls D1's merge
    assert project_db_git.merge(laptop_pushed, store, d1_now, "database/memory.db") == 0
    assert _ids(store) == every
    assert _rows(store, "SELECT COUNT(*) FROM memory_entries WHERE is_active = 1") == [(7,)]   # a2 superseded


def test_an_interruption_right_after_the_old_file_moves_finishes_the_split_instead_of_rolling_back(
        live, monkeypatch):
    """F45: once the old file is in archive/ the layout is split; moving the stores aside then would leave no
    memories where any read looks and print a false 'rolled back'. A Ctrl-C at that moment finishes the run."""
    _build_combined(live, monkeypatch)
    old = live["old"].resolve()
    real = os.replace

    def interrupted(src, dst, *args, **kwargs):
        real(src, dst, *args, **kwargs)
        if Path(src).resolve() == old:
            raise KeyboardInterrupt
    monkeypatch.setattr(os, "replace", interrupted)
    result = memory_split.run(apply=True, say=lambda line: None)
    monkeypatch.setattr(os, "replace", real)
    assert result["rolled_back"] == [] and len(result["installed"]) == 4
    assert result["outcome"] in ("installed", "installed_check_failed")     # this process cannot re-open fresh
    assert "interrupted after the old file moved (KeyboardInterrupt); the split is finished" in result["warnings"][-1]
    archived = Path(result["archive"])
    assert archived.is_file() and not live["old"].exists()
    assert all(t.is_file() for t in _targets(live).values())
    assert memory_db.layout() == memory_db.SPLIT or not memory_db._holds_memories(live["old"])
