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
# harness-sent prompt wordings and the project-folder naming rule below, plus
# the transcript record shapes the ingester parses. The version they were last
# verified against lives here; `simplex doctor` warns when the installed CLI is
# newer. Bump it ONLY after re-running the compatibility audit (SIMP-D2-148)
# against the new version — never just to silence the warning.
CLAUDE_CODE_VERIFIED_VERSION = "2.1.293"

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
# user's words (subconscious_audit.ARTIFACT_PREFIXES, recall_eval's sample).
COMPACTION_SUMMARY_PREFIX = "This session is being continued"

CLAUDE_FOLDER_MAX_CHARS = 200

# Claude Code caps every hook string at 10,000 characters: a longer one is
# saved to a file and Claude gets its path and a 2,000-character preview, with
# no request to read it (SIMP-D2-176; the animal-town digest was ~56,000).
# Shared by the session digest and the project hook relay (SIMP-D2-177).
HOOK_TEXT_LIMIT = 10_000
HOOK_TEXT_BUDGET = 9_500


def hook_text_len(text: str) -> int:
    """Length as Claude Code measures it: JavaScript string length, in UTF-16
    code units (a character outside the BMP, e.g. an emoji, counts 2)."""
    return len(text.encode("utf-16-le")) // 2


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
