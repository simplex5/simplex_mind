"""
Tool: Conversation History Database
Purpose: SQLite CRUD for verbatim conversation history ingested from Claude Code JSONL transcripts

Schema:
    - sessions: per-session metadata (slug, branch, timestamps, message count)
      + header/keywords (deterministic, built at ingest — SIMP-D2-043) and
      summary/summary_source (written by the distiller — SIMP-D2-046)
    - messages: verbatim user/assistant text (UUID-deduped)
    - messages_fts: FTS5 virtual table for full-text search
    - message_usage: token usage, one row per transcript record; `counted` marks the
      one row per API response that totals sum, and agent_id/agent_type/ticket mark
      a subagent's rows (SIMP-D1-079)
    - ingest_state: per-file ingestion tracking keyed by (source_dir, file_name)
      with a tail_hash fingerprint guarding incremental resume (SIMP-D2-041)

Usage:
    Imported by conversation_ingest.py and conversation_read.py.
    Not intended for direct CLI use.

Dependencies:
    - sqlite3 (stdlib)
"""

import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Optional, List, Dict, Any

try:
    from .._common import (DATABASE_DIR, row_to_dict, utc_now_iso_z, run_migrations, HARNESS_PROMPT_PREFIXES,
                           connect_db)
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import (DATABASE_DIR, row_to_dict, utc_now_iso_z, run_migrations, HARNESS_PROMPT_PREFIXES,
                         connect_db)

# Database path
DB_PATH = DATABASE_DIR / "conversation_history.db"


