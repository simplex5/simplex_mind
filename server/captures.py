"""Screenshot captures: this machine's inbox of images, and the poller that fills it from a folder.

    image_info(data)              (ext, content_type, w, h) of a PNG, JPEG or WebP, or None
    CaptureStore(data_dir)        <data>/captures/: add(), list(), get(), set_issue(), image(),
                                  original(), delete(), duplicate(), has_context(), get_context(),
                                  set_context()
    clean_context(body)           a posted console and network capture, checked, stripped and capped
    move_to_trash(path, name, as_path)   `path` into the system trash as `name`; its new path
    Watcher(store, folder)        polls `folder`; poll_once() is one look, start() a daemon thread
    start_watcher(data_dir)       the server's watcher over the folder data/settings.json names
    watcher_for(data_dir)         the watcher start_watcher() made for that data folder, or None

- A capture is two files in the dashboard's git-ignored data/captures/ (ruling R-D16, memory
  #380): the image `<id>.<ext>` and `<id>.json` holding {id, name, path, w, h, time, issue, source,
  via}, where path is the stored copy's absolute path, time its UTC time (ISO 8601, `...Z`): a
  watched file's modification time, an upload's arrival, source the absolute path of the original a
  watched import was copied from (null for a paste, a drop and a duplicate; a json written before
  the key existed reads as null), and via how it came in (VIAS: `watched`, `pasted`, `dropped`,
  `duplicate`; DASH-D1-022). A capture attached through the checklist runner's Add finding also holds
  `finding`, the number of the finding on its `issue` ticket (DASH-D1-009 F29, ruling R-D52): it is that
  finding's screenshot, not the issue's own, so the Issues relink never clears it and Verify's After
  suggestion never offers it; the key is absent on every other capture, and any other set_issue
  removes it. A json written before `via` existed reads as `watched` when it has a
  source path or no `source` key at all, else `pasted`; it is never rewritten to add the key. The
  json is written last, so a capture is listed only once its image is complete. Captures are per
  machine; an issue gives them a project.
- The type is read from the bytes (PNG signature + IHDR, JPEG SOI + its SOF marker, WebP RIFF +
  its VP8/VP8L/VP8X header), never from a file name, and so is the size.
- The watcher looks at the folder every 2 s and imports only files modified after its watch
  started (a restart or a new folder starts it again), so the folder's history never floods the
  inbox. A file is imported once its size has been the same on two looks in a row: one still being
  written waits. It copies the file and never moves or deletes the original. A file that is not an
  image, or over MAX_BYTES, is passed over with one line on stderr. A file whose real path is inside
  the store itself is never imported (settings.py refuses such a folder; this is the second guard),
  so the watcher can never import its own copies.
- Only an explicit, confirmed Delete touches an original (the user's ruling, 2026-10-17), and it
  never removes an image for good: exactly one copy goes to the system trash. When original()
  says the original belongs to the capture, the stored copy is renamed aside in the store, the
  original is moved to the trash under its own name, and the aside copy (the same bytes) is unlinked;
  a retry after that unlink failed trashes nothing again and removes the aside copy. Otherwise the stored copy is moved to the trash
  under the capture's `name`, its trashinfo Path `<store>/<name>`. The json goes last. When the move
  fails nothing of the store is deleted (TrashFailed). The original that belongs is the recorded
  `source`, or for a json written before the key existed the file named `name` directly in the
  watched folder (a null source, a paste, a drop or a duplicate, has no original); it must be a
  regular file, not a symbolic link, not inside the store, with bytes identical to the stored copy.
  Identical bytes are the proof it is the same screenshot: one renamed over, edited or replaced
  since is kept, and the reason says so.
- The trash is the freedesktop.org Trash specification 1.0, standard library only: the home trash
  TRASH_HOME (None: $XDG_DATA_HOME/Trash, default ~/.local/share/Trash), or for a file on another
  filesystem (its real path's top folder) `$topdir/.Trash/$uid` when `$topdir/.Trash` is a sticky
  directory, else `$topdir/.Trash-$uid` (either one, when it exists already, only if it is a real
  directory this user owns). `info/<n>.trashinfo` is created exclusively first (a clash
  becomes `<stem>.2<ext>`, `.3`, ...; a name is shortened, its extension kept, so the info file's
  name fits 255 bytes), then the file is renamed to `files/<n>`; a failed rename
  removes the info file. A file is never copied and then deleted. Only Linux has it
  (TRASH_SUPPORTED); elsewhere delete() raises TrashUnsupported and moves nothing.
- A duplicate is a new capture of the stored bytes named `<stem> (copy)<suffix>`, with the
  original capture's time, no issue, no source and via `duplicate`.
- A capture's console and network context (DASH-D1-011, rulings R-D36, R-D37), posted by the browser
  extension, is `<id>.context.json` beside it: {capture, received, page, window_s, console, network}.
  clean_context() checks every field (BadContext names the one that is wrong), cuts every request
  URL, and page.url, at its first `?` or `#` (no query string, no fragment) and drops its credentials
  (`user:pass@`; R-D37 as extended by the coordinator's rulings), reduces every http, https, file,
  ws, wss and chrome-extension URL inside a console text (a stack trace's too), and every relative one
  (`/`, `./`, `../`) carrying a `?` or `#`: its credentials go, and its query and fragment run from the
  first `?` or `#` after its host to the next white space, whatever they hold, and go too, keeping a
  trailing `:line:col` (and its `)`). page.origin is kept only as scheme://host[:port], else null. Then
  it cuts each console text
  to CONSOLE_TEXT_MAX characters and keeps the newest CONSOLE_LINES_MAX lines (the last ones posted).
  A second post for the same capture replaces the first; it is written atomically, under the lock
  delete() holds, so it is never left behind a capture deleted meanwhile. Delete unlinks it with the
  json, after the image's move to the trash succeeded, and names it in the answer's `context`: it is
  the dashboard's own record, not an image of the user's, so it never goes to the trash. Its name is no capture id, so list() never reads it.
"""

