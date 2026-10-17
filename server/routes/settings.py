"""The dashboard's settings (DASH-D1-008): today only the folder the screenshot watcher polls.

    GET /api/settings   {watch_folder, watch_folder_display, watch_folder_exists}
    PUT /api/settings   body {watch_folder: "<absolute path, ~ allowed>"} -> the same

PUT writes data/settings.json and nothing else, and moves the running watcher to the new folder
(its watch starts again there, so the folder's older files are not imported). A path that is not
absolute or not an existing folder is 400 and changes nothing.
"""

from pathlib import Path

from server import captures, settings
from server.app import Request, register
from server.routes.common import Fail, answers


def _data_dir(req: Request) -> Path:
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    return req.data_dir


def _answer(stored: dict) -> dict:
    folder = stored["watch_folder"]
    return {"watch_folder": folder, "watch_folder_display": settings.display_path(folder),
            "watch_folder_exists": Path(folder).is_dir()}


@answers
def get_settings(req: Request) -> tuple[int, dict]:
    return 200, _answer(settings.load(_data_dir(req)))


@answers
def put_settings(req: Request) -> tuple[int, dict]:
    body = req.body
    raw = body.get("watch_folder") if isinstance(body, dict) else None
    if not isinstance(raw, str) or not raw.strip():
        raise Fail(400, 'body must be {"watch_folder": "<absolute path>"}')
    data_dir = _data_dir(req)
    try:
        stored = settings.save_watch_folder(data_dir, raw)
    except settings.BadFolder as exc:
        raise Fail(400, str(exc)) from None
    watcher = captures.watcher_for(data_dir)
    if watcher is not None:
        watcher.set_folder(Path(stored["watch_folder"]))
    return 200, _answer(stored)


register("GET", "/api/settings", get_settings)
register("PUT", "/api/settings", put_settings)
