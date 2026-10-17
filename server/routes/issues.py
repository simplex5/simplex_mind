"""Review > Issues (DASH-D1-009): an issue is a view of a user-reported bug ticket, never a record of
its own (the user's ruling, memory #382; rulings R-D18 to R-D21, memories #388, #389).

    GET   /api/issues[?project=<name>]   {issues: [Issue], projects: [{name, branch, commit}]}
    GET   /api/issues/:id                Issue
    POST  /api/issues                    body {project, title, severity, area?, expected?, actual?, repro?,
                                               capture?, pins?, docs?} -> Issue (201)
    PATCH /api/issues/:id                body: any of {title, severity, area, expected, actual, repro,
                                               capture, pins, docs, status, reason} -> Issue
    GET   /api/templates                 [PromptTemplate]   [{id, name, intro, outro}]
    PUT   /api/issues/:id/pinned-image   the PNG's own bytes as the body, header
                                         X-Pinned-For: <capture id>:<pins_fingerprint> -> {path}

Issue = {id, project, title, severity, priority, status, area, expected, actual, repro, capture,
         capture_path, pins, pins_fingerprint, docs, pinned_image_path, created_at, updated_at, notes}
  The list carries the same objects as the detail.

- The issues are the tickets with ticket_type "bug" and origin "user_report", merged ones left out,
  every status, read through ticket_db.list_tickets / get_ticket (ruling R-D4). No `project`: every
  registered project's issues together, in the brain's order (priority, then oldest); the web sorts
  and filters. An unknown project is 404; one whose tickets.db is not there has no issues and is
  never created. Without `project`, a project whose read fails is left out and its `projects` entry
  carries `error` with the brain's message; the others are unaffected.
- `projects` names each project read, the brain first, with its git branch and short commit
  (`git rev-parse --abbrev-ref HEAD`, `--short HEAD` in its folder, GIT_TIMEOUT_S each, git not
  allowed to find a repository above the folder): null when it is not a git repo or git fails.
  They are read again only once GIT_CACHE_S have passed per folder.
- `project` is the project whose tickets.db holds the ticket. `status` is the brain's own status.
  severity and priority map both ways: blocker critical, major high, minor medium, polish low.
- The write-up (area, expected, actual, repro, capture, pins, docs) is the ticket's description in
  the packet shape of server/issues.py; a description not in that shape opens with its whole text
  in actual. capture_path is the stored capture's path (null when the capture is gone);
  pinned_image_path is data/issues/<id>-pins.png when that file exists. notes are the ticket's notes.
  pins_fingerprint is server/issues.py pins_fingerprint(pins), sent back with a pinned image.
- An id that is not a user-reported bug ticket, or is merged, is 404.

Writes. Every write passes the Origin check and needs the token, like every /api route, and goes
only through the brain's functions (CLAUDE.md.ref rule 1): the server never opens a tickets.db to
write.
- POST: ticket_db.create_ticket(ticket_type "bug", origin "user_report", target <project>, priority
  from severity, the title, the formatted write-up as description, how_discovered HOW_DISCOVERED).
  project, title and severity are required: an unknown project 404, a project whose folder is gone
  409, a blank title or an unknown severity 400.
- PATCH: ticket_db.update_ticket(id, target <project>, ...) with the title, the priority (from
  severity), the status and the description: the stored write-up with the fields sent applied and
  formatted again, so a PATCH of one field keeps the others; a description is written only when a
  write-up field was sent and the text changes. A body that changes nothing writes nothing and
  answers the issue.
- Fields: text is trimmed (line ends made \\n); area and every repro step, doc path and pin note is
  one line; blank repro steps and docs are dropped. pins are [{x, y, note?}], x and y percentages
  of the image from 0 to 100, rounded to one decimal; pins need a capture. capture is a capture id
  under data/captures/ or null (400 when there is no such capture). docs are paths relative to the
  project's folder, each an existing file inside it once symlinks are resolved (400 naming the path).
  An unknown body key is 400.
- Status (R-D20): open, in_progress and blocked are passed through. wont_fix needs a non-blank
  `reason`, passed as user_confirmed "<reason> (Won't fix, set by the user in the dashboard)", which
  the brain keeps in the ticket's notes. done is 400 (it is set by Verify), and so is
  pending_user_verification; `reason` without wont_fix is 400. A status equal to the ticket's own
  (a whole-form save echoing it) is accepted whatever it is and not sent; only a change is checked
  against these rules. A brain refusal (the closure guard: open findings, say) is 409 with the
  brain's own text, and then nothing changed.
- The capture link is the capture's own `issue` field (server/captures.py set_issue). Attaching a
  capture whose issue names another ticket is 409 {"error": "capture is attached to <ticket id>"}
  and changes nothing (ruling R-D23); one naming this ticket is fine. After the ticket is written, a
  capture that changed is relinked: the old capture's issue is cleared when it still names this
  ticket (a link to another ticket is left alone), the new one is set to the ticket.
- A PATCH that changes the capture or the pins deletes data/issues/<id>-pins.png (ruling R-D24), so
  pinned_image_path is null until the browser PUTs a fresh one after the save.
- PUT pinned-image: the screenshot with its pins burned in, rendered by the browser. Only a PNG (by
  its bytes: 415 otherwise), at most 25 MB (413), for an existing issue (404); written atomically
  (the captures' writer) to data/issues/<id>-pins.png, the only file kept under data/issues/. It holds
  no status and no text. The X-Pinned-For header names what it was drawn for, `<capture id>:<pins
  fingerprint>` as the Issue it was drawn from gave them (400 when missing). An issue with no
  screenshot or no pins, or whose capture and pins are not those any more (a save since changed
  them), is 409 and nothing is written (ruling of the 6c review): a slow upload can never leave the
  copy of pins that were removed, or of another screenshot. The check and the write hold the same
  lock as a PATCH's write and its removal of the old copy, so the two cannot interleave.

Templates: data/templates.json, edited by hand (no route writes it). When it is missing the four
defaults are answered and no file is written; a file that is not a list of {id, name, intro, outro}
is 500 naming the file (server/issues.py load_templates).
"""

