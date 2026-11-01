"""
simplex_mind — Project Initializer
Run once after installing: python3 src/utils/agent_skills/init.py (scripts/bootstrap.sh runs it)
Creates project-specific runtime directories — never overwrites existing files.
"""

import argparse
import json
import sys
from pathlib import Path

# Allow importing memory_db from same package
sys_path_entry = str(Path(__file__).parent)
if sys_path_entry not in sys.path:
    sys.path.insert(0, sys_path_entry)

try:
    from ._common import REPO_ROOT as ROOT
except ImportError:
    from _common import REPO_ROOT as ROOT


def write_if_missing(path: Path, content: str):
    if path.exists():
        print(f"  skip   {path.relative_to(ROOT)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"  create {path.relative_to(ROOT)}")


def touch_if_missing(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch()
        print(f"  create {path.relative_to(ROOT)}")
    else:
        print(f"  skip   {path.relative_to(ROOT)}")


def mkdir(path: Path):
    path.mkdir(parents=True, exist_ok=True)


def _write_config(args: argparse.Namespace) -> None:
    """Write provided CLI args to database/config.json, merging with existing."""
    config_path = ROOT / "database" / "config.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)

    existing = {}
    if config_path.exists():
        try:
            existing = json.loads(config_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            print(f"WARNING existing config.json unreadable ({e}) — rewriting it from CLI args", file=sys.stderr)

    if args.prefix:
        existing["ticket_prefix"] = args.prefix
    if args.project_name:
        existing["project_name"] = args.project_name
    if args.project_description:
        existing["project_description"] = args.project_description
    if args.tech_stack:
        existing["tech_stack"] = args.tech_stack
    if args.mark_onboarded:
        existing["onboarding_complete"] = True

    # Only write if we have values to set
    if any(getattr(args, k) for k in
           ("prefix", "project_name", "project_description", "tech_stack", "mark_onboarded")):
        config_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
        print("  write  database/config.json")


def main():
    parser = argparse.ArgumentParser(description="simplex_mind — project initializer")
    parser.add_argument("--prefix", help="Ticket ID prefix (e.g. CORN, FLUX, EGG)")
    parser.add_argument("--project-name", help="Project name")
    parser.add_argument("--project-description", help="One-line project description")
    parser.add_argument("--tech-stack", help="Comma-separated tech stack")
    parser.add_argument("--mark-onboarded", action="store_true",
                        help="Set onboarding_complete: true in database/config.json (config is local, "
                             "untracked — established machines re-mark after the untracking migration)")
    args = parser.parse_args()

    print("simplex_mind — initializing project runtime...\n")

    # ── database/memory ───────────────────────────────────────────────────
    write_if_missing(ROOT / "database/memory/MEMORY.md", """\
# Persistent Memory

> This file contains curated long-term facts, preferences, and context that persist across sessions.
> The AI reads this at the start of each session. You can edit this file directly.

## Key Facts

## Learned Behaviors

- Always check src/utils/agent_skills/manifest.md before creating new scripts

## Git Integration

- Tool: src/utils/agent_skills/git_commit.py — subcommands: init, status, commit, diff, merge-master

## Current Configuration

---

*Last updated: (date)*
*This file is the source of truth for persistent facts. Edit directly to update.*
""")

    mkdir(ROOT / "database/memory/logs")

    # ── logs ──────────────────────────────────────────────────────────────
    mkdir(ROOT / "logs")
    touch_if_missing(ROOT / "logs/.gitkeep")

    # ── scratch ───────────────────────────────────────────────────────────
    mkdir(ROOT / ".tmp")

    # ── databases ─────────────────────────────────────────────────────────
    _init_databases()

    # ── config.json ────────────────────────────────────────────────────────
    _write_config(args)

    print("\nRuntime initialized.\n")
    if not args.mark_onboarded:
        print("Next: finish setup with SETUP.md \"Initialize\" (scripts/bootstrap.sh, Git Bash on Windows,")
        print("      which also runs this step). A fresh clone needs no git_commit.py init.")


def _init_databases():
    database_dir = ROOT / "database" / "memory"
    database_dir.mkdir(parents=True, exist_ok=True)

    # Memory: a machine that still has the combined database/memory/memory.db
    # (holding memories: memory_db.layout(), so a stray empty file does not
    # count) keeps it; a new machine starts with one store per scope
    # (SIMP-D1-180) and gets simplex_mind's store, database/memory.db. Every
    # other store is made by its first write.
    from memory import memory_db
    if memory_db.layout() == memory_db.COMBINED:
        print("  skip   database/memory/memory.db")
    else:
        store = memory_db.store_path(memory_db.BRAIN_SCOPE)
        try:
            shown = store.relative_to(ROOT).as_posix()
        except ValueError:
            shown = str(store)
        if store.exists():
            print(f"  skip   {shown}")
        else:
            memory_db.get_connection(memory_db.BRAIN_SCOPE, create=True).close()
            print(f"  create {shown}")

    # Per-project ticket DBs are created via project_resolver routing.
    # For simplex_mind's own brain ticket DB:
    tickets_db = ROOT / "database" / "tickets.db"
    tickets_db.parent.mkdir(parents=True, exist_ok=True)
    if not tickets_db.exists():
        from tickets.ticket_db import get_connection as get_ticket_conn
        conn = get_ticket_conn(db_path=tickets_db)
        conn.close()
        print("  create database/tickets.db")
    else:
        print("  skip   database/tickets.db")

    conv_db = ROOT / "database" / "conversation_history.db"
    if not conv_db.exists():
        from conversation.conversation_db import get_connection as get_conv_conn
        conn = get_conv_conn()
        conn.close()
        print("  create database/conversation_history.db")
    else:
        print("  skip   database/conversation_history.db")


if __name__ == "__main__":
    main()
