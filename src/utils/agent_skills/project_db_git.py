"""
Tool: Project database merge driver (git)
Purpose: Combine two computers' copies of a project's tickets.db or memory.db
         when git merges them, so neither computer's records are lost
         (SIMP-D1-180). Git cannot merge two binary SQLite files; a project
         that commits its databases names this driver for them
         (`.gitattributes` `database/*.db merge=simplex-db`, and
         `git config merge.simplex-db.driver "<python> <this file> merge %O %A %B %P"`).

Usage:
    python src/utils/agent_skills/project_db_git.py merge <base> <ours> <theirs> <path>

The arguments are git's %O %A %B %P. The result is written to <ours> (git's
contract) and the exit is 0. On any failure the exit is 1, <ours> is exactly
as it was (git then reports a conflict and keeps that copy: this computer's
in a merge, the upstream one in a rebase) and one line on stderr says why and
what to do (`git merge --abort`, or `git rebase --abort` when git is
rebasing).

How it merges:
- Kind by content: a file with a `tickets` table is a ticket database, one
  with `memory_entries` a memory store; anything else is refused.
- The three files are copied to a temp folder and each copy is brought to the
  current schema with the brain's own migrations (ticket_db.MIGRATIONS,
  memory_db.MIGRATIONS); a side newer than this code knows is refused. An
  empty or missing base (both sides added the file) is an empty database of
  the same kind: the merge is then two-way.
- The merge works on the copy of ours, with base and theirs attached; the
  result passes integrity_check and foreign_key_check before it replaces
  <ours> (a temp file beside it, then os.replace). The working-tree database
  is never written.

Rules, three-way by id, row by row (memory #687). A row keyed by id present
on both sides: each column changed on one side only takes that side; changed
on both takes the side whose row updated_at is newer; on equal stamps, and
in a table with no such column, the value that sorts higher as text (NULL
lowest), so both computers pick the same one (memory #690). A row one side
added is added. No edit is ever lost (memory #694): a row in the base and
missing on one side was removed or moved by that side (a moved finding, a
moved tree node and a memory moved to another store all leave their old key
behind); it stays removed when the other side left it unchanged since the
base, and is kept as the other side has it when that side changed it. Every
table follows this, the counters aside: a counter row is never removed.
- tickets: notes unioned by entry, ordered by timestamp, then text,
  exact duplicates once; updated_at the newer of the two.
- ticket_findings by (ticket, number): both sides added the same number with
  different content: ours keeps it, theirs takes the next free number on that
  ticket and the ticket gets a note naming the renumbering.
- ticket_counter, memory_counter: per row, the higher value.
- memory_entries by id: tags unioned; content_hash, embedding and
  embedding_model follow the side the content came from. Both columns below
  are UNIQUE, and two computers' stores, each split from its own memory.db,
  can hold the same text under two ids and number their old ids apart. Each
  clash is settled the same way whichever computer merges (memory #689):
  the same content_hash on two rows keeps the older row (created_at, then
  id); the other is closed as superseded by it, its content_hash cleared
  and 'duplicate of <id> on merge' added to its context. The older takes
  the retired or superseded state the newer had on its own side (memory
  #694). The same old_id stays on the row whose id sorts first and is
  cleared on the other. A read (access_count, last_accessed) is not an
  edit: those columns do not count when deciding whether a side changed a
  row, and merge as the higher value (memory #694).
- memory_access_log: distinct rows, as a three-way set; the rows of a
  memory the merge removed go with it, as its links do (reading and filing
  are bookkeeping, not edits: re-filing alone does not keep a moved memory).
- daily_logs by date: a text column changed on both sides keeps ours' lines,
  then theirs' lines not already present; key_events unioned.
- memory_nodes by path (node ids differ between computers): ours keeps its
  ids, a node only theirs has gets a new id. node_keywords by (path, term,
  source), the newer weight on a conflict; memory_node_links by (entry,
  path); both remapped to the result's node ids and merged three-way as sets
  (memory #689): an item in the base that one side removed is removed, an
  item either side added is added, so a re-filed memory does not come back
  under its old node.
- Any other table: by its primary key with the common rule, or a union of
  distinct rows when it has none; a table only theirs has is created.

Dependencies: sqlite3 (stdlib); ticket_db and memory_db for their migrations.
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

sys_path_entry = str(Path(__file__).parent)
if sys_path_entry not in sys.path:
    sys.path.insert(0, sys_path_entry)

try:
    from ._common import run_migrations, utc_now_db
except ImportError:
    from _common import run_migrations, utc_now_db

TICKETS = "tickets"
MEMORY = "memory"
SIDES = ("base", "main", "theirs")       # main is the copy of ours: it becomes the result

_NOTE_SPLIT = re.compile(r"\n\n(?=\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] )")
_NOTE_STAMP = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] ")
_RETRY = "{retry}"     # filled in by merge(): `git merge --abort` or `git rebase --abort`


class MergeError(Exception):
    """A merge that cannot be made: the message says why and what to do."""


def _migrations(kind: str) -> list:
    if kind == TICKETS:
        from tickets import ticket_db
        return ticket_db.MIGRATIONS
    from memory import memory_db
    return memory_db.MIGRATIONS


# ── Inputs ──────────────────────────────────────────────────────────────────

def _tables(con, schema: str = "main") -> list:
    return [r[0] for r in con.execute(
        f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
        f"ORDER BY name").fetchall()]


def _kind_of(path: Path, side: str):
    """TICKETS or MEMORY by the file's tables; None for an empty file or one
    with no table (only a base may be that). MergeError for anything else."""
    if path.stat().st_size == 0:
        return None
    try:
        con = sqlite3.connect(str(path))
        try:
            names = set(_tables(con))
        finally:
            con.close()
    except sqlite3.DatabaseError as e:
        raise MergeError(f"{side} is not a simplex database ({e}); resolve the conflict by hand") from e
    if TICKETS in names:
        return TICKETS
    if "memory_entries" in names:
        return MEMORY
    if not names and side == "base":
        return None
    raise MergeError(f"{side} is not a simplex database (no tickets or memory_entries table); "
                     f"resolve the conflict by hand")


def _bring_to_current(path: Path, kind: str, side: str) -> None:
    """Migrate one copy to the current schema with the brain's own code."""
    migrations = _migrations(kind)
    latest = migrations[-1][0]
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row       # as ticket_db / memory_db run them
    try:
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version > latest:
            raise MergeError(f"{side} is at {kind} schema v{version}, newer than this simplex_mind knows "
                             f"(v{latest}); update simplex_mind on this computer, then {_RETRY}")
        try:
            run_migrations(con, migrations)
        except Exception as e:
            raise MergeError(f"{side} could not be brought to the current schema ({type(e).__name__}: {e}); "
                             f"{_RETRY}") from e
    finally:
        con.close()


