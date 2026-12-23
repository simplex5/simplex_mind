"""
Tool: Ticket Database Manager
Purpose: SQLite CRUD operations for persistent ticket tracking (JIRA-like)

Schema:
- tickets: id (PREFIX-<MACHINE>-NNN, e.g. SIMP-L1-042; NNN is zero-padded to a
           3-digit minimum and keeps counting past 999), type (incl.
           'consideration' — SIMP-D2-157), status, priority,
           title, description, project, how_discovered, created_at, updated_at,
           resolved_at, notes, origin, split_from, user_facing, checklist,
           subject, epic, merged_into, size (S/M/L or NULL — SIMP-D1-200),
           fast_base (the commit a fast build is unchecked since, or NULL —
           SIMP-D1-208)
- ticket_findings: what was found while a ticket was being worked (F1, F2, ...
           per ticket), each with a state — SIMP-D2-155
- ticket_counter: auto-increment counter for ID generation

The MACHINE segment (top-level `machine:` key in projects.yaml, e.g. L1/D1)
keeps IDs unique across machines — each machine has its own local ticket DBs
and counter, so without it two machines mint colliding IDs.

Per-project databases: each project gets its own tickets.db at
<project_path>/database/tickets.db with its own prefix and counter.
Prefix is resolved from projects.yaml via project_resolver.

Usage (via CLI tools — not called directly):
    from ticket_db import create_ticket, update_ticket, get_ticket, list_tickets, append_note
    from ticket_db import add_finding, resolve_finding, promote_finding, merge_ticket
"""

import difflib
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Import project_resolver (handle both relative and sys.path import)
try:
    from ..project_resolver import (
        get_project,
        get_ticket_db_path,
        get_ticket_prefix,
        get_all_projects,
        get_active_project,
        infer_project_from_prefix,
        get_machine_id,
        checklists_enabled_for_ticket,
    )
    from .._common import (row_to_dict, PRIORITY_ORDER, PRIORITY_SQL_CASE, utc_now_db, run_migrations,
                           connect_db)
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from project_resolver import (
        get_project,
        get_ticket_db_path,
        get_ticket_prefix,
        get_all_projects,
        get_active_project,
        infer_project_from_prefix,
        get_machine_id,
        checklists_enabled_for_ticket,
    )
    from _common import row_to_dict, PRIORITY_ORDER, PRIORITY_SQL_CASE, utc_now_db, run_migrations, connect_db

VALID_TYPES = ['bug', 'feature', 'task', 'improvement', 'documentation', 'consideration']
VALID_STATUSES = ['open', 'in_progress', 'blocked', 'pending_user_verification', 'done', 'wont_fix']
VALID_PRIORITIES = ['low', 'medium', 'high', 'critical']
VALID_ORIGINS = ['user_report', 'agent_found', 'checklist_review', 'automated']

# SIMP-D2-155. 'merged' is a seventh stored status that only merge_ticket sets:
# it is deliberately NOT in VALID_STATUSES (the statuses update_ticket accepts),
# so no --status flag can fake or undo a merge. Listings filter on LIST_STATUSES.
MERGED_STATUS = 'merged'
LIST_STATUSES = VALID_STATUSES + [MERGED_STATUS]
# A finding is something found while its ticket was being worked. 'moved' is
# set only by promote_finding (the finding became its own ticket).
FINDING_STATES = ['open', 'fixed', 'accepted_limit', 'wont_fix', 'moved']
RESOLVE_STATES = ['fixed', 'accepted_limit', 'wont_fix', 'open']  # 'open' = reopen
# Closure guard rule 3: these transitions are denied while a finding is open.
FINDINGS_BLOCK_STATUSES = ('pending_user_verification', 'done', 'wont_fix')
# SIMP-D2-157 (user decision 2026-10-09). A consideration is a problem seen on
# placeholder content (stand-in models, test scenes) that may still apply once
# real content replaces it. It is recorded, not worked until then, and always
# carries the subject naming the placeholder it waits on.
CONSIDERATION_TYPE = 'consideration'
SUBJECT_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
SUBJECT_MAX = 40
_CLEAR_WORDS = ('', 'none')
# SIMP-D1-200. The size track of delegated work: S small, M normal, L large.
# It picks how much process runs and which agent variant (-s/-m/-l) builds and
# reviews the ticket. NULL = not set (every ticket older than migration 6).
VALID_SIZES = ['S', 'M', 'L']
# SIMP-D1-208 (user decision 2026-11-05). Fast mode builds an idea with no tests
# and no review on its own fast/<ID>-<slug> branch; fast_base is the commit the
# unchecked code starts from. While it is set the ticket cannot be closed done
# (closure-guard rule 4) and cannot be sized S: a fast build is hardened by
# review and fix at M or L. NULL = no fast build (every ticket older than v7).
FAST_RE = re.compile(r'^[0-9a-f]{7,40}$')
FAST_SIZE_ERROR = ("a fast build is hardened at M or L, never S (review, fix, then --fast "
                   "none): give --size M or --size L")

# Closure guard (SIMP-D2-063): terminal transitions on these tickets require a
# verbatim user confirmation — the user is the only oracle for "the symptom is
# gone". NULL origin on a bug is guarded too (fail-safe: every pre-migration
# user-reported bug has NULL origin, and that population is what the guard
# exists to protect).
TERMINAL_STATUSES = ('done', 'wont_fix')
# A fast mark is never set on a ticket under these: it has no code left to check.
NO_FAST_STATUSES = ('done', 'wont_fix', MERGED_STATUS)


