"""Needs review and New memory (DASH-D1-034) against a temporary brain: the review list, the reviewed
list in data/memory-reviewed.json, Fix it and New memory through memory_write.write_to_memory(), and
a distiller candidate's approval or rejection through distiller.resolve().

The world is built with the brain's own functions inside tmp_brain (conftest.py), plus the paths
these routes reach that tmp_brain does not redirect: memory_write's daily log folder, the
distiller's state file and journal, and the embedding a write makes (a stub: no model is loaded and
nothing is sent anywhere). The guard at the end of the fixture fails the test before any route runs
if one of them still points at the live brain.
"""

import json
import sqlite3
import sys
import textwrap
import threading
import types
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from server import app as server_app
from server import memory_reviewed
from server.routes import common
from server.routes import memory as memory_routes


@dataclass
class World:
    mdb: object
    state: Path          # the distiller's state file
    logs: Path           # memory_write's daily log folder
    ids: dict            # label -> memory id
    distiller: object
    mw: object


def add(mdb, content, scope, importance=6, entry_type="fact", source="session", context=None):
    res = mdb.add_entry(content, entry_type=entry_type, importance=importance, scope=scope, source=source,
                        context=context)
    assert res["success"], res
    return res["entry"]["id"]


CANDIDATES = [
    {"id": "c0ffee01", "session_id": "5e55107a-aaaa-bbbb-cccc-000000000001", "branch": "alpha-branch", "scope": "alpha",
     "content": "alpha candidate about the release train schedule for the alpha service", "type": "decision",
     "importance": 7, "tags": ["release"], "dup_hint": None, "queued_at": "2026-10-15T08:00:00.123456+00:00"},
    {"id": "c0ffee02", "session_id": "5e55107a-aaaa-bbbb-cccc-000000000002", "branch": "", "scope": "simplex_mind",
     "content": "simplex_mind candidate about how screenshots are named on this machine", "type": "fact",
     "importance": 4, "tags": [], "dup_hint": "#1 (70% overlap): something", "queued_at": "2026-10-14T08:00:00+00:00"},
]


@pytest.fixture
def world(tmp_brain, tmp_path, monkeypatch, memory_layout) -> World:
    alpha = tmp_path / "alpha"
    alpha.mkdir()
    tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {alpha}
            ticket_prefix: ALPH
            branch: alpha-branch
          beta:
            path: {tmp_path / "beta"}
            ticket_prefix: BETA
            branch: beta-branch
    """))
    m = tmp_brain.modules
    m["project_resolver"].load_projects(refresh=True)
    mdb = m["memory.memory_db"]
    distiller = common.distiller()
    mw = common.memory_write()
    state = tmp_brain.root / "database" / "memory" / "distiller_state.json"
    logs = tmp_brain.root / "database" / "memory" / "logs"
    for mod in list(sys.modules.values()):
        source = (getattr(mod, "__file__", None) or "").replace("\\", "/")
        if source.endswith("/memory/distiller.py"):
            monkeypatch.setattr(mod, "STATE_PATH", state)
            monkeypatch.setattr(mod, "JOURNAL_PATH", tmp_brain.root / "logs" / "distiller.log")
        if source.endswith("/memory/memory_write.py"):
            monkeypatch.setattr(mod, "MEMORY_DIR", tmp_brain.root / "database" / "memory")
            monkeypatch.setattr(mod, "LOGS_DIR", logs)
            monkeypatch.setattr(mod, "MEMORY_FILE", tmp_brain.root / "database" / "memory" / "MEMORY.md")
    stub = types.ModuleType("memory.embed_memory")
    stub.embed_entry = lambda entry_id, client=None: {"success": False, "error": "no embedding in tests"}
    monkeypatch.setitem(sys.modules, "memory.embed_memory", stub)
    monkeypatch.setitem(sys.modules, "embed_memory", stub)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    # the guard: every path these routes write is inside tmp
    for mod in list(sys.modules.values()):
        source = (getattr(mod, "__file__", None) or "").replace("\\", "/")
        if source.endswith("/memory/distiller.py"):
            assert Path(mod.STATE_PATH).is_relative_to(tmp_path) and Path(mod.JOURNAL_PATH).is_relative_to(tmp_path)
            assert mod.add_entry.__module__ in ("memory.memory_db", "memory_db")
        if source.endswith("/memory/memory_write.py"):
            assert Path(mod.LOGS_DIR).is_relative_to(tmp_path) and Path(mod.MEMORY_DIR).is_relative_to(tmp_path)
    assert Path(mdb.DB_PATH).is_relative_to(tmp_path)

    ids = {
        "session": add(mdb, "alpha keeps its checklists under testing in day folders", "alpha", 7),
        "inferred": add(mdb, "the build of the web app runs vite with pinned versions", "simplex_mind", 5,
                        source="inferred",
                        context="distilled from session 5e55107a-1111-2222-3333-444455556666 (branch alpha-branch)"),
        "user": add(mdb, "the user prefers short answers with the risk stated first", "you", 9, "preference",
                    source="user"),
        "beta": add(mdb, "beta deploys from its own branch every friday afternoon", "beta", 6, "event"),
        "retired": add(mdb, "an entry that was retired before the review started", "simplex_mind", 5),
        "old": add(mdb, "old wording of the server token rule for this dashboard", "simplex_mind", 6),
    }
    assert mdb.retire_entry(ids["retired"], "setup")["success"]
    res = mdb.supersede_entry(ids["old"], content="new wording of the server token rule for this dashboard",
                              entry_type="fact", importance=6, scope="simplex_mind")
    assert res["success"], res
    ids["new"] = res["entry"]["id"]
    state.write_text(json.dumps({"pending": CANDIDATES, "applied": [], "rejected": []}, indent=2) + "\n")
    return World(mdb, state, logs, ids, distiller, mw)


def row(mdb, entry_id: str) -> dict:
    """The stored row, read read-only from the file that holds it (the combined file, or its store); {}
    when none does."""
    found = mdb.locate_entry(entry_id)
    if found is None:
        return {}
    con = sqlite3.connect(f"file:{found['store'].as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return dict(con.execute("SELECT * FROM memory_entries WHERE id = ?", (entry_id,)).fetchone())
    finally:
        con.close()


def every_store(mdb, sql: str) -> list:
    """`sql`'s rows from every memory file, each opened read-only."""
    rows = []
    for path in mdb.store_files():
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            rows.extend(con.execute(sql).fetchall())
        finally:
            con.close()
    return rows


