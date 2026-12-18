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
    GET   /api/issues?...&spend=1        the list, each Issue adding {tokens, main_tokens, subagent_tokens,
                                          attempts, sessions, circling}
    GET   /api/issues/:id/spend          {tokens, main_tokens, subagent_tokens, attempts, sessions, circling,
                                          limit: {attempts, tokens_k},
                                          history: [{session, when, tokens, result, summary, files}]}
    POST  /api/issues/:id/verify         body {result: "verified" | "still broken", note?} -> Issue
    GET   /api/issues/:id/after          {capture: Capture | null, since: <ISO time> | null}

Issue = {id, project, title, severity, priority, status, origin, area, expected, actual, repro, capture,
         capture_path, pins, pins_fingerprint, docs, pinned_image_path, created_at, updated_at, notes}
  The list carries the same objects as the detail.

- The issues are the bug tickets the user reported by the brain's own rule (ticket_db._is_user_reported,
  the closure guard's: origin "user_report", or no origin recorded, the bugs filed before the brain
  recorded origins; memory #426), merged ones left out, every status, read through
  ticket_db.list_tickets / get_ticket (ruling R-D4). An agent_found bug is not an issue (the Board
  has it). `origin` is the ticket's own: "user_report", or null for one with none. No `project`: every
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
  pinned_image_path is data/issues/<id>-pins.png when that file exists and was drawn for the issue's
  current screenshot and pins (data/issues/<id>-pins.for, written beside it, names the same
  `<capture id>:<pins_fingerprint>`); else null, so a write-up changed outside the dashboard (the CLI
  editing the pins or the Screenshot line) never leaves a stale copy in the packet. notes are the
  ticket's notes.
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
- The capture link is the capture's own `issue` field (server/captures.py set_issue). A capture
  belongs to its link, else to an open issue (not done or won't fix) whose write-up names it: a
  capture unassigned on its own (the bare captures PATCH) leaves the write-up naming it. Naming a
  capture that belongs to another ticket either way is 409 {"error": "capture is attached to <ticket
  id>"} and changes nothing (ruling R-D23); one linked to this ticket is fine. The write-ups are read
  only for a request that names a capture, not linked to this ticket: one pass over the projects'
  bug tickets, the read GET /api/issues makes every 5 s, with a substring test before any parse.
- Every request that names `capture` (null included) relinks once the ticket is written, even when
  the write-up did not change: the named capture's issue is set to this ticket, and every other
  capture whose issue names this ticket is cleared (a link to another ticket is left alone), except a
  finding's screenshot (its json holds `finding`: attached by the checklist runner's Add finding,
  ruling R-D52), which is never cleared. So a
  link left out of step with the write-up is put right by naming the capture again.
- A PATCH that changes the capture or the pins deletes data/issues/<id>-pins.png and its .for file
  (ruling R-D24), so pinned_image_path is null until the browser PUTs a fresh one after the save.
- PUT pinned-image: the screenshot with its pins burned in, rendered by the browser. Only a PNG (by
  its bytes: 415 otherwise), at most 25 MB (413), for an existing issue (404); written atomically
  (the captures' writer) to data/issues/<id>-pins.png, and then the X-Pinned-For value to
  data/issues/<id>-pins.for beside it: the only files kept under data/issues/. The image holds
  no status and no text. The X-Pinned-For header names what it was drawn for, `<capture id>:<pins
  fingerprint>` as the Issue it was drawn from gave them (400 when missing). An issue with no
  screenshot or no pins, or whose capture and pins are not those any more (a save since changed
  them), is 409 and nothing is written (ruling of the 6c review): a slow upload can never leave the
  copy of pins that were removed, or of another screenshot. The check and the write hold the same
  lock as a PATCH's write and its removal of the old copy, so the two cannot interleave.

Spend and history (DASH-D1-010, rulings R-D30 as amended and R-D32, memory #398 and on), read
through server/spend.py, which reads the brain's conversation_history.db read-only and caches its
figures for 60 s (the list asks for every row every 5 s).
- The list (`spend=1`, ruling R-D43, memories #427, #428) takes every row's tokens, main_tokens,
  subagent_tokens and sessions from one spend.of_board call per request (zero for a ticket it does
  not name) and never calls of_ticket; the circle limits are read once per request. An issue's own
  spend (`/spend`, with its history) is spend.of_ticket. of_board matches the uppercase hyphenated id
  only, so a list figure can read below the issue's own spend (spend.py; accepted, R-D43).
- tokens = main_tokens + subagent_tokens, fresh tokens (input, cache creation, output; never cache
  reads). main_tokens: each session whose user prompts or agent text mention the ticket (tool calls
  and tool output do not count) gives it an even share of its fresh main tokens, split among every
  ticket it mentions so, a ticket being an id whose prefix is a registered project's ticket_prefix
  or SIMP (registered_prefixes). subagent_tokens: the fresh tokens of the subagents whose brief
  names the ticket.
- sessions: the number of those sessions (the row's "N sessions").
- attempts: the fix rounds the user saw (fix_rounds): 0 while the issue was never handed over
  for a check (it is not at pending_user_verification and has no Verify note), else 1 + its
  Still broken notes.
- circling: attempts >= limit.attempts or main_tokens >= limit.tokens_k * 1000 (subagent work is
  how fixes are built, not a sign of circling: R-D32), limit being the
  project's circle limit (data/settings.json, routes/settings.py; default 3 attempts, 80k tokens).
No conversation database is zero tokens and zero sessions; one written before the token measure is
503 with the brain's text.
history, newest first (by `when`, ISO 8601 UTC): one entry per session that mentions the ticket
{session: its id, when: its first message, tokens: the ticket's share of its fresh main tokens,
result "worked on", summary: its header's first prompt cut to 200 characters, files: its header's
edited files}, and one per dashboard Verify note in the ticket's notes {session null, when: the note's time, tokens 0, result
"verified" or "still broken", summary: the note's text ("" for a Still broken without one), files
[]}: `Verified in the dashboard (<YYYY-MM-DD HH:MM>): <text>` and `Still broken (<YYYY-MM-DD
HH:MM>)[: <text>]`, the time UTC. The brain's own CLOSURE CONFIRMED audit note is never read: it does
not say which status it closed to, so a Won't fix confirmed from the CLI would read as verified.

Verify (DASH-D1-010, ruling R-D29) only from status pending_user_verification: any other is 409
naming the status. The body is {result, note?}, note text or null (an unknown key, another result
or a non-text note is 400).
- verified: ticket_db.update_ticket(status "done", user_confirmed = the note, trimmed, or
  VERIFIED_DEFAULT when blank), then ticket_db.append_note(`Verified in the dashboard (<YYYY-MM-DD
  HH:MM>): <the same text>`), the history's Verified entry (the brain's audit note also keeps the
  text: it appears twice, by ruling).
- still broken: update_ticket(status "open"), with a note the description too: the note at the top
  of Actual, a blank line before the old Actual, formatted again; then
  ticket_db.append_note(`Still broken (<YYYY-MM-DD HH:MM>): <note>`, or `Still broken (<YYYY-MM-DD
  HH:MM>)` with Actual left as it is when the note is blank), the time UTC.
- Still broken is still_broken(), shared with the Board (routes/tickets.py PATCH `still_broken`), which
  passes the column the issue was dropped on as the status; Verify's is always open.
- The status is written first. The note is then tried twice (NOTE_TRIES, NOTE_RETRY_S apart); when
  both fail (a locked tickets.db, say) the answer is still 200, the Issue with a `warning` saying the
  status changed but its history entry could not be written, and that the attempt count will not
  include this round (attempts are read from those notes).
- A brain refusal (the closure guard: open findings, a user-facing ticket with no checklist) is 409,
  and then nothing changed. The guard's open-findings refusal is answered as a sentence the
  dashboard user can act on, {"error": "<id> has open findings F3, F5: resolve them first: fixed,
  accepted as a limit, or moved to their own ticket (ask Claude), then verify again", "detail": <the
  brain's full text, with the ticket tool's exits>} (open_findings_refusal); any other refusal is
  {"error": <the brain's own text>}.

After (ruling R-D31 as amended): `since` is the time of the issue's before screenshot (its
write-up's capture), or the ticket's created_at when it has none (or that capture is gone);
`capture` is the newest capture (by its time) taken after `since` that does not belong to another
issue, by its link or, with no link, by another open issue's write-up naming it (one belonging to
this issue may be picked), and is not the before screenshot nor a finding's screenshot (its json holds
`finding`, ruling R-D52: it shows what failed); null when there is none. No session
time is read. The write-ups are read in one pass (open_writeups) only when some capture is taken
after `since` and has no link.

Templates: data/templates.json, edited by hand (no route writes it). When it is missing the four
defaults are answered and no file is written; a file that is not a list of {id, name, intro, outro}
is 500 naming the file (server/issues.py load_templates).
"""

import os
import re
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from server import captures, issues, settings, spend
from server.app import Request, raw_body, register
from server.routes.common import (Fail, answers, checked, fresh_resolver, has_tickets_db, project_or_404,
                                  projects_in_order, ticket_db)

SEVERITY_TO_PRIORITY = {"blocker": "critical", "major": "high", "minor": "medium", "polish": "low"}
PRIORITY_TO_SEVERITY = {p: s for s, p in SEVERITY_TO_PRIORITY.items()}
HOW_DISCOVERED = "reported by the user in the dashboard"
WONT_FIX_SUFFIX = " (Won't fix, set by the user in the dashboard)"
EDITOR_STATUSES = ("open", "in_progress", "blocked")
ISSUES_DIR = "issues"   # data/issues/: the pinned images and what each was drawn for only
PINNED_FOR = "X-Pinned-For"
GIT_TIMEOUT_S = 5
GIT_CACHE_S = 60   # a folder's branch and commit are read again only this often (as projects.py)
CREATE_KEYS = {"project", "title", "severity", *issues.FIELDS}
PATCH_KEYS = {"title", "severity", "status", "reason", *issues.FIELDS}
_SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")
VERIFY_KEYS = {"result", "note"}
VERIFY_FROM = "pending_user_verification"
VERIFIED_DEFAULT = "Verified by the user in the dashboard after comparing before and after"
STILL_BROKEN = "Still broken"
GUARD_PREFIX = "[closure-guard]"   # the brain's closure guard opens its refusals with this
OPEN_FINDINGS = "open finding(s)"
VERIFIED_NOTE = "Verified in the dashboard"
NOTE_TRIES = 2        # the Verify note: one retry after the status is written
NOTE_RETRY_S = 0.25
# the brain's notes: `[YYYY-MM-DD HH:MM:SS] text`, one after another with a blank line between
_NOTE_RE = re.compile(r"(?:^|\n\n)\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] ")
_STAMP = r"\(\d{4}-\d{2}-\d{2} \d{2}:\d{2}\)"
_STILL_BROKEN_RE = re.compile(rf"{STILL_BROKEN} {_STAMP}(?:: (.*))?", re.S)
_VERIFIED_RE = re.compile(rf"{VERIFIED_NOTE} {_STAMP}: (.*)", re.S)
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
    """A bug the user reported by the brain's rule (ticket_db._is_user_reported: origin user_report, or
    none recorded), not merged."""
    return (ticket.get("ticket_type") == "bug" and ticket.get("origin") in ("user_report", None)
            and ticket.get("status") != ticket_db().MERGED_STATUS)


def pinned_image(data_dir: Path, ticket_id: str) -> Path:
    return data_dir / ISSUES_DIR / f"{ticket_id}-pins.png"


def pinned_for(data_dir: Path, ticket_id: str) -> Path:
    """The file beside the pinned image naming what it was drawn for: `<capture id>:<pins_fingerprint>`."""
    return data_dir / ISSUES_DIR / f"{ticket_id}-pins.for"


def drawn_for(w: dict) -> str | None:
    """What a pinned copy of write-up `w` is drawn for, `<capture id>:<pins_fingerprint>`; None without
    a screenshot or pins (no pinned copy then)."""
    return f"{w['capture']}:{issues.pins_fingerprint(w['pins'])}" if w["capture"] and w["pins"] else None


def current_pinned_image(data_dir: Path, ticket_id: str, w: dict) -> Path | None:
    """The pinned image when it exists and was drawn for write-up `w` as it is now, else None."""
    pinned, now = pinned_image(data_dir, ticket_id), drawn_for(w)
    if now is None or not pinned.is_file():
        return None
    try:
        recorded = pinned_for(data_dir, ticket_id).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return pinned if recorded == now else None


def issue_view(project: str, ticket: dict, store: captures.CaptureStore, data_dir: Path) -> dict:
    w = issues.parse_writeup(ticket.get("description"))
    capture = store.get(w["capture"]) if w["capture"] else None
    pinned = current_pinned_image(data_dir, ticket["id"], w)
    return {
        "id": ticket["id"], "project": project, "title": ticket.get("title"),
        "severity": PRIORITY_TO_SEVERITY.get(ticket.get("priority")), "priority": ticket.get("priority"),
        "status": ticket.get("status"), "origin": ticket.get("origin"),
        "area": w["area"], "expected": w["expected"], "actual": w["actual"], "repro": w["repro"],
        "capture": w["capture"], "capture_path": capture["path"] if capture else None,
        "pins": w["pins"], "pins_fingerprint": issues.pins_fingerprint(w["pins"]), "docs": w["docs"],
        "pinned_image_path": str(pinned.resolve()) if pinned is not None else None,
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


CLOSED_STATUSES = ("done", "wont_fix")


def open_writeups(pr, needle: str = "Screenshot: "):
    """(ticket id, description) of every open issue (not done or won't fix) whose description holds
    `needle`: one pass over every project's bug tickets."""
    tdb = ticket_db()
    for project in projects_in_order(pr):
        if not has_tickets_db(pr, project):
            continue
        result = tdb.list_tickets(target=project["name"], ticket_type="bug", show_all=True, limit=0)
        if not result.get("success"):
            continue
        for t in result.get("tickets") or []:
            text = t.get("description") or ""
            if needle in text and is_issue(t) and t.get("status") not in CLOSED_STATUSES:
                yield t["id"], text


def writeup_holder(pr, capture_id: str, ticket_id: str | None) -> str | None:
    """The id of another open issue whose write-up names `capture_id`, or None. A description is
    parsed only when it holds the id."""
    for tid, text in open_writeups(pr, capture_id):
        if tid != ticket_id and issues.parse_writeup(text)["capture"] == capture_id:
            return tid
    return None


def writeup_holders(pr, ticket_id: str) -> dict[str, str]:
    """{capture id: ticket id} of the screenshots other open issues' write-ups name."""
    out: dict[str, str] = {}
    for tid, text in open_writeups(pr):
        named = issues.parse_writeup(text)["capture"] if tid != ticket_id else None
        if named:
            out.setdefault(named, tid)
    return out


def check_free(pr, store: captures.CaptureStore, ticket_id: str | None, new: str | None) -> None:
    """Fail 409 when the capture being named belongs to another issue (ruling R-D23): its link names
    another ticket, or, with no link, another open issue's write-up names it."""
    if not new:
        return
    holder = (store.get(new) or {}).get("issue")
    if holder == ticket_id and ticket_id is not None:
        return
    holder = holder or writeup_holder(pr, new, ticket_id)
    if holder:
        raise Fail(409, f"capture is attached to {holder}")


def relink(store: captures.CaptureStore, ticket_id: str, new: str | None) -> None:
    """Make `new` the one capture linked to the ticket: every other capture whose link names the ticket
    is cleared (a link to another ticket is left alone), and `new`'s link is set when it is not yet. A
    finding's screenshot (its json holds `finding`, set by the runner's Add finding; ruling R-D52) is not
    the issue's own and is never cleared."""
    for capture in store.list():
        if capture.get("issue") == ticket_id and capture["id"] != new and capture.get("finding") is None:
            store.set_issue(capture["id"], None)
    if new and (store.get(new) or {}).get("issue") != ticket_id:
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
    if req.query.get("spend") == "1":
        board = _board_spend(registered_prefixes(pr))   # every issue's figures in one pass (R-D43)
        limits = settings.circle_limits(data_dir)        # data/settings.json once per request, not once per row
        for row in rows:
            got = board.get(row["id"]) or NO_SPEND
            attempts = fix_rounds(row["status"], row["notes"])
            limit = limits.get(row["project"]) or dict(settings.CIRCLE_LIMIT_DEFAULT)
            row.update(tokens=got["tokens"], main_tokens=got["main_tokens"], subagent_tokens=got["subagent_tokens"],
                       attempts=attempts, sessions=got["sessions"],
                       circling=circling(attempts, got["main_tokens"], limit))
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
    check_free(pr, store, None, w["capture"])
    result = checked(ticket_db().create_ticket(
        ticket_type="bug", origin="user_report", target=name, priority=priority, title=title,
        description=description(w, store), how_discovered=HOW_DISCOVERED), status=409)
    ticket = result["ticket"]
    relink(store, ticket["id"], w["capture"])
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
    names_capture = "capture" in body
    if names_capture:
        check_free(pr, store, ticket["id"], w["capture"])
    if not fields:
        # nothing to write; a named capture is still relinked (a link out of step with the write-up)
        if names_capture:
            relink(store, ticket["id"], w["capture"])
        return 200, issue_view(name, ticket, store, data_dir)
    with _pinned_lock:
        result = ticket_db().update_ticket(ticket["id"], target=name, user_confirmed=confirmed, **fields)
        if not result.get("success"):
            raise Fail(409, str(result.get("error") or "the brain refused the change"))
        if (w["capture"], w["pins"]) != (stored["capture"], stored["pins"]):
            pinned_image(data_dir, ticket["id"]).unlink(missing_ok=True)   # stale: the browser uploads a fresh one
            pinned_for(data_dir, ticket["id"]).unlink(missing_ok=True)
    if names_capture:
        relink(store, ticket["id"], w["capture"])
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
    header = req.headers.get(PINNED_FOR)
    if not header:
        raise Fail(400, f"{PINNED_FOR}: <capture id>:<pins_fingerprint> is required")
    path = pinned_image(_data_dir(req), ticket["id"])
    with _pinned_lock:
        # read again under the lock: a PATCH that changed the capture or pins has finished, or waits
        _, ticket = load_issue(fresh_resolver(), req.params["id"])
        now = drawn_for(issues.parse_writeup(ticket.get("description")))
        if now is None:
            raise Fail(409, "the issue has no screenshot or no pins, so it has no pinned copy")
        if header != now:
            raise Fail(409, f"the image was drawn for {header}; the issue now has {now}")
        path.parent.mkdir(parents=True, exist_ok=True)
        captures._write_atomic(path, req.body)
        # what it was drawn for, after the image: until this lands the image is not reported (issue_view)
        captures._write_atomic(pinned_for(_data_dir(req), ticket["id"]), now.encode("utf-8"))
    return 200, {"path": str(path.resolve())}


# -- spend, history, verify, the after screenshot (DASH-D1-010)

def registered_prefixes(pr) -> frozenset:
    """The ticket prefixes of every registered project, and SIMP (the brain's own)."""
    return frozenset({"SIMP", *(p.get("ticket_prefix") for p in pr.get_all_projects() if p.get("ticket_prefix"))})


def _spend(ticket_id: str, prefixes: frozenset) -> dict:
    try:
        return spend.of_ticket(ticket_id, prefixes)
    except spend.NotReady as exc:
        raise Fail(503, str(exc)) from None


NO_SPEND = {"tokens": 0, "main_tokens": 0, "subagent_tokens": 0, "sessions": 0}   # a ticket of_board does not name


def _board_spend(prefixes: frozenset) -> dict:
    try:
        return spend.of_board(prefixes)
    except spend.NotReady as exc:
        raise Fail(503, str(exc)) from None


def circling(attempts: int, main_tokens: int, limit: dict) -> bool:
    return attempts >= limit["attempts"] or main_tokens >= limit["tokens_k"] * 1000


def fix_rounds(status: str | None, notes: str | None) -> int:
    """The fix rounds the user saw (R-D32): 0 while the issue was never handed over for a check (not
    at pending_user_verification, no Verify note), else 1 + its Still broken notes."""
    outcomes = [e["result"] for e in note_entries(notes)]
    if status != VERIFY_FROM and not outcomes:
        return 0
    return 1 + outcomes.count("still broken")


def _when(text) -> str | None:
    dt = spend.instant(text)
    return spend.iso(dt) if dt else text


def note_entries(notes: str | None) -> list[dict]:
    """The history entries of the dashboard's Verify notes in a ticket's notes, oldest first:
    `Still broken (<date>)[: <text>]` and `Verified in the dashboard (<date>): <text>`."""
    text = notes or ""
    starts = list(_NOTE_RE.finditer(text))
    out = []
    for k, m in enumerate(starts):
        body = text[m.end():starts[k + 1].start() if k + 1 < len(starts) else len(text)]
        broken, verified = _STILL_BROKEN_RE.fullmatch(body), _VERIFIED_RE.fullmatch(body)
        if broken:
            result, summary = "still broken", broken.group(1) or ""
        elif verified:
            result, summary = "verified", verified.group(1)
        else:
            continue
        out.append({"session": None, "when": _when(m.group(1)), "tokens": 0, "result": result,
                    "summary": summary, "files": []})
    return out


def history(got: dict, ticket: dict) -> list[dict]:
    """Newest first: a `worked on` entry per session that mentions the ticket, and the Verify notes."""
    entries = [{"session": s["session"], "when": _when(s["first_at"]), "tokens": s["tokens"],
                "result": "worked on", "summary": s["prompt"], "files": list(s["files"])}
               for s in got["sessions"]]
    entries.extend(note_entries(ticket.get("notes")))
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    entries.sort(key=lambda e: spend.instant(e["when"]) or oldest, reverse=True)
    return entries


@answers
def get_spend(req: Request) -> tuple[int, dict]:
    pr = fresh_resolver()
    name, ticket = load_issue(pr, req.params["id"])
    got = _spend(ticket["id"], registered_prefixes(pr))
    attempts = fix_rounds(ticket.get("status"), ticket.get("notes"))
    limit = settings.circle_limit(_data_dir(req), name)
    return 200, {"tokens": got["tokens"], "main_tokens": got["main_tokens"], "subagent_tokens": got["subagent_tokens"],
                 "attempts": attempts, "sessions": len(got["sessions"]),
                 "circling": circling(attempts, got["main_tokens"], limit), "limit": limit,
                 "history": history(got, ticket)}


def _taken(store: captures.CaptureStore, ticket: dict) -> datetime | None:
    """When the issue's before screenshot was taken, else when the ticket was created (R-D31)."""
    before = issues.parse_writeup(ticket.get("description"))["capture"]
    capture = store.get(before) if before else None
    return spend.instant(capture.get("time")) if capture else spend.instant(ticket.get("created_at"))


@answers
def get_after(req: Request) -> tuple[int, dict]:
    pr = fresh_resolver()
    _, ticket = load_issue(pr, req.params["id"])
    store = _store(req)
    since = _taken(store, ticket)
    if since is None:
        return 200, {"capture": None, "since": None}
    before = issues.parse_writeup(ticket.get("description"))["capture"]
    after = []
    held: dict[str, str] | None = None   # read once, and only when a capture with no link is a candidate
    for capture in store.list():
        taken = spend.instant(capture.get("time"))
        if taken is None or taken <= since or capture["id"] == before:
            continue
        if capture.get("finding") is not None:
            continue   # a finding's screenshot: what failed, never the proof of a fix (ruling R-D52)
        if capture.get("issue"):
            if capture["issue"] != ticket["id"]:
                continue   # linked to another issue (ruling R-D23)
        else:
            if held is None:
                held = writeup_holders(pr, ticket["id"])
            if capture["id"] in held:
                continue   # another open issue's write-up names it
        after.append((taken, capture["id"], capture))
    return 200, {"capture": max(after, key=lambda a: a[:2])[2] if after else None, "since": spend.iso(since)}


def open_findings_refusal(tdb, ticket_id: str, target: str, error: str) -> dict | None:
    """The 409 body for the closure guard's open-findings refusal: a sentence naming the open findings
    (read from the ticket, not the text) and the brain's text as `detail`; None for any other refusal."""
    if not (error.startswith(GUARD_PREFIX) and OPEN_FINDINGS in error):
        return None
    got = tdb.get_ticket(ticket_id, target=target)
    findings = (got.get("ticket") or {}).get("findings") if got.get("success") else None
    seqs = [f"F{f['seq']}" for f in findings or [] if f.get("state") == "open"]
    if not seqs:
        return None
    one = len(seqs) == 1
    return {"error": f"{ticket_id} has {'an open finding' if one else 'open findings'} {', '.join(seqs)}: "
                     f"resolve {'it' if one else 'them'} first: fixed, accepted as a limit, or moved to "
                     f"{'its' if one else 'their'} own ticket (ask your agent), then verify again",
            "detail": error}


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")


def _append_note(tdb, ticket_id: str, note: str, target: str) -> dict | None:
    """ticket_db.append_note, tried NOTE_TRIES times (a locked tickets.db, say); None when every try failed."""
    for attempt in range(NOTE_TRIES):
        if attempt:
            time.sleep(NOTE_RETRY_S)
        try:
            got = tdb.append_note(ticket_id, note, target=target)
        except (sqlite3.Error, OSError):
            continue
        if got.get("success"):
            return got
    return None


@answers
def verify_issue(req: Request) -> tuple[int, dict]:
    body = _body(req, VERIFY_KEYS)
    result, note = body.get("result"), body.get("note")
    if result not in ("verified", "still broken"):
        raise Fail(400, 'result must be "verified" or "still broken"')
    text = "" if note is None else _text("note", note)
    name, ticket = load_issue(fresh_resolver(), req.params["id"])
    if ticket.get("status") != VERIFY_FROM:
        raise Fail(409, f"{ticket['id']} is {ticket.get('status')}: only an issue at {VERIFY_FROM} "
                        f"(fixed, waiting for your check) is verified")
    store, tdb = _store(req), ticket_db()
    if result == "verified":
        confirmed = text or VERIFIED_DEFAULT
        got = tdb.update_ticket(ticket["id"], target=name, user_confirmed=confirmed, status="done")
        if not got.get("success"):
            error = str(got.get("error") or "the brain refused the change")
            return 409, open_findings_refusal(tdb, ticket["id"], name, error) or {"error": error}
        # the brain's CLOSURE CONFIRMED note does not say it closed to done: this note does
        note = f"{VERIFIED_NOTE} ({_stamp()}): {confirmed}"
    else:
        stored, warning = still_broken(req, name, ticket, text, "open")
        if warning:
            return 200, {**issue_view(name, stored, store, _data_dir(req)), "warning": warning}
        return 200, issue_view(name, stored, store, _data_dir(req))
    noted = _append_note(tdb, ticket["id"], note, name)
    if noted is None:
        return 200, {**issue_view(name, got["ticket"], store, _data_dir(req)), "warning": _unnoted(got["ticket"], "Verified")}
    return 200, issue_view(name, noted["ticket"], store, _data_dir(req))


def _unnoted(stored: dict, kind: str) -> str:
    return (f"{stored['id']} is {stored.get('status')}, but its {kind} history entry could not be written to "
            f"the ticket's notes; the attempt count will not include this round")


def still_broken(req: Request, name: str, ticket: dict, text: str, status: str) -> tuple[dict, str | None]:
    """Verify's Still broken step for an issue at VERIFY_FROM, moving it to `status` (Verify: open; the
    Board: the column it was dropped on, DASH-D1-048 ruling memory #412): update_ticket(status, with a
    note the description too: the note at the top of Actual), then the `Still broken (<stamp>)[: <note>]`
    note fix_rounds counts. (the stored ticket, None), or with the warning when the note could not be
    written; Fail 400 for a write-up the note breaks, 409 for the brain's refusal (nothing changed)."""
    tdb = ticket_db()
    fields: dict = {"status": status}
    if text:
        w = issues.parse_writeup(ticket.get("description"))
        w["actual"] = f"{text}\n\n{w['actual']}" if w["actual"] else text
        error = issues.writeup_error(w)
        if error:
            raise Fail(400, error)
        fields["description"] = description(w, _store(req))
    got = tdb.update_ticket(ticket["id"], target=name, **fields)
    if not got.get("success"):
        raise Fail(409, str(got.get("error") or "the brain refused the change"))
    noted = _append_note(tdb, ticket["id"], f"{STILL_BROKEN} ({_stamp()})" + (f": {text}" if text else ""), name)
    if noted is None:
        return got["ticket"], _unnoted(got["ticket"], STILL_BROKEN)
    return noted["ticket"], None


register("GET", "/api/issues", list_issues)
register("POST", "/api/issues", create_issue)
register("GET", "/api/issues/:id", get_issue)
register("PATCH", "/api/issues/:id", patch_issue)
register("PUT", "/api/issues/:id/pinned-image", put_pinned_image)
register("GET", "/api/issues/:id/spend", get_spend)
register("GET", "/api/issues/:id/after", get_after)
register("POST", "/api/issues/:id/verify", verify_issue)
register("GET", "/api/templates", list_templates)