def get_connection(db_path: Path = None, target: str = None) -> sqlite3.Connection:
    """Get database connection with row_factory, creating tables if needed.

    Args:
        db_path: Explicit path to database file. Takes priority over target.
        target: Project name to resolve DB path from projects.yaml.
                If both are None, resolves from active project.
    """
    if db_path is None:
        db_path = get_ticket_db_path(target)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect_db(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    # WAL: session-start digest and the per-prompt protocol_gate cadence check
    # read this DB while the live session writes tickets. See memory_db's
    # get_connection for the full rationale. (SIMP-D2-035)
    conn.execute("PRAGMA journal_mode=WAL")
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Apply ordered schema migrations (PRAGMA user_version gated)."""
    run_migrations(conn, MIGRATIONS)


def _migration_1_base_schema(conn: sqlite3.Connection) -> None:
    """v1: base schema. Idempotent — pre-versioning DBs replay this as a no-op."""
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tickets (
            id TEXT PRIMARY KEY,
            ticket_type TEXT NOT NULL CHECK(ticket_type IN ('bug', 'feature', 'task', 'improvement', 'documentation')),
            status TEXT DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'blocked', 'done', 'wont_fix')),
            priority TEXT DEFAULT 'medium' CHECK(priority IN ('low', 'medium', 'high', 'critical')),
            title TEXT NOT NULL,
            description TEXT,
            project TEXT DEFAULT 'global',
            how_discovered TEXT DEFAULT 'manually logged',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            resolved_at TEXT,
            notes TEXT
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ticket_counter (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            next_num INTEGER DEFAULT 1
        )
    ''')

    # Seed counter row if absent
    cursor.execute('INSERT OR IGNORE INTO ticket_counter (id, next_num) VALUES (1, 1)')

    cursor.execute('CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_tickets_type ON tickets(ticket_type)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_tickets_project ON tickets(project)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_tickets_priority ON tickets(priority)')

    conn.commit()


def _migration_2_origin_split_status(conn: sqlite3.Connection) -> None:
    """v2: origin + split_from columns, pending_user_verification status (SIMP-D2-063).

    The status CHECK constraint cannot be ALTERed in SQLite — rebuild the
    table (memory_db.py migration-2 pattern: RENAME -> CREATE -> copy -> DROP).
    DDL is frozen literal SQL (SIMP-D2-040): never built from the mutable
    VALID_* constants.

    Atomicity (SIMP-D2-070): Python's sqlite3 auto-commits DDL, so without an
    explicit transaction the RENAME and CREATE are durable before the copy
    starts — a kill, hook timeout, or SQLITE_BUSY mid-copy would strand every
    row in tickets_old behind an empty v2 table. The whole rebuild therefore
    runs inside one BEGIN IMMEDIATE; any failure rolls back to the untouched
    v1 table. Re-entry: 'origin' present AND no tickets_old remnant = done
    (skip); a remnant from an older non-atomic attempt is recovered by copying
    it into the v2 table (INSERT OR IGNORE keeps rows written since) and a
    row-presence assertion fails loudly rather than dropping anything.
    """
    cursor = conn.cursor()
    tables = {r[0] for r in cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    has_old = 'tickets_old' in tables
    has_v2 = False
    if 'tickets' in tables:
        cols = {r[1] for r in cursor.execute('PRAGMA table_info(tickets)').fetchall()}
        has_v2 = 'origin' in cols
        if has_v2 and not has_old:
            return  # fully migrated (crash between migration and version bump)
        if not has_v2 and has_old:
            raise RuntimeError(
                "tickets and tickets_old both exist and tickets is still v1 — "
                "ambiguous migration state; inspect the DB by hand before retrying")
    elif not has_old:
        # Neither table exists — nothing to rebuild (migration 1 creates fresh
        # DBs; this branch is unreachable in practice but must not crash).
        return

    conn.commit()  # close any implicit transaction so BEGIN is legal
    cursor.execute('BEGIN IMMEDIATE')
    try:
        if not has_old:
            cursor.execute('ALTER TABLE tickets RENAME TO tickets_old')
        if not has_v2:
            cursor.execute(_V2_TICKETS_DDL)
        cursor.execute(_V2_COPY_SQL)
        stranded = cursor.execute('''
            SELECT COUNT(*) FROM tickets_old o
            WHERE NOT EXISTS (SELECT 1 FROM tickets t WHERE t.id = o.id)
        ''').fetchone()[0]
        if stranded:
            raise RuntimeError(f"migration 2 copy left {stranded} row(s) behind — rolled back")
        cursor.execute('DROP TABLE tickets_old')
        # The old table's indexes dropped with it — recreate on the rebuilt table.
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tickets_type ON tickets(ticket_type)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tickets_project ON tickets(project)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tickets_priority ON tickets(priority)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tickets_split_from ON tickets(split_from)')
        cursor.execute('COMMIT')
    except Exception:
        cursor.execute('ROLLBACK')
        raise


_V2_TICKETS_DDL = '''
        CREATE TABLE tickets (
            id TEXT PRIMARY KEY,
            ticket_type TEXT NOT NULL CHECK(ticket_type IN ('bug', 'feature', 'task', 'improvement', 'documentation')),
            status TEXT DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'blocked', 'pending_user_verification', 'done', 'wont_fix')),
            priority TEXT DEFAULT 'medium' CHECK(priority IN ('low', 'medium', 'high', 'critical')),
            title TEXT NOT NULL,
            description TEXT,
            project TEXT DEFAULT 'global',
            how_discovered TEXT DEFAULT 'manually logged',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            resolved_at TEXT,
            notes TEXT,
            origin TEXT CHECK(origin IN ('user_report', 'agent_found', 'checklist_review', 'automated')),
            split_from TEXT
        )
'''

_V2_COPY_SQL = '''
        INSERT OR IGNORE INTO tickets
            (id, ticket_type, status, priority, title, description, project,
             how_discovered, created_at, updated_at, resolved_at, notes)
        SELECT id, ticket_type, status, priority, title, description, project,
               how_discovered, created_at, updated_at, resolved_at, notes
        FROM tickets_old
'''


def _migration_3_user_facing_checklist(conn: sqlite3.Connection) -> None:
    """v3: user_facing flag + checklist path (SIMP-D2-080). A user-facing
    change ships with a checkbox checklist the user runs; the closure guard
    keys on user_facing the way it keys on origin. Plain guarded ADD COLUMNs —
    no CHECK change, so no rebuild; each statement is atomic on its own."""
    cursor = conn.cursor()
    cols = {r[1] for r in cursor.execute('PRAGMA table_info(tickets)').fetchall()}
    if 'user_facing' not in cols:
        cursor.execute('ALTER TABLE tickets ADD COLUMN user_facing INTEGER NOT NULL DEFAULT 0')
    if 'checklist' not in cols:
        cursor.execute('ALTER TABLE tickets ADD COLUMN checklist TEXT')
    conn.commit()


def _migration_4_findings_groups_merge(conn: sqlite3.Connection) -> None:
    """v4 (SIMP-D2-155): ticket_findings table, tickets.subject / epic /
    merged_into, and the 'merged' status.

    'merged' changes the status CHECK, so the table is rebuilt the way
    migration 2 does it (RENAME -> CREATE -> copy -> DROP, frozen literal DDL,
    one BEGIN IMMEDIATE, row-presence assertion, rollback to the untouched v3
    table on any failure). Unlike migration 2, every state check runs INSIDE
    the transaction: two sessions that both read user_version 3 queue on the
    write lock, and the second must see the first one's rebuilt table and
    no-op instead of rebuilding it again.

    Level-3 code keeps working on a level-4 file: run_migrations skips what it
    does not know, `SELECT *` tolerates the extra columns, inserts name their
    columns. It does not see findings and does not apply closure-guard rule 3.
    """
    cursor = conn.cursor()
    conn.commit()  # close any implicit transaction so BEGIN is legal
    cursor.execute('BEGIN IMMEDIATE')
    try:
        tables = {r[0] for r in cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if 'tickets' in tables:
            ddl = cursor.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='tickets'"
            ).fetchone()[0] or ''
            cols = {r[1] for r in cursor.execute('PRAGMA table_info(tickets)').fetchall()}
            if not ("'merged'" in ddl and 'merged_into' in cols):
                if 'tickets_v3' in tables:
                    raise RuntimeError(
                        "tickets and tickets_v3 both exist and tickets is still v3 — "
                        "ambiguous migration state; inspect the DB by hand before retrying")
                cursor.execute('ALTER TABLE tickets RENAME TO tickets_v3')
                cursor.execute(_V4_TICKETS_DDL)
                cursor.execute(_V4_COPY_SQL)
                stranded = cursor.execute('''
                    SELECT COUNT(*) FROM tickets_v3 o
                    WHERE NOT EXISTS (SELECT 1 FROM tickets t WHERE t.id = o.id)
                ''').fetchone()[0]
                if stranded:
                    raise RuntimeError(
                        f"migration 4 copy left {stranded} row(s) behind — rolled back")
                cursor.execute('DROP TABLE tickets_v3')
                # The old table's indexes dropped with it — recreate on the rebuilt table.
                for col, name in (('status', 'status'), ('ticket_type', 'type'),
                                  ('project', 'project'), ('priority', 'priority'),
                                  ('split_from', 'split_from'), ('subject', 'subject'),
                                  ('epic', 'epic'), ('merged_into', 'merged_into')):
                    cursor.execute(
                        f'CREATE INDEX IF NOT EXISTS idx_tickets_{name} ON tickets({col})')
        cursor.execute(_V4_FINDINGS_DDL)
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_findings_merged_ticket '
                       'ON ticket_findings(merged_ticket)')
        cursor.execute('COMMIT')
    except Exception:
        cursor.execute('ROLLBACK')
        raise


_V4_TICKETS_DDL = '''
        CREATE TABLE tickets (
            id TEXT PRIMARY KEY,
            ticket_type TEXT NOT NULL CHECK(ticket_type IN ('bug', 'feature', 'task', 'improvement', 'documentation')),
            status TEXT DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'blocked', 'pending_user_verification', 'done', 'wont_fix', 'merged')),
            priority TEXT DEFAULT 'medium' CHECK(priority IN ('low', 'medium', 'high', 'critical')),
            title TEXT NOT NULL,
            description TEXT,
            project TEXT DEFAULT 'global',
            how_discovered TEXT DEFAULT 'manually logged',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            resolved_at TEXT,
            notes TEXT,
            origin TEXT CHECK(origin IN ('user_report', 'agent_found', 'checklist_review', 'automated')),
            split_from TEXT,
            user_facing INTEGER NOT NULL DEFAULT 0,
            checklist TEXT,
            subject TEXT,
            epic TEXT,
            merged_into TEXT
        )
'''

# ORDER BY rowid keeps the insertion order the listing tie-break relies on.
_V4_COPY_SQL = '''
        INSERT INTO tickets
            (id, ticket_type, status, priority, title, description, project,
             how_discovered, created_at, updated_at, resolved_at, notes,
             origin, split_from, user_facing, checklist)
        SELECT id, ticket_type, status, priority, title, description, project,
               how_discovered, created_at, updated_at, resolved_at, notes,
               origin, split_from, user_facing, checklist
        FROM tickets_v3 ORDER BY rowid
'''

# seq is the per-ticket number shown as F<seq>. merged_ticket / merged_status
# are set on the one finding that IS a merged child ticket (its id and the
# status it had when merged); moved_from is "<child id> F<n>" on a finding a
# merge carried over from the child (hops joined with " > ", newest last, so
# unmerge_ticket can send each one home). No foreign keys, like split_from.
_V4_FINDINGS_DDL = '''
        CREATE TABLE IF NOT EXISTS ticket_findings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id TEXT NOT NULL,
            seq INTEGER NOT NULL,
            text TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'open' CHECK(state IN ('open', 'fixed', 'accepted_limit', 'wont_fix', 'moved')),
            found_by TEXT,
            moved_to TEXT,
            merged_ticket TEXT,
            merged_status TEXT,
            moved_from TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            resolved_at TEXT,
            resolution_note TEXT,
            UNIQUE(ticket_id, seq)
        )
'''


def _migration_5_consideration_type(conn: sqlite3.Connection) -> None:
    """v5 (SIMP-D2-157): the 'consideration' ticket type.

    The type list is a CHECK on tickets.ticket_type, so the table is rebuilt
    the way migration 4 does it (RENAME -> CREATE -> copy -> DROP, frozen
    literal DDL, one BEGIN IMMEDIATE, row-presence assertion, rollback to the
    untouched v4 table on any failure). Every state check runs INSIDE the
    transaction: two sessions that both read user_version 4 queue on the write
    lock, and the second must see the first one's rebuilt table and no-op
    instead of rebuilding it again. No column changes — ticket_findings and
    ticket_counter are separate tables and are not touched.

    Level-4 code keeps working on a level-5 file: run_migrations skips what it
    does not know, and it reads, lists, updates, merges and closes a
    consideration row like any other (it never checks a stored type). It
    cannot create one or filter on the type (its --type choices lack it), its
    digest counts open considerations in `Open: N`, and it does not apply the
    subject rule. `--next` stays bugs-only on both levels.
    """
    cursor = conn.cursor()
    conn.commit()  # close any implicit transaction so BEGIN is legal
    cursor.execute('BEGIN IMMEDIATE')
    try:
        tables = {r[0] for r in cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if 'tickets' in tables:
            ddl = cursor.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='tickets'"
            ).fetchone()[0] or ''
            if "'consideration'" not in ddl:
                if 'tickets_v4' in tables:
                    raise RuntimeError(
                        "tickets and tickets_v4 both exist and tickets is still v4 — "
                        "ambiguous migration state; inspect the DB by hand before retrying")
                cursor.execute('ALTER TABLE tickets RENAME TO tickets_v4')
                cursor.execute(_V5_TICKETS_DDL)
                cursor.execute(_V5_COPY_SQL)
                stranded = cursor.execute('''
                    SELECT COUNT(*) FROM tickets_v4 o
                    WHERE NOT EXISTS (SELECT 1 FROM tickets t WHERE t.id = o.id)
                ''').fetchone()[0]
                if stranded:
                    raise RuntimeError(
                        f"migration 5 copy left {stranded} row(s) behind — rolled back")
                cursor.execute('DROP TABLE tickets_v4')
                # The old table's indexes dropped with it — recreate on the rebuilt table.
                for col, name in (('status', 'status'), ('ticket_type', 'type'),
                                  ('project', 'project'), ('priority', 'priority'),
                                  ('split_from', 'split_from'), ('subject', 'subject'),
                                  ('epic', 'epic'), ('merged_into', 'merged_into')):
                    cursor.execute(
                        f'CREATE INDEX IF NOT EXISTS idx_tickets_{name} ON tickets({col})')
        cursor.execute('COMMIT')
    except Exception:
        cursor.execute('ROLLBACK')
        raise


_V5_TICKETS_DDL = '''
        CREATE TABLE tickets (
            id TEXT PRIMARY KEY,
            ticket_type TEXT NOT NULL CHECK(ticket_type IN ('bug', 'feature', 'task', 'improvement', 'documentation', 'consideration')),
            status TEXT DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'blocked', 'pending_user_verification', 'done', 'wont_fix', 'merged')),
            priority TEXT DEFAULT 'medium' CHECK(priority IN ('low', 'medium', 'high', 'critical')),
            title TEXT NOT NULL,
            description TEXT,
            project TEXT DEFAULT 'global',
            how_discovered TEXT DEFAULT 'manually logged',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            resolved_at TEXT,
            notes TEXT,
            origin TEXT CHECK(origin IN ('user_report', 'agent_found', 'checklist_review', 'automated')),
            split_from TEXT,
            user_facing INTEGER NOT NULL DEFAULT 0,
            checklist TEXT,
            subject TEXT,
            epic TEXT,
            merged_into TEXT
        )
'''

# Every v4 column, ORDER BY rowid: the insertion order the listing tie-break relies on.
_V5_COPY_SQL = '''
        INSERT INTO tickets
            (id, ticket_type, status, priority, title, description, project,
             how_discovered, created_at, updated_at, resolved_at, notes,
             origin, split_from, user_facing, checklist, subject, epic, merged_into)
        SELECT id, ticket_type, status, priority, title, description, project,
               how_discovered, created_at, updated_at, resolved_at, notes,
               origin, split_from, user_facing, checklist, subject, epic, merged_into
        FROM tickets_v4 ORDER BY rowid
'''


def _migration_6_size(conn: sqlite3.Connection) -> None:
    """v6 (SIMP-D1-200): tickets.size, the size track of delegated work
    (S, M or L). NULL allowed: older tickets have no size. A plain guarded ADD
    COLUMN like migration 3 — a column CHECK is allowed on ADD COLUMN, so no
    rebuild. Level-5 code keeps working on a level-6 file: it never names the
    column, and its INSERTs leave it NULL."""
    cursor = conn.cursor()
    cols = {r[1] for r in cursor.execute('PRAGMA table_info(tickets)').fetchall()}
    if 'size' not in cols:
        cursor.execute("ALTER TABLE tickets ADD COLUMN size TEXT "
                       "CHECK (size IN ('S', 'M', 'L'))")
    conn.commit()


def _migration_7_fast(conn: sqlite3.Connection) -> None:
    """v7 (SIMP-D1-208): tickets.fast_base, the commit a fast build's
    unchecked code starts from. NULL allowed: older tickets have none. A plain
    guarded ADD COLUMN like migration 6. Level-6 code keeps working on a
    level-7 file: it never names the column, and its INSERTs leave it NULL."""
    cursor = conn.cursor()
    cols = {r[1] for r in cursor.execute('PRAGMA table_info(tickets)').fetchall()}
    if 'fast_base' not in cols:
        cursor.execute("ALTER TABLE tickets ADD COLUMN fast_base TEXT")
    conn.commit()


MIGRATIONS = [
    (1, _migration_1_base_schema),
    (2, _migration_2_origin_split_status),
    (3, _migration_3_user_facing_checklist),
    (4, _migration_4_findings_groups_merge),
    (5, _migration_5_consideration_type),
    (6, _migration_6_size),
    (7, _migration_7_fast),
]


def _next_id(cursor: sqlite3.Cursor, prefix: str) -> str:
    """Atomically increment counter and return PREFIX-<MACHINE>-NNN id."""
    machine = get_machine_id()
    if not machine:
        raise RuntimeError(
            "No machine id configured — add a top-level `machine: <ID>` key to "
            "projects.yaml (e.g. `machine: L1` for laptop 1, `machine: D1` for "
            "desktop 1). Ticket IDs embed it so machines never mint colliding IDs."
        )
    cursor.execute('UPDATE ticket_counter SET next_num = next_num + 1 WHERE id = 1')
    cursor.execute('SELECT next_num - 1 AS num FROM ticket_counter WHERE id = 1')
    num = cursor.fetchone()['num']
    return f"{prefix}-{machine}-{num:03d}"


def _resolve_target_for_id(ticket_id: str, target: str = None) -> str:
    """Resolve target project from ticket ID prefix when target is not explicit."""
    if target:
        return target
    inferred = infer_project_from_prefix(ticket_id)
    return inferred  # May be None — will fall through to active project


def _norm_subject(raw) -> tuple:
    """(value, error). A subject is a short kebab-case group slug; '' or
    'none' clears it (value None)."""
    text = str(raw or '').strip().lower()
    if text in _CLEAR_WORDS:
        return None, None
    if len(text) > SUBJECT_MAX or not SUBJECT_RE.match(text):
        return None, (f"Invalid subject '{raw}' — a lowercase slug like 'mob-combat' "
                      f"(a-z, 0-9, dashes; at most {SUBJECT_MAX} characters)")
    return text, None


def _norm_size(raw) -> tuple:
    """(value, error). A size is S, M or L in any letter case, stored upper
    case; '' or 'none' clears it (value None)."""
    text = str(raw or '').strip()
    if text.lower() in _CLEAR_WORDS:
        return None, None
    if text.upper() not in VALID_SIZES:
        return None, (f"Invalid size '{raw}'. Must be one of: {VALID_SIZES} "
                      f"(S small, M normal, L large)")
    return text.upper(), None


def _norm_fast(raw) -> tuple:
    """(value, error). A fast base is a commit id, 7 to 40 hex characters in
    any letter case, stored lower case; '' or 'none' clears it (value None)."""
    text = str(raw or '').strip()
    if text.lower() in _CLEAR_WORDS:
        return None, None
    if not FAST_RE.match(text.lower()):
        return None, (f"Invalid fast base '{raw}' — a commit id, 7 to 40 hex characters "
                      f"(git rev-parse --short HEAD); none clears it")
    return text.lower(), None


def consideration_subject_error(ticket_id: str = None) -> str:
    """Why a consideration without a subject is refused, with the flag to use
    (SIMP-D2-157). ticket_id is given on a re-type, None on a create."""
    what = f"{ticket_id} has no subject — a" if ticket_id else "A"
    return (f"{what} consideration needs --subject naming the placeholder content it "
            f"depends on, e.g. --subject placeholder-mobs. It is not worked until that "
            f"placeholder is replaced, and the subject is how it is found again then "
            f"(ticket_list --type consideration --subject placeholder-mobs).")


def _check_epic(cursor: sqlite3.Cursor, epic_id: str, ticket_id: str = None) -> Optional[str]:
    """Error text when epic_id cannot be the epic of ticket_id, else None.
    An epic is another ticket in the SAME DB. Epics are one level deep (an
    epic has no epic of its own), which is also what keeps the links acyclic."""
    if ticket_id and epic_id == ticket_id:
        return f"{ticket_id} cannot be its own epic"
    row = cursor.execute('SELECT id, status, epic, merged_into FROM tickets WHERE id = ?',
                         (epic_id,)).fetchone()
    if not row:
        return (f"Epic {epic_id} not found in this ticket DB — an epic is a ticket "
                f"in the same DB as the tickets tied to it")
    if row['status'] == MERGED_STATUS:
        return f"Epic {epic_id} is merged into {row['merged_into']} — tie to that ticket instead"
    if row['epic']:
        return (f"{epic_id} is itself tied to epic {row['epic']} — epics are one level "
                f"deep; tie to {row['epic']} instead")
    if ticket_id:
        n = cursor.execute("SELECT COUNT(*) FROM tickets WHERE epic = ? AND status != 'merged'",
                           (ticket_id,)).fetchone()[0]
        if n:
            return (f"{ticket_id} is the epic of {n} ticket(s) — epics are one level deep, "
                    f"so it cannot be tied to {epic_id}")
    return None


def create_ticket(
    ticket_type: str,
    title: str,
    description: str = '',
    project: str = None,
    how_discovered: str = 'manually logged',
    priority: str = 'medium',
    target: str = None,
    origin: str = None,
    split_from: str = None,
    user_facing: bool = False,
    subject: str = None,
    epic: str = None,
    size: str = None,
    fast: str = None,
) -> Dict[str, Any]:
    """
    Create a new ticket.

    Args:
        project: Metadata label. If None, defaults to the routed project name
                 (explicit target, else active project, else 'global').
        target: Project name to route to. If None, uses active project.
        origin: Who surfaced this — one of VALID_ORIGINS. The closure guard
                keys on it (SIMP-D2-063); the CLI requires it for bugs.
                Optional here so programmatic callers don't break — a NULL
                origin on a bug is guarded anyway (fail-safe).
        split_from: Parent ticket ID this was split from during diagnosis of
                that ticket. Queryable replacement for "Split from X" prose;
                protocol_gate's reframe check reads it.
        user_facing: The change alters something the user runs, reads or sees
                (SIMP-D2-080). Set-only: the closure guard then requires a
                recorded checklist + the user's confirmation to close.
        subject: Group slug (kebab-case, e.g. 'mob-combat') — SIMP-D2-155.
                REQUIRED for a consideration (SIMP-D2-157): the placeholder
                content it depends on, e.g. 'placeholder-mobs'. It must be
                given — one inherited from split_from does not count.
        epic: Id of the ticket in the same DB that acts as this one's epic.
                With split_from set and neither subject nor epic given, both
                are inherited from the parent (reported under "inherited").
        size: Size track of delegated work, 'S', 'M' or 'L' (any case,
                stored upper case) — SIMP-D1-200. None = not set.
        fast: The commit a fast build is unchecked since (7 to 40 hex
                characters, stored lower case) — SIMP-D1-208. Stored in
                fast_base with the note "Fast build: unchecked since <sha>";
                refused together with size S.

    Returns:
        {"success": True, "id": "PREFIX-NNN", "ticket": {...}}
    """
    if ticket_type not in VALID_TYPES:
        return {"success": False, "error": f"Invalid type. Must be one of: {VALID_TYPES}"}
    if priority not in VALID_PRIORITIES:
        return {"success": False, "error": f"Invalid priority. Must be one of: {VALID_PRIORITIES}"}
    if origin is not None and origin not in VALID_ORIGINS:
        return {"success": False, "error": f"Invalid origin. Must be one of: {VALID_ORIGINS}"}
    subject, subject_error = _norm_subject(subject)
    if subject_error:
        return {"success": False, "error": subject_error}
    if ticket_type == CONSIDERATION_TYPE and subject is None:
        return {"success": False, "error": consideration_subject_error()}
    size, size_error = _norm_size(size)
    if size_error:
        return {"success": False, "error": size_error}
    fast, fast_error = _norm_fast(fast)
    if fast_error:
        return {"success": False, "error": fast_error}
    if fast and size == 'S':
        return {"success": False, "error": f"Size S refused: {FAST_SIZE_ERROR}"}
    epic = (epic or '').strip().upper() or None

    try:
        prefix = get_ticket_prefix(target)
        conn = get_connection(target=target)
    except ValueError as e:
        return {"success": False, "error": str(e)}

    # Default the project label to wherever the ticket is actually routed,
    # so the column stays consistent with the DB it lands in.
    if not project:
        if target:
            project = target
        else:
            active = get_active_project()
            project = active["name"] if active else "global"

    cursor = conn.cursor()

    # A ticket split off another starts in its parent's group unless told
    # otherwise — related tickets stay together (SIMP-D2-155).
    inherited = {}
    if split_from and subject is None and epic is None:
        parent = cursor.execute('SELECT subject, epic FROM tickets WHERE id = ?',
                                (split_from,)).fetchone()
        if parent:
            inherited = {k: parent[k] for k in ('subject', 'epic') if parent[k]}
            subject, epic = parent['subject'], parent['epic']
    if epic and 'epic' not in inherited:
        epic_error = _check_epic(cursor, epic)
        if epic_error:
            conn.close()
            return {"success": False, "error": epic_error}

    try:
        ticket_id = _next_id(cursor, prefix)
    except RuntimeError as e:
        # Missing `machine:` in projects.yaml — the guidance in the raise must
        # reach the caller as a clean error, not a traceback, and the
        # connection must not leak. (SIMP-D2-034)
        conn.close()
        return {"success": False, "error": str(e)}

    cursor.execute('''
        INSERT INTO tickets (id, ticket_type, title, description, project, how_discovered,
                             priority, origin, split_from, user_facing, subject, epic, size,
                             fast_base)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (ticket_id, ticket_type, title, description, project, how_discovered, priority,
          origin, split_from, 1 if user_facing else 0, subject, epic, size, fast))
    if fast:
        _note_sql(cursor, ticket_id, f'Fast build: unchecked since {fast}', utc_now_db())

    conn.commit()

    cursor.execute('SELECT * FROM tickets WHERE id = ?', (ticket_id,))
    ticket = row_to_dict(cursor.fetchone())
    conn.close()

    result = {"success": True, "id": ticket_id, "ticket": ticket}
    if inherited:
        result["inherited"] = inherited
    return result


def _validate_checklist_path(raw: str, target: str = None) -> Optional[str]:
    """A checklist path is accepted when it names an existing *-manual-tests.md
    file, resolved as given, relative to the routed project's path, or
    relative to the brain root. Stored as given (forward slashes)."""
    try:
        if not raw or not str(raw).endswith('-manual-tests.md'):
            return None
        candidate = Path(raw)
        bases = [Path.cwd()]
        try:
            proj = get_project(target) if target else get_active_project()
            if proj:
                bases.append(Path(proj['path']))
        except Exception:
            pass
        bases.append(Path(__file__).resolve().parents[3])
        for base in ([Path('.')] if candidate.is_absolute() else bases):
            if (base / candidate).is_file():
                return str(raw).replace('\\', '/')
        return None
    except Exception:
        return None


def _log_closure_guard(ticket_id: str, outcome: str, reason: str = None) -> None:
    """Audit trail for the closure guard in database/hooks.db. Fail-open and
    silent — logging must never break a ticket write (hook_state's contract)."""
    try:
        try:
            from ..memory import hook_state
        except ImportError:
            import sys as _sys
            _sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "memory"))
            import hook_state
        hook_state.log_event("closure_guard", "", ticket_id, outcome, reason=reason)
    except Exception:
        pass


