"""The git merge driver for a project's tickets.db and memory.db (SIMP-D1-180 piece 5a).

Every database is built with ticket_db / memory_db against temp paths; the
two computers are told apart by the machine id (D1, L1). A merge runs the
driver's main() in-process, except the end-to-end test, where git calls it."""
import json
import random
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import project_db_git
import project_resolver
from memory import memory_db
from tickets import ticket_db

DRIVER = Path(project_db_git.__file__).resolve()


class Clock:
    """ticket_db's utc_now_db, one second later on every call."""

    def __init__(self):
        self.t = datetime(2026, 10, 31, 10, 0, 0)

    def __call__(self):
        self.t += timedelta(seconds=1)
        return self.t.strftime("%Y-%m-%d %H:%M:%S")


@pytest.fixture
def pc(fake_projects, monkeypatch):
    """use(machine, tickets=..., memory=...): the computer whose databases the
    next ticket_db / memory_db calls write."""
    monkeypatch.setattr(ticket_db, "utc_now_db", Clock())

    def use(machine, tickets=None, memory=None):
        monkeypatch.setattr(project_resolver, "_machine_cache", machine)
        if tickets is not None:
            monkeypatch.setattr(ticket_db, "get_ticket_db_path", lambda target=None: Path(tickets))
        if memory is not None:
            monkeypatch.setattr(memory_db, "DB_PATH", Path(memory))
            monkeypatch.setattr(memory_db, "_schema_ready", set())
    return use


def snap(src, dst):
    """A consistent copy (the sqlite backup API, whatever the WAL holds)."""
    s, d = sqlite3.connect(str(src)), sqlite3.connect(str(dst))
    try:
        s.backup(d)
    finally:
        d.close()
        s.close()


def sides(tmp_path, base):
    ours, theirs = tmp_path / "ours.db", tmp_path / "theirs.db"
    snap(base, ours)
    snap(base, theirs)
    return ours, theirs


def merge(base, ours, theirs, path="database/tickets.db"):
    return project_db_git.main(["merge", str(base), str(ours), str(theirs), path])


def rows(db, sql, params=()):
    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


def one(db, sql, params=()):
    return rows(db, sql, params)[0]


def ids(db, table="tickets"):
    return {r["id"] for r in rows(db, f"SELECT id FROM {table}")}


def mk(title, **kw):
    out = ticket_db.create_ticket("task", title, target="alpha", **kw)
    assert out["success"], out
    return out["id"]


def remember(content, **kw):
    out = memory_db.add_entry(content, scope="alpha", **kw)
    assert out["success"], out
    return out["entry"]["id"]


def notes_of(db, tid):
    return one(db, "SELECT notes FROM tickets WHERE id = ?", (tid,))["notes"]


# ── Tickets ─────────────────────────────────────────────────────────────────

def test_tickets_both_sides_add_and_edit(tmp_path, pc):
    base = tmp_path / "base.db"
    pc("D1", tickets=base)
    t1, t2, t3, t5 = mk("one"), mk("two"), mk("three"), mk("five")
    ticket_db.append_note(t3, "base note")
    ours, theirs = sides(tmp_path, base)

    pc("D1", tickets=ours)
    d4 = mk("ours new")
    assert ticket_db.update_ticket(t1, priority="high")["success"]
    assert ticket_db.update_ticket(t2, title="ours title")["success"]
    ticket_db.append_note(t3, "ours note")
    pc("L1", tickets=theirs)
    l4, l5 = mk("theirs new"), mk("theirs newer")
    assert ticket_db.update_ticket(t1, status="in_progress")["success"]
    assert ticket_db.update_ticket(t2, title="theirs title")["success"]      # later: theirs is newer
    ticket_db.append_note(t3, "theirs note")
    assert ticket_db.update_ticket(t5, description="theirs desc")["success"]
    pc("D1", tickets=ours)
    assert ticket_db.update_ticket(t5, description="ours desc")["success"]   # later: ours is newer

    assert merge(base, ours, theirs) == 0
    assert ids(ours) == {t1, t2, t3, t5, d4, l4, l5}
    assert {d4, l4, l5} == {"ALPH-D1-005", "ALPH-L1-005", "ALPH-L1-006"}
    r1 = one(ours, "SELECT * FROM tickets WHERE id = ?", (t1,))
    assert (r1["priority"], r1["status"]) == ("high", "in_progress")        # different fields: both
    assert one(ours, "SELECT title FROM tickets WHERE id = ?", (t2,))["title"] == "theirs title"
    assert one(ours, "SELECT description FROM tickets WHERE id = ?", (t5,))["description"] == "ours desc"
    notes = notes_of(ours, t3)
    entries = notes.split("\n\n")
    assert [e.split("] ", 1)[1] for e in entries] == ["base note", "ours note", "theirs note"]
    assert entries == sorted(entries)                                         # ordered by timestamp
    r3 = one(ours, "SELECT updated_at FROM tickets WHERE id = ?", (t3,))
    r3_theirs = one(theirs, "SELECT updated_at FROM tickets WHERE id = ?", (t3,))
    assert r3["updated_at"] == max(r3_theirs["updated_at"],
                                   one(base, "SELECT updated_at FROM tickets WHERE id = ?", (t3,))["updated_at"])
    assert one(ours, "SELECT next_num FROM ticket_counter")["next_num"] == 7  # theirs' 7 over ours' 6


