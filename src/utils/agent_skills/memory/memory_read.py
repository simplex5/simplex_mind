"""
Tool: Memory Reader
Purpose: Dump persistent memory files (MEMORY.md, systems.md, recent daily logs)

Loading pattern:
- Read MEMORY.md for curated long-term facts/preferences
- Read today's daily log
- Read yesterday's daily log (for continuity)
- Optionally load recent entries from SQLite

Usage:
    python src/utils/agent_skills/memory/memory_read.py                    # Load all memory context
    python src/utils/agent_skills/memory/memory_read.py --memory-only      # Just MEMORY.md
    python src/utils/agent_skills/memory/memory_read.py --logs-only        # Just daily logs
    python src/utils/agent_skills/memory/memory_read.py --days 3           # Include 3 days of logs
    python src/utils/agent_skills/memory/memory_read.py --include-db       # Also include SQLite entries
    python src/utils/agent_skills/memory/memory_read.py --format markdown  # Output as markdown
    python src/utils/agent_skills/memory/memory_read.py --format json      # Output as JSON

Dependencies:
    - pathlib (stdlib)
    - json (stdlib)
    - datetime (stdlib)

Output:
    Combined memory context ready for LLM injection
"""

import logging
import sys
import json
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any

log = logging.getLogger(__name__)

# Paths
try:
    from .._common import REPO_ROOT as _REPO_ROOT
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT
MEMORY_DIR = _REPO_ROOT / "database" / "memory"
MEMORY_FILE = MEMORY_DIR / "MEMORY.md"
SYSTEMS_FILE = MEMORY_DIR / "systems.md"
LOGS_DIR = MEMORY_DIR / "logs"

# Import memory_db functions
try:
    from .memory_db import get_recent, list_entries, get_daily_log, entry_chain, entry_state
except ImportError:
    try:
        from memory_db import get_recent, list_entries, get_daily_log, entry_chain, entry_state
    except ImportError:
        # Fallback stubs if neither import works
        def get_recent(hours=24, entry_type=None):
            return {"success": False, "entries": []}
        def list_entries(**kwargs):
            return {"success": False, "entries": []}
        def get_daily_log(date):
            return {"success": False}
        def entry_chain(entry_id):
            return {"success": False, "error": "memory_db not available"}
        def entry_state(row):
            return 'active' if row.get('is_active') else 'retired'


def _shown_id(e: Dict[str, Any]) -> str:
    """The text id, plus '(was #471)' for a row that had an id before v7 (SIMP-D1-180)."""
    return f"{e['id']} (was #{e['old_id']})" if e.get('old_id') is not None else str(e['id'])


def _entry_line(e: Dict[str, Any]) -> str:
    when = str(e.get('authored_at') or e.get('created_at') or '')[:10]
    state = entry_state(e)          # superseded, retired, expired or active, as search says (F68)
    return (f"{_shown_id(e)} [{e.get('type')}, importance {e.get('importance')}, scope {e.get('scope')}, "
            f"authored {when}, {state}]\n{e.get('content')}")


def describe_entry(entry_id) -> str:
    """One entry with its supersede lineage (SIMP-D2-093): the entries it
    replaced (oldest first) and the ones that replaced it (nearest first),
    plus its context line — where 'retired <date>: <reason>' and
    'supersedes <id>' live. entry_id is a text id or an id from before v7."""
    chain = entry_chain(entry_id)
    if not chain.get('success'):
        return f"ERROR {chain.get('error', 'memory entry not found')}"
    e = chain['entry']
    parts = [_entry_line(e)]
    if e.get('context'):
        parts.append(f"  context: {e['context']}")
    for p in chain.get('predecessors', []):
        parts.append(f"  supersedes {_shown_id(p)} (authored {str(p.get('authored_at') or p.get('created_at') or '')[:10]}): "
                     f"{p.get('content')}")
    for s in chain.get('successors', []):
        parts.append(f"  superseded by {_shown_id(s)} (authored {str(s.get('authored_at') or s.get('created_at') or '')[:10]}): "
                     f"{s.get('content')}")
    return '\n'.join(parts)


def read_memory_file() -> Dict[str, Any]:
    """
    Read the main MEMORY.md file.

    Returns:
        dict with content and metadata
    """
    if not MEMORY_FILE.exists():
        return {
            "success": False,
            "error": f"MEMORY.md not found at {MEMORY_FILE}",
            "content": None
        }

    content = MEMORY_FILE.read_text(encoding='utf-8')

    # Parse sections (simple parsing)
    sections = {}
    current_section = "preamble"
    current_content = []

    for line in content.split('\n'):
        if line.startswith('## '):
            if current_content:
                sections[current_section] = '\n'.join(current_content).strip()
            current_section = line[3:].strip().lower().replace(' ', '_')
            current_content = []
        else:
            current_content.append(line)

    if current_content:
        sections[current_section] = '\n'.join(current_content).strip()

    return {
        "success": True,
        "path": str(MEMORY_FILE),
        "content": content,
        "sections": sections,
        "last_modified": datetime.fromtimestamp(MEMORY_FILE.stat().st_mtime).isoformat()
    }


