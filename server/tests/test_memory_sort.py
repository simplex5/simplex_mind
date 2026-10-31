"""The memory sorts (DASH-D1-021, DASH-D1-027) against a temporary brain: /api/memory sorts the whole
list, the search hits and the archived list on the server, then pages, so a sort orders every entry
and not one page.

Entries are made with the brain's own memory_db.add_entry, retire_entry and delete_entry inside
tmp_brain (conftest.py), in both memory layouts (memory_layout) and over three scopes, so in the split
layout every list merges three stores; only created_at, updated_at and a retire note's date are set by
hand (test rig), so every order below is known.
"""

import json
import sqlite3
import textwrap

import pytest

from server.routes import memory as memory_routes

# the scope of each label: three stores in the split layout
SCOPES = {"a": "simplex_mind", "b": "alpha", "c": "you", "d": "alpha", "e": "simplex_mind",
          "r1": "simplex_mind", "r2": "alpha", "r3": "you", "r4": "simplex_mind"}
# label: (created_at, updated_at, importance); `none` has no updated_at
ACTIVE = {
    "a": ("2026-01-01 10:00:00", "2026-03-01 10:00:00", 5),
    "b": ("2026-01-05 10:00:00", None, 9),
    "c": ("2026-01-03 10:00:00", "2026-02-01 10:00:00", 7),
    "d": ("2026-01-02 10:00:00", "2026-04-01 10:00:00", 9),
    "e": ("2026-01-04 10:00:00", "2026-01-04 10:00:00", 3),
}
# label: (retired date in the note or None, updated_at: the retire's own time)
ARCHIVED = {
    "r1": ("2026-05-01", "2026-05-01 08:00:00"),
    "r2": ("2026-06-01", "2026-06-01 08:00:00"),
    "r3": ("2026-05-01", "2026-05-01 20:00:00"),   # the same day as r1, later
    "r4": (None, "2026-07-01 08:00:00"),           # inactive without a retire note
}


