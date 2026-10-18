"""Board filter profiles (DASH-D1-065, ruling R-D49): saved, named Board views, kept in data/board-profiles.json.

    GET    /api/board-profiles       {profiles: [Profile]} sorted by name case-blind, + error when the file is unreadable
    POST   /api/board-profiles       body {name, query, project?} -> Profile (201)
    PATCH  /api/board-profiles/:id   body any of {name, query, project} -> Profile
    DELETE /api/board-profiles/:id   -> Profile (the one removed)

Profile = {id, name, query, project}: `query` is the Board's query string as saved (its filter and sort keys,
never `ticket`, the open item), `project` the Project selection saved with it, or null.

- Every write passes the Origin check and needs the token, like every /api route (server/app.py).
- name is trimmed, 1 to NAME_MAX characters, and unique case-blind among the profiles (400 otherwise; a
  rename may change the case of its own name). query is a string of at most QUERY_MAX bytes (UTF-8) that
  names no `ticket` key (400 otherwise). project is a non-empty string or null; it is not checked
  against projects.yaml, so a profile outlives a project's registration. At most PROFILES_MAX profiles
  (a POST beyond is 400). An unknown body key is 400; an id that names no profile is 404.
- The file is a JSON array of profiles, written whole through a temp file beside it and a rename
  (reviewed.write_atomic), under one lock, so two saves never lose one. A file that is not such an
  array (it does not parse, cannot be read, or holds an entry that is not a profile) is never
  overwritten: GET answers {profiles: [], error: <why>} and every write is 409 with the same reason,
  writing nothing.
"""

import json
import re
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl

from server import reviewed as atomic
from server.app import Request, register
from server.routes.common import Fail, answers

PROFILES_FILE = "board-profiles.json"
NAME_MAX = 60          # characters a profile's name may hold
QUERY_MAX = 4096       # bytes a profile's query may hold
PROFILES_MAX = 200     # profiles the file may hold
PROFILE_ID_RE = re.compile(r"bp\d{8}T\d{6}-[0-9a-f]{6}", re.ASCII)
KEYS = ("id", "name", "query", "project")
CREATE_KEYS = {"name", "query", "project"}
PATCH_KEYS = {"name", "query", "project"}
_lock = threading.Lock()   # every write reads the file, changes one profile and writes it whole

_UNTIL_FIXED = "fix it by hand or remove it; until then the Board saves no profile to it"


class Unreadable(Exception):
    """data/board-profiles.json exists but is not a JSON array of profiles: it is never overwritten."""


def _data_dir(req: Request) -> Path:
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    return req.data_dir


def _is_profile(got) -> bool:
    return (isinstance(got, dict) and set(got) == set(KEYS) and isinstance(got["id"], str) and PROFILE_ID_RE.fullmatch(got["id"]) is not None
            and isinstance(got["name"], str) and isinstance(got["query"], str)
            and (got["project"] is None or isinstance(got["project"], str)))


def _read(data_dir: Path) -> list[dict]:
    """The stored profiles ([] with no file yet); Unreadable for a file that is not an array of profiles."""
    path = data_dir / PROFILES_FILE
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as exc:
        raise Unreadable(f"{path} cannot be read ({exc}): {_UNTIL_FIXED}") from None
    try:
        got = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise Unreadable(f"{path} is not valid JSON ({exc}): {_UNTIL_FIXED}") from None
    if not isinstance(got, list) or not all(_is_profile(p) for p in got):
        raise Unreadable(f"{path} is not a list of Board profiles: {_UNTIL_FIXED}")
    return got


def _write(data_dir: Path, profiles: list[dict]) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    atomic.write_atomic(data_dir / PROFILES_FILE, json.dumps(profiles, indent=1, ensure_ascii=False) + "\n", 0o600)


def _sorted(profiles: list[dict]) -> list[dict]:
    return sorted(profiles, key=lambda p: (p["name"].casefold(), p["id"]))


def _new_id() -> str:
    return "bp" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(3)


def _body(body, allowed: set) -> dict:
    if not isinstance(body, dict):
        raise Fail(400, "body must be a JSON object")
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise Fail(400, f"unknown field(s): {', '.join(unknown)}")
    return body


