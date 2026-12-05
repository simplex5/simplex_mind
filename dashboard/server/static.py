"""Serve the built front end (web/dist) with an SPA fallback.

resolve(dist, url_path) -> (status, file or None):
    - the decoded path is resolved and must stay inside dist, else 404
    - an existing file inside dist is served
    - an unknown path without a dot falls back to index.html (client-side routes)
    - so does any unknown path under /checklists/: the runner's address ends in the checklist's
      file name (/checklists/:project/:date/:name, name `*-manual-tests.md`), which has a dot
    - anything else is 404
Without a build (no dist/index.html) every static GET is 503 and says to run npm run build.
"""

import mimetypes
from pathlib import Path
from urllib.parse import unquote

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".json": "application/json",
    ".map": "application/json",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

NOT_BUILT = "web/dist is not built: run npm run build in web/"
# Client routes whose last segment may hold a dot; every unknown path under them is the app.
CLIENT_PREFIXES = ("checklists",)


def content_type(path: Path) -> str:
    known = CONTENT_TYPES.get(path.suffix.lower())
    if known:
        return known
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def built(dist: Path) -> bool:
    return (dist / "index.html").is_file()


def resolve(dist: Path, url_path: str) -> tuple[int, Path | None]:
    """Map a URL path (no query) to a file inside dist. Returns (200, file), (404, None) or (503, None)."""
    if not built(dist):
        return 503, None
    root = dist.resolve()
    rel = unquote(url_path).lstrip("/")
    try:
        target = (root / rel).resolve()
    except (OSError, ValueError):
        return 404, None
    if not target.is_relative_to(root):
        return 404, None
    if target.is_file():
        return 200, target
    if "." not in Path(rel).name or rel.split("/", 1)[0] in CLIENT_PREFIXES:
        return 200, root / "index.html"
    return 404, None