def test_notes_union_keeps_duplicates_once():
    a = "[2026-10-31 10:00:01] one\n\n[2026-10-31 10:00:03] three"
    b = "[2026-10-31 10:00:01] one\n\n[2026-10-31 10:00:02] two\n\nwith a blank line"
    merged = project_db_git.union_notes(a, b)
    assert merged == ("[2026-10-31 10:00:01] one\n\n[2026-10-31 10:00:02] two\n\nwith a blank line"
                      "\n\n[2026-10-31 10:00:03] three")
    assert project_db_git.union_notes(a, a) == a
    assert project_db_git.union_notes(None, a) == a


def test_findings_same_number_on_both_sides_renumbered(tmp_path, pc):
    base = tmp_path / "base.db"
    pc("D1", tickets=base)
    t1 = mk("one")
    ticket_db.add_finding(t1, "base finding")
    ours, theirs = sides(tmp_path, base)

    pc("D1", tickets=ours)
    assert ticket_db.add_finding(t1, "ours finding")["seq"] == 2
    pc("L1", tickets=theirs)
    assert ticket_db.add_finding(t1, "theirs finding")["seq"] == 2
    assert ticket_db.add_finding(t1, "theirs second")["seq"] == 3
    assert ticket_db.resolve_finding(t1, 1, "fixed")["success"]

    assert merge(base, ours, theirs) == 0
    found = {r["seq"]: r for r in rows(ours, "SELECT * FROM ticket_findings WHERE ticket_id = ?", (t1,))}
    assert {s: r["text"] for s, r in found.items()} == {
        1: "base finding", 2: "ours finding", 3: "theirs second", 4: "theirs finding"}
    assert found[1]["state"] == "fixed"                                       # one side changed it
    assert "finding F2 from the other computer renumbered to F4 on merge" in notes_of(ours, t1)


def test_same_second_edits_converge(tmp_path, pc):
    """Both sides change one column and the notes within the same second: the
    higher text wins and the notes order by text, whichever computer merges
    (memory #690)."""
    base = tmp_path / "base.db"
    pc("D1", tickets=base)
    t1 = mk("one")
    a, b = sides(tmp_path, base)
    pc("D1", tickets=a)
    assert ticket_db.update_ticket(t1, title="alpha title")["success"]
    ticket_db.append_note(t1, "note from a")
    pc("L1", tickets=b)
    assert ticket_db.update_ticket(t1, title="beta title", description=None)["success"]
    ticket_db.append_note(t1, "note from b")
    same = "2026-10-31 12:00:00"
    for db in (a, b):
        con = sqlite3.connect(str(db))
        notes = con.execute("SELECT notes FROM tickets WHERE id = ?", (t1,)).fetchone()[0]
        con.execute("UPDATE tickets SET updated_at = ?, notes = ? WHERE id = ?",
                    (same, re.sub(r"^\[[^]]+\]", f"[{same}]", notes, flags=re.M), t1))
        con.commit()
        con.close()

    on_a, on_b = both_ways(tmp_path, base, a, b, "database/tickets.db")
    got = rows(on_a, "SELECT * FROM tickets ORDER BY id")
    assert got == rows(on_b, "SELECT * FROM tickets ORDER BY id")
    assert got[0]["title"] == "beta title"                                    # "beta" sorts above "alpha"
    assert got[0]["notes"] == f"[{same}] note from a\n\n[{same}] note from b"


FINDINGS = "SELECT ticket_id, seq, text, state, moved_from, moved_to FROM ticket_findings ORDER BY ticket_id, seq"


def test_ticket_merge_on_one_side_moves_findings(tmp_path, pc):
    """A merge moves the child's findings to the parent: after the sync the
    child holds none, both computers agree, and the merge can be undone
    (memory #694)."""
    base = tmp_path / "base.db"
    pc("D1", tickets=base)
    parent, child = mk("parent"), mk("child")
    ticket_db.add_finding(child, "child finding one")
    ticket_db.add_finding(child, "child finding two")
    a, b = sides(tmp_path, base)
    pc("D1", tickets=a)
    assert ticket_db.merge_ticket(child, parent)["success"]
    pc("L1", tickets=b)
    mk("unrelated on b")

    on_a, on_b = both_ways(tmp_path, base, a, b, "database/tickets.db")
    assert rows(on_a, FINDINGS) == rows(on_b, FINDINGS) == rows(a, FINDINGS)
    assert rows(on_a, "SELECT * FROM ticket_findings WHERE ticket_id = ?", (child,)) == []
    pc("L1", tickets=on_b)
    assert ticket_db.unmerge_ticket(child)["success"]


def test_ticket_undo_on_one_side_moves_findings_back(tmp_path, pc):
    base = tmp_path / "base.db"
    pc("D1", tickets=base)
    parent, child = mk("parent"), mk("child")
    ticket_db.add_finding(child, "child finding one")
    assert ticket_db.merge_ticket(child, parent)["success"]
    a, b = sides(tmp_path, base)
    pc("D1", tickets=a)
    assert ticket_db.unmerge_ticket(child)["success"]
    pc("L1", tickets=b)
    mk("unrelated on b")

    on_a, on_b = both_ways(tmp_path, base, a, b, "database/tickets.db")
    assert rows(on_a, FINDINGS) == rows(on_b, FINDINGS) == rows(a, FINDINGS)
    open_on_parent = rows(on_a, "SELECT seq FROM ticket_findings WHERE ticket_id = ? AND state = 'open'", (parent,))
    assert open_on_parent == []                                                # no ghost blocks the parent


# ── Memory ──────────────────────────────────────────────────────────────────

