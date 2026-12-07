"""GET /api/rounds: a ticket's manual-test rounds (DASH-D1-031). Read only.

    /api/rounds?ticket=<ID>            the rounds of the checklists that are <ID>'s own
    /api/rounds?project=<p>&slug=<s>   the rounds of project <p>'s checklists named <slug>
    /api/rounds                        no rounds, only the picker
        -> {rounds: [{n, date, file: {project, path_rel, name, number}, slug, note, pending, live,
                      results: {stepId: "pass" | "fail" | null}, steps: [{id, title}]}],
            tickets: [{id, project, rounds, newest}]}

- A round is one manual-test checklist (`*-manual-tests.md`) of a registered project's testing
  tree, pending or completed: the files the checklist routes list (routes/checklists.py), less a
  file whose real path leaves the tree. A checklist is a round of each ticket that names it as its
  own (routes/checklists.py round_ids, ruling R-D38 as widened 2026-10-17): an id of its `# Title`
  line, an id of its "closes only on your marks" sentence, or a ticket whose database records this
  file as its checklist. An id anywhere else (the Branch under test line, a passing mention in the
  intro, a step citing another ticket) does not make it a round of that ticket; the checklist list's
  ticket_ids still hold every id the file cites. slug is the file name's (`NN-YYYY-MM-DD_<slug>-manual-tests.md`).
- Rounds run oldest first: by date (the day folder, else the file name's date; none first), then
  file name, then project. n is the round's place in that order, from "01": the file name's own
  `NN-` is the day's sequence number, not a round of this ticket; it is file.number ("07"), or null
  for a name without one, so a card can show both ("ROUND 01 · FILE 07").
- results: every step of the checklist (server/checklist_steps.py, the runner's ids), as the
  runner would show it. A completed checklist's from its `_reviewed.md` twin (server/rounds.py
  twin_results: an x is pass, a Seen block without one is fail, an Evidence block without one is
  unmarked, ruling R-D40), every step unmarked without a twin. A pending one's from the runner's
  marks in data/marks/, each kept only on the step it was made on (ruling R-D10); with no marks
  file, from its twin, as the runner reads it. A step not marked is null. live is true on the newest pending round only.
- note is the checklist's `# Title`; steps are its steps in file order, with the runner's titles.
- tickets: every ticket id that has a round, with its round count, the date of its newest round,
  and its project: the project its prefix names in projects.yaml, else the project holding its
  newest round. Ordered by id.
- A slug without a project, or a project without a slug, is 400; an unknown project 404.
- Nothing is written: no marks file, twin, database or cache.
"""

from pathlib import Path

from server import checklist_steps, paths, rounds
from server.app import Request, register
from server.routes.checklists import (_date_of, completed_files, decode_exact, path_rel, pending_files, recorded_checklists,
                                      reviewed_twin, round_ids)
from server.routes.common import Fail, answers, fresh_resolver, project_or_404, projects_in_order


def _files(project: dict) -> list[tuple[Path, bool]]:
    """(checklist, pending) for every checklist of the project's testing tree, by the checklist list's own rules."""
    return [(p, True) for p in pending_files(project)] + [(p, False) for p in completed_files(project)]


def _read(path: Path) -> str | None:
    try:
        return decode_exact(path.read_bytes())
    except OSError:
        return None


def _catalogue(projects: list[dict], recorded: dict[Path, list[str]]) -> list[dict]:
    """Every checklist of every project, read once: its project, file, pending, day folder, ids, slug, text."""
    out = []
    for project in projects:
        root = paths.testing_root(project["name"])
        for path, pending in _files(project):
            text = _read(path)
            if text is None:
                continue
            _, slug, name_date = rounds.name_parts(path.name)
            folder = _date_of(root, path, pending)
            out.append({"project": project, "path": path, "pending": pending, "folder": folder,
                        "date": folder or name_date, "slug": slug, "text": text,
                        "tickets": round_ids(path, text, recorded)})
    return out


def _order(c: dict) -> tuple:
    return (c["date"] or "", c["path"].name, c["project"]["name"])


def _round(c: dict, n: int, live: bool, marks_root: Path | None) -> dict:
    project, path = c["project"], c["path"]
    steps = checklist_steps.steps(c["text"])
    got = None
    if c["pending"] and c["folder"] and marks_root is not None:
        got = rounds.marks_results(marks_root / project["name"] / c["folder"] / (path.name + ".json"), steps)
    if got is None:
        twin = _read(reviewed_twin(path)) if reviewed_twin(path).is_file() else None
        marked = rounds.twin_results(twin) if twin is not None else {}
        got = {s["id"]: marked.get(s["id"]) for s in steps}
    return {
        "n": f"{n:02d}",
        "date": c["date"],
        "file": {"project": project["name"], "path_rel": path_rel(path, Path(project["path"])), "name": path.name,
                 "number": rounds.name_parts(path.name)[0]},
        "slug": c["slug"],
        "note": rounds.doc_title(c["text"]),
        "pending": c["pending"],
        "live": live,
        "results": {s["id"]: got.get(s["id"]) for s in steps},
        "steps": [{"id": s["id"], "title": s["title"]} for s in steps],
    }


def _tickets(pr, catalogue: list[dict]) -> list[dict]:
    by_id: dict[str, list[dict]] = {}
    for c in catalogue:
        for tid in c["tickets"]:
            by_id.setdefault(tid, []).append(c)
    out = []
    for tid, held in sorted(by_id.items()):
        newest = max(held, key=_order)
        out.append({"id": tid, "project": pr.infer_project_from_prefix(tid) or newest["project"]["name"],
                    "rounds": len(held), "newest": newest["date"]})
    return out


@answers
def list_rounds(req: Request) -> tuple[int, dict]:
    pr = fresh_resolver()
    ticket = (req.query.get("ticket") or "").strip()
    slug = (req.query.get("slug") or "").strip()
    name = (req.query.get("project") or "").strip()
    if bool(slug) != bool(name):
        raise Fail(400, "slug and project go together: ?project=<name>&slug=<slug>")
    if name:
        project_or_404(pr, name)
    catalogue = _catalogue([p for p in projects_in_order(pr) if Path(p["path"]).is_dir()], recorded_checklists(pr))
    if ticket:
        chosen = [c for c in catalogue if ticket in c["tickets"]]
    elif slug:
        chosen = [c for c in catalogue if c["project"]["name"] == name and c["slug"] == slug]
    else:
        chosen = []
    chosen.sort(key=_order)
    live = max((i for i, c in enumerate(chosen) if c["pending"]), default=None)
    marks_root = req.data_dir / "marks" if req.data_dir is not None else None
    return 200, {
        "rounds": [_round(c, i + 1, i == live, marks_root) for i, c in enumerate(chosen)],
        "tickets": _tickets(pr, catalogue),
    }


register("GET", "/api/rounds", list_rounds)
