"""Review > Docs & notes (DASH-D1-032): each project's docs, read only.

    GET  /api/docs?project=&q=          [{id, project, group, title, path_rel, updated, match?}]
    GET  /api/docs/:project/:path       {id, project, group, title, path_rel, updated, sha256, text}
    POST /api/docs/open                 body {project, path_rel} -> {opened: path_rel}

- The index is server/docs.py's, per registered project, by the project's own `doc_globs` in
  data/settings.json or docs.DEFAULT_GLOBS, the project's testing tree left out (paths.testing_root).
  No `project`: every project whose folder exists, in /api/projects order; an unknown project is 404.
  Rows run group by group (Specs, Notes, Records, Session logs), newest first within a group; the web
  sorts and filters.
- `q`: the docs every word of it is in (title, path or text, case-insensitive), title hits first,
  then path hits, then text hits (docs.search); each row then carries `match`: "title", "path" or "text".
- :path is the doc's path_rel as ONE URL segment (`docs%2Fspecs%2Fa.md`: the route table matches one
  segment per `:name`). It is resolved (symlinks followed) and must stay inside the project's folder:
  an absolute path, a `..` that leaves it, or a symlink out is 403 {"error": "path refused"}
  (CLAUDE.md.ref, Rules of the data 4). A path inside it that the index does not list is 404, so
  only what the Docs list shows can be read. text is the file's text as stored ("\\r\\n" kept);
  sha256 is the hex SHA-256 of its bytes.
- Open in editor: the same path checks, then the file is handed to this machine's opener (opener()):
  `xdg-open <file>` on Linux and `open <file>` on macOS, each started in its own session, or
  `os.startfile(<file>)` on Windows (DASH-D1-070); 501 on any other platform, and 501 when xdg-open or
  open is not installed. A process opener is waited on for up to OPEN_WAIT_S (2 s): a non-zero exit by
  then (no program for the file, no display) is 502 with its status and its last stderr line; still
  running or exit 0 is 200. os.startfile returns at once: an error it raises (no program is associated
  with the file) is 502 with its words. The POST passes the Origin check and needs the token like every
  write. Nothing is ever written to a doc: attaching one to an issue is the issue's own PATCH (`docs`,
  routes/issues.py).
"""

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from server import docs, paths, settings
from server.app import Request, register
from server.routes.common import Fail, answers, fresh_resolver, project_or_404, projects_in_order

ROW_KEYS = ("id", "project", "group", "title", "path_rel", "updated")


def _testing_root(project: dict) -> Path | None:
    try:
        return paths.testing_root(project["name"])
    except paths.UnknownProject:
        return None


def index_of(project: dict, data_dir: Path | None) -> list[dict]:
    """The project's docs, by its own globs or the defaults."""
    globs = settings.doc_globs(data_dir, project["name"]) or docs.DEFAULT_GLOBS
    return docs.project_docs(project, tuple(globs), _testing_root(project))


def _row(doc: dict, match: str | None = None) -> dict:
    row = {k: doc[k] for k in ROW_KEYS}
    if match:
        row["match"] = match
    return row


@answers
def list_docs(req: Request) -> tuple[int, list]:
    pr = fresh_resolver()
    name = req.query.get("project") or None
    projects = [project_or_404(pr, name)] if name else projects_in_order(pr)
    found: list[dict] = []
    for project in projects:
        if Path(project["path"]).is_dir():
            found.extend(index_of(project, req.data_dir))
    q = (req.query.get("q") or "").strip()
    if not q:
        return 200, [_row(d) for d in found]
    return 200, [_row(d, where) for d, where in docs.search(found, q)]


def resolve_doc(project_name: str, path_rel: str, data_dir: Path | None, index=None, what: str = "docs") -> tuple[dict, dict, Path]:
    """(project, doc, file) for a doc of the project's index; Fail 404 (unknown project, not indexed) or
    403 (a path that is absolute, or whose real path leaves the project's folder). Both the path as sent
    and the normalised path the index lists are resolved and checked; `file` is the real path of the
    normalised one, the file read or opened, so the path used is the path checked. `index` (project,
    data_dir) -> docs is the index looked in, index_of by default (the Concepts page passes its own,
    routes/concepts.py); `what` names it in the 404."""
    pr = fresh_resolver()
    project = project_or_404(pr, project_name)
    root = Path(project["path"])
    if not isinstance(path_rel, str) or not path_rel or "\0" in path_rel or Path(path_rel).is_absolute() \
            or path_rel.startswith(("/", "\\")):
        raise Fail(403, "path refused")
    try:
        real, real_root = (root / path_rel).resolve(), root.resolve()
    except (OSError, RuntimeError):
        raise Fail(403, "path refused") from None
    if not real.is_relative_to(real_root):
        raise Fail(403, "path refused")
    normal = os.path.normpath(path_rel).replace(os.sep, "/")
    try:
        used = (root / normal).resolve()
    except (OSError, RuntimeError):
        raise Fail(403, "path refused") from None
    if not used.is_relative_to(real_root):
        raise Fail(403, "path refused")
    doc = docs.find((index or index_of)(project, data_dir), normal) if root.is_dir() else None
    if doc is None:
        raise Fail(404, f"{path_rel} is not in the {what} index of {project['name']}")
    return project, doc, used


