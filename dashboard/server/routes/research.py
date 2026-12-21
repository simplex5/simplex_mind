"""Research (DASH-D1-082): each project's research files, read only.

    GET  /api/research?project=&q=      [{id, project, group, title, path_rel, updated, match?}]
    GET  /api/research/:project/:path   {id, project, group, title, path_rel, updated, sha256, text}

- A research file is a Markdown or HTML file under the project's own `research/` folder, at any depth
  (RESEARCH_GLOBS): a write-up of a research question. Anything else there (a PDF, a spreadsheet, a
  script, data) is left out by the globs alone. The dashboard never writes one.
- The index is server/docs.py's (the same walk, cache, 1 MB cap, skipped folders and symlink checks),
  with RESEARCH_GLOBS in place of the Docs globs, as routes/concepts.py does. An HTML file's title is
  its <title> (html_title), else the file name; the index's cached rows are never changed (copies).
  No `project`: every project whose folder exists, in /api/projects order; an unknown project is 404.
  Rows come newest first; the web sorts and filters. `q` searches as /api/docs does (docs.search).
- :path is the file's path_rel as ONE URL segment, checked as /api/docs/:project/:path checks it
  (routes/docs.py resolve_doc): a path out of the project's folder is 403, one the research index does
  not list is 404. The web shows an HTML file's text in a sandboxed frame with no scripts.
"""

import hashlib
import html
import re
from pathlib import Path

from server import docs
from server.app import Request, register
from server.routes.common import Fail, answers, fresh_resolver, project_or_404, projects_in_order
from server.routes.docs import _row, _testing_root, resolve_doc

RESEARCH_GLOBS = ("research/**/*.md", "research/**/*.html")
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title\s*>", re.IGNORECASE | re.DOTALL)


def html_title(text: str) -> str | None:
    """The page's <title> text, entities decoded and spaces collapsed; None when it has none."""
    m = _TITLE_RE.search(text)
    if not m:
        return None
    title = " ".join(html.unescape(m.group(1)).split())
    return title or None


def _titled(doc: dict) -> dict:
    if not doc["path_rel"].lower().endswith(".html"):
        return doc
    title = html_title(doc["text"])
    return {**doc, "title": title} if title else doc


def research_index(project: dict, data_dir: Path | None = None) -> list[dict]:
    """The project's research files, newest first."""
    found = docs.project_docs(project, RESEARCH_GLOBS, _testing_root(project))
    return sorted((_titled(d) for d in found), key=lambda d: (-d["mtime"], d["path_rel"]))


@answers
def list_research(req: Request) -> tuple[int, list]:
    pr = fresh_resolver()
    name = req.query.get("project") or None
    projects = [project_or_404(pr, name)] if name else projects_in_order(pr)
    found: list[dict] = []
    for project in projects:
        if Path(project["path"]).is_dir():
            found.extend(research_index(project))
    q = (req.query.get("q") or "").strip()
    if not q:
        return 200, [_row(d) for d in found]
    return 200, [_row(d, where) for d, where in docs.search(found, q)]


@answers
def get_research(req: Request) -> tuple[int, dict]:
    _, doc, file = resolve_doc(req.params["project"], req.params["path"], req.data_dir, index=research_index, what="research")
    try:
        if file.stat().st_size > docs.MAX_BYTES:
            raise Fail(404, f"{doc['path_rel']} is over 1 MB")
        data = file.read_bytes()
    except OSError as exc:
        raise Fail(404, f"{doc['path_rel']}: {exc.strerror or exc}") from None
    return 200, {**_row(doc), "sha256": hashlib.sha256(data).hexdigest(), "text": data.decode("utf-8", errors="replace")}


register("GET", "/api/research", list_research)
register("GET", "/api/research/:project/:path", get_research)
