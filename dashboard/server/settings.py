"""The dashboard's own settings: data/settings.json (git-ignored, this machine's).

    load(data_dir)                  {"watch_folder": "<abs path>"}, the default filled in
    unreadable(data_dir)            None, or why data/settings.json cannot be read (then every read is the defaults)
    save_watch_folder(data_dir, p)  check `p` is an existing folder, write it, return load()
    default_watch_folder()          where this OS saves screenshots: ~/Desktop on macOS, ~/Pictures/Screenshots on
                                    Windows, on Linux <xdg-user-dir PICTURES>/Screenshots if it exists, else
                                    ~/Pictures/Screenshots
    display_path(p)                 `p` with the home folder written `~`
    circle_limit(data_dir, project) {attempts, tokens_k}: the project's circle limit, or CIRCLE_LIMIT_DEFAULT
    check_circle_limits(raw)        {project: {attempts, tokens_k} | None} checked, or BadLimit
    save_circle_limits(data_dir, l) the checked limits merged into the stored ones (None: back to the default)
    doc_globs(data_dir, project)    the project's docs-index globs (`doc_globs`), or None for the defaults
    build_marks(data_dir)           {project: "YYYY-MM-DD HH:MM:SS"}: each project's last build, UTC (DASH-D2-003)
    check_build_mark(raw)           raw as a mark, None to clear, or BadMark
    save_build_mark(data_dir, p, m) store or clear one project's build mark

Two settings: the screenshot folder, and each project's circle limit (ruling R-D31): an issue is
"circling" once it has had `attempts` fix rounds (routes/issues.py fix_rounds: the rounds handed to the
user for a check) or `tokens_k` thousand main-session tokens. The file stores a
limit only for a project the user set; a project not stored has CIRCLE_LIMIT_DEFAULT. Both values
are whole numbers from 1. A stored entry that is not such a pair reads as not set.

save_watch_folder raises BadFolder for a path that is not absolute (after ~ is expanded), not an
existing folder, or the dashboard's own capture store (data/captures/) or a folder inside it (real
paths compared): the watcher would import its own copies forever. It then writes nothing. A folder that holds the store (~, say) is accepted: the
watcher reads only the files directly in its folder, never a subfolder.

A data/settings.json that exists but is not a JSON object (it does not parse, or cannot be read) is
never overwritten: every save raises Unreadable and writes nothing, since writing over it would lose
what the user wrote there by hand (doc_globs). Every read meanwhile takes the defaults, and
unreadable() says why (GET /api/settings settings_error).

doc_globs (DASH-D1-032) is read only, from {"doc_globs": {"<project>": ["docs/**/*.md", ...]}}, which the
user writes into the file by hand: a project's entry is used when it is a non-empty list of globs, each
relative (no leading `/`, no `..` folder, no backslash); any other entry reads as not set, and the
project is indexed by server/docs.py DEFAULT_GLOBS.
"""

import json
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

SETTINGS_FILE = "settings.json"
CAPTURES_DIR = "captures"   # the capture store under data/ (server/captures.py CaptureStore)
CIRCLE_LIMIT_DEFAULT = {"attempts": 3, "tokens_k": 80}
CIRCLE_KEYS = ("attempts", "tokens_k")
_write_lock = threading.Lock()   # every save reads the file, changes one setting and writes it whole


class BadFolder(ValueError):
    pass


class BadLimit(ValueError):
    pass


class BadMark(ValueError):
    pass


class Unreadable(Exception):
    """data/settings.json exists but is not a JSON object: it is never overwritten."""


def _xdg_pictures() -> Path | None:
    try:
        res = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    got = res.stdout.strip()
    return Path(got) if res.returncode == 0 and got else None


def default_watch_folder() -> Path:
    """The folder this OS saves screenshots in, the watched folder until the user sets one (DASH-D1-070):
    macOS ~/Desktop; Windows %USERPROFILE%\\Pictures\\Screenshots (where Win+PrintScreen saves them);
    Linux <xdg-user-dir PICTURES>/Screenshots when that folder exists, else ~/Pictures/Screenshots."""
    if sys.platform == "darwin":
        return Path.home() / "Desktop"
    if sys.platform == "win32":
        return Path.home() / "Pictures" / "Screenshots"
    pictures = _xdg_pictures()
    if pictures is not None and (pictures / "Screenshots").is_dir():
        return pictures / "Screenshots"
    return Path.home() / "Pictures" / "Screenshots"


_UNTIL_FIXED = "fix it by hand or remove it; until then the dashboard uses the defaults and saves nothing to it"


def _read_stored(data_dir: Path) -> dict:
    """The stored settings ({} with no file yet); Unreadable for a file that is not a JSON object."""
    path = data_dir / SETTINGS_FILE
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError) as exc:
        raise Unreadable(f"{path} cannot be read ({exc}): {_UNTIL_FIXED}") from None
    try:
        got = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise Unreadable(f"{path} is not valid JSON ({exc}): {_UNTIL_FIXED}") from None
    if not isinstance(got, dict):
        raise Unreadable(f"{path} is not a JSON object: {_UNTIL_FIXED}")
    return got


def _stored(data_dir: Path) -> dict:
    """The stored settings for a read: {} (every default) when the file cannot be read."""
    try:
        return _read_stored(data_dir)
    except Unreadable:
        return {}


def unreadable(data_dir: Path) -> str | None:
    """None, or why data/settings.json cannot be read."""
    try:
        _read_stored(data_dir)
    except Unreadable as exc:
        return str(exc)
    return None