def _is_user_reported(existing: Dict[str, Any]) -> bool:
    return (existing.get('origin') == 'user_report'
            or (existing.get('origin') is None and existing.get('ticket_type') == 'bug'))


def _open_findings(cursor: sqlite3.Cursor, ticket_id: str) -> List[Dict[str, Any]]:
    return [dict(r) for r in cursor.execute(
        "SELECT seq, text, found_by FROM ticket_findings "
        "WHERE ticket_id = ? AND state = 'open' ORDER BY seq", (ticket_id,)).fetchall()]


def _carried_user_reports(cursor: sqlite3.Cursor, ticket_id: str) -> List[str]:
    """Ids of user-reported bugs merged into this ticket before the user had
    confirmed them (SIMP-D2-155). The parent inherits their rule-1 requirement:
    a merge must not be a way to close a user's report without the user's
    word. Keyed on the merge findings, which travel with a second merge, so a
    report folded twice is still carried."""
    return [r[0] for r in cursor.execute('''
        SELECT c.id FROM ticket_findings f JOIN tickets c ON c.id = f.merged_ticket
        WHERE f.ticket_id = ? AND f.state != 'moved'
          AND COALESCE(f.merged_status, '') NOT IN ('done', 'wont_fix')
          AND (c.origin = 'user_report' OR (c.origin IS NULL AND c.ticket_type = 'bug'))
        ORDER BY f.seq
    ''', (ticket_id,)).fetchall()]


def _clip(text: str, width: int) -> str:
    """One line, at most width characters."""
    flat = ' '.join((text or '').split())
    return flat if len(flat) <= width else flat[:width - 1] + '…'