def _node(db, path, parent):
    con = sqlite3.connect(str(db))
    try:
        cur = con.execute("INSERT INTO memory_nodes (path, scope, parent_path, name) VALUES (?, 'alpha', ?, ?)",
                          (path, parent, path.rsplit("/", 1)[-1]))
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def _sql(db, sql, params=()):
    con = sqlite3.connect(str(db))
    try:
        con.execute(sql, params)
        con.commit()
    finally:
        con.close()


def _node_id(db, path):
    return one(db, "SELECT id FROM memory_nodes WHERE path = ?", (path,))["id"]


def test_memory_both_sides_add_and_edit(tmp_path, pc):
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    e1 = remember("first fact about alpha", tags=["a"])
    e2 = remember("second fact about alpha")
    e3 = remember("third fact about alpha")
    root = _node(base, "alpha", None)
    unsorted = _node(base, "alpha/unsorted", "alpha")
    _sql(base, "INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'write')", (e1, unsorted))
    assert root != unsorted
    ours, theirs = sides(tmp_path, base)

    pc("D1", memory=ours)
    d4 = remember("ours adds a fact")
    assert memory_db.update_entry(e1, tags=["a", "b"])["success"]
    sup = memory_db.supersede_entry(e2, content="second fact, corrected", entry_type="fact")
    assert sup["success"], sup
    d5 = sup["entry"]["id"] if "entry" in sup else sup["new_id"]
    only_ours = _node(ours, "alpha/ours-only", "alpha")
    shared_ours = _node(ours, "alpha/shared", "alpha")
    _sql(ours, "INSERT INTO node_keywords (node_id, term, weight, source, created_at) "
               "VALUES (?, 'tool', 0.5, 'manual', '2026-10-31 09:00:00')", (shared_ours,))
    _sql(ours, "INSERT INTO memory_access_log (memory_id, access_type, query, accessed_at) "
               "VALUES (?, 'read', 'q ours', '2026-10-31 09:00:00')", (e3,))
    memory_db.add_daily_log("2026-10-31", "ours summary", "line both\nline ours")

    pc("L1", memory=theirs)
    l4 = remember("theirs adds a fact")
    assert memory_db.update_entry(e1, tags=["a", "c"])["success"]
    shared_theirs = _node(theirs, "alpha/shared", "alpha")
    only_theirs = _node(theirs, "alpha/theirs-only", "alpha")
    assert shared_theirs != shared_ours                                        # same path, different ids
    _sql(theirs, "INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'write')",
         (l4, shared_theirs))
    _sql(theirs, "INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'write')",
         (l4, only_theirs))
    _sql(theirs, "INSERT INTO node_keywords (node_id, term, weight, source, created_at) "
                 "VALUES (?, 'tool', 0.9, 'manual', '2026-10-31 09:00:05')", (shared_theirs,))
    _sql(theirs, "INSERT INTO node_keywords (node_id, term, weight, source) VALUES (?, 'odd', 0.4, 'manual')",
         (only_theirs,))
    _sql(theirs, "INSERT INTO memory_access_log (memory_id, access_type, query, accessed_at) "
                 "VALUES (?, 'read', 'q theirs', '2026-10-31 09:00:01')", (e3,))
    memory_db.add_daily_log("2026-10-31", "theirs summary", "line both\nline theirs")

    assert merge(base, ours, theirs, "database/memory.db") == 0
    assert ids(ours, "memory_entries") == {e1, e2, e3, d4, d5, l4}
    assert (d4, l4) == ("ALPH-M-D1-004", "ALPH-M-L1-004")
    assert json.loads(one(ours, "SELECT tags FROM memory_entries WHERE id = ?", (e1,))["tags"]) == ["a", "b", "c"]
    r2 = one(ours, "SELECT is_active, superseded_by FROM memory_entries WHERE id = ?", (e2,))
    assert (r2["is_active"], r2["superseded_by"]) == (0, d5)                  # closed on one side stays closed
    assert one(ours, "SELECT next_num FROM memory_counter WHERE prefix = 'ALPH'")["next_num"] == 6

    nodes = {r["path"]: r["id"] for r in rows(ours, "SELECT path, id FROM memory_nodes")}
    assert set(nodes) == {"alpha", "alpha/unsorted", "alpha/ours-only", "alpha/shared", "alpha/theirs-only"}
    assert (nodes["alpha/ours-only"], nodes["alpha/shared"]) == (only_ours, shared_ours)   # ours keeps its ids
    assert nodes["alpha/theirs-only"] not in (only_ours, shared_ours, root, unsorted)
    links = {(r["entry_id"], r["path"]) for r in rows(
        ours, "SELECT l.entry_id, n.path FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id")}
    assert links == {(e1, "alpha/unsorted"), (l4, "alpha/shared"), (l4, "alpha/theirs-only")}
    kw = {(r["path"], r["term"]): r["weight"] for r in rows(
        ours, "SELECT n.path, k.term, k.weight FROM node_keywords k JOIN memory_nodes n ON n.id = k.node_id")}
    assert kw[("alpha/theirs-only", "odd")] == 0.4
    assert kw[("alpha/shared", "tool")] == 0.9                                # theirs' weight is the newer
    assert len(rows(ours, "SELECT * FROM node_keywords WHERE term = 'tool'")) == 1

    assert {r["query"] for r in rows(
        ours, "SELECT query FROM memory_access_log WHERE query IS NOT NULL")} == {"q ours", "q theirs"}
    log = one(ours, "SELECT * FROM daily_logs WHERE date = '2026-10-31'")
    assert log["raw_log"] == "line both\nline ours\nline theirs"
    assert log["summary"] == "ours summary\ntheirs summary"


