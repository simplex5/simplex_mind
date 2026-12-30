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

Commit guard (SIMP-D1-120): `commit` refuses, after staging and before
`git commit`, a staged generated path, project content added to the tracked
MEMORY.md / systems.md or under testing/ (SIMP-D1-347, SIMP-M-D1-430), local
home/checkout/non-C-drive paths (including Git Bash /x/... forms) added under
testing/, any term of the local `private_names` list in database/config.json,
and an added `[agent]` evidence line in a testing/**-manual-tests.md checklist
(SIMP-D1-110: agent evidence goes to the runner's marks only). There is no
override flag.

File gate (SIMP-D2-233): `commit` also refuses a file the commit adds that
nothing uses (file_sweep's reach: no hook, command, script, import or live doc
reaches it) and no keep entry covers. When the scan itself fails it prints
`[file-gate degraded: ...]` and the commit goes on; the repo-wide test in
tests/test_file_sweep.py still catches the file in CI. The rules for the
sweep, the keep entries and the archive: docs/rules/640-file-sweep.md.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from fnmatch import fnmatchcase
from pathlib import Path

try:
    from ._common import REPO_ROOT as _PROJECT_ROOT
except ImportError:
    from _common import REPO_ROOT as _PROJECT_ROOT

try:
    from . import project_resolver
except ImportError:
    import project_resolver

try:
    from . import local_ci
except ImportError:
    import local_ci

# Directories that are framework source
FRAMEWORK_DIRS = [
    "src/",
    "tests/",
    ".github/",
    "scripts/",
    # The agent office page: source, images and the committed bundle (SIMP-D2-161).
    "office/",
    # The browser dashboard (SIMP-D2-241): server, web app with its committed build, launcher,
    # extension; its own .gitignore keeps data/ (token, marks, captures) and node_modules out.
    "dashboard/",
    # Agent/skill definitions are framework content (SIMP-D2-050, SIMP-D2-272); the rest of
    # .claude/ (settings.local.json, scheduled_tasks.lock) and .agents/model_map.local.json stay unlisted.
    ".claude/agents/",
    ".claude/skills/",
    ".agents/agents/",
    ".agents/rules/",
    ".hermes/skills/",
    ".hermes/agents/",
    # Manual-test checklists (SIMP-D2-080): committed on develop, stripped
    # from master by `merge-master` — see cmd_merge_master.
    "testing/",
]

# Directories that exist on develop but must never reach master (SIMP-D2-080).
DEVELOP_ONLY_DIRS = ["testing"]

# Individual root files that are framework source
FRAMEWORK_FILES = [
    "CLAUDE.md",
    "AGENTS.md",
    "SETUP.md",
    "SETUP-WINDOWS.md",
    "HUMAN_INSTRUCTIONS.md",
    "PRIVACY.md",
    ".gitattributes",
    "requirements.txt",
    "requirements-dev.txt",
    "pyproject.toml",
    ".claude/settings.json",
    ".agents/model_map.json",
    ".agents/skills.json",
    ".agents/hooks.json",
    ".hermes/model_map.json",
    ".gitignore",
    "README.md",
    "database/ARCHITECTURE.md",
    "database/memory/MEMORY.md",
    "database/memory/systems.md",
    # the file sweep's folder rules and keep entries (SIMP-D2-233)
    "database/file_keep.json",
    # tracked file-role, consistency-rule, and file-chain config (SIMP-D1-325)
    "docs/repo_consistency.yaml",
]


# Files `simplex project use` generates (docs/project-layer-spec.md section 7):
# git-ignored, never staged by this tool, refused by the commit guard. The ten
# .gitignore patterns, with .gitignore's meaning (`.mcp.json` has no slash, so it
# matches at any depth; `*` never crosses a `/`); _is_generated() matches them.
# Not as `:(exclude)` pathspecs on `git add`: git rejects those when they name an
# existing ignored file ("paths are ignored", F8), so _git_add filters explicit
# arguments and unstages what a directory argument swept in.
GENERATED_PATTERNS = [
    ".claude/settings.local.json",
    ".mcp.json",
    ".claude/agents/*--*.md",
    ".agents/agents/*--*.md",
    ".agents/model_map.local.json",
    ".claude/skills/*--*/",
    ".hermes/agents/*--*.md",
    ".hermes/skills/*--*/",
    ".hermes/model_map.local.json",
    "database/generated.json",
]