def _closure_guard(existing: Dict[str, Any], new_status: str,
                   user_confirmed: str, checklist_recorded: str = None,
                   cursor: sqlite3.Cursor = None) -> Optional[Dict[str, Any]]:
    """Deny the transitions that only the user may authorise. Returns an
    error dict to deny, else None to allow.

    Rule 4 (SIMP-D1-208, checked first): done is denied while the ticket
    carries a fast mark (fast_base): its code was built fast, with no tests
    and no review, and was never checked. The exits are hardening it (size M
    or L, review, fix, then --fast none) or dropping it (wont_fix). Every
    other status stays open to it, under rules 1-3. existing carries the
    fast_base the ticket will have after this call, so `--fast none --status
    done` in one call is allowed.

    Rule 3 (SIMP-D2-155, checked next): pending_user_verification / done /
    wont_fix are denied while any finding on the ticket is open. A finding is
    part of the ticket's own work, so the ticket is not finished until each
    one is fixed, accepted as a known limit, declined, or promoted to its own
    ticket. Needs the cursor; without one the rule is skipped.

    Rule 1 (SIMP-D2-063): done/wont_fix on a user-reported bug (origin
    'user_report', or NULL-origin bugs fail-safe) needs --user-confirmed.
    Covers wont_fix too: "your component is innocent" must not be a bypass.
    A ticket that had an unconfirmed user-reported bug merged into it is
    guarded the same way (_carried_user_reports).

    Rule 2 (SIMP-D2-080): a user-facing ticket (user_facing = 1) ships with a
    checkbox checklist the user runs. pending_user_verification is denied
    until a checklist path is recorded on the ticket (or passed in the same
    call); done/wont_fix additionally need --user-confirmed quoting the user's
    marks. Hard deny in the tool, because prose versions of this rule lost to
    momentum (2026-09-05 report review). Skipped for a project whose
    projects.yaml entry says `checklists: false` (SIMP-L3-025); rules 1 and 3
    still apply there.

    Fail-open: an internal error prints a visible degraded marker and allows
    the write — a broken guard must never block ticket operations.
    """
    try:
        tid = existing.get('id', '?')
        confirmed = bool(user_confirmed and user_confirmed.strip())
        if new_status == 'done' and existing.get('fast_base'):
            _log_closure_guard(tid, 'denied', 'fast:unchecked')
            return {"success": False, "error": (
                f"[closure-guard] {tid} is a fast build, unchecked since "
                f"{existing['fast_base']} — 'done' is denied while the fast mark is set "
                f"(SIMP-D1-208). Exits: harden it (--size M or L, review, fix, then "
                f"--fast none) | drop it (--status wont_fix)."
            )}
        if cursor is not None and new_status in FINDINGS_BLOCK_STATUSES:
            open_f = _open_findings(cursor, tid)
            if open_f:
                _log_closure_guard(tid, 'denied', 'findings:open')
                listing = '\n'.join(
                    f"  F{f['seq']}{' [' + f['found_by'] + ']' if f.get('found_by') else ''} "
                    f"{_clip(f['text'], 100)}" for f in open_f)
                return {"success": False, "error": (
                    f"[closure-guard] {tid} has {len(open_f)} open finding(s) — "
                    f"'{new_status}' is denied until each one is resolved (SIMP-D2-155):\n"
                    f"{listing}\n"
                    f"Exits, per finding: --resolve-finding N --as fixed | "
                    f"--resolve-finding N --as accepted_limit --finding-note \"<the limit, "
                    f"as the user will be told>\" | --promote-finding N (an entirely new "
                    f"bug: its own ticket, not worked right away)."
                )}
        carried = (_carried_user_reports(cursor, tid)
                   if cursor is not None and new_status in TERMINAL_STATUSES else [])
        if existing.get('user_facing') and checklists_enabled_for_ticket(tid):
            if new_status == 'pending_user_verification' and not checklist_recorded:
                _log_closure_guard(tid, 'denied', 'user_facing:no-checklist')
                return {"success": False, "error": (
                    f"[closure-guard] {tid} is user-facing — it ships with a checkbox checklist "
                    f"the user runs (SIMP-D2-080). Write it first (simplex checklist new "
                    f"--feature <slug> --ticket {tid} --covers <paths>), then park with "
                    f"--checklist testing/<date>/NN-<date>_<slug>-manual-tests.md "
                    f"--status pending_user_verification."
                )}
            if new_status in TERMINAL_STATUSES:
                if not checklist_recorded:
                    _log_closure_guard(tid, 'denied', 'user_facing:no-checklist')
                    return {"success": False, "error": (
                        f"[closure-guard] {tid} is user-facing and has no checklist recorded — "
                        f"the user's checklist marks are the only acceptance (SIMP-D2-080). "
                        f"Write the checklist, park at pending_user_verification, and close "
                        f"only with --user-confirmed quoting their marks."
                    )}
                if not confirmed:
                    _log_closure_guard(tid, 'denied', 'user_facing:no-confirmation')
                    return {"success": False, "error": (
                        f"[closure-guard] {tid} is user-facing — '{new_status}' requires "
                        f"--user-confirmed \"<the user's marks or words from "
                        f"{checklist_recorded}>\" (SIMP-D2-080)."
                    )}
                _log_closure_guard(tid, 'allowed', f'user_facing:{new_status}')
                return None
        if new_status not in TERMINAL_STATUSES:
            return None
        if not _is_user_reported(existing) and not carried:
            return None
        if confirmed:
            _log_closure_guard(tid, 'allowed', new_status)
            return None
        _log_closure_guard(tid, 'denied', new_status)
        what = ("is a user-reported bug" if _is_user_reported(existing) else
                f"carries user-reported bug(s) merged into it ({', '.join(carried)})")
        return {"success": False, "error": (
            f"[closure-guard] {tid} {what} — the user is "
            f"the only oracle for 'the symptom is gone'. Set --status "
            f"pending_user_verification and ask the user to test; '{new_status}' requires "
            f"--user-confirmed \"<the user's verbatim confirmation>\"."
        )}
    except Exception as e:
        print(f"[closure-guard degraded: {type(e).__name__}: {e} — run doctor.py]",
              file=sys.stderr)
        _log_closure_guard(existing.get('id', '?') if isinstance(existing, dict) else '?',
                           'degraded', type(e).__name__)
        return None


def _retype_guard(existing: Dict[str, Any], new_type: str,
                  user_confirmed: str) -> Optional[Dict[str, Any]]:
    """Deny re-typing a user-reported bug away from 'bug' without the user's
    word (SIMP-D2-157). Returns an error dict to deny, else None to allow.

    Same population as closure-guard rule 1 (_is_user_reported: origin
    'user_report', or a NULL-origin bug fail-safe). What the user reports is a
    bug until they say otherwise — and a NULL-origin bug that stopped being a
    'bug' would leave rule 1 altogether, so the re-type would be a way to
    close a user's report without the user. Fail-open like the closure guard.
    """
    try:
        if existing.get('ticket_type') != 'bug' or new_type == 'bug':
            return None
        if not _is_user_reported(existing):
            return None
        tid = existing.get('id', '?')
        if user_confirmed and user_confirmed.strip():
            _log_closure_guard(tid, 'allowed', f'retype:{new_type}')
            return None
        _log_closure_guard(tid, 'denied', f'retype:{new_type}')
        return {"success": False, "error": (
            f"[closure-guard] {tid} is a user-reported bug — the user's symptom is a bug "
            f"until they say otherwise. Re-typing it to '{new_type}' requires "
            f"--user-confirmed \"<the user's words>\" (SIMP-D2-157)."
        )}
    except Exception as e:
        print(f"[closure-guard degraded: {type(e).__name__}: {e} — run doctor.py]",
              file=sys.stderr)
        _log_closure_guard(existing.get('id', '?') if isinstance(existing, dict) else '?',
                           'degraded', type(e).__name__)
        return None


def _carried_or_empty(cursor: sqlite3.Cursor, ticket_id: str) -> List[str]:
    """_carried_user_reports for use outside the guard's own fail-open block."""
    try:
        return _carried_user_reports(cursor, ticket_id)
    except Exception:
        return []


def update_ticket(ticket_id: str, target: str = None, user_confirmed: str = None,
                  **fields) -> Dict[str, Any]:
    """
    Update any subset of mutable fields on a ticket.

    Mutable fields: status, priority, title, description, project, how_discovered, notes,
    subject, epic, size (None or '' / 'none' clears each; size is S/M/L in any
    case, stored upper case — SIMP-D1-200), fast_base (a commit id of 7 to 40
    hex characters, stored lower case; '' / 'none' clears — SIMP-D1-208),
    ticket_type.
    Sets updated_at automatically. Sets resolved_at when status becomes done/wont_fix.

    Fast mark (SIMP-D1-208): setting fast_base appends the note "Fast build:
    unchecked since <sha>", clearing it "Fast mark cleared (was <sha>)", in
    the same write. Size S is refused while the mark is set, whichever of the
    two this call changes; closure-guard rule 4 denies done while it is set.

    Re-type (ticket_type, SIMP-D2-157): refused on a merged ticket; a
    consideration must have a subject (its own, or one given in the same
    call) and keeps it; a user-reported bug leaves 'bug' only with
    user_confirmed (_retype_guard). A re-type appends the note
    "Re-typed <old> -> <new>" in the same write as the field change; the
    result carries a 'warning' when it produced a bug with no origin.

    Args:
        target: Project name. If None, inferred from ticket ID prefix.
        user_confirmed: Verbatim user statement confirming a guarded closure
                (SIMP-D2-063). Required for done/wont_fix on user-reported
                bugs and for re-typing one away from 'bug'; appended to the
                ticket notes as an audit string.
    """
    mutable = {'status', 'priority', 'title', 'description', 'project', 'how_discovered', 'notes',
               'user_facing', 'checklist', 'subject', 'epic', 'ticket_type', 'size',
               'fast_base'}

    resolved_target = _resolve_target_for_id(ticket_id, target)
    try:
        conn = get_connection(target=resolved_target)
    except ValueError as e:
        return {"success": False, "error": str(e)}
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM tickets WHERE id = ?', (ticket_id,))
    existing_row = cursor.fetchone()
    if not existing_row:
        conn.close()
        return {"success": False, "error": f"Ticket {ticket_id} not found"}
    existing = row_to_dict(existing_row)

    # user_facing is set-only (SIMP-D2-080): clearing it would launder a
    # ticket past the checklist rule, the same way origin is not mutable.
    if 'user_facing' in fields:
        if existing.get('user_facing') and not fields['user_facing']:
            conn.close()
            return {"success": False,
                    "error": f"{ticket_id} is already user-facing; the flag is set-only"}
        fields['user_facing'] = 1 if fields['user_facing'] else 0
        if fields['user_facing'] == 0 and not existing.get('user_facing'):
            fields.pop('user_facing')  # no-op, keep the update meaningful
    if fields.get('checklist'):
        norm = _validate_checklist_path(fields['checklist'], resolved_target)
        if norm is None:
            conn.close()
            return {"success": False, "error": (
                f"checklist not found or not a checklist: {fields['checklist']} — expected an "
                f"existing testing/<date>/NN-<date>_<slug>-manual-tests.md path")}
        fields['checklist'] = norm

    # A merged ticket is a pointer (SIMP-D2-155): its work lives on the ticket
    # it was merged into, so it takes no status of its own any more.
    if 'status' in fields and existing.get('status') == MERGED_STATUS:
        conn.close()
        return {"success": False, "error": (
            f"{ticket_id} is merged into {existing.get('merged_into')} — its status no longer "
            f"changes; work {existing.get('merged_into')} instead")}
    if 'subject' in fields:
        fields['subject'], subject_error = _norm_subject(fields['subject'])
        if subject_error:
            conn.close()
            return {"success": False, "error": subject_error}
    if 'size' in fields:
        fields['size'], size_error = _norm_size(fields['size'])
        if size_error:
            conn.close()
            return {"success": False, "error": size_error}
    if 'fast_base' in fields:
        fields['fast_base'], fast_error = _norm_fast(fields['fast_base'])
        if fast_error:
            conn.close()
            return {"success": False, "error": fast_error}
    fast_before = existing.get('fast_base')
    fast_after = fields['fast_base'] if 'fast_base' in fields else fast_before
    # A fast mark goes on a ticket still being worked: a closed or merged one
    # has no code left to check (SIMP-D1-208). Clearing stays allowed, and so
    # does a mark set in the same call that reopens the ticket.
    if (fast_after and fast_after != fast_before and existing.get('status') in NO_FAST_STATUSES
            and (fields.get('status') or existing.get('status')) in NO_FAST_STATUSES):
        conn.close()
        if existing.get('status') == MERGED_STATUS:
            return {"success": False, "error": (
                f"{ticket_id} is merged into {existing.get('merged_into')} — it takes no fast "
                f"mark; mark {existing.get('merged_into')} instead")}
        return {"success": False, "error": (
            f"{ticket_id} is {existing.get('status')} — a fast mark goes on a ticket still being "
            f"worked; reopen it in the same call (--status in_progress --fast {fast_after})")}
    size_after = fields['size'] if 'size' in fields else existing.get('size')
    if fast_after and size_after == 'S' and ('size' in fields or 'fast_base' in fields):
        conn.close()
        return {"success": False, "error": (
            f"{ticket_id}: size S refused — {FAST_SIZE_ERROR}"
            + ("" if 'size' in fields else " (it is sized S now)"))}
    if 'epic' in fields:
        epic = str(fields['epic'] or '').strip().upper()
        fields['epic'] = None if epic.lower() in _CLEAR_WORDS else epic
        if fields['epic']:
            epic_error = _check_epic(cursor, fields['epic'], ticket_id)
            if epic_error:
                conn.close()
                return {"success": False, "error": epic_error}

    # Re-type (SIMP-D2-157). Every check runs before anything is written, so a
    # refusal leaves the ticket's fields and notes untouched.
    old_type = existing.get('ticket_type')
    new_type = fields.get('ticket_type')
    same_type = False
    if new_type is not None:
        if new_type not in VALID_TYPES:
            conn.close()
            return {"success": False, "error": f"Invalid type. Must be one of: {VALID_TYPES}"}
        if existing.get('status') == MERGED_STATUS:
            conn.close()
            return {"success": False, "error": (
                f"{ticket_id} is merged into {existing.get('merged_into')} — its type no longer "
                f"changes; work {existing.get('merged_into')} instead")}
        if new_type == old_type:
            fields.pop('ticket_type')  # no-op, keep the update meaningful
            new_type, same_type = None, True
    # A consideration always names the placeholder it waits on: a subject is
    # needed to become one, and cannot be cleared while it stays one.
    subject_after = fields['subject'] if 'subject' in fields else existing.get('subject')
    if new_type == CONSIDERATION_TYPE and not subject_after:
        conn.close()
        return {"success": False, "error": consideration_subject_error(ticket_id)}
    if (new_type is None and old_type == CONSIDERATION_TYPE and 'subject' in fields
            and not subject_after):
        conn.close()
        return {"success": False, "error": (
            f"{ticket_id} is a consideration — its subject names the placeholder content it "
            f"depends on and cannot be cleared; give another (--subject placeholder-mobs) "
            f"or re-type the ticket in the same call (--type bug)")}
    if new_type is not None:
        denied = _retype_guard(existing, new_type, user_confirmed)
        if denied is not None:
            conn.close()
            return denied

    denied = _closure_guard({**existing, 'fast_base': fast_after}, fields.get('status'),
                            user_confirmed,
                            checklist_recorded=fields.get('checklist') or existing.get('checklist'),
                            cursor=cursor)
    if denied is not None:
        conn.close()
        return denied

    updates = []
    values = []

    for field, value in fields.items():
        if field not in mutable:
            continue
        if field == 'status' and value not in VALID_STATUSES:
            conn.close()
            return {"success": False, "error": f"Invalid status. Must be one of: {VALID_STATUSES}"}
        if field == 'priority' and value not in VALID_PRIORITIES:
            conn.close()
            return {"success": False, "error": f"Invalid priority. Must be one of: {VALID_PRIORITIES}"}
        updates.append(f'{field} = ?')
        values.append(value)

    if not updates:
        conn.close()
        if same_type:
            return {"success": False,
                    "error": f"{ticket_id} is already a {old_type} — nothing to update"}
        return {"success": False, "error": "No valid fields to update"}

    updates.append('updated_at = ?')
    values.append(utc_now_db())

    # Set resolved_at when closing; clear it when reopening.
    # pending_user_verification is NOT terminal — it clears resolved_at.
    new_status = fields.get('status')
    if new_status in ('done', 'wont_fix'):
        updates.append('resolved_at = ?')
        values.append(utc_now_db())
    elif new_status in ('open', 'in_progress', 'blocked', 'pending_user_verification'):
        updates.append('resolved_at = NULL')

    values.append(ticket_id)
    cursor.execute(f'UPDATE tickets SET {", ".join(updates)} WHERE id = ?', values)
    warning = None
    if new_type is not None:
        # Same write as the field change. When the user's word was needed
        # (_retype_guard), it is kept verbatim like a confirmed closure.
        stamp = utc_now_db()
        _note_sql(cursor, ticket_id, f'Re-typed {old_type} -> {new_type}', stamp)
        if (old_type == 'bug' and _is_user_reported(existing)
                and user_confirmed and user_confirmed.strip()):
            _note_sql(cursor, ticket_id, 'RE-TYPE CONFIRMED BY USER (verbatim): '
                                         f'"{user_confirmed.strip()}"', stamp)
        if new_type == 'bug' and existing.get('origin') is None:
            warning = (f"{ticket_id} is now a bug with no origin — closure-guard rule 1 "
                       f"treats it as user-reported: done/wont_fix need --user-confirmed")
    if fast_after != fast_before:
        # Same write as the field change (SIMP-D1-208).
        _note_sql(cursor, ticket_id,
                  f'Fast build: unchecked since {fast_after}' if fast_after
                  else f'Fast mark cleared (was {fast_before})', utc_now_db())
    conn.commit()

    # Guarded closure that passed: preserve the user's confirmation verbatim
    # as an audit string on the ticket (SIMP-D2-063). user_confirmed leads the
    # condition so a degraded guard (broken TERMINAL_STATUSES) short-circuits
    # past it on unconfirmed updates instead of raising here.
    if (user_confirmed and user_confirmed.strip()
            and new_status in ('done', 'wont_fix')
            and (_is_user_reported(existing) or existing.get('user_facing')
                 or _carried_or_empty(cursor, ticket_id))):
        timestamp = utc_now_db()
        cursor.execute('SELECT notes FROM tickets WHERE id = ?', (ticket_id,))
        prior = cursor.fetchone()['notes'] or ''
        separator = '\n\n' if prior else ''
        cursor.execute('UPDATE tickets SET notes = ?, updated_at = ? WHERE id = ?', (
            f'{prior}{separator}[{timestamp}] CLOSURE CONFIRMED BY USER (verbatim): '
            f'"{user_confirmed.strip()}"', timestamp, ticket_id))
        conn.commit()

    cursor.execute('SELECT * FROM tickets WHERE id = ?', (ticket_id,))
    ticket = row_to_dict(cursor.fetchone())
    conn.close()

    result = {"success": True, "id": ticket_id, "ticket": ticket}
    if new_type is not None:
        result["retyped"] = {"from": old_type, "to": new_type}
    if warning:
        result["warning"] = warning
    return result