import os
import re
import subprocess
import threading
import time
from pathlib import Path

from server import captures, issues
from server.app import Request, raw_body, register
from server.routes.common import (Fail, answers, checked, fresh_resolver, has_tickets_db, project_or_404,
                                  projects_in_order, ticket_db)

SEVERITY_TO_PRIORITY = {"blocker": "critical", "major": "high", "minor": "medium", "polish": "low"}
PRIORITY_TO_SEVERITY = {p: s for s, p in SEVERITY_TO_PRIORITY.items()}
HOW_DISCOVERED = "reported by the user in the dashboard"
WONT_FIX_SUFFIX = " (Won't fix, set by the user in the dashboard)"
EDITOR_STATUSES = ("open", "in_progress", "blocked")
ISSUES_DIR = "issues"   # data/issues/: the pinned images only
PINNED_FOR = "X-Pinned-For"
GIT_TIMEOUT_S = 5
GIT_CACHE_S = 60   # a folder's branch and commit are read again only this often (as projects.py)
CREATE_KEYS = {"project", "title", "severity", *issues.FIELDS}
PATCH_KEYS = {"title", "severity", "status", "reason", *issues.FIELDS}
_SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")
# held by a PATCH while it writes and drops the pinned copy, and by a pinned-image PUT while it checks
# what the image was drawn for and writes it
_pinned_lock = threading.Lock()


def _data_dir(req: Request) -> Path:
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    return req.data_dir


def _store(req: Request) -> captures.CaptureStore:
    return captures.CaptureStore(_data_dir(req))


_git_cache: dict[str, tuple[float, dict]] = {}
_git_lock = threading.Lock()


def _git_head(folder: Path) -> dict:
    """{branch, commit} of the folder's own git repository, each None when git cannot say."""
    if not folder.is_dir():
        return {"branch": None, "commit": None}
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(folder.parent)}

    def rev_parse(flag: str) -> str | None:
        try:
            res = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(folder), "rev-parse", flag, "HEAD"],
                                 capture_output=True, text=True, timeout=GIT_TIMEOUT_S, env=env)
        except (OSError, subprocess.SubprocessError):
            return None
        return (res.stdout.strip() or None) if res.returncode == 0 else None

    return {"branch": rev_parse("--abbrev-ref"), "commit": rev_parse("--short")}


def git_head(folder: Path) -> dict:
    """_git_head(folder), read again only once GIT_CACHE_S have passed since the last read."""
    key = str(folder)
    now = time.monotonic()
    with _git_lock:
        hit = _git_cache.get(key)
        if hit and now - hit[0] < GIT_CACHE_S:
            return dict(hit[1])
    value = _git_head(folder)
    with _git_lock:
        _git_cache[key] = (now, value)
    return dict(value)


def is_issue(ticket: dict) -> bool:
    return (ticket.get("ticket_type") == "bug" and ticket.get("origin") == "user_report"
            and ticket.get("status") != ticket_db().MERGED_STATUS)