def both_ways(tmp_path, base, a, b, path="database/memory.db"):
    """The merge as each computer makes it: b pulled into a, and a into b."""
    on_a, on_b = tmp_path / "on_a.db", tmp_path / "on_b.db"
    snap(a, on_a)
    snap(b, on_b)
    assert merge(base, on_a, b, path) == 0
    assert merge(base, on_b, a, path) == 0
    return on_a, on_b


ALL_ENTRIES = "SELECT * FROM memory_entries ORDER BY id"


def test_same_text_on_both_sides_converges(tmp_path, pc):
    """Two computers' stores, split from their own memory.db, hold the same
    words under two ids: the older row stays, the other is closed as its
    duplicate, and both computers end with the same rows (memory #689)."""
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    remember("seed")
    a, b = sides(tmp_path, base)
    pc("D1", memory=a)
    d = remember("the same words on both computers")
    _sql(a, "UPDATE memory_entries SET created_at = '2026-10-20 08:00:00' WHERE id = ?", (d,))
    pc("L1", memory=b)
    lid = remember("the same words on both computers")
    _sql(b, "UPDATE memory_entries SET created_at = '2026-10-01 08:00:00' WHERE id = ?", (lid,))

    on_a, on_b = both_ways(tmp_path, base, a, b)
    assert rows(on_a, ALL_ENTRIES) == rows(on_b, ALL_ENTRIES)
    got = {r["id"]: r for r in rows(on_a, ALL_ENTRIES)}
    assert got[lid]["is_active"] == 1 and got[lid]["content_hash"] is not None   # the older one
    assert (got[d]["is_active"], got[d]["superseded_by"], got[d]["content_hash"]) == (0, lid, None)
    assert got[d]["context"] == f"duplicate of {lid} on merge"


def test_same_old_id_on_both_sides_converges(tmp_path, pc):
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    remember("seed")
    a, b = sides(tmp_path, base)
    pc("D1", memory=a)
    d = remember("old fact numbered 7 on computer a")
    _sql(a, "UPDATE memory_entries SET old_id = 7 WHERE id = ?", (d,))
    pc("L1", memory=b)
    lid = remember("old fact numbered 7 on computer b")
    _sql(b, "UPDATE memory_entries SET old_id = 7 WHERE id = ?", (lid,))

    on_a, on_b = both_ways(tmp_path, base, a, b)
    assert rows(on_a, ALL_ENTRIES) == rows(on_b, ALL_ENTRIES)
    got = {r["id"]: r for r in rows(on_a, ALL_ENTRIES)}
    assert d < lid
    assert (got[d]["old_id"], got[lid]["old_id"]) == (7, None)                 # the id that sorts first
    assert got[d]["is_active"] == got[lid]["is_active"] == 1


LINKS = ("SELECT l.entry_id, n.path FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
         "ORDER BY l.entry_id, n.path")
KEYWORDS = ("SELECT n.path, k.term, k.source FROM node_keywords k JOIN memory_nodes n ON n.id = k.node_id "
            "ORDER BY n.path, k.term")


def test_refiled_memory_does_not_come_back(tmp_path, pc):
    """Links and keywords merge three-way as sets: removed on one side is removed."""
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    e1 = remember("a memory that moves")
    e2 = remember("a memory that stays")
    _node(base, "alpha", None)
    unsorted = _node(base, "alpha/unsorted", "alpha")
    tools = _node(base, "alpha/tools", "alpha")
    for eid in (e1, e2):
        _sql(base, "INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'write')",
             (eid, unsorted))
    _sql(base, "INSERT INTO node_keywords (node_id, term, weight, source) VALUES (?, 'stale', 0.6, 'member')",
         (unsorted,))
    a, b = sides(tmp_path, base)
    _sql(a, "DELETE FROM memory_node_links WHERE entry_id = ?", (e1,))         # re-filed on computer a
    _sql(a, "INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')", (e1, tools))
    _sql(a, "DELETE FROM node_keywords WHERE term = 'stale'")                  # a rebuild dropped it
    _sql(b, "INSERT INTO node_keywords (node_id, term, weight, source) VALUES (?, 'fresh', 0.5, 'manual')",
         (tools,))

    on_a, on_b = both_ways(tmp_path, base, a, b)
    for db in (on_a, on_b):
        assert [(r["entry_id"], r["path"]) for r in rows(db, LINKS)] == [
            (e1, "alpha/tools"), (e2, "alpha/unsorted")]
        assert [(r["path"], r["term"]) for r in rows(db, KEYWORDS)] == [("alpha/tools", "fresh")]


def test_moved_node_does_not_come_back(tmp_path, pc):
    """A node moved with the tree tool leaves its old path: it and its
    subtree are not re-added as empty nodes (memory #694)."""
    from memory import memory_tree as tree_mod
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    e1 = remember("a memory under the moved subtree")
    for path, parent in (("alpha", None), ("alpha/tools", "alpha"), ("alpha/tools/sub", "alpha/tools"),
                         ("alpha/dev", "alpha")):
        _node(base, path, parent)
    _sql(base, "INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'write')",
         (e1, _node_id(base, "alpha/tools/sub")))
    a, b = sides(tmp_path, base)
    pc("D1", memory=a)
    assert tree_mod.move_node("alpha/tools", "alpha/dev")["success"]
    pc("L1", memory=b)
    remember("unrelated on b")

    on_a, on_b = both_ways(tmp_path, base, a, b)
    paths = "SELECT path, parent_path, is_active FROM memory_nodes ORDER BY path"
    assert rows(on_a, paths) == rows(on_b, paths) == rows(a, paths)
    assert "alpha/tools" not in {r["path"] for r in rows(on_a, paths)}
    for db in (on_a, on_b):
        assert [(r["entry_id"], r["path"]) for r in rows(db, LINKS)] == [(e1, "alpha/dev/tools/sub")]


