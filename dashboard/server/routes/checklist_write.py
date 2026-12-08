"""The checklist runner's routes: marks in progress, and Send back (the one file the dashboard writes).

    GET  /api/checklists/:project/:date/:name/marks     {marks: {stepId: {state, seen, fp, issue?, finding?, saved_at}} | null,
                                                         sha256, saved_at}
    PUT  /api/checklists/:project/:date/:name/marks     body {marks: {stepId: {state, seen, fp, issue?, finding?, saved_at?}}, sha256,
                                                              saved_at, merge?}
                                                        -> the marks file as stored
    POST /api/checklists/:project/:date/:name/reviewed  body {text, overwrite, sha256}
                                                        -> {path_abs, path_rel, line_for_claude}
    POST /api/checklists/:project/:date/:name/finding   body {step, ticket, title, expected, actual, capture}
                                                        -> {ticket, seq, warning, capture} (201)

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
  400 otherwise; null is no link). finding is the number of the finding Add finding added to that
  ticket (DASH-D1-009 F29, ruling R-D51): kept only when given, an int of 1 or more (400 otherwise,
  and 400 without an issue beside it; null is none). A mark with issue and no finding is an issue
  logged before F29. Neither is ever written into the reviewed twin (R-D6), which holds
  the original with marks only. GET answers marks null when no marks file
  exists yet, so the browser can take the marks from a reviewed twin instead.
- Each mark has its own saved_at, the time of the change to that step (DASH-D1-010), so two
  writers of one checklist (two runner tabs, the runner and Verify's Passes now) can be merged
  step by step; the file's saved_at is its newest. A mark sent without one takes the body's. A
  file written before per-step times reads as the file's saved_at for every step: GET fills it in
  the answer only, and the file is never rewritten just to add it.
- PUT with merge true sends only the steps the writer changed. Under the file's lock each sent
  mark is laid over the stored marks when it is no older than the stored mark of that step (equal
  is allowed, a save sent again); an older one is left out and the stored one kept, with no
  error. Every other stored mark is kept as it is, and the file's saved_at is the newest of the
  stored and sent times. The answer is the whole file as stored, so the writer sees what won.
- PUT without merge replaces the whole map: one whose saved_at is older than the stored one gets
  409 {"error": "newer marks already saved", "saved_at"} and changes nothing (two saves crossed
  on the threaded server). The check and the write of either kind run under one lock per marks
  file.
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
- Add finding (DASH-D1-009 F29, ruling R-D51; the user's decision, memory #447): a failed step's
  issue is a finding on the ticket the step refers to, never a new ticket. The checklist resolves as
  above (403, 404; a completed one is read only, 403). Every body key is required: step a step id of
  the checklist (checklist_steps.steps), ticket one of its own tickets (routes/checklists.py
  own_tickets: the ids its title names, then the tickets that record it, less done, won't-fix and
  merged ones; 400 naming them otherwise),
  title, expected and actual text (the step's title, its Pass lines, what the user saw), capture a
  capture id under data/captures/ or null (400 when there is no such capture; 409 {"error": "capture
  is attached to <ticket id>"} when another issue holds it, routes/issues.py check_free). A ticket
  whose prefix names no project with a tickets.db is 404. The text, one paragraph (line breaks made
  spaces, nothing dropped; a blank part reads "none"):
      Checklist <file name>, step <id> failed: <title>. Saw: <actual>. Expected: <expected>. Screenshot: <capture name or none>.
  goes to ticket_db.add_finding(ticket, text, found_by "user", target <the ticket's project>), the one
  brain write (CLAUDE.md.ref rule 1). Its refusal (a closed ticket is no candidate, so this is a
  ticket closed in between, or another refusal) is 409 with the brain's own text, and nothing is
  written; its warning (a parked ticket) is the answer's `warning`,
  else null. Then the capture is linked to the ticket as that finding's screenshot (captures.set_issue
  with the finding's number, ruling R-D52: its json holds `finding`, so the Issues relink never clears
  it and Verify's After suggestion never offers it; the ticket's other captures keep their links). A
  refused finding links nothing. The marks are not written here: the browser saves the step's mark
  with issue and finding as any change.
"""

import hashlib
import json
import re
import threading
from pathlib import Path

from server import captures, checklist_steps, paths, reviewed
from server.app import Request, register
from server.routes.checklists import as_registered, decode_exact, own_tickets, path_rel, recorded_checklists
from server.routes.common import Fail, answers, fresh_resolver, has_tickets_db, ticket_db
from server.routes.issues import check_free