def count(mdb) -> int:
    return sum(n for (n,) in every_store(mdb, "SELECT COUNT(*) FROM memory_entries"))


def set_old_id(mdb, entry_id: str, old: int) -> None:
    """Test rig only: give the entry the id it would have had before the text ids (old_id, SIMP-D1-180)."""
    con = sqlite3.connect(mdb.locate_entry(entry_id)["store"])
    try:
        con.execute("UPDATE memory_entries SET old_id = ? WHERE id = ?", (old, entry_id))
        con.commit()
    finally:
        con.close()


def send(live, method: str, path: str, body=None, headers: dict | None = None):
    data = None if body is None else json.dumps(body).encode()
    res = live.request(method, path, body=data, headers={"Content-Type": "application/json", **(headers or {})})
    return res.status, json.loads(res.body) if res.body.startswith(b"{") else res.text


def get(live, path: str):
    res = live.request("GET", path)
    return res.status, json.loads(res.body)


def review(live) -> dict:
    status, body = get(live, "/api/memory/review")
    assert status == 200, body
    return body


def keys(body) -> list:
    return [(i["kind"], i["id"]) for i in body["items"]]


def reviewed_file(live) -> Path:
    return live.data_dir / memory_reviewed.REVIEWED_FILE


# -- the list

def test_review_lists_active_entries_not_written_by_the_user_and_the_pending_candidates(world, live):
    body = review(live)
    ids = world.ids
    assert body["memories"] == 4 and body["candidates"] == 2 and body["candidates_error"] is None
    assert set(keys(body)) == {("memory", ids["session"]), ("memory", ids["inferred"]), ("memory", ids["beta"]),
                               ("memory", ids["new"]), ("candidate", "c0ffee01"), ("candidate", "c0ffee02")}
    # the user's own entry, a retired one and a superseded one are not listed
    for label in ("user", "retired", "old"):
        assert ("memory", ids[label]) not in keys(body)
    by = {(i["kind"], i["id"]): i for i in body["items"]}
    inferred = by[("memory", ids["inferred"])]
    assert inferred["session_id"] == "5e55107a-1111-2222-3333-444455556666" and inferred["source"] == "inferred"
    assert by[("memory", ids["session"])]["session_id"] is None
    assert by[("memory", ids["session"])]["scope"] == "alpha"
    written = by[("memory", ids["session"])]["written_at"]
    assert len(written) == 20 and written[10] == "T" and written.endswith("Z")
    cand = by[("candidate", "c0ffee01")]
    assert cand == {**cand, "type": "decision", "importance": 7, "scope": "alpha", "source": "distiller",
                    "session_id": "5e55107a-aaaa-bbbb-cccc-000000000001", "written_at": "2026-10-15T08:00:00Z",
                    "branch": "alpha-branch", "tags": ["release"]}
    assert by[("candidate", "c0ffee02")]["dup_hint"] == "#1 (70% overlap): something"
    # newest written first: the memories (written now) before the candidates (queued earlier)
    assert [k for k in keys(body) if k[0] == "candidate"] == [("candidate", "c0ffee01"), ("candidate", "c0ffee02")]
    assert keys(body)[-2:] == [("candidate", "c0ffee01"), ("candidate", "c0ffee02")]


@pytest.mark.parametrize("tags, scope", [(["kind:you"], "you"), (["release"], "simplex_mind"), ([], "simplex_mind")])
def test_a_candidate_queued_as_global_shows_where_its_approval_writes(world, live, tags, scope):
    # queued before SIMP-D1-180: migration 8's sort (memory_db._split_global), for the chip and the recall line
    world.state.write_text(json.dumps({"pending": [dict(CANDIDATES[1], id="c0ffee05", scope="global", tags=tags)]}))
    item = next(i for i in review(live)["items"] if i["kind"] == "candidate")
    assert (item["id"], item["scope"]) == ("c0ffee05", scope)


def test_a_candidate_with_no_scope_is_simplex_minds(world, live):
    # the distiller queues a candidate from a branch of no project as simplex_mind's (scope_for_branch)
    world.state.write_text(json.dumps({"pending": [dict(CANDIDATES[1], id="c0ffee04", scope=None)]}))
    item = next(i for i in review(live)["items"] if i["kind"] == "candidate")
    assert (item["id"], item["scope"]) == ("c0ffee04", "simplex_mind")


def test_the_review_route_is_not_taken_for_a_memory_id(world, live):
    # /api/memory/:id was registered first; the literal segment wins (server/app.py match)
    status, body = get(live, "/api/memory/review")
    assert status == 200 and "items" in body


