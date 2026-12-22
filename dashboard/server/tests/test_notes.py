"""Notes (DASH-D1-029): the store under a temporary data/notes/ and the routes over a temporary brain
(conftest.py tmp_brain). Save to memory goes through the brain's own memory_write.write_to_memory into
the temporary memory.db; its daily log is pointed into tmp and its write-time embedding is stubbed (a
model load). Every check of a memory reads the tmp memory.db read-only."""

import json
import sqlite3
import sys
import textwrap
import threading
from dataclasses import dataclass
from pathlib import Path

import pytest

from server import brain, notes
from server.routes import notes as note_routes

brain.ensure_importable()
from memory import embed_memory, memory_write  # noqa: E402 - loaded before tmp_brain redirects every copy

EVIL = {"Origin": "http://evil.example"}


@dataclass
class World:
    live: object
    root: Path            # data/notes/
    logs: Path            # memory_write's daily log folder, in the tmp brain
    mdb: object
    tdb: object
    writes: list          # the keyword arguments of every write_to_memory call


@pytest.fixture
def world(tmp_brain, tmp_path, live, monkeypatch, memory_layout) -> World:
    alpha = tmp_path / "alpha"
    alpha.mkdir()
    tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {alpha}
            ticket_prefix: ALPH
            branch: alpha-branch
    """))
    m = tmp_brain.modules
    m["project_resolver"].load_projects(refresh=True)
    mdb = m["memory.memory_db"]
    memory_dir = tmp_brain.root / "database" / "memory"
    monkeypatch.setattr(memory_write, "MEMORY_DIR", memory_dir)
    monkeypatch.setattr(memory_write, "LOGS_DIR", memory_dir / "logs")
    monkeypatch.setattr(embed_memory, "embed_entry", lambda entry_id, client=None: {"success": True, "stub": True})
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    # the guard: the memory_db memory_write writes through is the redirected one
    writer_db = sys.modules[memory_write.add_entry.__module__]
    assert Path(writer_db.DB_PATH) == Path(mdb.DB_PATH) and Path(mdb.DB_PATH).is_relative_to(tmp_path)
    writes: list = []
    real = memory_write.write_to_memory

    def spy(**kwargs):
        writes.append(kwargs)
        return real(**kwargs)
    monkeypatch.setattr(memory_write, "write_to_memory", spy)
    return World(live, live.data_dir / "notes", memory_dir / "logs", mdb, m["tickets.ticket_db"], writes)


def call(live, method: str, path: str, body=None, headers: dict | None = None, token: bool = True):
    data = None if body is None else json.dumps(body).encode()
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    res = live.request(method, path, body=data, headers=hdrs, token=token)
    try:
        return res.status, json.loads(res.body)
    except json.JSONDecodeError:
        return res.status, res.text


def add(w: World, text="Check the pass panel at 1280px", project="alpha") -> dict:
    status, note = call(w.live, "POST", "/api/notes", {"project": project, "text": text})
    assert status == 201, note
    return note


def files(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


def memory_rows(mdb) -> list[dict]:
    """Every stored memory, from every memory file (the combined file, or each store), read read-only."""
    rows = []
    for path in mdb.store_files():
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            rows.extend(dict(r) for r in con.execute("SELECT * FROM memory_entries"))
        finally:
            con.close()
    return sorted(rows, key=lambda r: r["id"])


# -- create, list, edit

def test_a_note_is_created_listed_and_kept_in_its_own_file(world):
    note = add(world, "  first line\r\nsecond line  ")
    assert note["text"] == "first line\nsecond line"
    assert note["project"] == "alpha" and note["pinned"] is False and note["promoted"] is None and note["edited"] is None
    assert notes.NOTE_ID_RE.fullmatch(note["id"]) and note["time"].endswith("Z")
    assert files(world.root) == [note["id"] + ".json"]
    assert json.loads((world.root / (note["id"] + ".json")).read_text()) == note
    brain_note = add(world, "brain note", "simplex_mind")
    status, got = call(world.live, "GET", "/api/notes")
    assert status == 200 and [n["id"] for n in got["notes"]] == [brain_note["id"], note["id"]]   # newest first
    status, got = call(world.live, "GET", "/api/notes?project=alpha")
    assert [n["id"] for n in got["notes"]] == [note["id"]]
    status, got = call(world.live, "GET", "/api/notes?project=nobody")
    assert status == 200 and got == {"notes": []}


@pytest.mark.parametrize("body,status,error", [
    ({"project": "nobody", "text": "x"}, 404, "unknown project 'nobody'"),
    ({"text": "x"}, 400, "project is required"),
    ({"project": "alpha", "text": "   \n "}, 400, "text must not be blank"),
    ({"project": "alpha", "text": 5}, 400, "text must be a string"),
    ({"project": "alpha", "text": "x", "pinned": True}, 400, "unknown field(s): pinned"),
    ({"project": "alpha", "text": "x" * (notes.TEXT_MAX + 1)}, 400,
     f"text is {notes.TEXT_MAX + 1} characters: a note holds at most {notes.TEXT_MAX}"),
])
def test_create_refuses_and_writes_nothing(world, body, status, error):
    assert call(world.live, "POST", "/api/notes", body) == (status, {"error": error})
    assert files(world.root) == []


def test_the_cap_is_inclusive(world):
    assert notes.TEXT_MAX == 20_000
    assert len(add(world, "y" * notes.TEXT_MAX)["text"]) == notes.TEXT_MAX


def test_an_edit_stamps_edited_only_when_the_text_changes_and_a_pin_is_not_an_edit(world):
    note = add(world)
    status, got = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"pinned": True})
    assert status == 200 and got["pinned"] is True and got["edited"] is None
    status, got = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"text": note["text"] + "  "})
    assert got["edited"] is None   # the same text once trimmed
    status, got = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"text": "new words"})
    assert status == 200 and got["text"] == "new words" and got["edited"] and got["time"] == note["time"]
    assert got["pinned"] is True
    status, got = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"pinned": False})
    assert got["pinned"] is False and got["text"] == "new words"


def test_an_edit_on_the_text_it_opened_with_is_saved(world):
    note = add(world)
    path = world.root / (note["id"] + ".json")
    call(world.live, "PATCH", f"/api/notes/{note['id']}", {"pinned": True})   # a pin is not an edit: the base stays time
    status, got = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"text": "first edit", "base": note["time"]})
    assert status == 200 and got["text"] == "first edit" and got["edited"] and notes.base_of(got) == got["edited"]
    status, again = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"text": "second edit", "base": got["edited"]})
    assert status == 200 and again["text"] == "second edit"
    assert json.loads(path.read_text())["text"] == "second edit"


def test_an_edit_on_a_text_changed_elsewhere_is_409_with_the_newer_note_and_writes_nothing(world):
    note = add(world, "opened in two tabs")
    path = world.root / (note["id"] + ".json")
    # tab B saves first, from the text both tabs opened
    status, newer = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"text": "tab B's words", "base": note["time"]})
    assert status == 200
    before = path.read_bytes()
    # tab A saves its stale copy: refused, tab B's words kept, and the answer carries them
    status, got = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"text": "tab A's words", "base": note["time"]})
    assert status == 409, got
    assert got["error"] == f"note {note['id']} was changed elsewhere since it was opened (last edited {newer['edited']})"
    assert got["note"] == newer and got["note"]["text"] == "tab B's words"
    assert path.read_bytes() == before
    # loading the newer text gives the editor the new base, and then the save goes through
    status, got = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"text": "tab A's words", "base": newer["edited"]})
    assert status == 200 and got["text"] == "tab A's words"


@pytest.mark.parametrize("body", [{"base": "2026-10-17T12:00:00.000Z"}, {"pinned": True, "base": "2026-10-17T12:00:00.000Z"},
                                  {"text": "x", "base": 5}, {"text": "x", "base": ""}])
def test_a_base_without_text_or_not_a_stamp_is_400(world, body):
    note = add(world)
    before = (world.root / (note["id"] + ".json")).read_bytes()
    assert call(world.live, "PATCH", f"/api/notes/{note['id']}", body) == (
        400, {"error": "base goes with text: the note's edited (or time) as the editor opened it"})
    assert (world.root / (note["id"] + ".json")).read_bytes() == before


def test_a_based_edit_of_a_deleted_note_is_the_deleted_409(world):
    note = add(world)
    call(world.live, "DELETE", f"/api/notes/{note['id']}")
    assert call(world.live, "PATCH", f"/api/notes/{note['id']}", {"text": "x", "base": note["time"]}) == (
        409, {"error": f"note {note['id']} is deleted: restore it first"})


@pytest.mark.parametrize("body,error", [
    ({}, "body must name at least one of text, pinned, promoted"),
    ({"pinned": "yes"}, "pinned must be true or false"),
    ({"text": ""}, "text must not be blank"),
    ({"text": "z" * (notes.TEXT_MAX + 1)}, f"text is {notes.TEXT_MAX + 1} characters: a note holds at most {notes.TEXT_MAX}"),
    ({"project": "beta"}, "unknown field(s): project"),
    ({"promoted": {"kind": "memory", "id": 4}}, "a note is saved to memory through POST /api/notes/<id>/memory, not a PATCH"),
    ({"promoted": {"kind": "issue"}}, 'promoted must be {"kind": "issue", "id": "<ticket id>"}'),
])
def test_a_bad_patch_is_400_and_changes_nothing(world, body, error):
    note = add(world)
    before = (world.root / (note["id"] + ".json")).read_bytes()
    assert call(world.live, "PATCH", f"/api/notes/{note['id']}", body) == (400, {"error": error})
    assert (world.root / (note["id"] + ".json")).read_bytes() == before


@pytest.mark.parametrize("raw", ["..%2F..%2Ftoken", "n1", "n20261017T120000-ABCDEF", "x.json"])
def test_an_id_that_is_not_a_note_id_is_404_and_reaches_no_file(world, raw):
    add(world)
    for method, path, body in (("PATCH", f"/api/notes/{raw}", {"pinned": True}), ("DELETE", f"/api/notes/{raw}", None),
                               ("POST", f"/api/notes/{raw}/restore", None),
                               ("POST", f"/api/notes/{raw}/memory", {"type": "fact", "importance": 5})):
        status, got = call(world.live, method, path, body)
        assert status == 404, (method, path, got)


def test_an_unknown_note_is_404(world):
    missing = "n20260101T000000-abcdef"
    assert call(world.live, "PATCH", f"/api/notes/{missing}", {"pinned": True}) == (404, {"error": f"no note {missing}"})
    assert call(world.live, "DELETE", f"/api/notes/{missing}")[0] == 404
    assert call(world.live, "POST", f"/api/notes/{missing}/restore")[0] == 404


def test_a_file_that_is_not_a_note_is_left_out_and_left_alone(world):
    note = add(world)
    (world.root / "n20260101T000000-abcdef.json").write_text("{broken")
    (world.root / "readme.txt").write_text("hello")
    (world.root / "n20260101T000000-000000.json").write_text(json.dumps({**note, "id": "n20260101T000000-000000", "pinned": "no"}))
    status, got = call(world.live, "GET", "/api/notes")
    assert [n["id"] for n in got["notes"]] == [note["id"]]
    assert (world.root / "n20260101T000000-abcdef.json").read_text() == "{broken"


# -- delete is soft

def test_delete_moves_the_note_to_deleted_and_restore_brings_it_back(world):
    keep, gone = add(world, "keep me"), add(world, "delete me")
    call(world.live, "PATCH", f"/api/notes/{gone['id']}", {"pinned": True})
    status, deleted = call(world.live, "DELETE", f"/api/notes/{gone['id']}")
    assert status == 200 and deleted["deleted"].endswith("Z") and deleted["pinned"] is True and deleted["text"] == "delete me"
    assert files(world.root) == sorted([keep["id"] + ".json", "deleted"])
    assert files(world.root / "deleted") == [gone["id"] + ".json"]
    assert [n["id"] for n in call(world.live, "GET", "/api/notes")[1]["notes"]] == [keep["id"]]
    status, got = call(world.live, "GET", "/api/notes?deleted=1")
    assert status == 200 and [(n["id"], n["deleted"]) for n in got["notes"]] == [(gone["id"], deleted["deleted"])]
    # a deleted note takes no edit, no second delete, no promotion; it is restored, not recreated
    assert call(world.live, "PATCH", f"/api/notes/{gone['id']}", {"text": "x"}) == (409, {"error": f"note {gone['id']} is deleted: restore it first"})
    assert call(world.live, "DELETE", f"/api/notes/{gone['id']}")[0] == 409
    status, got = call(world.live, "POST", f"/api/notes/{gone['id']}/memory", {"type": "fact", "importance": 5})
    assert status == 409 and "deleted" in got["error"] and world.writes == []
    assert call(world.live, "POST", f"/api/notes/{keep['id']}/restore") == (409, {"error": f"note {keep['id']} is not deleted"})
    status, back = call(world.live, "POST", f"/api/notes/{gone['id']}/restore")
    assert status == 200 and "deleted" not in back and back["pinned"] is True and back["time"] == gone["time"]
    assert files(world.root / "deleted") == []
    assert sorted(n["id"] for n in call(world.live, "GET", "/api/notes")[1]["notes"]) == sorted([keep["id"], gone["id"]])
    assert call(world.live, "GET", "/api/notes?deleted=1")[1] == {"notes": []}


def test_the_deleted_list_takes_the_project_filter(world):
    a, b = add(world, "a"), add(world, "b", "simplex_mind")
    call(world.live, "DELETE", f"/api/notes/{a['id']}")
    call(world.live, "DELETE", f"/api/notes/{b['id']}")
    got = call(world.live, "GET", "/api/notes?deleted=1&project=simplex_mind")[1]
    assert [n["id"] for n in got["notes"]] == [b["id"]]


def test_nothing_in_the_store_unlinks_a_note():
    source = Path(notes.__file__).read_text()
    assert ".unlink(" not in source and "rmtree(" not in source and "os.remove(" not in source


# -- the Origin and the token

def test_every_write_needs_the_origin_and_the_token(world):
    note = add(world)
    nid = note["id"]
    writes = [("POST", "/api/notes", {"project": "alpha", "text": "x"}), ("PATCH", f"/api/notes/{nid}", {"pinned": True}),
              ("DELETE", f"/api/notes/{nid}", None), ("POST", f"/api/notes/{nid}/restore", None),
              ("POST", f"/api/notes/{nid}/memory", {"type": "fact", "importance": 5})]
    before = {p.name: p.read_bytes() for p in world.root.iterdir()}
    for method, path, body in writes:
        status, _ = call(world.live, method, path, body, headers=EVIL)
        assert status == 403, (method, path)
        status, _ = call(world.live, method, path, body, token=False)
        assert status == 401, (method, path)
    assert call(world.live, "GET", "/api/notes", token=False)[0] == 401
    assert {p.name: p.read_bytes() for p in world.root.iterdir()} == before
    assert world.writes == [] and memory_rows(world.mdb) == []


# -- Save to memory

def test_save_to_memory_passes_the_notes_project_as_the_scope_and_promotes_the_note(world):
    note = add(world, "The pass panel countdown wraps under the header at 1280px wide windows")
    status, got = call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "decision", "importance": 7})
    assert status == 200, got
    assert world.writes[-1]["scope"] == "alpha" and world.writes[-1]["content"] == note["text"]
    rows = memory_rows(world.mdb)
    assert len(rows) == 1
    row = rows[0]
    assert (row["id"], row["scope"], row["type"], row["importance"], row["source"], row["content"]) == (
        got["memory_id"], "alpha", "decision", 7, "user", note["text"])
    assert got["note"]["promoted"] == {"kind": "memory", "id": row["id"]}
    assert call(world.live, "GET", "/api/notes")[1]["notes"][0]["promoted"] == {"kind": "memory", "id": row["id"]}
    # the brain's own daily log, pointed into tmp, has the line: rule 1, the write is the brain's whole write
    logs = list(world.logs.glob("*.md"))
    assert len(logs) == 1 and note["text"] in logs[0].read_text()
    # once promoted, a second save is refused before the brain is asked
    status, again = call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "fact", "importance": 5})
    assert status == 409 and again["error"] == f"note {note['id']} is already promoted to memory {row['id']}"
    assert len(world.writes) == 1 and len(memory_rows(world.mdb)) == 1


def test_a_simplex_mind_note_is_saved_simplex_mind_never_with_no_scope(world):
    note = add(world, "The brain keeps its tickets in database tickets db per project folder", "simplex_mind")
    status, got = call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "fact", "importance": 6})
    assert status == 200, got
    assert world.writes[-1]["scope"] == "simplex_mind"
    assert memory_rows(world.mdb)[0]["scope"] == "simplex_mind" and got["memory_id"].startswith("SIMP-M-")


def test_a_project_note_may_be_saved_to_you_and_no_other_scope(world):
    note = add(world, "Every list in the dashboard carries a sort with a direction toggle and chips")
    for scope in ("beta", "global", "simplex_mind"):
        status, got = call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "fact", "importance": 6, "scope": scope})
        assert (status, got) == (400, {"error": "scope must be alpha or you for a note of alpha"}), scope
    status, got = call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "fact", "importance": 6, "scope": "you"})
    assert status == 200 and world.writes[-1]["scope"] == "you"
    assert memory_rows(world.mdb)[0]["scope"] == "you" and got["note"]["promoted"] == {"kind": "memory", "id": got["memory_id"]}


@pytest.mark.parametrize("body,error", [
    ({"type": "note", "importance": 5}, "type must be one of fact, preference, event, insight, task, relationship, decision"),
    ({"importance": 5}, "type must be one of fact, preference, event, insight, task, relationship, decision"),
    ({"type": "fact", "importance": 0}, "importance must be a whole number from 1 to 10"),
    ({"type": "fact", "importance": 11}, "importance must be a whole number from 1 to 10"),
    ({"type": "fact", "importance": True}, "importance must be a whole number from 1 to 10"),
    ({"type": "fact", "importance": "5"}, "importance must be a whole number from 1 to 10"),
    ({"type": "fact", "importance": 5, "tags": ["x"]}, "unknown field(s): tags"),
])
def test_a_bad_memory_request_is_400_and_asks_the_brain_nothing(world, body, error):
    note = add(world)
    assert call(world.live, "POST", f"/api/notes/{note['id']}/memory", body) == (400, {"error": error})
    assert world.writes == [] and memory_rows(world.mdb) == []


def test_a_near_duplicate_is_refused_with_the_ids_the_brain_names(world):
    text = "The dashboard notes page keeps one scratchpad per project with pinned notes sorted first"
    res = world.mdb.add_entry(text, entry_type="fact", importance=6, scope="alpha")
    assert res["success"], res
    existing = res["id"] if "id" in res else res["entry"]["id"]
    note = add(world, text + " always")
    status, got = call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "fact", "importance": 6})
    assert status == 409, got
    assert got["ids"] == [existing] and got["error"].startswith(f"Refused: near-duplicate of {existing}")
    assert world.writes[-1]["scope"] == "alpha"
    assert [r["id"] for r in memory_rows(world.mdb)] == [existing]
    assert call(world.live, "GET", "/api/notes")[1]["notes"][0]["promoted"] is None


@pytest.mark.parametrize("kind", ["near", "exact"])
def test_a_refusal_names_only_the_entry_refused_over_not_an_id_its_text_cites(world, kind):
    # the brain's error quotes the existing entry; an entry that itself cites #<id> must not add that id
    text = "Every list in the dashboard carries sort and filter controls with a direction toggle (memory #384)"
    res = world.mdb.add_entry(text, entry_type="fact", importance=6, scope="alpha")
    assert res["success"], res
    existing = res["id"] if "id" in res else res["entry"]["id"]
    if kind == "exact":
        world.mdb.retire_entry(existing, "test")   # inactive: past the near-duplicate check, to the brain's exact one
    note = add(world, text + " always" if kind == "near" else text)
    status, got = call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "fact", "importance": 6})
    assert status == 409, got
    assert got["ids"] == [existing], got
    if kind == "near":
        assert got["error"].startswith(f"Refused: near-duplicate of {existing}")
        assert "#384" in got["error"]   # the text does quote it: the ids above did not take it from there
    else:
        assert got["error"].startswith(f"Refused: identical text is already on file as {existing} (retired)")
    assert [r["id"] for r in memory_rows(world.mdb)] == [existing]


def test_refused_ids_reads_the_result_fields_never_the_text():
    near = {"error": 'Refused: near-duplicate of ALPH-M-T9-077 (90% ...): "Every list carries sort (memory ALPH-M-T9-384)"',
            "db_result": {"success": False, "error": "same", "duplicate_of": "ALPH-M-T9-077"}}
    assert note_routes._refused_ids(near) == ["ALPH-M-T9-077"]
    exact = {"db_result": {"success": False, "error": "Duplicate content already exists (see SIMP-M-T9-012)",
                           "existing_id": "SIMP-M-T9-005"}}
    assert note_routes._refused_ids(exact) == ["SIMP-M-T9-005"]
    assert note_routes._refused_ids({"error": "Refused: SIMP-M-T9-009", "db_result": {"success": False}}) == []


def test_an_exact_duplicate_names_the_entry_already_on_file(world):
    text = "Exact words already filed in memory for the dashboard"
    res = world.mdb.add_entry(text, entry_type="fact", importance=6, scope="simplex_mind")
    existing = res["id"] if "id" in res else res["entry"]["id"]
    world.mdb.retire_entry(existing, "test")   # inactive: the brain's content check still finds it
    note = add(world, text, "simplex_mind")
    status, got = call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "fact", "importance": 6})
    assert status == 409, got
    assert got["ids"] == [existing] and existing in got["error"] and "#" not in got["error"]
    assert len(memory_rows(world.mdb)) == 1
    assert call(world.live, "GET", "/api/notes")[1]["notes"][0]["promoted"] is None


def test_a_double_click_writes_one_memory(world):
    note = add(world, "Two quick clicks on save must never write the same memory entry twice over")
    results = []

    def save():
        results.append(call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "fact", "importance": 5}))
    threads = [threading.Thread(target=save) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(s for s, _ in results) == [200, 409]
    assert len(memory_rows(world.mdb)) == 1 and len(world.writes) == 1


# -- Make issue's promotion

def make_issue(world: World) -> str:
    status, issue = call(world.live, "POST", "/api/issues", {"project": "alpha", "title": "Countdown wraps", "severity": "minor",
                                                             "actual": "It wraps"})
    assert status == 201, issue
    return issue["id"]


def test_the_issues_patch_promotes_the_note_to_the_ticket(world):
    note = add(world)
    ticket = make_issue(world)
    promoted = {"kind": "issue", "id": ticket}
    status, got = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"promoted": promoted})
    assert status == 200 and got["promoted"] == promoted and got["edited"] is None
    assert call(world.live, "PATCH", f"/api/notes/{note['id']}", {"promoted": promoted}) == (200, got)   # the same again
    other = make_issue(world)
    status, again = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"promoted": {"kind": "issue", "id": other}})
    assert (status, again) == (409, {"error": f"note {note['id']} is already promoted to issue {ticket}"})
    status, again = call(world.live, "POST", f"/api/notes/{note['id']}/memory", {"type": "fact", "importance": 5})
    assert status == 409 and again["error"] == f"note {note['id']} is already promoted to issue {ticket}"
    assert world.writes == []


def test_a_promotion_to_a_ticket_that_is_not_an_issue_is_400(world):
    note = add(world)
    res = world.tdb.create_ticket(target="alpha", ticket_type="task", title="a task")
    assert res["success"], res
    for ticket in (res["id"], "ALPH-T9-999", "NOPE-1"):
        status, got = call(world.live, "PATCH", f"/api/notes/{note['id']}", {"promoted": {"kind": "issue", "id": ticket}})
        assert status == 400 and got["error"].startswith("promoted: "), got
    assert call(world.live, "GET", "/api/notes")[1]["notes"][0]["promoted"] is None

