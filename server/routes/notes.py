"""Workspace > Notes (DASH-D1-029): a scratchpad per project, kept in data/notes/ (server/notes.py).

    GET    /api/notes[?project=<name>]     {notes: [Note]}             the live notes, newest first
    GET    /api/notes?deleted=1[&project=] {notes: [Note + deleted]}   the deleted ones
    POST   /api/notes                      body {project, text} -> Note (201)
    PATCH  /api/notes/:id                  body any of {text (+ base), pinned, promoted} -> Note
    DELETE /api/notes/:id                  -> Note + deleted (soft: moved to data/notes/deleted/)
    POST   /api/notes/:id/restore          -> Note (back among the live notes)
    POST   /api/notes/:id/memory           body {type, importance, scope?} -> {note, memory_id, warning}

Note = {id, project, text, time, edited, pinned, promoted: null | {kind: "issue", id} | {kind: "memory", id}}

- Every write passes the Origin check and needs the token, like every /api route (server/app.py).
- An id that is not a note id (server/notes.py NOTE_ID_RE) or names no note is 404; an edit, a
  delete or a promotion of a deleted note is 409, and so is a restore of one that is not deleted.
- POST: project must be a registered project (404 otherwise); text as clean_text() takes it (400:
  blank, or over notes.TEXT_MAX characters). An unknown body key is 400.
- PATCH: text (an edit stamps `edited` when it changes it), with `base`, the note's `edited` (or `time`
  when never edited) as the editor opened it: when the note's text changed since (another tab saved),
  409 {error, note: the note as it is now} and nothing is written. pinned (true or false), promoted
  {kind: "issue", id: "<ticket id>"}: the Issues screen's one PATCH after it created the issue a note
  became (Make issue). The ticket must be an issue (a user-reported bug ticket, routes/issues.py
  load_issue; 400 naming why not). A note becomes one thing: one already promoted elsewhere is 409,
  the same promotion again is 200 and changes nothing. A promotion to memory is only made by
  POST /memory (400 here).
- POST /memory writes the note's text through the brain's memory_write.write_to_memory() (CLAUDE.md.ref
  rule 1: its duplicate guard, scope and tags apply), source "user", with an explicit scope: the
  note's project, or `global` for a simplex_mind note (MEMORY_SCOPE_FOR_BRAIN). Never None, which the
  brain would resolve from its own checkout's branch, not the note's project. `scope` in the body
  may only be that same value or `global`. type is one of the brain's types, importance a whole
  number 1-10 (400 otherwise). The brain's refusal is 409 {error: <its text>, ids: [the memory ids
  it refused over]}: a near-duplicate (db_result.duplicate_of), or an exact duplicate of an entry
  already on file, active or not (db_result.existing_id). The ids come from those fields only, never
  from the error text, which quotes the existing entry and so any #id that entry cites. On success the note is promoted to the new entry's id;
  `warning` is the brain's near-duplicate warning when it gave one (the write went ahead), else null.
  The note's lock is held from the read to the promotion, so a double click writes one memory.
"""

from server import notes
from server.app import Request, register
from server.routes.common import Fail, answers, fresh_resolver, memory_db, memory_write, project_or_404

CREATE_KEYS = {"project", "text"}
PATCH_KEYS = {"text", "base", "pinned", "promoted"}
MEMORY_KEYS = {"type", "importance", "scope"}
BRAIN_PROJECT = "simplex_mind"
MEMORY_SCOPE_FOR_BRAIN = "global"   # simplex_mind's own notes are saved global (the brain's own scope)
MEMORY_SOURCE = "user"


def _store(req: Request) -> notes.NoteStore:
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    return notes.NoteStore(req.data_dir)


def _body(body, allowed: set) -> dict:
    if not isinstance(body, dict):
        raise Fail(400, "body must be a JSON object")
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise Fail(400, f"unknown field(s): {', '.join(unknown)}")
    return body


def _note_id(req: Request) -> str:
    raw = req.params["id"]
    if not notes.check_id(raw):
        raise Fail(404, f"no note {raw}")
    return raw


def _run(action):
    """action()'s answer, with the store's refusals as 400, 404 and 409; NoteStale is left to its caller."""
    try:
        return action()
    except notes.NoteStale:
        raise
    except notes.BadNote as exc:
        raise Fail(400, str(exc)) from None
    except notes.NoteNotFound as exc:
        raise Fail(404, str(exc)) from None
    except notes.NoteConflict as exc:
        raise Fail(409, str(exc)) from None


def memory_scope(project: str) -> str:
    """The scope a note of `project` is saved to memory under: the project, or global for the brain's own."""
    return MEMORY_SCOPE_FOR_BRAIN if project == BRAIN_PROJECT else project


def _promoted_text(promoted: dict) -> str:
    return f"{promoted['kind']} {'#' if promoted['kind'] == 'memory' else ''}{promoted['id']}"


@answers
def list_notes(req: Request) -> tuple[int, dict]:
    deleted = req.query.get("deleted") == "1"
    project = req.query.get("project") or None
    got = _store(req).list(deleted=deleted)
    return 200, {"notes": [n for n in got if project is None or n["project"] == project]}


@answers
def create_note(req: Request) -> tuple[int, dict]:
    body = _body(req.body, CREATE_KEYS)
    name = body.get("project")
    if not isinstance(name, str) or not name:
        raise Fail(400, "project is required")
    project_or_404(fresh_resolver(), name)
    return 201, _run(lambda: _store(req).create(name, body.get("text")))