def test_a_literal_segment_beats_a_name_segment_whatever_the_registration_order(monkeypatch):
    monkeypatch.setattr(server_app, "_ROUTES", [])
    by_id, lit = (lambda r: (200, "id")), (lambda r: (200, "lit"))
    server_app.register("GET", "/x/:id/y", by_id)
    server_app.register("GET", "/x/lit/y", lit)
    assert server_app.match("GET", "/x/lit/y") == (lit, {})
    assert server_app.match("GET", "/x/7/y") == (by_id, {"id": "7"})
    monkeypatch.setattr(server_app, "_ROUTES", [])
    server_app.register("GET", "/x/lit/y", lit)
    server_app.register("GET", "/x/:id/y", by_id)
    assert server_app.match("GET", "/x/lit/y") == (lit, {})
    assert server_app.match("GET", "/x/lit/z") is None


def test_reading_the_review_writes_nothing(world, live):
    before_state = world.state.read_bytes()
    log_rows = every_store(world.mdb, "SELECT * FROM memory_access_log ORDER BY id")
    review(live)
    review(live)
    assert every_store(world.mdb, "SELECT * FROM memory_access_log ORDER BY id") == log_rows
    assert {n for (n,) in every_store(world.mdb, "SELECT SUM(access_count) FROM memory_entries")} <= {0, None}
    assert world.state.read_bytes() == before_state
    assert not reviewed_file(live).exists()


def test_an_unreadable_distiller_state_leaves_the_candidates_out_and_says_why(world, live):
    world.state.write_text("{not json")
    body = review(live)
    assert body["candidates"] == 0 and body["memories"] == 4
    assert "distiller_state.json cannot be read" in body["candidates_error"]


def test_no_distiller_state_is_no_candidates(world, live):
    world.state.unlink()
    body = review(live)
    assert body["candidates"] == 0 and body["candidates_error"] is None


@pytest.mark.parametrize("content", ["{oops", '{"ids": [1]}', '[1, "2"]', "[true]", '["SIMP-M-T9-001", ""]'])
def test_an_unreadable_reviewed_list_is_500_on_read_and_write_and_is_never_overwritten(world, live, content):
    live.data_dir.mkdir(parents=True, exist_ok=True)
    reviewed_file(live).write_text(content)
    status, body = get(live, "/api/memory/review")
    assert status == 500 and "memory-reviewed.json" in body["error"]
    status, body = send(live, "POST", f"/api/memory/{world.ids['session']}/reviewed")
    assert status == 500 and "fix or remove it" in body["error"]
    assert reviewed_file(live).read_text() == content
    # the Memory list still answers; its review flag says it cannot be known
    status, body = get(live, "/api/memory")
    assert status == 200 and {e["needs_review"] for e in body["entries"]} == {None}


# -- Correct

def test_correct_adds_the_id_to_the_reviewed_list_and_undo_takes_it_out(world, live):
    entry_id = world.ids["session"]
    status, body = send(live, "POST", f"/api/memory/{entry_id}/reviewed")
    assert status == 200 and body == {"id": entry_id, "reviewed": True}
    assert json.loads(reviewed_file(live).read_text()) == [entry_id]
    assert ("memory", entry_id) not in keys(review(live))
    rows = {e["id"]: e for e in get(live, "/api/memory?limit=0")[1]["entries"]}
    assert rows[entry_id]["needs_review"] is False and rows[world.ids["beta"]]["needs_review"] is True
    assert rows[world.ids["user"]]["needs_review"] is False and rows[world.ids["user"]]["source"] == "user"
    assert get(live, f"/api/memory/{entry_id}")[1]["entry"]["needs_review"] is False
    # twice is still once
    assert send(live, "POST", f"/api/memory/{entry_id}/reviewed")[0] == 200
    send(live, "POST", f"/api/memory/{world.ids['beta']}/reviewed")
    assert json.loads(reviewed_file(live).read_text()) == sorted([entry_id, world.ids["beta"]])
    status, body = send(live, "DELETE", f"/api/memory/{entry_id}/reviewed")
    assert status == 200 and body == {"id": entry_id, "reviewed": False}
    assert json.loads(reviewed_file(live).read_text()) == [world.ids["beta"]]
    assert ("memory", entry_id) in keys(review(live))
    assert get(live, f"/api/memory/{entry_id}")[1]["entry"]["needs_review"] is True
    # the memory itself is never touched
    assert row(world.mdb, entry_id)["is_active"] == 1 and row(world.mdb, entry_id)["access_count"] == 0


def test_correct_by_an_old_whole_number_id_writes_the_stored_text_id(world, live):
    entry_id = world.ids["session"]
    set_old_id(world.mdb, entry_id, 471)
    for given in ("471", "%23471", entry_id.lower()):
        status, body = send(live, "POST", f"/api/memory/{given}/reviewed")
        assert status == 200 and body == {"id": entry_id, "reviewed": True}, given
        assert json.loads(reviewed_file(live).read_text()) == [entry_id]
    status, body = send(live, "DELETE", "/api/memory/471/reviewed")
    assert status == 200 and body == {"id": entry_id, "reviewed": False}
    assert json.loads(reviewed_file(live).read_text()) == []