def _move_out(db, entry_id):
    """What memory_db._move_entry leaves in the store a memory leaves: the
    row, its links and its access-log rows gone."""
    for sql in ("DELETE FROM memory_node_links WHERE entry_id = ?", "DELETE FROM memory_access_log WHERE memory_id = ?",
                "DELETE FROM memory_entries WHERE id = ?"):
        _sql(db, sql, (entry_id,))


@pytest.mark.parametrize("other_side", ["unchanged", "changed"])
def test_memory_moved_to_another_store(tmp_path, pc, other_side):
    """Moved away on one side: gone from this store when the other side left
    it alone; kept as the other side has it when that side changed it."""
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    moved = remember("a memory re-scoped to you on computer a")
    _sql(base, "INSERT INTO memory_access_log (memory_id, access_type, query) VALUES (?, 'read', 'q')", (moved,))
    a, b = sides(tmp_path, base)
    _move_out(a, moved)
    pc("L1", memory=b)
    remember("unrelated on b")
    if other_side == "changed":
        assert memory_db.update_entry(moved, importance=9)["success"]

    on_a, on_b = both_ways(tmp_path, base, a, b)
    assert rows(on_a, ALL_ENTRIES) == rows(on_b, ALL_ENTRIES)
    got = {r["id"]: r for r in rows(on_a, ALL_ENTRIES)}
    if other_side == "unchanged":
        assert moved not in got
        assert rows(on_a, "SELECT * FROM memory_access_log WHERE query = 'q'") == []
    else:
        assert got[moved]["importance"] == 9


def test_memory_moved_away_and_only_read_on_the_other_side(tmp_path, pc):
    """A read is bookkeeping, not an edit: the memory stays moved, its read
    leaves no access-log row behind, and a memory both sides read takes the
    higher count (memory #694)."""
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    moved = remember("a memory re-scoped away on computer a")
    both = remember("a memory both computers read")
    a, b = sides(tmp_path, base)
    pc("D1", memory=a)
    for _ in range(10):                      # 10 against 2: the text order would pick "2"
        assert memory_db.get_entry(both)["success"]
    _move_out(a, moved)
    pc("L1", memory=b)
    assert memory_db.get_entry(moved)["success"]
    for _ in range(2):
        assert memory_db.get_entry(both)["success"]
    assert one(b, "SELECT access_count FROM memory_entries WHERE id = ?", (moved,))["access_count"] == 1

    on_a, on_b = both_ways(tmp_path, base, a, b)
    assert rows(on_a, ALL_ENTRIES) == rows(on_b, ALL_ENTRIES)
    got = {r["id"]: r for r in rows(on_a, ALL_ENTRIES)}
    assert moved not in got
    assert got[both]["access_count"] == 10
    for db in (on_a, on_b):
        assert rows(db, "SELECT * FROM memory_access_log WHERE memory_id = ?", (moved,)) == []


def test_memory_moved_away_and_only_refiled_on_the_other_side(tmp_path, pc):
    """Filing is bookkeeping, not an edit: a memory moved out on one computer
    and only re-filed on the other is gone with its links, both computers
    agree, and the next merge on top of it succeeds too (re-review r1, B1)."""
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    m = remember("a memory that will move away")
    stays = remember("a memory that stays")
    for path, parent in (("alpha", None), ("alpha/unsorted", "alpha"), ("alpha/tools", "alpha")):
        _node(base, path, parent)
    for eid in (m, stays):
        _sql(base, "INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'write')",
             (eid, _node_id(base, "alpha/unsorted")))
    a, b = sides(tmp_path, base)
    _move_out(a, m)
    _sql(b, "DELETE FROM memory_node_links WHERE entry_id = ?", (m,))         # b re-files m only
    _sql(b, "INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')",
         (m, _node_id(b, "alpha/tools")))

    on_a, on_b = both_ways(tmp_path, base, a, b)
    assert rows(on_a, ALL_ENTRIES) == rows(on_b, ALL_ENTRIES)
    assert m not in ids(on_a, "memory_entries")
    for db in (on_a, on_b):
        assert [(r["entry_id"], r["path"]) for r in rows(db, LINKS)] == [(stays, "alpha/unsorted")]

    # The next pull: both computers start from the merged file and add a memory each.
    nxt_a, nxt_b = tmp_path / "next_a.db", tmp_path / "next_b.db"
    snap(on_a, nxt_a)
    snap(on_a, nxt_b)
    pc("D1", memory=nxt_a)
    na = remember("after the sync on computer a")
    pc("L1", memory=nxt_b)
    nb = remember("after the sync on computer b")
    assert merge(on_a, nxt_a, nxt_b, "database/memory.db") == 0
    assert {na, nb, stays} <= ids(nxt_a, "memory_entries")


def test_moved_memory_filed_under_a_node_the_mover_also_moved(tmp_path, pc):
    """a moves alpha/tools and moves memory m out; b files m under alpha/tools.
    m's link is bookkeeping and goes with m: no refusal on either computer."""
    from memory import memory_tree as tree_mod
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    m = remember("a memory that will move away")
    for path, parent in (("alpha", None), ("alpha/tools", "alpha"), ("alpha/dev", "alpha")):
        _node(base, path, parent)
    a, b = sides(tmp_path, base)
    pc("D1", memory=a)
    assert tree_mod.move_node("alpha/tools", "alpha/dev")["success"]
    _move_out(a, m)
    _sql(b, "INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')",
         (m, _node_id(b, "alpha/tools")))

    on_a, on_b = both_ways(tmp_path, base, a, b)
    assert rows(on_a, ALL_ENTRIES) == rows(on_b, ALL_ENTRIES)
    for db in (on_a, on_b):
        assert m not in ids(db, "memory_entries")
        assert rows(db, LINKS) == []