def get_connection():
    """Get database connection, applying versioned migrations if needed."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = connect_db(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    run_migrations(conn, MIGRATIONS)
    return conn


def _migration_1_base_schema(conn):
    """v1: base schema. Idempotent — pre-versioning DBs replay this as a no-op."""
    cursor = conn.cursor()

    # Sessions table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            slug TEXT,
            source_file TEXT,
            git_branch TEXT,
            first_message_at TEXT,
            last_message_at TEXT,
            message_count INTEGER DEFAULT 0,
            ingested_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
            updated_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        )
    ''')

    # Messages table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            uuid TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            parent_uuid TEXT,
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            git_branch TEXT,
            sequence_num INTEGER,
            ingested_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
            FOREIGN KEY (session_id) REFERENCES sessions(session_id)
        )
    ''')

    # FTS5 virtual table
    cursor.execute('''
        CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
            content,
            role,
            content='messages',
            content_rowid='rowid'
        )
    ''')

    # Triggers to keep FTS in sync
    cursor.execute('''
        CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
            INSERT INTO messages_fts(rowid, content, role)
            VALUES (new.rowid, new.content, new.role);
        END
    ''')
    cursor.execute('''
        CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
            INSERT INTO messages_fts(messages_fts, rowid, content, role)
            VALUES ('delete', old.rowid, old.content, old.role);
        END
    ''')
    cursor.execute('''
        CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
            INSERT INTO messages_fts(messages_fts, rowid, content, role)
            VALUES ('delete', old.rowid, old.content, old.role);
            INSERT INTO messages_fts(rowid, content, role)
            VALUES (new.rowid, new.content, new.role);
        END
    ''')

    # Token usage per assistant API response (SIMP-040). Separate from messages:
    # tool-call-only responses carry usage but have no extractable text, so they
    # never reach the messages table. Survives Claude Code's ~30-day JSONL cleanup.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS message_usage (
            uuid TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            model TEXT,
            input_tokens INTEGER DEFAULT 0,
            output_tokens INTEGER DEFAULT 0,
            cache_creation_tokens INTEGER DEFAULT 0,
            cache_read_tokens INTEGER DEFAULT 0,
            ingested_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        )
    ''')

    # Ingest state tracking
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ingest_state (
            file_name TEXT PRIMARY KEY,
            file_size INTEGER,
            file_mtime REAL,
            lines_processed INTEGER,
            last_ingested_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        )
    ''')

    # Indexes
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_role ON messages(role)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_sequence ON messages(session_id, sequence_num)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_sessions_slug ON sessions(slug)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_sessions_first_msg ON sessions(first_message_at)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_usage_session ON message_usage(session_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_usage_timestamp ON message_usage(timestamp)')

    conn.commit()


def _migration_2_byte_offset(conn):
    """v2: byte_offset column enables incremental ingest (parse only appended bytes)."""
    try:
        conn.execute('ALTER TABLE ingest_state ADD COLUMN byte_offset INTEGER DEFAULT 0')
    except sqlite3.OperationalError:
        pass  # column already exists (pre-versioning DB)
    conn.commit()


def _migration_3_message_kind(conn):
    """v3: messages.kind — 'text' (default, every pre-v3 row), 'tool_use', or
    'tool_result' (SIMP-D2-073). Tool rows keep the transcript's own role
    labels (assistant issues tool_use, user carries tool_result), so the role
    CHECK is untouched and no table rebuild is needed; kind is what readers
    filter on. ADD COLUMN is a single atomic statement."""
    try:
        conn.execute("ALTER TABLE messages ADD COLUMN kind TEXT NOT NULL DEFAULT 'text'")
    except sqlite3.OperationalError:
        pass  # column already exists
    conn.execute('CREATE INDEX IF NOT EXISTS idx_messages_kind ON messages(kind)')
    conn.commit()


def _migration_4_session_header_and_ingest_identity(conn):
    """v4: sessions gain header/keywords (SIMP-D2-043) and summary/summary_source
    (SIMP-D2-046); ingest_state is rebuilt with PRIMARY KEY (source_dir,
    file_name) + tail_hash (SIMP-D2-041 — basename-only keys collide across
    transcript dirs and an offset-only resume cannot detect a rewritten file).
    Legacy rows keep source_dir='' and are adopted by the first matching
    (dir, name) lookup. Idempotent: guarded ALTERs, remnant-aware rebuild."""
    for col in ("header", "keywords", "summary", "summary_source"):
        try:
            conn.execute(f"ALTER TABLE sessions ADD COLUMN {col} TEXT")
        except sqlite3.OperationalError:
            pass  # column already exists

    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('ingest_state', 'ingest_state_v4')")}
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ingest_state)")} if 'ingest_state' in tables else set()
    if 'ingest_state' in tables and 'source_dir' in cols:
        conn.commit()
        return  # already rebuilt
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    conn.execute('''
        CREATE TABLE IF NOT EXISTS ingest_state_v4 (
            source_dir TEXT NOT NULL DEFAULT '',
            file_name TEXT NOT NULL,
            file_size INTEGER,
            file_mtime REAL,
            lines_processed INTEGER,
            byte_offset INTEGER DEFAULT 0,
            tail_hash TEXT,
            last_ingested_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
            PRIMARY KEY (source_dir, file_name)
        )
    ''')
    if 'ingest_state' in tables:  # legacy table present: copy then drop
        conn.execute('''
            INSERT OR IGNORE INTO ingest_state_v4
                (source_dir, file_name, file_size, file_mtime, lines_processed, byte_offset, last_ingested_at)
            SELECT '', file_name, file_size, file_mtime, lines_processed,
                   COALESCE(byte_offset, 0), last_ingested_at
            FROM ingest_state
        ''')
        conn.execute("DROP TABLE ingest_state")
    conn.execute("ALTER TABLE ingest_state_v4 RENAME TO ingest_state")
    conn.commit()


USAGE_COLUMNS = ("input_tokens", "output_tokens", "cache_creation_tokens", "cache_read_tokens")
USAGE_TOTAL_SQL = " + ".join(USAGE_COLUMNS)


def flag_legacy_usage_duplicates(conn) -> int:
    """Rows stored before message_id was captured: within one session, rows with
    the same model and the same four token counts are one API response written as
    several transcript records, so one stays counted and the rest are flagged
    `counted = 0`. Nothing is deleted. Measured 2026-10-13 over every main
    transcript on disk: the rule gives the one-per-message.id total exactly
    (682.2M of 1,323.1M stored). Re-runnable; returns the number of rows flagged."""
    conn.execute("UPDATE message_usage SET counted = 1 WHERE message_id IS NULL")
    cursor = conn.execute(f'''
        UPDATE message_usage SET counted = 0
        WHERE message_id IS NULL AND rowid NOT IN (
            SELECT MIN(rowid) FROM message_usage WHERE message_id IS NULL
            GROUP BY session_id, COALESCE(model, ''), {", ".join(USAGE_COLUMNS)})
    ''')
    return cursor.rowcount


def _migration_5_usage_identity(conn):
    """v5 (SIMP-D1-079): message_usage gains message_id (the API response a record
    belongs to), agent_id / agent_type / ticket (a subagent's rows) and counted
    (1 on the one row per response that totals sum). The table held one row per
    transcript record, which counted most main-session responses about twice."""
    for col, decl in (("message_id", "TEXT"), ("agent_id", "TEXT"), ("agent_type", "TEXT"),
                      ("ticket", "TEXT"), ("counted", "INTEGER NOT NULL DEFAULT 1")):
        try:
            conn.execute(f"ALTER TABLE message_usage ADD COLUMN {col} {decl}")
        except sqlite3.OperationalError:
            pass  # column already exists
    conn.execute('CREATE INDEX IF NOT EXISTS idx_usage_message ON message_usage(session_id, message_id)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_usage_ticket ON message_usage(ticket)')
    flag_legacy_usage_duplicates(conn)
    conn.commit()


USAGE_IDENTITY_VERSION = 5   # the schema version from which message_usage.counted can be summed

MIGRATIONS = [
    (1, _migration_1_base_schema),
    (2, _migration_2_byte_offset),
    (3, _migration_3_message_kind),
    (4, _migration_4_session_header_and_ingest_identity),
    (USAGE_IDENTITY_VERSION, _migration_5_usage_identity),
]


# ---------------------------------------------------------------- SIMP-D2-043
# Session header + keywords: deterministic, free, rebuilt at every ingest of
# the session so incremental chunks accumulate. The keyword tokenizer is the
# memory-recall one (same stopword list) so a future session-recall hook
# scores prompts the same way memory entries are scored.

TICKET_RE = re.compile(r'\b[A-Z]{2,}-[A-Z0-9]+-[0-9]+\b')
# User-role rows the harness writes into the transcript that are not the
# user's own words (SIMP-D2-084). They stay stored; the views skip them.
# Every prefix must fit the 40 characters is_harness_row looks at.
HARNESS_PREFIXES = (
    '<local-command-caveat>', '<local-command-stdout>', '<local-command-stderr>',
    '<command-name>', '<command-message>', '<command-args>',
    '<bash-input>', '<bash-stdout>', '<bash-stderr>',
    '<task-notification>', '<system-reminder>', '[Request interrupted',
    # Stored rows the list missed, counted 2026-10-06 (SIMP-D2-148): security-review
    # template 49, skill body 32, image-size note 20, Stop-hook feedback 8,
    # usage-limit grace/clear notes 2 + 2, stopped-background-agent notice 2.
    'Review this change for security', 'Base directory for this skill',
    '[Image: original ', 'Stop hook feedback:',
    '[Usage limit reached;', '[Earlier usage-limit notes ', 'Background agent "',
) + HARNESS_PROMPT_PREFIXES  # the auto-continuation prompts, shared with the hooks
# Harness/tool vocabulary that dominates keyword lists without saying what
# the session was about.
KEYWORD_NOISE = frozenset((
    'command', 'commands', 'args', 'stdout', 'stderr', 'caveat', 'local',
    'message', 'messages', 'name', 'user', 'tool', 'output', 'input',
))
EDIT_TOOL_RE = re.compile(r'^\[tool_use: (?:Edit|Write|MultiEdit|NotebookEdit|edit_file|write_file)\] '
                          r'(?:file_path|notebook_path): (\S+)')
HEADER_PROMPT_CHARS = 200
HEADER_MAX_TICKETS = 12
HEADER_MAX_FILES = 15
KEYWORDS_MAX = 20


def is_harness_row(content: str) -> bool:
    """True for user-role text the harness injected (slash-command echoes,
    `!` shell captures, task notifications, reminders) — not a user prompt."""
    head = (content or '').lstrip()[:40]
    return any(head.startswith(p) for p in HARNESS_PREFIXES)


def _content_tokens(text: str) -> List[str]:
    """memory_recall.content_tokens when importable; a plain fallback otherwise
    (ingest must never fail because the memory package is unavailable)."""
    try:
        try:
            from ..memory.memory_recall import content_tokens
        except ImportError:
            from memory.memory_recall import content_tokens
        toks = content_tokens(text or '')
    except Exception:
        toks = [t for t in re.sub(r'[^\w\s]', ' ', (text or '').lower()).split() if len(t) > 1]
    return [t for t in toks if len(t) > 2 and not t.isdigit() and t not in KEYWORD_NOISE]


def build_session_header(conn, session_id: str) -> Dict[str, Any]:
    """Compute and store sessions.header + sessions.keywords from the stored
    messages. Returns {'header': str, 'keywords': [..]}."""
    rows = conn.execute(
        "SELECT role, kind, content FROM messages WHERE session_id = ? "
        "ORDER BY sequence_num, timestamp", (session_id,)).fetchall()
    first_prompt = ''
    user_text: List[str] = []
    tickets: List[str] = []
    files: List[str] = []
    for r in rows:
        role, kind, content = r['role'], (r['kind'] if 'kind' in r.keys() else 'text'), r['content'] or ''
        if role == 'user' and kind == 'text' and not is_harness_row(content):
            user_text.append(content)
            if not first_prompt:
                first_prompt = ' '.join(content.split())[:HEADER_PROMPT_CHARS]
        for t in TICKET_RE.findall(content):
            if t not in tickets:
                tickets.append(t)
        if kind == 'tool_use':
            m = EDIT_TOOL_RE.match(content)
            if m:
                base = m.group(1).replace('\\', '/').rstrip('/').rsplit('/', 1)[-1]
                if base and base not in files:
                    files.append(base)
    counter = Counter(_content_tokens(' '.join(user_text)))
    for t in tickets:
        counter[t.lower()] += 3
    for f in files:
        counter[f.rsplit('.', 1)[0].lower()] += 2
    keywords = [t for t, _ in counter.most_common(KEYWORDS_MAX)]
    header = first_prompt or '(no user prompt)'
    if tickets:
        header += ' · tickets: ' + ', '.join(tickets[:HEADER_MAX_TICKETS])
    if files:
        header += ' · edited: ' + ', '.join(files[:HEADER_MAX_FILES])
    conn.execute("UPDATE sessions SET header = ?, keywords = ? WHERE session_id = ?",
                 (header, json.dumps(keywords), session_id))
    return {'header': header, 'keywords': keywords}


def set_session_summary(conn, session_id: str, summary: str, source: str = 'distiller') -> None:
    conn.execute("UPDATE sessions SET summary = ?, summary_source = ? WHERE session_id = ?",
                 (summary, source, session_id))


def session_keywords(row) -> List[str]:
    raw = row['keywords'] if 'keywords' in row.keys() else None
    if not raw:
        return []
    try:
        return list(json.loads(raw))
    except (json.JSONDecodeError, TypeError):
        return []


def rank_sessions_by_keywords(conn, query: str, limit: int = 50) -> List[Dict]:
    """Sessions ordered by keyword coverage of the query (share of the query's
    content tokens present in sessions.keywords), ties by recency. Sessions
    with zero overlap are excluded."""
    q = set(_content_tokens(query))
    if not q:
        return []
    scored = []
    for row in conn.execute("SELECT * FROM sessions WHERE keywords IS NOT NULL"):
        kws = set(session_keywords(row))
        hits = q & kws
        if not hits:
            continue
        d = row_to_dict(row)
        d['match'] = round(len(hits) / len(q), 2)
        d['matched'] = sorted(hits)
        scored.append(d)
    scored.sort(key=lambda d: (d['match'], d.get('first_message_at') or ''), reverse=True)
    return scored[:limit]


def find_message(conn, uuid_prefix: str, session_id: Optional[str] = None) -> Optional[Dict]:
    """Resolve a uuid prefix to one message; None if no or ambiguous match."""
    where = "uuid LIKE ?"
    params: list = [uuid_prefix + '%']
    if session_id:
        where += " AND session_id = ?"
        params.append(session_id)
    rows = conn.execute(f"SELECT * FROM messages WHERE {where} LIMIT 2", params).fetchall()
    return row_to_dict(rows[0]) if len(rows) == 1 else None


def get_message_window(conn, session_id: str, seq: int, before: int, after: int) -> List[Dict]:
    cursor = conn.execute('''
        SELECT * FROM messages
        WHERE session_id = ? AND sequence_num BETWEEN ? AND ?
        ORDER BY sequence_num, timestamp
    ''', (session_id, seq - before, seq + after))
    return [row_to_dict(r) for r in cursor.fetchall()]


def upsert_session(
    conn,
    session_id: str,
    slug: Optional[str] = None,
    source_file: Optional[str] = None,
    git_branch: Optional[str] = None,
    first_message_at: Optional[str] = None,
    last_message_at: Optional[str] = None,
    message_count: int = 0
):
    """Insert or update session metadata."""
    now = utc_now_iso_z()
    conn.execute('''
        INSERT INTO sessions (session_id, slug, source_file, git_branch,
                              first_message_at, last_message_at, message_count,
                              ingested_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(session_id) DO UPDATE SET
            slug = COALESCE(excluded.slug, sessions.slug),
            source_file = COALESCE(excluded.source_file, sessions.source_file),
            git_branch = COALESCE(excluded.git_branch, sessions.git_branch),
            first_message_at = MIN(COALESCE(excluded.first_message_at, sessions.first_message_at),
                                   COALESCE(sessions.first_message_at, excluded.first_message_at)),
            last_message_at = MAX(COALESCE(excluded.last_message_at, sessions.last_message_at),
                                  COALESCE(sessions.last_message_at, excluded.last_message_at)),
            message_count = excluded.message_count,
            updated_at = excluded.updated_at
    ''', (session_id, slug, source_file, git_branch,
          first_message_at, last_message_at, message_count, now, now))


def insert_message(
    conn,
    uuid: str,
    session_id: str,
    role: str,
    content: str,
    timestamp: str,
    parent_uuid: Optional[str] = None,
    git_branch: Optional[str] = None,
    sequence_num: Optional[int] = None,
    kind: str = 'text'
) -> bool:
    """Insert a message, ignoring duplicates. Returns True if inserted."""
    try:
        cursor = conn.execute('''
            INSERT OR IGNORE INTO messages
            (uuid, session_id, parent_uuid, role, content, timestamp, git_branch, sequence_num, kind)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (uuid, session_id, parent_uuid, role, content, timestamp, git_branch, sequence_num, kind))
        # rowcount is per-statement; conn.total_changes is cumulative and
        # would report True for every ignored duplicate after the first insert
        return cursor.rowcount > 0
    except sqlite3.IntegrityError:
        return False


def insert_usage(
    conn,
    uuid: str,
    session_id: str,
    timestamp: str,
    model: Optional[str] = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_creation_tokens: int = 0,
    cache_read_tokens: int = 0,
    message_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    agent_type: Optional[str] = None,
    ticket: Optional[str] = None
) -> bool:
    """Insert a token-usage row, ignoring duplicates. Returns True if inserted.

    One row per transcript record, one COUNTED row per API response: a response
    is written as several records with the same message.id, and the last one
    carries the full figure, so the row given last for a (session, message_id)
    is the counted one. A row already stored without its message_id (ingested
    before v5) gains it here, which is how a --force re-ingest makes the legacy
    rows of a transcript still on disk exact. A new row also takes the count
    from a row of the same response stored before v5 (same session, model and
    figures, no message_id), so a response the migration fell in the middle of
    is not counted twice."""
    try:
        cursor = conn.execute('''
            INSERT OR IGNORE INTO message_usage
            (uuid, session_id, timestamp, model, input_tokens, output_tokens,
             cache_creation_tokens, cache_read_tokens, message_id, agent_id, agent_type, ticket)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (uuid, session_id, timestamp, model, input_tokens, output_tokens,
              cache_creation_tokens, cache_read_tokens, message_id, agent_id, agent_type, ticket))
        inserted = cursor.rowcount > 0
        if not inserted:
            conn.execute('''
                UPDATE message_usage SET message_id = COALESCE(message_id, ?),
                       agent_id = COALESCE(agent_id, ?), agent_type = COALESCE(agent_type, ?),
                       ticket = COALESCE(ticket, ?)
                WHERE uuid = ?
            ''', (message_id, agent_id, agent_type, ticket, uuid))
        if message_id:
            conn.execute("UPDATE message_usage SET counted = (uuid = ?) "
                         "WHERE session_id = ? AND message_id = ?", (uuid, session_id, message_id))
            if inserted:
                conn.execute('''
                    UPDATE message_usage SET counted = 0
                    WHERE session_id = ? AND message_id IS NULL AND counted = 1
                      AND COALESCE(model, '') = ? AND input_tokens = ? AND output_tokens = ?
                      AND cache_creation_tokens = ? AND cache_read_tokens = ?
                ''', (session_id, model or '', input_tokens, output_tokens,
                      cache_creation_tokens, cache_read_tokens))
        return inserted
    except sqlite3.IntegrityError:
        return False


def get_session(conn, session_id: str) -> Optional[Dict]:
    """Get a single session by ID."""
    cursor = conn.execute('SELECT * FROM sessions WHERE session_id = ?', (session_id,))
    return row_to_dict(cursor.fetchone())


def list_sessions(
    conn,
    limit: int = 50,
    offset: int = 0,
    search: Optional[str] = None
) -> List[Dict]:
    """List sessions, optionally filtering by slug search."""
    if search:
        cursor = conn.execute('''
            SELECT * FROM sessions
            WHERE slug LIKE ? OR session_id LIKE ?
            ORDER BY first_message_at DESC
            LIMIT ? OFFSET ?
        ''', (f'%{search}%', f'%{search}%', limit, offset))
    else:
        cursor = conn.execute('''
            SELECT * FROM sessions
            ORDER BY first_message_at DESC
            LIMIT ? OFFSET ?
        ''', (limit, offset))
    return [row_to_dict(row) for row in cursor.fetchall()]


def get_session_messages(
    conn,
    session_id: str,
    role: Optional[str] = None
) -> List[Dict]:
    """Fetch messages for a session, ordered by sequence_num."""
    if role:
        cursor = conn.execute('''
            SELECT * FROM messages
            WHERE session_id = ? AND role = ?
            ORDER BY sequence_num, timestamp
        ''', (session_id, role))
    else:
        cursor = conn.execute('''
            SELECT * FROM messages
            WHERE session_id = ?
            ORDER BY sequence_num, timestamp
        ''', (session_id,))
    return [row_to_dict(row) for row in cursor.fetchall()]


def search_messages(
    conn,
    query: str,
    session_id: Optional[str] = None,
    role: Optional[str] = None,
    limit: int = 50,
    kind: Optional[str] = None
) -> List[Dict]:
    """Full-text search across messages using FTS5. `kind` filters to
    'text', 'tool_use' or 'tool_result' rows (SIMP-D2-073); None = all."""
    # Build FTS query — quote terms for safety; double up embedded quotes so a
    # literal '"' in the query can't produce invalid FTS5 syntax
    fts_query = ' '.join('"{}"'.format(w.replace('"', '""')) for w in query.split())

    where = ['messages_fts MATCH ?']
    params: list = [fts_query]
    if session_id:
        where.append('m.session_id = ?')
        params.append(session_id)
    if role:
        where.append('m.role = ?')
        params.append(role)
    if kind:
        where.append('m.kind = ?')
        params.append(kind)
    params.append(limit)
    cursor = conn.execute(f'''
        SELECT m.*, snippet(messages_fts, 0, '>>>', '<<<', '...', 40) as snippet
        FROM messages m
        JOIN messages_fts fts ON m.rowid = fts.rowid
        WHERE {' AND '.join(where)}
        ORDER BY rank
        LIMIT ?
    ''', params)
    return [dict(row) for row in cursor.fetchall()]

def get_ingest_state(conn, file_name: str, source_dir: str = '') -> Optional[Dict]:
    """Ingestion state for (source_dir, file_name). A pre-v4 row (source_dir
    '') matching the basename is adopted once — rewritten under the real dir —
    so established machines resume instead of reparsing (SIMP-D2-041)."""
    row = conn.execute('SELECT * FROM ingest_state WHERE source_dir = ? AND file_name = ?',
                       (source_dir, file_name)).fetchone()
    if row is None and source_dir:
        legacy = conn.execute("SELECT * FROM ingest_state WHERE source_dir = '' AND file_name = ?",
                              (file_name,)).fetchone()
        if legacy is not None:
            conn.execute("UPDATE ingest_state SET source_dir = ? WHERE source_dir = '' AND file_name = ?",
                         (source_dir, file_name))
            row = legacy
    return row_to_dict(row)


def set_ingest_state(conn, file_name: str, file_size: int, file_mtime: float,
                     lines_processed: int, byte_offset: int = 0,
                     source_dir: str = '', tail_hash: Optional[str] = None):
    """Upsert ingestion state for (source_dir, file_name)."""
    now = utc_now_iso_z()
    conn.execute('''
        INSERT INTO ingest_state (source_dir, file_name, file_size, file_mtime, lines_processed,
                                  byte_offset, tail_hash, last_ingested_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_dir, file_name) DO UPDATE SET
            file_size = excluded.file_size,
            file_mtime = excluded.file_mtime,
            lines_processed = excluded.lines_processed,
            byte_offset = excluded.byte_offset,
            tail_hash = excluded.tail_hash,
            last_ingested_at = excluded.last_ingested_at
    ''', (source_dir, file_name, file_size, file_mtime, lines_processed, byte_offset, tail_hash, now))


def get_stats(conn) -> Dict[str, Any]:
    """Get database statistics."""
    stats = {}

    cursor = conn.execute('SELECT COUNT(*) as c FROM sessions')
    stats['total_sessions'] = cursor.fetchone()['c']

    cursor = conn.execute('SELECT COUNT(*) as c FROM messages')
    stats['total_messages'] = cursor.fetchone()['c']

    cursor = conn.execute('SELECT COUNT(*) as c FROM messages WHERE role = "user"')
    stats['user_messages'] = cursor.fetchone()['c']

    cursor = conn.execute('SELECT COUNT(*) as c FROM messages WHERE role = "assistant"')
    stats['assistant_messages'] = cursor.fetchone()['c']

    # Tool rows (SIMP-D2-073) — pre-v3 DBs have no kind column until migrated
    try:
        cursor = conn.execute("SELECT kind, COUNT(*) as c FROM messages GROUP BY kind")
        stats['messages_by_kind'] = {row['kind']: row['c'] for row in cursor.fetchall()}
    except sqlite3.OperationalError:
        stats['messages_by_kind'] = {}

    cursor = conn.execute('SELECT MIN(first_message_at) as earliest, MAX(last_message_at) as latest FROM sessions')
    row = cursor.fetchone()
    stats['earliest_session'] = row['earliest']
    stats['latest_session'] = row['latest']

    # Subagent transcripts (agent-<id>.jsonl, SIMP-D1-079) are counted apart:
    # 'files_ingested' stays the number of session transcripts.
    row = conn.execute("SELECT COUNT(*) AS c, COALESCE(SUM(file_name LIKE 'agent-%'), 0) AS agents "
                       "FROM ingest_state").fetchone()
    stats['files_ingested'] = row['c'] - row['agents']
    stats['subagent_files_ingested'] = row['agents']

    # Token usage (SIMP-040) — zeros when the table is empty. Only counted rows
    # are summed: one per API response (SIMP-D1-079).
    cursor = conn.execute('''
        SELECT COUNT(*) as responses,
               COALESCE(SUM(input_tokens), 0) as input_tokens,
               COALESCE(SUM(output_tokens), 0) as output_tokens,
               COALESCE(SUM(cache_creation_tokens), 0) as cache_creation_tokens,
               COALESCE(SUM(cache_read_tokens), 0) as cache_read_tokens,
               MIN(timestamp) as earliest,
               MAX(timestamp) as latest
        FROM message_usage WHERE counted = 1
    ''')
    row = cursor.fetchone()
    stats['token_usage'] = {
        'responses': row['responses'],
        'input_tokens': row['input_tokens'],
        'output_tokens': row['output_tokens'],
        'cache_creation_tokens': row['cache_creation_tokens'],
        'cache_read_tokens': row['cache_read_tokens'],
        'total_tokens': row['input_tokens'] + row['output_tokens']
                        + row['cache_creation_tokens'] + row['cache_read_tokens'],
        'earliest': row['earliest'],
        'latest': row['latest'],
    }
    row = conn.execute(f'''
        SELECT COUNT(*) as responses, COUNT(DISTINCT agent_id) as agents,
               COALESCE(SUM({USAGE_TOTAL_SQL}), 0) as total_tokens, MIN(timestamp) as earliest
        FROM message_usage WHERE counted = 1 AND agent_id IS NOT NULL
    ''').fetchone()
    stats['token_usage']['subagents'] = row_to_dict(row)
    stats['token_usage']['uncounted_rows'] = conn.execute(
        'SELECT COUNT(*) FROM message_usage WHERE counted = 0').fetchone()[0]

    cursor = conn.execute(f'''
        SELECT strftime('%Y-%m', timestamp) as month,
               COUNT(*) as responses,
               SUM(output_tokens) as output_tokens,
               SUM({USAGE_TOTAL_SQL}) as total_tokens
        FROM message_usage WHERE counted = 1
        GROUP BY month
        ORDER BY month
    ''')
    stats['token_usage_by_month'] = [row_to_dict(r) for r in cursor.fetchall()]

    # DB file size
    if DB_PATH.exists():
        stats['db_size_mb'] = round(DB_PATH.stat().st_size / (1024 * 1024), 2)

    return stats