def test_a_whole_number_id_from_before_the_text_ids_still_counts_as_reviewed(world, live):
    """data/memory-reviewed.json written before SIMP-D1-180 holds whole numbers: the entry whose old_id
    it is stays out of Needs review, the file is not rewritten by a read, and Undo takes the old id out."""
    entry_id = world.ids["session"]
    set_old_id(world.mdb, entry_id, 471)
    live.data_dir.mkdir(parents=True, exist_ok=True)
    reviewed_file(live).write_text("[3, 471]\n")
    assert ("memory", entry_id) not in keys(review(live))
    assert get(live, f"/api/memory/{entry_id}")[1]["entry"]["needs_review"] is False
    assert reviewed_file(live).read_text() == "[3, 471]\n"
    send(live, "POST", f"/api/memory/{world.ids['beta']}/reviewed")
    assert json.loads(reviewed_file(live).read_text()) == [3, 471, world.ids["beta"]]   # numbers first
    status, body = send(live, "DELETE", f"/api/memory/{entry_id}/reviewed")
    assert status == 200 and body == {"id": entry_id, "reviewed": False}
    assert json.loads(reviewed_file(live).read_text()) == [3, world.ids["beta"]]
    assert ("memory", entry_id) in keys(review(live))


def add_as_machine(world, monkeypatch, machine: str, content: str, scope: str) -> str:
    """An entry minted on another computer (`-M-<machine>-`), by the brain's own add_entry with that
    machine id; this computer's (T9) is back afterwards."""
    pr = sys.modules["project_resolver"]
    monkeypatch.setattr(pr, "_machine_cache", machine)
    try:
        return add(world.mdb, content, scope)
    finally:
        monkeypatch.setattr(pr, "_machine_cache", ...)


def test_an_old_number_marks_this_computers_memory_not_another_computers_with_the_same_number(world, live, monkeypatch,
                                                                                              memory_layout):
    """A store shared through git can hold another computer's row with the same old_id: the whole number
    in this computer's reviewed list marks this computer's own memory only (SIMP-D1-180 review, F1)."""
    if memory_layout == "combined":
        pytest.skip("one file keeps old_id unique: the case needs two stores")
    own = world.ids["inferred"]                    # simplex_mind's store, minted on T9
    other = add_as_machine(world, monkeypatch, "L1", "the other computer numbered this one 471 before the text ids",
                           "alpha")
    assert "-M-T9-" in own and "-M-L1-" in other
    set_old_id(world.mdb, own, 471)
    set_old_id(world.mdb, other, 471)
    live.data_dir.mkdir(parents=True, exist_ok=True)
    reviewed_file(live).write_text("[471]\n")
    listed = keys(review(live))
    assert ("memory", own) not in listed and ("memory", other) in listed
    rows = {e["id"]: e for e in get(live, "/api/memory?limit=0")[1]["entries"]}
    assert rows[own]["needs_review"] is False and rows[other]["needs_review"] is True
    # Undo on the other computer's memory never drops the number that marks this computer's own
    assert send(live, "DELETE", f"/api/memory/{other}/reviewed")[1] == {"id": other, "reviewed": False}
    assert json.loads(reviewed_file(live).read_text()) == [471]
    assert send(live, "DELETE", f"/api/memory/{own}/reviewed")[1] == {"id": own, "reviewed": False}
    assert json.loads(reviewed_file(live).read_text()) == []


def test_an_old_number_with_no_row_of_this_computer_marks_the_other_computers(world, live, monkeypatch):
    other = add_as_machine(world, monkeypatch, "L1", "only the other computer has a memory numbered 472 before",
                           "beta")
    set_old_id(world.mdb, other, 472)
    live.data_dir.mkdir(parents=True, exist_ok=True)
    reviewed_file(live).write_text("[472]\n")
    assert ("memory", other) not in keys(review(live))
    assert send(live, "DELETE", f"/api/memory/{other}/reviewed")[0] == 200
    assert json.loads(reviewed_file(live).read_text()) == []


class _BusyOnOldIds:
    """A connection whose old_id query fails as a store busy past its timeout does."""

    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, *args):
        if "old_id IN" in sql:
            raise sqlite3.OperationalError("database is locked")
        return self.conn.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self.conn, name)


class BusySqlite:
    """sqlite3 as routes/memory.py sees it, with every store busy for the old_id query (review F7)."""
    OperationalError = sqlite3.OperationalError
    Row = sqlite3.Row

    @staticmethod
    def connect(*args, **kwargs):
        return _BusyOnOldIds(sqlite3.connect(*args, **kwargs))


def test_a_store_busy_past_its_timeout_is_a_500_never_a_mark_on_the_wrong_memory(world, live, monkeypatch):
    own = world.ids["session"]
    set_old_id(world.mdb, own, 471)
    live.data_dir.mkdir(parents=True, exist_ok=True)
    reviewed_file(live).write_text("[471]\n")
    monkeypatch.setattr(memory_routes, "sqlite3", BusySqlite)
    status, body = get(live, "/api/memory/review")
    assert status == 500 and "database is locked" in body["error"], body
    status, body = send(live, "DELETE", f"/api/memory/{own}/reviewed")
    assert status == 500 and "database is locked" in body["error"], body
    assert reviewed_file(live).read_text() == "[471]\n"     # nothing said "reviewed: false" while the mark stayed


def test_a_store_with_no_old_id_column_has_no_old_numbers(tmp_path, monkeypatch, world):
    # a store never migrated to text ids: skipped, not an error
    old = tmp_path / "old.db"
    con = sqlite3.connect(old)
    con.execute("CREATE TABLE memory_entries (id INTEGER PRIMARY KEY, content TEXT)")
    con.commit()
    con.close()
    monkeypatch.setattr(world.mdb, "store_files", lambda: [old])
    assert memory_routes.old_id_rows([471]) == []


