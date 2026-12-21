"""
Tool: Memory Restore (SIMP-D2-103 — the undo for retire)
Purpose: Reverse a retirement: the row becomes active again, its validity end
         is cleared, and 'restored <date>: <reason>' is appended to context.

Refused when the entry is missing, still active, or superseded — a superseded
row has a successor that is the current truth (retire the successor and write
the fact again instead). Nothing is ever deleted by retire, so restore is a
pure flag flip; the sweep's approval conversation is low-stakes because of it.

Usage:
    python src/utils/agent_skills/memory/memory_restore.py <ID> --reason "retired by mistake in the 2026-09-13 sweep"
    simplex memory restore <ID> --reason "..." [--json]

Exit codes: 0 restored, 1 refused (missing, active, superseded, empty reason).
"""

import argparse
import json
import sys
from pathlib import Path

try:
    from .memory_db import restore_entry
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from memory_db import restore_entry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Restore a retired memory.db entry (reverse simplex memory retire)")
    ap.add_argument("id", help="memory entry id: a text id (SIMP-M-D1-012) or an id from before v7 (471, #471)")
    ap.add_argument("--reason", required=True,
                    help="why it holds again — stored on the row as 'restored <date>: <reason>'")
    ap.add_argument("--json", action="store_true", help="print the result as JSON (last line)")
    args = ap.parse_args(argv)

    result = restore_entry(args.id, args.reason)
    if result.get("success"):
        print(f"OK restored {result['entry']['id']}: {args.reason.strip()}")
    else:
        print(f"ERROR {result.get('error')}")
    if args.json:
        print(json.dumps(result, default=str))
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    sys.exit(main())
