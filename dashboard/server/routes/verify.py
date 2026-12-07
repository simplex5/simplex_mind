"""Review > Verify's second queue (DASH-D1-010): the checklist steps marked fail, to run again.

    GET /api/verify/failed-steps   [{project, date, name, path_rel, step_id, title, seen, issue}]

- Every step marked fail in the runner's marks (data/marks/<project>/<date>/<name>.json, written by
  routes/checklist_write.py and only read here) of a pending checklist: the checklists the checklist
  routes list as pending (checklist_audit.pending_checklists(), less any that leave the testing
  tree), of every project whose folder exists. A checklist outside <testing>/<YYYY-MM-DD>/ has no
  marks (the runner cannot open it) and a completed one is never listed.
- A mark counts only for the step it was made on, as the runner applies it (ruling R-D10): the step
  with the mark's id whose fingerprint is the mark's `fp` (server/checklist_steps.py). A mark for a
  step that is gone or has changed since, or from a file written before fingerprints, is left out.
  A marks file that cannot be read is passed over.
- step_id is the runner's step id, title the step's title as the runner shows it (bold markup
  kept), seen the evidence the user typed, issue the ticket id of the issue logged from the step,
  or of the ticket Add finding added the step's finding to (DASH-D1-009 F29; any type), or null. path_rel is relative to the project's folder as registered (not resolved), exactly as
  the checklist list gives it (routes/checklists.py path_rel), also when that folder is a symlink.
- Rows run newest checklist first (day, then name, highest first, as the checklist list), then in
  step order.
"""

import json
from pathlib import Path

from server import checklist_steps, paths
from server.app import Request, register
from server.routes.checklists import _date_of, _in_tree, decode_exact, path_rel
from server.routes.common import Fail, answers, checklist_audit, fresh_resolver, projects_in_order


def _failed_marks(file: Path) -> dict:
    """{step id: mark} for the fail marks of a marks file; {} when there is none or it is unreadable."""
    try:
        stored = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    marks = stored.get("marks") if isinstance(stored, dict) else None
    if not isinstance(marks, dict):
        return {}
    return {sid: m for sid, m in marks.items() if isinstance(m, dict) and m.get("state") == "fail"}


def _rows(project: dict, path: Path, date: str, failed: dict) -> list[dict]:
    try:
        text = decode_exact(path.read_bytes())
    except OSError:
        return []
    rel = path_rel(path, Path(project["path"]))   # as the checklist list: the folder as registered
    rows = []
    for step in checklist_steps.steps(text):
        mark = failed.get(step["id"])
        if mark is None or mark.get("fp") != step["fp"]:
            continue
        issue = mark.get("issue")
        rows.append({"project": project["name"], "date": date, "name": path.name, "path_rel": rel,
                     "step_id": step["id"], "title": step["title"],
                     "seen": mark.get("seen") if isinstance(mark.get("seen"), str) else "",
                     "issue": issue if isinstance(issue, str) else None})
    return rows


@answers
def failed_steps(req: Request) -> tuple[int, list]:
    if req.data_dir is None:
        raise Fail(500, "the server has no data folder")
    marks_root = req.data_dir / "marks"
    ca = checklist_audit()
    groups = []
    for project in projects_in_order(fresh_resolver()):
        if not Path(project["path"]).is_dir():
            continue
        root = paths.testing_root(project["name"])
        real_root = root.resolve()
        for path in ca.pending_checklists(project):
            if not _in_tree(real_root, path):
                continue
            date = _date_of(root, path, True)
            if date is None:
                continue
            failed = _failed_marks(marks_root / project["name"] / date / (path.name + ".json"))
            if failed:
                groups.append(((date, path.name), _rows(project, path, date, failed)))
    groups.sort(key=lambda g: g[0], reverse=True)
    return 200, [row for _, rows in groups for row in rows]


register("GET", "/api/verify/failed-steps", failed_steps)