def test_marked_prefers_this_machines_rows_and_falls_back_to_any():
    rows = [("ALPH-M-L1-005", 471), ("SIMP-M-D1-471", 471), ("BETA-M-L1-009", 12)]
    assert memory_reviewed.marked({471, 12, "SIMP-M-D1-001"}, rows, "D1") == {"SIMP-M-D1-471", "BETA-M-L1-009",
                                                                             "SIMP-M-D1-001"}
    assert memory_reviewed.marked({471}, rows, "L3") == {"ALPH-M-L1-005", "SIMP-M-D1-471"}
    assert memory_reviewed.machine_of("ALPH-M-LAPTOP_1-005") == "LAPTOP_1"
    assert memory_reviewed.machine_of("ALPH-M-D-1-005") == "D-1"
    assert memory_reviewed.machine_of("not an id") is None


@pytest.mark.parametrize("entry_id", ["SIMP-M-LAPTOP_1-001", "ALPHX-M-D 1-1000", "MEM-M-L1-042", "USER-M-Ü1-007"])
def test_every_id_the_brain_can_mint_is_kept_in_the_reviewed_file(tmp_path, entry_id):
    # memory_db._mint_id: <PREFIX A-Z0-9>-M-<projects.yaml machine, upper-cased, any characters>-<3+ digits>
    assert memory_reviewed.mark(tmp_path, entry_id)
    assert memory_reviewed.load(tmp_path) == {entry_id}


def test_the_reviewed_file_holds_ids_only(world, live):
    send(live, "POST", f"/api/memory/{world.ids['inferred']}/reviewed")
    text = reviewed_file(live).read_text()
    assert text == json.dumps([world.ids["inferred"]]) + "\n"
    assert "vite" not in text
    assert (reviewed_file(live).stat().st_mode & 0o777) == 0o600


@pytest.mark.parametrize("method", ["POST", "DELETE"])
@pytest.mark.parametrize("raw", ["99999", "abc"])
def test_marking_an_unknown_id_is_404_and_writes_nothing(world, live, method, raw):
    status, body = send(live, method, f"/api/memory/{raw}/reviewed")
    assert status == 404, body
    assert not reviewed_file(live).exists()


# -- Fix it

def test_fix_it_supersedes_the_entry_in_its_own_scope_through_write_to_memory(world, live, monkeypatch):
    calls = []
    real = world.mw.write_to_memory

    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real(*args, **kwargs)
    monkeypatch.setattr(world.mw, "write_to_memory", spy)
    old_id = world.ids["beta"]   # a beta entry, while the brain's own branch makes alpha the active project
    status, body = send(live, "POST", f"/api/memory/{old_id}/correct",
                        {"content": "  beta deploys from its own branch every thursday morning  "})
    assert status == 200, body
    new = body["entry"]
    assert body["superseded"] == old_id
    assert calls[0][0] == ("beta deploys from its own branch every thursday morning",)
    assert calls[0][1]["scope"] == "beta" and calls[0][1]["supersedes"] == old_id and calls[0][1]["source"] == "user"
    stored = row(world.mdb, new["id"])
    assert stored["scope"] == "beta" and stored["source"] == "user" and stored["type"] == "event"
    assert stored["importance"] == 6 and stored["is_active"] == 1
    assert f"supersedes {old_id}" in stored["context"]
    assert row(world.mdb, old_id)["superseded_by"] == new["id"] and row(world.mdb, old_id)["is_active"] == 0
    # the correction is the user's: neither it nor the old entry is in Needs review
    assert ("memory", old_id) not in keys(review(live)) and ("memory", new["id"]) not in keys(review(live))
    # the brain's daily log line went to the tmp brain
    assert any("thursday morning" in f.read_text() for f in world.logs.glob("*.md"))


def test_fix_it_takes_a_type_and_an_importance(world, live):
    status, body = send(live, "POST", f"/api/memory/{world.ids['session']}/correct",
                        {"content": "alpha keeps its checklists under testing in dated day folders", "type": "decision",
                         "importance": 8})
    assert status == 200, body
    stored = row(world.mdb, body["entry"]["id"])
    assert (stored["type"], stored["importance"], stored["scope"]) == ("decision", 8, "alpha")


def test_fix_it_with_unchanged_text_is_the_brains_duplicate_refusal_409(world, live):
    old_id = world.ids["session"]
    before = count(world.mdb)
    status, body = send(live, "POST", f"/api/memory/{old_id}/correct",
                        {"content": "alpha keeps its checklists under testing in day folders"})
    assert status == 409 and "Duplicate content already exists" in body["error"] and old_id in body["error"]
    assert "#" not in body["error"]
    assert count(world.mdb) == before and row(world.mdb, old_id)["is_active"] == 1


@pytest.mark.parametrize("label, text", [("retired", "is inactive (retired)"), ("old", "is already superseded")])
def test_fix_it_on_an_entry_no_longer_active_is_409_with_the_brains_text(world, live, label, text):
    before = count(world.mdb)
    status, body = send(live, "POST", f"/api/memory/{world.ids[label]}/correct", {"content": "something else entirely new here"})
    assert status == 409 and text in body["error"], body
    assert count(world.mdb) == before


@pytest.mark.parametrize("body", [None, ["x"], {}, {"content": "  "}, {"content": 3},
                                  {"content": "x y", "type": "note"}, {"content": "x y", "importance": 11},
                                  {"content": "x y", "importance": True}])