def get_ticket(ticket_id: str, target: str = None) -> Dict[str, Any]:
    """Fetch a single ticket by ID.

    Args:
        target: Project name. If None, inferred from ticket ID prefix.
    """
    resolved_target = _resolve_target_for_id(ticket_id, target)
    try:
        conn = get_connection(target=resolved_target)
    except ValueError as e:
        return {"success": False, "error": str(e)}
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM tickets WHERE id = ?', (ticket_id,))
    ticket = row_to_dict(cursor.fetchone())
    if not ticket:
        conn.close()
        return {"success": False, "error": f"Ticket {ticket_id} not found"}
    _attach_findings(cursor, ticket)
    conn.close()
    return {"success": True, "ticket": ticket}


def _attach_findings(cursor: sqlite3.Cursor, ticket: Dict[str, Any]) -> None:
    """Add the SIMP-D2-155 read model to a ticket dict: its findings, where a
    merged ticket's text now lives, the user reports it carries, and what it
    is the epic of."""
    tid = ticket['id']
    ticket['findings'] = [dict(r) for r in cursor.execute(
        'SELECT seq, state, text, found_by, moved_to, merged_ticket, merged_status, '
        'moved_from, created_at, resolved_at, resolution_note '
        'FROM ticket_findings WHERE ticket_id = ? ORDER BY seq', (tid,)).fetchall()]
    if ticket.get('status') == MERGED_STATUS:
        row = cursor.execute("SELECT ticket_id, seq FROM ticket_findings WHERE merged_ticket = ? "
                             "AND state != 'moved' ORDER BY id DESC LIMIT 1", (tid,)).fetchone()
        ticket['merged_finding'] = dict(row) if row else None
    carried = _carried_user_reports(cursor, tid)
    if carried:
        ticket['carries_user_reports'] = carried
    linked = cursor.execute(
        "SELECT status, COUNT(*) FROM tickets WHERE epic = ? AND status != 'merged' "
        "GROUP BY status", (tid,)).fetchall()
    if linked:
        ticket['epic_of'] = {r[0]: r[1] for r in linked}


def _escape_like(text: str) -> str:
    """Escape LIKE wildcards so user text matches literally (pairs with ESCAPE '\\')."""
    return text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def list_tickets(
    status: Optional[str] = None,
    ticket_type: Optional[str] = None,
    project: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = 50,
    show_all: bool = False,
    query: Optional[str] = None,
    target: str = None,
    subject: Optional[str] = None,
    epic: Optional[str] = None,
    include_merged: bool = False,
    size: Optional[str] = None,
    fast: bool = False,
) -> Dict[str, Any]:
    """
    List tickets with optional filters.

    If show_all is False and status is None, defaults to open tickets only.
    limit <= 0 means unlimited.

    Order (documented contract, SIMP-D2-155): priority critical -> high ->
    medium -> low, oldest first within a priority, insertion order as the
    final tie-break. Bug work is taken in this order.

    Args:
        query: Case-insensitive substring match on title or description
               (LIKE-escaped, so %/_ in the query match literally).
        target: Project name to list from. If None, uses active project.
        subject: Group slug; 'none' = tickets without a subject.
        epic: Epic ticket id; 'none' = tickets tied to no epic.
        size: 'S', 'M' or 'L' (any case) — SIMP-D1-200.
        fast: Only tickets carrying a fast mark (fast_base set) — SIMP-D1-208.
        include_merged: With show_all, also return merged tickets. They are
               hidden otherwise (a merged ticket is a pointer, its work is on
               the ticket it was merged into); 'merged_hidden' counts them.

    Each ticket row carries findings_total / findings_open. 'findings_summary' in the
    result is the DB-wide open-findings summary, with the tickets whose status
    looks closed but which still carry an open finding.
    """
    try:
        conn = get_connection(target=target)
    except ValueError as e:
        return {"success": False, "error": str(e)}
    cursor = conn.cursor()

    conditions = []
    params: List[Any] = []

    if status and status not in LIST_STATUSES:
        conn.close()
        return {"success": False, "error": f"Invalid status. Must be one of: {LIST_STATUSES}"}
    hide_merged = show_all and not status and not include_merged
    if status:
        conditions.append('status = ?')
        params.append(status)
    elif not show_all:
        conditions.append('status = ?')
        params.append('open')

    if ticket_type:
        if ticket_type not in VALID_TYPES:
            conn.close()
            return {"success": False, "error": f"Invalid type. Must be one of: {VALID_TYPES}"}
        conditions.append('ticket_type = ?')
        params.append(ticket_type)

    if project:
        conditions.append('project = ?')
        params.append(project)

    if priority:
        if priority not in VALID_PRIORITIES:
            conn.close()
            return {"success": False, "error": f"Invalid priority. Must be one of: {VALID_PRIORITIES}"}
        conditions.append('priority = ?')
        params.append(priority)

    if query:
        pattern = f"%{_escape_like(query)}%"
        conditions.append("(title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')")
        params.extend([pattern, pattern])

    if size:
        if str(size).strip().upper() not in VALID_SIZES:
            conn.close()
            return {"success": False, "error": f"Invalid size. Must be one of: {VALID_SIZES}"}
        conditions.append('size = ?')
        params.append(str(size).strip().upper())

    if fast:
        conditions.append("(fast_base IS NOT NULL AND fast_base != '')")

    for column, value in (('subject', subject), ('epic', epic)):
        if value is None:
            continue
        if str(value).strip().lower() == 'none':
            conditions.append(f"({column} IS NULL OR {column} = '')")
        else:
            conditions.append(f'{column} = ?')
            params.append(str(value).strip().lower() if column == 'subject'
                          else str(value).strip().upper())

    merged_hidden = 0
    if hide_merged:
        merged_where = ' AND '.join(conditions + ["status = 'merged'"])
        merged_hidden = cursor.execute(
            f'SELECT COUNT(*) FROM tickets WHERE {merged_where}', params).fetchone()[0]
        conditions.append("status != 'merged'")

    where = ' AND '.join(conditions) if conditions else '1=1'

    # SQLite treats LIMIT 0 as "zero rows" and LIMIT -1 as "no limit", so a
    # non-positive caller limit must be translated before the bind.
    effective_limit = limit if limit > 0 else -1

    cursor.execute(f'''
        SELECT tickets.*,
               (SELECT COUNT(*) FROM ticket_findings f
                 WHERE f.ticket_id = tickets.id) AS findings_total,
               (SELECT COUNT(*) FROM ticket_findings f
                 WHERE f.ticket_id = tickets.id AND f.state = 'open') AS findings_open
        FROM tickets
        WHERE {where}
        ORDER BY {PRIORITY_SQL_CASE}, created_at ASC, tickets.rowid ASC
        LIMIT ?
    ''', params + [effective_limit])

    tickets = [row_to_dict(row) for row in cursor.fetchall()]

    cursor.execute(f'SELECT COUNT(*) AS count FROM tickets WHERE {where}', params)
    total = cursor.fetchone()['count']
    findings = _findings_summary(cursor)

    conn.close()
    return {"success": True, "tickets": tickets, "total": total, "limit": limit,
            "query": query, "merged_hidden": merged_hidden, "findings_summary": findings}