def _prepare(base, ours, theirs, work: Path):
    """Copies in `work`, migrated: (kind, base copy, ours copy, theirs copy)."""
    copies = {}
    for side, src in (("ours", ours), ("theirs", theirs)):
        src = Path(src)
        if not src.is_file():
            raise MergeError(f"{side} ({src}) does not exist; resolve the conflict by hand")
        copies[side] = work / f"{side}.db"
        shutil.copyfile(src, copies[side])
    kinds = {}
    for side in ("ours", "theirs"):
        kinds[side] = _kind_of(copies[side], side)
        if kinds[side] is None:
            raise MergeError(f"{side} is not a simplex database (an empty file); resolve the conflict by hand")
    kind = kinds["ours"]
    if kinds["theirs"] != kind:
        raise MergeError(f"ours is a {kind} database and theirs a {kinds['theirs']} one; "
                         f"resolve the conflict by hand")
    copies["base"] = work / "base.db"
    if base and Path(base).is_file():
        shutil.copyfile(base, copies["base"])
        base_kind = _kind_of(copies["base"], "base")
        if base_kind not in (None, kind):
            raise MergeError(f"base is a {base_kind} database and ours a {kind} one; "
                             f"resolve the conflict by hand")
        if base_kind is None:
            copies["base"].unlink()
    # A missing or empty base (both sides added the file): an empty database of
    # the same kind, so the merge is two-way.
    for side in ("base", "ours", "theirs"):
        _bring_to_current(copies[side], kind, side)
    return kind, copies["base"], copies["ours"], copies["theirs"]


# ── Row helpers ─────────────────────────────────────────────────────────────

def _cols(con, schema: str, table: str) -> list:
    return [r[1] for r in con.execute(f'PRAGMA {schema}.table_info("{table}")').fetchall()]


def _has(con, schema: str, table: str) -> bool:
    return con.execute(f"SELECT 1 FROM {schema}.sqlite_master WHERE type = 'table' AND name = ?",
                       (table,)).fetchone() is not None