def test_keyword_rewritten_under_a_node_the_other_side_moved(tmp_path, pc, capsys):
    """Both computers get the named refusal, not the generic check's line
    (re-review r1, B2): a moves alpha/tools, b rewrites a keyword under it."""
    from memory import memory_tree as tree_mod
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    remember("seed")
    for path, parent in (("alpha", None), ("alpha/tools", "alpha"), ("alpha/dev", "alpha")):
        _node(base, path, parent)
    _sql(base, "INSERT INTO node_keywords (node_id, term, weight, source, created_at) "
               "VALUES (?, 'hammer', 0.5, 'member', '2026-10-01 00:00:00')", (_node_id(base, "alpha/tools"),))
    a, b = sides(tmp_path, base)
    pc("D1", memory=a)
    assert tree_mod.move_node("alpha/tools", "alpha/dev")["success"]
    _sql(b, "UPDATE node_keywords SET weight = 0.7, created_at = '2026-10-30 00:00:00' WHERE term = 'hammer'")

    for ours, theirs, whose, mover in ((a, b, "the other side's", "this side"),
                                       (b, a, "this side's", "the other side")):
        before = ours.read_bytes()
        assert merge(base, ours, theirs, "database/memory.db") == 1
        assert ours.read_bytes() == before
        err = capsys.readouterr().err
        assert f"{whose} node_keywords row is under node alpha/tools, which {mover} moved or removed" in err
        assert "foreign_key_check" not in err


@pytest.mark.parametrize("retired", ["older", "newer"])
def test_twin_keeps_a_retirement_from_either_side(tmp_path, pc, retired):
    """The older twin survives and takes the retired state the newer had on
    its own side; a retired older stays retired (memory #694)."""
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    remember("seed")
    a, b = sides(tmp_path, base)
    pc("D1", memory=a)
    old = remember("the same words twice")
    _sql(a, "UPDATE memory_entries SET created_at = '2026-10-01 08:00:00' WHERE id = ?", (old,))
    pc("L1", memory=b)
    new = remember("the same words twice")
    _sql(b, "UPDATE memory_entries SET created_at = '2026-10-20 08:00:00' WHERE id = ?", (new,))
    if retired == "older":
        pc("D1", memory=a)
        assert memory_db.retire_entry(old, reason="no longer true")["success"]
    else:
        assert memory_db.retire_entry(new, reason="no longer true")["success"]

    on_a, on_b = both_ways(tmp_path, base, a, b)
    assert rows(on_a, ALL_ENTRIES) == rows(on_b, ALL_ENTRIES)
    got = {r["id"]: r for r in rows(on_a, ALL_ENTRIES)}
    assert got[old]["is_active"] == 0 and got[old]["expires_at"] is not None
    assert got[old]["content_hash"] is not None                                # the older keeps the text's hash
    assert (got[new]["is_active"], got[new]["superseded_by"], got[new]["content_hash"]) == (0, old, None)


# ── No row dropped ──────────────────────────────────────────────────────────

def _random_tickets(rng, n, word):
    for i in range(n):
        existing = sorted(r["id"] for r in ticket_db.list_tickets(target="alpha", show_all=True,
                                                                     limit=0)["tickets"])
        op = rng.choice(["create", "create", "note", "update", "finding"])
        if op == "create" or not existing:
            mk(f"{word} ticket {i}")
            continue
        tid = rng.choice(existing)
        if op == "note":
            ticket_db.append_note(tid, f"{word} note {i}")
        elif op == "update":
            ticket_db.update_ticket(tid, **rng.choice([{"priority": rng.choice(["low", "high"])},
                                                       {"title": f"{word} title {i}"},
                                                       {"description": f"{word} desc {i}"}]))
        else:
            ticket_db.add_finding(tid, f"{word} finding {i}")


def _random_memory(rng, n, word):
    for i in range(n):
        active = sorted(r["id"] for r in rows(memory_db.DB_PATH, "SELECT id FROM memory_entries "
                                              "WHERE is_active = 1")) if Path(memory_db.DB_PATH).exists() else []
        op = rng.choice(["add", "add", "edit", "retire", "supersede"])
        if op == "add" or not active:
            remember(f"{word} memory number {i}")
            continue
        eid = rng.choice(active)
        if op == "edit":
            memory_db.update_entry(eid, importance=rng.randint(1, 10))
        elif op == "retire":
            memory_db.retire_entry(eid, reason=f"{word} {i}")
        else:
            memory_db.supersede_entry(eid, content=f"{word} replacement {i}", entry_type="fact")


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_no_row_dropped_random_edits(tmp_path, pc, seed):
    rng = random.Random(seed)
    tbase, mbase = tmp_path / "tbase.db", tmp_path / "mbase.db"
    pc("D1", tickets=tbase, memory=mbase)
    _random_tickets(rng, 4, "base")
    _random_memory(rng, 4, "base")
    tours, ttheirs = tmp_path / "tours.db", tmp_path / "ttheirs.db"
    mours, mtheirs = tmp_path / "mours.db", tmp_path / "mtheirs.db"
    for src, dst in ((tbase, tours), (tbase, ttheirs), (mbase, mours), (mbase, mtheirs)):
        snap(src, dst)
    pc("D1", tickets=tours, memory=mours)
    _random_tickets(rng, 10, "ours")
    _random_memory(rng, 10, "ours")
    pc("L1", tickets=ttheirs, memory=mtheirs)
    _random_tickets(rng, 10, "theirs")
    _random_memory(rng, 10, "theirs")

    def findings(db):
        return {(r["ticket_id"], r["text"]) for r in rows(db, "SELECT ticket_id, text FROM ticket_findings")}

    want_t, want_f = ids(tours) | ids(ttheirs), findings(tours) | findings(ttheirs)
    want_m = ids(mours, "memory_entries") | ids(mtheirs, "memory_entries")
    assert merge(tbase, tours, ttheirs) == 0
    assert merge(mbase, mours, mtheirs, "database/memory.db") == 0
    assert ids(tours) == want_t
    assert findings(tours) == want_f
    assert ids(mours, "memory_entries") == want_m