@pytest.fixture
def sorted_world(tmp_brain, tmp_path, memory_layout):
    tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {tmp_path / "alpha"}
            ticket_prefix: ALPH
            branch: alpha-branch
    """))
    (tmp_path / "alpha").mkdir()
    m = tmp_brain.modules
    m["project_resolver"].load_projects(refresh=True)
    mdb = m["memory.memory_db"]

    def add(label, importance):
        res = mdb.add_entry(f"memory {label} about the sort", entry_type="fact", importance=importance,
                            scope=SCOPES[label])
        assert res["success"], res
        return res["id"] if "id" in res else res["entry"]["id"]

    ids = {label: add(label, imp) for label, (_, _, imp) in ACTIVE.items()}
    ids.update({label: add(label, 6) for label in ARCHIVED})
    for label in ("r1", "r2", "r3"):
        assert mdb.retire_entry(ids[label], "out of date")["success"]
    assert mdb.delete_entry(ids["r4"])["success"]
    for label, (created, updated, _) in ACTIVE.items():
        rig(mdb, ids[label], "created_at = ?, updated_at = ?", (created, updated))
    for label, (day, updated) in ARCHIVED.items():
        context = f"retired {day}: out of date" if day else None
        rig(mdb, ids[label], "created_at = ?, updated_at = ?, context = ?", ("2026-01-01 00:00:00", updated, context))
    return ids


def rig(mdb, entry_id: str, assignments: str, values: tuple) -> None:
    """Test rig only: known values on one entry, in the file that holds it."""
    con = sqlite3.connect(mdb.locate_entry(entry_id)["store"])
    try:
        con.execute(f"UPDATE memory_entries SET {assignments} WHERE id = ?", (*values, entry_id))
        con.commit()
    finally:
        con.close()


def get(live, path: str):
    res = live.request("GET", path)
    return res.status, json.loads(res.body)


def labels(ids: dict, body) -> list:
    by_id = {v: k for k, v in ids.items()}
    return [by_id[e["id"]] for e in body["entries"]]


@pytest.mark.parametrize("query, order", [
    ("", ["b", "e", "c", "d", "a"]),                                   # the default: created, newest first
    ("sort=created", ["b", "e", "c", "d", "a"]),
    ("sort=created&dir=desc", ["b", "e", "c", "d", "a"]),
    ("sort=created&dir=asc", ["a", "d", "c", "e", "b"]),
    ("sort=updated", ["d", "a", "c", "e", "b"]),                       # b has no updated_at: last
    ("sort=updated&dir=asc", ["e", "c", "a", "d", "b"]),               # and last this way too
    ("sort=importance", ["b", "d", "c", "a", "e"]),                    # list_entries' order: 9 (newest first), 7, 5, 3
    ("sort=importance&dir=asc", ["e", "a", "c", "d", "b"]),
])
def test_every_sort_and_direction_orders_the_active_list(sorted_world, live, query, order):
    status, body = get(live, "/api/memory?" + query)
    assert status == 200, body
    assert labels(sorted_world, body) == order and body["total"] == 5


def test_the_sort_orders_the_whole_list_not_one_page(sorted_world, live, monkeypatch):
    """Two rows a page, and two rows a list_entries call, so both the brain read and the answer are
    paged: the pages joined are the whole list in order. The brain's own first page is b, d
    (importance first); the newest-created first page is b, e."""
    monkeypatch.setattr(memory_routes, "LIMIT_MAX", 2)
    for query, order in [("sort=created", ["b", "e", "c", "d", "a"]), ("sort=updated&dir=asc", ["e", "c", "a", "d", "b"])]:
        pages = []
        for offset in (0, 2, 4):
            status, body = get(live, f"/api/memory?{query}&limit=2&offset={offset}")
            assert status == 200 and body["total"] == 5
            pages.append(labels(sorted_world, body))
        assert pages == [order[0:2], order[2:4], order[4:]], query


def test_search_results_sort_the_same_way_and_page(sorted_world, live):
    # every active entry says "about the sort"; the archived ones are not hits
    assert labels(sorted_world, get(live, "/api/memory?q=about+the+sort")[1]) == ["b", "e", "c", "d", "a"]
    assert labels(sorted_world, get(live, "/api/memory?q=SORT&sort=updated")[1]) == ["d", "a", "c", "e", "b"]
    assert labels(sorted_world, get(live, "/api/memory?q=sort&sort=importance&dir=asc")[1]) == ["e", "a", "c", "d", "b"]
    _, body = get(live, "/api/memory?q=sort&sort=created&dir=asc&limit=2&offset=2")
    assert labels(sorted_world, body) == ["c", "e"] and body["total"] == 5
    _, body = get(live, "/api/memory?q=memory+b+")
    assert labels(sorted_world, body) == ["b"] and body["total"] == 1


@pytest.mark.parametrize("query, order", [
    # the default: the archive date, newest first; the same day falls to the retire's own time; no note last
    ("", ["r2", "r3", "r1", "r4"]),
    ("sort=archived", ["r2", "r3", "r1", "r4"]),
    ("sort=archived&dir=asc", ["r1", "r3", "r2", "r4"]),               # no note: last this way too
    ("sort=updated", ["r4", "r2", "r3", "r1"]),
    ("sort=updated&dir=asc", ["r1", "r3", "r2", "r4"]),
])
def test_the_archived_list_sorts_by_the_archive_date_by_default(sorted_world, live, query, order):
    status, body = get(live, "/api/memory?archived=1&" + query)
    assert status == 200, body
    assert labels(sorted_world, body) == order and body["total"] == 4
    by_label = dict(zip(labels(sorted_world, body), body["entries"]))
    assert by_label["r4"]["retired_at"] is None and by_label["r2"]["retired_at"] == "2026-06-01"


# the archived entries' own created_at and importance, set for the two sorts below (they are made alike above)
# r2 and r3 tie on importance and r2 is created later though made first, so the tie goes by date created,
# not by id
ARCHIVED_FIELDS = {
    "r1": ("2026-01-03 10:00:00", 9),
    "r2": ("2026-01-05 10:00:00", 8),
    "r3": ("2026-01-04 10:00:00", 8),
    "r4": ("2026-01-02 10:00:00", 2),
}


@pytest.fixture
def archived_fields(sorted_world, tmp_brain):
    for label, (created, importance) in ARCHIVED_FIELDS.items():
        rig(tmp_brain.modules["memory.memory_db"], sorted_world[label], "created_at = ?, importance = ?",
            (created, importance))
    return sorted_world


def test_the_archived_list_sorts_by_date_created_both_ways(archived_fields, live):
    for query, order in [("sort=created", ["r2", "r3", "r1", "r4"]), ("sort=created&dir=asc", ["r4", "r1", "r3", "r2"])]:
        status, body = get(live, "/api/memory?archived=1&" + query)
        assert status == 200, body
        assert labels(archived_fields, body) == order and body["total"] == 4, query


def test_the_archived_list_sorts_by_importance_both_ways_ties_by_date_created(archived_fields, live):
    for query, order in [("sort=importance", ["r1", "r2", "r3", "r4"]), ("sort=importance&dir=asc", ["r4", "r3", "r2", "r1"])]:
        status, body = get(live, "/api/memory?archived=1&" + query)
        assert status == 200, body
        assert labels(archived_fields, body) == order and body["total"] == 4, query


def test_the_archived_sort_pages_over_the_whole_list(sorted_world, live, monkeypatch):
    monkeypatch.setattr(memory_routes, "LIMIT_MAX", 3)
    pages = [labels(sorted_world, get(live, f"/api/memory?archived=1&limit=3&offset={o}")[1]) for o in (0, 3)]
    assert pages == [["r2", "r3", "r1"], ["r4"]]


def test_list_rows_carry_updated_at(sorted_world, live):
    _, body = get(live, "/api/memory?sort=updated&limit=1")
    assert body["entries"][0]["updated_at"] == "2026-04-01 10:00:00"


@pytest.mark.parametrize("query, error", [
    ("sort=newest", "invalid sort 'newest': one of created, updated, importance"),
    ("sort=archived", "invalid sort 'archived': one of created, updated, importance"),   # the archived list's only
    ("archived=1&sort=name", "invalid sort 'name': one of archived, created, updated, importance"),
    ("dir=up", "invalid dir 'up': one of desc, asc"),
    ("sort=created&dir=DESC", "invalid dir 'DESC': one of desc, asc"),
])
def test_an_unknown_sort_or_direction_is_400(sorted_world, live, query, error):
    assert get(live, "/api/memory?" + query) == (400, {"error": error})


def test_rows_without_a_value_sort_last_in_either_direction():
    rows = [{"id": "A-M-T9-001", "updated_at": None, "created_at": "2026-01-02"},
            {"id": "A-M-T9-002", "updated_at": "2026-01-01", "created_at": "2026-01-01"},
            {"id": "A-M-T9-003", "updated_at": None, "created_at": "2026-01-03"},
            {"id": "A-M-T9-004", "updated_at": "2026-02-01", "created_at": "2026-01-01"}]
    order = lambda direction: [r["id"][-1] for r in memory_routes.sorted_rows(rows, "updated", direction)]   # noqa: E731
    assert order("desc") == ["4", "2", "3", "1"]
    assert order("asc") == ["2", "4", "1", "3"]


def test_rows_of_the_same_time_fall_to_the_id_as_text():
    rows = [{"id": i, "created_at": "2026-01-01 10:00:00"} for i in ("SIMP-M-T9-002", "ALPH-M-T9-010", "ALPH-M-T9-002")]
    assert [r["id"] for r in memory_routes.sorted_rows(rows, "created", "desc")] == ["SIMP-M-T9-002", "ALPH-M-T9-010",
                                                                                     "ALPH-M-T9-002"]