def _same_columns(con, table: str) -> list:
    cols = _cols(con, "main", table)
    other = _cols(con, "theirs", table)
    if set(cols) != set(other):
        raise MergeError(f"table {table} has different columns on the two sides after migration "
                         f"({sorted(set(cols) ^ set(other))}); resolve the conflict by hand")
    return cols


def _keyed(con, schema: str, table: str, key, sql: str = None) -> dict:
    """{key tuple: row dict} in rowid order; {} when the table is absent."""
    if not _has(con, schema, table):
        return {}
    sql = (sql or 'SELECT * FROM {s}."{t}" ORDER BY rowid').format(s=schema, t=table)
    return {tuple(r[k] for k in key): dict(r) for r in con.execute(sql).fetchall()}


def _conflict(b, o, t, col) -> bool:
    """Changed on both sides (any difference counts when there is no base row)."""
    if o[col] == t[col]:
        return False
    return b is None or (o[col] != b[col] and t[col] != b[col])


def _newer_side(o, t, stamp):
    """'theirs' or 'ours', whichever row's stamp is newer; None on a tie, or
    when the table has no stamp column."""
    ts, os_ = (t.get(stamp) or "") if stamp else "", (o.get(stamp) or "") if stamp else ""
    if ts == os_:
        return None
    return "theirs" if ts > os_ else "ours"


def _text_order(value):
    """The tie-break both computers agree on (memory #690): the value that
    sorts higher as text wins, NULL lowest."""
    return (0, "") if value is None else (1, str(value))


def _three_way(b, o, t, cols, stamp=None, special=None) -> dict:
    """The common rule per column; `special` maps a column to fn(b, o, t, col)."""
    special = special or {}
    winner = _newer_side(o, t, stamp)
    out = {}
    for c in cols:
        if c in special:
            out[c] = special[c](b, o, t, c)
        elif o[c] == t[c]:
            out[c] = o[c]
        elif b is not None and o[c] == b[c]:
            out[c] = t[c]
        elif b is not None and t[c] == b[c]:
            out[c] = o[c]
        elif winner is None:       # same stamp on both rows: the higher text, as on the other computer
            out[c] = max(o[c], t[c], key=_text_order)
        else:
            out[c] = t[c] if winner == "theirs" else o[c]
    return out


def _insert(con, table: str, row: dict) -> int:
    cols = list(row)
    names = ", ".join(f'"{c}"' for c in cols)
    cur = con.execute(f'INSERT INTO main."{table}" ({names}) VALUES ({", ".join("?" * len(cols))})',
                      [row[c] for c in cols])
    return cur.lastrowid


def _update(con, table: str, changes: dict, where: dict) -> None:
    sets = ", ".join(f'"{c}" = ?' for c in changes)
    cond = " AND ".join(f'"{c}" = ?' for c in where)
    con.execute(f'UPDATE main."{table}" SET {sets} WHERE {cond}', [*changes.values(), *where.values()])


def _delete(con, table: str, where: dict) -> None:
    cond = " AND ".join(f'"{c}" = ?' for c in where)
    con.execute(f'DELETE FROM main."{table}" WHERE {cond}', list(where.values()))


def _unchanged(row: dict, base_row: dict, cols) -> bool:
    return all(row[c] == base_row[c] for c in cols)


def _removed_by_ours(base: dict, k, t: dict, cols) -> bool:
    """Theirs' row k is missing from ours: True when the base held it and
    theirs left it unchanged, so ours removed or moved it and it stays
    removed (memory #694). False: theirs added it, or changed it since the
    base, and it is kept as theirs has it."""
    b = base.get(k)
    return b is not None and _unchanged(t, b, cols)


def _removed_by_theirs(base: dict, ours: dict, theirs: dict, cols) -> list:
    """The keys of ours' rows that theirs removed or moved and ours left
    unchanged since the base: they go from the result (memory #694)."""
    return [k for k, o in ours.items()
            if k not in theirs and k in base and _unchanged(o, base[k], cols)]