MARK_STATES = ("pass", "fail", None)
READ_ONLY = "a completed checklist is read only"
NOT_MARKS_ONLY = "reviewed text is not the checklist with marks"
CHANGED_ON_DISK = "checklist changed on disk"
NEWER_SAVED = "newer marks already saved"
SHA256_RE = re.compile(r"[0-9a-f]{64}")
# A brain ticket id: PREFIX-MACHINE-NNN (DASH-D1-009), or PREFIX-NNN from before machine ids.
TICKET_ID_RE = re.compile(r"[A-Z][A-Z0-9]{0,15}-(?:[A-Z0-9]{1,8}-)?[0-9]{1,9}", re.ASCII)
MARK_SHAPE = ('{"state": "pass" | "fail" | null, "seen": "...", "fp": "<step fingerprint>", '
              '"issue"?: "<ticket id>" | null, "finding"?: <finding number> | null, "saved_at"?: <ms since the epoch>}')
FINDING_KEYS = ("step", "ticket", "title", "expected", "actual", "capture")
FINDING_SHAPE = ('body must be {"step": "<step id>", "ticket": "<ticket id>", "title": "...", "expected": "...", '
                 '"actual": "...", "capture": "<capture id>" | null}')
NO_TICKET = "this checklist names no ticket to add the finding to"