# Statuses under which a ticket still reads as being worked; an open finding on
# any other status sits behind a closed-looking row and is called out.
_WORKING_STATUSES = ('open', 'in_progress', 'blocked')


def _findings_summary(cursor: sqlite3.Cursor) -> Dict[str, Any]:
    """Open findings across the whole DB: how many, on how many tickets, the
    tickets carrying most (insertion order within a count), and every ticket
    whose status looks closed while a finding on it is still open."""
    rows = cursor.execute('''
        SELECT t.id, t.status, COUNT(*) AS n
        FROM ticket_findings f JOIN tickets t ON t.id = f.ticket_id
        WHERE f.state = 'open'
        GROUP BY t.id ORDER BY n DESC, t.rowid ASC
    ''').fetchall()
    per_ticket = [{"id": r['id'], "status": r['status'], "open": r['n']} for r in rows]
    return {
        "open": sum(r['open'] for r in per_ticket),
        "tickets": len(per_ticket),
        "top": per_ticket[:5],
        "closed_looking": [r for r in per_ticket if r['status'] not in _WORKING_STATUSES],
    }


def list_tickets_all(
    status: Optional[str] = None,
    ticket_type: Optional[str] = None,
    project: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = 50,
    show_all: bool = False,
    query: Optional[str] = None,
    subject: Optional[str] = None,
    epic: Optional[str] = None,
    include_merged: bool = False,
    size: Optional[str] = None,
    fast: bool = False,
) -> Dict[str, Any]:
    """
    List tickets across ALL project databases, merged and sorted.
    limit <= 0 means unlimited. query / subject / epic / size / fast match like list_tickets.
    """
    all_tickets = []
    total = 0
    merged_hidden = 0
    findings = {"open": 0, "tickets": 0, "top": [], "closed_looking": []}

    for proj in get_all_projects():
        db_path = Path(proj["path"]) / "database" / "tickets.db"
        if not db_path.exists():
            continue
        result = list_tickets(
            status=status,
            ticket_type=ticket_type,
            project=project,
            priority=priority,
            limit=limit,
            show_all=show_all,
            query=query,
            target=proj["name"],
            subject=subject,
            epic=epic,
            include_merged=include_merged,
            size=size,
            fast=fast,
        )
        if result.get("success"):
            all_tickets.extend(result.get("tickets", []))
            total += result.get("total", 0)
            merged_hidden += result.get("merged_hidden", 0)
            part = result.get("findings_summary") or {}
            findings["open"] += part.get("open", 0)
            findings["tickets"] += part.get("tickets", 0)
            findings["top"] = sorted(findings["top"] + part.get("top", []),
                                     key=lambda r: -r["open"])[:5]
            findings["closed_looking"] += part.get("closed_looking", [])

    # Sort merged results by priority then date
    all_tickets.sort(key=lambda t: (
        PRIORITY_ORDER.get(t.get('priority', 'low'), 4),
        t.get('created_at', ''),
    ))

    # Apply limit to merged results
    if limit > 0 and len(all_tickets) > limit:
        all_tickets = all_tickets[:limit]

    return {"success": True, "tickets": all_tickets, "total": total, "limit": limit,
            "query": query, "merged_hidden": merged_hidden, "findings_summary": findings}


def _title_norm(title: str) -> str:
    """Lowercase, punctuation stripped, whitespace collapsed."""
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", (title or "").lower()).split())


def find_similar_tickets(title: str, target: str = None, threshold: float = 0.6,
                         limit: int = 3) -> List[Dict[str, Any]]:
    """Near-duplicate titles in the routed DB, any status (SIMP-D2-071).

    Score = max(difflib ratio over normalized titles, Jaccard over word sets),
    so both "same sentence, reworded" and "same words, reordered" register.
    Advisory only — callers warn, never block. Fails closed to [] on any error
    so a duplicate check can never stop a ticket from being created.
    """
    try:
        norm = _title_norm(title)
        if not norm:
            return []
        words = set(norm.split())
        conn = get_connection(target=target)
        try:
            rows = conn.execute("SELECT id, status, title FROM tickets").fetchall()
        finally:
            conn.close()
        scored = []
        for r in rows:
            other = _title_norm(r["title"])
            if not other:
                continue
            ratio = difflib.SequenceMatcher(None, norm, other).ratio()
            ow = set(other.split())
            jaccard = len(words & ow) / len(words | ow) if (words | ow) else 0.0
            score = max(ratio, jaccard)
            if score >= threshold:
                scored.append({"id": r["id"], "status": r["status"], "title": r["title"],
                               "score": round(score, 3)})
        scored.sort(key=lambda s: s["score"], reverse=True)
        return scored[:limit]
    except Exception:
        return []


