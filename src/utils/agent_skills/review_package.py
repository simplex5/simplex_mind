#!/usr/bin/env python3
"""simplex review-package - the diff for a review, handed over as a file (SIMP-D1-079).

A reviewer reads one file instead of running git, and the diff never enters the
orchestrator's context. The file is written to the ticket's scratch folder,
`<repo>/.work/<TICKET-ID>/`, inside the checkout the ticket's prefix names (the brain's own
for SIMP and any unknown prefix) and ignored by git there (SIMP-D1-088, user decision
2026-10-15). Config key `work_dir` puts every ticket's folder under one root instead. A
write inside a checkout that git would track is refused. The file is a paper, never the
record. The base and the diff come from the same repository as the folder: the ticket's own
checkout, or the current folder when it is a worktree of that repository; `--repo` names
another (SIMP-D1-088 F1).

    simplex review-package --ticket SIMP-D1-079 --init
        creates the scratch folder and prints it with the base to put in the dispatch note
    simplex review-package --ticket SIMP-D1-079 --base <sha>
        base against the working tree as it is now (brain implementers never commit)
    simplex review-package --ticket SIMP-D1-079 --base <sha> --head <ref>
        base against a commit

With no --head the working tree is snapshotted into a git tree object through a temporary
index: tracked changes and untracked files that are not ignored, with the real index and
the working tree left untouched. The printed head is the base of the next fix round.

Exit codes: 0 written, 2 bad input, 3 nothing to review (an empty diff, or a head commit
that does not descend from the base commit).

The package's shape (commits, files changed, the diff with ten lines of context, from a
base recorded before dispatch) is adapted from the `review-package` script of Superpowers
6.4.1, https://github.com/obra/superpowers, MIT License, Copyright (c) 2025 Jesse Vincent.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from . import project_resolver
except ImportError:
    import project_resolver

ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = ROOT / "database" / "config.json"
WORK_DIRNAME = ".work"
TICKET_ID_RE = re.compile(r"^[A-Z]{2,}-[A-Z0-9]+-[0-9]+$")
CONTEXT_LINES = 10

EXIT_BAD_INPUT = 2
EXIT_NOTHING = 3


class PackageError(Exception):
    def __init__(self, message: str, code: int = EXIT_BAD_INPUT):
        super().__init__(message)
        self.code = code


def _configured_root():
    """Config `work_dir`: one root for every ticket's folder, or None."""
    try:
        configured = json.loads(CONFIG_PATH.read_text(encoding="utf-8")).get("work_dir")
    except (OSError, ValueError, AttributeError):
        configured = None
    return Path(configured).expanduser() if configured else None


def _repos() -> list:
    """(ticket prefix, checkout path) for the brain and every registered project."""
    out = []
    for proj in project_resolver.get_all_projects():
        if proj.get("path") and proj.get("ticket_prefix"):
            out.append((proj["ticket_prefix"].upper(), Path(proj["path"]).expanduser()))
    return out