import errno
import json
import math
import os
import re
import stat
import struct
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePath
from urllib.parse import quote

from server import settings

MAX_BYTES = 25 * 1024 * 1024   # the largest image an upload or the watcher takes
POLL_SECONDS = 2.0
ID_RE = re.compile(r"c[0-9a-f]{12}", re.ASCII)
CONTENT_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
NOT_AN_IMAGE = "not a PNG, JPEG or WebP image"
VIAS = ("watched", "pasted", "dropped", "duplicate")   # how a capture came in: its json's `via`
CONTEXT_SUFFIX = ".context.json"   # <id>.context.json: the capture's console and network context
CONTEXT_MAX_BYTES = 1024 * 1024    # the largest context body the route takes
CONSOLE_KINDS = ("error", "warn", "log", "info")
CONSOLE_TEXT_MAX = 2000            # characters kept of one console line (R-D37)
CONSOLE_LINES_MAX = 200            # console lines kept, the newest (R-D37)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# JPEG start-of-frame markers carry the size; C4 (DHT), C8 (JPG) and CC (DAC) share the range but do not
_SOF = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def _png_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    if not data.startswith(b"\xff\xd8\xff"):
        return None
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:          # fill byte before a marker
            i += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD8:   # markers without a length
            i += 2
            continue
        if marker in (0xD9, 0xDA):  # end of image, start of scan: no frame header came first
            return None
        (length,) = struct.unpack(">H", data[i + 2:i + 4])
        if marker in _SOF:
            if i + 9 > len(data):
                return None
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + length
    return None


def _webp_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk = data[12:16]
    if chunk == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        w, h = struct.unpack("<HH", data[26:30])
        return w & 0x3FFF, h & 0x3FFF
    if chunk == b"VP8L" and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8X":
        return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    return None


def image_info(data: bytes) -> tuple[str, str, int, int] | None:
    """(ext, content type, width, height) from the bytes themselves, or None for anything else."""
    for ext, size_of in (("png", _png_size), ("jpg", _jpeg_size), ("webp", _webp_size)):
        size = size_of(data)
        if size is not None:
            w, h = size
            return (ext, CONTENT_TYPES[ext], w, h) if w > 0 and h > 0 else None
    return None


