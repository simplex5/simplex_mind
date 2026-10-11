"""
git_commit.py — Git operations for project framework files.

Subcommands:
  init      git init + stage framework files + initial commit
  status    Parsed git status --porcelain
  commit    Stage framework files (or --paths) + commit
  diff      git diff --stat summary

Usage:
    python src/utils/agent_skills/git_commit.py init
    python src/utils/agent_skills/git_commit.py status
    python src/utils/agent_skills/git_commit.py commit -m "add new tool"
    python src/utils/agent_skills/git_commit.py commit -m "fix parser" --paths src/utils/parser.py
    python src/utils/agent_skills/git_commit.py diff
"""

import argparse
import subprocess
import sys
import time

try:
    from ._common import REPO_ROOT as _PROJECT_ROOT
except ImportError:
    from _common import REPO_ROOT as _PROJECT_ROOT

# Directories that are framework source
FRAMEWORK_DIRS = [
    "src/",
    "subconscious/",
    "tests/",
    ".github/",
    "scripts/",
    # The agent office page: source, images and the committed bundle (SIMP-D2-161).
    "office/",
    # Agent/skill definitions are framework content (SIMP-D2-050); the rest of
    # .claude/ (settings.local.json, scheduled_tasks.lock) stays unlisted.
    ".claude/agents/",
    ".claude/skills/",
    # Manual-test checklists (SIMP-D2-080): committed on develop, stripped
    # from master by `merge-master` — see cmd_merge_master.
    "testing/",
]

# Directories that exist on develop but must never reach master (SIMP-D2-080).
DEVELOP_ONLY_DIRS = ["testing"]

# Individual root files that are framework source
FRAMEWORK_FILES = [
    "CLAUDE.md",
    "CLAUDE.md.ref",
    "AGENTS.md",
    "AGENTS.md.ref",
    "AGENT_PROTOCOL.md",
    "SETUP.md",
    "SETUP-WINDOWS.md",
    "HUMAN_INSTRUCTIONS.md",
    "PRIVACY.md",
    ".gitattributes",
    "requirements.txt",
    "requirements.base.txt",
    "requirements-dev.txt",
    "pyproject.toml",
    ".claude/settings.json",
    ".gitignore",
    "README.md",
    "database/ARCHITECTURE.md",
    "database/memory/MEMORY.md",
    "database/memory/systems.md",
]


def _run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    """Run a git command from the project root."""
    return subprocess.run(
        cmd, cwd=_PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=check
    )


def _git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return _run(["git", *args], check=check)


ADD_RETRY_DELAY = 1.0  # seconds; one retry when git reports a held index.lock


def _git_add(paths: list[str]) -> None:
    """`git add` that fails cleanly (SIMP-D2-088). A lock race — another git
    process (a `git mv` that just finished, an editor, a hook) still holding
    .git/index.lock — used to surface as a CalledProcessError traceback with
    git's message hidden. Retry once when the lock is the reason; otherwise
    print git's stderr and exit 1."""
    res = _git("add", *paths, check=False)
    if res.returncode == 0:
        return
    if "index.lock" in (res.stderr or ""):
        time.sleep(ADD_RETRY_DELAY)
        res = _git("add", *paths, check=False)
        if res.returncode == 0:
            return
    print(f"[git_commit] git add failed (exit {res.returncode}): "
          f"{(res.stderr or res.stdout).strip() or 'no message'}", file=sys.stderr)
    sys.exit(1)


def _current_branch() -> str:
    res = _git("rev-parse", "--abbrev-ref", "HEAD", check=False)
    return (res.stdout or "").strip() if res.returncode == 0 else ""


def _collect_framework_paths() -> list[str]:
    """Return list of existing framework paths to stage.

    DEVELOP_ONLY_DIRS are staged on develop only (SIMP-D2-123): on any other
    branch the brain's testing/ tree is untracked by design (merge-master
    strips it from master; project branches never carry it), so a blanket
    stage there re-adds whatever checklist sits in the working tree and the
    next session has to untrack it again - three chore commits on animal-town
    before this guard. An explicit `--paths testing/...` still works anywhere.
    """
    paths = []
    branch = _current_branch()
    for d in FRAMEWORK_DIRS:
        full = _PROJECT_ROOT / d
        if not full.is_dir():
            continue
        if d.rstrip("/") in DEVELOP_ONLY_DIRS and branch != "develop":
            print(f"[git_commit] Skipping {d} on branch '{branch or '?'}' - "
                  f"develop-only (SIMP-D2-123); pass --paths to force")
            continue
        paths.append(d)
    for f in FRAMEWORK_FILES:
        full = _PROJECT_ROOT / f
        if full.is_file():
            paths.append(f)
    return paths


