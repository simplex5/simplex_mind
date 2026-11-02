"""A project's goal.md: where its copies are and what phases it lists (DASH-D1-076). Read only.

    find_goal_files(project_path)        [{file, worktree, branch}]: the folder's own goal.md, then one
                                         per git worktree of its repo (`git worktree list` only)
    parse_goal(text, prefix)             {title, phases_found, phases: [{index, title, description,
                                         finish_line, epic}]}, a pure function
    phase_status(epic_ticket, work, epic)  (status, done_count, total_count), the contract's rule

The contract (the JSON of GET /api/goals and the status rule) is .work/DASH-D1-076/api-contract.md.

- A worktree whose real path is inside <project_path>/.work/ (an agent's scratch worktree) is left
  out. Copies are told apart by the goal file's real path; the project folder's own comes first,
  then the worktrees in git's order. A folder that is no git repo, or no git, gives its own file only.
- The phases are the top-level `- **Phase...` bullets of the first `## ` section whose heading
  holds `Phases` (any case), each with its space-indented continuation lines. title is the first
  bold text, epic the first id with the project's prefix, finish_line the text after `Exit:`.
"""

import os
import re
import stat
import subprocess
from pathlib import Path

GIT_TIMEOUT_S = 5
GOAL_FILE = "goal.md"
SCRATCH_DIR = ".work"
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
EXIT = "Exit:"

# the contract's status rule, in its order
NO_TICKET, EPIC_MISSING, DONE, DROPPED = "no_ticket", "epic_missing", "done", "dropped"
WAITING, BLOCKED, IN_PROGRESS, NOT_STARTED = "waiting", "blocked", "in_progress", "not_started"
MERGED = "merged"   # the brain's ticket_db.MERGED_STATUS


# -- looking at a path without Path.is_file()'s silence: it hides some OSErrors on 3.12 and every one on 3.14

def _stat(path) -> os.stat_result:
    return os.stat(path)


def _mode(path) -> int | None:
    """The path's st_mode, None when it is not there; any other OSError (a permission error, a dropped
    network mount) is raised for the caller to report."""
    try:
        return _stat(path).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return None


def is_file(path) -> bool:
    """A regular file (symlinks followed); raises OSError when that cannot be told (see _mode)."""
    mode = _mode(path)
    return mode is not None and stat.S_ISREG(mode)


def is_dir(path) -> bool:
    """A folder (symlinks followed); raises OSError when that cannot be told (see _mode)."""
    mode = _mode(path)
    return mode is not None and stat.S_ISDIR(mode)


# -- finding the files