def utc_iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _write_atomic(path: Path, data: bytes) -> None:
    """`data` to a temp file beside `path`, then os.replace over it; the temp file never stays."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


class NotAnImage(ValueError):
    pass


_issue_lock = threading.Lock()   # set_issue reads then rewrites one json, delete removes it; the server is threaded


# -- the system trash (freedesktop.org Trash specification 1.0)

TRASH_HOME: Path | None = None              # None: $XDG_DATA_HOME/Trash; tests point it at a temp folder
TRASH_SUPPORTED = sys.platform.startswith("linux")
TRASH_UNSUPPORTED = "the system trash is not supported here"


class TrashFailed(OSError):
    """A file could not be moved to the trash; nothing was deleted."""


class TrashUnsupported(OSError):
    """This platform has no system trash the dashboard knows; nothing was moved or deleted."""


def trash_home() -> Path:
    if TRASH_HOME is not None:
        return Path(TRASH_HOME)
    xdg = os.environ.get("XDG_DATA_HOME", "")
    return (Path(xdg) if os.path.isabs(xdg) else Path.home() / ".local" / "share") / "Trash"


def _dev(path: Path) -> int:
    return os.stat(path).st_dev


def _mount_point(path: Path) -> Path:
    """The top directory of the filesystem `path` (a file) lives on. The path is resolved first: a
    symlinked folder pointing onto another disk would otherwise pass for that disk's top directory."""
    path = Path(os.path.realpath(path)).parent
    dev = _dev(path)
    while path.parent != path and _dev(path.parent) == dev:
        path = path.parent
    return path


NAME_MAX = 255          # bytes in one file name: `<name>.trashinfo` must fit
_EXT_MAX = 16           # a longer "extension" is part of the name, not one to keep


def _trash_name(name: str, n: int) -> str:
    """`name` for the n-th try (`<stem>.<n><ext>` from the second on), its stem cut on a UTF-8
    character boundary so `<it>.trashinfo` fits in NAME_MAX bytes; the extension is kept."""
    stem, ext = PurePath(name).stem, PurePath(name).suffix
    if len(ext.encode("utf-8")) > _EXT_MAX:
        stem, ext = name, ""
    tail = (f".{n}" if n > 1 else "") + ext
    budget = NAME_MAX - len(".trashinfo") - len(tail.encode("utf-8"))
    cut = stem.encode("utf-8")[:budget].decode("utf-8", "ignore")
    return cut + tail


