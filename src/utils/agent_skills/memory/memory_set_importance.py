"""
Tool: Memory Set Importance (SIMP-D2-285)
Purpose: Update an active memory entry's importance (1-10) in place without
         touching content, content_hash, or embeddings.

Usage:
    python src/utils/agent_skills/memory/memory_set_importance.py <ID> <1-10> [--reason "..."] [--json]
    simplex memory set-importance <ID> <1-10> [--reason "..."] [--json]

Exit codes: 0 updated, 1 refused (invalid importance, missing or inactive entry).
"""

import argparse
import json
import sys
from pathlib import Path

try:
    from .memory_db import set_importance
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from memory_db import set_importance


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Update an active memory entry's importance (1-10) in place"
    )
    ap.add_argument(
        "id",
        help="memory entry id: a text id (SIMP-M-D1-012) or an id from before v7 (471, #471)",
    )
    ap.add_argument(
        "importance",
        help="new importance score (integer 1-10)",
    )
    ap.add_argument(
        "--reason",
        default=None,
        help="optional note appended to context as 'importance <old>-><new> <date>: <reason>'",
    )
    ap.add_argument(
        "--json",
        action="store_true",
        help="print the result as JSON (last line)",
    )
    args = ap.parse_args(argv)

    raw_imp = str(args.importance).strip()
    try:
        importance = int(raw_imp)
    except ValueError:
        result = {"success": False, "error": "Importance must be an integer between 1 and 10"}
        print(f"ERROR {result['error']}")
        if args.json:
            print(json.dumps(result, default=str))
        return 1

    result = set_importance(args.id, importance, reason=args.reason)
    if result.get("success"):
        clean_reason = (args.reason or "").strip() if isinstance(args.reason, str) else ""
        suffix = f": {clean_reason}" if clean_reason else ""
        print(
            f"OK {result['entry']['id']} importance "
            f"{result['old_importance']} -> {result['importance']}{suffix}"
        )
    else:
        print(f"ERROR {result.get('error')}")
    if args.json:
        print(json.dumps(result, default=str))
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    sys.exit(main())
