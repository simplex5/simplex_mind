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
    python src/utils/agent_skills/project_db_git.py checkpoint <repo> [--stage]   # the pre-commit hook
    python src/utils/agent_skills/project_db_git.py restage <repo>                # the post-commit hook
    python src/utils/agent_skills/project_db_git.py check <repo>                  # post-merge, post-checkout
    simplex project db setup <name> [--apply] | pull <name> [--commit] | status [<name>]

Switching a project on (piece 5b): its projects.yaml entry says
`commit_db: true` (project_resolver.commits_db). `setup` refuses without the
key, outside a git repo's top, on a ref file whose `- Pushing:` line is
`never` (or that cannot be read) and on a .gitignore that ignores the
databases by any line but a database/ one. Without --apply it prints what it
would change; with --apply it changes it. Each change sits in a marked
`# simplex_mind commit_db` block and is idempotent: .gitignore (a database/
line rewritten to database/*, the two files re-included, their -wal, -shm and
-journal ignored), .gitattributes (merge=simplex-db -diff), this computer's
.git/config driver and .git/hooks (pre-commit: `checkpoint --stage`; a busy
connection stops the commit; post-commit: `restage`, git's index entry of
each database set to HEAD's copy, so a commit that named other files leaves
no older database in the index; post-merge and
post-checkout: `check`). A
foreign shell hook gets the block at its end; any other foreign hook refuses.
The first commit is the user's: the command prints it. `pull` checkpoints,
refuses while a -wal holds frames, refuses while a database has changes not
committed (--commit commits the two databases alone first, with "chore:
databases before pull", refused while other files are staged; never
pushes), runs git pull, then the integrity check.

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
import shlex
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
    from ._common import run_migrations, utc_now_db, connect_db, real_db_path
except ImportError:
    from _common import run_migrations, utc_now_db, connect_db, real_db_path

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
        con = connect_db(str(path))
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
    con = connect_db(str(path))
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
    con = connect_db(str(path))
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
    con = connect_db(str(result))
    con.row_factory = sqlite3.Row
    try:
        # One self-contained file: no -wal beside the result (the brain's tools
        # switch it back to WAL when they open it).
        con.execute("PRAGMA journal_mode=DELETE")
        con.execute("ATTACH DATABASE ? AS base", (real_db_path(base),))
        con.execute("ATTACH DATABASE ? AS theirs", (real_db_path(theirs),))
        con.execute("BEGIN")
        MERGERS[kind](con)
        con.commit()
        con.execute("DETACH DATABASE base")
        con.execute("DETACH DATABASE theirs")
    finally:
        con.close()


def _replace(result: Path, ours: Path) -> None:
    """Replace <ours> with `result` through a temp file beside it (os.replace
    does not cross file systems). A symlinked <ours> stays a link: the real
    file it points at is what is replaced (SIMP-D2-236)."""
    ours = Path(real_db_path(ours))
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


# ── Switching a project on (SIMP-D1-180, piece 5b) ──────────────────────────
#
# A project whose projects.yaml entry says `commit_db: true` commits its two
# databases to its own repo. `setup` wires the repo (dry run unless --apply),
# `checkpoint` is the pre-commit hook's call, `check` the post-merge and
# post-checkout hooks' call, `pull` the safe pull and `status` the state.

REPO_ROOT = Path(__file__).resolve().parents[3]
DRIVER = Path(__file__).resolve()
DATABASES = ("database/tickets.db", "database/memory.db")      # project_resolver's two paths, repo-relative
TEMP_FILES = tuple(f"{db}{suffix}" for db in DATABASES for suffix in ("-wal", "-shm", "-journal"))
MARK = "# simplex_mind commit_db"
MARK_END = "# simplex_mind commit_db end"
DRIVER_NAME = "simplex_mind: project databases merged by id"
HOOKS = ("pre-commit", "post-commit", "post-merge", "post-checkout")
CHECKPOINT_TIMEOUT = 2.0        # seconds a checkpoint waits for a busy connection
_PULL_ENV = "SIMPLEX_DB_PULL"   # set for git pull's hooks by `pull`, which runs the check itself
# A .gitignore line ignoring the whole folder: git cannot re-include a file
# under it, so it is rewritten to database/* (the folder's contents).
_FOLDER_LINES = ("database", "database/", "/database", "/database/")
_CONTENTS_LINES = ("database/*", "/database/*")
_SHELL_HOOK = re.compile(r"^#!\s*(?:\S*/)?(?:env\s+)?(?:\S*/)?(?:sh|bash|dash|zsh|ksh)(?:\s|$)")
_EXIT_LINE = re.compile(r"^\s*exit\b")
_FIRST_COMMIT = "Track the simplex_mind databases (commit_db)"
PULL_COMMIT = "chore: databases before pull"
# Git judges a commit empty before it counts what the pre-commit hook staged
# (piece 5b F-a): a commit of the databases alone stages them first.
STAGE_FIRST = ("A commit of the databases alone: git add database/tickets.db database/memory.db first (or git "
               "commit -a); git counts nothing the hook stages when nothing else is staged")

