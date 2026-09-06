"""
Tool: Ticket Database Manager
Purpose: SQLite CRUD operations for persistent ticket tracking (JIRA-like)

Schema:
- tickets: id (PREFIX-<MACHINE>-NNN, e.g. SIMP-L1-042; NNN is zero-padded to a
           3-digit minimum and keeps counting past 999), type, status, priority,
           title, description, project, how_discovered, created_at, updated_at,
           resolved_at, notes
- ticket_counter: auto-increment counter for ID generation

The MACHINE segment (top-level `machine:` key in projects.yaml, e.g. L1/D1)
keeps IDs unique across machines — each machine has its own local ticket DBs
and counter, so without it two machines mint colliding IDs.

Per-project databases: each project gets its own tickets.db at
<project_path>/database/tickets.db with its own prefix and counter.
Prefix is resolved from projects.yaml via project_resolver.

Usage (via CLI tools — not called directly):
    from ticket_db import create_ticket, update_ticket, get_ticket, list_tickets, append_note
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
    )
    from .._common import row_to_dict, PRIORITY_ORDER, PRIORITY_SQL_CASE, utc_now_db, run_migrations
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
    )
    from _common import row_to_dict, PRIORITY_ORDER, PRIORITY_SQL_CASE, utc_now_db, run_migrations

VALID_TYPES = ['bug', 'feature', 'task', 'improvement', 'documentation']
VALID_STATUSES = ['open', 'in_progress', 'blocked', 'pending_user_verification', 'done', 'wont_fix']
VALID_PRIORITIES = ['low', 'medium', 'high', 'critical']
VALID_ORIGINS = ['user_report', 'agent_found', 'checklist_review', 'automated']

# Closure guard (SIMP-D2-063): terminal transitions on these tickets require a
# verbatim user confirmation — the user is the only oracle for "the symptom is
# gone". NULL origin on a bug is guarded too (fail-safe: every pre-migration
# user-reported bug has NULL origin, and that population is what the guard
# exists to protect).
TERMINAL_STATUSES = ('done', 'wont_fix')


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
    conn = sqlite3.connect(str(db_path))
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


MIGRATIONS = [
    (1, _migration_1_base_schema),
    (2, _migration_2_origin_split_status),
    (3, _migration_3_user_facing_checklist),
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

    Returns:
        {"success": True, "id": "PREFIX-NNN", "ticket": {...}}
    """
    if ticket_type not in VALID_TYPES:
        return {"success": False, "error": f"Invalid type. Must be one of: {VALID_TYPES}"}
    if priority not in VALID_PRIORITIES:
        return {"success": False, "error": f"Invalid priority. Must be one of: {VALID_PRIORITIES}"}
    if origin is not None and origin not in VALID_ORIGINS:
        return {"success": False, "error": f"Invalid origin. Must be one of: {VALID_ORIGINS}"}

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
                             priority, origin, split_from, user_facing)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (ticket_id, ticket_type, title, description, project, how_discovered, priority,
          origin, split_from, 1 if user_facing else 0))

    conn.commit()

    cursor.execute('SELECT * FROM tickets WHERE id = ?', (ticket_id,))
    ticket = row_to_dict(cursor.fetchone())
    conn.close()

    return {"success": True, "id": ticket_id, "ticket": ticket}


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