# ── Base, schema, refusals ──────────────────────────────────────────────────

@pytest.mark.parametrize("base_kind", ["missing", "empty"])
def test_base_missing_is_a_two_way_merge(tmp_path, pc, base_kind):
    ours, theirs = tmp_path / "ours.db", tmp_path / "theirs.db"
    pc("D1", tickets=ours)
    a = mk("ours alone")
    pc("L1", tickets=theirs)
    b = mk("theirs alone")
    base = tmp_path / "base.db"
    if base_kind == "empty":
        base.write_bytes(b"")
    assert merge(base, ours, theirs) == 0
    assert ids(ours) == {a, b}


def test_older_schema_side_is_migrated(tmp_path, pc):
    """theirs is still at ticket schema v4 (the copy of a computer not yet updated)."""
    base = tmp_path / "base.db"
    con = sqlite3.connect(str(base))
    con.row_factory = sqlite3.Row
    project_db_git.run_migrations(con, ticket_db.MIGRATIONS[:4])
    con.execute("INSERT INTO tickets (id, ticket_type, title) VALUES ('ALPH-D1-001', 'task', 'old')")
    con.execute("UPDATE ticket_counter SET next_num = 2")
    con.commit()
    con.close()
    ours, theirs = sides(tmp_path, base)
    pc("D1", tickets=ours)
    a = mk("ours on v5")
    _sql(theirs, "INSERT INTO tickets (id, ticket_type, title) VALUES ('ALPH-L1-002', 'task', 'theirs on v4')")
    assert one(theirs, "PRAGMA user_version")["user_version"] == 4

    assert merge(base, ours, theirs) == 0
    assert ids(ours) == {"ALPH-D1-001", a, "ALPH-L1-002"}
    assert one(ours, "PRAGMA user_version")["user_version"] == ticket_db.MIGRATIONS[-1][0]


def test_older_memory_schema_side_is_migrated(tmp_path, pc):
    base = tmp_path / "base.db"
    con = sqlite3.connect(str(base))
    con.row_factory = sqlite3.Row
    project_db_git.run_migrations(con, memory_db.MIGRATIONS[:7])
    con.execute("INSERT INTO memory_entries (id, type, content, content_hash, scope) "
                "VALUES ('ALPH-M-D1-001', 'fact', 'old', 'h1', 'alpha')")
    con.execute("INSERT INTO memory_counter (prefix, next_num) VALUES ('ALPH', 2)")
    con.commit()
    con.close()
    ours, theirs = sides(tmp_path, base)
    pc("D1", memory=ours)
    a = remember("ours on v8")
    assert a == "ALPH-M-D1-002"
    _sql(theirs, "INSERT INTO memory_entries (id, type, content, content_hash, scope) "
                 "VALUES ('ALPH-M-L1-002', 'fact', 'theirs on v7', 'h2', 'alpha')")
    assert merge(base, ours, theirs, "database/memory.db") == 0
    assert ids(ours, "memory_entries") == {"ALPH-M-D1-001", a, "ALPH-M-L1-002"}
    assert one(ours, "PRAGMA user_version")["user_version"] == memory_db.MIGRATIONS[-1][0]


def _ticket_sides(tmp_path, pc):
    base = tmp_path / "base.db"
    pc("D1", tickets=base)
    mk("seed")
    ours, theirs = sides(tmp_path, base)
    pc("D1", tickets=ours)
    mk("ours")
    return base, ours, theirs


def test_newer_schema_side_refused(tmp_path, pc, capsys):
    base, ours, theirs = _ticket_sides(tmp_path, pc)
    _sql(theirs, "PRAGMA user_version = 99")
    before = ours.read_bytes()
    assert merge(base, ours, theirs) == 1
    assert ours.read_bytes() == before
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1
    assert "theirs is at tickets schema v99" in err[0] and "update simplex_mind on this computer" in err[0]


@pytest.mark.parametrize("content", ["sqlite-other", "garbage", "empty"])
def test_not_a_simplex_database(tmp_path, pc, capsys, content):
    base, ours, theirs = _ticket_sides(tmp_path, pc)
    other = tmp_path / "other.db"
    if content == "sqlite-other":
        _sql(other, "CREATE TABLE foo (x)")
    elif content == "garbage":
        other.write_bytes(b"not a database at all, just words" * 40)
    else:
        other.write_bytes(b"")
    before = ours.read_bytes()
    assert merge(base, ours, other) == 1
    assert ours.read_bytes() == before
    assert "not a simplex database" in capsys.readouterr().err
    assert merge(base, other, theirs) == 1                                    # as ours, too
    assert "not a simplex database" in capsys.readouterr().err