def pinned_image(data_dir: Path, ticket_id: str) -> Path:
    return data_dir / ISSUES_DIR / f"{ticket_id}-pins.png"


def issue_view(project: str, ticket: dict, store: captures.CaptureStore, data_dir: Path) -> dict:
    w = issues.parse_writeup(ticket.get("description"))
    capture = store.get(w["capture"]) if w["capture"] else None
    pinned = pinned_image(data_dir, ticket["id"])
    return {
        "id": ticket["id"], "project": project, "title": ticket.get("title"),
        "severity": PRIORITY_TO_SEVERITY.get(ticket.get("priority")), "priority": ticket.get("priority"),
        "status": ticket.get("status"),
        "area": w["area"], "expected": w["expected"], "actual": w["actual"], "repro": w["repro"],
        "capture": w["capture"], "capture_path": capture["path"] if capture else None,
        "pins": w["pins"], "pins_fingerprint": issues.pins_fingerprint(w["pins"]), "docs": w["docs"],
        "pinned_image_path": str(pinned.resolve()) if pinned.is_file() else None,
        "created_at": ticket.get("created_at"), "updated_at": ticket.get("updated_at"), "notes": ticket.get("notes"),
    }


def load_issue(pr, ticket_id: str) -> tuple[str, dict]:
    """(project, ticket) for an issue id, or Fail 404."""
    name = pr.infer_project_from_prefix(ticket_id)
    # An unknown prefix would fall through to the active project's database; a known one whose
    # database is missing would have it created. Both are simply not found (as /api/tickets/:id).
    if not name or not has_tickets_db(pr, pr.get_project(name)):
        raise Fail(404, f"Ticket {ticket_id} not found")
    ticket = checked(ticket_db().get_ticket(ticket_id, target=name), status=404)["ticket"]
    if ticket.get("status") == ticket_db().MERGED_STATUS:
        raise Fail(404, f"{ticket_id} is merged into {ticket.get('merged_into')}")
    if not is_issue(ticket):
        raise Fail(404, f"{ticket_id} is not an issue: only a bug ticket the user reported is one")
    return name, ticket


# -- reading a body

def _body(req: Request, allowed: set) -> dict:
    body = req.body
    if not isinstance(body, dict):
        raise Fail(400, "body must be a JSON object")
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise Fail(400, f"unknown field(s): {', '.join(unknown)}")
    return body


def _title(body: dict) -> str:
    title = body.get("title")
    if not isinstance(title, str) or not title.strip():
        raise Fail(400, "title must not be blank")
    return title.strip()


def _priority(body: dict) -> str:
    severity = body.get("severity")
    if severity not in SEVERITY_TO_PRIORITY:
        raise Fail(400, f"severity must be one of {', '.join(SEVERITY_TO_PRIORITY)}")
    return SEVERITY_TO_PRIORITY[severity]


def _text(key: str, value) -> str:
    if not isinstance(value, str):
        raise Fail(400, f"{key} must be text")
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def _lines(key: str, value) -> list[str]:
    if not isinstance(value, list):
        raise Fail(400, f"{key} must be a list of text")
    return [s for s in (_text(key, v) for v in value) if s]


def _coordinate(i: int, axis: str, value) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Fail(400, f"pin {i}: {axis} must be a number")
    try:
        rounded = round(float(value), 1)
    except OverflowError:
        raise Fail(400, f"pin {i}: {axis} is not a percentage from 0 to 100") from None
    return int(rounded) if rounded.is_integer() else rounded


def _pins(value) -> list[dict]:
    if not isinstance(value, list):
        raise Fail(400, "pins must be a list of {x, y, note?}")
    out = []
    for i, pin in enumerate(value, 1):
        if not isinstance(pin, dict) or "x" not in pin or "y" not in pin or set(pin) - {"x", "y", "note"}:
            raise Fail(400, f"pin {i} must be {{x, y, note?}}")
        out.append({"x": _coordinate(i, "x", pin["x"]), "y": _coordinate(i, "y", pin["y"]),
                    "note": _text(f"pin {i} note", pin.get("note") or "")})
    return out


def _check_doc(folder: Path, rel: str) -> None:
    """A doc path must be relative and resolve (symlinks too) to an existing file inside `folder`."""
    if Path(rel).is_absolute():
        raise Fail(400, f"doc {rel}: give a path relative to the project's folder")
    try:
        real, root = (folder / rel).resolve(), folder.resolve()
        inside = real.is_relative_to(root) and real.is_file()
    except (OSError, RuntimeError):
        inside = False
    if not inside:
        raise Fail(400, f"doc {rel} is not a file inside the project's folder {folder}")


