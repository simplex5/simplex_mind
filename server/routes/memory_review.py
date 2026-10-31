"""Memory's Needs review and New memory (DASH-D1-034, ruling R-D39, memory #406).

    GET    /api/memory/review
        {items: [ReviewItem], memories, candidates, candidates_error, recall_limits}
    POST   /api/memory/:id/reviewed                 (Correct)   -> {id, reviewed: true}
    DELETE /api/memory/:id/reviewed                 (its Undo)  -> {id, reviewed: false}
    POST   /api/memory/:id/correct   body {content, type?, importance?}   (Fix it) -> {entry, superseded}
    POST   /api/memory               body {content, type, scope, importance?} (New memory) -> 201 {entry}
    POST   /api/memory/candidates/:id/approve       -> {id, memory_id}
    POST   /api/memory/candidates/:id/reject        -> {id}

Wrong is POST /api/memory/:id/retire (routes/memory.py, DASH-D1-012).

- Needs review lists every active memory whose source is not 'user' and whose id (or old_id) is not
  in the dashboard's reviewed list (server/memory_reviewed.py, data/memory-reviewed.json, ids only),
  read through memory_db.list_entries(project_scope='*') as the Memory list reads it, every store
  (ruling R-D3: no access bookkeeping), and the distiller's pending candidates, read through distiller.load_state()
  (the call `simplex distill --review` makes; it reads the state file and writes nothing).
- A ReviewItem: {kind: "memory" | "candidate", id (a memory's text id, or the candidate's own id), type,
  importance, scope, content, written_at (the entry's created_at or the candidate's queued_at, as
  UTC `YYYY-MM-DDTHH:MM:SSZ`, null when unreadable), session_id (null when the brain records none),
  source (a memory's; "distiller" for a candidate), tags, ticket_ids, recall, recall_limits}, and
  for a candidate its branch and dup_hint; a candidate with no scope is simplex_mind's, as the
  distiller queues one from a branch of no project (distiller.scope_for_branch), and one queued as
  `global` before SIMP-D1-180 is shown where its approval writes it (tag kind:you: you, else
  simplex_mind; candidate_scope). recall is
  routes/memory.recall_state() (ruling memory #409): for a candidate, the entry its approval would write, dated as distiller.resolve() dates it,
  by its session's first message (read here read-only), or now when that session is not on record. Newest written first. A state file that cannot be read leaves the
  candidates out and says why in candidates_error; the memories are listed either way.
- Correct and its Undo write only data/memory-reviewed.json; the entry must exist (404 otherwise), and
  the id written is its stored text id, whatever form the URL named it by (memory_db.resolve_id); Undo
  takes out that id and the entry's old_id. Both answer {id: <the stored id>, reviewed}.
- Fix it is memory_write.write_to_memory(content, supersedes=<id>, scope=<the old entry's scope>,
  source='user'), the old entry's type, importance and tags unless the body names a type or an
  importance: the brain's supersede and duplicate rules decide, and a refusal (an exact duplicate,
  a retired or superseded entry, a scope rule) is 409 with the brain's own text.
- New memory is write_to_memory(content, type, importance, scope=<the body's>, source='user'). The
  scope is always explicit, 'you' or a registered project, simplex_mind among them (404 otherwise,
  `global` too: the brain refuses it since SIMP-D1-180): left out, the brain would take the active
  project of its own checkout's branch. A refusal (an exact or a near duplicate) is 409 with the
  brain's text. Importance defaults to recall's own floor,
  memory_recall.MIN_IMPORTANCE, read from the brain at the write. The list's recall_limits (the
  same as every item's) is what the New memory dialog's importance hint and default read.
- A candidate is approved or rejected only by distiller.resolve() on the user's click, one id at a
  time; an id not pending is 404, the brain's refusal 409 with its ERROR lines. An approved entry
  (its text id, the record's memory_id) is added to the reviewed list: the user has just read it, so
  it does not come back as unreviewed.
  resolve() prints its outcome; it is captured under a lock, from the calling thread only
  (this_threads_stdout), never written to the server's output: another request thread printing
  meanwhile still reaches the server's output.
"""