def _closure_guard(existing: Dict[str, Any], new_status: str,
                   user_confirmed: str, checklist_recorded: str = None) -> Optional[Dict[str, Any]]:
    """Deny the transitions that only the user may authorise. Returns an
    error dict to deny, else None to allow.

    Rule 1 (SIMP-D2-063): done/wont_fix on a user-reported bug (origin
    'user_report', or NULL-origin bugs fail-safe) needs --user-confirmed.
    Covers wont_fix too: "your component is innocent" must not be a bypass.

    Rule 2 (SIMP-D2-080): a user-facing ticket (user_facing = 1) ships with a
    checkbox checklist the user runs. pending_user_verification is denied
    until a checklist path is recorded on the ticket (or passed in the same
    call); done/wont_fix additionally need --user-confirmed quoting the user's
    marks. Hard deny in the tool, because prose versions of this rule lost to
    momentum (2026-09-05 report review).

    Fail-open: an internal error prints a visible degraded marker and allows
    the write — a broken guard must never block ticket operations.
    """
    try:
        tid = existing.get('id', '?')
        confirmed = bool(user_confirmed and user_confirmed.strip())
        if existing.get('user_facing'):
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
        if not _is_user_reported(existing):
            return None
        if confirmed:
            _log_closure_guard(tid, 'allowed', new_status)
            return None
        _log_closure_guard(tid, 'denied', new_status)
        return {"success": False, "error": (
            f"[closure-guard] {tid} is a user-reported bug — the user is "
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


def update_ticket(ticket_id: str, target: str = None, user_confirmed: str = None,
                  **fields) -> Dict[str, Any]:
    """
    Update any subset of mutable fields on a ticket.

    Mutable fields: status, priority, title, description, project, how_discovered, notes
    Sets updated_at automatically. Sets resolved_at when status becomes done/wont_fix.

    Args:
        target: Project name. If None, inferred from ticket ID prefix.
        user_confirmed: Verbatim user statement confirming a guarded closure
                (SIMP-D2-063). Required for done/wont_fix on user-reported
                bugs; appended to the ticket notes as an audit string.
    """
    mutable = {'status', 'priority', 'title', 'description', 'project', 'how_discovered', 'notes',
               'user_facing', 'checklist'}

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

    denied = _closure_guard(existing, fields.get('status'), user_confirmed,
                            checklist_recorded=fields.get('checklist') or existing.get('checklist'))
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
    conn.commit()

    # Guarded closure that passed: preserve the user's confirmation verbatim
    # as an audit string on the ticket (SIMP-D2-063). user_confirmed leads the
    # condition so a degraded guard (broken TERMINAL_STATUSES) short-circuits
    # past it on unconfirmed updates instead of raising here.
    if (user_confirmed and user_confirmed.strip()
            and new_status in ('done', 'wont_fix')
            and (_is_user_reported(existing) or existing.get('user_facing'))):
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

    return {"success": True, "id": ticket_id, "ticket": ticket}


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
    conn.close()

    if not ticket:
        return {"success": False, "error": f"Ticket {ticket_id} not found"}
    return {"success": True, "ticket": ticket}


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
) -> Dict[str, Any]:
    """
    List tickets with optional filters.

    If show_all is False and status is None, defaults to open tickets only.
    limit <= 0 means unlimited.

    Args:
        query: Case-insensitive substring match on title or description
               (LIKE-escaped, so %/_ in the query match literally).
        target: Project name to list from. If None, uses active project.
    """
    try:
        conn = get_connection(target=target)
    except ValueError as e:
        return {"success": False, "error": str(e)}
    cursor = conn.cursor()

    conditions = []
    params: List[Any] = []

    if not show_all:
        if status:
            if status not in VALID_STATUSES:
                conn.close()
                return {"success": False, "error": f"Invalid status. Must be one of: {VALID_STATUSES}"}
            conditions.append('status = ?')
            params.append(status)
        else:
            conditions.append('status = ?')
            params.append('open')
    elif status:
        if status not in VALID_STATUSES:
            conn.close()
            return {"success": False, "error": f"Invalid status. Must be one of: {VALID_STATUSES}"}
        conditions.append('status = ?')
        params.append(status)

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

    where = ' AND '.join(conditions) if conditions else '1=1'

    # SQLite treats LIMIT 0 as "zero rows" and LIMIT -1 as "no limit", so a
    # non-positive caller limit must be translated before the bind.
    effective_limit = limit if limit > 0 else -1

    cursor.execute(f'''
        SELECT * FROM tickets
        WHERE {where}
        ORDER BY {PRIORITY_SQL_CASE}, created_at ASC
        LIMIT ?
    ''', params + [effective_limit])

    tickets = [row_to_dict(row) for row in cursor.fetchall()]

    cursor.execute(f'SELECT COUNT(*) AS count FROM tickets WHERE {where}', params)
    total = cursor.fetchone()['count']

    conn.close()
    return {"success": True, "tickets": tickets, "total": total, "limit": limit,
            "query": query}


def list_tickets_all(
    status: Optional[str] = None,
    ticket_type: Optional[str] = None,
    project: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = 50,
    show_all: bool = False,
    query: Optional[str] = None,
) -> Dict[str, Any]:
    """
    List tickets across ALL project databases, merged and sorted.
    limit <= 0 means unlimited. query matches like list_tickets.
    """
    all_tickets = []
    total = 0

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
        )
        if result.get("success"):
            all_tickets.extend(result.get("tickets", []))
            total += result.get("total", 0)

    # Sort merged results by priority then date
    all_tickets.sort(key=lambda t: (
        PRIORITY_ORDER.get(t.get('priority', 'low'), 4),
        t.get('created_at', ''),
    ))

    # Apply limit to merged results
    if limit > 0 and len(all_tickets) > limit:
        all_tickets = all_tickets[:limit]

    return {"success": True, "tickets": all_tickets, "total": total, "limit": limit,
            "query": query}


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
