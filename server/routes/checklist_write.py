"""The checklist runner's routes: marks in progress, and Send back (the one file the dashboard writes).

    GET  /api/checklists/:project/:date/:name/marks     {marks: {stepId: {state, seen, fp, issue?}} | null, sha256, saved_at}
    PUT  /api/checklists/:project/:date/:name/marks     body {marks: {stepId: {state, seen, fp, issue?}}, sha256, saved_at}
                                                        -> the same
    POST /api/checklists/:project/:date/:name/reviewed  body {text, overwrite, sha256}
                                                        -> {path_abs, path_rel, line_for_claude}

- :name is the checklist itself (`*-manual-tests.md`), resolved by paths.resolve_checklist like
  the read route: 403 {"error": "path refused"} for anything outside the testing tree or a
  `_reviewed.md` name, 404 for a missing file or project.
- Marks are this repo's own state, never beside the checklist (CLAUDE.md.ref, Rules of the data
  3): data/marks/<project>/<date>/<name>.json, holding {sha256, saved_at, marks: {stepId: {state:
  pass|fail|null, seen, fp}}} and written atomically. saved_at is the browser's time of the
  change the marks hold (ms since the epoch); the browser compares it with a draft it kept for a
  save that may not have landed, and takes the newer. fp is the fingerprint of the step's own text
  the mark was made on, sha256 the checklist's; the browser applies a mark only to a step with
  the same fingerprint (ruling R-D10, memory #373). issue is the ticket id of the issue logged
  from a failed step (DASH-D1-009): kept only when given, a ticket-id-shaped string (TICKET_ID_RE,
  400 otherwise; null is no link). It is never written into the reviewed twin (R-D6), which holds
  the original with marks only. GET answers marks null when no marks file
  exists yet, so the browser can take the marks from a reviewed twin instead. A PUT whose
  saved_at is older than the stored one gets 409 {"error": "newer marks already saved",
  "saved_at"} and changes nothing (two saves crossed on the threaded server); the check and the
  write run under one lock per marks file.
- A completed checklist is shown from its returned twin: its marks file is never read or
  written (403 for GET and PUT), and is left where it is.
- Send back writes `<stem>_reviewed.md` beside the original (paths.reviewed_twin), only when the
  text is the original with marks only (reviewed.marks_only): otherwise 422 {"error": "reviewed
  text is not the checklist with marks"}. sha256 is the checklist's SHA-256 as the page loaded it
  (the file route's sha256); when the file on disk has changed since, 409 {"error": "checklist
  changed on disk", "sha256": <now>} comes first. An existing twin needs overwrite true, else 409
  {"error": "reviewed twin exists", "path_rel"}; without overwrite the twin is created exclusively
  (reviewed.write_atomic exclusive), so of two Send backs racing for a new twin the second also
  gets that 409 instead of replacing the first. A completed checklist is read only: 403 for
  Send back. Nothing else is written and no git command is run.
"""

import hashlib
import json
import re
import threading
from pathlib import Path

from server import paths, reviewed
from server.app import Request, register
from server.routes.checklists import path_rel
from server.routes.common import Fail, answers, fresh_resolver

MARK_STATES = ("pass", "fail", None)
READ_ONLY = "a completed checklist is read only"
NOT_MARKS_ONLY = "reviewed text is not the checklist with marks"
CHANGED_ON_DISK = "checklist changed on disk"
NEWER_SAVED = "newer marks already saved"
SHA256_RE = re.compile(r"[0-9a-f]{64}")
# A brain ticket id: PREFIX-MACHINE-NNN (DASH-D1-009), or PREFIX-NNN from before machine ids.
TICKET_ID_RE = re.compile(r"[A-Z][A-Z0-9]{0,15}-(?:[A-Z0-9]{1,8}-)?[0-9]{1,9}", re.ASCII)
MARK_SHAPE = ('{"state": "pass" | "fail" | null, "seen": "...", "fp": "<step fingerprint>", '
              '"issue"?: "<ticket id>" | null}')


def _original(req: Request) -> tuple[dict, Path, bool]:
    """(project, the checklist file, whether it is completed) for the URL's project/date/name."""
    p = req.params
    fresh_resolver()
    try:
        project = paths.project_config(p["project"])
        if p["name"].endswith("_reviewed.md"):
            raise paths.PathRefused("path refused")
        file = paths.resolve_checklist(p["project"], p["date"], p["name"])
    except paths.UnknownProject as exc:
        raise Fail(404, str(exc)) from None
    except paths.PathRefused:
        raise Fail(403, "path refused") from None
    except FileNotFoundError as exc:
        raise Fail(404, str(exc)) from None
    return project, file, paths.is_completed(project["name"], p["date"], file)


def _marks_file(req: Request, project: dict) -> Path:
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    root = (req.data_dir / "marks").resolve()
    file = root / project["name"] / req.params["date"] / (req.params["name"] + ".json")
    if not file.resolve().is_relative_to(root):
        raise Fail(403, "path refused")
    return file


