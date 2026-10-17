"""The dashboard's settings (DASH-D1-008, DASH-D1-010): the folder the screenshot watcher polls, and
each project's circle limit.

    GET /api/settings   {watch_folder, watch_folder_display, watch_folder_exists,
                         circle_limit: {"<project>": {attempts, tokens_k}}, settings_error}
    PUT /api/settings   body {watch_folder?: "<absolute path, ~ allowed>",
                              circle_limit?: {"<project>": {attempts, tokens_k} | null}} -> the same

circle_limit names every registered project, each with its own limit or, when the user has set
none, the default {attempts: 3, tokens_k: 80} (server/settings.py, ruling R-D31). An issue is
circling once its attempts or its tokens reach the limit (routes/issues.py, spend).

PUT writes data/settings.json and nothing else. The body names at least one of the two settings and
nothing else (400 otherwise). watch_folder moves the running watcher to the new folder (its watch
starts again there, so the folder's older files are not imported); a path that is not absolute or
not an existing folder is 400. circle_limit sets the limits of the projects it names, each
{attempts, tokens_k} of whole numbers from 1, or null to go back to the default; the projects it
does not name keep theirs. A bad limit or an unknown project is 400. Everything is checked before
anything is written, so a refused PUT changes nothing.

A data/settings.json that does not parse (server/settings.py Unreadable) is never overwritten: a PUT
is 409 with the reason and writes nothing, and every answer meanwhile holds the defaults with the
reason in settings_error (null while the file reads, or is not there yet).
"""

from pathlib import Path

from server import captures, settings
from server.app import Request, register
from server.routes.common import Fail, answers, fresh_resolver, projects_in_order

PUT_KEYS = {"watch_folder", "circle_limit"}


def _data_dir(req: Request) -> Path:
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    return req.data_dir


def _answer(data_dir: Path) -> dict:
    folder = settings.load(data_dir)["watch_folder"]
    stored = settings.circle_limits(data_dir)
    limits = {p["name"]: stored.get(p["name"]) or dict(settings.CIRCLE_LIMIT_DEFAULT)
              for p in projects_in_order(fresh_resolver())}
    return {"watch_folder": folder, "watch_folder_display": settings.display_path(folder),
            "watch_folder_exists": Path(folder).is_dir(), "circle_limit": limits,
            "settings_error": settings.unreadable(data_dir)}


@answers
def get_settings(req: Request) -> tuple[int, dict]:
    return 200, _answer(_data_dir(req))


@answers
def put_settings(req: Request) -> tuple[int, dict]:
    body = req.body
    if not isinstance(body, dict) or not body or set(body) - PUT_KEYS:
        raise Fail(400, 'body must be {"watch_folder"?: "<absolute path>", '
                        '"circle_limit"?: {"<project>": {"attempts": n, "tokens_k": n} | null}}')
    data_dir = _data_dir(req)
    limits = None
    if "circle_limit" in body:
        try:
            limits = settings.check_circle_limits(body["circle_limit"])
        except settings.BadLimit as exc:
            raise Fail(400, str(exc)) from None
        pr = fresh_resolver()
        unknown = sorted(name for name in limits if not pr.get_project(name))
        if unknown:
            raise Fail(400, f"circle_limit: unknown project(s) {', '.join(unknown)}")
    if "watch_folder" in body:
        raw = body["watch_folder"]
        if not isinstance(raw, str) or not raw.strip():
            raise Fail(400, 'watch_folder must be "<absolute path>"')
        try:
            stored = settings.save_watch_folder(data_dir, raw)
        except settings.BadFolder as exc:
            raise Fail(400, str(exc)) from None
        except settings.Unreadable as exc:
            raise Fail(409, str(exc)) from None
        watcher = captures.watcher_for(data_dir)
        if watcher is not None:
            watcher.set_folder(Path(stored["watch_folder"]))
    if limits is not None:
        try:
            settings.save_circle_limits(data_dir, limits)
        except settings.Unreadable as exc:
            raise Fail(409, str(exc)) from None
    return 200, _answer(data_dir)


register("GET", "/api/settings", get_settings)
register("PUT", "/api/settings", put_settings)
