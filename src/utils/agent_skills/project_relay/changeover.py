"""
Tool: Project changeover refusals (project layer spec 6 item 2; SIMP-D2-179)
Purpose: Says whether `simplex project use <name>` may switch a project on while
         its old brain branch still exists on this machine. A branch that carries
         more than its systems.md section (agents, skills, settings, brain code)
         would lose that content to the setting, and a branch from old history
         cannot be compared at all; both are refused until the project's manifest
         exists or the branch is archived (ruling 1 of memory #576).

    rules           in order: no `branch:` key, a manifest file, or no local
                    refs/heads/<branch> -> go on; no merge base with develop ->
                    the old-history refusal; any path changed on the branch since
                    its merge base other than database/memory/systems.md and
                    testing/ -> the carries-more refusal; any other git failure ->
                    the cannot-check refusal
    git             read-only, run with -C <repo>, core.fsmonitor=false and a
                    timeout; never a checkout; refs are passed as refs/heads/<b>
                    and paths after --, and a branch name starting with - is refused

Standard library only.
"""

import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from project_relay import core
from project_relay.core import ManifestError

# changeover.py lives at src/utils/agent_skills/project_relay/; four parents up is the repo root.
BRAIN_ROOT = Path(__file__).resolve().parents[4]
GIT_TIMEOUT = 30            # seconds per git call
SYSTEMS_MD = "database/memory/systems.md"
TESTING = "testing/"
SHOWN = 4                   # paths shown per group before "+N more"
# (label, prefixes) in the order the refusal names them; "settings" is any other .claude/ path.
GROUPS = (("agents", (".claude/agents/",)),
          ("skills", (".claude/skills/",)),
          ("settings", (".claude/",)),
          ("brain code", ("src/", "scripts/", "tests/")))


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), "-c", "core.fsmonitor=false", *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=GIT_TIMEOUT)


def _reason(result: subprocess.CompletedProcess) -> str:
    """The first line git printed on stderr, else the exit code."""
    lines = (result.stderr or "").strip().splitlines()
    return lines[0].strip() if lines else f"git exited {result.returncode}"


def _has_manifest(project: Dict[str, Any]) -> bool:
    """A manifest file that exists inside the project folder. A named
    `manifest:` that is missing or outside the folder is not one: the
    validation in `simplex project use` reports it."""
    try:
        return core.manifest_path(project) is not None
    except (ManifestError, OSError, KeyError, TypeError, ValueError):
        return False


def _groups(paths: List[str]) -> str:
    """`agents: a, b; settings: c` with at most SHOWN paths per group."""
    buckets: Dict[str, List[str]] = {label: [] for label, _ in GROUPS}
    buckets["other"] = []
    for path in paths:
        label = next((lbl for lbl, prefixes in GROUPS if path.startswith(prefixes)), "other")
        buckets[label].append(path)
    parts = []
    for label, found in buckets.items():
        if not found:
            continue
        shown = ", ".join(found[:SHOWN])
        if len(found) > SHOWN:
            shown += f" +{len(found) - SHOWN} more"
        parts.append(f"{label}: {shown}")
    return "; ".join(parts)


def refusal(project: Dict[str, Any], repo: Optional[Path] = None) -> Optional[str]:
    """The refusal message for switching `project` (a resolver project dict)
    on, or None when `simplex project use` may go on. `repo` is the brain
    repository (default: this checkout)."""
    name = project.get("name")
    branch = project.get("branch")
    if not branch:
        return None
    branch = str(branch)
    if _has_manifest(project):
        return None
    repo = Path(repo) if repo is not None else BRAIN_ROOT

    def cannot(reason: str) -> str:
        return f"project {name}: cannot check its brain branch {branch} ({reason}); nothing was changed"

    if branch.startswith("-"):
        return cannot("a branch name cannot start with -")
    ref = f"refs/heads/{branch}"
    branch_mode = (f"Branch mode still works: simplex project use --clear, then on your word simplex project "
                   f"clean --all, then git checkout {branch}")
    try:
        found = _git(repo, "rev-parse", "--verify", "--quiet", ref)
        if found.returncode == 1:
            return None                     # archived, or never made on this machine
        if found.returncode != 0:
            return cannot(_reason(found))
        base = _git(repo, "merge-base", "refs/heads/develop", ref)
        if base.returncode == 1:
            return (f"project {name} cannot be switched on yet: its brain branch {branch} shares no history "
                    f"with develop (old history). It is migrated by hand (plan step C13); nothing was changed. "
                    f"{branch_mode}")
        if base.returncode != 0 or not base.stdout.strip():
            return cannot(_reason(base))
        diff = _git(repo, "diff", "--name-only", "--no-renames", "-z", base.stdout.strip(), ref, "--")
        if diff.returncode != 0:
            return cannot(_reason(diff))
    except FileNotFoundError:
        return cannot("git not found")
    except subprocess.TimeoutExpired:
        return cannot(f"git took longer than {GIT_TIMEOUT} s")
    except OSError as e:
        return cannot(f"{type(e).__name__}: {e}")
    paths = [p for p in diff.stdout.split("\0")
             if p and p != SYSTEMS_MD and not p.startswith(TESTING)]
    if not paths:
        return None
    return (f"project {name} cannot be switched on yet: its brain branch {branch} carries more than its "
            f"systems.md section - {_groups(paths)}. Write the project's manifest "
            f"(docs/project-layer-spec.md section 3) first, or wait for its migration (plan step C13); "
            f"nothing was changed. {branch_mode}")