def cmd_init(_args: argparse.Namespace) -> None:
    """Initialize git repo and create initial commit."""
    git_dir = _PROJECT_ROOT / ".git"
    if git_dir.exists():
        print("[git_commit] .git/ already exists — skipping init")
    else:
        _git("init")
        print("[git_commit] Initialized git repository")

    # Stage framework files
    paths = _collect_framework_paths()
    if not paths:
        print("[git_commit] No framework files found to stage", file=sys.stderr)
        sys.exit(1)

    _git_add(paths)
    print(f"[git_commit] Staged {len(paths)} framework paths")

    # Initial commit
    result = _git("commit", "-m", "initial commit: simplex_mind framework", check=False)
    if result.returncode == 0:
        print("[git_commit] Created initial commit")
    else:
        # Could be "nothing to commit" if already committed
        print(f"[git_commit] {result.stdout.strip() or result.stderr.strip()}")


def cmd_status(_args: argparse.Namespace) -> None:
    """Show parsed git status."""
    result = _git("status", "--porcelain", check=False)
    if result.returncode != 0:
        print(f"[git_commit] Error: {result.stderr.strip()}", file=sys.stderr)
        sys.exit(1)

    lines = result.stdout.strip()
    if not lines:
        print("[git_commit] Working tree clean")
        return

    for line in lines.splitlines():
        status_code = line[:2]
        filepath = line[3:]
        labels = {
            "M ": "staged",
            " M": "modified",
            "MM": "staged+modified",
            "A ": "added",
            "??": "untracked",
            " D": "deleted",
            "D ": "deleted(staged)",
            "R ": "renamed",
        }
        label = labels.get(status_code, status_code.strip())
        print(f"  {label:18s} {filepath}")


def cmd_commit(args: argparse.Namespace) -> None:
    """Stage and commit framework files."""
    if not args.message:
        print("[git_commit] Error: -m message required", file=sys.stderr)
        sys.exit(1)

    if args.paths:
        # Stage only specified paths
        paths = args.paths
    else:
        # Stage all framework paths
        paths = _collect_framework_paths()

    if not paths:
        print("[git_commit] No files to stage", file=sys.stderr)
        sys.exit(1)

    _git_add(paths)

    # Show exactly what is being committed — blanket framework staging has
    # silently swept in unrelated files and silently missed unlisted ones before
    staged = _git("diff", "--cached", "--name-status", check=False)
    staged_out = staged.stdout.strip()
    if staged_out:
        print("[git_commit] Staging:")
        for line in staged_out.splitlines():
            print(f"  {line}")

    # Warn about tracked-modified files that are NOT being committed
    unstaged = _git("diff", "--name-only", check=False)
    unstaged_out = unstaged.stdout.strip()
    if unstaged_out:
        print("[git_commit] NOT staged (outside framework paths):")
        for line in unstaged_out.splitlines():
            print(f"  {line}")

    # Untracked files never showed up above, so a commit could claim content it
    # lacked (SIMP-D2-050: an untracked .claude/skills/ dir was silently left
    # out). List them BEFORE committing.
    untracked = _git("ls-files", "--others", "--exclude-standard", check=False)
    untracked_out = untracked.stdout.strip()
    if untracked_out:
        print("[git_commit] NOT staged (untracked — add a framework path or use --paths):")
        for line in untracked_out.splitlines():
            print(f"  {line}")

    result = _git("commit", "-m", args.message, check=False)
    if result.returncode == 0:
        # Extract short summary from git output
        first_line = result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""
        print(f"[git_commit] Committed: {first_line}")
    else:
        msg = result.stdout.strip() or result.stderr.strip()
        if "nothing to commit" in msg or "nothing added to commit" in msg:
            # git words the clean case differently when untracked files exist (SIMP-D2-081)
            print("[git_commit] Nothing to commit — working tree clean")
        else:
            print(f"[git_commit] Commit failed: {msg}", file=sys.stderr)
            sys.exit(1)


