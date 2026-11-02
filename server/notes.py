"""Notes (DASH-D1-029): a scratchpad per project, the dashboard's own data the brain does not hold.

    NoteStore(data_dir)      <data>/notes/: list(), get(), create(), update(), delete(), restore(), locked()
    base_of(note)            the stamp an editor opens a note with: `edited`, or `time` when never edited
    check_id(raw)            whether `raw` is a note id (NOTE_ID_RE)
    clean_text(raw)          a note's text, checked and normalised, or BadNote

- One file per note in the dashboard's git-ignored data/notes/: `<id>.json` holding
  {id, project, text, time, edited, pinned, promoted}. time is when it was written (UTC ISO 8601 with
  milliseconds, `...Z`), edited when its text last changed (null until then; a pin is not an edit),
  promoted null or {kind: "issue", id: "<ticket id>"} or {kind: "memory", id: "<memory id>"} (a whole
  number in a note promoted before the text memory ids, SIMP-D1-180; the Memory screen still opens it).
- Delete is soft (the user's rule, memory #386: nothing is ever deleted for good): the file moves to
  data/notes/deleted/<id>.json and gains `deleted`, the UTC time it moved. Restore moves it back and
  drops the key. Nothing in this module unlinks a note.
- Every write is atomic (a temp file beside it, then os.replace; captures._write_atomic) and runs
  under the note's own lock (locked(id), re-entrant), so two requests on one note never interleave a
  read and a write. A caller that reads, asks the brain, then writes holds locked(id) across the three.
- An id is `n<YYYYMMDD>T<HHMMSS>-<6 hex>` (NOTE_ID_RE), checked before any path is made from it, so a
  path from the browser never leaves the folder. A file whose name is not `<id>.json`, or whose json
  is not a note, is left out of list() and never rewritten.
- text is trimmed, its line ends made \\n, and at most TEXT_MAX characters; a blank text is refused.
- An edit may name its `base`, base_of() the note as the editor opened it. When the note's text has
  changed since (another tab saved over it), update() raises NoteStale with the note as it is now and
  writes nothing, so a stale copy never overwrites a newer text unseen.
"""

import json
import os
import re
import secrets
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from server.captures import _write_atomic, utc_iso

NOTES_DIR = "notes"
DELETED_DIR = "deleted"
TEXT_MAX = 20_000   # characters a note's text may hold
NOTE_ID_RE = re.compile(r"n\d{8}T\d{6}-[0-9a-f]{6}", re.ASCII)
PROMOTED_KINDS = ("issue", "memory")
KEYS = ("id", "project", "text", "time", "edited", "pinned", "promoted")


class BadNote(ValueError):
    pass


class NoteNotFound(LookupError):
    pass


class NoteConflict(Exception):
    """The note is not where the request needs it: deleted for an edit, live for a restore."""


class NoteStale(NoteConflict):
    """An edit based on an older text than the note holds now; `note` is the note as it is now."""

    def __init__(self, message: str, note: dict):
        super().__init__(message)
        self.note = note


_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()


def check_id(raw: str) -> bool:
    return isinstance(raw, str) and NOTE_ID_RE.fullmatch(raw) is not None


def clean_text(raw) -> str:
    if not isinstance(raw, str):
        raise BadNote("text must be a string")
    text = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise BadNote("text must not be blank")
    if len(text) > TEXT_MAX:
        raise BadNote(f"text is {len(text)} characters: a note holds at most {TEXT_MAX}")
    return text


def base_of(note: dict) -> str:
    return note.get("edited") or note["time"]


def _now() -> str:
    return utc_iso(time.time())


def _new_id() -> str:
    return "n" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(3)


def _is_note(got) -> bool:
    if not isinstance(got, dict) or not check_id(got.get("id")):
        return False
    if not all(isinstance(got.get(k), str) for k in ("project", "text", "time")):
        return False
    promoted = got.get("promoted")
    return isinstance(got.get("pinned"), bool) and (promoted is None or (
        isinstance(promoted, dict) and promoted.get("kind") in PROMOTED_KINDS and promoted.get("id") is not None))


def _view(got: dict, deleted: bool) -> dict:
    out = {k: got.get(k) for k in KEYS}
    if deleted:
        out["deleted"] = got.get("deleted")
    return out


