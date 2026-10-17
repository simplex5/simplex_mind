"""Screenshot captures (DASH-D1-008): the inbox the watcher and paste/drop fill, under data/captures/.

    GET   /api/captures[?unassigned=1]   [Capture], newest first; unassigned=1: only those without an issue
    POST  /api/captures                  the image's own bytes as the body, its own Content-Type,
                                         X-Filename: <original name, percent-encoded> and
                                         X-Capture-Via: pasted | dropped -> Capture
    PATCH /api/captures/:id              body {issue: "<issue id>" | null} -> Capture
    GET   /api/captures/:id/image        the stored image, with its Content-Type
    DELETE /api/captures/:id[?dry_run=1] -> {trash, remove, original, original_kept, issue}
    POST  /api/captures/:id/duplicate    no body -> the new Capture

Capture = {id, name, path, w, h, time, issue, source, via} (server/captures.py). The POST is raw bytes rather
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
`trash` lists the paths moved to the trash, `remove` those unlinked, `original` the original's path
or null, `original_kept` why an original was refused, or null. dry_run=1 moves nothing and answers
what would happen. A move that fails answers 500 with the reason and deletes nothing; a platform
without a system trash answers 501. DELETE passes the Origin check like every write. The duplicate
is a new capture of the stored bytes (CaptureStore.duplicate()).
"""

import re
import time
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import unquote

from server import captures, settings
from server.app import Raw, Request, raw_body, register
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
    rows = _store(req).list()
    if int_param(req.query, "unassigned", 0):
        rows = [c for c in rows if not c.get("issue")]
    return 200, rows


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


register("GET", "/api/captures", list_captures)
register("POST", "/api/captures", post_capture)
register("PATCH", "/api/captures/:id", patch_capture)
register("GET", "/api/captures/:id/image", capture_image)
register("DELETE", "/api/captures/:id", delete_capture)
register("POST", "/api/captures/:id/duplicate", duplicate_capture)