def _name(raw) -> str:
    if not isinstance(raw, str):
        raise Fail(400, "name must be a string")
    name = raw.strip()
    if not name:
        raise Fail(400, "name must not be blank")
    if len(name) > NAME_MAX:
        raise Fail(400, f"name is {len(name)} characters: a profile's name holds at most {NAME_MAX}")
    return name


def _query(raw) -> str:
    if not isinstance(raw, str):
        raise Fail(400, "query must be a string")
    size = len(raw.encode("utf-8"))
    if size > QUERY_MAX:
        raise Fail(400, f"query is {size} bytes: a profile's query holds at most {QUERY_MAX}")
    if any(key == "ticket" for key, _ in parse_qsl(raw.lstrip("?"), keep_blank_values=True)):
        raise Fail(400, "query must not name ticket: the open item is not part of a profile")
    return raw


def _project(raw) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw:
        raise Fail(400, "project must be a project's name or null")
    return raw


def _unique(profiles: list[dict], name: str, own_id: str | None = None) -> None:
    taken = next((p for p in profiles if p["name"].casefold() == name.casefold() and p["id"] != own_id), None)
    if taken is not None:
        raise Fail(400, f"a profile named {taken['name']} exists already")


def _stored(data_dir: Path) -> list[dict]:
    """The profiles for a write: 409, writing nothing, when the file cannot be read."""
    try:
        return _read(data_dir)
    except Unreadable as exc:
        raise Fail(409, str(exc)) from None


def _index(profiles: list[dict], profile_id: str) -> int:
    for i, p in enumerate(profiles):
        if p["id"] == profile_id:
            return i
    raise Fail(404, f"no profile {profile_id}")


@answers
def list_profiles(req: Request) -> tuple[int, dict]:
    try:
        return 200, {"profiles": _sorted(_read(_data_dir(req)))}
    except Unreadable as exc:
        return 200, {"profiles": [], "error": str(exc)}


@answers
def create_profile(req: Request) -> tuple[int, dict]:
    body = _body(req.body, CREATE_KEYS)
    name, query, project = _name(body.get("name")), _query(body.get("query")), _project(body.get("project"))
    data_dir = _data_dir(req)
    with _lock:
        profiles = _stored(data_dir)
        _unique(profiles, name)
        if len(profiles) >= PROFILES_MAX:
            raise Fail(400, f"there are {len(profiles)} profiles already: the Board keeps at most {PROFILES_MAX}")
        profile = {"id": _new_id(), "name": name, "query": query, "project": project}
        while any(p["id"] == profile["id"] for p in profiles):   # 24 random bits within one second: not expected
            profile["id"] = _new_id()
        _write(data_dir, [*profiles, profile])
    return 201, profile


@answers
def patch_profile(req: Request) -> tuple[int, dict]:
    profile_id = req.params["id"]
    body = _body(req.body, PATCH_KEYS)
    if not body:
        raise Fail(400, "body must name at least one of name, query, project")
    changes = {}
    if "name" in body:
        changes["name"] = _name(body["name"])
    if "query" in body:
        changes["query"] = _query(body["query"])
    if "project" in body:
        changes["project"] = _project(body["project"])
    data_dir = _data_dir(req)
    with _lock:
        profiles = _stored(data_dir)
        i = _index(profiles, profile_id)
        if "name" in changes:
            _unique(profiles, changes["name"], profile_id)
        profile = {**profiles[i], **changes}
        profiles[i] = profile
        _write(data_dir, profiles)
    return 200, profile


@answers
def delete_profile(req: Request) -> tuple[int, dict]:
    profile_id = req.params["id"]
    data_dir = _data_dir(req)
    with _lock:
        profiles = _stored(data_dir)
        profile = profiles.pop(_index(profiles, profile_id))
        _write(data_dir, profiles)
    return 200, profile


register("GET", "/api/board-profiles", list_profiles)
register("POST", "/api/board-profiles", create_profile)
register("PATCH", "/api/board-profiles/:id", patch_profile)
register("DELETE", "/api/board-profiles/:id", delete_profile)
