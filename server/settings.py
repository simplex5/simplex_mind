"""The dashboard's own settings: data/settings.json (git-ignored, this machine's).

    load(data_dir)                  {"watch_folder": "<abs path>"}, the default filled in
    save_watch_folder(data_dir, p)  check `p` is an existing folder, write it, return load()
    default_watch_folder()          <xdg-user-dir PICTURES>/Screenshots if it exists, else ~/Pictures/Screenshots
    display_path(p)                 `p` with the home folder written `~`

Only the screenshot folder is a setting today. save_watch_folder raises BadFolder for a path that
is not absolute (after ~ is expanded), not an existing folder, or the dashboard's own capture store
(data/captures/) or a folder inside it (real paths compared): the watcher would import its own
copies forever. It then writes nothing. A folder that holds the store (~, say) is accepted: the
watcher reads only the files directly in its folder, never a subfolder.
"""

import json
import os
import subprocess
from pathlib import Path

SETTINGS_FILE = "settings.json"
CAPTURES_DIR = "captures"   # the capture store under data/ (server/captures.py CaptureStore)


class BadFolder(ValueError):
    pass


def _xdg_pictures() -> Path | None:
    try:
        res = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    got = res.stdout.strip()
    return Path(got) if res.returncode == 0 and got else None


def default_watch_folder() -> Path:
    pictures = _xdg_pictures()
    if pictures is not None and (pictures / "Screenshots").is_dir():
        return pictures / "Screenshots"
    return Path.home() / "Pictures" / "Screenshots"


def _stored(data_dir: Path) -> dict:
    try:
        got = json.loads((data_dir / SETTINGS_FILE).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return got if isinstance(got, dict) else {}


def load(data_dir: Path) -> dict:
    folder = _stored(data_dir).get("watch_folder")
    return {"watch_folder": folder if isinstance(folder, str) and folder else str(default_watch_folder())}


def save_watch_folder(data_dir: Path, raw: str) -> dict:
    folder = Path(os.path.expanduser(raw.strip()))
    if not folder.is_absolute():
        raise BadFolder("the folder must be an absolute path")
    if not folder.is_dir():
        raise BadFolder(f"no such folder: {folder}")
    real, store = folder.resolve(), (data_dir / CAPTURES_DIR).resolve()
    if real.is_relative_to(store):
        raise BadFolder(f"the dashboard keeps its own captures in {store}: choose the folder your screenshots are saved in, "
                        f"not that folder or one inside it")
    stored = _stored(data_dir)
    stored["watch_folder"] = str(folder.resolve())
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / SETTINGS_FILE
    tmp = path.with_name(SETTINGS_FILE + ".tmp")
    tmp.write_text(json.dumps(stored, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return load(data_dir)


def display_path(path: str) -> str:
    home = str(Path.home())
    return "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path