def read_systems_file() -> Dict[str, Any]:
    """
    Read the systems inventory file (systems.md).

    Returns:
        dict with content and metadata
    """
    if not SYSTEMS_FILE.exists():
        return {
            "success": False,
            "error": f"systems.md not found at {SYSTEMS_FILE}",
            "content": None
        }

    content = SYSTEMS_FILE.read_text(encoding='utf-8')

    return {
        "success": True,
        "path": str(SYSTEMS_FILE),
        "content": content,
        "last_modified": datetime.fromtimestamp(SYSTEMS_FILE.stat().st_mtime).isoformat()
    }


def read_daily_log(date: str) -> Dict[str, Any]:
    """
    Read a daily log file.

    Args:
        date: Date string (YYYY-MM-DD)

    Returns:
        dict with content and metadata
    """
    log_file = LOGS_DIR / f"{date}.md"

    if not log_file.exists():
        # Try SQLite
        db_result = get_daily_log(date)
        if db_result.get('success'):
            return {
                "success": True,
                "date": date,
                "source": "database",
                "content": db_result['log'].get('raw_log', ''),
                "summary": db_result['log'].get('summary', ''),
                "key_events": json.loads(db_result['log'].get('key_events', '[]') or '[]')
            }
        return {
            "success": False,
            "date": date,
            "error": f"No log found for {date}"
        }

    content = log_file.read_text(encoding='utf-8')

    # Extract key events (lines starting with - or *)
    key_events = []
    for line in content.split('\n'):
        line = line.strip()
        if line.startswith('- ') or line.startswith('* '):
            key_events.append(line[2:])

    return {
        "success": True,
        "date": date,
        "source": "file",
        "path": str(log_file),
        "content": content,
        "key_events": key_events,
        "last_modified": datetime.fromtimestamp(log_file.stat().st_mtime).isoformat()
    }


def read_recent_logs(days: int = 2) -> List[Dict[str, Any]]:
    """
    Read the most recent daily logs.

    Args:
        days: Number of days to include (default: 2 for today + yesterday)

    Returns:
        List of log results
    """
    logs = []
    today = datetime.now().date()

    for i in range(days):
        date = (today - timedelta(days=i)).isoformat()
        log = read_daily_log(date)
        logs.append(log)

    return logs


def read_db_entries(
    hours: int = 24,
    entry_type: Optional[str] = None,
    min_importance: int = 5,
    project_scope: str = 'auto'
) -> List[Dict[str, Any]]:
    """
    Read recent entries from SQLite database.

    Args:
        hours: Hours to look back
        entry_type: Optional type filter
        min_importance: Minimum importance level
        project_scope: see memory_db.scope_predicate() (SIMP-D2-037)

    Returns:
        List of entries
    """
    result = get_recent(hours=hours, entry_type=entry_type, project_scope=project_scope)

    if result.get('success'):
        for skipped in result.get('skipped') or []:      # an unreadable store (split layout, SIMP-D1-180)
            print(f"WARN memory store {skipped['store']} unreadable, left out: {skipped['error']}", file=sys.stderr)
        entries = result.get('entries', [])
        return [e for e in entries if (e.get('importance') or 0) >= min_importance]

    log.warning("[memory] DB read failed: %s", result.get('error', 'unknown'))
    return []


def load_all_memory(
    include_memory: bool = True,
    include_logs: bool = True,
    include_db: bool = False,
    include_systems: bool = True,
    log_days: int = 2,
    db_hours: int = 24,
    min_importance: int = 5,
    project_scope: str = 'auto'
) -> Dict[str, Any]:
    """
    Load all memory context for session start.

    Args:
        include_memory: Include MEMORY.md
        include_logs: Include daily logs
        include_db: Include SQLite entries
        include_systems: Include systems.md inventory
        log_days: Number of days of logs
        db_hours: Hours of DB entries
        min_importance: Min importance for DB entries

    Returns:
        Combined memory context
    """
    result = {
        "success": True,
        "loaded_at": datetime.now().isoformat(),
        "memory_file": None,
        "systems_file": None,
        "daily_logs": [],
        "db_entries": [],
        "summary": {}
    }

    # Load MEMORY.md
    if include_memory:
        memory = read_memory_file()
        result["memory_file"] = memory
        if memory.get('success'):
            result["summary"]["memory_sections"] = list(memory.get('sections', {}).keys())

    # Load systems.md
    if include_systems:
        systems = read_systems_file()
        result["systems_file"] = systems
        if systems.get('success'):
            result["summary"]["systems_loaded"] = True

    # Load daily logs
    if include_logs:
        logs = read_recent_logs(days=log_days)
        result["daily_logs"] = logs
        result["summary"]["logs_loaded"] = len([log for log in logs if log.get('success')])
        result["summary"]["log_dates"] = [log.get('date') for log in logs if log.get('success')]

    # Load DB entries
    if include_db:
        entries = read_db_entries(hours=db_hours, min_importance=min_importance,
                                  project_scope=project_scope)
        result["db_entries"] = entries
        result["summary"]["db_entries_loaded"] = len(entries)

    return result


