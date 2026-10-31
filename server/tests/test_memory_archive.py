"""Archive and restore a memory (DASH-D1-012) against a temporary brain: POST /api/memory/:id/retire
and /restore go through memory_db.retire_entry() and restore_entry(), and /api/memory?archived=1
lists the retired entries.

The world is built with the brain's own functions inside tmp_brain (conftest.py), in both memory
layouts (memory_layout: the combined file, or one store per scope); every check of the stored row
reads the file that holds it read-only.
"""

import json
import sqlite3
import textwrap
from dataclasses import dataclass

import pytest

from server.routes import memory as memory_routes


@dataclass
class Mem:
    mdb: object
    ids: dict           # label -> memory id


@pytest.fixture
def mem(tmp_brain, tmp_path, memory_layout) -> Mem:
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

    def add(content, scope, importance=6, entry_type="fact"):
        res = mdb.add_entry(content, entry_type=entry_type, importance=importance, scope=scope)
        assert res["success"], res
        return res["id"] if "id" in res else res["entry"]["id"]

    ids = {
        "brain": add("simplex_mind fact about the archive button in the dashboard", "simplex_mind", 9),
        "you": add("the user wants a reason written on every retire", "you", 8),
        "alpha": add("alpha decision about the memory screen layout", "alpha", 7, "decision"),
        "beta": add("beta fact about deployment of the beta service", "beta", 5),
        "old": add("old wording of the token rule for the server", "simplex_mind"),
    }
    res = mdb.supersede_entry(ids["old"], content="new wording of the token rule for the server",
                              entry_type="fact", importance=6, scope="simplex_mind")
    assert res["success"], res
    ids["new"] = res["id"] if "id" in res else res["entry"]["id"]
    return Mem(mdb, ids)