def append_note(ticket_id: str, note: str, target: str = None) -> Dict[str, Any]:
    """Append a timestamped note to the ticket's notes field.

    Args:
        target: Project name. If None, inferred from ticket ID prefix.
    """
    resolved_target = _resolve_target_for_id(ticket_id, target)
    try:
        conn = get_connection(target=resolved_target)
    except ValueError as e:
        return {"success": False, "error": str(e)}
    cursor = conn.cursor()

    cursor.execute('SELECT notes FROM tickets WHERE id = ?', (ticket_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return {"success": False, "error": f"Ticket {ticket_id} not found"}

    timestamp = utc_now_db()
    existing = row['notes'] or ''
    separator = '\n\n' if existing else ''
    new_notes = f"{existing}{separator}[{timestamp}] {note}"

    cursor.execute('''
        UPDATE tickets SET notes = ?, updated_at = ?
        WHERE id = ?
    ''', (new_notes, timestamp, ticket_id))
    conn.commit()

    cursor.execute('SELECT * FROM tickets WHERE id = ?', (ticket_id,))
    ticket = row_to_dict(cursor.fetchone())
    conn.close()

    return {"success": True, "id": ticket_id, "ticket": ticket}


# ── Findings (SIMP-D2-155) ──────────────────────────────────────────────────
# A finding made while resolving a ticket is recorded ON that ticket instead of
# being minted as a new one (user decision 2026-10-07, after 35 of 56 new bug
# tickets in three days turned out to be split off a ticket being fixed). The
# ticket then closes the way its kind closes; closure guard rule 3 holds it
# open until every finding has an outcome.

def _open_ticket(ticket_id: str, target: str = None) -> tuple:
    """(conn, cursor, ticket dict, routed target) for an existing ticket, or
    (None, None, error dict, None).

    Opens a write transaction first (BEGIN IMMEDIATE): every finding / merge
    operation reads a number or a state and then writes by it, and two
    sessions recording on one ticket must queue rather than both take F3.
    The caller ends it with commit(); close() alone rolls back."""
    resolved_target = _resolve_target_for_id(ticket_id, target)
    try:
        conn = get_connection(target=resolved_target)
    except ValueError as e:
        return None, None, {"success": False, "error": str(e)}, None
    cursor = conn.cursor()
    cursor.execute('BEGIN IMMEDIATE')
    row = cursor.execute('SELECT * FROM tickets WHERE id = ?', (ticket_id,)).fetchone()
    if not row:
        conn.close()
        return None, None, {"success": False, "error": f"Ticket {ticket_id} not found"}, None
    return conn, cursor, row_to_dict(row), resolved_target


def _next_seq(cursor: sqlite3.Cursor, ticket_id: str) -> int:
    return cursor.execute('SELECT COALESCE(MAX(seq), 0) + 1 FROM ticket_findings '
                          'WHERE ticket_id = ?', (ticket_id,)).fetchone()[0]


# How every note a tool writes by itself begins (SIMP-D1-217): the session
# digest's Latest tickets brief skips them for the newest note a person wrote.
# A new automatic note adds its prefix here. Writers: create_ticket and
# update_ticket (Fast build / Fast mark cleared, Re-typed, RE-TYPE and CLOSURE
# CONFIRMED), merge_ticket and unmerge_ticket (MERGED into / MERGED IN /
# UN-MERGED), memory_write.py's --ticket notes (Memory entry / Memory already on file as).
AUTO_NOTE_PREFIXES = (
    'Memory entry (',
    'Memory already on file as ',
    'Re-typed ',
    'RE-TYPE CONFIRMED BY USER',
    'CLOSURE CONFIRMED BY USER',
    'Fast build: unchecked since ',
    'Fast mark cleared (',
    'MERGED into ',
    'MERGED IN ',
    'UN-MERGED ',
)


def _note_sql(cursor: sqlite3.Cursor, ticket_id: str, note: str, timestamp: str) -> None:
    """append_note inside the caller's transaction."""
    prior = cursor.execute('SELECT notes FROM tickets WHERE id = ?',
                           (ticket_id,)).fetchone()['notes'] or ''
    separator = '\n\n' if prior else ''
    cursor.execute('UPDATE tickets SET notes = ?, updated_at = ? WHERE id = ?',
                   (f'{prior}{separator}[{timestamp}] {note}', timestamp, ticket_id))


def _finding_row(cursor: sqlite3.Cursor, ticket: Dict[str, Any], seq: int) -> tuple:
    """(finding dict, None) or (None, error text)."""
    row = cursor.execute('SELECT * FROM ticket_findings WHERE ticket_id = ? AND seq = ?',
                         (ticket['id'], seq)).fetchone()
    if row:
        return dict(row), None
    if ticket.get('status') == MERGED_STATUS:
        return None, (f"{ticket['id']} is merged into {ticket.get('merged_into')} — "
                      f"its findings moved there")
    return None, f"{ticket['id']} has no finding F{seq}"


def add_finding(ticket_id: str, text: str, found_by: str = None,
                target: str = None) -> Dict[str, Any]:
    """Record something found while this ticket was being worked. It starts
    'open' and holds the ticket open (closure guard rule 3) until resolved.

    Refused on a done / wont_fix / merged ticket: a finding belongs to a
    ticket being worked, and an open finding must never sit behind a closed
    status. Allowed on a parked (pending_user_verification) ticket — review
    rounds find things — with a 'warning' in the result.
    """
    text = (text or '').strip()
    if not text:
        return {"success": False, "error": "A finding needs text"}
    conn, cursor, ticket, _ = _open_ticket(ticket_id, target)
    if conn is None:
        return ticket
    status = ticket.get('status')
    if status == MERGED_STATUS or status in ('done', 'wont_fix'):
        conn.close()
        if status == MERGED_STATUS:
            return {"success": False, "error": (
                f"{ticket_id} is merged into {ticket.get('merged_into')} — record the "
                f"finding there")}
        return {"success": False, "error": (
            f"{ticket_id} is {status} — a finding belongs to a ticket being worked. If this "
            f"is part of that ticket's work, reopen it first (ticket_update --id {ticket_id} "
            f"--status in_progress); if it is an entirely new bug, create a ticket "
            f"(ticket_create --split-from {ticket_id}).")}
    seq = _next_seq(cursor, ticket_id)
    now = utc_now_db()
    found_by = (found_by or '').strip().lower()[:30] or None
    cursor.execute('INSERT INTO ticket_findings (ticket_id, seq, text, found_by, created_at) '
                   'VALUES (?, ?, ?, ?, ?)', (ticket_id, seq, text, found_by, now))
    cursor.execute('UPDATE tickets SET updated_at = ? WHERE id = ?', (now, ticket_id))
    conn.commit()
    conn.close()
    result = {"success": True, "id": ticket_id, "seq": seq,
              "finding": {"seq": seq, "state": "open", "text": text, "found_by": found_by}}
    if status == 'pending_user_verification':
        result["warning"] = (
            f"{ticket_id} is parked at pending_user_verification with an open finding — it "
            f"cannot close until F{seq} is resolved; move it back to in_progress if work resumes")
    return result


def resolve_finding(ticket_id: str, seq: int, state: str, note: str = None,
                    target: str = None) -> Dict[str, Any]:
    """Give a finding its outcome: fixed, accepted_limit (a known limit the
    user is told about), wont_fix, or open (reopen). accepted_limit and
    wont_fix need a note — the reason is the record. A 'moved' finding was
    promoted to its own ticket and is resolved there."""
    if state not in RESOLVE_STATES:
        return {"success": False, "error": f"Invalid finding state. Must be one of: {RESOLVE_STATES}"}
    note = (note or '').strip() or None
    if state in ('accepted_limit', 'wont_fix') and not note:
        return {"success": False, "error": (
            f"--as {state} needs --finding-note: the reason is the record"
            + (" (state the limit the way the user will be told it)"
               if state == 'accepted_limit' else ""))}
    conn, cursor, ticket, _ = _open_ticket(ticket_id, target)
    if conn is None:
        return ticket
    finding, error = _finding_row(cursor, ticket, seq)
    if not error and finding['state'] == 'moved':
        error = (f"{ticket_id} F{seq} was promoted to {finding['moved_to']} — "
                 f"it is resolved on that ticket")
    if not error and state == 'open' and ticket.get('status') in ('done', 'wont_fix'):
        error = (f"{ticket_id} is {ticket['status']} — reopen the ticket first "
                 f"(ticket_update --id {ticket_id} --status in_progress); an open finding "
                 f"must not sit behind a closed status")
    if error:
        conn.close()
        return {"success": False, "error": error}
    now = utc_now_db()
    if state == 'open':
        # Reopening keeps the earlier outcome in the note — nothing is lost.
        was = f"reopened (was {finding['state']}"
        was += f": {finding['resolution_note']})" if finding.get('resolution_note') else ")"
        note = f"{was} — {note}" if note else was
    cursor.execute('UPDATE ticket_findings SET state = ?, resolved_at = ?, resolution_note = ? '
                   'WHERE ticket_id = ? AND seq = ?',
                   (state, None if state == 'open' else now,
                    note if note else finding.get('resolution_note'), ticket_id, seq))
    cursor.execute('UPDATE tickets SET updated_at = ? WHERE id = ?', (now, ticket_id))
    conn.commit()
    conn.close()
    return {"success": True, "id": ticket_id, "seq": seq, "state": state,
            "was": finding['state']}


def promote_finding(ticket_id: str, seq: int, target: str = None) -> Dict[str, Any]:
    """Turn a finding into its own ticket: the finding turned out to be an
    ENTIRELY NEW bug, not part of this ticket's work. Mints an open bug
    (origin agent_found, split_from this ticket, same subject and epic,
    priority medium), marks the finding 'moved' with moved_to, in one
    transaction. The new ticket is a record — it is not worked right away.

    A finding recorded --found-by user becomes a user_report bug instead:
    what the user reported stays under closure-guard rule 1 when it leaves
    the ticket, or promoting would be a way to close it without their word."""
    conn, cursor, ticket, resolved_target = _open_ticket(ticket_id, target)
    if conn is None:
        return ticket
    finding, error = _finding_row(cursor, ticket, seq)
    if not error and finding['state'] == 'moved':
        error = f"{ticket_id} F{seq} was already promoted to {finding['moved_to']}"
    if not error and finding.get('merged_ticket'):
        error = (f"{ticket_id} F{seq} is merged ticket {finding['merged_ticket']} — it "
                 f"already is a ticket and cannot be promoted. To make it its own ticket "
                 f"again: ticket_merge.py {finding['merged_ticket']} --undo")
    if not error and finding['state'] == 'fixed':
        error = (f"{ticket_id} F{seq} is fixed — nothing is left to promote; reopen it "
                 f"first (--resolve-finding {seq} --as open) if the fix did not hold")
    if error:
        conn.close()
        return {"success": False, "error": error}
    try:
        new_id = _next_id(cursor, get_ticket_prefix(resolved_target))
    except (RuntimeError, ValueError) as e:
        conn.rollback()
        conn.close()
        return {"success": False, "error": str(e)}
    now = utc_now_db()
    who = f", found by {finding['found_by']}" if finding.get('found_by') else ""
    lines = finding['text'].strip().splitlines()
    # The new ticket has not been sized yet (SIMP-D1-200): its size is NULL.
    cursor.execute('''
        INSERT INTO tickets (id, ticket_type, title, description, project, how_discovered,
                             priority, origin, split_from, subject, epic, size)
        VALUES (?, 'bug', ?, ?, ?, ?, 'medium', ?, ?, ?, ?, NULL)
    ''', (new_id, _clip(lines[0] if lines else finding['text'], 100),
          f"{finding['text'].strip()}\n\nPromoted from {ticket_id} finding F{seq}{who}: an "
          f"entirely new bug found while that ticket was being worked — recorded, not "
          f"worked right away (SIMP-D2-155).",
          ticket.get('project') or 'global', f"promoted from {ticket_id} F{seq}",
          'user_report' if finding.get('found_by') == 'user' else 'agent_found',
          ticket_id, ticket.get('subject'), ticket.get('epic')))
    cursor.execute("UPDATE ticket_findings SET state = 'moved', moved_to = ?, resolved_at = ? "
                   "WHERE ticket_id = ? AND seq = ?", (new_id, now, ticket_id, seq))
    cursor.execute('UPDATE tickets SET updated_at = ? WHERE id = ?', (now, ticket_id))
    conn.commit()
    new_ticket = row_to_dict(cursor.execute('SELECT * FROM tickets WHERE id = ?',
                                            (new_id,)).fetchone())
    conn.close()
    return {"success": True, "id": ticket_id, "seq": seq, "new_id": new_id,
            "ticket": new_ticket}


# ── Merge (SIMP-D2-155) ─────────────────────────────────────────────────────

_MERGE_FINDING_STATE = {
    'open': 'open', 'in_progress': 'open', 'blocked': 'open',
    'pending_user_verification': 'fixed', 'done': 'fixed', 'wont_fix': 'wont_fix',
}
_NOTE_STAMP = re.compile(r'(?m)^\[(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}:\d{2}\] ')


def _notes_digest(notes: str, child_id: str, keep: int = 10, width: int = 160) -> str:
    """One clipped line per note, the newest `keep` — the notes themselves
    stay whole on the merged ticket, so the digest may be lossy."""
    parts = _NOTE_STAMP.split(notes or '')
    entries = ([('', parts[0])] if parts[0].strip() else []) + list(zip(parts[1::2], parts[2::2]))
    if not entries:
        return ''
    shown = f", newest {keep} shown" if len(entries) > keep else ""
    lines = [f"- {date + ' ' if date else ''}{_clip(body, width)}" for date, body in entries[-keep:]]
    return (f"Notes on {child_id} ({len(entries)}{shown}; full text stays on that ticket):\n"
            + '\n'.join(lines))


def merge_ticket(child_id: str, parent_id: str, reason: str = None, dry_run: bool = False,
                 target: str = None) -> Dict[str, Any]:
    """Fold child into parent without losing anything.

    The child's title, description and a digest of its notes become ONE
    finding on the parent (open if the child was open / in_progress / blocked,
    fixed if pending_user_verification / done, wont_fix if wont_fix); the
    child's own findings move to the parent and are renumbered; the child
    becomes 'merged' with merged_into set and keeps every word it had. Both
    tickets get a note. One transaction — dry_run runs it and rolls back, so
    the preview is the merge.

    Not a way round the closure guard: the parent INHERITS what the child
    still owed the user. An unconfirmed user-reported child makes the parent
    need --user-confirmed (rule 1, via _carried_user_reports); an unfinished
    user-facing child makes the parent user-facing (rule 2); an unfinished
    child with a fast mark gives an unmarked parent its fast_base (rule 4,
    SIMP-D1-208: the unchecked code still owes a check), and is refused
    into an unmarked parent sized S (a fast build is never hardened at S).
    An unfinished
    child cannot be folded into a done / wont_fix parent, and an open child
    raises the parent's priority to its own, so its place in the bug order
    survives.

    Refused: self-merge, tickets in different DBs, a child already merged, a
    parent that is itself merged, a loop, and a child that is someone's epic.
    """
    child_id = (child_id or '').strip().upper()
    parent_id = (parent_id or '').strip().upper()
    if not child_id or not parent_id:
        return {"success": False, "error": "merge needs a child id and a parent id"}
    if child_id == parent_id:
        return {"success": False, "error": f"{child_id} cannot be merged into itself"}
    child_target = _resolve_target_for_id(child_id, target)
    if child_target != _resolve_target_for_id(parent_id, target):
        return {"success": False, "error": (
            f"{child_id} and {parent_id} live in different ticket DBs — a merge stays "
            f"inside one DB")}
    conn, cursor, child, _ = _open_ticket(child_id, child_target)
    if conn is None:
        return child

    def refuse(message: str) -> Dict[str, Any]:
        conn.rollback()
        conn.close()
        return {"success": False, "error": message}

    parent = row_to_dict(cursor.execute('SELECT * FROM tickets WHERE id = ?',
                                        (parent_id,)).fetchone())
    if not parent:
        return refuse(f"{parent_id} not found in the ticket DB that holds {child_id} — "
                      f"a merge stays inside one DB")
    if child['status'] == MERGED_STATUS:
        return refuse(f"{child_id} is already merged into {child.get('merged_into')}")
    hop, seen = parent, set()
    while hop and hop.get('merged_into') and hop['id'] not in seen:
        seen.add(hop['id'])
        if hop['merged_into'] == child_id:
            return refuse(f"{parent_id} is already merged into {child_id} — merging "
                          f"{child_id} into it would loop")
        hop = row_to_dict(cursor.execute('SELECT id, merged_into FROM tickets WHERE id = ?',
                                         (hop['merged_into'],)).fetchone())
    if parent['status'] == MERGED_STATUS:
        return refuse(f"{parent_id} is itself merged into {parent.get('merged_into')} — "
                      f"merge into that ticket instead")
    n_epic = cursor.execute("SELECT COUNT(*) FROM tickets WHERE epic = ? AND status != 'merged'",
                            (child_id,)).fetchone()[0]
    if n_epic:
        return refuse(f"{child_id} is the epic of {n_epic} ticket(s) — tie them to another "
                      f"epic first (ticket_update --id <ID> --epic {parent_id}), then merge")
    child_closed = child['status'] in ('done', 'wont_fix')
    child_open_findings = _open_findings(cursor, child_id)
    if parent['status'] in ('done', 'wont_fix') and (not child_closed or child_open_findings):
        return refuse(
            f"{parent_id} is {parent['status']} and {child_id} is not finished "
            f"({child['status']}, {len(child_open_findings)} open finding(s)) — unfinished "
            f"work cannot be folded into a closed ticket. Reopen {parent_id} first "
            f"(ticket_update --id {parent_id} --status in_progress).")

    # An unfinished fast build still owes a check (SIMP-D1-208). A wont_fix
    # child dropped its code, so it owes nothing. A parent sized S cannot take
    # the mark: a fast build is hardened at M or L, never S.
    inherit_fast = bool(child.get('fast_base') and not child_closed
                        and not parent.get('fast_base'))
    if inherit_fast and parent.get('size') == 'S':
        return refuse(
            f"{parent_id} is sized S and {child_id} is a fast build, unchecked since "
            f"{child['fast_base']} — a fast build is hardened at M or L, never S, so "
            f"{parent_id} cannot take its mark. Re-size {parent_id} first "
            f"(ticket_update.py --id {parent_id} --size M, or L), then merge.")

    now = utc_now_db()
    state = _MERGE_FINDING_STATE.get(child['status'], 'open')
    seq = _next_seq(cursor, parent_id)
    text = f"[merged {child_id}] {child['title']}"
    if (child.get('description') or '').strip():
        text += f"\n\n{child['description'].strip()}"
    digest = _notes_digest(child.get('notes'), child_id)
    if digest:
        text += f"\n\n{digest}"

    # What the child still owed the user — read before its findings move.
    inherits = []
    owed = ([child_id] if _is_user_reported(child) and not child_closed else []) \
        + _carried_user_reports(cursor, child_id)
    if owed:
        inherits.append(f"closing {parent_id} now needs --user-confirmed: it carries "
                        f"user-reported {', '.join(owed)}, not yet confirmed by the user")
    make_user_facing = bool(child.get('user_facing') and not child_closed
                            and not parent.get('user_facing'))
    if make_user_facing:
        inherits.append(
            f"{parent_id} is now user-facing (from {child_id}): it closes only on the "
            f"user's checklist marks"
            + (f"; {child_id}'s checklist was {child['checklist']}" if child.get('checklist') else ""))
    if inherit_fast:
        inherits.append(
            f"{parent_id} now carries the fast mark (from {child_id}): unchecked since "
            f"{child['fast_base']}, 'done' is denied until it is hardened")
    elif child.get('fast_base') and not child_closed:
        inherits.append(
            f"{parent_id} keeps its own fast mark ({parent['fast_base']}); {child_id}'s "
            f"was {child['fast_base']}")
    raise_priority = (state == 'open' and PRIORITY_ORDER.get(child['priority'], 4)
                      < PRIORITY_ORDER.get(parent['priority'], 4))
    if raise_priority:
        inherits.append(f"{parent_id} priority raised {parent['priority']} -> "
                        f"{child['priority']} (from {child_id})")
    if parent['status'] == 'pending_user_verification' and (state == 'open' or child_open_findings):
        inherits.append(f"{parent_id} is parked at pending_user_verification and now carries "
                        f"open finding(s) — it cannot close until they are resolved; move it "
                        f"back to in_progress if work resumes")

    cursor.execute('''
        INSERT INTO ticket_findings (ticket_id, seq, text, state, merged_ticket, merged_status,
                                     created_at, resolved_at, resolution_note)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (parent_id, seq, text, state, child_id, child['status'], now,
          None if state == 'open' else now,
          None if state == 'open' else f"state taken from {child_id} ({child['status']}) at merge"))
    moved = []
    # 'moved' findings stay behind: they are the child's record of what left it.
    for f in cursor.execute("SELECT id, seq FROM ticket_findings WHERE ticket_id = ? "
                            "AND state != 'moved' ORDER BY seq", (child_id,)).fetchall():
        new_seq = seq + 1 + len(moved)
        cursor.execute("UPDATE ticket_findings SET ticket_id = ?, seq = ?, "
                       "moved_from = COALESCE(moved_from || ' > ', '') || ? WHERE id = ?",
                       (parent_id, new_seq, f"{child_id} F{f['seq']}", f['id']))
        moved.append({"from": f['seq'], "to": new_seq})

    why = f" Reason: {reason.strip()}" if (reason or '').strip() else ""
    carried_over = ("" if not moved else " Findings moved: "
                    + ", ".join(f"F{m['from']} -> F{m['to']}" for m in moved) + ".")
    cursor.execute("UPDATE tickets SET status = 'merged', merged_into = ? WHERE id = ?",
                   (parent_id, child_id))
    _note_sql(cursor, child_id, f"MERGED into {parent_id} as finding F{seq} "
                                f"(was {child['status']}).{why}{carried_over}", now)
    if make_user_facing:
        cursor.execute('UPDATE tickets SET user_facing = 1 WHERE id = ?', (parent_id,))
    if inherit_fast:
        cursor.execute('UPDATE tickets SET fast_base = ? WHERE id = ?',
                       (child['fast_base'], parent_id))
    if raise_priority:
        cursor.execute('UPDATE tickets SET priority = ? WHERE id = ?',
                       (child['priority'], parent_id))
    _note_sql(cursor, parent_id,
              f"MERGED IN {child_id} as finding F{seq} [{state}] — \"{_clip(child['title'], 80)}\"."
              f"{why}{carried_over}" + "".join(f" {line}." for line in inherits), now)

    result = {"success": True, "dry_run": dry_run, "child": child_id, "parent": parent_id,
              "child_was": child['status'], "finding": seq, "finding_state": state,
              "moved_findings": moved, "inherits": inherits,
              "ticket": row_to_dict(cursor.execute('SELECT * FROM tickets WHERE id = ?',
                                                   (parent_id,)).fetchone())}
    if dry_run:
        conn.rollback()
    else:
        conn.commit()
    conn.close()
    return result


def unmerge_ticket(child_id: str, reason: str = None, dry_run: bool = False,
                   target: str = None) -> Dict[str, Any]:
    """Reverse merge_ticket: the child is its own ticket again.

    It gets back the status it had when merged and the findings the merge
    carried over (under their old numbers); its merge finding on the holding
    ticket is marked 'moved' back to it — kept, not deleted, like everything
    else. A fast mark the holder took from this child is cleared again
    ('cleared' in the result; SIMP-D1-208). What else the holder inherited
    at merge time (a raised priority, the user-facing flag) stays and is
    named in the result: both are set-only
    here, and lowering them is a decision, not a reversal. The user
    confirmation the holder carried for this child ends with the merge.
    """
    child_id = (child_id or '').strip().upper()
    conn, cursor, child, _ = _open_ticket(child_id, target)
    if conn is None:
        return child
    # Level-3 code (a branch without this change) can give a merged ticket a
    # status again and leave merged_into behind. That half-undone merge is
    # finished here, keeping the status it was given.
    half_undone = child['status'] != MERGED_STATUS and bool(child.get('merged_into'))
    if child['status'] != MERGED_STATUS and not half_undone:
        conn.close()
        return {"success": False, "error": f"{child_id} is not merged ({child['status']})"}
    finding = row_to_dict(cursor.execute(
        "SELECT * FROM ticket_findings WHERE merged_ticket = ? AND state != 'moved' "
        "ORDER BY id DESC LIMIT 1", (child_id,)).fetchone())
    if not finding:
        conn.close()
        return {"success": False, "error": (
            f"{child_id} is merged into {child.get('merged_into')} but its merge finding is "
            f"missing — inspect the DB by hand")}
    holder_id = finding['ticket_id']
    restored = child['status'] if half_undone else (finding.get('merged_status') or 'open')
    now = utc_now_db()
    why = f" Reason: {reason.strip()}" if (reason or '').strip() else ""

    back = []
    for f in cursor.execute("SELECT id, seq, moved_from FROM ticket_findings "
                            "WHERE ticket_id = ? AND moved_from IS NOT NULL ORDER BY seq",
                            (holder_id,)).fetchall():
        hops = f['moved_from'].split(' > ')
        owner, _, number = hops[-1].rpartition(' F')
        if owner != child_id or not number.isdigit():
            continue
        cursor.execute('UPDATE ticket_findings SET ticket_id = ?, seq = ?, moved_from = ? '
                       'WHERE id = ?', (child_id, int(number), ' > '.join(hops[:-1]) or None,
                                        f['id']))
        back.append({"from": f['seq'], "to": int(number)})
    cursor.execute("UPDATE ticket_findings SET state = 'moved', moved_to = ?, resolved_at = ?, "
                   "resolution_note = ? WHERE id = ?",
                   (child_id, now, f"un-merged (was {finding['state']}): {child_id} is its own "
                                   f"ticket again.{why}", finding['id']))
    cursor.execute('UPDATE tickets SET status = ?, merged_into = NULL WHERE id = ?',
                   (restored, child_id))
    returned = ("" if not back else " Findings returned: "
                + ", ".join(f"F{m['from']} -> F{m['to']}" for m in back) + ".")
    # A fast mark the holder took from this child at the merge goes back with
    # it (SIMP-D1-208; the child keeps its own); a mark of the holder's own stays.
    cleared = []
    prior = row_to_dict(cursor.execute('SELECT fast_base, notes FROM tickets WHERE id = ?',
                                       (holder_id,)).fetchone())
    if (prior.get('fast_base') and prior['fast_base'] == child.get('fast_base')
            and f"now carries the fast mark (from {child_id})" in (prior.get('notes') or '')):
        cursor.execute('UPDATE tickets SET fast_base = NULL WHERE id = ?', (holder_id,))
        cleared.append(f"{holder_id} fast mark cleared (was {prior['fast_base']}, inherited "
                       f"from {child_id} at the merge; {child_id} keeps it)")
    _note_sql(cursor, child_id, f"UN-MERGED from {holder_id} (finding F{finding['seq']}); "
                                f"status back to {restored}.{why}{returned}", now)
    _note_sql(cursor, holder_id, f"UN-MERGED {child_id} (was finding F{finding['seq']}, now "
                                 f"marked moved).{why}{returned}"
                                 + "".join(f" {line}." for line in cleared), now)
    holder = row_to_dict(cursor.execute('SELECT * FROM tickets WHERE id = ?',
                                        (holder_id,)).fetchone())
    # The merge wrote what it changed on the holder into the holder's notes.
    kept = []
    holder_notes = holder.get('notes') or ''
    if f"is now user-facing (from {child_id})" in holder_notes:
        kept.append(f"{holder_id} stays user-facing (set by the merge; the flag is set-only)")
    raised = re.search(rf"priority raised (\w+) -> (\w+) \(from {re.escape(child_id)}\)",
                       holder_notes)
    if raised:
        kept.append(f"{holder_id} keeps priority {holder['priority']} (the merge raised it "
                    f"from {raised.group(1)}) — lower it by hand if that no longer holds")
    result = {"success": True, "dry_run": dry_run, "child": child_id, "holder": holder_id,
              "restored_status": restored, "finding": finding['seq'],
              "returned_findings": back, "kept": kept, "cleared": cleared}
    if dry_run:
        conn.rollback()
    else:
        conn.commit()
    conn.close()
    return result


# ── Groups and epics (SIMP-D2-155) ──────────────────────────────────────────

def group_tickets(by: str, status: Optional[str] = None, show_all: bool = False,
                  target: str = None, all_projects: bool = False,
                  **filters) -> Dict[str, Any]:
    """Tickets grouped by 'subject' or 'epic'.

    Each group carries counts by status over ALL its tickets that match the
    non-status filters (merged excluded) plus its open findings, and the rows
    to show: the status filter's rows (default open; every status with
    show_all). Groups with no row to show are left out. Order: most rows
    first, then key; the ungrouped rows last. filters: ticket_type, project,
    priority, query, subject, epic, size, fast.
    """
    if by not in ('subject', 'epic'):
        return {"success": False, "error": "group by 'subject' or 'epic'"}
    if status and status not in LIST_STATUSES:
        return {"success": False, "error": f"Invalid status. Must be one of: {LIST_STATUSES}"}
    kwargs = dict(filters, show_all=True, limit=0, include_merged=(status == MERGED_STATUS))
    if all_projects:
        result = list_tickets_all(**kwargs)
    else:
        result = list_tickets(target=target, **kwargs)
    if not result.get('success'):
        return result
    wanted = status or (None if show_all else 'open')
    groups: Dict[str, Dict[str, Any]] = {}
    for t in result['tickets']:
        key = t.get(by) or ''
        g = groups.setdefault(key, {"key": key or None, "counts": {}, "total": 0,
                                    "findings_open": 0, "tickets": []})
        if t.get('status') != MERGED_STATUS:
            g['counts'][t['status']] = g['counts'].get(t['status'], 0) + 1
            g['total'] += 1
            g['findings_open'] += t.get('findings_open') or 0
        if (wanted is None and t.get('status') != MERGED_STATUS) or t.get('status') == wanted:
            g['tickets'].append(t)
    ordered = sorted((g for g in groups.values() if g['tickets']),
                     key=lambda g: (g['key'] is None, -len(g['tickets']), g['key'] or ''))
    if by == 'epic':
        for g in ordered:
            got = get_ticket(g['key']) if g['key'] else {}
            epic_row = got.get('ticket') or {}
            g['title'] = epic_row.get('title') or ('' if not g['key'] else '(epic ticket not found)')
            g['status'] = epic_row.get('status')
    shown = sum(len(g['tickets']) for g in ordered)
    return {"success": True, "by": by, "groups": ordered, "shown": shown, "total": shown,
            "findings_summary": result.get('findings_summary'), "merged_hidden": result.get('merged_hidden', 0)}


def epic_summary(target: str = None, all_projects: bool = False) -> Dict[str, Any]:
    """One row per ticket that is someone's epic: counts of the tickets tied
    to it by status (merged excluded) and their open findings. An epic id
    that names no ticket still gets a row — nothing tied is hidden."""
    if all_projects:
        epics = []
        for proj in get_all_projects():
            if (Path(proj["path"]) / "database" / "tickets.db").exists():
                part = epic_summary(target=proj["name"])
                if part.get("success"):
                    epics.extend(part["epics"])
        return {"success": True, "epics": epics}
    try:
        conn = get_connection(target=target)
    except ValueError as e:
        return {"success": False, "error": str(e)}
    counts = ", ".join(f"SUM(t.status = '{s}') AS n_{s}" for s in VALID_STATUSES)
    rows = conn.execute(f'''
        SELECT t.epic AS id, e.status AS status, e.priority AS priority, e.title AS title,
               COUNT(*) AS linked, {counts},
               (SELECT COUNT(*) FROM ticket_findings f JOIN tickets x ON x.id = f.ticket_id
                 WHERE x.epic = t.epic AND x.status != 'merged' AND f.state = 'open')
                   AS findings_open
        FROM tickets t LEFT JOIN tickets e ON e.id = t.epic
        WHERE t.epic IS NOT NULL AND t.epic != '' AND t.status != 'merged'
        GROUP BY t.epic
        ORDER BY e.created_at, e.rowid, t.epic
    ''').fetchall()
    conn.close()
    epics = [{"id": r['id'], "status": r['status'], "priority": r['priority'],
              "title": r['title'] if r['title'] is not None else '(epic ticket not found)',
              "linked": r['linked'], "findings_open": r['findings_open'],
              "counts": {s: r[f'n_{s}'] for s in VALID_STATUSES if r[f'n_{s}']}}
             for r in rows]
    return {"success": True, "epics": epics}
