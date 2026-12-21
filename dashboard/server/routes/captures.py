"""Screenshot captures (DASH-D1-008): the inbox the watcher and paste/drop fill, under data/captures/.

    GET   /api/captures[?unassigned=1]   [Capture], newest first; unassigned=1: only those without an issue
    POST  /api/captures                  the image's own bytes as the body, its own Content-Type,
                                         X-Filename: <original name, percent-encoded> and
                                         X-Capture-Via: pasted | dropped -> Capture
    PATCH /api/captures/:id              body {issue: "<issue id>" | null} -> Capture
    GET   /api/captures/:id/image        the stored image, with its Content-Type
    DELETE /api/captures/:id[?dry_run=1] -> {trash, remove, original, original_kept, issue, context}
    POST  /api/captures/:id/duplicate    no body -> the new Capture
    POST  /api/captures/:id/context      body {console: [{time, kind, text}], network: [{method, url, status, ms}],
                                         page?: {origin, url}, window_s?} -> the stored Context (DASH-D1-011)
    GET   /api/captures/:id/context      -> the stored Context

Capture = {id, name, path, w, h, time, issue, source, via} (server/captures.py); a row of the list also
carries has_context (whether the capture has a stored context). The POST is raw bytes rather
than multipart: the standard library has no multipart parser without the deprecated cgi module.
Its type is read from the bytes (415 {"error": "not a PNG, JPEG or WebP image"} otherwise, whatever
the Content-Type says); over 25 MB is 413. Like every write it passes the Origin check, and like
every /api route the image needs the X-SM-Token header, so the page fetches it as a Blob. An
unknown id is 404. PATCH stores the issue id as given; P6 gives issues their ids. The POST's via is
X-Capture-Via (how the page took it: a paste or a drop); any other value, or none, is stored as
`pasted` (DASH-D1-022).

DELETE never removes an image for good: one copy goes to the system trash (CaptureStore.delete()).
When CaptureStore.original() says the original belongs (the watched folder is the one
data/settings.json names), the original is moved to the trash and the stored copy unlinked;
otherwise the stored copy is moved to the trash under the capture's name. The json is removed last.
`trash` lists the paths moved to the trash, `remove` the image copies unlinked, `original` the original's path
or null, `original_kept` why an original was refused, or null, `context` the capture's context file
unlinked with it (never to the trash, never in `remove`), or null. dry_run=1 moves nothing and answers
what would happen. A move that fails answers 500 with the reason and deletes nothing; a platform
without a system trash answers 501. DELETE passes the Origin check like every write. The duplicate
is a new capture of the stored bytes (CaptureStore.duplicate()). DELETE also removes the capture's
context file (not to the trash: it is the dashboard's own record) and names it in `context`.

The context (rulings R-D36, R-D37) comes from the browser extension: Context = {capture, received, page,
window_s, console, network} (captures.clean_context()). It is stored as data/captures/<id>.context.json,
written atomically; a second POST for the same capture replaces the first. A field of the wrong shape
is 400 with the field named; request URLs and page.url lose their query string, fragment and
credentials (`user:pass@`), and so does every URL inside a console text, absolute or relative, its
query and fragment running to the next white space whatever they hold (a trailing `:line:col` kept);
page.origin is kept only as scheme://host[:port], else null; each
console text is cut to 2,000 characters and the newest 200 lines are kept; a status of 0 is a failed
request. The body is at most 1 MB (413). An unknown capture is 404, and GET of a capture without a
context too. The POST is the one write that also accepts a Chrome extension's Origin,
`chrome-extension://` + 32 lowercase letters (@extension_origin, server/app.py); like every /api route
it needs the X-SM-Token header.
"""

import json
import re
import time
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import unquote

from server import captures, settings
from server.app import Raw, Request, extension_origin, raw_body, register
from server.routes.common import Fail, answers, int_param

NAME_MAX = 200
UPLOAD_VIAS = ("pasted", "dropped")   # the X-Capture-Via values an upload may give; anything else is pasted
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _store(req: Request) -> captures.CaptureStore:
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    return captures.CaptureStore(req.data_dir)


