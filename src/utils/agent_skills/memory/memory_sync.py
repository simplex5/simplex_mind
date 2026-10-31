"""
Tool: Memory Sync — MEMORY.md Auto-Sync Block
Purpose: Maintains an auto-generated block inside database/memory/MEMORY.md
         sourced from memory.db, WITHOUT touching hand-curated content.

MEMORY.md is hand-curated (per CLAUDE.md Memory Protocol). This tool owns
exactly one region of the file, delimited by marker comments:

    <!-- BEGIN AUTO-SYNC (memory_sync.py) — edits inside this block are overwritten -->
    ...generated sections...
    <!-- END AUTO-SYNC -->

On sync: everything outside the markers is preserved verbatim. If the block
exists it is replaced in place; otherwise it is appended to the end of the
file. If MEMORY.md doesn't exist, a minimal file is created.

Usage:
    python src/utils/agent_skills/memory/memory_sync.py            # sync block
    python src/utils/agent_skills/memory/memory_sync.py --dry-run  # preview

Dependencies:
    - sqlite3 (stdlib)
    - pathlib (stdlib)

Output:
    Updated MEMORY.md (or preview to stdout with --dry-run)
"""

import os
import sys
import json
import argparse
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

# Paths
try:
    from .._common import REPO_ROOT as _REPO_ROOT
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT
MEMORY_DIR = _REPO_ROOT / "database" / "memory"
MEMORY_FILE = MEMORY_DIR / "MEMORY.md"

# Auto-sync block markers — everything between them belongs to this tool
BLOCK_BEGIN = "<!-- BEGIN AUTO-SYNC (memory_sync.py) — edits inside this block are overwritten -->"
BLOCK_END = "<!-- END AUTO-SYNC -->"

# Import memory_db functions
try:
    from .memory_db import list_entries
except ImportError:
    try:
        from memory_db import list_entries
    except ImportError:
        def list_entries(**kwargs):
            return {"success": False, "entries": []}


# The commit guard's matchers (SIMP-D1-120, ruling R9): an entry the guard would
# refuse in MEMORY.md is skipped here, so the synced file stays committable.
try:
    from .. import git_commit as _commit_guard
except ImportError:
    try:
        import git_commit as _commit_guard
    except ImportError:
        _commit_guard = None


# Tags that identify automated run metrics (excluded from insight section)
AUTOMATED_INSIGHT_TAGS = {'run', 'metrics'}


def _is_automated_insight(entry: Dict[str, Any]) -> bool:
    """Check if an entry is an automated run metrics insight."""
    tags_raw = entry.get('tags')
    if not tags_raw:
        return False
    try:
        tags = json.loads(tags_raw) if isinstance(tags_raw, str) else tags_raw
    except (json.JSONDecodeError, TypeError):
        return False
    return AUTOMATED_INSIGHT_TAGS.issubset(set(tags))


def _neutralize(text: str) -> str:
    """Generated content must never be able to open or close an HTML comment:
    an entry containing the END AUTO-SYNC marker would truncate the managed
    block on the next merge and leak the rest of it into the curated area
    (SIMP-D2-044). Breaking `<!--` is enough — both markers are comments."""
    return (text or '').replace('<!--', '<!- -')


def _format_decision(entry: Dict[str, Any]) -> str:
    """Format a decision entry."""
    content = _neutralize(entry.get('content', ''))
    created = entry.get('created_at', '')[:10]
    tags_raw = entry.get('tags')
    tags = []
    if tags_raw:
        try:
            tags = json.loads(tags_raw) if isinstance(tags_raw, str) else tags_raw
        except (json.JSONDecodeError, TypeError):
            pass
    tag_str = f" ({', '.join(tags)})" if tags else ""
    return f"- [{created}]{tag_str} {content}"


def _format_entry(entry: Dict[str, Any]) -> str:
    """Format a generic entry."""
    content = _neutralize(entry.get('content', ''))
    importance = entry.get('importance', 5)
    return f"- [imp:{importance}] {content}"


def _guard_patterns() -> list:
    """The commit guard's project and private-name patterns, read from the same
    projects.yaml and database/config.json the guard reads (this repo's root).
    Raises ValueError when the guard cannot be loaded or a file cannot be parsed:
    the guard would refuse the commit, so the sync refuses too."""
    if _commit_guard is None:
        raise ValueError("the commit guard (git_commit.py) cannot be imported")
    projects, names, errors = _commit_guard.load_guard_terms(_REPO_ROOT)
    if errors:
        raise ValueError("; ".join(errors))
    return projects + names