def _worktrees(checkout: Path) -> list:
    """Every working tree of the repository `checkout` belongs to, itself first; just
    `checkout` when git cannot list them (not a checkout, git missing)."""
    found = [checkout]
    try:
        proc = subprocess.run(
            ["git", "-C", str(checkout), "worktree", "list", "--porcelain"],
            capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return found
    if proc.returncode == 0:
        for line in proc.stdout.decode("utf-8", "replace").splitlines():
            if line.startswith("worktree "):
                path = Path(line[len("worktree "):])
                if path not in found and path.resolve() != checkout.resolve():
                    found.append(path)
    return found


def work_roots() -> list:
    """Every folder a ticket's papers can live under: `work_dir` alone when it is set,
    else `<checkout>/.work` of the brain and of each registered project, and of every
    worktree of those repositories, where an implementer may be working (SIMP-D1-088 F2)."""
    configured = _configured_root()
    if configured:
        return [configured]
    roots = []
    for checkout in [ROOT] + [path for _, path in _repos()]:
        for tree in _worktrees(checkout):
            if tree / WORK_DIRNAME not in roots:
                roots.append(tree / WORK_DIRNAME)
    return roots


def ticket_dir(ticket: str) -> Path:
    if not TICKET_ID_RE.match(ticket or ""):
        raise PackageError(f"not a ticket id: {ticket!r} (expected e.g. SIMP-D1-079)")
    configured = _configured_root()
    if configured:
        return configured / ticket
    return ticket_repo(ticket) / WORK_DIRNAME / ticket


def ticket_repo(ticket: str) -> Path:
    """The checkout a ticket's prefix names: the registered project's, else the brain's."""
    prefix = ticket.split("-", 1)[0].upper()
    return next((path for p, path in _repos() if p == prefix), ROOT)


def _git(repo, *args, env=None) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, env=env,
    )
    if proc.returncode != 0:
        raise PackageError(
            f"git {' '.join(args)} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout.decode("utf-8", "replace")


def _tracked_in_checkout(path: Path):
    """The checkout's top folder when `path` lies in a git working tree and git would track
    it there (no ignore rule covers it); None when it is outside every checkout or ignored."""
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    proc = subprocess.run(
        ["git", "-C", str(probe), "rev-parse", "--show-toplevel"], capture_output=True)
    if proc.returncode != 0:
        return None
    top = Path(proc.stdout.decode("utf-8", "replace").strip())
    ignored = subprocess.run(
        ["git", "-C", str(top), "check-ignore", "-q", "--no-index", str(path)],
        capture_output=True)
    return None if ignored.returncode == 0 else top


def _refuse_tracked(path: Path) -> None:
    top = _tracked_in_checkout(path)
    if top is not None:
        raise PackageError(
            f"refusing to write where git would track it: {path} (papers are never "
            f"committed; add `{WORK_DIRNAME}/` to {top / '.gitignore'})")


def repo_root(start) -> Path:
    try:
        return Path(_git(start, "rev-parse", "--show-toplevel").strip())
    except (PackageError, OSError):
        raise PackageError(f"not a git checkout: {start}") from None


def _common_dir(start):
    """The repository a folder belongs to (shared by all its worktrees), or None."""
    proc = subprocess.run(
        ["git", "-C", str(start), "rev-parse", "--git-common-dir"], capture_output=True)
    if proc.returncode != 0:
        return None
    found = Path(proc.stdout.decode("utf-8", "replace").strip())
    return (found if found.is_absolute() else Path(start) / found).resolve()


def checkout_for(ticket: str, given=None) -> Path:
    """The checkout under review: `--repo` when given; otherwise the current folder when it
    is a checkout of the ticket's own repository (a worktree of it counts), else the checkout
    the ticket's prefix names. So the base and the diff come from the same repository as the
    scratch folder, wherever the command is run from (SIMP-D1-088 F1)."""
    if given is not None:
        return repo_root(given)
    own = ticket_repo(ticket)
    here = _common_dir(".")
    if here is not None and here == _common_dir(own):
        return repo_root(".")
    return repo_root(own)


def snapshot(repo) -> tuple:
    """The working tree as a git object: (sha, kind).

    A clean tree is its HEAD commit. A dirty one becomes a tree object written through a
    copy of the index, so nothing the user or an agent has staged is disturbed.
    """
    if not _git(repo, "status", "--porcelain").strip():
        return _git(repo, "rev-parse", "HEAD").strip(), "commit"
    index = Path(_git(repo, "rev-parse", "--git-path", "index").strip())
    if not index.is_absolute():
        index = Path(repo) / index
    fd, tmp = tempfile.mkstemp(prefix="simplex-index-")
    os.close(fd)
    try:
        if index.exists():
            shutil.copyfile(index, tmp)
        else:
            os.unlink(tmp)
        env = dict(os.environ, GIT_INDEX_FILE=tmp)
        _git(repo, "add", "-A", env=env)
        return _git(repo, "write-tree", env=env).strip(), "working tree snapshot"
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def resolve(repo, ref: str) -> tuple:
    """(full sha, object type) for a commit or tree reference."""
    proc = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", ref], capture_output=True)
    sha = proc.stdout.decode("utf-8", "replace").strip()
    if proc.returncode != 0 or not sha:
        raise PackageError(f"cannot resolve {ref!r} in {repo}")
    kind = _git(repo, "cat-file", "-t", sha).strip()
    if kind not in ("commit", "tree"):
        raise PackageError(f"{ref!r} is a {kind}, not a commit or a tree")
    return sha, kind


def build(repo, base: str, head: str = None) -> dict:
    """The package text and its facts for base..head (head None = the working tree now)."""
    base_sha, base_kind = resolve(repo, base)
    if head:
        head_sha, head_kind = resolve(repo, head)
        head_label = head_kind
    else:
        head_sha, head_label = snapshot(repo)
        head_kind = "commit" if head_label == "commit" else "tree"

    commits = ""
    if base_kind == head_kind == "commit":
        ancestor = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", base_sha, head_sha],
            capture_output=True)
        if ancestor.returncode != 0:
            raise PackageError(
                f"head is not a descendant of base: {base_sha[:7]}..{head_sha[:7]}", EXIT_NOTHING)
        commits = _git(repo, "log", "--oneline", f"{base_sha}..{head_sha}")
    elif base_kind == "commit" and not head:
        # A snapshot of the working tree: the commits under it are base..HEAD.
        tip = _git(repo, "rev-parse", "HEAD").strip()
        under = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", base_sha, tip],
            capture_output=True)
        if under.returncode == 0:
            commits = _git(repo, "log", "--oneline", f"{base_sha}..{tip}")
    listed = commits.rstrip("\n")
    if head_label == "working tree snapshot":
        listed = (listed + "\n" if listed else "(none)\n") + \
            "(the working tree holds changes on top of these that are not committed)"

    stat = _git(repo, "diff", "--stat", base_sha, head_sha)
    if not stat.strip():
        raise PackageError(f"nothing changed between {base_sha[:7]} and {head_sha[:7]}", EXIT_NOTHING)
    files = [f for f in _git(repo, "diff", "--name-only", base_sha, head_sha).splitlines() if f]
    diff = _git(repo, "diff", f"-U{CONTEXT_LINES}", base_sha, head_sha)

    text = "\n".join([
        f"# Review package: {base_sha}..{head_sha}",
        f"Repository: {repo}",
        f"Head is a {head_label}.",
        "",
        "## Commits",
        listed or "(none)",
        "",
        "## Files changed",
        stat.rstrip("\n"),
        "",
        "## Diff",
        diff,
    ])
    return {
        "text": text, "base": base_sha, "head": head_sha, "head_label": head_label,
        "commits": len(commits.splitlines()), "files": len(files),
    }