# Tracked files that must stay project-free (spec 3.10): the guard's
# project-content rule reads the lines added to these two and under testing/ (SIMP-D1-347).
PROJECT_FREE_FILES = ["database/memory/MEMORY.md", "database/memory/systems.md"]

# Placeholder home basenames that must remain allowed in checklists/docs (SIMP-D1-347).
_GENERIC_HOME_NAMES = frozenset(
    {"user", "you", "u", "me", "tester", "bob", "alice", "sam", "x", "developer", "runner"}
)

# Agent evidence (SIMP-D1-110): an agent checklist pass records its evidence in
# the runner's marks (simplex checklist marks), never as `[agent] ...` lines in
# the checklist file. The rule reads the lines added to any checklist (pending
# or under completed/); a `_reviewed.md` twin carries the user's own
# annotations and is not matched.
CHECKLIST_PREFIX = "testing/"
CHECKLIST_SUFFIX = "-manual-tests.md"
AGENT_EVIDENCE_TAG = "[agent]"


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
    print git's stderr and exit 1.

    Generated paths are never staged (SIMP-D1-120), whatever the arguments: an
    explicit one is dropped, and one a directory argument swept in is unstaged
    again. One that was already staged before this call is left as it was, so
    the commit guard refuses it and the index stays as the user had it."""
    paths = [p for p in paths if not _is_generated(p)]
    if not paths:
        return
    before = set(_staged_generated())
    # literal pathspecs: `--paths "notes[1].md"` must never stage a sibling notes1.md
    specs = [f":(literal){p}" for p in paths]
    res = _git("add", "--", *specs, check=False)
    if res.returncode != 0 and "index.lock" in (res.stderr or ""):
        time.sleep(ADD_RETRY_DELAY)
        res = _git("add", "--", *specs, check=False)
    if res.returncode != 0:
        print(f"[git_commit] git add failed (exit {res.returncode}): "
              f"{(res.stderr or res.stdout).strip() or 'no message'}", file=sys.stderr)
        sys.exit(1)
    swept = [p for p in _staged_generated() if p not in before]
    if swept:
        _unstage(swept)


def _removal_staged(path: str) -> bool:
    """True when `path` is gone from the working tree and from the index and its
    removal is already staged (a `git rm`, as the archive mover runs): `git add`
    would fail on it with "pathspec did not match" (SIMP-D2-233). Literal
    pathspecs: a name holding `[1]` must not match a sibling."""
    if (_PROJECT_ROOT / path).exists():
        return False
    if _git("--literal-pathspecs", "ls-files", "--", path, check=False).stdout.strip():
        return False
    res = _git("--literal-pathspecs", "diff", "--cached", "--name-only", "--diff-filter=D", "--", path,
               check=False)
    return bool(res.stdout.strip())


def _staged_generated() -> list[str]:
    """Staged paths (added, modified, renamed to) that are generated."""
    return [p for p in _staged_paths() if _is_generated(p)]


def _unstage(paths: list[str]) -> None:
    """Put the index entries of `paths` back to HEAD (removed when HEAD lacks
    them); on a repo with no commit yet, take them out of the index."""
    if _git("rev-parse", "--verify", "-q", "HEAD", check=False).returncode == 0:
        res = _git("reset", "-q", "HEAD", "--", *paths, check=False)
    else:
        res = _git("rm", "-q", "--cached", "--", *paths, check=False)
    if res.returncode != 0:
        print(f"[git_commit] could not unstage generated paths (exit {res.returncode}): "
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


# ── Commit guard (SIMP-D1-120) ───────────────────────────────────────────────

def _is_generated(path: str) -> bool:
    """True when `path` (repo-relative, file or directory) matches one of the
    ten GENERATED_PATTERNS. Case-insensitive: on Windows and macOS a
    differently cased spelling names the same file."""
    p = path.replace("\\", "/").lower()
    while p.startswith("./"):
        p = p[2:]
    p = p.rstrip("/")
    parts = p.split("/")
    if p in (".claude/settings.local.json", ".agents/model_map.local.json",
             ".hermes/model_map.local.json", "database/generated.json"):
        return True
    if parts[-1] == ".mcp.json":
        return True
    if len(parts) == 3 and parts[:2] in ([".claude", "agents"], [".agents", "agents"], [".hermes", "agents"]):
        return fnmatchcase(parts[2], "*--*.md")
    if len(parts) >= 3 and parts[:2] in ([".claude", "skills"], [".hermes", "skills"]):
        return fnmatchcase(parts[2], "*--*")
    return False


def _word_re(term: str, flags: int = re.IGNORECASE) -> "re.Pattern[str]":
    """Whole-word match of `term`: no letter or digit on either side. An
    underscore separates words, as in file names (`<name>_notes.md`)."""
    return re.compile(r"(?<![^\W_])" + re.escape(term) + r"(?![^\W_])", flags)


# A project path ends where the text ends or a separator follows, not where a
# longer name goes on: `~/x/comfy` must not match `~/x/comfyui-tools`, but a
# sentence's full stop after the path still ends it.
_PATH_END = r"(?![\w-]|\.[\w-])"


def _guard_projects(root: Path | None = None) -> tuple[list[tuple[str, "re.Pattern[str]"]], str | None]:
    """(label, pattern) pairs for the project-content rule, from the local
    projects.yaml at `root` (default: this repo); (patterns, error) with error set
    when the file exists but cannot be parsed. Parsed with project_resolver's own
    parser: its load_projects() expands `path:`, and the rule needs the path as
    written too."""
    yaml_path = (root or _PROJECT_ROOT) / "projects.yaml"
    if not yaml_path.is_file():
        return [], None
    try:
        data = project_resolver._parse_yaml(yaml_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("top level is not a mapping")
        projects = data.get("projects") or {}
        if not isinstance(projects, dict):
            raise ValueError("'projects' is not a mapping")
        patterns = []
        for name, cfg in projects.items():
            cfg = cfg or {}
            if not isinstance(cfg, dict):
                raise ValueError(f"entry '{name}' is not a mapping")
            name = str(name)
            patterns.append((f"project {name}: name '{name}'", _word_re(name)))
            branch = cfg.get("branch")
            if branch:
                patterns.append((f"project {name}: branch '{branch}'", _word_re(str(branch))))
            # Same default as project_resolver.load_projects.
            prefix = str(cfg.get("ticket_prefix") or name.upper()[:4])
            patterns.append((f"project {name}: ticket prefix '{prefix}-'",
                             re.compile(r"(?<![^\W_])" + re.escape(prefix) + "-")))
            path_str = str(cfg.get("path") or "").strip().rstrip("/\\")
            if path_str:
                for form in dict.fromkeys([path_str, os.path.expanduser(path_str)]):
                    patterns.append((f"project {name}: path '{form}'",
                                     re.compile(re.escape(form) + _PATH_END)))
        return patterns, None
    except Exception as e:  # any parse failure: the guard fails closed
        return [], f"projects.yaml cannot be parsed ({e})"


def _branch_project(branch: str, root: Path | None = None) -> str | None:
    """The name of the projects.yaml project at `root` (default: this repo) whose
    `branch:` is `branch`, or None: no such project, an empty branch (no commit
    yet), or a file that cannot be parsed (_guard_projects reports that one)."""
    yaml_path = (root or _PROJECT_ROOT) / "projects.yaml"
    if not branch or not yaml_path.is_file():
        return None
    try:
        data = project_resolver._parse_yaml(yaml_path.read_text(encoding="utf-8"))
        projects = data.get("projects") or {}
        for name, cfg in projects.items():
            if isinstance(cfg, dict) and str(cfg.get("branch") or "") == branch:
                return str(name)
    except Exception:
        return None
    return None


def _guard_private_names(root: Path | None = None) -> tuple[list[tuple[str, "re.Pattern[str]"]], str | None]:
    """(term, pattern) pairs from `private_names` in the local database/config.json
    at `root` (default: this repo); a missing file or key is an empty list, a file
    that exists but cannot be read as that shape is an error (the guard fails closed)."""
    cfg_path = (root or _PROJECT_ROOT) / "database" / "config.json"
    if not cfg_path.is_file():
        return [], None
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            raise ValueError("top level is not an object")
        names = cfg.get("private_names") or []
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ValueError("'private_names' is not a list of strings")
    except Exception as e:
        return [], f"database/config.json cannot be parsed ({e})"
    return [(n.strip(), _word_re(n.strip())) for n in names if n.strip()], None


def _guard_local_paths(root: Path | None = None, home: Path | None = None) -> list[tuple[str, "re.Pattern[str]"]]:
    """(label, pattern) pairs matching this machine's home directory, checkout
    directory (when outside tempdir), and non-C local Windows project drives
    (Windows and Git Bash forms) for added lines under testing/ (SIMP-D1-347,
    SIMP-M-D1-430 Option A)."""
    patterns: list[tuple[str, "re.Pattern[str]"]] = []
    seen_forms: set[str] = set()

    def _add_form(label: str, form: str, ci: bool = False) -> None:
        cleaned = form.rstrip("/\\")
        if not cleaned or cleaned in ("/", "\\") or cleaned in seen_forms:
            return
        seen_forms.add(cleaned)
        flags = re.IGNORECASE if ci or ":" in cleaned or os.name == "nt" else 0
        patterns.append((label, re.compile(re.escape(cleaned) + _PATH_END, flags)))

    def _add_path_forms(label: str, path_obj: Path) -> None:
        posix_form = path_obj.as_posix().rstrip("/")
        _add_form(label, posix_form)
        _add_form(label, str(path_obj).rstrip("\\/"))
        drive_m = re.match(r"^([A-Za-z]):/(.*)$", posix_form)
        if drive_m:
            _add_form(label, f"/{drive_m.group(1).lower()}/{drive_m.group(2)}", ci=True)

    try:
        home_dir = Path(home) if home is not None else Path.home()
    except (OSError, RuntimeError):
        home_dir = None

    if home_dir is not None and home_dir.name.lower() not in _GENERIC_HOME_NAMES and len(home_dir.parts) >= 2:
        _add_path_forms("local home path", home_dir)

    try:
        repo_dir = (Path(root) if root is not None else _PROJECT_ROOT).resolve()
        tmp_dir = Path(tempfile.gettempdir()).resolve()
        in_temp = repo_dir == tmp_dir or tmp_dir in repo_dir.parents
    except (OSError, RuntimeError):
        repo_dir = None
        in_temp = True

    if repo_dir is not None and not in_temp:
        _add_path_forms("local checkout path", repo_dir)

    patterns.append((
        "local drive path",
        re.compile(
            r"(?<![A-Za-z0-9_])[D-Z]:[/\\]{1,2}(?:projects|Users|code|work|dev|repos|Documents|Desktop|home)"
            + _PATH_END,
            re.IGNORECASE,
        ),
    ))
    patterns.append((
        "local drive path",
        re.compile(
            r"(?<![A-Za-z0-9_./:-])/(?:cygdrive/)?[d-z]/(?:projects|Users|code|work|dev|repos|Documents|Desktop|home)"
            + _PATH_END,
            re.IGNORECASE,
        ),
    ))
    return patterns


def load_guard_terms(root: Path | None = None):
    """The guard's matchers, for the guard and for memory_sync (which keeps out of
    the tracked MEMORY.md every entry the guard would refuse, SIMP-D1-120):
    (project patterns, private-name patterns, errors). Each pattern list holds
    (label, compiled pattern); an error names a file that cannot be parsed."""
    projects, proj_err = _guard_projects(root)
    names, names_err = _guard_private_names(root)
    return projects, names, [e for e in (proj_err, names_err) if e]


def text_hits(text: str, patterns) -> list[str]:
    """The labels of `patterns` (from load_guard_terms) that match `text`."""
    return [label for label, rx in patterns if rx.search(text)]


def _staged_paths() -> list[str]:
    """Paths the staged change adds, modifies or renames to (deletions excluded:
    removing a file must always be possible)."""
    res = _git("-c", "core.quotePath=false", "diff", "--cached", "--name-only",
               "--diff-filter=ACMRT", "-z", check=False)
    return [p for p in (res.stdout or "").split("\0") if p]


def _staged_added() -> list[str]:
    """Paths the staged change adds. No rename detection: a file moved to a new
    path is an added path there, and the gate asks about it."""
    res = _git("-c", "core.quotePath=false", "diff", "--cached", "--name-only", "--no-renames",
               "--diff-filter=A", "-z", check=False)
    return [p for p in (res.stdout or "").split("\0") if p]


# The file gate's two ways out, printed under its REFUSED lines (SIMP-D2-233).
FILE_GATE_EXITS = (
    "A file the commit adds must be used or kept. Either add a keep entry: `simplex files resolve "
    "<ID> --keep \"<reason>\" --until <date>` after `simplex files sweep`, or an entry with a path, a "
    "reason and a review_by date in database/file_keep.json; or make something use it: link it from a "
    "live doc, import it, or name it from a hook, command or script."
)


def _file_gate(added: list[str]) -> list[str]:
    """The REFUSED lines for the added paths nothing reaches and no keep entry
    covers (file_sweep.unreached_among); empty = allowed. Only the rules in
    file_sweep.BLOCKING_RULES refuse (unreached, doc-only, test-only); an expired
    keep is the weekly sweep's matter, never a refusal. When the scan raises, prints
    `[file-gate degraded: ...]` and allows: the repo-wide test still catches
    the file in CI. Staged paths only: an untracked name is never printed."""
    if not added:
        return []
    try:
        try:
            from . import file_sweep
        except ImportError:
            import file_sweep
        cands = file_sweep.unreached_among(_PROJECT_ROOT, added)
    except Exception as e:  # fail open: the gate never blocks on its own failure
        print(f"[file-gate degraded: {type(e).__name__}: {e}]")
        return []
    return [f"REFUSED {c.path}: {c.rule} - {c.why}" for c in cands if c.rule in file_sweep.BLOCKING_RULES]


def _consistency_warnings(
    staged_paths: list[str],
    added_lines: list[tuple[str, int, str]],
) -> list[str]:
    """Non-blocking WARN lines for missed file chains and consistency-rule hits on
    staged changes (SIMP-D1-325, SIMP-M-D1-408). Never blocks a commit; fails open on error."""
    if not (_PROJECT_ROOT / "docs" / "repo_consistency.yaml").is_file():
        return []
    try:
        try:
            from . import repo_consistency
        except ImportError:
            import repo_consistency
        found = repo_consistency.check_staged(_PROJECT_ROOT, staged_paths, added_lines)
    except Exception as e:  # fail open: warnings never block commits
        print(f"[git_commit] [consistency-warn degraded: {type(e).__name__}: {e}]")
        return []
    lines: list[str] = []
    for ch in found.get("chains") or []:
        matched = ", ".join(ch["matched"])
        missing = ", ".join(ch["missing"])
        lines.append(f"WARN chain ({ch['id']}): {matched} changed without partner(s): {missing}")
    for hit in found.get("rule_hits") or []:
        lines.append(
            f"WARN consistency ({hit['rule_id']}, {hit['severity']}): "
            f"{hit['path']}:{hit['line']} - {hit['description']}"
        )
    return lines


def _file_index_warnings(staged_paths: list[str]) -> list[str]:
    """Non-blocking WARN tag-audit hints from `database/file_index.db` for staged
    files sharing critical tags with other tracked files (SIMP-D1-326). Never
    blocks a commit; fails open on error."""
    if not staged_paths or not (_PROJECT_ROOT / "docs" / "repo_consistency.yaml").is_file():
        return []
    try:
        try:
            from . import file_index
        except ImportError:
            import file_index
        related = file_index.related_files_for_paths(_PROJECT_ROOT, staged_paths, max_per_tag=15)
    except Exception as e:  # fail open: warnings never block commits
        print(f"[git_commit] [file-index-warn degraded: {type(e).__name__}: {e}]")
        return []
    shared_by_tag = (related.get("shared_by_tag") or {}) if isinstance(related, dict) else {}
    if not shared_by_tag:
        return []
    sorted_tags = sorted(
        ((tag, peers) for tag, peers in shared_by_tag.items() if peers),
        key=lambda item: (len(item[1]), item[0]),
    )
    if not sorted_tags:
        return []
    lines: list[str] = []
    for tag, peers in sorted_tags[:5]:
        count_str = f"{len(peers)}+" if len(peers) >= 15 else str(len(peers))
        sample = ", ".join(peers[:3])
        lines.append(
            f"WARN tag-audit ({tag}): {count_str} related file(s) (e.g. {sample}) "
            f"— inspect: simplex files query --tag {tag}"
        )
    if len(sorted_tags) > 5:
        rest = ", ".join(t for t, _ in sorted_tags[5:])
        lines.append(f"WARN tag-audit: +{len(sorted_tags) - 5} more shared tag(s): {rest}")
    return lines


def _refresh_file_index() -> None:
    """Post-commit incremental refresh of `database/file_index.db` (SIMP-D1-326).
    Fails open so a commit that already succeeded never fails."""
    if not (_PROJECT_ROOT / "docs" / "repo_consistency.yaml").is_file():
        return
    try:
        try:
            from . import file_index
        except ImportError:
            import file_index
        file_index.sync_index(_PROJECT_ROOT)
    except Exception as e:  # fail open: commit already succeeded
        print(f"[git_commit] [file-index-sync degraded: {type(e).__name__}: {e}]")


def _staged_added_lines() -> list[tuple[str, int, str]]:
    """(path, line number in the new file, text) for every added line of the
    staged change. Removed lines never count."""
    res = _git("-c", "core.quotePath=false", "diff", "--cached", "-U0", "--no-color",
               "--no-ext-diff", "--no-textconv", "--no-prefix", check=False)
    out: list[tuple[str, int, str]] = []
    path, lineno, in_hunk = None, 0, False
    for line in (res.stdout or "").splitlines():
        if line.startswith("diff --git "):
            path, in_hunk = None, False
        elif not in_hunk and line.startswith("+++ "):
            # git ends the header with a TAB when the path holds a space
            target = line[4:].rstrip("\t")
            if target.startswith('"') and target.endswith('"'):
                target = target[1:-1]
            path = None if target == "/dev/null" else target
        elif line.startswith("@@"):
            m = re.match(r"@@ -\S+ \+(\d+)", line)
            lineno, in_hunk = (int(m.group(1)) if m else 0), True
        elif in_hunk and line.startswith("+"):
            if path is not None:
                out.append((path, lineno, line[1:]))
            lineno += 1
        elif in_hunk and line.startswith(" "):
            lineno += 1
    return out


def _commit_guard(message: str) -> list[str]:
    """The REFUSED lines for the staged change and `message`; empty = allowed.
    Rules (memory #461): generated path, project content in the project-free
    files, private name, agent evidence in a checklist (SIMP-D1-110). No
    override flag (ruling R4).

    On a registered project's own brain branch the project-content rule skips
    that project's own terms: branch mode keeps its systems section in
    systems.md there (ruling R10). Other projects' terms, generated paths and
    private names are refused on every branch."""
    hits: list[str] = []
    projects, names, errors = load_guard_terms()
    local_paths = _guard_local_paths()
    own = _branch_project(_current_branch())
    if own is not None:
        projects = [(label, rx) for label, rx in projects
                    if not label.startswith(f"project {own}: ")]
    for err in errors:
        hits.append(f"REFUSED broken file: {err} - fix the file, the guard cannot check without it")

    paths = _staged_paths()
    for p in paths:
        if _is_generated(p):
            hits.append(f"REFUSED generated path: {p} - generated by simplex project use, never committed")
        for term in text_hits(p, names):
            hits.append(f"REFUSED private name: path {p} - term '{term}'")

    for path, lineno, text in _staged_added_lines():
        if path in PROJECT_FREE_FILES or path.startswith(CHECKLIST_PREFIX):
            for label in text_hits(text, projects):
                hits.append(f"REFUSED project content: {path}:{lineno} - {label}")
        if path.startswith(CHECKLIST_PREFIX):
            for label in dict.fromkeys(text_hits(text, local_paths)):
                hits.append(f"REFUSED local path: {path}:{lineno} - {label} (use ~/... or a placeholder path)")
        for term in text_hits(text, names):
            hits.append(f"REFUSED private name: {path}:{lineno} - term '{term}'")
        if (path.startswith(CHECKLIST_PREFIX) and path.endswith(CHECKLIST_SUFFIX)
                and text.lstrip().startswith(AGENT_EVIDENCE_TAG)):
            hits.append(f"REFUSED agent evidence: {path}:{lineno} - [agent] text belongs in the "
                        "runner's marks (simplex checklist marks), not in the checklist")

    for term in text_hits(message, names):
        hits.append(f"REFUSED private name: commit message - term '{term}'")
    return hits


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

    removed = []
    if args.paths:
        # Stage only specified paths; never a generated one (SIMP-D1-120)
        paths = []
        for p in args.paths:
            if _is_generated(p):
                print(f"[git_commit] Skipping {p}: generated by simplex project use, never committed")
            elif _removal_staged(p):
                # git rm already staged it (the archive mover does); git add would fail on it
                print(f"[git_commit] {p}: removal already staged")
                removed.append(p)
            else:
                paths.append(p)
    else:
        # Stage all framework paths
        paths = _collect_framework_paths()

    if not paths and not removed:
        print("[git_commit] No files to stage", file=sys.stderr)
        sys.exit(1)

    if paths:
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

    # Commit guard (SIMP-D1-120): nothing is committed and the index stays as
    # staged, so the user can unstage the path or reword the line. With nothing
    # staged there is nothing to guard: git's clean-tree message below stands.
    refused = _commit_guard(args.message) if staged_out else []
    # File gate (SIMP-D2-233): only what this commit adds; a removal-only commit is never scanned.
    unused = _file_gate(_staged_added()) if staged_out else []
    if refused or unused:
        for line in refused + unused:
            print(f"[git_commit] {line}", file=sys.stderr)
        if refused:
            print("[git_commit] Nothing committed; the index is left as staged. Unstage the path "
                  "(git restore --staged <path>) or reword the line, then commit again. "
                  "No flag overrides this guard.", file=sys.stderr)
        if unused:
            lead = "" if refused else "Nothing committed; the index is left as staged. "
            print(f"[git_commit] {lead}{FILE_GATE_EXITS}", file=sys.stderr)
        sys.exit(1)

    # Repo consistency & file-index tag warnings (SIMP-D1-325, SIMP-D1-326): warn only, never block.
    if staged_out:
        staged_paths = _staged_paths()
        for warn_line in _consistency_warnings(staged_paths, _staged_added_lines()):
            print(f"[git_commit] {warn_line}")
        for warn_line in _file_index_warnings(staged_paths):
            print(f"[git_commit] {warn_line}")

    result = _git("commit", "-m", args.message, check=False)
    if result.returncode == 0:
        # Extract short summary from git output
        first_line = result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""
        print(f"[git_commit] Committed: {first_line}")
        _refresh_file_index()
    else:
        msg = result.stdout.strip() or result.stderr.strip()
        if "nothing to commit" in msg or "nothing added to commit" in msg:
            # git words the clean case differently when untracked files exist (SIMP-D2-081)
            print("[git_commit] Nothing to commit — working tree clean")
        else:
            print(f"[git_commit] Commit failed: {msg}", file=sys.stderr)
            sys.exit(1)


def _local_ci_not_green(sha: str) -> tuple[list[str], str]:
    """Each required OS whose newest local CI status counting for sha is not success, as
    '<os> <state>' or '<os> not reported', and the sha whose marks those are: sha itself, or
    its newest all-green ancestor when every later commit changes only docs, checklists or
    top-level .md files (SIMP-L3-059). Raises local_ci.CIUnavailable."""
    states, marks = local_ci.effective_states(sha, _PROJECT_ROOT)
    return ([f"{ctx.split('/', 1)[-1]} {states.get(ctx) or 'not reported'}"
             for ctx in local_ci.REQUIRED_CONTEXTS if states.get(ctx) != "success"], marks)


def _merge_master_pytest_cmd() -> list[str]:
    """The venv's pytest, in parallel when pytest-xdist is installed (SIMP-D1-135).
    Never -q: pyproject's addopts already carries it, and a second one hides the summary."""
    py = _PROJECT_ROOT / "venv" / ("Scripts" if sys.platform.startswith("win") else "bin") / "python"
    exe = str(py) if py.exists() or py.with_suffix(".exe").exists() else sys.executable
    return [exe, "-m", "pytest"] + local_ci.pytest_parallel_args(exe)


def _in_develop_only(path: str) -> bool:
    """True iff normalized POSIX path equals or sits inside any DEVELOP_ONLY_DIRS entry."""
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    for entry in DEVELOP_ONLY_DIRS:
        d = entry.replace("\\", "/").rstrip("/")
        if d and (p == d or p.startswith(f"{d}/")):
            return True
    return False


def _unmerged_paths() -> list[str]:
    """Return unquoted unmerged paths from the current merge index."""
    res = _git("-c", "core.quotePath=false", "diff", "--name-only", "--diff-filter=U", "-z", check=False)
    return [p for p in (res.stdout or "").split("\0") if p]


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
    # Local CI gate (SIMP-L3-059): master is what fresh machines clone, and cloud CI
    # runs only by hand, so all three OSes must be green on develop's commit (or on its
    # newest all-green ancestor, when every later commit changes only docs/checklists).
    head = _git("rev-parse", "HEAD").stdout.strip()
    short = head[:7]
    os_names = ", ".join(ctx.split("/", 1)[-1] for ctx in local_ci.REQUIRED_CONTEXTS)
    hint = ("Run 'simplex ci' on each machine for this commit (see 'simplex ci status'), "
            "or pass --skip-ci-check to override.")
    skip_reason = None
    try:
        not_green, marks = _local_ci_not_green(head)
    except local_ci.CIUnavailable as e:
        if not getattr(args, "skip_ci_check", False):
            print(f"[git_commit] local CI state unavailable for develop {short} — not merging: {e}. {hint}",
                  file=sys.stderr)
            sys.exit(1)
        skip_reason = f"not checked ({e})"
    else:
        if not_green and getattr(args, "skip_ci_check", False):
            skip_reason = ", ".join(not_green)
        elif not_green:
            print(f"[git_commit] local CI not green on develop {short} — not merging: "
                  f"{', '.join(not_green)}. {hint}", file=sys.stderr)
            sys.exit(1)
        elif marks != head:
            print(f"[git_commit] local CI green on {os_names} ({short}; marks from {marks[:7]}, "
                  "later commits change only docs/checklists)")
        else:
            print(f"[git_commit] local CI green on {os_names} ({short})")
    if skip_reason is not None:
        print(f"[git_commit] WARNING --skip-ci-check: merging without the local CI check ({skip_reason})",
              file=sys.stderr)
    if not args.skip_tests:
        res = subprocess.run(_merge_master_pytest_cmd(), cwd=_PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            print("[git_commit] pytest failed — not merging:\n" + (res.stdout[-1500:]), file=sys.stderr)
            sys.exit(1)
        print("[git_commit] pytest green")
    _git("checkout", "master")
    merge = _git("merge", "--no-ff", "--no-commit", "develop", check=False)
    if merge.returncode != 0:
        # Allow modify/delete (or other) conflicts exclusively inside DEVELOP_ONLY_DIRS
        # (e.g. testing/ modified on develop after a prior merge-master stripped it from master).
        unmerged = _unmerged_paths()
        if not unmerged or any(not _in_develop_only(p) for p in unmerged):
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
    remaining = _unmerged_paths()
    if remaining:
        _git("merge", "--abort", check=False)
        _git("checkout", "develop")
        print(
            "[git_commit] unmerged paths remain after stripping develop-only dirs — aborted, back on develop:\n"
            + "\n".join(remaining),
            file=sys.stderr,
        )
        sys.exit(1)
    note = f" ({', '.join(stripped)}/ stripped — develop-only)" if stripped else ""
    # The note joins the subject line: appended to the end it would land on a
    # trailer line (Co-Authored-By) and break trailer parsing.
    subject, sep, body = (args.message or "merge: develop into master").partition("\n")
    if skip_reason is not None:
        # Its own body line right after the subject's blank line, so trailers stay last.
        skip_line = f"Local CI check skipped (--skip-ci-check): {skip_reason}"
        body = skip_line + ("\n\n" + body.lstrip("\n") if body.strip() else "")
        sep = "\n\n"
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
                                    "refuses unless local CI is green on macOS, Linux and Windows for "
                                    "develop's commit (SIMP-L3-059), runs pytest first, --no-ff --no-commit "
                                    "merge, git rm of the dirs, "
                                    "commit, back to develop (SIMP-D2-080).")
    mm.add_argument("-m", "--message", default=None, help="Merge commit message")
    mm.add_argument("--skip-tests", action="store_true", help="Do not run pytest first")
    mm.add_argument("--skip-ci-check", action="store_true",
                    help="Merge without the local CI check (emergency override; recorded in the merge commit)")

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