def test_fix_it_with_a_bad_body_is_400_and_writes_nothing(world, live, body):
    before = count(world.mdb)
    status, answer = send(live, "POST", f"/api/memory/{world.ids['session']}/correct", body)
    assert status == 400, answer
    assert count(world.mdb) == before


def test_fix_it_on_an_unknown_id_is_404(world, live):
    assert send(live, "POST", "/api/memory/99999/correct", {"content": "anything at all"})[0] == 404


# -- New memory

def test_new_memory_writes_with_the_scope_given_never_the_active_project(world, live, monkeypatch):
    calls = []
    real = world.mw.write_to_memory
    monkeypatch.setattr(world.mw, "write_to_memory", lambda *a, **k: calls.append(k) or real(*a, **k))
    status, body = send(live, "POST", "/api/memory",
                        {"content": "a rule of the user's about the screenshot hotkey on every machine", "type": "fact",
                         "scope": "you", "importance": 7})
    assert status == 201, body
    stored = row(world.mdb, body["entry"]["id"])
    # the tmp brain's branch makes alpha the active project: a scope left to the brain would be alpha
    assert stored["scope"] == "you" and calls[0]["scope"] == "you"
    assert (stored["type"], stored["importance"], stored["source"]) == ("fact", 7, "user")
    status, body = send(live, "POST", "/api/memory",
                        {"content": "beta's staging database is rebuilt every night at two", "type": "event", "scope": "beta"})
    assert status == 201, body
    stored = row(world.mdb, body["entry"]["id"])
    assert stored["scope"] == "beta" and stored["importance"] == common.memory_recall().MIN_IMPORTANCE == 6
    # the user's own entries are not in Needs review
    assert ("memory", body["entry"]["id"]) not in keys(review(live))


def test_new_memory_scoped_to_the_brain_itself_is_written_simplex_mind(world, live):
    # SIMP-D1-180: the brain's own memories are the scope simplex_mind, a project like any other
    status, body = send(live, "POST", "/api/memory",
                        {"content": "the brain keeps its hooks registered in one settings file", "type": "fact",
                         "scope": "simplex_mind"})
    assert status == 201, body
    assert body["entry"]["id"].startswith("SIMP-M-")
    assert row(world.mdb, body["entry"]["id"])["scope"] == "simplex_mind" and body["entry"]["scope"] == "simplex_mind"


def test_fix_it_on_an_entry_scoped_to_the_brain_itself_writes_the_correction_simplex_mind(world, live):
    old_id = add(world.mdb, "an entry once filed under the brain's own name for the hooks", "simplex_mind")
    status, body = send(live, "POST", f"/api/memory/{old_id}/correct",
                        {"content": "an entry once filed under the brain's own name for its hook files"})
    assert status == 200, body
    assert row(world.mdb, body["entry"]["id"])["scope"] == "simplex_mind"
    assert row(world.mdb, old_id)["superseded_by"] == body["entry"]["id"]


def test_fix_it_by_an_old_whole_number_id_supersedes_the_entry_it_names(world, live):
    old_id = world.ids["beta"]
    set_old_id(world.mdb, old_id, 471)
    status, body = send(live, "POST", "/api/memory/471/correct", {"content": "beta deploys on monday mornings now"})
    assert status == 200, body
    assert body["superseded"] == old_id
    assert row(world.mdb, old_id)["superseded_by"] == body["entry"]["id"]


def test_new_memory_default_importance_is_recalls_floor_read_from_the_brain(world, live, monkeypatch):
    monkeypatch.setattr(common.memory_recall(), "MIN_IMPORTANCE", 7)
    status, body = send(live, "POST", "/api/memory",
                        {"content": "gamma's nightly export lands in the shared folder at three", "type": "fact", "scope": "simplex_mind"})
    assert status == 201, body
    assert row(world.mdb, body["entry"]["id"])["importance"] == 7
    # the list hands the same floor to the New memory dialog
    assert review(live)["recall_limits"] == {"min_importance": 7, "event_max_age_days": common.memory_recall().EVENT_MAX_AGE_DAYS}


def test_new_memory_near_duplicate_and_exact_duplicate_are_409_with_the_brains_text(world, live):
    before = count(world.mdb)
    status, body = send(live, "POST", "/api/memory",
                        {"content": "alpha keeps its checklists under testing in day folders always", "type": "fact",
                         "scope": "alpha"})
    assert status == 409 and body["error"].startswith(f"Refused: near-duplicate of {world.ids['session']}"), body
    # the text of a retired entry of the same scope: the near-duplicate guard reads active entries only, the
    # insert finds the exact text (in the store of that scope, in the split layout), and write_to_memory
    # still says success: True
    status, body = send(live, "POST", "/api/memory",
                        {"content": "an entry that was retired before the review started", "type": "fact",
                         "scope": "simplex_mind"})
    assert status == 409 and body["error"] == f"Duplicate content already exists: {world.ids['retired']}", body
    assert count(world.mdb) == before


@pytest.mark.parametrize("body, status", [
    ({"content": "x y z", "type": "fact"}, 400),
    ({"content": "x y z", "type": "fact", "scope": ""}, 400),
    ({"content": "x y z", "type": "fact", "scope": "nope"}, 404),
    ({"content": "x y z", "type": "fact", "scope": "global"}, 404),   # gone since SIMP-D1-180
    ({"content": "x y z", "type": "fact", "scope": 3}, 400),
    ({"content": "x y z", "type": "kind", "scope": "you"}, 400),
    ({"content": "", "type": "fact", "scope": "you"}, 400),
    ({"content": "x y z", "type": "fact", "scope": "you", "importance": 0}, 400),
    (None, 400),
])
def test_new_memory_refuses_a_bad_body_and_writes_nothing(world, live, body, status):
    before = count(world.mdb)
    got, answer = send(live, "POST", "/api/memory", body)
    assert got == status, answer
    assert count(world.mdb) == before


