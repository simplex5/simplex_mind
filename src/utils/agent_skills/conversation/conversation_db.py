"""
Tool: Conversation History Database
Purpose: SQLite CRUD for verbatim conversation history ingested from Claude Code JSONL transcripts

Schema:
    - sessions: per-session metadata (slug, branch, timestamps, message count)
    - messages: verbatim user/assistant text (UUID-deduped)
    - messages_fts: FTS5 virtual table for full-text search
    - ingest_state: per-file ingestion tracking (size + mtime for skip logic)

Usage:
    Imported by conversation_ingest.py and conversation_read.py.
    Not intended for direct CLI use.

Dependencies:
    - sqlite3 (stdlib)
"""

import sqlite3
from pathlib import Path
from typing import Optional, List, Dict, Any

try:
    from .._common import DATABASE_DIR, row_to_dict, utc_now_iso_z, run_migrations
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import DATABASE_DIR, row_to_dict, utc_now_iso_z, run_migrations

# Database path
DB_PATH = DATABASE_DIR / "conversation_history.db"


def get_connection():
    """Get database connection, applying versioned migrations if needed."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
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


MIGRATIONS = [
    (1, _migration_1_base_schema),
    (2, _migration_2_byte_offset),
    (3, _migration_3_message_kind),
]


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
    cache_read_tokens: int = 0
) -> bool:
    """Insert a token-usage row, ignoring duplicates. Returns True if inserted."""
    try:
        cursor = conn.execute('''
            INSERT OR IGNORE INTO message_usage
            (uuid, session_id, timestamp, model, input_tokens, output_tokens,
             cache_creation_tokens, cache_read_tokens)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (uuid, session_id, timestamp, model, input_tokens, output_tokens,
              cache_creation_tokens, cache_read_tokens))
        return cursor.rowcount > 0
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

def get_ingest_state(conn, file_name: str) -> Optional[Dict]:
    """Get ingestion state for a file."""
    cursor = conn.execute('SELECT * FROM ingest_state WHERE file_name = ?', (file_name,))
    return row_to_dict(cursor.fetchone())


def set_ingest_state(conn, file_name: str, file_size: int, file_mtime: float,
                     lines_processed: int, byte_offset: int = 0):
    """Update ingestion state for a file."""
    now = utc_now_iso_z()
    conn.execute('''
        INSERT INTO ingest_state (file_name, file_size, file_mtime, lines_processed,
                                  byte_offset, last_ingested_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(file_name) DO UPDATE SET
            file_size = excluded.file_size,
            file_mtime = excluded.file_mtime,
            lines_processed = excluded.lines_processed,
            byte_offset = excluded.byte_offset,
            last_ingested_at = excluded.last_ingested_at
    ''', (file_name, file_size, file_mtime, lines_processed, byte_offset, now))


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

    cursor = conn.execute('SELECT COUNT(*) as c FROM ingest_state')
    stats['files_ingested'] = cursor.fetchone()['c']

    # Token usage (SIMP-040) — zeros when the table is empty
    cursor = conn.execute('''
        SELECT COUNT(*) as responses,
               COALESCE(SUM(input_tokens), 0) as input_tokens,
               COALESCE(SUM(output_tokens), 0) as output_tokens,
               COALESCE(SUM(cache_creation_tokens), 0) as cache_creation_tokens,
               COALESCE(SUM(cache_read_tokens), 0) as cache_read_tokens,
               MIN(timestamp) as earliest,
               MAX(timestamp) as latest
        FROM message_usage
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

    cursor = conn.execute('''
        SELECT strftime('%Y-%m', timestamp) as month,
               COUNT(*) as responses,
               SUM(output_tokens) as output_tokens,
               SUM(input_tokens + output_tokens + cache_creation_tokens + cache_read_tokens) as total_tokens
        FROM message_usage
        GROUP BY month
        ORDER BY month
    ''')
    stats['token_usage_by_month'] = [row_to_dict(r) for r in cursor.fetchall()]

    # DB file size
    if DB_PATH.exists():
        stats['db_size_mb'] = round(DB_PATH.stat().st_size / (1024 * 1024), 2)

    return stats