def apply_writeup(base: dict, body: dict, folder: Path, store: captures.CaptureStore) -> dict:
    """`base` with the write-up fields of `body` applied and checked; Fail 400 on a bad one."""
    w = {**base, "repro": list(base["repro"]), "pins": list(base["pins"]), "docs": list(base["docs"])}
    for key in ("area", "expected", "actual"):
        if key in body:
            w[key] = _text(key, body[key])
    for key in ("repro", "docs"):
        if key in body:
            w[key] = _lines(key, body[key])
    if "pins" in body:
        w["pins"] = _pins(body["pins"])
    if "capture" in body:
        capture = body["capture"]
        if capture is not None and (not isinstance(capture, str) or store.get(capture) is None):
            raise Fail(400, f"no such capture: {capture}")
        w["capture"] = capture
    if "docs" in body:
        for rel in w["docs"]:
            _check_doc(folder, rel)
    error = issues.writeup_error(w)
    if error:
        raise Fail(400, error)
    return w


def description(w: dict, store: captures.CaptureStore) -> str:
    capture = store.get(w["capture"]) if w["capture"] else None
    return issues.format_writeup(w, capture["path"] if capture else None)


def check_free(store: captures.CaptureStore, ticket_id: str | None, old: str | None, new: str | None) -> None:
    """Fail 409 when the capture being attached is attached to another issue (ruling R-D23)."""
    if not new or new == old:
        return
    holder = (store.get(new) or {}).get("issue")
    if holder and holder != ticket_id:
        raise Fail(409, f"capture is attached to {holder}")


def relink(store: captures.CaptureStore, ticket_id: str, old: str | None, new: str | None) -> None:
    """Move the capture link from `old` to `new`; `old` is cleared only while it names this ticket."""
    if old == new:
        return
    if old:
        capture = store.get(old)
        if capture is not None and capture.get("issue") == ticket_id:
            store.set_issue(old, None)
    if new:
        store.set_issue(new, ticket_id)


# -- routes

@answers
def list_issues(req: Request) -> tuple[int, dict]:
    pr = fresh_resolver()
    tdb = ticket_db()
    store, data_dir = _store(req), _data_dir(req)
    name = req.query.get("project") or None
    projects = [project_or_404(pr, name)] if name else projects_in_order(pr)
    rows: list[dict] = []
    heads: list[dict] = []
    for project in projects:
        head = {"name": project["name"], **git_head(Path(project["path"]))}
        heads.append(head)
        if not has_tickets_db(pr, project):
            continue
        result = tdb.list_tickets(target=project["name"], ticket_type="bug", show_all=True, limit=0)
        if not result.get("success"):
            if name:
                checked(result)
            head["error"] = str(result.get("error") or "the brain refused the request")
            continue
        rows.extend(issue_view(project["name"], t, store, data_dir) for t in result["tickets"] if is_issue(t))
    rows.sort(key=lambda r: (tdb.PRIORITY_ORDER.get(r["priority"], 4), r["created_at"] or ""))
    return 200, {"issues": rows, "projects": heads}


@answers
def get_issue(req: Request) -> tuple[int, dict]:
    name, ticket = load_issue(fresh_resolver(), req.params["id"])
    return 200, issue_view(name, ticket, _store(req), _data_dir(req))


@answers
def create_issue(req: Request) -> tuple[int, dict]:
    body = _body(req, CREATE_KEYS)
    pr = fresh_resolver()
    name = body.get("project")
    if not isinstance(name, str) or not name:
        raise Fail(400, "project is required")
    project = project_or_404(pr, name)
    title, priority = _title(body), _priority(body)
    folder = Path(project["path"])
    if not folder.is_dir():
        raise Fail(409, f"project {name}'s folder {folder} does not exist")
    store = _store(req)
    w = apply_writeup(issues.empty_writeup(), body, folder, store)
    check_free(store, None, None, w["capture"])
    result = checked(ticket_db().create_ticket(
        ticket_type="bug", origin="user_report", target=name, priority=priority, title=title,
        description=description(w, store), how_discovered=HOW_DISCOVERED), status=409)
    ticket = result["ticket"]
    relink(store, ticket["id"], None, w["capture"])
    return 201, issue_view(name, ticket, store, _data_dir(req))