def _ms(value) -> bool:
    """A time in ms since the epoch as JSON gives it: an int, not a bool, not negative."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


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


def _clean_marks(body) -> tuple[dict, str, int, bool]:
    get = body.get if isinstance(body, dict) else (lambda _key: None)
    raw, sha, saved_at, merge = get("marks"), get("sha256"), get("saved_at"), get("merge")
    if not isinstance(raw, dict) or not isinstance(sha, str) or not SHA256_RE.fullmatch(sha) \
            or not _ms(saved_at) or not isinstance(merge, (bool, type(None))):
        raise Fail(400, f'body must be {{"marks": {{stepId: {MARK_SHAPE}}}, "sha256": "<checklist sha256>", '
                        f'"saved_at": <ms since the epoch>, "merge"?: true | false}}')
    marks = {}
    for step, mark in raw.items():
        if not isinstance(mark, dict) or mark.get("state") not in MARK_STATES \
                or not isinstance(mark.get("seen", ""), str) or not isinstance(mark.get("fp"), str) or not mark["fp"] \
                or not _ms(mark.get("saved_at", 0)):
            raise Fail(400, f"mark {step!r} must be {MARK_SHAPE}")
        issue = mark.get("issue")
        if issue is not None and not (isinstance(issue, str) and TICKET_ID_RE.fullmatch(issue)):
            raise Fail(400, f"mark {step!r}: issue must be a ticket id (e.g. DASH-D1-009) or null")
        finding = mark.get("finding")
        if finding is not None and not (isinstance(finding, int) and not isinstance(finding, bool) and finding >= 1):
            raise Fail(400, f"mark {step!r}: finding must be a finding number (1 or more) or null")
        if finding is not None and issue is None:
            raise Fail(400, f"mark {step!r}: finding needs the issue it was added to")
        marks[step] = {"state": mark.get("state"), "seen": mark.get("seen", ""), "fp": mark["fp"]}
        if issue is not None:
            marks[step]["issue"] = issue
        if finding is not None:
            marks[step]["finding"] = finding
        marks[step]["saved_at"] = mark.get("saved_at", saved_at)
    return marks, sha, saved_at, bool(merge)


def _with_step_times(marks: dict, saved_at) -> dict:
    """The marks with each one's saved_at, the file's own for a mark written before per-step times
    (0 when the file has none either); anything that is not a mark is left out."""
    default = saved_at if _ms(saved_at) else 0
    return {step: mark if _ms(mark.get("saved_at")) else {**mark, "saved_at": default}
            for step, mark in marks.items() if isinstance(mark, dict)}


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
        # a file from before per-step times reads as the file's saved_at for every step; not rewritten
        marks = _with_step_times(stored["marks"], stored.get("saved_at"))
        return 200, {"marks": marks, "sha256": stored.get("sha256"), "saved_at": stored.get("saved_at")}
    # a file from before fingerprints: its marks carry no fp, so the browser drops them all
    return 200, {"marks": stored if isinstance(stored, dict) else {}, "sha256": None, "saved_at": None}


_locks: dict[Path, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(file: Path) -> threading.Lock:
    """One lock per marks file: the server is threaded, and a save reads the stored saved_at first."""
    with _locks_guard:
        return _locks.setdefault(file, threading.Lock())


def _stored(file: Path) -> tuple[dict, int | None]:
    """(the stored marks, the file's saved_at); ({}, None) for no file, an unreadable one, or one from
    before fingerprints (its marks carry no fp and the browser drops them all)."""
    try:
        stored = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}, None
    if not isinstance(stored, dict):
        return {}, None
    got = stored.get("saved_at")
    marks = stored.get("marks")
    return (marks if isinstance(marks, dict) else {}), (got if _ms(got) else None)


@answers
def put_marks(req: Request) -> tuple[int, dict]:
    marks, sha, saved_at, merge = _clean_marks(req.body)
    project, _, completed = _original(req)
    if completed:
        raise Fail(403, READ_ONLY)
    file = _marks_file(req, project)
    file.parent.mkdir(parents=True, exist_ok=True)
    with _lock_for(file):
        old_marks, newer = _stored(file)
        if merge:
            # Step by step: a sent mark replaces the stored one of its step unless that is newer.
            # The stored marks are written with their times, the file's own for an older file's.
            merged = _with_step_times(old_marks, newer)
            for step, mark in marks.items():
                have = merged.get(step)
                if have is None or mark["saved_at"] >= have["saved_at"]:
                    merged[step] = mark
            newest = max([saved_at, newer or 0, *(m["saved_at"] for m in marks.values())])
            stored = {"sha256": sha, "saved_at": newest, "marks": merged}
        else:
            # Two saves can cross on the way here; the marks of the older change never overwrite newer ones.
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
    rel = path_rel(as_registered(project, twin), Path(project["path"]))   # as the checklist list gives it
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


def _paragraph(text: str) -> str:
    """One line: every run of white space (line breaks included) made one space; "none" when blank."""
    return " ".join(text.split()) or "none"


def _sentence(text: str) -> str:
    """`text` as one paragraph ending in a full stop: one is added unless it ends in . ! or ? already."""
    text = _paragraph(text)
    return text if text.endswith((".", "!", "?")) else text + "."


def finding_text(name: str, step: str, title: str, actual: str, expected: str, shot: str | None) -> str:
    """The finding Add finding writes (ruling R-D51), one paragraph."""
    return (f"Checklist {name}, step {step} failed: {_sentence(title)} Saw: {_sentence(actual)} "
            f"Expected: {_sentence(expected)} Screenshot: {_sentence(shot or '')}")


@answers
def post_finding(req: Request) -> tuple[int, dict]:
    body = req.body
    if not isinstance(body, dict) or set(body) != set(FINDING_KEYS) \
            or not all(isinstance(body[k], str) for k in ("step", "ticket", "title", "expected", "actual")) \
            or not isinstance(body["capture"], (str, type(None))):
        raise Fail(400, FINDING_SHAPE)
    _, file, completed = _original(req)
    if completed:
        raise Fail(403, READ_ONLY)
    data_dir = req.data_dir
    if data_dir is None:
        raise Fail(500, "the server has no data folder")
    pr = fresh_resolver()
    text = decode_exact(file.read_bytes())
    step, ticket = body["step"], body["ticket"]
    if step not in {s["id"] for s in checklist_steps.steps(text)}:
        raise Fail(400, f"{step!r} is not a step of {file.name}")
    candidates = own_tickets(pr, file, text, recorded_checklists(pr))
    if not candidates:
        raise Fail(400, NO_TICKET)
    if ticket not in candidates:
        raise Fail(400, f"{ticket} is not one of this checklist's tickets: {', '.join(candidates)}")
    name = pr.infer_project_from_prefix(ticket)
    if not name or not has_tickets_db(pr, pr.get_project(name)):
        raise Fail(404, f"Ticket {ticket} not found")
    store = captures.CaptureStore(data_dir)
    shot = None
    if body["capture"] is not None:
        got = store.get(body["capture"])
        if got is None:
            raise Fail(400, f"no capture {body['capture']}")
        check_free(pr, store, ticket, body["capture"])
        shot = got["name"]
    result = ticket_db().add_finding(ticket, finding_text(file.name, step, body["title"], body["actual"],
                                                          body["expected"], shot), found_by="user", target=name)
    if not result.get("success"):
        raise Fail(409, str(result.get("error") or "the brain refused the finding"))
    if body["capture"] is not None:
        store.set_issue(body["capture"], ticket, finding=result["seq"])   # the finding's own (R-D52)
    return 201, {"ticket": ticket, "seq": result["seq"], "warning": result.get("warning"), "capture": body["capture"]}


register("GET", "/api/checklists/:project/:date/:name/marks", get_marks)
register("PUT", "/api/checklists/:project/:date/:name/marks", put_marks)
register("POST", "/api/checklists/:project/:date/:name/reviewed", post_reviewed)
register("POST", "/api/checklists/:project/:date/:name/finding", post_finding)