def _merge_keyed(con, table: str, key, stamp=None, special=None, omit=(), fix=None,
                 bookkeeping=()) -> None:
    """The common rule over `table` keyed by `key` (real columns). `omit`:
    columns never compared or copied (a surrogate id: a row only theirs has
    gets a new one). `fix(row, own_key)` adjusts a row before it is written.
    `bookkeeping`: columns a read updates, which do not count as an edit when
    deciding whether a side changed a row since the base (memory #694)."""
    cols = [c for c in _same_columns(con, table) if c not in omit]
    edited = [c for c in cols if c not in bookkeeping]
    base, ours, theirs = (_keyed(con, s, table, key) for s in SIDES)
    for k in _removed_by_theirs(base, ours, theirs, edited):
        _delete(con, table, dict(zip(key, k)))
    for k, t in theirs.items():
        o = ours.get(k)
        if o is None:
            if not _removed_by_ours(base, k, t, edited):
                row = {c: t[c] for c in cols}
                _insert(con, table, fix(row, None) if fix else row)
            continue
        merged = _three_way(base.get(k), o, t, cols, stamp, special)
        if fix:
            merged = fix(merged, k)
        changes = {c: merged[c] for c in cols if merged[c] != o[c]}
        if changes:
            _update(con, table, changes, dict(zip(key, k)))


def _merge_max(con, table: str, key, value: str) -> None:
    """Per row, the higher `value`; a row only theirs has is added. A counter
    row is never removed: a counter started again would mint ids again."""
    cols = _same_columns(con, table)
    ours = _keyed(con, "main", table, key)
    for k, t in _keyed(con, "theirs", table, key).items():
        o = ours.get(k)
        if o is None:
            _insert(con, table, {c: t[c] for c in cols})
        elif (t[value] or 0) > (o[value] or 0):
            _update(con, table, {value: t[value]}, dict(zip(key, k)))


def _merge_union(con, table: str, omit=()) -> None:
    """Distinct rows (their values, `omit` aside) as a three-way set: theirs'
    rows that ours lacks are added once each, unless the base held them (ours
    removed them); ours' rows that theirs lacks and the base held are removed
    (theirs removed them)."""
    cols = [c for c in _same_columns(con, table) if c not in omit]
    sel = ", ".join(f'"{c}"' for c in cols)

    def values(schema):
        if not _has(con, schema, table):
            return []
        return [tuple(r) for r in con.execute(f'SELECT {sel} FROM {schema}."{table}" ORDER BY rowid').fetchall()]
    base, ours, theirs = set(values("base")), values("main"), values("theirs")
    have, gone = set(ours), set(theirs)
    for r in sorted(have - gone, key=str):
        if r in base:
            con.execute(f'DELETE FROM main."{table}" WHERE ' + " AND ".join(f'"{c}" IS ?' for c in cols), r)
    for r in theirs:
        if r not in have and r not in base:
            _insert(con, table, dict(zip(cols, r)))
            have.add(r)


def _primary_key(con, table: str) -> list:
    rows = con.execute(f'PRAGMA main.table_info("{table}")').fetchall()
    return [r[1] for r in sorted((r for r in rows if r[5]), key=lambda r: r[5])]


def _merge_other(con, table: str, done: set) -> None:
    """A table no rule names: the common rule by its primary key, or a union of
    distinct rows when it has none."""
    if table in done:
        return
    stamp = "updated_at" if "updated_at" in _cols(con, "main", table) else None
    key = _primary_key(con, table)
    if key:
        _merge_keyed(con, table, key, stamp)
    else:
        _merge_union(con, table)


def _tables_only_theirs(con) -> None:
    """A table only theirs has is created from its DDL, rows and all."""
    ours = set(_tables(con, "main"))
    for name, sql in con.execute("SELECT name, sql FROM theirs.sqlite_master WHERE type = 'table' "
                                 "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
        if name not in ours:
            con.execute(sql)
            con.execute(f'INSERT INTO main."{name}" SELECT * FROM theirs."{name}"')


# ── Value rules ─────────────────────────────────────────────────────────────

def _note_entries(text) -> list:
    return _NOTE_SPLIT.split(text) if text else []


def _note_stamp(entry: str) -> str:
    m = _NOTE_STAMP.match(entry)
    return m.group(1) if m else ""


def union_notes(ours, theirs):
    """Ticket notes ('[<timestamp>] <text>' entries separated by a blank line,
    as ticket_db writes them): both sides' entries, ordered by timestamp,
    exact duplicates once. A side that already holds every entry is kept as
    it is."""
    o, t = _note_entries(ours), _note_entries(theirs)
    if set(t) <= set(o):
        return ours
    if set(o) <= set(t):
        return theirs
    seen, entries = set(), []
    for e in o + t:
        if e not in seen:
            seen.add(e)
            entries.append(e)
    entries.sort(key=lambda e: (_note_stamp(e), e))   # one timestamp: by text, the same on both computers
    return "\n\n".join(entries)


def _json_list(text):
    if text is None:
        return []
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, list) else None