_GITIGNORE_BLOCK = [
    "# The project's databases are tracked (simplex project db setup); their temp files never are.",
    "!database/tickets.db",
    "!database/memory.db",
    "database/*.db-wal",
    "database/*.db-shm",
    "database/*.db-journal",
]
_GITATTRIBUTES_BLOCK = [
    "# The project's databases merge by id (simplex_mind's merge driver; simplex project db setup).",
    "database/tickets.db merge=simplex-db -diff",
    "database/memory.db merge=simplex-db -diff",
]


class SetupError(Exception):
    """The command cannot go ahead: the message says why."""


def brain_python(brain: Path = REPO_ROOT):
    """This brain's venv interpreter (venv/Scripts/python.exe on Windows,
    venv/bin/python elsewhere), or None when it is not there."""
    exe = brain / "venv" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
    return exe if exe.is_file() else None


def _sh(path) -> str:
    """A path as a word of git's shell (sh, Git Bash's on Windows), quoted
    when it holds a space or anything else the shell would read."""
    return shlex.quote(Path(path).as_posix())


def driver_command(python) -> str:
    """merge.simplex-db.driver: the venv Python, this file, git's %O %A %B %P."""
    return f"{_sh(python)} {_sh(DRIVER)} merge %O %A %B %P"


def _hook_block(hook: str, python) -> list:
    if hook == "pre-commit":
        return [MARK, "# Checkpoints the project's databases and stages them when they changed "
                      "(simplex project db setup).",
                f"{_sh(python)} {_sh(DRIVER)} checkpoint . --stage || exit 1", MARK_END]
    if hook == "post-commit":
        return [MARK, "# Sets the databases in git's index to the commit's copies (a commit that named other "
                      "files; simplex project db setup).",
                f"{_sh(python)} {_sh(DRIVER)} restage .", MARK_END]
    return [MARK, "# Integrity check of the project's databases after git replaced them "
                  "(simplex project db setup).",
            f"{_sh(python)} {_sh(DRIVER)} check .", MARK_END]


def _run_git(repo, *args, timeout=30):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def _git_out(repo, *args):
    """git's stdout stripped, or None when it fails or cannot run."""
    try:
        r = _run_git(repo, *args)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


# ── Files and marked blocks ─────────────────────────────────────────────────

def _read_lines(path: Path):
    """(lines, newline, existed): a missing file is no lines; the newline is
    the file's own (CRLF kept)."""
    if not path.is_file():
        return [], "\n", False
    text = path.read_text(encoding="utf-8")
    return text.splitlines(), ("\r\n" if "\r\n" in text else "\n"), True


def _block_span(lines: list, where: str):
    """(start, end) of the marked block, end inclusive; None when there is
    none. SetupError when its end line is missing (the file was edited by hand)."""
    starts = [i for i, line in enumerate(lines) if line.strip() == MARK]
    if not starts:
        return None
    start = starts[0]
    for i in range(start + 1, len(lines)):
        if lines[i].strip() == MARK_END:
            return start, i
    raise SetupError(f"{where} has a '{MARK}' line with no '{MARK_END}' line after it; "
                     f"fix the block by hand, then run the setup again")


def _without_block(lines: list, where: str) -> list:
    span = _block_span(lines, where)
    return list(lines) if span is None else lines[:span[0]] + lines[span[1] + 1:]


def _own_lines(lines: list, where: str) -> list:
    """The lines that are not ours: the block taken out, trailing blank lines too."""
    out = _without_block(lines, where)
    while out and not out[-1].strip():
        out.pop()
    return out


def _with_block(lines: list, block: list, where: str) -> list:
    """The lines with the marked block at their end: an existing block is
    taken out and the current one added last, after one blank line. A file
    whose block already is that, last, comes back unchanged."""
    out = _own_lines(lines, where)
    return out + ([""] if out else []) + block


def _join(lines: list, newline: str) -> str:
    return newline.join(lines) + newline if lines else ""


# ── .gitignore ──────────────────────────────────────────────────────────────

def _git_path(repo: Path, name: str) -> Path:
    out = _git_out(repo, "rev-parse", "--git-path", name)
    if out is None:
        raise SetupError(f"cannot ask git where {name} is in {repo}")
    path = Path(out)
    return path if path.is_absolute() else repo / path


