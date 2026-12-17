"""Hermes's home folder, found the way Hermes finds it (SIMP-D1-250).

The one lookup of the folder that holds Hermes's config.yaml and state.db; the
bridge, doctor's Hermes checks and conversation/hermes_ingest.py all use it.
Hermes v0.22.7 (hermes_constants.get_process_hermes_home): `HERMES_HOME`,
stripped, with variables and then `~` expanded; else the platform default,
`%LOCALAPPDATA%\\hermes` (stripped; `~/AppData/Local` when unset) on win32 and
`~/.hermes` elsewhere, each with `HERMES_DATA_DIR_SUFFIX` appended as it is.
Hermes's in-process override never reaches a hook: a hook process sees only
the environment Hermes hands it.

Never raises. A `HERMES_HOME` whose `~` cannot be expanded (an unknown
`~user`; Path.expanduser raised there) gives the platform default, and
hermes_home_status() says why, for a doctor line; Hermes itself keeps such a
value as a folder named `~user` under its working folder. A value that expands
to a relative path is returned as it is, as Hermes uses it (a hook runs in
Hermes's working folder), with the reason too: anything run elsewhere reads
another folder.
Standard library only, no state: it loads as `hermes_home` (the bridge, the
ingest) and as `hermes_bridge.hermes_home` (doctor).
"""
import os
import sys
from pathlib import Path


def _user_home() -> Path:
    """The user's home folder; os.path.expanduser never raises (Path.home can)."""
    return Path(os.path.expanduser("~"))


def platform_default(platform=None) -> Path:
    """Hermes's home when HERMES_HOME is not set (_platform_default_hermes_home).
    `platform` defaults to sys.platform (a test passes "win32")."""
    platform = sys.platform if platform is None else platform
    suffix = os.environ.get("HERMES_DATA_DIR_SUFFIX", "")
    if platform == "win32":
        local_appdata = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local_appdata) if local_appdata else _user_home() / "AppData" / "Local"
        return base / ("hermes" + suffix)
    return _user_home() / (".hermes" + suffix)


def hermes_home_status(platform=None) -> tuple:
    """(Hermes's home, problem): problem is "" when the folder is surely the one
    Hermes uses, else why not: a `~` that cannot be expanded (the folder is then
    the platform default) or a relative folder (returned as it is)."""
    try:
        value = os.environ.get("HERMES_HOME", "").strip()
        if not value:
            return platform_default(platform), ""
        expanded = os.path.expanduser(os.path.expandvars(value))
        if expanded.startswith("~"):
            return platform_default(platform), (f"HERMES_HOME={value!r} names a home folder that cannot be "
                                                "found, so the platform default is used")
        if not Path(expanded).is_absolute():
            return Path(expanded), (f"HERMES_HOME={value!r} is not an absolute folder: Hermes reads it in "
                                    "its own working folder")
        return Path(expanded), ""
    except Exception as e:   # never raises: the default, with the reason
        try:
            return platform_default(platform), f"HERMES_HOME could not be read ({type(e).__name__})"
        except Exception:
            return Path(".hermes"), f"no home folder could be found ({type(e).__name__})"


def hermes_home(platform=None) -> Path:
    """Hermes's home folder (hermes_home_status without the reason). Never raises."""
    return hermes_home_status(platform)[0]
