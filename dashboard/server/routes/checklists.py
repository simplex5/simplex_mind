"""GET /api/checklists and /api/checklists/:project/:date/:name.

    /api/checklists?project=
        [{project, name, date, path_rel, pending, ticket_ids, round_ticket_ids, verified_against,
          commits_since, cites_closed, reviewed_exists, checklists_enabled, machines, this_machine}]
    /api/checklists/:project/:date/:name
        {project, path_rel, pending, sha256, text, reviewed_text, finding_tickets}

- Pending checklists, and their staleness, are checklist_audit.audit(project, all_machines=True)'s: the
  `*-manual-tests.md` files not under a completed/ folder. commits_since is the number of
  commits under the Covers paths since the Verified-against sha, or null when the audit could
  not tell (no header, git failed); cites_closed is whether a cited ticket is done/wont_fix.
- Completed ones are <testing>/*/<completed>/*-manual-tests.md (pending false). Their sha and
  ticket ids come from checklist_audit's own header and ticket parsers; commits_since and
  cites_closed are null (they are not audited).
- ticket_ids are every ticket id the file cites; round_ticket_ids the tickets it is a round of on
  the Rounds page (DASH-D1-031), by round_ids(): the ids its `# Title` line or its "closes only on
  your marks" sentence names (server/rounds.py named_ids), then every ticket that records this file
  as its checklist (recorded_checklists).
- date is the day folder, or null for a checklist outside <testing>/<YYYY-MM-DD>/ (it cannot be
  opened by the file route). path_rel is relative to the project's folder as registered (not
  resolved), or the full path when the testing tree lies outside it; the file route gives the same
  path_rel as the list for the same file (as_registered), also through a symlinked folder.
- No `project`: every project whose folder exists, in /api/projects order. Rows run newest day
  first, then by name, highest first.
- The file route resolves through server/paths.py: 403 {"error": "path refused"} for anything
  that is not a checklist of that testing tree, 404 for a missing file or project. text and
  reviewed_text are the files exactly as stored: "\r\n" endings and a missing final newline are
  kept (read_text() would turn "\r\n" into "\n"), so the reviewed twin the browser builds from
  text can equal the file byte for byte. sha256 is the hex SHA-256 of the file's bytes: Send back
  returns it, and a checklist changed on disk since is refused (ruling R-D10, memory #373).
- finding_tickets are the checklist's own tickets, the ones a failed step's finding may be added to
  (DASH-D1-009 F29, ruling R-D51) by own_tickets(): the ids its `# Title` line names, then every
  ticket that records this file as its checklist (recorded_checklists), less every done, won't-fix or
  merged ticket (R-D52: the brain refuses a finding on one). Unlike round_ticket_ids, the "closes only
  on your marks" sentence is not read.
- checklists_enabled is project_resolver.checklists_enabled(project), read once per project: false for a
  project with `checklists: false` (DASH-D1-073). Its rows stay listed and pending keeps its meaning (not
  under completed/); the web leaves them out wherever it counts pending checklists, as the overview does.
- machines are the machines whose tickets the checklist names as its own (checklist_audit.owner_machines:
  the machine segment of the ids in its `# Title` line and its "closes only on your marks" sentence),
  this_machine whether it counts on this machine (checklist_audit.is_this_machines with
  project_resolver.get_machine_id): the brain's testing/ is shared on develop, so other machines'
  checklists reach this one while their tickets do not (DASH-D2-001, SIMP-D2-218). Every row is
  listed; the web hides the other machines' unless asked, and pending_count (the overview) counts
  this machine's only.
"""

import hashlib
import threading
import time

from pathlib import Path

from server import paths, rounds
from server.app import Request, register
from server.routes.common import (Fail, answers, checklist_audit, fresh_resolver, has_tickets_db, project_or_404,
                                  projects_in_order, ticket_db)
from server.routes.tickets import checklist_location

RECORDED_CACHE_S = 60   # a tickets.db's recorded paths are read again at least this often (as projects.py's TICKET_CACHE_S)
_recorded_cache: dict[tuple[str, str], tuple[float, tuple, list[dict]]] = {}
_recorded_lock = threading.Lock()