def _worktrees(project_path: Path) -> list[tuple[str, str | None]]:
    """(path, branch) of every worktree `git worktree list --porcelain` names, in its order; branch
    None when detached. [] when the folder is no repo, git is missing or fails."""
    try:
        res = subprocess.run(["git", "-C", str(project_path), "worktree", "list", "--porcelain"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=GIT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    if res.returncode != 0:
        return []
    out: list[tuple[str, str | None]] = []
    path, branch = None, None
    for line in [*res.stdout.splitlines(), ""]:
        if line.startswith("worktree "):
            path, branch = line[len("worktree "):], None
        elif line.startswith("branch "):
            ref = line[len("branch "):]
            branch = ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref
        elif not line.strip() and path is not None:
            out.append((path, branch))
            path, branch = None, None
    return out


def find_goal_files(project_path, problems: list[str] | None = None) -> list[dict]:
    """Every goal.md of the project: its folder's own, then each worktree's (see the module docstring).

    A candidate that cannot be looked at (a permission error, a dropped network mount) is left out, never
    raised; problems, when given, gets one `<goal path>: <error>` line for each.
    """
    root = Path(project_path)
    real_root = os.path.realpath(root)
    scratch = Path(real_root) / SCRATCH_DIR
    trees = _worktrees(root)
    branch_of = {os.path.realpath(path): branch for path, branch in trees}
    candidates = [(root, branch_of.get(real_root)), *((Path(path), branch) for path, branch in trees)]
    seen: set[str] = set()
    out: list[dict] = []
    for tree, branch in candidates:
        if Path(os.path.realpath(tree)).is_relative_to(scratch):
            continue
        goal = tree / GOAL_FILE
        try:
            if not is_file(goal):
                continue
        except OSError as exc:
            if problems is not None:
                problems.append(f"{goal}: {type(exc).__name__}: {exc}")
            continue
        real = os.path.realpath(goal)
        if real in seen:
            continue
        seen.add(real)
        out.append({"file": str(goal), "worktree": str(tree), "branch": branch})
    return out


# -- parsing one

def _phases_section(lines: list[str]) -> list[str] | None:
    """The lines under the first `## ` heading holding 'Phases', up to the next `## ` heading."""
    start = next((i for i, line in enumerate(lines)
                  if line.startswith("## ") and "phases" in line[3:].lower()), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return lines[start + 1:end]


def _bullets(section: list[str]) -> list[str]:
    """Each phase bullet's text, its continuation lines joined with single spaces."""
    bullets: list[list[str]] = []
    current: list[str] | None = None
    for line in section:
        if line.startswith("- "):
            current = [line[2:].strip()] if line[2:].startswith("**Phase") else None
            if current is not None:
                bullets.append(current)
        elif current is not None and line.startswith(" ") and line.strip():
            current.append(line.strip())
        else:
            current = None
    return [" ".join(parts) for parts in bullets]


def _phase(index: int, text: str, epic_re: re.Pattern | None) -> dict:
    bold = BOLD_RE.search(text)
    title = bold.group(1) if bold else None
    rest = text[bold.end():] if bold else text
    found = epic_re.search(text) if epic_re else None
    epic = found.group(0) if found else None
    before, exit_mark, after = rest.partition(EXIT)
    description = before
    if epic:
        description = re.sub(rf"\s*\(\s*{re.escape(epic)}\s*\)", "", description)
        description = re.sub(rf"\s*\b{re.escape(epic)}\b", "", description)
    return {"index": index, "title": title, "description": " ".join(description.split()),
            "finish_line": after.strip() if exit_mark else None, "epic": epic}


def parse_goal(text: str, prefix: str | None) -> dict:
    """{title, phases_found, phases} of a goal.md's text; prefix is the project's ticket prefix."""
    lines = text.splitlines()
    title = next((line[2:].strip() for line in lines if line.startswith("# ")), None)
    section = _phases_section(lines)
    if section is None:
        return {"title": title, "phases_found": False, "phases": []}
    epic_re = re.compile(rf"\b{re.escape(prefix)}-[A-Z0-9]+-\d+\b") if prefix else None
    phases = [_phase(i, bullet, epic_re) for i, bullet in enumerate(_bullets(section))]
    return {"title": title, "phases_found": True, "phases": phases}


# -- a phase's status

def phase_status(epic_ticket: dict | None, work: list[dict], epic: str | None) -> tuple[str, int, int]:
    """(status, done_count, total_count) by the contract's rule, first match winning.

    epic is the id the bullet names (None: no id), epic_ticket that ticket (None: not in the
    project's tickets.db; a merged one counts as missing too), work the tickets tied to it, merged ones
    already left out.
    """
    total = sum(1 for w in work if w.get("status") != "wont_fix")
    done = sum(1 for w in work if w.get("status") == "done")
    if not epic:
        return NO_TICKET, done, total
    own = epic_ticket.get("status") if epic_ticket is not None else None
    if epic_ticket is None or own == MERGED:   # rule 2b: a merged epic's work is on the ticket it went into
        return EPIC_MISSING, done, total
    if own == "done":
        return DONE, done, total
    if own == "wont_fix":
        return DROPPED, done, total
    statuses = {own, *(w.get("status") for w in work)}
    if "pending_user_verification" in statuses:
        return WAITING, done, total
    if "blocked" in statuses:
        return BLOCKED, done, total
    if "in_progress" in statuses or done > 0:
        return IN_PROGRESS, done, total
    return NOT_STARTED, done, total