def cmd_merge_master(args: argparse.Namespace) -> None:
    """develop -> master merge that never lets DEVELOP_ONLY_DIRS reach master
    (SIMP-D2-080). A .gitignore cannot differ per branch, so the exclusion is
    done at merge time: --no-commit merge, `git rm -r` the develop-only dirs
    from the merge result, commit, return to develop. push_guard denies a
    push of a master that still carries them."""
    branch = _git("branch", "--show-current", check=False).stdout.strip()
    if branch != "develop":
        print(f"[git_commit] merge-master must run from develop (on '{branch}')", file=sys.stderr)
        sys.exit(1)
    if _git("status", "--porcelain", check=False).stdout.strip():
        print("[git_commit] working tree not clean — commit or stash first", file=sys.stderr)
        sys.exit(1)
    if not args.skip_tests:
        py = _PROJECT_ROOT / "venv" / ("Scripts" if sys.platform.startswith("win") else "bin") / "python"
        exe = str(py) if py.exists() or py.with_suffix(".exe").exists() else sys.executable
        res = subprocess.run([exe, "-m", "pytest", "-q"], cwd=_PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            print("[git_commit] pytest failed — not merging:\n" + (res.stdout[-1500:]), file=sys.stderr)
            sys.exit(1)
        print("[git_commit] pytest green")
    _git("checkout", "master")
    merge = _git("merge", "--no-ff", "--no-commit", "develop", check=False)
    if merge.returncode != 0:
        _git("merge", "--abort", check=False)
        _git("checkout", "develop")
        print("[git_commit] merge conflict — aborted, back on develop:\n" + merge.stdout + merge.stderr,
              file=sys.stderr)
        sys.exit(1)
    stripped = []
    for d in DEVELOP_ONLY_DIRS:
        if _git("ls-files", "--", d, check=False).stdout.strip():
            _git("rm", "-r", "-q", "-f", "--", d)   # -f: staged by the merge; index + worktree, the files return on develop
            stripped.append(d)
    note = f" ({', '.join(stripped)}/ stripped — develop-only)" if stripped else ""
    # The note joins the subject line: appended to the end it would land on a
    # trailer line (Co-Authored-By) and break trailer parsing.
    subject, sep, body = (args.message or "merge: develop into master").partition("\n")
    _git("commit", "-m", subject + note + sep + body)
    sha = _git("rev-parse", "--short", "HEAD").stdout.strip()
    _git("checkout", "develop")
    print(f"[git_commit] master is now {sha}{note}; back on develop")
    print("[git_commit] NEXT (mandatory): ask the user which project branches receive this merge, "
          "then push master and develop.")


def cmd_diff(_args: argparse.Namespace) -> None:
    """Show diff stat summary."""
    # Show both staged and unstaged
    result = _git("diff", "--stat", "HEAD", check=False)
    output = result.stdout.strip()

    if not output:
        # Try without HEAD (for initial state before any commit)
        result = _git("diff", "--stat", check=False)
        output = result.stdout.strip()

    if output:
        print(output)
    else:
        print("[git_commit] No changes")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Git operations for project framework files."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialize git repo with framework files")
    sub.add_parser("status", help="Show parsed git status")

    commit_p = sub.add_parser("commit", help="Stage and commit framework files")
    commit_p.add_argument("-m", "--message", required=True, help="Commit message")
    commit_p.add_argument(
        "--paths", nargs="+", help="Specific paths to stage (default: all framework files)"
    )

    sub.add_parser("diff", help="Show diff stat summary")

    mm = sub.add_parser("merge-master",
                        help="Merge develop into master, stripping develop-only dirs (testing/)",
                        description="Merge develop into master, stripping develop-only dirs (testing/): "
                                    "runs pytest first, --no-ff --no-commit merge, git rm of the dirs, "
                                    "commit, back to develop (SIMP-D2-080).")
    mm.add_argument("-m", "--message", default=None, help="Merge commit message")
    mm.add_argument("--skip-tests", action="store_true", help="Do not run pytest first")

    args = parser.parse_args()

    commands = {
        "init": cmd_init,
        "status": cmd_status,
        "commit": cmd_commit,
        "diff": cmd_diff,
        "merge-master": cmd_merge_master,
    }
    commands[args.command](args)


if __name__ == "__main__":
    main()
