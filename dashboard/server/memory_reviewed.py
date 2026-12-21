"""The memories the user has checked in Needs review: data/memory-reviewed.json (ruling R-D39, memory #406).

    load(data_dir)                 the reviewed ids, a set (empty when the file does not exist yet)
    mark(data_dir, entry_id)       add the id; True when it was not there yet
    unmark(data_dir, *entry_ids)   drop each of the ids; True when one was there
    marked(reviewed, rows, machine) the text ids the list marks, its whole numbers resolved
    needs_review(row, marked)      whether a memory row is one Needs review lists
    session_of(row)                the session id the brain recorded for the entry, or None

The brain has no "reviewed" flag, so the dashboard keeps one list: the file is a JSON array of
memory ids and nothing else (no copy of any memory): the brain's text ids (`ALPH-M-D1-012`, SIMP-D1-180),
and the whole-number ids written before them, which are not rewritten. A whole number marks the
memory whose old_id it is (the id before the text ids): one minted on this computer (its id carries
`-M-<this machine>-`, as migration 7 mints on the migrating machine) when any row with that old_id
is, else every row with it. A store shared through git can hold another computer's row with the
same old number; it is not marked while this computer's own row is there. Whole numbers come first,
ascending, then the text ids in order. It is written whole, through a
temp file beside it and a rename (reviewed.write_atomic), under one lock, so two clicks never lose
an id. A file that is not such an array raises Unreadable on every read and write: it is never
overwritten, since writing over it would lose the ids it held.

A memory needs review when it is active, its source is not 'user' (Claude, the distiller or a
tool wrote it), and the list does not mark it (marked()). The brain records a source session only for an entry the distiller wrote, in its context:
`distilled from session <id> (branch ...)` (distiller.resolve); any other entry has none.
"""

import json
import re
import threading
from pathlib import Path

from server import reviewed as atomic

REVIEWED_FILE = "memory-reviewed.json"
SESSION_RE = re.compile(r"distilled from session ([0-9A-Za-z][0-9A-Za-z-]*)")
# Every id memory_db can mint (memory_prefix, _mint_id): <PREFIX>-M-<MACHINE>-NNN, the prefix A-Z and
# 0-9, the machine projects.yaml's `machine:` as project_resolver.get_machine_id gives it (upper-cased,
# any characters), NNN three digits or more.
TEXT_ID_RE = re.compile(r"[A-Z0-9]+-M-.+-[0-9]{3,}")
_lock = threading.Lock()


class Unreadable(Exception):
    """data/memory-reviewed.json exists but is not a JSON array of memory ids."""


def _is_id(value) -> bool:
    """A text id, or a whole number (an id from before the text ids); never a bool."""
    if isinstance(value, str):
        return TEXT_ID_RE.fullmatch(value) is not None
    return isinstance(value, int) and not isinstance(value, bool)


def _file(data_dir: Path) -> Path:
    return data_dir / REVIEWED_FILE


def _read(data_dir: Path) -> set:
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
    if not isinstance(ids, list) or not all(_is_id(i) for i in ids):
        raise Unreadable(f"{path} is not a list of memory ids; fix or remove it")
    return set(ids)


def _order(entry_id) -> tuple:
    """Whole numbers first, ascending, then the text ids."""
    return (0, entry_id, "") if isinstance(entry_id, int) else (1, 0, entry_id)


def _write(data_dir: Path, ids: set) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    atomic.write_atomic(_file(data_dir), json.dumps(sorted(ids, key=_order)) + "\n", 0o600)


def load(data_dir: Path) -> set:
    with _lock:
        return _read(data_dir)


def mark(data_dir: Path, entry_id: str) -> bool:
    with _lock:
        ids = _read(data_dir)
        if entry_id in ids:
            return False
        _write(data_dir, ids | {entry_id})
        return True


def unmark(data_dir: Path, *entry_ids) -> bool:
    """Drop each id given (an entry's text id and its old_id, so a mark from before the text ids goes too)."""
    with _lock:
        ids = _read(data_dir)
        there = ids & {i for i in entry_ids if _is_id(i)}
        if not there:
            return False
        _write(data_dir, ids - there)
        return True


def machine_of(entry_id: str) -> str | None:
    """The machine segment of a text id (`ALPH-M-L1-005` -> `L1`), None for anything else."""
    if not isinstance(entry_id, str) or "-M-" not in entry_id:
        return None
    rest = entry_id.split("-M-", 1)[1]
    return rest.rsplit("-", 1)[0] if "-" in rest else None


def marked(reviewed: set, rows, machine: str | None) -> set:
    """The text ids `reviewed` marks: its text ids, and for each whole number the ids of `rows`
    ((id, old_id) pairs: every stored row with an old_id among those numbers) whose old_id it is,
    those of `machine` when any of them is, else all of them."""
    out = {i for i in reviewed if isinstance(i, str)}
    numbers = {i for i in reviewed if isinstance(i, int)}
    by_number: dict = {}
    for entry_id, old in rows:
        if old in numbers:
            by_number.setdefault(old, []).append(entry_id)
    for ids in by_number.values():
        own = [i for i in ids if machine and machine_of(i) == machine]
        out |= set(own or ids)
    return out


def needs_review(row: dict, marked_ids: set) -> bool:
    return bool(row.get("is_active")) and row.get("source") != "user" and row.get("id") not in marked_ids


def session_of(row: dict) -> str | None:
    found = SESSION_RE.search(row.get("context") or "")
    return found.group(1) if found else None
