"""Concepts (DASH-D1-080): each project's concept files, read only.

    GET  /api/concepts?project=&q=      [{id, project, group, title, path_rel, updated, match?}]
    GET  /api/concepts/:project/:path   {id, project, group, title, path_rel, updated, sha256, text}

- A concept is a Markdown file under the project's own `concepts/` folder, at any depth
  (CONCEPT_GLOBS): an idea the user is working on, such as a structure with its node diagram. The
  dashboard never writes one; the user or an agent writes it in the project's repo.
- The index is server/docs.py's (the same walk, cache, 1 MB cap, skipped folders and symlink checks),
  with CONCEPT_GLOBS in place of the Docs globs; the project's testing tree is left out as there.
  No `project`: every project whose folder exists, in /api/projects order; an unknown project is 404.
  Rows come newest first; the web sorts and filters. `q` searches as /api/docs does (docs.search).
- :path is the concept's path_rel as ONE URL segment, checked as /api/docs/:project/:path checks it
  (routes/docs.py resolve_doc): a path out of the project's folder is 403, one the concept index does
  not list is 404.
"""

import hashlib
from pathlib import Path

from server import docs
from server.app import Request, register
from server.routes.common import Fail, answers, fresh_resolver, project_or_404, projects_in_order
from server.routes.docs import _row, _testing_root, resolve_doc

CONCEPT_GLOBS = ("concepts/**/*.md",)


def concept_index(project: dict, data_dir: Path | None = None) -> list[dict]:
    """The project's concepts, newest first."""
    found = docs.project_docs(project, CONCEPT_GLOBS, _testing_root(project))
    return sorted(found, key=lambda d: (-d["mtime"], d["path_rel"]))


@answers
def list_concepts(req: Request) -> tuple[int, list]:
    pr = fresh_resolver()
    name = req.query.get("project") or None
    projects = [project_or_404(pr, name)] if name else projects_in_order(pr)
    found: list[dict] = []
    for project in projects:
        if Path(project["path"]).is_dir():
            found.extend(concept_index(project))
    q = (req.query.get("q") or "").strip()
    if not q:
        return 200, [_row(d) for d in found]
    return 200, [_row(d, where) for d, where in docs.search(found, q)]


@answers
def get_concept(req: Request) -> tuple[int, dict]:
    _, doc, file = resolve_doc(req.params["project"], req.params["path"], req.data_dir, index=concept_index, what="concepts")
    try:
        if file.stat().st_size > docs.MAX_BYTES:
            raise Fail(404, f"{doc['path_rel']} is over 1 MB")
        data = file.read_bytes()
    except OSError as exc:
        raise Fail(404, f"{doc['path_rel']}: {exc.strerror or exc}") from None
    return 200, {**_row(doc), "sha256": hashlib.sha256(data).hexdigest(), "text": data.decode("utf-8", errors="replace")}


register("GET", "/api/concepts", list_concepts)
register("GET", "/api/concepts/:project/:path", get_concept)