# -- distiller candidates

def test_approve_runs_the_distillers_resolve_and_marks_the_new_entry_reviewed(world, live, monkeypatch, capsys):
    calls = []
    real = world.distiller.resolve
    monkeypatch.setattr(world.distiller, "resolve", lambda a, r: calls.append((a, r)) or real(a, r))
    status, body = send(live, "POST", "/api/memory/candidates/c0ffee01/approve")
    assert status == 200, body
    assert calls == [(["c0ffee01"], [])]
    memory_id = body["memory_id"]
    stored = row(world.mdb, memory_id)
    assert stored["provenance"] == "distiller" and stored["scope"] == "alpha" and stored["source"] == "inferred"
    assert "distilled from session 5e55107a-aaaa-bbbb-cccc-000000000001" in stored["context"]
    state = json.loads(world.state.read_text())
    assert [c["id"] for c in state["pending"]] == ["c0ffee02"]
    assert state["applied"][0]["id"] == "c0ffee01" and state["applied"][0]["memory_id"] == memory_id
    assert json.loads(reviewed_file(live).read_text()) == [memory_id]
    after = keys(review(live))
    assert ("candidate", "c0ffee01") not in after and ("memory", memory_id) not in after
    # what resolve() printed was captured, not written to the server's output
    assert "APPROVE" not in capsys.readouterr().out


def test_reject_runs_resolve_and_writes_no_memory(world, live, monkeypatch):
    calls = []
    real = world.distiller.resolve
    monkeypatch.setattr(world.distiller, "resolve", lambda a, r: calls.append((a, r)) or real(a, r))
    before = count(world.mdb)
    status, body = send(live, "POST", "/api/memory/candidates/c0ffee02/reject")
    assert status == 200 and body == {"id": "c0ffee02"}
    assert calls == [([], ["c0ffee02"])]
    state = json.loads(world.state.read_text())
    assert [c["id"] for c in state["pending"]] == ["c0ffee01"] and state["rejected"][0]["id"] == "c0ffee02"
    assert count(world.mdb) == before


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_a_candidate_not_pending_is_404_and_resolve_is_not_called(world, live, monkeypatch, action):
    monkeypatch.setattr(world.distiller, "resolve", lambda a, r: pytest.fail("resolve called"))
    status, body = send(live, "POST", f"/api/memory/candidates/deadbeef/{action}")
    assert status == 404 and "not pending" in body["error"]


def test_approve_refused_by_the_brain_is_409_with_its_error_and_the_candidate_stays(world, live):
    dup = dict(CANDIDATES[1], id="c0ffee03", content="an entry that was retired before the review started")
    world.state.write_text(json.dumps({"pending": [dup], "applied": [], "rejected": []}))
    before = count(world.mdb)
    status, body = send(live, "POST", "/api/memory/candidates/c0ffee03/approve")
    assert status == 409 and body["error"] == "ERROR: c0ffee03: Duplicate content already exists", body
    assert count(world.mdb) == before
    assert [c["id"] for c in json.loads(world.state.read_text())["pending"]] == ["c0ffee03"]
    assert not reviewed_file(live).exists()


def test_approve_refused_for_its_date_is_409_with_the_brains_text(world, live, monkeypatch):
    # SIMP-D1-106: add_entry refuses the session date resolve() passes; the dashboard shows the brain's own words
    refusal = "Invalid authored_at: unrecognised date '2026-10-17T16:09:01.219Z' — use YYYY-MM-DD or YYYY-MM-DD HH:MM:SS"
    monkeypatch.setattr(world.distiller, "add_entry", lambda **k: {"success": False, "error": refusal})
    status, body = send(live, "POST", "/api/memory/candidates/c0ffee01/approve")
    assert status == 409 and body["error"] == "ERROR: c0ffee01: " + refusal, body
    assert "c0ffee01" in [c["id"] for c in json.loads(world.state.read_text())["pending"]]
    assert not reviewed_file(live).exists()


def test_the_candidate_actions_never_run_claude(world, live, monkeypatch):
    monkeypatch.setattr(world.distiller, "call_claude", lambda *a, **k: pytest.fail("claude called"))
    monkeypatch.setattr(world.distiller, "distill", lambda *a, **k: pytest.fail("distill called"))
    review(live)
    assert send(live, "POST", "/api/memory/candidates/c0ffee02/reject")[0] == 200
    assert send(live, "POST", "/api/memory/candidates/c0ffee01/approve")[0] == 200


# -- what recall does with an entry (ruling memory #409)

def days_ago(n: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=n)).strftime("%Y-%m-%d %H:%M:%S")


def old_event(world) -> str:
    res = world.mdb.add_entry("gamma release went out on the old pipeline that month", entry_type="event", importance=8,
                              scope="simplex_mind", source="session", authored_at=days_ago(30))
    assert res["success"], res
    return res["entry"]["id"]


def seed_session(session_id: str, first: str) -> None:
    conv = sys.modules["conversation.conversation_db"]
    conn = conv.get_connection()
    try:
        conv.upsert_session(conn, session_id, first_message_at=first, last_message_at=first)
        conn.commit()
    finally:
        conn.close()


