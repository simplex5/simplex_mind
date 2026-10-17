"""Screenshot captures: this machine's inbox of images, and the poller that fills it from a folder.

    image_info(data)              (ext, content_type, w, h) of a PNG, JPEG or WebP, or None
    CaptureStore(data_dir)        <data>/captures/: add(), list(), get(), set_issue(), image()
    Watcher(store, folder)        polls `folder`; poll_once() is one look, start() a daemon thread
    start_watcher(data_dir)       the server's watcher over the folder data/settings.json names
    watcher_for(data_dir)         the watcher start_watcher() made for that data folder, or None

- A capture is two files in the dashboard's git-ignored data/captures/ (ruling R-D16, memory
  #380): the image `<id>.<ext>` and `<id>.json` holding {id, name, path, w, h, time, issue}, where
  path is the stored copy's absolute path and time its UTC time (ISO 8601, `...Z`): a watched
  file's modification time, an upload's arrival. The json is written last, so a capture is listed
  only once its image is complete. Captures are per machine; an issue gives them a project.
- The type is read from the bytes (PNG signature + IHDR, JPEG SOI + its SOF marker, WebP RIFF +
  its VP8/VP8L/VP8X header), never from a file name, and so is the size.
- The watcher looks at the folder every 2 s and imports only files modified after its watch
  started (a restart or a new folder starts it again), so the folder's history never floods the
  inbox. A file is imported once its size has been the same on two looks in a row: one still being
  written waits. It copies the file and never moves or deletes the original. A file that is not an
  image, or over MAX_BYTES, is passed over with one line on stderr. A file whose real path is inside
  the store itself is never imported (settings.py refuses such a folder; this is the second guard),
  so the watcher can never import its own copies.
"""

import json
import os
import re
import struct
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from server import settings

MAX_BYTES = 25 * 1024 * 1024   # the largest image an upload or the watcher takes
POLL_SECONDS = 2.0
ID_RE = re.compile(r"c[0-9a-f]{12}", re.ASCII)
CONTENT_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
NOT_AN_IMAGE = "not a PNG, JPEG or WebP image"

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


_issue_lock = threading.Lock()   # set_issue reads then rewrites one json; the server is threaded


class CaptureStore:
    def __init__(self, data_dir: Path):
        self.root = data_dir / settings.CAPTURES_DIR

    def add(self, data: bytes, name: str, ts: float) -> dict:
        """Store `data` as a new capture named `name` at time `ts`; NotAnImage when it is not one."""
        info = image_info(data)
        if info is None:
            raise NotAnImage(NOT_AN_IMAGE)
        ext, _, w, h = info
        self.root.mkdir(parents=True, exist_ok=True)
        cid = "c" + uuid.uuid4().hex[:12]
        image = self.root / f"{cid}.{ext}"
        _write_atomic(image, data)
        capture = {"id": cid, "name": name, "path": str(image.resolve()), "w": w, "h": h,
                   "time": utc_iso(ts), "issue": None}
        _write_atomic(self.root / f"{cid}.json", (json.dumps(capture, ensure_ascii=False) + "\n").encode("utf-8"))
        return capture

    def _read(self, file: Path) -> dict | None:
        try:
            got = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        return got if isinstance(got, dict) and got.get("id") == file.stem else None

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

    def set_issue(self, cid: str, issue: str | None) -> dict | None:
        """Set (or clear, with None) the capture's issue id; None when there is no such capture."""
        with _issue_lock:
            capture = self.get(cid)
            if capture is None:
                return None
            capture["issue"] = issue
            _write_atomic(self.root / f"{cid}.json", (json.dumps(capture, ensure_ascii=False) + "\n").encode("utf-8"))
            return capture

    def image(self, cid: str) -> tuple[bytes, str] | None:
        """(bytes, content type) of the stored image, or None."""
        capture = self.get(cid)
        if capture is None:
            return None
        for ext, ctype in CONTENT_TYPES.items():
            file = self.root / f"{cid}.{ext}"
            if file.is_file():
                return file.read_bytes(), ctype
        return None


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
                # Only a candidate's real path is resolved, and only once: a store file is then handled.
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
                    imported.append(self.store.add(data, entry.name, st.st_mtime))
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