def _higher(b, o, t, col):
    """Read bookkeeping (access_count, last_accessed): the higher value, NULL
    lowest, whichever side has it."""
    values = [v for v in (o[col], t[col]) if v is not None]
    return max(values) if values else None


def _union_json(b, o, t, col):
    """JSON lists unioned: ours' order, then theirs' items it lacks. A value
    that is not a JSON list falls back to the common rule."""
    ol, tl = _json_list(o[col]), _json_list(t[col])
    if ol is None or tl is None:
        return _three_way(b, o, t, [col])[col]
    out = ol + [x for x in tl if x not in ol]
    if out == ol:
        return o[col]
    if out == tl:
        return t[col]
    return json.dumps(out)


def _union_lines(b, o, t, col):
    """Changed on both sides: ours' lines, then theirs' lines not already
    present. Otherwise the common rule."""
    if not _conflict(b, o, t, col):
        return _three_way(b, o, t, [col])[col]
    if o[col] is None or t[col] is None:
        return o[col] if t[col] is None else t[col]
    lines = str(o[col]).splitlines()
    have = set(lines)
    return "\n".join(lines + [x for x in str(t[col]).splitlines() if x not in have])


def _union_json_on_conflict(b, o, t, col):
    if not _conflict(b, o, t, col):
        return _three_way(b, o, t, [col])[col]
    return _union_json(b, o, t, col)


# ── Tickets ─────────────────────────────────────────────────────────────────

def _merge_findings(con) -> None:
    """ticket_findings by (ticket, number). Both sides added the same number
    to a ticket (absent from the base) with different content: ours keeps the
    number, theirs takes the next free one on that ticket (above both sides'
    numbers, so no later finding of theirs meets it) and the ticket gets a
    note naming the renumbering."""
    table, key = "ticket_findings", ("ticket_id", "seq")
    cols = [c for c in _same_columns(con, table) if c != "id"]
    content = [c for c in cols if c not in key]
    base, ours, theirs = (_keyed(con, s, table, key) for s in SIDES)
    # A merge or its undo moves a finding to another (ticket, number): the
    # side that moved it no longer has the old key (memory #694).
    for k in _removed_by_theirs(base, ours, theirs, cols):
        _delete(con, table, dict(zip(key, k)))
    top = {}
    for tid, seq in list(ours) + list(theirs):
        top[tid] = max(top.get(tid, 0), seq)
    for k, t in theirs.items():
        o = ours.get(k)
        if o is None:
            if not _removed_by_ours(base, k, t, cols):
                _insert(con, table, {c: t[c] for c in cols})
        elif k not in base and any(o[c] != t[c] for c in content):
            tid, seq = k
            top[tid] += 1
            _insert(con, table, {**{c: t[c] for c in cols}, "seq": top[tid]})
            _renumber_note(con, tid, seq, top[tid])
        else:
            merged = _three_way(base.get(k), o, t, cols)
            changes = {c: merged[c] for c in cols if merged[c] != o[c]}
            if changes:
                _update(con, table, changes, dict(zip(key, k)))


def _renumber_note(con, ticket_id: str, old: int, new: int) -> None:
    row = con.execute("SELECT notes FROM main.tickets WHERE id = ?", (ticket_id,)).fetchone()
    if row is None:
        return
    stamp = utc_now_db()
    prior = row[0] or ""
    note = f"[{stamp}] finding F{old} from the other computer renumbered to F{new} on merge"
    con.execute("UPDATE main.tickets SET notes = ?, updated_at = ? WHERE id = ?",
                (f"{prior}\n\n{note}" if prior else note, stamp, ticket_id))


def _newer(b, o, t, col):
    return max((v for v in (o[col], t[col]) if v is not None), default=None)


def _notes(b, o, t, col):
    return union_notes(o[col], t[col])


def merge_tickets(con) -> None:
    """Every table of a ticket database, the rule each gets (module docstring)."""
    _merge_keyed(con, "tickets", ("id",), "updated_at", {"notes": _notes, "updated_at": _newer})
    _merge_findings(con)
    _merge_max(con, "ticket_counter", ("id",), "next_num")
    done = {"tickets", "ticket_findings", "ticket_counter"}
    for table in _tables(con, "main"):
        _merge_other(con, table, done)
    _tables_only_theirs(con)


# ── Memory ──────────────────────────────────────────────────────────────────