def test_each_memory_item_says_what_recall_does_with_it_by_recalls_own_rules(world, live):
    old = old_event(world)
    recall = common.memory_recall()
    body = review(live)
    by = {i["id"]: i for i in body["items"] if i["kind"] == "memory"}
    ids = world.ids
    assert by[ids["session"]]["recall"] == "eligible"             # importance 7, a fact
    assert by[ids["beta"]]["recall"] == "eligible"                # importance 6, an event written today
    assert by[ids["inferred"]]["recall"] == "below_importance"    # importance 5
    assert by[old]["recall"] == "old_event"                       # importance 8, an event decided 30 days ago
    limits = {"min_importance": recall.MIN_IMPORTANCE, "event_max_age_days": recall.EVENT_MAX_AGE_DAYS}
    assert all(i["recall_limits"] == limits for i in body["items"])


def test_the_detail_says_the_same_for_each_state(world, live):
    old = old_event(world)
    for entry_id, state in ((world.ids["session"], "eligible"), (world.ids["inferred"], "below_importance"), (old, "old_event")):
        status, body = get(live, f"/api/memory/{entry_id}")
        assert status == 200 and body["entry"]["recall"] == state, (entry_id, body["entry"].get("recall"))


def test_an_archived_entry_is_judged_as_it_would_stand_once_restored(world, live):
    status, body = get(live, f"/api/memory/{world.ids['retired']}")
    assert status == 200 and body["entry"]["is_active"] == 0
    assert body["entry"]["recall"] == "below_importance"          # importance 5: the Restore line reads this


def test_the_judgment_reads_recalls_constants_from_the_brain_never_a_copy(world, live, monkeypatch):
    recall = common.memory_recall()
    monkeypatch.setattr(recall, "MIN_IMPORTANCE", 8)
    monkeypatch.setattr(recall, "EVENT_MAX_AGE_DAYS", 400)
    old = old_event(world)
    by = {i["id"]: i for i in review(live)["items"] if i["kind"] == "memory"}
    assert by[world.ids["session"]]["recall"] == "below_importance"   # importance 7 under a floor of 8
    assert by[old]["recall"] == "eligible"                            # 30 days old under a limit of 400
    assert by[old]["recall_limits"] == {"min_importance": 8, "event_max_age_days": 400}


def test_a_candidate_is_judged_as_the_entry_its_approval_would_write(world, live):
    old_sid, fresh_sid = "5e55107a-aaaa-bbbb-cccc-0000000000e1", "5e55107a-aaaa-bbbb-cccc-0000000000e2"
    seed_session(old_sid, (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%S.123Z"))
    seed_session(fresh_sid, (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S.123Z"))
    events = [dict(CANDIDATES[0], id="c0ffee0a", type="event", session_id=old_sid, content="an event from an old session"),
              dict(CANDIDATES[0], id="c0ffee0b", type="event", session_id=fresh_sid, content="an event from a fresh session"),
              dict(CANDIDATES[0], id="c0ffee0c", type="event", session_id="5e55107a-not-on-record", content="an event, session gone")]
    world.state.write_text(json.dumps({"pending": [*CANDIDATES, *events], "applied": [], "rejected": []}))
    by = {i["id"]: i["recall"] for i in review(live)["items"] if i["kind"] == "candidate"}
    assert by == {"c0ffee01": "eligible",            # importance 7, a decision
                  "c0ffee02": "below_importance",    # importance 4
                  "c0ffee0a": "old_event",           # dated by its session, 30 days ago (distiller.resolve)
                  "c0ffee0b": "eligible",            # its session, 2 days ago
                  "c0ffee0c": "eligible"}            # no session on record: resolve dates it now


def test_a_resolve_captures_only_its_own_threads_output(world, live, monkeypatch, capsys):
    def resolve(approve, reject):
        print("ERROR: from resolve")
        other = threading.Thread(target=lambda: print("another request thread printed this"))
        other.start()
        other.join()
        return 1

    monkeypatch.setattr(world.distiller, "resolve", resolve)
    stdout = sys.stdout
    status, body = send(live, "POST", "/api/memory/candidates/c0ffee01/approve")
    assert status == 409 and body["error"] == "ERROR: from resolve"
    out = capsys.readouterr().out
    assert "another request thread printed this" in out and "from resolve" not in out
    assert sys.stdout is stdout


# -- every write: the token and the Origin

WRITES = [("POST", "/api/memory/{id}/reviewed", None), ("DELETE", "/api/memory/{id}/reviewed", None),
          ("POST", "/api/memory/{id}/correct", {"content": "a corrected wording of it"}),
          ("POST", "/api/memory", {"content": "a new entry", "type": "fact", "scope": "you"}),
          ("POST", "/api/memory/candidates/c0ffee01/approve", None),
          ("POST", "/api/memory/candidates/c0ffee02/reject", None)]


@pytest.mark.parametrize("method, path, body", WRITES)
def test_every_write_needs_the_token_and_a_matching_origin(world, live, method, path, body):
    path = path.format(id=world.ids["session"])
    before_state, before_rows = world.state.read_bytes(), count(world.mdb)
    data = None if body is None else json.dumps(body).encode()
    res = live.request(method, path, body=data, headers={"Content-Type": "application/json"}, token=False)
    assert res.status == 401
    res = live.request(method, path, body=data, headers={"Content-Type": "application/json", "Origin": "http://evil.example"})
    assert res.status == 403
    assert world.state.read_bytes() == before_state and count(world.mdb) == before_rows
    assert not reviewed_file(live).exists()
    res = live.request(method, path, body=data,
                       headers={"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{live.port}"})
    assert res.status in (200, 201), res.text
