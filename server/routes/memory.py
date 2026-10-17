"""GET /api/memory and /api/memory/:id. They never write access bookkeeping (ruling R-D3, memory #369).

    /api/memory?q=&scope=&type=&limit=&offset=
        {entries: [{id, type, importance, scope, content, tags, created_at, superseded_by,
                    ticket_ids}], total}
    /api/memory/:id
        {entry, predecessors, successors, tree_paths}

- memory_db.get_entry() and search_entries() both write memory_access_log (get_entry also bumps
  access_count), and memory_recall's hook functions log; none of them is called here.
- A list is memory_db.list_entries(). A search (`q` not empty) is this server's own query on a
  read-only connection to memory_db.DB_PATH: `scope_predicate AND content LIKE ? ESCAPE '\\'`,
  the text escaped, newest-important first like list_entries.
- scope: `*` (the default) every scope, `global` global only, a project name that project plus
  global: exactly memory_db.scope_predicate()'s values. Any other name is an unknown project.
- ticket_ids are the ticket ids among the entry's tags, where `memory_write.py --ticket` puts
  them (memory_recall._tickets_in_tags, a pure helper).
- The chain is memory_db.entry_chain(); tree_paths is memory_tree.links_of(), the active tree
  nodes the entry hangs under.
"""

import json
import sqlite3
from pathlib import Path

from server.app import Request, register
from server.routes.common import (Fail, answers, capped_limit, checked, fresh_resolver, int_param, memory_db,
                                  memory_recall, memory_tree, project_or_404, ticket_db)

LIST_DEFAULT = 100   # list_entries()'s own default
LIST_FIELDS = ("id", "type", "importance", "scope", "content", "created_at", "superseded_by")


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


def search(text: str, scope: str, entry_type: str | None, limit: int, offset: int) -> tuple[list, int]:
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
        rows = conn.execute(f"SELECT * FROM memory_entries WHERE {where} "
                            "ORDER BY importance DESC, created_at DESC LIMIT ? OFFSET ?",
                            [*params, limit, offset]).fetchall()
        total = conn.execute(f"SELECT COUNT(*) FROM memory_entries WHERE {where}", params).fetchone()[0]
    finally:
        conn.close()
    return [mdb.row_to_dict(r) for r in rows], total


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
    if text:
        entries, total = search(text, scope, entry_type, limit, offset)
    else:
        result = checked(mdb.list_entries(entry_type=entry_type, limit=limit, offset=offset, project_scope=scope))
        entries, total = result["entries"], result["total"]
    return 200, {"entries": [list_row(e) for e in entries], "total": total}


@answers
def get_memory(req: Request) -> tuple[int, dict]:
    raw = req.params["id"]
    if not (raw.isascii() and raw.isdigit()):
        raise Fail(404, f"Memory entry {raw} not found")
    entry_id = int(raw)
    chain = checked(memory_db().entry_chain(entry_id), status=404)
    return 200, {
        "entry": with_tags(chain["entry"]),
        "predecessors": [with_tags(e) for e in chain["predecessors"]],
        "successors": [with_tags(e) for e in chain["successors"]],
        "tree_paths": memory_tree().links_of(entry_id),
    }


register("GET", "/api/memory", list_memory)
register("GET", "/api/memory/:id", get_memory)