_CONTENT_UNIT = ("content_hash", "embedding", "embedding_model")
# What a read updates (memory_db.get_entry, memory_recall's touch): not an
# edit (memory #694). Neither touch bumps updated_at.
_READ_BOOKKEEPING = ("access_count", "last_accessed")


def _close_duplicate(row: dict, winner: str) -> dict:
    """The row closed as a duplicate of `winner` (memory #689). An existing
    superseded_by is kept: the row's own chain is not rewritten."""
    note = f"duplicate of {winner} on merge"
    ctx = row.get("context")
    row.update(is_active=0, content_hash=None)
    if row.get("superseded_by") is None:
        row["superseded_by"] = winner
    if note not in (ctx or ""):
        row["context"] = f"{ctx}; {note}" if ctx else note
    return row


def _state_from_twin(older: dict, newer: dict) -> dict:
    """The retired or superseded state the older twin takes from the newer
    (memory #694): only when the newer was closed on its own side, never when
    the twin rule closed it in an earlier merge."""
    own = f"duplicate of {older['id']} on merge" not in (newer.get("context") or "")
    if not older.get("is_active") or newer.get("is_active") or not own:
        return {}
    taken = {"is_active": 0}
    if older.get("expires_at") is None and newer.get("expires_at") is not None:
        taken["expires_at"] = newer["expires_at"]
    if older.get("superseded_by") is None and newer.get("superseded_by") not in (None, older["id"]):
        taken["superseded_by"] = newer["superseded_by"]
    return taken


def _settle_unique(con, row: dict) -> None:
    """The row about to be written against the result's other rows, the
    same way on both computers: the same content_hash keeps the older row
    (created_at, then id) active and closes the other as its duplicate; the
    same old_id stays on the row whose id sorts first."""
    entry_id = row["id"]
    if row.get("content_hash") is not None:
        other = con.execute("SELECT * FROM main.memory_entries WHERE content_hash = ? AND id != ?",
                            (row["content_hash"], entry_id)).fetchone()
        if other is not None:
            other = dict(other)
            if (row.get("created_at") or "", entry_id) < (other.get("created_at") or "", other["id"]):
                row.update(_state_from_twin(row, other))
                closed = _close_duplicate(dict(other), entry_id)
                _update(con, "memory_entries", {c: closed[c] for c in
                                                ("is_active", "superseded_by", "content_hash", "context")},
                        {"id": other["id"]})
            else:
                taken = _state_from_twin(other, row)
                if taken:
                    _update(con, "memory_entries", taken, {"id": other["id"]})
                _close_duplicate(row, other["id"])
    if row.get("old_id") is not None:
        other = con.execute("SELECT id FROM main.memory_entries WHERE old_id = ? AND id != ?",
                            (row["old_id"], entry_id)).fetchone()
        if other is not None:
            if entry_id < other[0]:
                _update(con, "memory_entries", {"old_id": None}, {"id": other[0]})
            else:
                row["old_id"] = None


def _entry_fix(con):
    """memory_entries: the content's hash and embedding come from the side
    the content came from; a content_hash or old_id another row of the result
    already holds (both UNIQUE) is settled by _settle_unique."""
    sides = {}

    def fix(row, k):
        if k is not None:
            o, t = sides["main"][k], sides["theirs"][k]
            if o["content"] != t["content"]:
                src = o if row["content"] == o["content"] else t
                for c in _CONTENT_UNIT:
                    row[c] = src[c]
        _settle_unique(con, row)
        return row
    return fix, sides


def _merge_entries(con) -> None:
    fix, sides = _entry_fix(con)
    sides["main"] = _keyed(con, "main", "memory_entries", ("id",))
    sides["theirs"] = _keyed(con, "theirs", "memory_entries", ("id",))
    _merge_keyed(con, "memory_entries", ("id",), "updated_at",
                 {"tags": _union_json, **{c: _higher for c in _READ_BOOKKEEPING}}, fix=fix,
                 bookkeeping=_READ_BOOKKEEPING)


_BY_PATH = ('SELECT x.*, n.path AS _path FROM {s}."{t}" x '
            'LEFT JOIN {s}.memory_nodes n ON n.id = x.node_id ORDER BY x.rowid')