def reviewed_twin(path: Path) -> Path:
    """`<name>_reviewed.md` beside `<name>.md`, named the way checklist_complete names it."""
    return path.with_name(path.name[:-3] + "_reviewed.md")


def decode_exact(data: bytes) -> str:
    """A file's text with its line endings as stored (no newline translation)."""
    return data.decode("utf-8", errors="replace")


def read_exact(path: Path) -> str:
    return decode_exact(path.read_bytes())


def path_rel(path: Path, project_dir: Path) -> str:
    """`path` relative to the project's folder, or in full when the testing tree lies outside it
    (an absolute testing_dir in projects.yaml)."""
    return path.relative_to(project_dir).as_posix() if path.is_relative_to(project_dir) else path.as_posix()


def as_registered(project: dict, real: Path) -> Path:
    """A real path in the project's testing tree (paths.resolve_checklist's, or a twin beside it) as it
    reads under the testing root as registered, the form the checklist list holds: path_rel of it
    against the registered project folder is the list's path_rel, also when the project folder, its
    testing folder or an absolute testing_dir is reached through a symlink. Anything else is returned
    as is."""
    root = paths.testing_root(project["name"])
    real_root = root.resolve()
    return root / real.relative_to(real_root) if real.is_relative_to(real_root) else real


def _date_of(root: Path, path: Path, pending: bool) -> str | None:
    """The day folder, when the file sits where resolve_checklist() looks: <date>/<name> for a
    pending checklist, <date>/<completed>/<name> for a completed one."""
    parts = path.relative_to(root).parts
    return parts[0] if len(parts) == (2 if pending else 3) and paths.DATE_RE.fullmatch(parts[0]) else None


def _row(project: dict, root: Path, path: Path, pending: bool, ticket_ids: list, round_ids: list, sha, commits,
         closed, enabled: bool, machines: list, here: bool) -> dict:
    return {
        "project": project["name"],
        "name": path.name,
        "date": _date_of(root, path, pending),
        "path_rel": path_rel(path, Path(project["path"])),
        "pending": pending,
        "ticket_ids": ticket_ids,
        "round_ticket_ids": round_ids,
        "verified_against": sha,
        "commits_since": commits,
        "cites_closed": closed,
        "reviewed_exists": reviewed_twin(path).exists(),
        "checklists_enabled": enabled,
        "machines": machines,
        "this_machine": here,
    }


def _in_tree(real_root: Path, path: Path) -> bool:
    """False for a file whose real path leaves the testing tree (a symlink out): never listed or counted."""
    return path.resolve().is_relative_to(real_root)


def pending_files(project: dict) -> list[Path]:
    """checklist_audit.pending_checklists(), less any that leave the testing tree."""
    real_root = paths.testing_root(project["name"]).resolve()
    return [p for p in checklist_audit().pending_checklists(project) if _in_tree(real_root, p)]


def completed_files(project: dict) -> list[Path]:
    """<testing>/*/<completed>/*-manual-tests.md for each completed folder name, less the 00- review
    summaries and any that leave the testing tree. The one rule for which completed checklists exist,
    shared with the Rounds page (routes/rounds.py)."""
    ca = checklist_audit()
    root = paths.testing_root(project["name"])
    if not root.is_dir():
        return []
    real_root = root.resolve()
    return [path for sub in paths.completed_subdirs(project) for path in sorted(root.glob(f"*/{sub}/{ca.CHECKLIST_GLOB}"))
            if not path.name.startswith(ca.SUMMARY_PREFIX) and path.is_file() and _in_tree(real_root, path)]


def _db_signature(db: Path) -> tuple:
    """What changes when a tickets.db is written: the database's and its -wal's mtime and size (None
    for a file that is not there)."""
    out = []
    for file in (db, db.with_name(db.name + "-wal")):
        try:
            st = file.stat()
            out.append((st.st_mtime_ns, st.st_size))
        except OSError:
            out.append(None)
    return tuple(out)


