"""
Tool: Backup — copy every brain database to a timestamped local directory
Purpose: `simplex backup` (SIMP-D2-027). Uses SQLite's online backup API, so
         copies are consistent even while the DBs are in use by hooks/cron.

Usage:
    python src/utils/agent_skills/backup_db.py             # -> database/backups/<UTC>/
    python src/utils/agent_skills/backup_db.py --dest D:/somewhere

Covers: memory.db (the combined file) and every memory store of the split
layout that exists (SIMP-D1-180: you.db, simplex_mind-memory.db, a project's
store as <project>-memory.db, each scopes/ store as <scope>.db), the brain
tickets.db, every registered project's tickets.db (skipped with a note when a
project has none yet), and conversation_history.db. The default destination
lives under database/, which is gitignored — backups never reach git. No scheduling; run it
manually or wire it into your own cron/Task Scheduler if wanted.
"""

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys_path_entry = str(Path(__file__).parent)
if sys_path_entry not in sys.path:
    sys.path.insert(0, sys_path_entry)

try:
    from ._common import REPO_ROOT, connect_db
except ImportError:
    from _common import REPO_ROOT, connect_db

try:
    from . import project_resolver
except ImportError:
    import project_resolver


def _sources() -> list:
    """(label, source path) for every DB worth backing up."""
    sources = [
        ("memory.db", REPO_ROOT / "database" / "memory" / "memory.db"),
        *_memory_stores(),
        ("conversation_history.db", REPO_ROOT / "database" / "conversation_history.db"),
        ("tickets/simplex_mind.db", REPO_ROOT / "database" / "tickets.db"),
    ]
    for proj in project_resolver.get_all_projects():
        if proj["name"] == "simplex_mind":
            continue
        sources.append((f"tickets/{proj['name']}.db",
                        Path(proj["path"]) / "database" / "tickets.db"))
    return sources


def _memory_stores() -> list:
    """(label, path) of every memory store of the split layout that exists
    (SIMP-D1-180), at project_resolver.get_memory_db_path's paths: 'you' as
    you.db, a project's store (simplex_mind's too: both files are named
    memory.db) as <project>-memory.db, each file of the scopes folder as
    <scope>.db. A store that does not exist is not listed (nothing to skip)."""
    from memory import memory_db
    out, seen = [], set()      # a store whose folder cannot be entered is listed: its copy then fails, named (F31)
    names = ["you", "simplex_mind"] + [p for p in project_resolver.load_projects() if p not in ("you", "simplex_mind")]
    for name in names:
        try:
            path = Path(project_resolver.get_memory_db_path(name))
        except ValueError:
            continue
        if memory_db._store_exists(path) and path not in seen:
            out.append(("you.db" if name == "you" else f"{name}-memory.db", path))
            seen.add(path)
    scopes = Path(project_resolver.get_memory_scopes_dir())
    if scopes.is_dir():
        for path in sorted(scopes.glob("*.db")):
            if path.is_file() and path not in seen:
                out.append((path.name, path))
                seen.add(path)
    return out


def backup_one(src: Path, dest: Path) -> None:
    """Consistent copy via SQLite's online backup API — safe while src is in use."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    src_conn = connect_db(f"file:{src.as_posix()}?mode=ro", uri=True)
    try:
        dst_conn = connect_db(str(dest))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


class BackupError(RuntimeError):
    """One or more copies failed; raised by backup_all() after it has tried
    every source. `target` is the snapshot directory, `failed` the labels."""

    def __init__(self, target: Path, failed: list):
        super().__init__(f"{len(failed)} backup(s) failed: {', '.join(failed)}")
        self.target = target
        self.failed = failed


def backup_all(dest: Path = None, echo: bool = False) -> Path:
    """Copy every database from _sources() into <dest>/<UTC stamp>/ (dest
    defaults to database/backups/) and return that directory. A missing
    source is skipped; a failed copy raises BackupError once every source has
    been tried. echo=True prints the per-database lines and the summary
    (`simplex backup`'s output)."""
    dest = dest if dest is not None else REPO_ROOT / "database" / "backups"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    target = Path(dest) / stamp
    copied, skipped, failed = [], [], []
    for label, src in _sources():
        try:
            present = src.exists()
        except OSError:
            present = True    # its folder cannot be entered: the copy below fails and is named (F31)
        if not present:
            skipped.append(label)
            if echo:
                print(f"  skip   {label} (no source at {src})")
            continue
        try:
            backup_one(src, target / label)
            copied.append(label)
            if echo:
                print(f"  backup {label} ({src.stat().st_size // 1024} KiB)")
        except sqlite3.Error as e:
            failed.append(label)
            if echo:
                print(f"  FAIL   {label}: {e}", file=sys.stderr)

    if echo:
        print(f"\n{len(copied)} backed up, {len(skipped)} skipped -> {target}")
    if failed:
        raise BackupError(target, failed)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up all simplex_mind databases")
    parser.add_argument("--dest", type=Path, default=REPO_ROOT / "database" / "backups",
                        help="Backup root (default: database/backups/, gitignored)")
    args = parser.parse_args()

    from memory import memory_db
    refused = memory_db.live_store_refusal(args.dest, folder=True)   # never at a memory store's place (SIMP-D1-180)
    if refused:
        print(f"ERROR --dest {args.dest} {refused}; backups go to another folder", file=sys.stderr)
        return 1
    try:
        backup_all(args.dest, echo=True)
    except BackupError as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