def _build_block() -> tuple:
    """(block, skipped): the auto-sync block from memory.db, and how many entries
    were left out because the commit guard would refuse them. Global entries
    only, whichever project is active: MEMORY.md is tracked in the brain repo,
    which never carries project content (SIMP-D1-120)."""
    patterns = _guard_patterns()
    skipped = 0

    def keep(lines):
        nonlocal skipped
        kept = [line for line in lines if not _commit_guard.text_hits(line, patterns)]
        skipped += len(lines) - len(kept)
        return kept

    parts = []
    parts.append(BLOCK_BEGIN)
    parts.append(f"## Auto-Synced from memory.db — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")

    # Decisions
    result = list_entries(entry_type='decision', min_importance=1, limit=50, project_scope='simplex_mind')
    decisions = result.get('entries', []) if result.get('success') else []
    lines = keep([_format_decision(entry) for entry in decisions])
    parts.append("### Decisions\n")
    if lines:
        parts.extend(lines)
    else:
        parts.append("*No decisions recorded yet.*")
    parts.append("")

    # High-importance facts (skip noisy rolling-average entries)
    result = list_entries(entry_type='fact', min_importance=6, limit=30, project_scope='simplex_mind')
    facts = result.get('entries', []) if result.get('success') else []
    facts = [f for f in facts if 'rolling average' not in f.get('content', '').lower()]
    lines = keep([_format_entry(entry) for entry in facts])
    parts.append("### Key Facts (importance ≥ 6)\n")
    if lines:
        parts.extend(lines)
    else:
        parts.append("*No high-importance facts recorded.*")
    parts.append("")

    # Insights (manual only — exclude automated run metrics)
    result = list_entries(entry_type='insight', min_importance=1, limit=50, project_scope='simplex_mind')
    all_insights = result.get('entries', []) if result.get('success') else []
    manual_insights = [e for e in all_insights if not _is_automated_insight(e)]
    lines = keep([_format_entry(entry) for entry in manual_insights])
    parts.append("### Insights\n")
    if lines:
        parts.extend(lines)
    else:
        parts.append("*No manual insights recorded.*")
    parts.append("")

    # Events (recent, high importance)
    result = list_entries(entry_type='event', min_importance=6, limit=20, project_scope='simplex_mind')
    events = result.get('entries', []) if result.get('success') else []
    lines = keep([f"- [{entry.get('created_at', '')[:10]}] {_neutralize(entry.get('content', ''))}"
                  for entry in events])
    if lines:
        parts.append("### Events\n")
        parts.extend(lines)
        parts.append("")

    parts.append(BLOCK_END)
    return '\n'.join(parts), skipped


def generate_auto_block() -> str:
    """Generate the auto-sync block content from memory.db (see _build_block)."""
    return _build_block()[0]


def merge_block_into_file(existing: str, block: str) -> str:
    """Replace the auto-sync block in existing content, or append it.

    Everything outside the markers is preserved verbatim. Exactly one
    well-ordered BEGIN/END pair is required — anything else means the file
    was damaged (or a marker leaked in) and a merge would guess which text is
    curated; refuse instead (SIMP-D2-044).
    """
    n_begin = existing.count(BLOCK_BEGIN)
    n_end = existing.count(BLOCK_END)
    if (n_begin, n_end) not in ((0, 0), (1, 1)):
        raise ValueError(
            f"MEMORY.md has {n_begin} BEGIN and {n_end} END AUTO-SYNC markers — "
            f"expected exactly one pair; repair the file by hand before syncing")
    begin_idx = existing.find(BLOCK_BEGIN)
    end_idx = existing.find(BLOCK_END)
    if n_begin == 1 and end_idx < begin_idx:
        raise ValueError("MEMORY.md END AUTO-SYNC marker precedes BEGIN — repair by hand")

    if begin_idx != -1 and end_idx != -1 and end_idx > begin_idx:
        before = existing[:begin_idx].rstrip('\n')
        after = existing[end_idx + len(BLOCK_END):].lstrip('\n')
        merged = before + '\n\n' + block
        if after:
            merged += '\n\n' + after
        return merged.rstrip('\n') + '\n'

    # No block yet — append at end
    return existing.rstrip('\n') + '\n\n' + block + '\n'


def _atomic_write(path: Path, content: str) -> None:
    """Temp file in the same directory + os.replace: a crash mid-write can
    never leave a half-written MEMORY.md behind (SIMP-D2-044)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix='.MEMORY.md.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def sync(dry_run: bool = False) -> Dict[str, Any]:
    """
    Sync the auto-generated block into MEMORY.md, preserving curated content.

    Args:
        dry_run: If True, print the merged result without writing.

    Returns:
        dict with success status
    """
    try:
        block, skipped = _build_block()
    except ValueError as e:
        return {"success": False, "error": f"not synced: {e}"}
    # The count only, never the terms: they are what must stay out of the file.
    print(f"skipped {skipped} entries that name a registered project or a private name")

    if MEMORY_FILE.exists():
        existing = MEMORY_FILE.read_text(encoding='utf-8')
        try:
            content = merge_block_into_file(existing, block)
        except ValueError as e:
            return {"success": False, "error": str(e)}
    else:
        content = (
            "# Persistent Memory\n\n"
            "> Curated long-term facts and preferences. Edit freely — only the\n"
            "> AUTO-SYNC block below is machine-managed.\n\n"
            + block + '\n'
        )

    line_count = len(content.split('\n'))

    if dry_run:
        print(content)
        return {
            "success": True,
            "dry_run": True,
            "skipped": skipped,
            "lines": line_count,
            "message": f"Preview: {line_count} lines (not written)"
        }

    _atomic_write(MEMORY_FILE, content)
    return {
        "success": True,
        "path": str(MEMORY_FILE),
        "skipped": skipped,
        "lines": line_count,
        "message": f"MEMORY.md auto-sync block updated ({line_count} lines total; curated content preserved)"
    }


def main():
    parser = argparse.ArgumentParser(
        description='Memory Sync — update the auto-sync block in MEMORY.md from memory.db')
    parser.add_argument('--dry-run', action='store_true', help='Preview output without writing')
    args = parser.parse_args()

    result = sync(dry_run=args.dry_run)

    if result.get('success'):
        if not args.dry_run:
            print(f"OK {result.get('message')}")
    else:
        print(f"ERROR {result.get('error', 'Unknown error')}")
        sys.exit(1)


if __name__ == "__main__":
    main()