def _check_ignore(repo: Path, paths, excludes: str = None) -> dict:
    """{path: (source, line, pattern) of the rule that ignores it, or None}
    by git's own rules (check-ignore --no-index: patterns, not the index)."""
    cmd = ["git", "-C", str(repo)]
    if excludes:
        cmd += ["-c", f"core.excludesFile={excludes}"]
    try:
        r = subprocess.run(cmd + ["check-ignore", "--no-index", "-v", "-n", "-z", "--stdin"],
                           input="".join(f"{p}\0" for p in paths), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        raise SetupError(f"cannot run git check-ignore ({type(e).__name__}: {e})") from e
    if r.returncode not in (0, 1):
        raise SetupError(f"git check-ignore failed in {repo}: {(r.stderr.strip().splitlines() or ['?'])[0]}")
    fields = r.stdout.split("\0")
    out = {}
    for i in range(0, len(fields) - 3, 4):
        source, line, pattern, path = fields[i:i + 4]
        # git joins XDG_CONFIG_HOME and "/git/ignore", mixed separators on Windows: one style
        source = Path(source).as_posix() if source else source
        out[path] = (source, line, pattern) if pattern and not pattern.startswith("!") else None
    return out


def _simulate_ignore(repo: Path, gitignore_lines: list, paths) -> dict:
    """_check_ignore for `paths` as git would answer with `gitignore_lines`
    as the repo's .gitignore and everything else as it is (database/.gitignore,
    .git/info/exclude, core.excludesFile, the global excludes file), in a
    temp repo: the real one is not written."""
    excludes = _git_out(repo, "config", "--path", "--get", "core.excludesFile")
    with tempfile.TemporaryDirectory(prefix="simplex-db-ignore-") as tmp:
        sim = Path(tmp)
        try:
            r = subprocess.run(["git", "init", "-q", str(sim)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=30)
        except (OSError, subprocess.SubprocessError) as e:
            raise SetupError(f"cannot run git init ({type(e).__name__}: {e})") from e
        if r.returncode != 0:
            raise SetupError(f"git init failed in a temp folder: {r.stderr.strip()}")
        (sim / ".gitignore").write_text(_join(gitignore_lines, "\n"), encoding="utf-8")
        (sim / "database").mkdir()
        nested = repo / "database" / ".gitignore"
        if nested.is_file():
            shutil.copyfile(nested, sim / "database" / ".gitignore")
        exclude = _git_path(repo, "info/exclude")
        if exclude.is_file():
            target = _git_path(sim, "info/exclude")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(exclude, target)
        return _check_ignore(sim, paths, excludes)


def _plan_gitignore(repo: Path, plan) -> None:
    where = ".gitignore"
    path = repo / where
    lines, newline, _ = _read_lines(path)
    span = _block_span(lines, where)
    inside = set(range(span[0], span[1] + 1)) if span else set()
    # The databases ignored some other way than a database/ line (a *.db line,
    # a global excludes file): the user's to change, never edited here. Lines
    # are blanked, not dropped, so a line number git names is the file's own.
    others = ["" if i in inside or line.strip() in _FOLDER_LINES + _CONTENTS_LINES else line
              for i, line in enumerate(lines)]
    for db, rule in _simulate_ignore(repo, others, DATABASES).items():
        if rule:
            source, number, pattern = rule
            plan.refuse(f"{db} is ignored by {source} line {number} ({pattern!r}), not by a database/ line; "
                        f"the setup does not edit that: change it so it no longer matches {db} (or add the "
                        f"line !{db} after it in .gitignore), then run the setup again")
    if plan.errors:
        return
    new, rewrites = [], []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if i not in inside and stripped in _FOLDER_LINES:
            wanted = ("/" if stripped.startswith("/") else "") + "database/*"
            new.append(f'{MARK}: was "{stripped}"; git cannot re-include a file under an ignored folder')
            new.append(wanted)
            rewrites.append((i + 1, stripped, wanted))
        else:
            new.append(line)
    new = _with_block(new, [MARK] + _GITIGNORE_BLOCK + [MARK_END], where)
    after = _simulate_ignore(repo, new, DATABASES + TEMP_FILES)
    for db in DATABASES:
        if after.get(db):
            source, number, pattern = after[db]
            plan.refuse(f"{db} would still be ignored after the setup, by {source} line {number} ({pattern!r}); "
                        f"change that line, then run the setup again")
    for temp in TEMP_FILES:
        if not after.get(temp):
            plan.refuse(f"{temp} would not be ignored after the setup (a later rule un-ignores it); "
                        f"change that rule, then run the setup again")
    if plan.errors:
        return
    for number, old, wanted in rewrites:
        plan.step(where, f'line {number}: "{old}" -> "{wanted}" (git cannot re-include a file under an '
                         f'ignored folder)', True)
    block = [MARK] + _GITIGNORE_BLOCK + [MARK_END]
    plan.step(where, f"the {MARK} block: track {DATABASES[0]} and {DATABASES[1]}, ignore their -wal, -shm "
                     f"and -journal files", _with_block(lines, block, where) != lines)
    plan.write(path, new, newline, lines)


# ── .gitattributes, driver config, hooks ────────────────────────────────────

def _plan_gitattributes(repo: Path, plan) -> None:
    where = ".gitattributes"
    path = repo / where
    lines, newline, _ = _read_lines(path)
    new = _with_block(lines, [MARK] + _GITATTRIBUTES_BLOCK + [MARK_END], where)
    plan.step(where, f"the {MARK} block: {DATABASES[0]} and {DATABASES[1]} merge=simplex-db -diff",
              new != lines)
    plan.write(path, new, newline, lines)


def _plan_driver(repo: Path, python, plan) -> None:
    wanted = {"merge.simplex-db.name": DRIVER_NAME, "merge.simplex-db.driver": driver_command(python)}
    for key, value in wanted.items():
        current = _git_out(repo, "config", "--local", "--get", key)
        plan.step(".git/config", f"{key} = {value}", current != value)
        if current != value:
            plan.actions.append(lambda key=key, value=value: _set_config(repo, key, value))


def _set_config(repo: Path, key: str, value: str) -> None:
    r = _run_git(repo, "config", "--local", key, value)
    if r.returncode != 0:
        raise SetupError(f"git config {key} failed: {r.stderr.strip()}")


def _hooks_dir(repo: Path) -> Path:
    hooks_path = _git_out(repo, "config", "--get", "core.hooksPath")
    if hooks_path:
        raise SetupError(f"core.hooksPath is set ({hooks_path}): git reads this repo's hooks there, not from "
                         f".git/hooks; add the {MARK} blocks to its pre-commit, post-commit, post-merge and "
                         f"post-checkout "
                         f"yourself (simplex project db status shows them), or unset it")
    return _git_path(repo, "hooks")


def _plan_hooks(repo: Path, python, plan) -> None:
    hooks = _hooks_dir(repo)
    rel = os.path.relpath(hooks, repo).replace(os.sep, "/")
    for hook in HOOKS:
        path = hooks / hook
        where = f"{rel}/{hook}"
        block = _hook_block(hook, python)
        lines, newline, existed = _read_lines(path)
        ours = existed and bool(lines) and _block_span(lines, where) is not None
        if not existed:
            new = ["#!/bin/sh"] + [""] + block
            plan.step(where, f"create it with the {MARK} block", True)
        elif ours or (lines and _SHELL_HOOK.match(lines[0])):
            new = _with_block(lines, block, where)
            own = _own_lines(lines, where)
            foreign = own != ["#!/bin/sh"]
            what = f"add the {MARK} block at its end" if not ours else f"the {MARK} block"
            plan.step(where, what + (" (its own lines are kept)" if foreign else ""), new != lines)
            if foreign and any(_EXIT_LINE.match(x) for x in own):
                plan.note(f"{where} has an exit line of its own: the {MARK} block at its end runs only when "
                          f"the hook reaches it")
        else:
            plan.refuse(f"{where} exists and is not a shell script; it is not changed: make it run this "
                        f"command yourself, then run the setup again: {block[2]}")
            continue
        plan.write(path, new, newline, lines, executable=True)


# ── The plan ────────────────────────────────────────────────────────────────

class _Plan:
    """What the setup would change: printed lines, the writes behind them,
    refusals (nothing is changed when there is one) and notes."""

    def __init__(self):
        self.lines, self.actions, self.errors, self.notes = [], [], [], []

    def step(self, where: str, what: str, change: bool) -> None:
        self.lines.append((change, where, what))

    def refuse(self, why: str) -> None:
        self.errors.append(why)

    def note(self, text: str) -> None:
        self.notes.append(text)

    def write(self, path: Path, new: list, newline: str, old: list, executable: bool = False) -> None:
        if new == old and (not executable or not path.exists() or os.access(path, os.X_OK) or os.name == "nt"):
            return

        def act():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".simplex-tmp")
            tmp.write_text(_join(new, newline), encoding="utf-8", newline="")
            if path.exists():
                shutil.copymode(path, tmp)
            if executable and os.name != "nt":
                tmp.chmod(tmp.stat().st_mode | 0o755)
            os.replace(tmp, path)
        self.actions.append(act)


def _ref_file_lines(project: dict, plan) -> None:
    """The project's ref file, read (not guessed): a `- Pushing:` line of
    `never` refuses (the databases could never reach the other computer); a
    named ref file that cannot be read refuses (its rules are unknown); each
    other line naming database/ or a database file is a NOTE to check."""
    ref = project.get("ref_file")
    if not ref:
        return
    path = Path(project["path"]) / str(ref)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        plan.refuse(f"cannot read the project's ref file {path} ({type(e).__name__}); its rules are not known")
        return
    try:
        from . import push_guard
    except ImportError:
        import push_guard
    rule, value = push_guard.pushing_rule(project)
    if rule == push_guard.PUSHING_NEVER:
        plan.refuse(f"the ref file's Pushing line is '{value}': the databases could never reach the other "
                    f"computer")
    for number, line in enumerate(text.splitlines(), 1):
        if re.search(r"(?<![\w.-])database/|tickets\.db|memory\.db", line):
            plan.note(f"{ref} line {number} names the databases; check it still holds once they are "
                      f"committed: {line.strip()}")


def _project(name: str):
    """(project config, repo top) for a commit_db project, or SetupError."""
    try:
        from . import project_resolver
    except ImportError:
        import project_resolver
    project = project_resolver.get_project(name) if name != "simplex_mind" else None
    if not project:
        raise SetupError(f"unknown project '{name}' (not registered in projects.yaml)" if name != "simplex_mind"
                         else "simplex_mind is the brain: its databases are never committed")
    if not project_resolver.commits_db(name):
        raise SetupError(f"{name} has no 'commit_db: true' in its projects.yaml entry; add it there first")
    path = Path(project["path"])
    top = _git_out(path, "rev-parse", "--show-toplevel") if path.is_dir() else None
    if top is None:
        raise SetupError(f"{path} is not a git repo")
    if Path(top).resolve() != path.resolve():
        raise SetupError(f"{path} is inside the git repo {Path(top)}, not at its top; the setup wires a project "
                         f"folder that is its repo's top")
    return project, path


def _commit_lines(repo: Path, plan) -> list:
    """The first commit the user makes: what the setup changed or will
    change, and each database not yet tracked or changed since its commit."""
    files = [f for f in (".gitignore", ".gitattributes")
             if any(change and where == f for change, where, _ in plan.lines)
             or _git_out(repo, "status", "--porcelain", "--", f)]
    for db in DATABASES:
        if not (repo / db).is_file():
            continue
        tracked = _git_out(repo, "ls-files", "--error-unmatch", "--", db) is not None
        if not tracked or _run_git(repo, "diff", "--quiet", "--", db).returncode != 0:
            files.append(db)
    if not files:
        return []
    where = _sh(repo)
    return [f"  git -C {where} add {' '.join(files)}", f'  git -C {where} commit -m "{_FIRST_COMMIT}"']


def setup(name: str, apply: bool = False) -> int:
    try:
        project, repo = _project(name)
        python = brain_python()
        if python is None:
            raise SetupError(f"no venv Python in {REPO_ROOT / 'venv'}: the merge driver and the hooks run it "
                             f"(scripts/bootstrap.sh makes it)")
        plan = _Plan()
        _ref_file_lines(project, plan)
        if not plan.errors:
            _plan_gitignore(repo, plan)
        if not plan.errors:
            _plan_gitattributes(repo, plan)
            _plan_driver(repo, python, plan)
            _plan_hooks(repo, python, plan)
    except SetupError as e:
        print(f"ERROR simplex project db setup {name}: {e}", file=sys.stderr)
        return 1
    if plan.errors:
        for why in plan.errors:
            print(f"ERROR simplex project db setup {name}: {why}", file=sys.stderr)
        print("Nothing was changed.", file=sys.stderr)
        return 1
    changes = [x for x in plan.lines if x[0]]
    if apply:
        try:
            for act in plan.actions:
                act()
        except (OSError, SetupError) as e:
            print(f"ERROR simplex project db setup {name}: {e}; the steps before it are done, run the setup "
                  f"again", file=sys.stderr)
            return 1
        print(f"simplex project db setup {name} ({repo}): " + ("done" if changes else "nothing to change"))
    else:
        print(f"simplex project db setup {name} ({repo}): dry run, nothing is changed "
              f"(--apply makes the changes marked WOULD)")
    for change, where, what in plan.lines:
        print(f"  {('DONE' if apply else 'WOULD') if change else 'OK'} {where}: {what}")
    for text in plan.notes:
        print(f"NOTE {text}")
    commit = _commit_lines(repo, plan)
    if commit:
        print("Then commit (this command makes no commit; the project's own git rules apply, and pushing is as "
              "its ref file's Pushing line says):")
        for line in commit:
            print(line)
    print(STAGE_FIRST)
    return 0


# ── Checkpoint, integrity check, pull ───────────────────────────────────────

def wal_frames(db: Path) -> int:
    """How many frames the database's -wal file holds (0: none, or no file).
    Read beside the real file: a symlinked database keeps its -wal there."""
    wal = Path(f"{real_db_path(db)}-wal")
    try:
        size = wal.stat().st_size
        if size <= 32:          # the header alone: no frame
            return 0
        with open(wal, "rb") as f:
            page = int.from_bytes(f.read(32)[8:12], "big")
    except OSError:
        return 0
    return max(1, (size - 32) // (24 + page)) if page else 1


def _checkpoint_one(db: Path):
    """None when the database's changes are all in the file; else why not."""
    journal = Path(f"{real_db_path(db)}-journal")
    if journal.is_file() and journal.stat().st_size > 0:
        return "a write is in progress (its -journal file holds one)"
    try:
        con = connect_db(str(db), timeout=CHECKPOINT_TIMEOUT)
        try:
            busy = con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
        finally:
            con.close()
    except sqlite3.OperationalError as e:
        if "locked" in str(e) or "busy" in str(e):
            busy = 1
        else:
            return f"the checkpoint failed ({e})"
    except sqlite3.Error as e:
        return f"the checkpoint failed ({e})"
    if busy:
        return "a connection is busy, so the checkpoint could not complete"
    if wal_frames(db):
        return "its -wal file still holds changes after the checkpoint (a session is writing)"
    return None


def checkpoint_all(repo: Path):
    """Checkpoints both databases: None when both are flushed into their
    files, else (repo-relative file, why) of the first that is not."""
    for rel in DATABASES:
        db = Path(repo) / rel
        if db.is_file():
            why = _checkpoint_one(db)
            if why:
                return rel, why
    return None


def _stage(repo: Path) -> int:
    for rel in DATABASES:
        if not (repo / rel).is_file():
            continue
        tracked = _git_out(repo, "ls-files", "--error-unmatch", "--", rel) is not None
        if tracked and _run_git(repo, "diff", "--quiet", "--", rel).returncode == 0:
            continue
        if not tracked and _run_git(repo, "check-ignore", "-q", "--", rel).returncode == 0:
            print(f"simplex-db: {rel} is ignored by git here, not staged (simplex project db status)",
                  file=sys.stderr)
            continue
        r = _run_git(repo, "add", "--", rel)
        if r.returncode != 0:
            print(f"simplex-db: git add {rel} failed: {r.stderr.strip()}", file=sys.stderr)
            return 1
        print(f"simplex-db: staged {rel}", file=sys.stderr)
    return 0


def checkpoint(repo, stage: bool = False) -> int:
    """The pre-commit hook: both databases checkpointed, and with stage each
    one that changed is staged. A database that cannot be flushed stops the
    commit with one line: a database with unflushed changes is never committed."""
    repo = Path(repo).resolve()
    failed = checkpoint_all(repo)
    if failed:
        rel, why = failed
        print(f"simplex-db: commit stopped: {rel}: {why}; a database with unflushed changes is never committed. "
              f"Close the agent sessions on this project (or let them finish) and commit again", file=sys.stderr)
        return 1
    return _stage(repo) if stage else 0


def restage(repo) -> int:
    """The post-commit hook. A commit that names other files (`git commit --
    <file>`) commits what the pre-commit hook staged into git's temporary
    index, while git's own index keeps an older database: a later commit
    would put that copy back into HEAD. The file may also have been written
    while the commit was open (the message editor; agent sessions write in
    the background). So each database's index entry is set to HEAD's copy
    whenever the two differ (`git reset -q -- <db>`), whatever the working
    file holds: a working change stays in the file, unstaged, for the next
    commit. Always 0 (git ignores this hook's exit)."""
    repo = Path(repo).resolve()
    for rel in DATABASES:
        if _git_out(repo, "cat-file", "-e", f"HEAD:{rel}") is None:
            continue
        if _run_git(repo, "diff", "--cached", "--quiet", "HEAD", "--", rel).returncode != 0:
            r = _run_git(repo, "reset", "-q", "--", rel)
            if r.returncode == 0:
                print(f"simplex-db: {rel} in git's index set to the commit's copy", file=sys.stderr)
            else:
                print(f"simplex-db: could not set {rel} in git's index to the commit's copy "
                      f"({r.stderr.strip()}); run git reset -q -- {rel}", file=sys.stderr)
    return 0


def _integrity(db: Path):
    """None when integrity_check says ok; else what it says. Read-only: a
    file git just replaced is not written."""
    try:
        con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=CHECKPOINT_TIMEOUT)
        try:
            result = [r[0] for r in con.execute("PRAGMA integrity_check").fetchall()]
        finally:
            con.close()
    except sqlite3.Error as e:
        return f"cannot be read ({e})"
    return None if result == ["ok"] else f"integrity_check says {result[0]!r}"


def check(repo) -> int:
    """The post-merge and post-checkout hooks: both databases' integrity
    after git replaced them; one WARN line per failing file with the two ways
    back. Always 0 (git ignores these hooks' exit)."""
    repo = Path(repo).resolve()
    for rel in DATABASES:
        db = repo / rel
        if not db.is_file():
            continue
        why = _integrity(db)
        if why:
            print(f"WARN simplex-db: {rel} failed its integrity check after git replaced it ({why}); "
                  f"two ways back: the latest simplex backup snapshot (database/backups/ in simplex_mind), or "
                  f"the file's git history (git log -- {rel}, then git checkout <commit> -- {rel})")
    return 0


def _uncommitted(repo: Path) -> list:
    """The databases that are untracked, or whose working file or index
    entry differs from HEAD (checkpointed first, so a change still in a -wal
    counts). The index counts on its own: a commit naming other files
    (`git commit -- <file>`) leaves the hook's staging in git's temporary
    index only, so HEAD and the file agree while the real index holds the
    old database, and git pull refuses it."""
    out = []
    for rel in DATABASES:
        if not (repo / rel).is_file():
            continue
        tracked = _git_out(repo, "ls-files", "--error-unmatch", "--", rel) is not None
        if (not tracked or _run_git(repo, "diff", "--quiet", "HEAD", "--", rel).returncode != 0
                or _run_git(repo, "diff", "--cached", "--quiet", "HEAD", "--", rel).returncode != 0):
            out.append(rel)
    return out


def _commit_databases(repo: Path, changed: list):
    """The changed databases staged from their working files, then a `git
    commit` of them only, with PULL_COMMIT and git's own identity, when they
    still differ from HEAD (a stale index alone needs only the staging).
    (committed list, None) when done, else (None, why not). Refused while any
    other file is staged: that commit is the user's."""
    staged = _git_out(repo, "diff", "--cached", "--name-only")
    if staged is None:
        return None, "cannot list the staged files (git diff --cached failed)"
    others = [f for f in staged.splitlines() if f and f not in DATABASES]
    if others:
        return None, (f"other files are staged ({', '.join(others[:5])}{' ...' if len(others) > 5 else ''}); "
                      f"commit or unstage them yourself, then run it again")

    def failed(args, r):
        detail = (r.stderr.strip() or r.stdout.strip()).splitlines()
        return None, f"git {args[0]} failed: {detail[-1] if detail else r.returncode}"
    args = ("add", "--", *changed)
    r = _run_git(repo, *args, timeout=120)
    if r.returncode != 0:
        return failed(args, r)
    differ = [rel for rel in changed if _run_git(repo, "diff", "--cached", "--quiet", "HEAD", "--", rel).returncode]
    if differ:
        args = ("commit", "-q", "-m", PULL_COMMIT, "--", *differ)
        r = _run_git(repo, *args, timeout=120)
        if r.returncode != 0:
            return failed(args, r)
    return differ, None


def pull(name: str, commit: bool = False) -> int:
    """The safe pull: both databases checkpointed, refused while one cannot
    be flushed; refused while one has changes not committed, unless commit,
    which commits the two databases alone first (never pushes); then git
    pull, then the integrity check."""
    label = f"simplex project db pull {name}"
    try:
        project, repo = _project(name)
    except SetupError as e:
        print(f"ERROR {label}: {e}", file=sys.stderr)
        return 1
    problems = local_problems(local_state(project))
    if problems:
        print(f"ERROR {label}: this computer is not set up for it ({'; '.join(problems)}); run "
              f"{setup_command(name)}", file=sys.stderr)
        return 1
    failed = checkpoint_all(repo)
    if failed:
        rel, why = failed
        print(f"ERROR {label}: {rel}: {why}; close the agent sessions on this project and run it again",
              file=sys.stderr)
        return 1
    changed = _uncommitted(repo)
    if changed and not commit:
        where = _sh(repo)
        stale = [rel for rel in changed if _git_out(repo, "ls-files", "--error-unmatch", "--", rel) is not None
                 and _run_git(repo, "diff", "--quiet", "HEAD", "--", rel).returncode == 0]
        if stale == changed:
            # Only git's index is behind: staging the file is the whole fix, a commit would find nothing.
            print(f"ERROR {label}: git's index holds an older copy of {' and '.join(changed)} than HEAD and the "
                  f"file; run {label} --commit (stages {'it' if len(changed) == 1 else 'them'} again), or git -C "
                  f"{where} add {' '.join(changed)}, then run it again", file=sys.stderr)
        else:
            print(f"ERROR {label}: {' and '.join(changed)} {'has' if len(changed) == 1 else 'have'} changes not "
                  f"committed; run {label} --commit (commits only the two databases), or git -C {where} add "
                  f"{' '.join(changed)} and git -C {where} commit, then run it again", file=sys.stderr)
        return 1
    if changed:
        committed, why = _commit_databases(repo, changed)
        if why:
            print(f"ERROR {label} --commit: {why}", file=sys.stderr)
            return 1
        # flush: git pull writes to the same stdout, so a piped run keeps these lines first (F69)
        if committed:
            print(f"committed {', '.join(committed)}: {PULL_COMMIT} (not pushed)", flush=True)
        stale = [rel for rel in changed if rel not in committed]
        if stale:
            print(f"staged {', '.join(stale)} again: git's index held an older copy than HEAD and the file "
                  f"(nothing to commit)", flush=True)
    try:
        # The hooks' check is left to this command, so a damaged file is named once.
        env = dict(os.environ, **{_PULL_ENV: "1"})
        rc = subprocess.run(["git", "-C", str(repo), "pull"], timeout=600, env=env).returncode
    except (OSError, subprocess.SubprocessError) as e:
        print(f"ERROR simplex project db pull {name}: git pull did not run ({type(e).__name__}: {e})",
              file=sys.stderr)
        return 1
    check(repo)
    return rc


# ── Status (simplex project db status, doctor) ──────────────────────────────

def local_state(project: dict) -> dict:
    """This computer's part of a commit_db project's wiring: {'repo': error
    text or None, 'driver': 'ok' | what is wrong, 'hooks': {hook: 'ok' |
    'missing' | 'differs' | why it cannot be told}}, against what the setup
    writes on this computer (this brain's venv Python, this file)."""
    python = brain_python()
    path = Path(project["path"])
    state = {"repo": None, "driver": "not configured", "hooks": {h: "missing" for h in HOOKS}}
    if not path.is_dir():
        state["repo"] = f"the project folder {path} is not there on this computer"
        return state
    if _git_out(path, "rev-parse", "--show-toplevel") is None:
        state["repo"] = f"{path} is not a git repo"
        return state
    current = _git_out(path, "config", "--local", "--get", "merge.simplex-db.driver")
    if current is not None:
        if python is None:
            state["driver"] = f"set, but this brain has no venv Python to check it against ({current})"
        else:
            state["driver"] = "ok" if current == driver_command(python) else f"names another program ({current})"
    try:
        hooks = _hooks_dir(path)
    except SetupError as e:
        state["hooks"] = {h: str(e) for h in HOOKS}
        return state
    for hook in HOOKS:
        lines, _, existed = _read_lines(hooks / hook)
        if not existed:
            continue
        try:
            span = _block_span(lines, hook)
        except SetupError:
            span = None
        if span is None:
            continue
        ok = python is not None and lines[span[0]:span[1] + 1] == _hook_block(hook, python)
        if ok and os.name != "nt" and not os.access(hooks / hook, os.X_OK):
            ok = False
        state["hooks"][hook] = "ok" if ok else "differs"
    return state


def local_problems(state: dict) -> list:
    """local_state's driver and hooks as the texts of what is wrong; [] when
    this computer is wired."""
    problems = [] if state["driver"] == "ok" else [f"merge driver {state['driver']}"]
    missing = [h for h, s in state["hooks"].items() if s != "ok"]
    if missing:
        problems.append("hooks " + ", ".join(f"{h} {state['hooks'][h]}" for h in missing))
    return problems


def setup_command(name: str) -> str:
    return f"simplex project db setup {name} (a dry run), then again with --apply"


def _status_lines(project: dict) -> list:
    try:
        from . import project_resolver
    except ImportError:
        import project_resolver
    name, path = project["name"], Path(project["path"])
    out = [f"{name} ({path})", f"  commit_db: {'true' if project_resolver.commits_db(name) else 'false'}"]
    state = local_state(project)
    if state["repo"]:
        return out + [f"  repo: {state['repo']}"]
    try:
        ignored = _check_ignore(path, DATABASES + TEMP_FILES)
        bad = [f"{db} ignored by {ignored[db][0]} line {ignored[db][1]}" for db in DATABASES if ignored.get(db)]
        bad += [f"{t} not ignored" for t in TEMP_FILES if not ignored.get(t)]
        out.append(f"  .gitignore: {'; '.join(bad) if bad else 'the databases tracked, their temp files ignored'}")
    except SetupError as e:
        out.append(f"  .gitignore: {e}")
    attrs = _git_out(path, "check-attr", "merge", "diff", "--", *DATABASES) or ""
    wrong = [db for db in DATABASES
             if f"{db}: merge: simplex-db" not in attrs or f"{db}: diff: unset" not in attrs]
    out.append(f"  .gitattributes: {'not set for ' + ', '.join(wrong) if wrong else 'merge=simplex-db -diff'}")
    out.append(f"  merge driver (this computer): {state['driver']}")
    out.append("  hooks (this computer): " + ", ".join(f"{h} {s}" for h, s in state["hooks"].items()))
    tracked = [f"{db} {'yes' if _git_out(path, 'ls-files', '--error-unmatch', '--', db) is not None else 'no'}"
               for db in DATABASES]
    out.append(f"  tracked in git: {', '.join(tracked)}")
    wal = []
    for db in DATABASES:
        file = path / db
        wal.append(f"{db} " + ("missing" if not file.is_file() else
                               f"{wal_frames(file)} frame(s) in its -wal" if wal_frames(file) else "flushed"))
    out.append(f"  WAL: {', '.join(wal)}")
    out.append(f"  {STAGE_FIRST}")
    return out


def status(name: str = None) -> int:
    try:
        from . import project_resolver
    except ImportError:
        import project_resolver
    if name:
        project = project_resolver.get_project(name) if name != "simplex_mind" else None
        if not project:
            print(f"ERROR unknown project '{name}' (not registered in projects.yaml)", file=sys.stderr)
            return 1
        projects = [project]
    else:
        projects = [p for p in project_resolver.load_projects().values() if project_resolver.commits_db(p["name"])]
        if not projects:
            print("no project has 'commit_db: true' in projects.yaml")
            return 0
    for project in projects:
        for line in _status_lines(project):
            print(line)
    return 0


_USAGE = """usage: project_db_git.py <command>
  merge <base> <ours> <theirs> <path>   git's merge driver (%O %A %B %P)
  checkpoint <repo> [--stage]           the pre-commit hook: checkpoint both databases (and stage them)
  restage <repo>                        the post-commit hook: the databases in git's index set to HEAD's
  check <repo>                          the post-merge / post-checkout hooks: integrity check
  setup <name> [--apply]                simplex project db setup: dry run, --apply makes the changes
  pull <name> [--commit]                simplex project db pull: checkpoint, git pull, integrity check;
                                        --commit commits the two databases first (never pushes)
  status [<name>]                       simplex project db status"""


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    command, rest = (argv[0], argv[1:]) if argv else ("", [])
    if command == "merge" and len(rest) == 4:
        return merge(*rest)
    if command == "checkpoint" and len(rest) in (1, 2) and rest[1:] in ([], ["--stage"]):
        return checkpoint(rest[0], stage=bool(rest[1:]))
    if command == "restage" and len(rest) == 1:
        return restage(rest[0])
    if command == "check" and len(rest) == 1:
        if os.environ.get(_PULL_ENV) == "1":
            return 0          # inside simplex project db pull: it checks once, after git pull
        return check(rest[0])
    if command == "setup" and len(rest) in (1, 2) and rest[1:] in ([], ["--apply"]) and not rest[0].startswith("-"):
        return setup(rest[0], apply=bool(rest[1:]))
    if command == "pull" and len(rest) in (1, 2) and rest[1:] in ([], ["--commit"]) and not rest[0].startswith("-"):
        return pull(rest[0], commit=bool(rest[1:]))
    if command == "status" and len(rest) <= 1 and not (rest and rest[0].startswith("-")):
        return status(rest[0] if rest else None)
    if command in ("-h", "--help"):
        print(_USAGE)
        return 0
    print(_USAGE, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