def format_as_markdown(memory_context: Dict[str, Any]) -> str:
    """
    Format memory context as markdown for LLM injection.

    Args:
        memory_context: Result from load_all_memory()

    Returns:
        Markdown string
    """
    parts = []

    # MEMORY.md content
    if memory_context.get('memory_file', {}).get('success'):
        parts.append("# Persistent Memory\n")
        parts.append(memory_context['memory_file']['content'])
        parts.append("\n---\n")

    # Systems inventory
    if memory_context.get('systems_file', {}).get('success'):
        parts.append("# System Inventory\n")
        parts.append(memory_context['systems_file']['content'])
        parts.append("\n---\n")

    # Daily logs
    for log in memory_context.get('daily_logs', []):
        if log.get('success'):
            parts.append(f"## Daily Log: {log['date']}\n")
            if log.get('content'):
                parts.append(log['content'])
            elif log.get('summary'):
                parts.append(f"**Summary:** {log['summary']}")
                if log.get('key_events'):
                    parts.append("\n**Key Events:**")
                    for event in log['key_events']:
                        parts.append(f"- {event}")
            parts.append("\n")

    # DB entries (if included)
    if memory_context.get('db_entries'):
        parts.append("## Recent Memory Entries\n")
        for entry in memory_context['db_entries']:
            parts.append(f"- [{entry.get('type', 'fact')}] {entry.get('content')}")
        parts.append("\n")

    return '\n'.join(parts)


def format_as_json(memory_context: Dict[str, Any]) -> str:
    """Format memory context as JSON."""
    return json.dumps(memory_context, indent=2, default=str)


def main():
    parser = argparse.ArgumentParser(description='Memory Reader - Load persistent memory at session start')
    parser.add_argument('--memory-only', action='store_true', help='Only load MEMORY.md')
    parser.add_argument('--logs-only', action='store_true', help='Only load daily logs')
    parser.add_argument('--include-db', action='store_true', help='Include SQLite entries')
    parser.add_argument('--days', type=int, default=2, help='Days of logs to include')
    parser.add_argument('--db-hours', type=int, default=24, help='Hours of DB entries')
    parser.add_argument('--min-importance', type=int, default=5, help='Min importance for DB entries')
    parser.add_argument('--all-projects', action='store_true',
                       help='Include DB entries from every project scope (default: the active project, else simplex_mind, plus you)')
    parser.add_argument('--format', choices=['markdown', 'json', 'summary'], default='markdown',
                       help='Output format')
    parser.add_argument('--quiet', action='store_true', help='Suppress status messages')
    parser.add_argument('--id', metavar='ID',
                       help='Show one memory entry with its supersede chain (SIMP-D2-093) and exit: '
                            'a text id (SIMP-M-D1-012) or an id from before v7 (471, #471)')

    args = parser.parse_args()

    if args.id is not None:
        text = describe_entry(args.id)
        print(text)
        sys.exit(1 if text.startswith('ERROR') else 0)

    # Determine what to load
    include_memory = not args.logs_only
    include_logs = not args.memory_only

    # Load memory
    context = load_all_memory(
        include_memory=include_memory,
        include_logs=include_logs,
        include_db=args.include_db,
        log_days=args.days,
        db_hours=args.db_hours,
        min_importance=args.min_importance,
        project_scope='*' if args.all_projects else 'auto'
    )

    # Format output
    if args.format == 'markdown':
        output = format_as_markdown(context)
        if not args.quiet:
            summary = context.get('summary', {})
            print(f"# Memory loaded: {summary.get('memory_sections', [])} sections, "
                  f"{summary.get('logs_loaded', 0)} logs", file=sys.stderr)
        print(output)

    elif args.format == 'json':
        print(format_as_json(context))

    elif args.format == 'summary':
        summary = context.get('summary', {})
        print(json.dumps({
            "success": True,
            "loaded_at": context.get('loaded_at'),
            "memory_file_loaded": context.get('memory_file', {}).get('success', False),
            "memory_sections": summary.get('memory_sections', []),
            "systems_loaded": summary.get('systems_loaded', False),
            "logs_loaded": summary.get('logs_loaded', 0),
            "log_dates": summary.get('log_dates', []),
            "db_entries_loaded": summary.get('db_entries_loaded', 0)
        }, indent=2))


if __name__ == "__main__":
    main()
