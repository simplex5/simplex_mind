"""GET /api/memory and /api/memory/:id, and archive and restore (DASH-D1-012). The reads never write
access bookkeeping (ruling R-D3, memory #369).

    /api/memory?q=&scope=&type=&sort=&dir=&limit=&offset=
        {entries: [{id, type, importance, scope, content, tags, created_at, updated_at,
                    superseded_by, ticket_ids}], total}
    /api/memory?archived=1&q=&scope=&type=&sort=&dir=&limit=&offset=
        the same, for the retired entries (inactive, no successor), each with retired_at and
        retired_reason
    /api/memory/:id
        {entry, predecessors, successors, tree_paths}
    POST /api/memory/:id/retire    body {reason?}  -> {entry}
    POST /api/memory/:id/restore   body {reason?}  -> {entry}

- memory_db.get_entry() and search_entries() both write memory_access_log (get_entry also bumps
  access_count), and memory_recall's hook functions log; none of them is called here.
- A list is memory_db.list_entries(), read whole (LIMIT_MAX rows a call) and sorted and paged
  here, so a sort orders the whole list and not one page (DASH-D1-021). A search (`q` not empty)
  is this server's own query on a read-only connection to memory_db.DB_PATH:
  `scope_predicate AND content LIKE ? ESCAPE '\\'`, the text escaped, every hit read and sorted
  the same way.
- sort (DASH-D1-021, 027): `created` (the default), `updated` or `importance`, and in the archived
  list also `archived`, the retired_at date (its default); dir `desc` (the default) or `asc`. Ties
  fall to the next key in the same direction: updated -> created -> id, importance -> created ->
  id, archived -> updated_at (the retire's own time) -> id, created -> id; importance desc is
  list_entries' own order. An entry with no value for the sort (no updated_at, no retire note)
  comes after every entry with one, in either direction.
- scope: `*` (the default) every scope, `global` global only, a project name that project plus
  global: exactly memory_db.scope_predicate()'s values. Any other name is an unknown project.
- ticket_ids are the ticket ids among the entry's tags, where `memory_write.py --ticket` puts
  them (memory_recall._tickets_in_tags, a pure helper).
- The chain is memory_db.entry_chain(); tree_paths is memory_tree.links_of(), the active tree
  nodes the entry hangs under.
- The archived list is memory_db.list_entries(active_only=False), which applies no scope or expiry
  and writes nothing, filtered here: is_active 0, superseded_by NULL, the scope as scope_predicate()
  would take it, the type, and `q` as a case-blind substring of the content. A superseded entry is
  not archived: its successor is the current truth. retired_at and retired_reason come from the
  last `retired <date>: <reason>` note retire_entry() appended to the context (null without one,
  as for an entry soft-deleted some other way).
- Archive and restore are the dashboard's only memory writes, and they go only through
  memory_db.retire_entry() and restore_entry() (CLAUDE.md.ref rule 1), the functions behind
  `simplex memory retire` and `simplex memory restore`. A reason left out or blank is the default
  one; both functions refuse an empty reason. A refusal is 404 when the entry does not exist,
  otherwise 409 with the brain's own text (already inactive, superseded, still active).
"""

import json
import re
import sqlite3
from pathlib import Path

from server.app import Request, register
from server.routes.common import (LIMIT_MAX, Fail, answers, capped_limit, checked, fresh_resolver, int_param,
                                  memory_db, memory_recall, memory_tree, project_or_404, ticket_db)

LIST_DEFAULT = 100   # list_entries()'s own default
LIST_FIELDS = ("id", "type", "importance", "scope", "content", "created_at", "updated_at", "superseded_by")
RETIRE_REASON = "archived by the user in the dashboard"
RESTORE_REASON = "restored by the user in the dashboard"
RETIRED_NOTE = re.compile(r"(?:^|; )retired (\d{4}-\d{2}-\d{2}): ")   # retire_entry()'s note


def _tags(raw) -> list:
    try:
        tags = json.loads(raw) if raw else []
    except (ValueError, TypeError):
        return [raw]
    return tags if isinstance(tags, list) else [raw]