def _clean_marks(body) -> tuple[dict, str, int]:
    get = body.get if isinstance(body, dict) else (lambda _key: None)
    raw, sha, saved_at = get("marks"), get("sha256"), get("saved_at")
    if not isinstance(raw, dict) or not isinstance(sha, str) or not SHA256_RE.fullmatch(sha) \
            or not isinstance(saved_at, int) or isinstance(saved_at, bool) or saved_at < 0:
        raise Fail(400, f'body must be {{"marks": {{stepId: {MARK_SHAPE}}}, "sha256": "<checklist sha256>", '
                        f'"saved_at": <ms since the epoch>}}')
    marks = {}
    for step, mark in raw.items():
        if not isinstance(mark, dict) or mark.get("state") not in MARK_STATES \
                or not isinstance(mark.get("seen", ""), str) or not isinstance(mark.get("fp"), str) or not mark["fp"]:
            raise Fail(400, f"mark {step!r} must be {MARK_SHAPE}")
        issue = mark.get("issue")
        if issue is not None and not (isinstance(issue, str) and TICKET_ID_RE.fullmatch(issue)):
            raise Fail(400, f"mark {step!r}: issue must be a ticket id (e.g. DASH-D1-009) or null")
        marks[step] = {"state": mark.get("state"), "seen": mark.get("seen", ""), "fp": mark["fp"]}
        if issue is not None:
            marks[step]["issue"] = issue
    return marks, sha, saved_at


@answers
def get_marks(req: Request) -> tuple[int, dict]:
    project, _, completed = _original(req)
    if completed:
        raise Fail(403, READ_ONLY)
    file = _marks_file(req, project)
    if not file.is_file():
        return 200, {"marks": None, "sha256": None, "saved_at": None}
    try:
        stored = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Fail(500, f"marks file unreadable: {exc}") from None
    if isinstance(stored, dict) and isinstance(stored.get("marks"), dict):
        return 200, {"marks": stored["marks"], "sha256": stored.get("sha256"), "saved_at": stored.get("saved_at")}
    # a file from before fingerprints: its marks carry no fp, so the browser drops them all
    return 200, {"marks": stored if isinstance(stored, dict) else {}, "sha256": None, "saved_at": None}


_locks: dict[Path, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(file: Path) -> threading.Lock:
    """One lock per marks file: the server is threaded, and a save reads the stored saved_at first."""
    with _locks_guard:
        return _locks.setdefault(file, threading.Lock())


def _stored_saved_at(file: Path):
    try:
        stored = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    got = stored.get("saved_at") if isinstance(stored, dict) else None
    return got if isinstance(got, int) and not isinstance(got, bool) else None


@answers
def put_marks(req: Request) -> tuple[int, dict]:
    marks, sha, saved_at = _clean_marks(req.body)
    project, _, completed = _original(req)
    if completed:
        raise Fail(403, READ_ONLY)
    file = _marks_file(req, project)
    file.parent.mkdir(parents=True, exist_ok=True)
    with _lock_for(file):
        # Two saves can cross on the way here; the marks of the older change never overwrite newer ones.
        newer = _stored_saved_at(file)
        if newer is not None and saved_at < newer:
            return 409, {"error": NEWER_SAVED, "saved_at": newer}
        stored = {"sha256": sha, "saved_at": saved_at, "marks": marks}
        reviewed.write_atomic(file, json.dumps(stored, ensure_ascii=False, indent=1) + "\n", 0o600)
    return 200, stored


@answers
def post_reviewed(req: Request) -> tuple[int, dict]:
    body = req.body
    if not isinstance(body, dict) or not isinstance(body.get("text"), str) \
            or not isinstance(body.get("overwrite", False), bool) or not isinstance(body.get("sha256"), str):
        raise Fail(400, 'body must be {"text": "...", "overwrite": true | false, "sha256": "<checklist sha256>"}')
    project, file, completed = _original(req)
    if completed:
        raise Fail(403, READ_ONLY)
    data = file.read_bytes()
    now = hashlib.sha256(data).hexdigest()
    if body["sha256"] != now:
        return 409, {"error": CHANGED_ON_DISK, "sha256": now}
    try:
        original = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Fail(422, "the checklist is not UTF-8 text") from None
    if not reviewed.marks_only(original, body["text"]):
        raise Fail(422, NOT_MARKS_ONLY)
    try:
        twin = paths.reviewed_twin(project["name"], file)
    except paths.PathRefused:
        raise Fail(403, "path refused") from None
    rel = path_rel(twin, Path(project["path"]).resolve())
    overwrite = body.get("overwrite", False)
    if twin.exists() and not overwrite:
        return 409, {"error": "reviewed twin exists", "path_rel": rel}
    try:
        # Without overwrite the twin is created exclusively: two Send backs that both passed the
        # check above race here, and the loser gets the same 409 instead of replacing the winner.
        reviewed.write_atomic(twin, body["text"], file.stat().st_mode & 0o777, exclusive=not overwrite)
    except FileExistsError:
        return 409, {"error": "reviewed twin exists", "path_rel": rel}
    return 200, {"path_abs": str(twin), "path_rel": rel, "line_for_claude": f"reviewed: {twin}"}


register("GET", "/api/checklists/:project/:date/:name/marks", get_marks)
register("PUT", "/api/checklists/:project/:date/:name/marks", put_marks)
register("POST", "/api/checklists/:project/:date/:name/reviewed", post_reviewed)
