"""Where a project's manual-test checklists live, and the one door a browser path goes through.

    testing_root(project)                  <project path>/<testing_dir>, default checklist_audit's
    completed_subdirs(project)             the completed/ folder name(s), default checklist_audit's
    resolve_checklist(project, date, name) the checklist file, or PathRefused / FileNotFoundError
    is_completed(project, date, file)      whether a resolved checklist sits in a completed/ folder
    reviewed_twin(project, file)           the `<stem>_reviewed.md` path beside it, under the same rules

resolve_checklist() is the only way a date and a name from a URL become a file (CLAUDE.md.ref,
Rules of the data 4): the date must be YYYY-MM-DD, the name a `*-manual-tests.md` file name or
its `_reviewed` twin; the file is looked up in <testing>/<date>/ and then in each
<testing>/<date>/<completed>/, and its real path (symlinks followed) must lie inside the testing
root. Anything else raises PathRefused, which a route answers 403 {"error": "path refused"}.
The layout defaults are imported from the brain's checklist_audit, never copied here.
"""

import re
from pathlib import Path

from server import brain

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
NAME_RE = re.compile(r"[\w.-]+-manual-tests(?:_reviewed)?\.md", re.ASCII)


class PathRefused(Exception):
    """A date or name that is not a checklist's, or a file whose real path leaves the testing root."""


class UnknownProject(LookupError):
    """The name is not a project registered in the brain's projects.yaml."""


def _modules():
    brain.ensure_importable()
    import checklist_audit
    import project_resolver
    return project_resolver, checklist_audit


def project_config(project_name: str) -> dict:
    """The brain's config dict for a registered project; UnknownProject otherwise."""
    project_resolver, _ = _modules()
    project = project_resolver.get_project(project_name)
    if not project:
        raise UnknownProject(f"unknown project '{project_name}'")
    return project


def testing_root(project_name: str) -> Path:
    """<project path>/<testing_dir>; testing_dir defaults to checklist_audit.DEFAULT_TESTING_DIR."""
    _, checklist_audit = _modules()
    project = project_config(project_name)
    return Path(project["path"]) / (project.get("testing_dir") or checklist_audit.DEFAULT_TESTING_DIR)


def completed_subdirs(project: dict) -> list[str]:
    """The completed/ folder names, parsed the way checklist_audit.pending_checklists() parses them."""
    _, checklist_audit = _modules()
    raw = project.get("completed_subdir") or checklist_audit.DEFAULT_COMPLETED_SUBDIR
    return [c.strip() for c in raw.split(",") if c.strip()]


def resolve_checklist(project_name: str, date: str, name: str) -> Path:
    """The checklist file `name` of day `date` in the project's testing tree.

    Raises UnknownProject, PathRefused (bad date or name, or a real path outside the testing
    root), or FileNotFoundError (no such file in <date>/ or its completed folder).
    """
    if not DATE_RE.fullmatch(date or "") or not NAME_RE.fullmatch(name or ""):
        raise PathRefused("path refused")
    root = testing_root(project_name)
    real_root = root.resolve()
    day = root / date
    for folder in [day, *(day / c for c in completed_subdirs(project_config(project_name)))]:
        candidate = folder / name
        if not (candidate.is_symlink() or candidate.exists()):
            continue
        real = candidate.resolve()
        if not real.is_relative_to(real_root):
            raise PathRefused("path refused")
        if not real.is_file():
            raise FileNotFoundError(f"checklist not found: {date}/{name}")
        return real
    raise FileNotFoundError(f"checklist not found: {date}/{name}")


def is_completed(project_name: str, date: str, file: Path) -> bool:
    """Whether `file` (from resolve_checklist) is in <testing>/<date>/<completed>/, not in <date>/."""
    return file.parent != (testing_root(project_name) / date).resolve()


def reviewed_twin(project_name: str, file: Path) -> Path:
    """`<name>_reviewed.md` beside the original `file` (from resolve_checklist), the name
    checklist_complete expects. The twin's name must be a checklist twin's name, its folder's real
    path inside the testing root, and an existing twin a plain file (not a symlink or a folder);
    anything else raises PathRefused. The twin need not exist yet."""
    if not file.name.endswith("-manual-tests.md"):
        raise PathRefused("path refused")
    twin = file.with_name(file.name[:-3] + "_reviewed.md")
    if not NAME_RE.fullmatch(twin.name):
        raise PathRefused("path refused")
    if not twin.parent.resolve().is_relative_to(testing_root(project_name).resolve()):
        raise PathRefused("path refused")
    if twin.is_symlink() or (twin.exists() and not twin.is_file()):
        raise PathRefused("path refused")
    return twin