def with_tags(row: dict) -> dict:
    """The row with tags as a list and the ticket ids among them."""
    out = dict(row)
    out.pop("embedding", None)   # row_to_dict drops a stored blob, but leaves a NULL one in
    out["tags"] = _tags(row.get("tags"))
    out["ticket_ids"] = memory_recall()._tickets_in_tags(row.get("tags"))
    return out


def list_row(row: dict) -> dict:
    full = with_tags(row)
    return {**{k: full.get(k) for k in LIST_FIELDS}, "tags": full["tags"], "ticket_ids": full["ticket_ids"]}


def is_archived(row: dict) -> bool:
    """Retired: inactive with no successor. A superseded entry is inactive too, but is not archived."""
    return not row.get("is_active") and not row.get("superseded_by")


def retirement(row: dict) -> dict:
    """{retired_at, retired_reason} from the last `retired <date>: <reason>` note in the context."""
    ctx = row.get("context") or ""
    last = None
    for last in RETIRED_NOTE.finditer(ctx):
        pass
    if last is None:
        return {"retired_at": None, "retired_reason": None}
    return {"retired_at": last.group(1), "retired_reason": ctx[last.end():].strip() or None}


def archived_row(row: dict) -> dict:
    return {**list_row(row), **retirement(row)}


def in_scope(row: dict, scope: str) -> bool:
    """scope_predicate()'s scope part: `*` every scope, `global` global only, a project and global."""
    if scope == "*":
        return True
    if scope == "global":
        return row.get("scope") == "global"
    return row.get("scope") in (scope, "global")


SORTS = ("created", "updated", "importance")
ARCHIVED_SORTS = ("archived", *SORTS)   # the first of each is its list's default
DIRS = ("desc", "asc")                  # desc is the default


def _sort_key(sort: str):
    """The row's keys for `sort`, the first None when the row has no value for it."""
    if sort == "archived":
        return lambda r: (retirement(r)["retired_at"], r.get("updated_at") or "", r["id"])
    if sort == "updated":
        return lambda r: (r.get("updated_at") or None, r.get("created_at") or "", r["id"])
    if sort == "importance":
        return lambda r: (r.get("importance"), r.get("created_at") or "", r["id"])
    return lambda r: (r.get("created_at") or None, r["id"])


def sorted_rows(rows: list, sort: str, direction: str) -> list:
    """The rows in `sort` order, `direction` desc or asc; rows without a value for it last either way."""
    key = _sort_key(sort)
    keyed = [(key(r), r) for r in rows]
    desc = direction == "desc"
    have = sorted((kr for kr in keyed if kr[0][0] is not None), key=lambda kr: kr[0], reverse=desc)
    lack = sorted((kr for kr in keyed if kr[0][0] is None), key=lambda kr: kr[0][1:], reverse=desc)
    return [r for _, r in have + lack]


def sort_params(q: dict, archived_view: bool) -> tuple[str, str]:
    allowed = ARCHIVED_SORTS if archived_view else SORTS
    sort = q.get("sort") or allowed[0]
    if sort not in allowed:
        raise Fail(400, f"invalid sort '{sort}': one of {', '.join(allowed)}")
    direction = q.get("dir") or DIRS[0]
    if direction not in DIRS:
        raise Fail(400, f"invalid dir '{direction}': one of {', '.join(DIRS)}")
    return sort, direction


def every_entry(**filters) -> list:
    """Every row list_entries() gives for the filters, read LIMIT_MAX at a time (it writes nothing)."""
    mdb = memory_db()
    rows: list = []
    while True:
        page = checked(mdb.list_entries(limit=LIMIT_MAX, offset=len(rows), **filters))
        rows.extend(page["entries"])
        if not page["entries"] or len(rows) >= page["total"]:
            return rows


def archived(text: str, scope: str, entry_type: str | None) -> list:
    """The retired entries, read through list_entries(active_only=False)."""
    rows = every_entry(entry_type=entry_type, active_only=False, project_scope="*")
    needle = text.lower()
    return [r for r in rows if is_archived(r) and in_scope(r, scope)
            and (not needle or needle in (r.get("content") or "").lower())]