def upload_name(header: str | None, ext: str, now: float) -> str:
    """The original file name from X-Filename (percent-encoded UTF-8), its folder dropped; a
    missing or blank one becomes `Pasted HH:MM:SS.<ext>` (local time), as the prototype names a paste."""
    name = _CONTROL.sub("", unquote(header or "")).strip()
    name = PureWindowsPath(PurePosixPath(name).name).name.strip()
    if not name or name in (".", ".."):
        return "Pasted " + time.strftime("%H:%M:%S", time.localtime(now)) + "." + ext
    return name[:NAME_MAX]


def upload_via(header: str | None) -> str:
    """How an upload came in, from X-Capture-Via: `pasted` or `dropped`; anything else, or none, is `pasted`."""
    via = (header or "").strip()
    return via if via in UPLOAD_VIAS else "pasted"


@answers
def list_captures(req: Request) -> tuple[int, list]:
    store = _store(req)
    rows = store.list()
    if int_param(req.query, "unassigned", 0):
        rows = [c for c in rows if not c.get("issue")]
    return 200, [{**c, "has_context": store.has_context(c["id"])} for c in rows]


@raw_body(captures.MAX_BYTES)
@answers
def post_capture(req: Request) -> tuple[int, dict]:
    data: bytes = req.body
    info = captures.image_info(data)
    if info is None:
        raise Fail(415, captures.NOT_AN_IMAGE)
    now = time.time()
    return 200, _store(req).add(data, upload_name(req.headers.get("X-Filename"), info[0], now), now,
                                via=upload_via(req.headers.get("X-Capture-Via")))


@answers
def patch_capture(req: Request) -> tuple[int, dict]:
    body = req.body
    issue = body.get("issue", ...) if isinstance(body, dict) else ...
    if issue is not None and (not isinstance(issue, str) or not issue.strip()):
        raise Fail(400, 'body must be {"issue": "<issue id>" | null}')
    got = _store(req).set_issue(req.params["id"], issue)
    if got is None:
        raise Fail(404, "no such capture")
    return 200, got


@answers
def capture_image(req: Request) -> tuple[int, Raw]:
    got = _store(req).image(req.params["id"])
    if got is None:
        raise Fail(404, "no such capture")
    data, ctype = got
    return 200, Raw(data, ctype)


@answers
def delete_capture(req: Request) -> tuple[int, dict]:
    store = _store(req)
    folder = Path(settings.load(req.data_dir)["watch_folder"])
    try:
        got = store.delete(req.params["id"], folder, dry_run=bool(int_param(req.query, "dry_run", 0)))
    except captures.TrashUnsupported as exc:
        raise Fail(501, str(exc)) from None
    except captures.TrashFailed as exc:
        raise Fail(500, str(exc)) from None
    if got is None:
        raise Fail(404, "no such capture")
    return 200, got


@answers
def duplicate_capture(req: Request) -> tuple[int, dict]:
    got = _store(req).duplicate(req.params["id"])
    if got is None:
        raise Fail(404, "no such capture")
    return 200, got


@extension_origin
@raw_body(captures.CONTEXT_MAX_BYTES)
@answers
def post_context(req: Request) -> tuple[int, dict]:
    # the body is taken as bytes so the 1 MB cap holds before anything is parsed
    store = _store(req)
    cid = req.params["id"]
    if store.get(cid) is None:
        raise Fail(404, "no such capture")
    try:
        body = json.loads(req.body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Fail(400, f"body is not JSON: {exc}") from None
    try:
        context = captures.clean_context(body, cid, time.time())
    except captures.BadContext as exc:
        raise Fail(400, str(exc)) from None
    got = store.set_context(cid, context)
    if got is None:
        raise Fail(404, "no such capture")
    return 200, got


@answers
def get_context(req: Request) -> tuple[int, dict]:
    store = _store(req)
    cid = req.params["id"]
    if store.get(cid) is None:
        raise Fail(404, "no such capture")
    got = store.get_context(cid)
    if got is None:
        raise Fail(404, "no context for this capture")
    return 200, got


register("GET", "/api/captures", list_captures)
register("POST", "/api/captures", post_capture)
register("PATCH", "/api/captures/:id", patch_capture)
register("GET", "/api/captures/:id/image", capture_image)
register("DELETE", "/api/captures/:id", delete_capture)
register("POST", "/api/captures/:id/duplicate", duplicate_capture)
register("POST", "/api/captures/:id/context", post_context)
register("GET", "/api/captures/:id/context", get_context)
