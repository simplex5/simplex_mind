"""
Tool: Shared constants and helpers for all agent-skill tools
Purpose: Single source of truth for repo paths, sqlite row conversion, ticket
         priority ordering, the standard CLI epilogue, and optional dotenv
         loading — previously duplicated across ~15 scripts (SIMP-L1-033).
         Also the Claude Code compatibility facts (verified version, harness
         prompt wordings, project-folder naming rule — SIMP-D2-148).

Import pattern from a subpackage (memory/, tickets/, ...):
    try:
        from .._common import REPO_ROOT, row_to_dict
    except ImportError:
        import sys; from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from _common import REPO_ROOT, row_to_dict

From a same-directory tool (project_resolver, git_commit, init):
    try:
        from ._common import REPO_ROOT
    except ImportError:
        from _common import REPO_ROOT
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

# _common.py lives at src/utils/agent_skills/ — three parents up is the repo root.
REPO_ROOT = Path(__file__).resolve().parents[3]
DATABASE_DIR = REPO_ROOT / "database"
MEMORY_DIR = DATABASE_DIR / "memory"

# Ticket priority ordering — keep the map and the SQL CASE in lockstep.
PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
PRIORITY_SQL_CASE = (
    "CASE priority "
    + " ".join(f"WHEN '{name}' THEN {rank}" for name, rank in PRIORITY_ORDER.items())
    + " END"
)


# ── Timestamp convention (SIMP-L1-034) ──────────────────────────────────────
# All stored timestamps are UTC. Two formats exist, one per database family,
# and they must not be mixed WITHIN a database (string comparisons rely on it):
#   - tickets.db / memory.db columns default to SQLite CURRENT_TIMESTAMP
#     ('YYYY-MM-DD HH:MM:SS') → write with utc_now_db()
#   - conversation_history.db stores ISO-8601 Z ('YYYY-MM-DDTHH:MM:SSZ')
#     → write with utc_now_iso_z()
DB_TS_FMT = "%Y-%m-%d %H:%M:%S"
ISO_Z_FMT = "%Y-%m-%dT%H:%M:%SZ"


def utc_now_db() -> str:
    """UTC now in SQLite CURRENT_TIMESTAMP format (tickets.db, memory.db)."""
    return datetime.now(timezone.utc).strftime(DB_TS_FMT)


def utc_now_iso_z() -> str:
    """UTC now in ISO-8601 Z format (conversation_history.db, index metadata)."""
    return datetime.now(timezone.utc).strftime(ISO_Z_FMT)


# ── Claude Code compatibility (SIMP-D2-148) ─────────────────────────────────
# Facts read out of the Claude Code binary, not promised by its docs: the
# harness-sent prompt wordings, compaction summary prefix, project-folder
# naming cap, and hook output text limit below, plus the transcript record
# shapes the ingester parses. (The CLAUDE_CODE_VERIFIED_VERSION stamp and
# doctor's `claude code` version-drift warning were removed in SIMP-D1-320.)

# Fixed texts the harness submits as a prompt on its own (SIMP-D2-133). The two
# prefixes cover the three auto-continuation wordings (2.1.291, unchanged in 2.1.293): "Your claude.ai
# usage limit has reset. Continue the task…", "Your claude.ai usage is available
# again before the usage-limit reset. Continue the task…" and "You can continue
# now. Continue the task you were working on when the usage limit was reached…".
# One list for the hooks (hook_state.is_harness_prompt) and the stored-row views
# (conversation_db.is_harness_row).
HARNESS_PROMPT_PREFIXES = (
    "Your claude.ai usage ",
    "You can continue now.",
)
# The summary the harness writes as a user-role row after a compaction: not the
# user's words (recall_eval.HARNESS_TEXT_PREFIXES).
COMPACTION_SUMMARY_PREFIX = "This session is being continued"

CLAUDE_FOLDER_MAX_CHARS = 200

# Claude Code caps every hook string at 10,000 characters: a longer one is
# saved to a file and Claude gets its path and a 2,000-character preview, with
# no request to read it (SIMP-D2-176; the animal-town digest was ~56,000).
# Shared by the session digest and the project hook relay (SIMP-D2-177).
HOOK_TEXT_LIMIT = 10_000
HOOK_TEXT_BUDGET = 9_500
# Antigravity CLI root SessionStart per-step injectSteps cap (SIMP-D1-348 /
# SIMP-D1-343): live probes measured ~48.9 KB UTF-8 per systemMessage step;
# 46,080 UTF-8 bytes matches read_file and doctor.check_ref_file_size with
# headroom so static AGENTS.md.ref can be injected intact as Step 1.
AGY_REF_INLINE_MAX_BYTES = 46_080


def hook_text_len(text: str) -> int:
    """Length as Claude Code measures it: JavaScript string length, in UTF-16
    code units (a character outside the BMP, e.g. an emoji, counts 2)."""
    return len(text.encode("utf-16-le")) // 2


def utf8_byte_len(text: str) -> int:
    """Length in UTF-8 bytes (how Antigravity CLI caps injectSteps messages)."""
    return len(text.encode("utf-8"))


def claude_project_folder(path) -> Optional[str]:
    """Folder name Claude Code uses under ~/.claude/projects/ for a launch
    directory: `cwd.replace(/[^a-zA-Z0-9]/g, "-")` (2.1.291-2.1.293), so
    H:\\projects\\simplex_mind -> H--projects-simplex-mind. Takes the path as
    given — no resolving, the binary munges the string it has. None past
    CLAUDE_FOLDER_MAX_CHARS: the binary then appends a hash this code cannot
    reproduce, so callers fall back (discovery, or skipping their check)."""
    # JS replaces per UTF-16 unit, so a character outside the BMP is two dashes.
    name = "".join(c if c.isascii() and c.isalnum() else "-" * (2 if ord(c) > 0xFFFF else 1)
                   for c in str(path))
    return name if len(name) <= CLAUDE_FOLDER_MAX_CHARS else None


def row_to_dict(row) -> Optional[Dict]:
    """Convert sqlite3.Row (or None) to a plain dict."""
    if row is None:
        return None
    return dict(row)


def cli_finish(result: Dict[str, Any], ok: str = "") -> None:
    """Standard CLI epilogue: ERROR + exit(1) on failure; OK line + JSON on success."""
    if not result.get("success"):
        print(f"ERROR {result.get('error', 'Unknown error')}")
        sys.exit(1)
    print(f"OK {ok or result.get('message', '')}".rstrip())
    print(json.dumps(result, indent=2, default=str))


def run_migrations(conn, migrations) -> int:
    """Ordered schema migrations gated by SQLite's PRAGMA user_version.

    migrations: iterable of (version, callable(conn)) in ascending version
    order. Each callable runs at most once per database file; user_version
    advances after it succeeds, so a crash mid-migration re-runs that step
    next time (write migrations idempotently: IF NOT EXISTS / OR IGNORE /
    guarded ALTERs). Returns the final schema version.

    Pre-versioning databases report user_version 0 and replay migration 1,
    which is the idempotent base schema — a no-op on an existing DB.
    """
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for version, migrate in migrations:
        if version <= current:
            continue
        migrate(conn)
        conn.execute(f"PRAGMA user_version = {int(version)}")
        conn.commit()
        current = version
    return current


def load_dotenv_if_available() -> None:
    """Load .env from the repo root when python-dotenv is installed; no-op otherwise."""
    try:
        from dotenv import load_dotenv
        load_dotenv(REPO_ROOT / ".env")
    except ImportError:
        pass


# ── Databases opened by their real path (SIMP-D2-236) ───────────────────────
# SQLite on Windows names a database's -wal and -shm from the path it is given
# and does not follow a symlink: a write through a link (a worktree's database
# links) keeps its own -wal beside the link, unseen by a process that opens the
# real file, and two writers then corrupt one database. Every brain connect goes
# through connect_db; a file that must not import this module resolves with
# os.path.realpath on the line itself and ends it with `# db-real-path`
# (tests/test_db_real_path.py holds both). os and sqlite3 load inside the calls,
# so importing this module stays as cheap as before.
_DB_URI_MEMORY = ("mode=memory", "vfs=memdb")


def real_db_path(path):
    """The real path of a database file (os.path.realpath: symlinks and
    junctions followed), so SQLite puts its -wal and -shm beside the real
    file. ":memory:", "", a "file:" URI and anything that is not a str or
    os.PathLike pass through unchanged."""
    import os
    if not isinstance(path, (str, os.PathLike)):
        return path
    text = os.fspath(path)
    if not isinstance(text, str) or text in ("", ":memory:") or text[:5].lower() == "file:":
        return text
    return os.path.realpath(text)


def _uri_unquote(text: str):
    """%HH decoded as SQLite decodes a URI path (UTF-8); None when it is not valid UTF-8."""
    if "%" not in text:
        return text
    raw, out, i = text.encode("utf-8"), bytearray(), 0
    while i < len(raw):
        pair = raw[i + 1:i + 3]
        if raw[i] == 0x25 and len(pair) == 2 and all(c in b"0123456789abcdefABCDEF" for c in pair):
            out.append(int(pair, 16))
            i += 3
        else:
            out.append(raw[i])
            i += 1
    try:
        return out.decode("utf-8")
    except UnicodeDecodeError:
        return None


def real_db_uri(uri: str) -> str:
    """A "file:" URI with its path part resolved by real_db_path; the query
    ("?mode=ro", ...) and any "#" part kept exactly. Takes both shapes the
    brain builds: Path.as_uri() ("file:///H:/a%20b") and "file:" + a raw
    path ("file:H:/a b", "file:/home/a"). Rebuilt as "file:" + the real path
    with forward slashes and %, ? and # escaped ("file:H:/a b?mode=ro";
    "file:////server/share/x" for a UNC path). file::memory:, mode=memory,
    an empty path and a host other than localhost pass through unchanged."""
    import os
    rest = uri[5:]
    cut = min((i for i in (rest.find("?"), rest.find("#")) if i != -1), default=len(rest))
    body, tail = rest[:cut], rest[cut:]
    if any(flag in tail for flag in _DB_URI_MEMORY):
        return uri
    if body.startswith("//"):
        end = body.find("/", 2)
        if body[2:end if end != -1 else len(body)].lower() not in ("", "localhost"):
            return uri
        body = body[end:] if end != -1 else ""
    path = _uri_unquote(body)
    if not path or path == ":memory:" or "\x00" in path:
        return uri
    if os.name == "nt" and len(path) > 2 and path[0] == "/" and path[2] == ":" and path[1].isalpha():
        path = path[1:]                     # /H:/x -> H:/x, as SQLite reads it on Windows
    real = real_db_path(path)
    if os.name == "nt":
        real = real.replace("\\", "/")
    for char, code in (("%", "%25"), ("?", "%3f"), ("#", "%23")):
        real = real.replace(char, code)
    return ("file://" if real.startswith("//") else "file:") + real + tail


def connect_db(database, **kwargs):
    """sqlite3.connect on the database's real path (real_db_path, or
    real_db_uri for a "file:" URI with uri=True); every keyword passes through.
    sqlite3.connect is looked up at each call, so a test that patches it on the
    sqlite3 module still reaches every brain connection."""
    import sqlite3
    if kwargs.get("uri") and isinstance(database, str) and database[:5].lower() == "file:":
        database = real_db_uri(database)
    else:
        database = real_db_path(database)
    return sqlite3.connect(database, **kwargs)