def search(text: str, scope: str, entry_type: str | None) -> list:
    """Every active entry in scope whose content holds `text`, case-blind for ASCII."""
    mdb = memory_db()
    pred_sql, params = mdb.scope_predicate(scope)
    where = f"{pred_sql} AND content LIKE ? ESCAPE '\\'"
    params = [*params, f"%{ticket_db()._escape_like(text)}%"]   # the brain's escaper for ESCAPE '\'
    if entry_type:
        where += " AND type = ?"
        params.append(entry_type)
    conn = sqlite3.connect(f"file:{Path(mdb.DB_PATH).as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(f"SELECT * FROM memory_entries WHERE {where}", params).fetchall()
    finally:
        conn.close()
    return [mdb.row_to_dict(r) for r in rows]


@answers
def list_memory(req: Request) -> tuple[int, dict]:
    q = req.query
    mdb = memory_db()
    scope = q.get("scope") or "*"
    if scope not in ("*", "global"):
        project_or_404(fresh_resolver(), scope)
    entry_type = q.get("type") or None
    if entry_type and entry_type not in mdb.VALID_TYPES:
        raise Fail(400, f"invalid type '{entry_type}': one of {', '.join(mdb.VALID_TYPES)}")
    limit = capped_limit(q, LIST_DEFAULT)
    offset = int_param(q, "offset", 0)
    text = (q.get("q") or "").strip()
    archived_view = q.get("archived") == "1"
    sort, direction = sort_params(q, archived_view)
    if archived_view:
        rows = archived(text, scope, entry_type)
    elif text:
        rows = search(text, scope, entry_type)
    else:
        rows = every_entry(entry_type=entry_type, project_scope=scope)
    page = sorted_rows(rows, sort, direction)[offset:offset + limit]
    shape = archived_row if archived_view else list_row
    return 200, {"entries": [shape(e) for e in page], "total": len(rows)}


def entry_id_param(req: Request) -> int:
    raw = req.params["id"]
    if not (raw.isascii() and raw.isdigit()):
        raise Fail(404, f"Memory entry {raw} not found")
    return int(raw)


def detail_entry(row: dict) -> dict:
    """An entry as the detail and the writes answer it: tags, and its retirement when archived."""
    return {**with_tags(row), **(retirement(row) if is_archived(row) else {})}


@answers
def get_memory(req: Request) -> tuple[int, dict]:
    entry_id = entry_id_param(req)
    chain = checked(memory_db().entry_chain(entry_id), status=404)
    return 200, {
        "entry": detail_entry(chain["entry"]),
        "predecessors": [with_tags(e) for e in chain["predecessors"]],
        "successors": [with_tags(e) for e in chain["successors"]],
        "tree_paths": memory_tree().links_of(entry_id),
    }


def reason_param(body, default: str) -> str:
    """The body's reason, or `default` when there is no body, no reason, or a blank one."""
    if body is None:
        return default
    if not isinstance(body, dict):
        raise Fail(400, 'body must be {"reason": "<text>"} or empty')
    reason = body.get("reason")
    if reason is None:
        return default
    if not isinstance(reason, str):
        raise Fail(400, "reason must be text")
    return reason.strip() or default


def written(entry_id: int, result: dict) -> tuple[int, dict]:
    """The brain's answer to a retire or restore: {entry}, or 404 / 409 with its refusal."""
    if result.get("success"):
        return 200, {"entry": detail_entry(result["entry"])}
    error = str(result.get("error") or "the brain refused the request")
    exists = memory_db().entry_chain(entry_id).get("success")   # a read: no access bookkeeping
    raise Fail(409 if exists else 404, error)


@answers
def retire_memory(req: Request) -> tuple[int, dict]:
    entry_id = entry_id_param(req)
    return written(entry_id, memory_db().retire_entry(entry_id, reason_param(req.body, RETIRE_REASON)))


@answers
def restore_memory(req: Request) -> tuple[int, dict]:
    entry_id = entry_id_param(req)
    return written(entry_id, memory_db().restore_entry(entry_id, reason_param(req.body, RESTORE_REASON)))


register("GET", "/api/memory", list_memory)
register("GET", "/api/memory/:id", get_memory)
register("POST", "/api/memory/:id/retire", retire_memory)
register("POST", "/api/memory/:id/restore", restore_memory)