def _merge_by_path(con, table: str, key, ours: dict, stamp=None, gone=frozenset()) -> None:
    """node_keywords / memory_node_links: rows keyed with their node's path in
    place of its id (`_path` in `key`), written with the result's node id, as
    a three-way set: a row in the base that one side removed is removed unless
    the other side changed it, a row either side added is added (memory #689,
    #694). `ours` is read before the nodes are merged, while every row of
    ours still finds its node's path. `gone`: memories the merge removed;
    theirs' rows for them are not added (filing is bookkeeping, not an edit)."""
    cols = [c for c in _same_columns(con, table) if c != "node_id"]
    base, theirs = (_keyed(con, s, table, key, _BY_PATH) for s in ("base", "theirs"))
    compared = [c for c in cols if c not in key]
    ids = dict(con.execute("SELECT path, id FROM main.memory_nodes").fetchall())
    for k, t in theirs.items():
        if t["_path"] is None:
            raise MergeError(f"theirs' {table} row points at node {t['node_id']}, which does not exist; "
                             f"resolve the conflict by hand")
        if t.get("entry_id") in gone:
            continue
        o = ours.get(k)
        if o is None:
            if not _removed_by_ours(base, k, t, compared):
                if t["_path"] not in ids:
                    raise MergeError(_under_moved_node(table, t["_path"], "the other side's", "this side"))
                _insert(con, table, {**{c: t[c] for c in cols}, "node_id": ids[t["_path"]]})
            continue
        merged = _three_way(base.get(k), o, t, compared, stamp)
        changes = {c: v for c, v in merged.items() if v != o[c]}
        if changes:
            _update(con, table, changes, _where(o, key))
    for k in _removed_by_theirs(base, ours, theirs, compared):
        _delete(con, table, _where(ours[k], key))


def _under_moved_node(table: str, path: str, whose: str, mover: str) -> str:
    return (f"{whose} {table} row is under node {path}, which {mover} moved or removed; "
            f"resolve the conflict by hand")


def _check_left_under_moved_nodes(con, table: str, key, ours: dict) -> None:
    """An ours row the merge kept under a node the other side moved or
    removed: the same named refusal theirs' rows get, so both computers see
    it (the generic foreign_key_check line would say to pull again). A row
    that already pointed at no node is left to that check."""
    nodes = {r[0] for r in con.execute("SELECT id FROM main.memory_nodes").fetchall()}
    for o in ours.values():
        if o["_path"] is None or o["node_id"] in nodes:
            continue
        cond = _where(o, key)
        if con.execute(f'SELECT 1 FROM main."{table}" WHERE ' + " AND ".join(f'"{c}" = ?' for c in cond),
                       list(cond.values())).fetchone():
            raise MergeError(_under_moved_node(table, o["_path"], "this side's", "the other side"))


def _where(row: dict, key) -> dict:
    """The result row's own columns for a path-keyed row: node_id for _path."""
    where = {c: row[c] for c in key if c != "_path"}
    where["node_id"] = row["node_id"]
    return where


def merge_memory(con) -> None:
    """Every table of a memory store, the rule each gets (module docstring)."""
    before = {r[0] for r in con.execute("SELECT id FROM main.memory_entries UNION "
                                        "SELECT id FROM theirs.memory_entries").fetchall()}
    _merge_entries(con)
    _merge_union(con, "memory_access_log", omit=("id",))
    # Reading and filing a memory the other side moved away are bookkeeping,
    # not edits: its access-log rows and its links in this store go with it
    # (memory #694 and its follow-ups).
    after = {r[0] for r in con.execute("SELECT id FROM main.memory_entries").fetchall()}
    gone = before - after
    for entry_id in sorted(gone):
        con.execute("DELETE FROM main.memory_access_log WHERE memory_id = ?", (entry_id,))
    _merge_keyed(con, "daily_logs", ("date",), "updated_at",
                 {"summary": _union_lines, "raw_log": _union_lines, "key_events": _union_json_on_conflict},
                 omit=("id",))
    _merge_max(con, "memory_counter", ("prefix",), "next_num")
    by_path = {"node_keywords": ("_path", "term", "source"), "memory_node_links": ("entry_id", "_path")}
    ours = {t: _keyed(con, "main", t, k, _BY_PATH) for t, k in by_path.items()}
    _merge_keyed(con, "memory_nodes", ("path",), "updated_at", omit=("id",))
    _merge_by_path(con, "node_keywords", by_path["node_keywords"], ours["node_keywords"], "created_at")
    _merge_by_path(con, "memory_node_links", by_path["memory_node_links"], ours["memory_node_links"],
                   gone=gone)
    for entry_id in sorted(gone):
        con.execute("DELETE FROM main.memory_node_links WHERE entry_id = ?", (entry_id,))
    for table, key in by_path.items():
        _check_left_under_moved_nodes(con, table, key, ours[table])
    done = {"memory_entries", "memory_access_log", "daily_logs", "memory_counter", "memory_nodes",
            "node_keywords", "memory_node_links"}
    for table in _tables(con, "main"):
        _merge_other(con, table, done)
    _tables_only_theirs(con)