def _recorded_rows(pr, project: dict) -> list[dict]:
    """The tickets of one project's tickets.db that record a checklist, as {id, checklist, priority,
    created_at}, merged ones too, read through ticket_db.list_tickets. Read again only when that
    tickets.db (or its -wal) changed, or RECORDED_CACHE_S have passed since the read. A project with no
    tickets.db has none (never created); a read that raises (a locked or broken database) is none for
    this project only, and is not cached."""
    if not has_tickets_db(pr, project):
        return []
    db = Path(pr.get_ticket_db_path(project["name"]))
    key = (project["name"], str(db))
    sig, now = _db_signature(db), time.monotonic()
    with _recorded_lock:
        hit = _recorded_cache.get(key)
        if hit and hit[1] == sig and now - hit[0] < RECORDED_CACHE_S:
            return hit[2]
    try:
        result = ticket_db().list_tickets(target=project["name"], limit=0, show_all=True, include_merged=True)
    except Exception:   # one project's database must not empty every project's recorded paths
        return []
    if not result.get("success"):
        return []
    rows = [{k: t.get(k) for k in ("id", "checklist", "priority", "created_at")}
            for t in result.get("tickets", []) if t.get("checklist")]
    with _recorded_lock:
        _recorded_cache[key] = (now, sig, rows)
    return rows


def recorded_checklists(pr) -> dict[Path, list[str]]:
    """{a checklist file's real path: the ids of the tickets that record it as their `checklist`}.

    Every ticket of every project's tickets.db (merged ones too), per project (_recorded_rows: cached
    until that tickets.db changes; one that cannot be read records nothing, the others still count);
    each recorded path is found as the ticket routes find it (routes/tickets.py checklist_location: the
    brain's bases, then the file moved under its day's completed/ folder), on every call, so a file
    moved since is followed. Ids run in the brain's list order (ticket_db.list_tickets_all's: priority,
    then oldest)."""
    tdb = ticket_db()
    tickets = [t for project in pr.get_all_projects() for t in _recorded_rows(pr, project)]
    tickets.sort(key=lambda t: (tdb.PRIORITY_ORDER.get(t.get("priority", "low"), 4), t.get("created_at") or ""))
    out: dict[Path, list[str]] = {}
    for ticket in tickets:
        loc = checklist_location(pr, ticket)
        if loc["checklist_project"] is None:
            continue
        rel = Path(loc["checklist_path_rel"])
        # path_rel reads as registered (a symlinked folder kept), so the joined path is resolved again
        real = (rel if rel.is_absolute() else Path(pr.get_project(loc["checklist_project"])["path"]) / rel).resolve()
        ids = out.setdefault(real, [])
        if ticket["id"] not in ids:
            ids.append(ticket["id"])
    return out


def round_ids(path: Path, text: str, recorded: dict[Path, list[str]]) -> list[str]:
    """The tickets a checklist is a round of (DASH-D1-031; the one rule for the Rounds page, its picker
    and round_ticket_ids): the ids its title or its closing sentence names (server/rounds.py named_ids),
    then the tickets that record this file (recorded_checklists), each once."""
    ids = rounds.named_ids(text, checklist_audit().ticket_refs)
    return ids + [tid for tid in recorded.get(path.resolve(), []) if tid not in ids]


def _closed(pr, tid: str) -> bool:
    """Whether the ticket is done, won't-fix or merged (the brain refuses a finding on any of them),
    read through ticket_db.get_ticket. A ticket that cannot be read (an unknown prefix, no tickets.db,
    a read that fails) is not known to be closed: the finding route answers for it."""
    name = pr.infer_project_from_prefix(tid)
    project = pr.get_project(name) if name else None
    if not project or not has_tickets_db(pr, project):
        return False
    tdb = ticket_db()
    try:
        got = tdb.get_ticket(tid, target=name)
    except Exception:   # one unreadable database must not hide the checklist's other tickets
        return False
    return bool(got.get("success")) and got["ticket"].get("status") in ("done", "wont_fix", tdb.MERGED_STATUS)