def _write(out: Path, text: str) -> int:
    _refuse_tracked(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    out.write_bytes(data)
    return len(data)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="simplex review-package",
        description="Write the diff for a review to a file in the ticket's scratch folder.")
    parser.add_argument("--ticket", required=True, help="the work ticket, e.g. SIMP-D1-079")
    parser.add_argument("--init", action="store_true",
                        help="create the scratch folder and print it with the current base")
    parser.add_argument("--base", help="commit or tree recorded before the dispatch")
    parser.add_argument("--head", help="commit to review (default: the working tree as it is now)")
    parser.add_argument("--repo", help="the checkout under review (default: the ticket's own "
                        "checkout, or the current folder when it is a worktree of it)")
    parser.add_argument("--out", help="write here instead (never where git would track it)")
    args = parser.parse_args(argv)

    try:
        folder = ticket_dir(args.ticket)
        repo = checkout_for(args.ticket, args.repo)
        if args.init:
            _refuse_tracked(folder)
            folder.mkdir(parents=True, exist_ok=True)
            sha, label = snapshot(repo)
            print(f"scratch: {folder}")
            print(f"checkout: {repo}")
            print(f"base: {sha} ({label})")
            return 0
        if not args.base:
            raise PackageError("--base is required (or --init to record one)")
        pkg = build(repo, args.base, args.head)
        out = Path(args.out).expanduser() if args.out else \
            folder / f"review-{pkg['base'][:7]}..{pkg['head'][:7]}.diff"
        size = _write(out, pkg["text"])
    except PackageError as e:
        print(f"ERROR {e}", file=sys.stderr)
        return e.code

    print(f"wrote {out}: {pkg['commits']} commit(s), {pkg['files']} file(s), {size} bytes")
    print(f"checkout: {repo}")
    print(f"base: {pkg['base']}")
    print(f"head: {pkg['head']} ({pkg['head_label']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