import contextlib
import io
import sys
import threading
from datetime import datetime, timezone

from server import memory_reviewed, spend
from server.app import Request, register
from server.routes.common import (BRAIN_PROJECT, YOU_SCOPE, Fail, answers, distiller, fresh_resolver, memory_db,
                                  memory_recall, memory_scope_or_404, memory_write, resolver)
from server.routes.memory import (OLD_GLOBAL, detail_entry, entry_id_param, every_entry, marked_ids, old_id_rows,
                                  recall_limits, with_recall, with_tags)

CORRECT_CONTEXT = "corrected by the user in the dashboard"
NEW_CONTEXT = "written by the user in the dashboard"
_resolve_lock = threading.Lock()   # resolve() reads, changes and writes the state file, and prints


def data_dir(req: Request):
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    return req.data_dir


def reviewed_ids(req: Request) -> set:
    """The text ids the reviewed list marks (routes/memory.marked_ids)."""
    try:
        return marked_ids(memory_reviewed.load(data_dir(req)))
    except memory_reviewed.Unreadable as exc:
        raise Fail(500, str(exc)) from None


def utc(raw) -> str | None:
    """A stored time (`YYYY-MM-DD HH:MM:SS` UTC, or ISO with an offset) as `YYYY-MM-DDTHH:MM:SSZ`."""
    if not raw:
        return None
    try:
        when = datetime.fromisoformat(str(raw).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def memory_item(row: dict) -> dict:
    full = with_tags(row)
    return with_recall(row, {"kind": "memory", "id": row["id"], "type": row.get("type"), "importance": row.get("importance"),
            "scope": row.get("scope"), "content": row.get("content") or "", "written_at": utc(row.get("created_at")),
            "session_id": memory_reviewed.session_of(row), "source": row.get("source"),
            "tags": full["tags"], "ticket_ids": full["ticket_ids"]})


def session_started(session_id) -> str | None:
    """The session's first message, as distiller.session_date() reads it, as `YYYY-MM-DD HH:MM:SS` UTC;
    None when the session is not on record. Read through agent_usage's read-only connection, never
    conversation_db.get_connection() (which creates the file and migrates)."""
    if not session_id:
        return None
    try:
        found = spend.agent_usage()._usage("SELECT first_message_at FROM sessions WHERE session_id = ?", (str(session_id),))
    except Exception:
        return None
    when = utc(found[0]["first_message_at"]) if found else None
    return when.replace("T", " ").rstrip("Z") if when else None


def candidate_scope(c: dict, tags: list) -> str:
    """The scope a candidate's approval writes to: its own; one queued as `global` before SIMP-D1-180 as
    migration 8 sorts it (memory_db._split_global: tag kind:you to you, else simplex_mind); none,
    simplex_mind."""
    scope = c.get("scope") or BRAIN_PROJECT
    if scope == OLD_GLOBAL:
        return YOU_SCOPE if "kind:you" in tags else BRAIN_PROJECT
    return scope


def candidate_item(c: dict) -> dict:
    tags = [str(t) for t in c.get("tags") or []] if isinstance(c.get("tags"), list) else []
    # the entry approval would write: an event is dated by its session (distiller.resolve), so only an
    # event's session is looked up
    approved = {"importance": c.get("importance"), "type": c.get("type"), "authored_at":
                session_started(c.get("session_id")) if c.get("type") == "event" else None,
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")}
    return with_recall(approved, {"kind": "candidate", "id": str(c.get("id")), "type": c.get("type"), "importance": c.get("importance"),
            "scope": candidate_scope(c, tags), "content": c.get("content") or "", "written_at": utc(c.get("queued_at")),
            "session_id": c.get("session_id") or None, "source": "distiller", "tags": tags, "ticket_ids": [],
            "branch": c.get("branch") or None, "dup_hint": c.get("dup_hint") or None})


def pending_candidates() -> tuple[list, str | None]:
    """The distiller's pending candidates (dicts with an id), or [] and why when the state cannot be read."""
    d = distiller()
    try:
        pending = d.load_state().get("pending")
    except Exception as exc:
        return [], f"{d.STATE_PATH} cannot be read: {type(exc).__name__}: {exc}"
    if not isinstance(pending, list):
        return [], f"{d.STATE_PATH} has no pending list"
    return [c for c in pending if isinstance(c, dict) and c.get("id")], None


@answers
def review_list(req: Request) -> tuple[int, dict]:
    reviewed = reviewed_ids(req)
    memories = [memory_item(r) for r in every_entry(project_scope="*") if memory_reviewed.needs_review(r, reviewed)]
    candidates, error = pending_candidates()
    items = [*memories, *(candidate_item(c) for c in candidates)]
    items.sort(key=lambda i: (i["written_at"] or "", str(i["id"])), reverse=True)
    return 200, {"items": items, "memories": len(memories), "candidates": len(candidates), "candidates_error": error,
                 "recall_limits": recall_limits()}


def existing(entry_id: str) -> dict:
    """The entry (a read: entry_chain writes no access bookkeeping), or 404."""
    chain = memory_db().entry_chain(entry_id)
    if not chain.get("success"):
        raise Fail(404, str(chain.get("error") or f"Memory entry {entry_id} not found"))
    return chain["entry"]


@answers
def mark_reviewed(req: Request) -> tuple[int, dict]:
    entry = existing(entry_id_param(req))
    try:
        memory_reviewed.mark(data_dir(req), entry["id"])
    except memory_reviewed.Unreadable as exc:
        raise Fail(500, str(exc)) from None
    return 200, {"id": entry["id"], "reviewed": True}


@answers
def unmark_reviewed(req: Request) -> tuple[int, dict]:
    entry = existing(entry_id_param(req))
    try:
        memory_reviewed.unmark(data_dir(req), entry["id"], *own_old_id(entry))
    except memory_reviewed.Unreadable as exc:
        raise Fail(500, str(exc)) from None
    return 200, {"id": entry["id"], "reviewed": False}


def own_old_id(entry: dict) -> list:
    """[the entry's old_id] when that whole number, in the reviewed list, would mark this entry
    (memory_reviewed.marked), else []: Undo never drops a number that marks another computer's memory."""
    old = entry.get("old_id")
    if not isinstance(old, int) or isinstance(old, bool):
        return []
    marks = memory_reviewed.marked({old}, old_id_rows([old]), resolver().get_machine_id())
    return [old] if entry["id"] in marks else []


def body_of(req: Request, shape: str) -> dict:
    if not isinstance(req.body, dict):
        raise Fail(400, f"body must be {shape}")
    return req.body


def content_of(body: dict) -> str:
    content = body.get("content")
    if not isinstance(content, str) or not content.strip():
        raise Fail(400, "content must be text that is not blank")
    return content.strip()


def type_of(body: dict, default: str | None) -> str:
    valid = memory_db().VALID_TYPES
    entry_type = body.get("type", default)
    if entry_type not in valid:
        raise Fail(400, f"invalid type '{entry_type}': one of {', '.join(valid)}")
    return entry_type


def importance_of(body: dict, default: int) -> int:
    value = body.get("importance", default)
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 10:
        raise Fail(400, f"importance must be a whole number from 1 to 10, not {value!r}")
    return value


def written_entry(result: dict) -> dict:
    """The entry write_to_memory wrote, or 409 with the brain's refusal. An exact duplicate leaves
    the result's success True (the brain treats it as already on file) with db_result's success
    False, so db_result is what is checked."""
    db = result.get("db_result") or {}
    if not db.get("success") or not db.get("entry"):
        error = db.get("error") or result.get("error") or "the brain refused the write"
        if db.get("existing_id"):
            error = f"{error}: {db['existing_id']}"
        raise Fail(409, str(error))
    return db["entry"]


@answers
def correct_memory(req: Request) -> tuple[int, dict]:
    entry_id = entry_id_param(req)
    body = body_of(req, '{"content": "<text>", "type"?: "<type>", "importance"?: 1-10}')
    content = content_of(body)
    old = existing(entry_id)
    entry_type = type_of(body, old.get("type"))
    importance = importance_of(body, old.get("importance") or 5)
    tags = [t for t in with_tags(old)["tags"] if isinstance(t, str)] or None
    result = memory_write().write_to_memory(
        content, entry_type=entry_type, source="user", importance=importance, tags=tags,
        context=CORRECT_CONTEXT, scope=old.get("scope") or BRAIN_PROJECT, supersedes=old["id"])
    return 200, {"entry": detail_entry(written_entry(result)), "superseded": old["id"]}


@answers
def new_memory(req: Request) -> tuple[int, dict]:
    body = body_of(req, f'{{"content": "<text>", "type": "<type>", "scope": "{YOU_SCOPE}" | "<project>", "importance"?: 1-10}}')
    content = content_of(body)
    entry_type = type_of(body, None)
    scope = memory_scope_or_404(fresh_resolver(), body.get("scope"))
    importance = importance_of(body, memory_recall().MIN_IMPORTANCE)
    result = memory_write().write_to_memory(
        content, entry_type=entry_type, source="user", importance=importance, context=NEW_CONTEXT, scope=scope)
    return 201, {"entry": detail_entry(written_entry(result))}


class _ThisThread:
    """sys.stdout while a resolve runs: the calling thread's writes go to its buffer, every other
    thread's to the stream that was there before."""

    def __init__(self, before, buffer: io.StringIO):
        self.before, self.buffer, self.thread = before, buffer, threading.get_ident()

    def _to(self):
        return self.buffer if threading.get_ident() == self.thread else self.before

    def write(self, text: str) -> int:
        out = self._to()
        return out.write(text) if out is not None else len(text)

    def flush(self) -> None:
        out = self._to()
        if out is not None:
            out.flush()

    def __getattr__(self, name: str):
        return getattr(self.before, name)


@contextlib.contextmanager
def this_threads_stdout():
    """What the calling thread prints, captured; other threads print as before. Callers hold
    _resolve_lock, so two captures never nest."""
    before, buffer = sys.stdout, io.StringIO()
    sys.stdout = _ThisThread(before, buffer)
    try:
        yield buffer
    finally:
        sys.stdout = before


def resolve_one(req: Request, approve: bool) -> dict:
    """Run distiller.resolve() for the one candidate; the state's own record of it afterwards."""
    cid = req.params["id"]
    d = distiller()
    with _resolve_lock:
        pending, error = pending_candidates()
        if error:
            raise Fail(500, error)
        if cid not in {str(c["id"]) for c in pending}:
            raise Fail(404, f"memory candidate {cid} is not pending")
        with this_threads_stdout() as printed:
            code = d.resolve([cid] if approve else [], [] if approve else [cid])
        if code != 0:
            lines = [ln for ln in printed.getvalue().splitlines() if ln.startswith("ERROR")]
            raise Fail(409, "; ".join(lines) or printed.getvalue().strip() or "the distiller refused")
        done = d.load_state().get("applied" if approve else "rejected") or []
    return next((c for c in reversed(done) if isinstance(c, dict) and str(c.get("id")) == cid), {})


@answers
def approve_candidate(req: Request) -> tuple[int, dict]:
    record = resolve_one(req, approve=True)
    memory_id = record.get("memory_id")
    if isinstance(memory_id, str) and memory_id:
        try:
            memory_reviewed.mark(data_dir(req), memory_id)
        except memory_reviewed.Unreadable:
            pass   # the approval stands; the entry shows as unreviewed, and the list read says why
    return 200, {"id": req.params["id"], "memory_id": memory_id}


@answers
def reject_candidate(req: Request) -> tuple[int, dict]:
    resolve_one(req, approve=False)
    return 200, {"id": req.params["id"]}


register("GET", "/api/memory/review", review_list)
register("POST", "/api/memory/:id/reviewed", mark_reviewed)
register("DELETE", "/api/memory/:id/reviewed", unmark_reviewed)
register("POST", "/api/memory/:id/correct", correct_memory)
register("POST", "/api/memory", new_memory)
register("POST", "/api/memory/candidates/:id/approve", approve_candidate)
register("POST", "/api/memory/candidates/:id/reject", reject_candidate)