def _trash_into(trash: Path, path: Path, name: str, as_path: str) -> Path:
    """Move `path` into the trash directory `trash` as `files/<name>` (or `<stem>.N<ext>` on a clash),
    the name shortened to fit (_trash_name)."""
    files, info = trash / "files", trash / "info"
    for d in (trash, files, info):
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
    body = ("[Trash Info]\nPath=" + quote(as_path, safe="/") + "\nDeletionDate="
            + time.strftime("%Y-%m-%dT%H:%M:%S") + "\n").encode("utf-8")
    n = 1
    while True:
        got = _trash_name(name, n)
        n += 1
        info_file = info / (got + ".trashinfo")
        try:
            fd = os.open(info_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(body)
            if os.path.lexists(files / got):   # a file without its info: leave it, take the next name
                info_file.unlink()
                continue
            os.rename(path, files / got)
            return files / got
        except BaseException:
            info_file.unlink(missing_ok=True)
            raise


def move_to_trash(path: Path, name: str, as_path: str) -> Path:
    """Move `path` to the trash as `name`, its trashinfo Path `as_path` (absolute); its new path.

    The home trash first; a file on another filesystem (EXDEV) goes to its own disk's trash, as the
    specification orders: `$topdir/.Trash/$uid` when `$topdir/.Trash` is a directory (not a symbolic
    link) with the sticky bit, else `$topdir/.Trash-$uid`; an existing one is used only when it is a
    real directory (not a link) this user owns. TrashFailed when none takes it: the file
    is then where it was.
    """
    try:
        return _trash_into(trash_home(), path, name, as_path)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise TrashFailed(f"cannot move {as_path} to the trash: {exc.strerror or exc}") from exc
    try:
        top = _mount_point(path)
    except OSError as exc:
        raise TrashFailed(f"cannot move {as_path} to the trash on its own disk: {exc.strerror or exc}") from exc
    uid = os.getuid()
    tries = [top / f".Trash-{uid}"]
    try:
        shared = os.lstat(top / ".Trash")
        if stat.S_ISDIR(shared.st_mode) and shared.st_mode & stat.S_ISVTX:
            tries.insert(0, top / ".Trash" / str(uid))
    except OSError:
        pass
    last: OSError = FileNotFoundError(errno.ENOENT, "no trash folder this user owns")
    for trash in tries:
        # one that exists already must be a real directory (not a link) this user owns; a missing one is made
        try:
            own = os.lstat(trash)
            if not stat.S_ISDIR(own.st_mode) or own.st_uid != uid:
                last = PermissionError(errno.EACCES, f"{trash} is not a folder this user owns")
                continue
        except FileNotFoundError:
            pass
        except OSError as exc:
            last = exc
            continue
        try:
            return _trash_into(trash, path, name, as_path)
        except OSError as exc:
            last = exc
    raise TrashFailed(f"cannot move {as_path} to the trash on its own disk: {last.strerror or last}") from last


class CaptureStore:
    def __init__(self, data_dir: Path):
        self.root = data_dir / settings.CAPTURES_DIR

    def add(self, data: bytes, name: str, ts: float, source: str | None = None, via: str = "pasted") -> dict:
        """Store `data` as a new capture named `name` at time `ts`; NotAnImage when it is not one.
        `source` is the original's absolute path for a watched import, None for anything else;
        `via` is how it came in (VIAS)."""
        return self._new(data, name, utc_iso(ts), source, via)

    def _new(self, data: bytes, name: str, when: str, source: str | None, via: str) -> dict:
        if via not in VIAS:
            raise ValueError(f"unknown via {via!r}")
        info = image_info(data)
        if info is None:
            raise NotAnImage(NOT_AN_IMAGE)
        ext, _, w, h = info
        self.root.mkdir(parents=True, exist_ok=True)
        cid = "c" + uuid.uuid4().hex[:12]
        image = self.root / f"{cid}.{ext}"
        _write_atomic(image, data)
        capture = {"id": cid, "name": name, "path": str(image.resolve()), "w": w, "h": h,
                   "time": when, "issue": None, "source": source, "via": via}
        _write_atomic(self.root / f"{cid}.json", (json.dumps(capture, ensure_ascii=False) + "\n").encode("utf-8"))
        return capture

    def _read(self, file: Path, fill: bool = True) -> dict | None:
        try:
            got = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(got, dict) or got.get("id") != file.stem:
            return None
        return _filled(got) if fill else got

    def list(self) -> list[dict]:
        """Every capture, newest first."""
        if not self.root.is_dir():
            return []
        got = [c for f in self.root.glob("c*.json") if ID_RE.fullmatch(f.stem) and (c := self._read(f))]
        return sorted(got, key=lambda c: (str(c.get("time") or ""), c["id"]), reverse=True)

    def get(self, cid: str) -> dict | None:
        if not ID_RE.fullmatch(cid or ""):
            return None
        return self._read(self.root / f"{cid}.json")

    def set_issue(self, cid: str, issue: str | None, finding: int | None = None) -> dict | None:
        """Set (or clear, with None) the capture's issue id; None when there is no such capture. With
        `finding` the capture is that finding's screenshot on the ticket (Add finding, ruling R-D52) and
        its json keeps the number as `finding`; without it any `finding` is removed (the capture is the
        issue's own, or nobody's)."""
        if not ID_RE.fullmatch(cid or ""):
            return None
        with _issue_lock:
            # the record as it is on disk: a json without `source` must stay one (stored before sources)
            raw = self._read(self.root / f"{cid}.json", fill=False)
            if raw is None:
                return None
            raw["issue"] = issue
            if finding is None:
                raw.pop("finding", None)
            else:
                raw["finding"] = finding
            _write_atomic(self.root / f"{cid}.json", (json.dumps(raw, ensure_ascii=False) + "\n").encode("utf-8"))
            return _filled(dict(raw))

    def _image_file(self, cid: str) -> tuple[Path, str] | None:
        for ext, ctype in CONTENT_TYPES.items():
            file = self.root / f"{cid}.{ext}"
            if file.is_file():
                return file, ctype
        return None

    def image(self, cid: str) -> tuple[bytes, str] | None:
        """(bytes, content type) of the stored image, or None."""
        if self.get(cid) is None:
            return None
        got = self._image_file(cid)
        return None if got is None else (got[0].read_bytes(), got[1])

    def original(self, capture: dict, watch_folder: Path | None) -> tuple[Path | None, str | None]:
        """(the original file that belongs to `capture`, None) or (None, why one was refused).

        The candidate is the recorded `source`; for a capture stored before sources were recorded
        (its json has no `source` key) the file named `name` directly in `watch_folder`. A capture
        whose source is null (a paste, a drop, a duplicate) has no original: (None, None). A missing
        candidate is a reason, so the dialog can say the original is already gone.
        """
        source = capture.get("source")
        name = str(capture.get("name") or "")
        if isinstance(source, str) and source:
            candidate = Path(source)
        elif watch_folder is not None and name and PurePath(name).name == name and self._before_sources(capture):
            candidate = Path(watch_folder) / name
        else:
            return None, None
        try:
            st = os.lstat(candidate)
        except FileNotFoundError:
            return None, f"{candidate} not found"
        except OSError as exc:
            return None, f"{candidate} cannot be read: {exc.strerror or exc}"
        if os.path.islink(candidate):
            return None, f"{candidate} is a symbolic link, not the file itself"
        if not candidate.is_file():
            return None, f"{candidate} is not a regular file"
        try:
            inside = candidate.resolve().is_relative_to(self.root.resolve())
        except (OSError, RuntimeError):
            inside = True
        if inside:
            return None, f"{candidate} is inside the capture store"
        stored = self._image_file(capture["id"])
        if stored is None:
            return None, f"{candidate} cannot be compared: the stored copy is missing"
        if st.st_size != stored[0].stat().st_size or st.st_size > MAX_BYTES:
            return None, f"{candidate} changed since it was captured"
        try:
            same = candidate.read_bytes() == stored[0].read_bytes()
        except OSError as exc:
            return None, f"{candidate} cannot be read: {exc.strerror or exc}"
        return (candidate, None) if same else (None, f"{candidate} changed since it was captured")

    def _before_sources(self, capture: dict) -> bool:
        """Whether the capture's json was written before the `source` key existed."""
        raw = self._read(self.root / f"{capture['id']}.json", fill=False)
        return raw is not None and "source" not in raw

    def delete(self, cid: str, watch_folder: Path | None, dry_run: bool = False) -> dict | None:
        """{trash, remove, original, original_kept, issue, context}: the paths moved (or, dry_run, to be
        moved) to the trash and unlinked; None when there is no such capture. Exactly one copy of the
        image goes to the trash: the original when it belongs, else the stored copy under the
        capture's name, else (no original, no stored copy) a stored copy an earlier delete left
        renamed aside, under the capture's name: an image copy is never removed for good unless
        another copy goes to the trash in the same delete. `context` is the capture's context file, unlinked (dry_run: to be unlinked) with
        the json, or None when it has none; it is never in `remove`, which lists image copies. TrashFailed (nothing deleted) when the move fails; TrashUnsupported (nothing deleted) where
        there is no system trash."""
        with _issue_lock:
            capture = self.get(cid)
            if capture is None:
                return None
            original, kept = self.original(capture, watch_folder)
            stored = self._image_file(cid)
            stored_path = None if stored is None else str(stored[0].resolve())
            if original is not None:
                trash, remove = [str(original)], ([stored_path] if stored_path else [])
            else:
                trash, remove = ([stored_path] if stored_path else []), []
            # A stored copy renamed aside by an earlier delete: its last unlink failed (the original is in the
            # trash), or its move to the trash and its put-back both failed (the original stayed, and the user
            # may have removed it since). With an original or a stored copy going to the trash it is removed;
            # alone, it is the last copy and goes to the trash itself.
            left = [f for ext in CONTENT_TYPES if (f := self.root / f".{cid}.{ext}.deleting").is_file()]
            last = left.pop(0) if left and original is None and stored is None else None
            if last is not None:
                trash = [str(last.resolve())]
            remove += [str(f.resolve()) for f in left]
            context = self._context_file(cid)
            answer = {"trash": trash, "remove": remove, "original": None if original is None else str(original),
                      "original_kept": kept, "issue": capture.get("issue"),
                      "context": str(context.resolve()) if context.is_file() else None}
            if dry_run:
                return answer
            if not TRASH_SUPPORTED:
                raise TrashUnsupported(TRASH_UNSUPPORTED)
            if original is not None:
                # The stored copy is renamed aside first: that proves the store can be written before
                # the original goes, a failed move puts it back, and once the original is in the trash
                # no `<id>.<ext>` is left, so a retry after a failed unlink trashes nothing again.
                aside = None
                if stored is not None:
                    aside = self.root / f".{stored[0].name}.deleting"
                    try:
                        os.rename(stored[0], aside)
                    except OSError as exc:
                        raise TrashFailed(f"cannot delete the stored copy {stored[0]}: {exc.strerror or exc}") from exc
                try:
                    move_to_trash(original, original.name, str(original))
                except BaseException as exc:
                    if aside is not None:
                        try:
                            os.rename(aside, stored[0])
                        except OSError as restore:
                            # the trash error stays the one reported, with its own cause; the failed put-back
                            # is logged and noted on it
                            _log(f"cannot put the stored copy back at {stored[0]} (it is {aside}): {restore}")
                            exc.add_note(f"the stored copy could not be put back at {stored[0]} "
                                         f"(it is {aside}): {restore}")
                    raise
                if aside is not None:
                    try:
                        os.unlink(aside)
                    except OSError as exc:
                        raise TrashFailed(f"{original} is in the trash, but the stored copy {aside} cannot be "
                                          f"removed: {exc.strerror or exc}") from exc
            elif stored is not None:
                name = PurePath(str(capture.get("name") or "")).name or stored[0].name
                move_to_trash(stored[0], name, str(self.root.resolve() / name))
            elif last is not None:
                name = PurePath(str(capture.get("name") or "")).name or last.name[1:-len(".deleting")]
                move_to_trash(last, name, str(self.root.resolve() / name))
            for f in left:
                f.unlink(missing_ok=True)
            context.unlink(missing_ok=True)   # the dashboard's own record: not to the trash
            (self.root / f"{cid}.json").unlink(missing_ok=True)
            return answer

    def _context_file(self, cid: str) -> Path:
        return self.root / (cid + CONTEXT_SUFFIX)

    def has_context(self, cid: str) -> bool:
        return bool(ID_RE.fullmatch(cid or "")) and self._context_file(cid).is_file()

    def get_context(self, cid: str) -> dict | None:
        """The capture's stored context, or None (no such capture, no context, or a file that cannot be read)."""
        if self.get(cid) is None:
            return None
        try:
            got = json.loads(self._context_file(cid).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        return got if isinstance(got, dict) else None

    def set_context(self, cid: str, context: dict) -> dict | None:
        """Store (or replace) the capture's context, from clean_context(); None when there is no such capture."""
        if not ID_RE.fullmatch(cid or ""):
            return None
        with _issue_lock:
            if self.get(cid) is None:
                return None
            _write_atomic(self._context_file(cid), (json.dumps(context, ensure_ascii=False) + "\n").encode("utf-8"))
            return context

    def duplicate(self, cid: str) -> dict | None:
        """A new capture of `cid`'s stored bytes: `<stem> (copy)<suffix>`, its time, no issue, no source,
        via `duplicate`."""
        capture = self.get(cid)
        got = None if capture is None else self.image(cid)
        if capture is None or got is None:
            return None
        name = PurePath(str(capture.get("name") or "capture"))
        when = capture.get("time")
        return self._new(got[0], f"{name.stem} (copy){name.suffix}",
                         when if isinstance(when, str) and when else utc_iso(time.time()), None, "duplicate")


class BadContext(ValueError):
    """A posted context with a field of the wrong shape; the message names the field."""


_USERINFO = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*:)?//[^/]*@")


def strip_url(url: str) -> str:
    """`url` without its query string and fragment (cut at the first `?` or `#`) and without the
    credentials of its authority (`user:pass@`, up to the last `@` before the path)."""
    cut = re.split(r"[?#]", url, maxsplit=1)[0]
    return _USERINFO.sub(lambda m: (m.group(1) or "") + "//", cut, count=1)


# A URL inside console text (a message, a stack trace): an absolute one by its scheme, or a relative one
# (`/`, `./`, `../`, `//`) where a reference can start (after white space, a bracket, a quote, `=`, `,`,
# `:`, `@` or the start). Either runs to the next white space character: a query or fragment may hold
# anything, parens, brackets, braces and quotes included. \S* and the one-character lookbehind are linear.
_TEXT_URL = re.compile(r"""\b(?:https?|file|wss?|chrome-extension)://\S*|(?<![^\s(\[{"'`=,:@<])\.{0,2}/\S*""", re.IGNORECASE)
# a stack frame's `:line` or `:line:col`, with the frame's closing paren, kept from the end of a removed run
_LINE_COL = re.compile(r"(?::\d+){1,2}\)?\Z")
_LINE_COL_MAX = 32   # characters of a removed run looked at for it, so the search stays linear


def _reduce_text_url(token: str) -> str:
    """One URL of console text without its credentials, and without its query and fragment: from the
    first `?` or `#` after its host to its end, but a trailing `:line:col` (and `)`) is kept."""
    start = token.find("//")
    if 0 <= start <= len(token) - 2 and (start == 0 or token[start - 1] == ":"):   # it has an authority
        head, rest = token[:start + 2], token[start + 2:]
        end = min([i for i in (rest.find("/"), rest.find("?"), rest.find("#")) if i >= 0], default=len(rest))
        at = rest.rfind("@", 0, end)
        token = head + rest[at + 1:] if at >= 0 else token
        after = len(head) + (end - at - 1 if at >= 0 else end)
    else:
        after = 0
    cut = min([i for i in (token.find("?", after), token.find("#", after)) if i >= 0], default=-1)
    if cut < 0:
        return token
    run = token[cut:]
    keep = _LINE_COL.search(run[-_LINE_COL_MAX:])
    return token[:cut] + (keep.group(0) if keep else "")


def strip_text_urls(text: str) -> str:
    """`text` with every http, https, file, ws, wss and chrome-extension URL in it, and every relative one
    (`/`, `./`, `../`) that carries a `?` or `#`, reduced (_reduce_text_url); linear in the text's length."""
    return _TEXT_URL.sub(lambda m: _reduce_text_url(m.group(0)), text)


# page.origin: scheme://host[:port] and nothing else (no path, query, fragment or credentials); else null
_ORIGIN = re.compile(r"[a-z][a-z0-9+.-]*://(?:[a-z0-9.-]+|\[[0-9a-f:.]+\])(?::\d{1,5})?", re.IGNORECASE | re.ASCII)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _string(item: dict, key: str, where: str, blank: bool = True) -> str:
    value = item.get(key)
    if not isinstance(value, str) or (not blank and not value.strip()):
        raise BadContext(f"{where}.{key} must be a {'' if blank else 'non-blank '}string")
    return value


def _items(body: dict, key: str) -> list:
    value = body.get(key)
    if not isinstance(value, list):
        raise BadContext(f"{key} must be a list")
    for i, item in enumerate(value):
        if not isinstance(item, dict):
            raise BadContext(f"{key}[{i}] must be an object")
    return value


def clean_context(body: object, cid: str, now: float) -> dict:
    """The context to store for capture `cid` from a posted body {console: [{time, kind, text}],
    network: [{method, url, status, ms}], page?: {origin, url}, window_s?}; BadContext when a field
    has the wrong shape. Only those keys are kept; every url is stripped (strip_url), page.origin kept
    only as scheme://host[:port] (else None), and every URL inside a console text reduced (strip_text_urls) before the text is cut to CONSOLE_TEXT_MAX characters;
    the newest CONSOLE_LINES_MAX lines are kept."""
    if not isinstance(body, dict):
        raise BadContext("body must be a JSON object {console, network, page?, window_s?}")
    console = []
    for i, line in enumerate(_items(body, "console")):
        where = f"console[{i}]"
        kind = line.get("kind")
        if kind not in CONSOLE_KINDS:
            raise BadContext(f"{where}.kind must be one of {', '.join(CONSOLE_KINDS)}")
        console.append({"time": _string(line, "time", where), "kind": kind,
                        "text": strip_text_urls(_string(line, "text", where))[:CONSOLE_TEXT_MAX]})
    network = []
    for i, req in enumerate(_items(body, "network")):
        where = f"network[{i}]"
        status, ms = req.get("status"), req.get("ms")
        if not isinstance(status, int) or isinstance(status, bool) or not 0 <= status <= 999:
            raise BadContext(f"{where}.status must be a whole number from 0 to 999 (0 for a failed request)")
        if not _is_number(ms) or ms < 0:
            raise BadContext(f"{where}.ms must be a number of 0 or more")
        network.append({"method": _string(req, "method", where, blank=False),
                        "url": strip_url(_string(req, "url", where)), "status": status, "ms": ms})
    page = body.get("page")
    if page is not None:
        if not isinstance(page, dict):
            raise BadContext("page must be an object {origin, url}")
        origin = _string(page, "origin", "page")
        page = {"origin": origin if _ORIGIN.fullmatch(origin) else None, "url": strip_url(_string(page, "url", "page"))}
    window_s = body.get("window_s")
    if window_s is not None and (not _is_number(window_s) or window_s < 0):
        raise BadContext("window_s must be a number of 0 or more")
    return {"capture": cid, "received": utc_iso(now), "page": page, "window_s": window_s,
            "console": console[-CONSOLE_LINES_MAX:], "network": network}


def _filled(raw: dict) -> dict:
    """A capture as the API answers it: the keys a json written before them lacks, filled in place.
    `via` is read first, while a missing `source` key still tells a json stored before sources: that
    one, or one with a source path, is a watched import; any other (a null source) a paste."""
    if "via" not in raw:
        source = raw.get("source")
        raw["via"] = "watched" if "source" not in raw or (isinstance(source, str) and source) else "pasted"
    raw.setdefault("source", None)
    return raw


def _log(line: str) -> None:
    sys.stderr.write(f"captures: {line}\n")


class Watcher:
    def __init__(self, store: CaptureStore, folder: Path, interval: float = POLL_SECONDS, clock=time.time):
        self.store = store
        self.interval = interval
        self.clock = clock
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.set_folder(folder)

    def set_folder(self, folder: Path) -> None:
        """Watch `folder` from now on; only files modified after this moment are imported."""
        with self._lock:
            self.folder = Path(folder)
            self.started = self.clock()
            self._sizes: dict[str, int] = {}          # name -> size at the last look (not yet stable)
            self._handled: set[tuple[str, int]] = set()   # (name, mtime_ns) imported or passed over

    def poll_once(self) -> list[dict]:
        """One look at the folder; returns the captures it imported."""
        with self._lock:
            folder, started = self.folder, self.started
            try:
                entries = list(os.scandir(folder))
            except OSError:
                return []
            imported = []
            sizes: dict[str, int] = {}
            store = self.store.root.resolve()
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                try:
                    if not entry.is_file():
                        continue
                    st = entry.stat()
                except OSError:
                    continue
                key = (entry.name, st.st_mtime_ns)
                if st.st_mtime <= started or key in self._handled:
                    continue
                # Only a candidate's real path is resolved (one that is new and not yet handled). A store
                # file is handled at once and never resolved again; any other candidate is resolved on
                # every look until it is handled (while it is new or still growing, each poll).
                try:
                    own = Path(entry.path).resolve().is_relative_to(store)
                except (OSError, RuntimeError):
                    own = True
                if own:
                    self._handled.add(key)   # one of the store's own files: importing it would loop forever
                    continue
                if self._sizes.get(entry.name) != st.st_size:
                    sizes[entry.name] = st.st_size   # new or still growing: look again next time
                    continue
                self._handled.add(key)
                if st.st_size > MAX_BYTES:
                    _log(f"passed over {entry.name}: over {MAX_BYTES // (1024 * 1024)} MB")
                    continue
                try:
                    data = Path(entry.path).read_bytes()
                    imported.append(self.store.add(data, entry.name, st.st_mtime, source=os.path.abspath(entry.path),
                                                   via="watched"))
                except NotAnImage:
                    _log(f"passed over {entry.name}: {NOT_AN_IMAGE}")
                except OSError as exc:
                    _log(f"cannot import {entry.name}: {exc}")
            self._sizes = sizes
            return imported

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.poll_once()
            except Exception as exc:   # the watcher must outlive one bad look
                _log(f"poll failed: {type(exc).__name__}: {exc}")

    def start(self) -> "Watcher":
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="captures-watcher", daemon=True)
            self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()


_watchers: dict[Path, Watcher] = {}
_watchers_guard = threading.Lock()


def register_watcher(data_dir: Path, watcher: Watcher) -> Watcher:
    with _watchers_guard:
        _watchers[data_dir.resolve()] = watcher
    return watcher


def watcher_for(data_dir: Path | None) -> Watcher | None:
    if data_dir is None:
        return None
    with _watchers_guard:
        return _watchers.get(data_dir.resolve())


def start_watcher(data_dir: Path) -> Watcher:
    """Start watching the folder data/settings.json names (or the default) for this data folder."""
    folder = Path(settings.load(data_dir)["watch_folder"])
    return register_watcher(data_dir, Watcher(CaptureStore(data_dir), folder).start())