def load(data_dir: Path) -> dict:
    folder = _stored(data_dir).get("watch_folder")
    return {"watch_folder": folder if isinstance(folder, str) and folder else str(default_watch_folder())}


def save_watch_folder(data_dir: Path, raw: str) -> dict:
    """Check and store the folder (BadFolder); Unreadable, writing nothing, when the file cannot be read."""
    folder = Path(os.path.expanduser(raw.strip()))
    if not folder.is_absolute():
        raise BadFolder("the folder must be an absolute path")
    if not folder.is_dir():
        raise BadFolder(f"no such folder: {folder}")
    real, store = folder.resolve(), (data_dir / CAPTURES_DIR).resolve()
    if real.is_relative_to(store):
        raise BadFolder(f"the dashboard keeps its own captures in {store}: choose the folder your screenshots are saved in, "
                        f"not that folder or one inside it")
    with _write_lock:
        stored = _read_stored(data_dir)
        stored["watch_folder"] = str(folder.resolve())
        _write(data_dir, stored)
    return load(data_dir)


def _write(data_dir: Path, stored: dict) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / SETTINGS_FILE
    tmp = path.with_name(SETTINGS_FILE + ".tmp")
    tmp.write_text(json.dumps(stored, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _limit_or_none(value) -> dict | None:
    """The limit `value` holds, or None when it is not {attempts, tokens_k} of whole numbers from 1."""
    if isinstance(value, dict) and set(value) == set(CIRCLE_KEYS) and all(_whole(value[k]) for k in CIRCLE_KEYS):
        return {k: value[k] for k in CIRCLE_KEYS}
    return None


def circle_limits(data_dir: Path) -> dict:
    """{project: {attempts, tokens_k}} for every project with a valid stored limit."""
    raw = _stored(data_dir).get("circle_limit")
    if not isinstance(raw, dict):
        return {}
    return {name: limit for name, value in raw.items() if (limit := _limit_or_none(value)) is not None}


def circle_limit(data_dir: Path, project: str) -> dict:
    return circle_limits(data_dir).get(project) or dict(CIRCLE_LIMIT_DEFAULT)


def check_circle_limits(raw) -> dict:
    """`raw` as {project: {attempts, tokens_k} | None}; BadLimit naming the first entry that is not one."""
    if not isinstance(raw, dict):
        raise BadLimit('circle_limit must be {"<project>": {"attempts": n, "tokens_k": n} | null}')
    out = {}
    for name, value in raw.items():
        limit = None if value is None else _limit_or_none(value)
        if value is not None and limit is None:
            raise BadLimit(f"circle_limit {name}: give {{attempts, tokens_k}}, each a whole number from 1, "
                           f"or null for the default")
        out[name] = limit
    return out


def save_circle_limits(data_dir: Path, limits: dict) -> dict:
    """Merge checked `limits` into the stored ones (a None removes the project's own limit); returns
    circle_limits(). Unreadable, writing nothing, when the file cannot be read."""
    with _write_lock:
        stored = _read_stored(data_dir)
        current = stored.get("circle_limit") if isinstance(stored.get("circle_limit"), dict) else {}
        for name, limit in limits.items():
            if limit is None:
                current.pop(name, None)
            else:
                current[name] = limit
        stored["circle_limit"] = current
        _write(data_dir, stored)
    return circle_limits(data_dir)


BUILD_MARK_FORMAT = "%Y-%m-%d %H:%M:%S"   # the brain's own UTC ticket stamps, so they compare as text


def _mark_or_none(value) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        datetime.strptime(value, BUILD_MARK_FORMAT)
    except ValueError:
        return None
    return value


def build_marks(data_dir: Path) -> dict:
    """{project: "YYYY-MM-DD HH:MM:SS" UTC}: when each project's last build was made, for its devlog
    (DASH-D2-003). A stored entry that is not such a time reads as not set."""
    raw = _stored(data_dir).get("build_mark")
    if not isinstance(raw, dict):
        return {}
    return {name: mark for name, value in raw.items() if (mark := _mark_or_none(value)) is not None}


def check_build_mark(raw) -> str | None:
    """`raw` as a stored mark (None clears it); BadMark when it is not "YYYY-MM-DD HH:MM:SS"."""
    if raw is None:
        return None
    mark = _mark_or_none(raw)
    if mark is None:
        raise BadMark('the build time must be "YYYY-MM-DD HH:MM:SS" in UTC, or null to clear it')
    return mark


def save_build_mark(data_dir: Path, project: str, mark: str | None) -> dict:
    """Store (or, None, clear) one project's build mark; returns build_marks(). Unreadable, writing
    nothing, when the file cannot be read."""
    with _write_lock:
        stored = _read_stored(data_dir)
        current = stored.get("build_mark") if isinstance(stored.get("build_mark"), dict) else {}
        if mark is None:
            current.pop(project, None)
        else:
            current[project] = mark
        stored["build_mark"] = current
        _write(data_dir, stored)
    return build_marks(data_dir)


def display_path(path: str) -> str:
    home = str(Path.home())
    return "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path


def _glob_ok(glob) -> bool:
    return (isinstance(glob, str) and glob.strip() == glob and glob != "" and not glob.startswith("/")
            and "\\" not in glob and ".." not in glob.split("/") and "\0" not in glob)


def doc_globs(data_dir: Path | None, project: str) -> list[str] | None:
    """The project's own docs-index globs from data/settings.json, or None when it has none (or a bad entry)."""
    if data_dir is None:
        return None
    raw = _stored(data_dir).get("doc_globs")
    value = raw.get(project) if isinstance(raw, dict) else None
    if isinstance(value, list) and value and all(_glob_ok(g) for g in value):
        return list(value)
    return None