class NoteStore:
    def __init__(self, data_dir: Path):
        self.root = data_dir / NOTES_DIR
        self.trash = self.root / DELETED_DIR

    def _folder(self, deleted: bool) -> Path:
        return self.trash if deleted else self.root

    def _path(self, note_id: str, deleted: bool = False) -> Path:
        if not check_id(note_id):
            raise NoteNotFound(f"no note {note_id}")
        return self._folder(deleted) / f"{note_id}.json"

    @contextmanager
    def locked(self, note_id: str) -> Iterator[None]:
        key = str(self.root.absolute()) + "/" + note_id
        with _locks_guard:
            lock = _locks.setdefault(key, threading.RLock())
        with lock:
            yield

    def _read(self, path: Path) -> dict | None:
        try:
            got = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        return got if _is_note(got) and path.name == f"{got['id']}.json" else None

    def _write(self, path: Path, note: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(path, (json.dumps(note, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))

    def list(self, deleted: bool = False) -> list[dict]:
        """Every note of the live folder (or the deleted one), newest first."""
        folder = self._folder(deleted)
        if not folder.is_dir():
            return []
        notes = []
        for path in folder.iterdir():
            if path.suffix != ".json" or not check_id(path.stem) or not path.is_file():
                continue
            got = self._read(path)
            if got is not None:
                notes.append(_view(got, deleted))
        return sorted(notes, key=lambda n: (n["time"], n["id"]), reverse=True)

    def get(self, note_id: str, deleted: bool = False) -> dict:
        """The note, or NoteNotFound."""
        got = self._read(self._path(note_id, deleted))
        if got is None:
            raise NoteNotFound(f"no note {note_id}" + (" among the deleted notes" if deleted else ""))
        return _view(got, deleted)

    def where(self, note_id: str) -> str | None:
        """`live`, `deleted`, or None when there is no such note."""
        if self._read(self._path(note_id)) is not None:
            return "live"
        if self._read(self._path(note_id, True)) is not None:
            return "deleted"
        return None

    def create(self, project: str, text: str) -> dict:
        note = {"id": _new_id(), "project": project, "text": clean_text(text), "time": _now(), "edited": None,
                "pinned": False, "promoted": None}
        with self.locked(note["id"]):
            path = self._path(note["id"])
            if path.exists():   # 24 random bits within one second: not expected, never overwritten
                raise NoteConflict(f"note {note['id']} exists already")
            self._write(path, note)
        return _view(note, False)

    def update(self, note_id: str, *, text: str | None = None, pinned: bool | None = None,
               promoted: dict | None = None, base: str | None = None) -> dict:
        """Set the fields given on a live note; the text only stamps `edited` when it changes. With `base`,
        NoteStale (nothing written) when the note's base_of() is no longer that."""
        with self.locked(note_id):
            note = self._live(note_id)
            if base is not None and base != base_of(note):
                raise NoteStale(f"note {note_id} was changed elsewhere since it was opened (last edited {base_of(note)})",
                                _view(note, False))
            if text is not None:
                clean = clean_text(text)
                if clean != note["text"]:
                    note["text"], note["edited"] = clean, _now()
            if pinned is not None:
                note["pinned"] = pinned
            if promoted is not None:
                note["promoted"] = promoted
            self._write(self._path(note_id), note)
            return _view(note, False)

    def _live(self, note_id: str) -> dict:
        got = self._read(self._path(note_id))
        if got is not None:
            return got
        if self._read(self._path(note_id, True)) is not None:
            raise NoteConflict(f"note {note_id} is deleted: restore it first")
        raise NoteNotFound(f"no note {note_id}")

    def delete(self, note_id: str) -> dict:
        """Move the note to the deleted folder, stamped with the time; the deleted note."""
        with self.locked(note_id):
            note = self._live(note_id)
            dest = self._path(note_id, True)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                raise NoteConflict(f"a deleted note {note_id} is there already")
            os.replace(self._path(note_id), dest)
            note["deleted"] = _now()
            self._write(dest, note)
            return _view(note, True)

    def restore(self, note_id: str) -> dict:
        """Move a deleted note back among the live ones, without its `deleted` stamp; the note."""
        with self.locked(note_id):
            src = self._path(note_id, True)
            note = self._read(src)
            if note is None:
                if self._read(self._path(note_id)) is not None:
                    raise NoteConflict(f"note {note_id} is not deleted")
                raise NoteNotFound(f"no note {note_id}")
            dest = self._path(note_id)
            if dest.exists():
                raise NoteConflict(f"a live note {note_id} is there already")
            os.replace(src, dest)
            note.pop("deleted", None)
            self._write(dest, note)
            return _view(note, False)