def own_tickets(pr, path: Path, text: str, recorded: dict[Path, list[str]]) -> list[str]:
    """The checklist's own tickets, those a failed step's finding may go to (DASH-D1-009 F29, rulings
    R-D51, R-D52; the one rule for finding_tickets and the finding route): the ids its `# Title` line
    names (rounds.doc_title, as the runner shows it), then the tickets that record this file
    (recorded_checklists), each once, less every done, won't-fix or merged one (_closed: the brain
    would refuse its finding). An id the file only mentions elsewhere is never one."""
    ids = [tid for tid, _, _ in checklist_audit().ticket_refs(rounds.doc_title(text))]   # each once already
    ids += [tid for tid in recorded.get(path.resolve(), []) if tid not in ids]
    return [tid for tid in ids if not _closed(pr, tid)]


def pending_count(project: dict) -> int:
    """This machine's pending checklists (the brain's digest counts the same ones, SIMP-D2-218)."""
    ca = checklist_audit()
    machine = fresh_resolver().get_machine_id()
    return sum(1 for p in pending_files(project)
               if ca.is_this_machines(ca.owner_machines(p.read_text(encoding="utf-8", errors="replace")), machine))


def checklist_rows(project: dict, recorded: dict[Path, list[str]], enabled: bool, machine: str | None) -> list[dict]:
    ca = checklist_audit()
    root = paths.testing_root(project["name"])
    real_root = root.resolve()
    rows = []
    for entry in ca.audit(project, all_machines=True)["checklists"]:
        path = Path(entry["path"])
        if not _in_tree(real_root, path):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        rows.append(_row(project, root, path, True, [t["id"] for t in entry["tickets"]],
                         round_ids(path, text, recorded),
                         entry["verified_against"],
                         None if entry["error"] else len(entry["commits_since"]),
                         bool(entry["closed_refs"]), enabled,
                         entry["machines"], ca.is_this_machines(entry["machines"], machine)))
    for path in completed_files(project):
        text = path.read_text(encoding="utf-8", errors="replace")
        sha, _ = ca.parse_header(text)
        machines = ca.owner_machines(text)
        rows.append(_row(project, root, path, False, [tid for tid, _, _ in ca.ticket_refs(text)],
                         round_ids(path, text, recorded), sha, None, None, enabled,
                         machines, ca.is_this_machines(machines, machine)))
    rows.sort(key=lambda r: (r["date"] or "", r["name"]), reverse=True)
    return rows


@answers
def list_checklists(req: Request) -> tuple[int, list]:
    pr = fresh_resolver()
    name = req.query.get("project") or None
    projects = [project_or_404(pr, name)] if name else projects_in_order(pr)
    recorded = recorded_checklists(pr)
    machine = pr.get_machine_id()
    rows = []
    for project in projects:
        if Path(project["path"]).is_dir():  # a project whose folder is gone is skipped
            rows.extend(checklist_rows(project, recorded, pr.checklists_enabled(project["name"]), machine))
    return 200, rows


@answers
def get_checklist(req: Request) -> tuple[int, dict]:
    p = req.params
    pr = fresh_resolver()   # a project added to projects.yaml since the last request is found
    try:
        project = paths.project_config(p["project"])
        file = paths.resolve_checklist(p["project"], p["date"], p["name"])
        twin = None
        if not p["name"].endswith("_reviewed.md"):
            try:
                twin = paths.resolve_checklist(p["project"], p["date"], reviewed_twin(Path(p["name"])).name)
            except FileNotFoundError:
                twin = None
    except paths.UnknownProject as exc:
        raise Fail(404, str(exc)) from None
    except paths.PathRefused:
        raise Fail(403, "path refused") from None
    except FileNotFoundError as exc:
        raise Fail(404, str(exc)) from None
    data = file.read_bytes()   # one read: the hash and the text are of the same bytes
    text = decode_exact(data)
    return 200, {
        "project": project["name"],
        "path_rel": path_rel(as_registered(project, file), Path(project["path"])),   # as the list gives it
        "pending": not paths.is_completed(project["name"], p["date"], file),
        "sha256": hashlib.sha256(data).hexdigest(),
        "text": text,
        "reviewed_text": read_exact(twin) if twin else None,
        "finding_tickets": own_tickets(pr, file, text, recorded_checklists(pr)),
    }


register("GET", "/api/checklists", list_checklists)
register("GET", "/api/checklists/:project/:date/:name", get_checklist)