@answers
def get_doc(req: Request) -> tuple[int, dict]:
    _, doc, file = resolve_doc(req.params["project"], req.params["path"], req.data_dir)
    try:
        if file.stat().st_size > docs.MAX_BYTES:
            raise Fail(404, f"{doc['path_rel']} is over 1 MB")
        data = file.read_bytes()
    except OSError as exc:
        raise Fail(404, f"{doc['path_rel']}: {exc.strerror or exc}") from None
    return 200, {**_row(doc), "sha256": hashlib.sha256(data).hexdigest(), "text": data.decode("utf-8", errors="replace")}


STARTFILE = "os.startfile"   # opener() on Windows: the file's own program, no process to wait on


def opener() -> str | None:
    """What Open in editor hands a file to here: "xdg-open" (Linux), "open" (macOS), STARTFILE (Windows),
    None on any other platform."""
    if sys.platform.startswith("linux"):
        return "xdg-open"
    if sys.platform == "darwin":
        return "open"
    if sys.platform == "win32":
        return STARTFILE
    return None


def opener_available() -> bool:
    """Whether Open in editor can run on this platform."""
    return opener() is not None


OPEN_WAIT_S = 2   # how long Open in editor waits for a process opener to exit and report a failure


class OpenFailed(Exception):
    """The opener failed within OPEN_WAIT_S (a non-zero exit, or os.startfile's error); the message names it."""


XDG_OPEN_EXITS = {1: "bad command line", 2: "the file does not exist", 3: "no program to open it was found",
                  4: "the program failed to open it"}


def launch(file: Path) -> None:
    """Hand `file` to opener(). On Windows os.startfile, which returns at once; any error it raises is
    OpenFailed with its words (a missing file included, so it never reads as a missing opener).
    Elsewhere `xdg-open <file>` or `open <file>` in its own session, no terminal (FileNotFoundError when
    the program is not installed). It is waited on for OPEN_WAIT_S at most: an exit with a non-zero status
    by then raises OpenFailed with the opener's own words; still running (the editor it started holds it)
    or exit 0 is success. stderr goes to a temporary file, never a pipe, so a long-running child can never
    block on it."""
    program = opener()
    if program == STARTFILE:
        try:
            os.startfile(str(file))
        except OSError as exc:
            raise OpenFailed(f"os.startfile failed: {exc.strerror or exc}") from None
        return
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen([program, str(file)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=err, start_new_session=True, close_fds=True)
        try:
            code = proc.wait(timeout=OPEN_WAIT_S)
        except subprocess.TimeoutExpired:
            return
        if code == 0:
            return
        err.seek(0)
        said = err.read(4000).decode("utf-8", errors="replace").strip()
        last = said.splitlines()[-1].strip() if said else ""
        what = XDG_OPEN_EXITS.get(code, "it failed") if program == "xdg-open" else "it failed"
        raise OpenFailed(f"{program} exited with status {code} ({what})" + (f": {last}" if last else ""))


@answers
def open_doc(req: Request) -> tuple[int, dict]:
    body = req.body
    if not isinstance(body, dict) or set(body) != {"project", "path_rel"} \
            or not isinstance(body["project"], str) or not isinstance(body["path_rel"], str):
        raise Fail(400, 'body must be {"project": "<name>", "path_rel": "<path relative to the project folder>"}')
    _, doc, file = resolve_doc(body["project"], body["path_rel"], req.data_dir)
    if not opener_available():
        raise Fail(501, f"Open in editor has no program to open files with on this platform ({sys.platform})")
    program = opener()
    try:
        launch(file)
    except FileNotFoundError:
        raise Fail(501, f"Open in editor runs {program}, which is not installed on this machine") from None
    except OpenFailed as exc:
        raise Fail(502, f"Could not open {doc['path_rel']}: {exc}") from None
    except OSError as exc:
        raise Fail(500, f"{program} could not start: {exc}") from None
    return 200, {"opened": doc["path_rel"]}


register("GET", "/api/docs", list_docs)
register("GET", "/api/docs/:project/:path", get_doc)
register("POST", "/api/docs/open", open_doc)