def row(mem: Mem, entry_id: str) -> dict:
    """The stored row, read read-only from the file that holds it (memory_db.locate_entry: the combined
    file, or the entry's store)."""
    store = mem.mdb.locate_entry(entry_id)["store"]
    con = sqlite3.connect(f"file:{store.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return dict(con.execute("SELECT * FROM memory_entries WHERE id = ?", (entry_id,)).fetchone())
    finally:
        con.close()


def post(live, path: str, body=None, headers: dict | None = None):
    data = None if body is None else json.dumps(body).encode()
    res = live.request("POST", path, body=data, headers={"Content-Type": "application/json", **(headers or {})})
    return res.status, json.loads(res.body) if res.body.startswith(b"{") else res.text


def get(live, path: str):
    res = live.request("GET", path)
    return res.status, json.loads(res.body)


def ids(body) -> list:
    return [e["id"] for e in body["entries"]]


def test_retire_through_the_route_sets_is_active_0_with_the_reason_and_leaves_the_list(mem, live):
    entry_id = mem.ids["brain"]
    assert entry_id in ids(get(live, "/api/memory")[1])
    status, body = post(live, f"/api/memory/{entry_id}/retire", {"reason": "  no longer needed  "})
    assert status == 200, body
    assert body["entry"]["id"] == entry_id and body["entry"]["is_active"] == 0
    assert body["entry"]["retired_reason"] == "no longer needed"
    assert len(body["entry"]["retired_at"]) == 10
    stored = row(mem, entry_id)
    assert stored["is_active"] == 0 and stored["expires_at"] is not None
    assert stored["context"].endswith(f"retired {body['entry']['retired_at']}: no longer needed")
    assert entry_id not in ids(get(live, "/api/memory")[1])
    assert entry_id not in ids(get(live, "/api/memory?q=archive+button")[1])   # the search path too
    status, detail = get(live, f"/api/memory/{entry_id}")
    assert status == 200 and detail["entry"]["retired_reason"] == "no longer needed"


def test_restore_brings_it_back(mem, live):
    entry_id = mem.ids["alpha"]
    assert post(live, f"/api/memory/{entry_id}/retire", {"reason": "try"})[0] == 200
    status, body = post(live, f"/api/memory/{entry_id}/restore", {"reason": "it still holds"})
    assert status == 200, body
    assert body["entry"]["is_active"] == 1 and "retired_at" not in body["entry"]
    stored = row(mem, entry_id)
    assert stored["is_active"] == 1 and stored["expires_at"] is None
    assert stored["context"].endswith(": it still holds") and "restored " in stored["context"]
    assert entry_id in ids(get(live, "/api/memory")[1])
    assert entry_id not in ids(get(live, "/api/memory?archived=1")[1])


def test_retire_and_restore_by_an_old_whole_number_id_answer_the_stored_text_id(mem, live):
    entry_id = mem.ids["alpha"]
    con = sqlite3.connect(mem.mdb.locate_entry(entry_id)["store"])   # test rig only: its id before the text ids
    con.execute("UPDATE memory_entries SET old_id = 471 WHERE id = ?", (entry_id,))
    con.commit()
    con.close()
    status, body = post(live, "/api/memory/%23471/retire", {"reason": "by its old id"})
    assert status == 200 and body["entry"]["id"] == entry_id, body
    assert row(mem, entry_id)["is_active"] == 0
    assert entry_id in ids(get(live, "/api/memory?archived=1")[1])
    status, body = post(live, "/api/memory/471/restore", {})
    assert status == 200 and body["entry"]["id"] == entry_id and row(mem, entry_id)["is_active"] == 1
    status, body = post(live, f"/api/memory/{entry_id.lower()}/retire", {})
    assert status == 200 and body["entry"]["id"] == entry_id


@pytest.mark.parametrize("body", [None, {}, {"reason": ""}, {"reason": "   "}, {"reason": None}])
def test_the_default_reasons_are_used_when_none_is_given(mem, live, body):
    entry_id = mem.ids["beta"]
    status, answer = post(live, f"/api/memory/{entry_id}/retire", body)
    assert status == 200, answer
    assert row(mem, entry_id)["context"].endswith(": " + memory_routes.RETIRE_REASON)
    assert answer["entry"]["retired_reason"] == "archived by the user in the dashboard"
    status, answer = post(live, f"/api/memory/{entry_id}/restore", body)
    assert status == 200, answer
    assert row(mem, entry_id)["context"].endswith(": restored by the user in the dashboard")


def test_a_reason_that_is_not_text_or_a_body_that_is_not_an_object_is_400_and_writes_nothing(mem, live):
    entry_id = mem.ids["beta"]
    assert post(live, f"/api/memory/{entry_id}/retire", {"reason": 3})[0] == 400
    assert post(live, f"/api/memory/{entry_id}/retire", ["x"])[0] == 400
    assert row(mem, entry_id)["is_active"] == 1


@pytest.mark.parametrize("raw", ["99999", "abc", "-1", "SIMP-M-T9-999", "%23999"])
def test_an_unknown_id_is_404(mem, live, raw):
    for action in ("retire", "restore"):
        status, body = post(live, f"/api/memory/{raw}/{action}", {})
        assert status == 404, (action, raw, body)
        assert "not found" in body["error"]


def test_409_for_retiring_an_archived_entry_and_for_restoring_a_superseded_one(mem, live):
    entry_id = mem.ids["brain"]
    assert post(live, f"/api/memory/{entry_id}/retire", {})[0] == 200
    before = row(mem, entry_id)
    status, body = post(live, f"/api/memory/{entry_id}/retire", {})
    assert (status, body) == (409, {"error": f"Memory entry {entry_id} is already inactive"})
    assert row(mem, entry_id) == before
    old, new = mem.ids["old"], mem.ids["new"]
    before = row(mem, old)
    status, body = post(live, f"/api/memory/{old}/restore", {})
    assert status == 409
    assert body["error"].startswith(f"Memory entry {old} was superseded by {new}")
    assert row(mem, old) == before
    # retiring the superseded one is refused too (it is already inactive), and so is restoring an active one
    assert post(live, f"/api/memory/{old}/retire", {})[0] == 409
    status, body = post(live, f"/api/memory/{new}/restore", {})
    assert (status, body) == (409, {"error": f"Memory entry {new} is already active"})


def test_archived_lists_retired_entries_and_not_superseded_ones(mem, live):
    g, y, a, b = mem.ids["brain"], mem.ids["you"], mem.ids["alpha"], mem.ids["beta"]
    assert get(live, "/api/memory?archived=1")[1] == {"entries": [], "total": 0}
    for entry_id in (g, y, a, b):
        assert post(live, f"/api/memory/{entry_id}/retire", {"reason": f"reason {entry_id}"})[0] == 200
    status, body = get(live, "/api/memory?archived=1&sort=importance")
    assert status == 200
    assert ids(body) == [g, y, a, b] and body["total"] == 4       # importance, then newest, as the list
    assert mem.ids["old"] not in ids(body)                         # superseded: inactive, not archived
    first = body["entries"][0]
    assert first["retired_reason"] == f"reason {g}" and len(first["retired_at"]) == 10
    assert set(first) == {"id", "type", "importance", "scope", "content", "tags", "created_at", "updated_at",
                          "superseded_by", "ticket_ids", "retired_at", "retired_reason", "source", "needs_review"}
    assert first["needs_review"] is False   # archived: never in Needs review (DASH-D1-034)
    # the same scope, type and search filters as the active list, and its paging
    assert ids(get(live, "/api/memory?archived=1&scope=alpha&sort=importance")[1]) == [y, a]
    assert ids(get(live, "/api/memory?archived=1&scope=simplex_mind&sort=importance")[1]) == [g, y]
    assert ids(get(live, "/api/memory?archived=1&scope=you")[1]) == [y]
    assert ids(get(live, "/api/memory?archived=1&scope=*&sort=importance")[1]) == [g, y, a, b]
    assert ids(get(live, "/api/memory?archived=1&type=decision")[1]) == [a]
    assert ids(get(live, "/api/memory?archived=1&q=DEPLOYMENT")[1]) == [b]
    _, body = get(live, "/api/memory?archived=1&limit=1&offset=1&sort=importance")
    assert ids(body) == [y] and body["total"] == 4
    assert get(live, "/api/memory?archived=1&scope=nope")[0] == 404
    # global, the name before SIMP-D1-180, reads as simplex_mind, as the brain reads it
    assert ids(get(live, "/api/memory?archived=1&scope=global&sort=importance")[1]) == [g, y]
    assert get(live, "/api/memory?archived=1&type=note")[0] == 400


def test_the_last_retire_note_gives_the_date_and_reason():
    ctx = "from a session; retired 2026-01-02: first; restored 2026-01-03: back; retired 2026-02-04: second; time"
    assert memory_routes.retirement({"context": ctx}) == {"retired_at": "2026-02-04", "retired_reason": "second; time"}
    assert memory_routes.retirement({"context": "retired 2026-01-02: only"})["retired_reason"] == "only"
    assert memory_routes.retirement({"context": None}) == {"retired_at": None, "retired_reason": None}


def test_a_foreign_origin_gets_403_and_writes_nothing(mem, live):
    entry_id = mem.ids["brain"]
    for action in ("retire", "restore"):
        status, _ = post(live, f"/api/memory/{entry_id}/{action}", {}, headers={"Origin": "http://evil.example"})
        assert status == 403, action
    assert row(mem, entry_id)["is_active"] == 1
    status, _ = post(live, f"/api/memory/{entry_id}/retire", {}, headers={"Origin": f"http://127.0.0.1:{live.port}"})
    assert status == 200


def test_the_archived_list_writes_no_access_bookkeeping(mem, live):
    """R-D3: the archived list and an archived entry's detail add no memory_access_log row, in any store."""
    assert post(live, f"/api/memory/{mem.ids['brain']}/retire", {})[0] == 200
    cons = [sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) for path in mem.mdb.store_files()]
    snap = lambda: [(con.execute("SELECT * FROM memory_access_log ORDER BY id").fetchall(),   # noqa: E731
                     con.execute("SELECT id, access_count, last_accessed FROM memory_entries ORDER BY id").fetchall())
                    for con in cons]
    try:
        before = snap()
        for path in ["/api/memory?archived=1", "/api/memory?archived=1&scope=alpha&q=fact",
                     f"/api/memory/{mem.ids['brain']}"]:
            assert live.request("GET", path).status == 200, path
        assert snap() == before
    finally:
        for con in cons:
            con.close()
