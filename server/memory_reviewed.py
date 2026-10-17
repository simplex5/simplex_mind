"""The memories the user has checked in Needs review: data/memory-reviewed.json (ruling R-D39, memory #406).

    load(data_dir)                 the reviewed ids, a set (empty when the file does not exist yet)
    mark(data_dir, entry_id)       add the id; True when it was not there yet
    unmark(data_dir, entry_id)     drop the id; True when it was there
    needs_review(row, reviewed)    whether a memory row is one Needs review lists
    session_of(row)                the session id the brain recorded for the entry, or None

The brain has no "reviewed" flag, so the dashboard keeps one list: the file is a JSON array of
memory ids, ascending, and nothing else (no copy of any memory). It is written whole, through a
temp file beside it and a rename (reviewed.write_atomic), under one lock, so two clicks never lose
an id. A file that is not such an array raises Unreadable on every read and write: it is never
overwritten, since writing over it would lose the ids it held.

A memory needs review when it is active, its source is not 'user' (Claude, the distiller or a
tool wrote it), and its id is not in the list. The brain records a source session only for an
entry the distiller wrote, in its context: `distilled from session <id> (branch ...)`
(distiller.resolve); any other entry has none.
"""

import json
import re
import threading
from pathlib import Path

from server import reviewed as atomic

REVIEWED_FILE = "memory-reviewed.json"
SESSION_RE = re.compile(r"distilled from session ([0-9A-Za-z][0-9A-Za-z-]*)")
_lock = threading.Lock()


class Unreadable(Exception):
    """data/memory-reviewed.json exists but is not a JSON array of memory ids."""


def _file(data_dir: Path) -> Path:
    return data_dir / REVIEWED_FILE


def _read(data_dir: Path) -> set[int]:
    path = _file(data_dir)
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()
    except (OSError, UnicodeDecodeError) as exc:
        raise Unreadable(f"{path} cannot be read: {exc}") from None
    try:
        ids = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise Unreadable(f"{path} is not JSON ({exc}); fix or remove it") from None
    if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise Unreadable(f"{path} is not a list of memory ids; fix or remove it")
    return set(ids)


def _write(data_dir: Path, ids: set[int]) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    atomic.write_atomic(_file(data_dir), json.dumps(sorted(ids)) + "\n", 0o600)


def load(data_dir: Path) -> set[int]:
    with _lock:
        return _read(data_dir)


def mark(data_dir: Path, entry_id: int) -> bool:
    with _lock:
        ids = _read(data_dir)
        if entry_id in ids:
            return False
        _write(data_dir, ids | {entry_id})
        return True


def unmark(data_dir: Path, entry_id: int) -> bool:
    with _lock:
        ids = _read(data_dir)
        if entry_id not in ids:
            return False
        _write(data_dir, ids - {entry_id})
        return True


def needs_review(row: dict, reviewed: set[int]) -> bool:
    return bool(row.get("is_active")) and row.get("source") != "user" and row.get("id") not in reviewed


def session_of(row: dict) -> str | None:
    found = SESSION_RE.search(row.get("context") or "")
    return found.group(1) if found else None