MERGERS = {TICKETS: merge_tickets, MEMORY: merge_memory}


# ── Result ──────────────────────────────────────────────────────────────────

def _verify(path: Path) -> None:
    """integrity_check and foreign_key_check on the merged file."""
    con = sqlite3.connect(str(path))
    try:
        integrity = [r[0] for r in con.execute("PRAGMA integrity_check").fetchall()]
        if integrity != ["ok"]:
            raise MergeError(f"the merged result failed integrity_check ({integrity[0]}); {_RETRY}")
        bad = con.execute("PRAGMA foreign_key_check").fetchall()
        if bad:
            raise MergeError(f"the merged result failed foreign_key_check ({len(bad)} row(s), first in "
                             f"{bad[0][0]} rowid {bad[0][1]} -> {bad[0][2]}); {_RETRY}")
    finally:
        con.close()


def _merge_into(result: Path, base: Path, theirs: Path, kind: str) -> None:
    con = sqlite3.connect(str(result))
    con.row_factory = sqlite3.Row
    try:
        # One self-contained file: no -wal beside the result (the brain's tools
        # switch it back to WAL when they open it).
        con.execute("PRAGMA journal_mode=DELETE")
        con.execute("ATTACH DATABASE ? AS base", (str(base),))
        con.execute("ATTACH DATABASE ? AS theirs", (str(theirs),))
        con.execute("BEGIN")
        MERGERS[kind](con)
        con.commit()
        con.execute("DETACH DATABASE base")
        con.execute("DETACH DATABASE theirs")
    finally:
        con.close()


def _replace(result: Path, ours: Path) -> None:
    """Replace <ours> with `result` through a temp file beside it (os.replace
    does not cross file systems)."""
    fd, tmp = tempfile.mkstemp(dir=str(ours.parent), prefix=f".{ours.name}.", suffix=".merge")
    os.close(fd)
    try:
        shutil.copyfile(result, tmp)
        shutil.copymode(ours, tmp)
        os.replace(tmp, ours)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _rebasing() -> bool:
    """True while git is rebasing (its rebase-merge or rebase-apply state
    folder exists): <ours> is then the upstream copy, not this computer's."""
    try:
        out = subprocess.run(["git", "rev-parse", "--git-dir"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    if out.returncode != 0 or not out.stdout.strip():
        return False
    git_dir = Path(out.stdout.strip())
    if not git_dir.is_absolute():
        git_dir = Path.cwd() / git_dir
    return (git_dir / "rebase-merge").is_dir() or (git_dir / "rebase-apply").is_dir()


def _failure_line(path, why: str) -> str:
    """The one stderr line: why, what to do, and which copy git keeps."""
    if _rebasing():
        retry, kept = ("run `git rebase --abort` to undo the pull and pull again once it is fixed",
                       "git keeps the upstream copy, not this computer's, and marks the file as conflicted: "
                       "do not continue the rebase")
    else:
        retry, kept = ("run `git merge --abort` to undo the pull and pull again once it is fixed",
                       "this computer's copy is kept and git marks the file as conflicted")
    return f"simplex-db merge {path}: {why.replace(_RETRY, retry)} ({kept})"


def merge(base, ours, theirs, path) -> int:
    """git's merge driver: 0 with the result in <ours>, else 1 with <ours>
    untouched and one line on stderr."""
    ours = Path(ours)
    try:
        with tempfile.TemporaryDirectory(prefix="simplex-db-merge-") as tmp:
            kind, base_copy, result, theirs_copy = _prepare(base, ours, theirs, Path(tmp))
            _merge_into(result, base_copy, theirs_copy, kind)
            _verify(result)
            _replace(result, ours)
    except MergeError as e:
        print(_failure_line(path, str(e)), file=sys.stderr)
        return 1
    except Exception as e:
        print(_failure_line(path, f"failed ({type(e).__name__}: {e}); {_RETRY}"), file=sys.stderr)
        return 1
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if len(argv) != 5 or argv[0] != "merge":
        print("usage: project_db_git.py merge <base> <ours> <theirs> <path>  (git's %O %A %B %P)",
              file=sys.stderr)
        return 1
    return merge(*argv[1:])


if __name__ == "__main__":
    sys.exit(main())