def _issue_promotion(raw) -> dict:
    """{kind: "issue", id} checked against the brain: the ticket must be an issue."""
    if not isinstance(raw, dict) or set(raw) != {"kind", "id"}:
        raise Fail(400, 'promoted must be {"kind": "issue", "id": "<ticket id>"}')
    if raw["kind"] == "memory":
        raise Fail(400, "a note is saved to memory through POST /api/notes/<id>/memory, not a PATCH")
    if raw["kind"] != "issue" or not isinstance(raw["id"], str) or not raw["id"]:
        raise Fail(400, 'promoted must be {"kind": "issue", "id": "<ticket id>"}')
    from server.routes.issues import load_issue
    try:
        load_issue(fresh_resolver(), raw["id"])
    except Fail as fail:
        raise Fail(400, f"promoted: {fail.error}") from None
    return {"kind": "issue", "id": raw["id"]}


@answers
def patch_note(req: Request) -> tuple[int, dict]:
    note_id = _note_id(req)
    body = _body(req.body, PATCH_KEYS)
    if not body:
        raise Fail(400, "body must name at least one of text, pinned, promoted")
    text = body.get("text")
    if "text" in body:
        _run(lambda: notes.clean_text(text))
    base = body.get("base")
    if "base" in body and ("text" not in body or not isinstance(base, str) or not base):
        raise Fail(400, "base goes with text: the note's edited (or time) as the editor opened it")
    pinned = body.get("pinned")
    if "pinned" in body and not isinstance(pinned, bool):
        raise Fail(400, "pinned must be true or false")
    promoted = _issue_promotion(body["promoted"]) if "promoted" in body else None
    store = _store(req)

    def change() -> dict:
        with store.locked(note_id):
            current = store.get(note_id) if store.where(note_id) == "live" else None
            if current is not None and promoted is not None and current["promoted"] not in (None, promoted):
                raise notes.NoteConflict(f"note {note_id} is already promoted to {_promoted_text(current['promoted'])}")
            return store.update(note_id, text=text, pinned=pinned, promoted=promoted, base=base)
    try:
        return 200, _run(change)
    except notes.NoteStale as stale:   # the 409 carries the note as it is now: the editor offers to load it
        return 409, {"error": str(stale), "note": stale.note}


@answers
def delete_note(req: Request) -> tuple[int, dict]:
    note_id = _note_id(req)
    return 200, _run(lambda: _store(req).delete(note_id))


@answers
def restore_note(req: Request) -> tuple[int, dict]:
    note_id = _note_id(req)
    return 200, _run(lambda: _store(req).restore(note_id))


def _memory_fields(body: dict, project: str) -> tuple[str, int, str]:
    entry_type = body.get("type")
    if entry_type not in memory_db().VALID_TYPES:
        raise Fail(400, f"type must be one of {', '.join(memory_db().VALID_TYPES)}")
    importance = body.get("importance")
    if not isinstance(importance, int) or isinstance(importance, bool) or not 1 <= importance <= 10:
        raise Fail(400, "importance must be a whole number from 1 to 10")
    scope = memory_scope(project)
    asked = body.get("scope")
    if asked is not None and asked not in (scope, MEMORY_SCOPE_FOR_BRAIN):
        raise Fail(400, f"scope must be {scope}" + ("" if scope == MEMORY_SCOPE_FOR_BRAIN else " or global")
                   + f" for a note of {project}")
    return entry_type, importance, asked or scope


def _refused_ids(result: dict) -> list[int]:
    """The memory ids a refusal was over: db_result's duplicate_of (a near-duplicate) and existing_id (an
    exact one). Never the #ids in its text: that quotes the existing entry, and so any id the entry cites."""
    db = result.get("db_result") or {}
    found = [db[key] for key in ("duplicate_of", "existing_id") if isinstance(db.get(key), int)]
    return list(dict.fromkeys(found))


def _new_entry_id(db: dict) -> int | None:
    if not db.get("success"):
        return None
    if isinstance(db.get("id"), int):
        return db["id"]
    entry = db.get("entry") or {}
    return entry.get("id") if isinstance(entry.get("id"), int) else None


@answers
def save_to_memory(req: Request) -> tuple[int, dict]:
    note_id = _note_id(req)
    body = _body(req.body, MEMORY_KEYS)
    store = _store(req)
    with store.locked(note_id):
        where = store.where(note_id)
        if where is None:
            raise Fail(404, f"no note {note_id}")
        if where == "deleted":
            raise Fail(409, f"note {note_id} is deleted: restore it first")
        note = store.get(note_id)
        if note["promoted"] is not None:
            raise Fail(409, f"note {note_id} is already promoted to {_promoted_text(note['promoted'])}")
        entry_type, importance, scope = _memory_fields(body, note["project"])
        result = memory_write().write_to_memory(
            content=note["text"], entry_type=entry_type, source=MEMORY_SOURCE, importance=importance,
            scope=scope)
        db = result.get("db_result") or {}
        memory_id = _new_entry_id(db)
        if memory_id is None:
            error = str(result.get("error") or db.get("error") or "the brain refused the write")
            if db.get("existing_id") is not None and not result.get("error"):
                error = f"Refused: this text is already in memory as #{db['existing_id']} ({error})"
            return 409, {"error": error, "ids": _refused_ids(result)}
        promoted = _run(lambda: store.update(note_id, promoted={"kind": "memory", "id": memory_id}))
    return 200, {"note": promoted, "memory_id": memory_id, "warning": result.get("dup_warning")}


register("GET", "/api/notes", list_notes)
register("POST", "/api/notes", create_note)
register("PATCH", "/api/notes/:id", patch_note)
register("DELETE", "/api/notes/:id", delete_note)
register("POST", "/api/notes/:id/restore", restore_note)
register("POST", "/api/notes/:id/memory", save_to_memory)