def _status(body: dict, current: str) -> tuple[str | None, str | None]:
    """(status to send or None, user_confirmed or None) for the body's status and reason (R-D20)."""
    status, reason = body.get("status"), body.get("reason")
    if status is None or status == current:
        # Unchanged (a whole-form save echoes it): nothing to send, whatever the status is.
        if reason is not None and status != "wont_fix":
            raise Fail(400, "reason goes only with status wont_fix")
        return None, None
    if status == "done":
        raise Fail(400, "done is set by Verify, not from the editor")
    if status == "pending_user_verification":
        raise Fail(400, "pending_user_verification is set when a fix is handed over for your check, "
                        "not from the editor")
    confirmed = None
    if status == "wont_fix":
        if not isinstance(reason, str) or not reason.strip():
            raise Fail(400, "wont_fix needs a reason")
        confirmed = reason.strip() + WONT_FIX_SUFFIX
    elif status not in EDITOR_STATUSES:
        raise Fail(400, f"status must be one of {', '.join((*EDITOR_STATUSES, 'wont_fix'))}")
    elif reason is not None:
        raise Fail(400, "reason goes only with status wont_fix")
    return status, confirmed


@answers
def patch_issue(req: Request) -> tuple[int, dict]:
    body = _body(req, PATCH_KEYS)
    if not body:
        raise Fail(400, "nothing to change")
    pr = fresh_resolver()
    name, ticket = load_issue(pr, req.params["id"])
    store, data_dir = _store(req), _data_dir(req)
    fields: dict = {}
    if "title" in body:
        fields["title"] = _title(body)
    if "severity" in body:
        fields["priority"] = _priority(body)
    stored = issues.parse_writeup(ticket.get("description"))
    w = stored
    if any(key in body for key in issues.FIELDS):
        w = apply_writeup(stored, body, Path(pr.get_project(name)["path"]), store)
        text = description(w, store)
        if text != (ticket.get("description") or ""):
            fields["description"] = text
    status, confirmed = _status(body, ticket.get("status"))
    if status:
        fields["status"] = status
    fields = {k: v for k, v in fields.items() if k == "description" or v != ticket.get(k)}
    if not fields:
        return 200, issue_view(name, ticket, store, data_dir)
    check_free(store, ticket["id"], stored["capture"], w["capture"])
    with _pinned_lock:
        result = ticket_db().update_ticket(ticket["id"], target=name, user_confirmed=confirmed, **fields)
        if not result.get("success"):
            raise Fail(409, str(result.get("error") or "the brain refused the change"))
        if (w["capture"], w["pins"]) != (stored["capture"], stored["pins"]):
            pinned_image(data_dir, ticket["id"]).unlink(missing_ok=True)   # stale: the browser uploads a fresh one
    relink(store, ticket["id"], stored["capture"], w["capture"])
    return 200, issue_view(name, result["ticket"], store, data_dir)


@answers
def list_templates(req: Request) -> tuple[int, list]:
    try:
        return 200, issues.load_templates(_data_dir(req))
    except issues.BadTemplates as exc:
        raise Fail(500, str(exc)) from None


@raw_body(captures.MAX_BYTES)
@answers
def put_pinned_image(req: Request) -> tuple[int, dict]:
    _, ticket = load_issue(fresh_resolver(), req.params["id"])
    if not _SAFE_ID.fullmatch(ticket["id"]):
        raise Fail(404, f"Ticket {ticket['id']} not found")
    info = captures.image_info(req.body)
    if info is None or info[0] != "png":
        raise Fail(415, "not a PNG image")
    drawn_for = req.headers.get(PINNED_FOR)
    if not drawn_for:
        raise Fail(400, f"{PINNED_FOR}: <capture id>:<pins_fingerprint> is required")
    path = pinned_image(_data_dir(req), ticket["id"])
    with _pinned_lock:
        # read again under the lock: a PATCH that changed the capture or pins has finished, or waits
        _, ticket = load_issue(fresh_resolver(), req.params["id"])
        w = issues.parse_writeup(ticket.get("description"))
        if not w["capture"] or not w["pins"]:
            raise Fail(409, "the issue has no screenshot or no pins, so it has no pinned copy")
        now = f"{w['capture']}:{issues.pins_fingerprint(w['pins'])}"
        if drawn_for != now:
            raise Fail(409, f"the image was drawn for {drawn_for}; the issue now has {now}")
        path.parent.mkdir(parents=True, exist_ok=True)
        captures._write_atomic(path, req.body)
    return 200, {"path": str(path.resolve())}


register("GET", "/api/issues", list_issues)
register("POST", "/api/issues", create_issue)
register("GET", "/api/issues/:id", get_issue)
register("PATCH", "/api/issues/:id", patch_issue)
register("PUT", "/api/issues/:id/pinned-image", put_pinned_image)
register("GET", "/api/templates", list_templates)