def test_result_failing_its_checks_leaves_ours(tmp_path, pc, monkeypatch, capsys):
    base = tmp_path / "base.db"
    pc("D1", memory=base)
    remember("seed")
    ours, theirs = sides(tmp_path, base)
    pc("L1", memory=theirs)
    remember("theirs")
    real = project_db_git.MERGERS["memory"]

    def broken(con):
        real(con)
        con.execute("INSERT INTO main.memory_node_links (entry_id, node_id, source) VALUES ('NOPE', 999, 'write')")
    monkeypatch.setitem(project_db_git.MERGERS, "memory", broken)
    before = ours.read_bytes()
    assert merge(base, ours, theirs, "database/memory.db") == 1
    assert ours.read_bytes() == before
    assert "foreign_key_check" in capsys.readouterr().err
    assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".merge")] == []


# ── End to end through git ──────────────────────────────────────────────────

def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
                          capture_output=True, text=True)


def _ok(repo, *args):
    out = _git(repo, *args)
    assert out.returncode == 0, f"git {' '.join(args)}: {out.stdout}{out.stderr}"
    return out.stdout


def _clone(remote, path):
    subprocess.run(["git", "clone", "-q", "-b", "main", str(remote), str(path)], check=True, capture_output=True)
    _ok(path, "config", "user.email", "t@example.com")
    _ok(path, "config", "user.name", "t")
    _ok(path, "config", "pull.rebase", "false")
    driver = f'"{Path(sys.executable).as_posix()}" "{DRIVER.as_posix()}" merge %O %A %B %P'
    _ok(path, "config", "merge.simplex-db.driver", driver)
    return path


def _repo_pair(tmp_path, pc):
    """A remote holding one commit with both databases, and two clones of it
    with the driver set: computer a (D1) and computer b (L1)."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, capture_output=True)
    seed = tmp_path / "seed"
    seed.mkdir()
    _ok(seed, "init", "-q")
    _ok(seed, "config", "user.email", "t@example.com")
    _ok(seed, "config", "user.name", "t")
    _ok(seed, "checkout", "-q", "-b", "main")
    (seed / ".gitattributes").write_text("database/*.db merge=simplex-db\n", encoding="utf-8")
    (seed / ".gitignore").write_text("*.db-wal\n*.db-shm\n", encoding="utf-8")
    (seed / "database").mkdir()
    pc("D1", tickets=seed / "database" / "tickets.db", memory=seed / "database" / "memory.db")
    mk("shared start")
    remember("shared start memory")
    _ok(seed, "add", "-A")
    _ok(seed, "commit", "-q", "-m", "start")
    _ok(seed, "remote", "add", "origin", str(remote))
    _ok(seed, "push", "-q", "origin", "main")
    return _clone(remote, tmp_path / "a"), _clone(remote, tmp_path / "b")


def test_two_clones_push_and_pull_without_conflict(tmp_path, pc):
    a, b = _repo_pair(tmp_path, pc)
    pc("D1", tickets=a / "database" / "tickets.db", memory=a / "database" / "memory.db")
    ta, ma = mk("from computer a"), remember("memory from computer a")
    _ok(a, "commit", "-q", "-am", "a adds")
    _ok(a, "push", "-q", "origin", "main")
    pc("L1", tickets=b / "database" / "tickets.db", memory=b / "database" / "memory.db")
    tb, mb = mk("from computer b"), remember("memory from computer b")
    _ok(b, "commit", "-q", "-am", "b adds")

    pulled = _git(b, "pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
    assert pulled.returncode == 0, pulled.stdout + pulled.stderr
    assert "CONFLICT" not in pulled.stdout + pulled.stderr
    _ok(b, "push", "-q", "origin", "main")
    _ok(a, "pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
    for clone in (a, b):
        assert _ok(clone, "status", "--porcelain").strip() == ""
        assert {ta, tb} <= ids(clone / "database" / "tickets.db")
        assert {ma, mb} <= ids(clone / "database" / "memory.db", "memory_entries")


@pytest.mark.parametrize("mode", ["--no-rebase", "--rebase"])
def test_failure_line_names_the_right_abort(tmp_path, pc, mode):
    """A pull the driver cannot merge: the line names `git merge --abort` in a
    merge and `git rebase --abort` in a rebase, where the copy git keeps is
    the upstream one, not this computer's."""
    a, b = _repo_pair(tmp_path, pc)
    pc("D1", tickets=a / "database" / "tickets.db")
    mk("from computer a")
    _sql(a / "database" / "tickets.db", "PRAGMA user_version = 99")       # a newer simplex_mind on a
    _ok(a, "commit", "-q", "-am", "a adds on a newer schema")
    _ok(a, "push", "-q", "origin", "main")
    pc("L1", tickets=b / "database" / "tickets.db")
    mk("from computer b")
    _ok(b, "commit", "-q", "-am", "b adds")

    pulled = _git(b, "pull", "-q", mode, "--no-edit", "origin", "main")
    assert pulled.returncode != 0
    line = next(x for x in pulled.stdout.splitlines() + pulled.stderr.splitlines() if "simplex-db merge" in x)
    if mode == "--rebase":
        assert "git rebase --abort" in line and "upstream copy" in line
        assert "this computer's copy is kept" not in line and "git merge --abort" not in line
        _ok(b, "rebase", "--abort")
    else:
        assert "git merge --abort" in line and "this computer's copy is kept" in line
        _ok(b, "merge", "--abort")
