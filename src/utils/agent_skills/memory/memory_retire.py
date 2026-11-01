"""
Tool: Memory Retire (SIMP-D2-093 — MemPalace KG invalidate(), adopted)
Purpose: Close a memory.db entry that is no longer true, without a successor.

The entry is soft-deleted (is_active = 0), its validity end is stamped
(expires_at = now — the same column every read path already honours via
scope_predicate()), and the reason is appended to its context as
'retired <date>: <reason>' so the row explains itself in the admin view.
Nothing is deleted; `simplex memory read --id <ID>` still shows it.

Use it for the rules CLAUDE.md says must not harden: "X is broken" after X was
fixed, a preference the user reversed, a fact that stopped being true. When a
replacement exists, prefer `memory_write.py --supersedes <ID>` so the chain
records what replaced what.

Usage:
    python src/utils/agent_skills/memory/memory_retire.py <ID> --reason "fixed by SIMP-D2-093"
    simplex memory retire <ID> --reason "..." [--json]

Exit codes: 0 retired, 1 refused (missing, already inactive, empty reason).
"""

import argparse
import json
import sys
from pathlib import Path

try:
    from .memory_db import retire_entry
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from memory_db import retire_entry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Retire a memory.db entry (close it without a successor)")
    ap.add_argument("id", help="memory entry id: a text id (SIMP-M-D1-012) or an id from before v7 (471, #471)")
    ap.add_argument("--reason", required=True,
                    help="why it no longer holds — stored on the row as 'retired <date>: <reason>'")
    ap.add_argument("--json", action="store_true", help="print the result as JSON (last line)")
    args = ap.parse_args(argv)

    result = retire_entry(args.id, args.reason)
    if result.get("success"):
        print(f"OK retired {result['entry']['id']}: {args.reason.strip()}")
    else:
        print(f"ERROR {result.get('error')}")
    if args.json:
        print(json.dumps(result, default=str))
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    sys.exit(main())
