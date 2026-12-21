"""
Tool: File Sweep (scanner, sweep queue and archive mover) — SIMP-D2-233
Purpose: Answer "is this file used?" deterministically, queue the files no
         root reaches for an in-session review, and move the ones the user
         lets go to an archive folder outside the repo. Nothing is ever
         deleted: a file leaves the repo only by being copied to the archive,
         verified by sha256, and then removed (a tracked path through
         `git rm`, so the removal is staged for the orchestrator's commit).

A file is USED only when it is reached from a root. Being named in a list
(a registry) does not make it used.

Code graph (every file that is not .md):
    roots   the script paths in .claude/settings.json hook commands; the
            pyproject.toml [project.scripts] entry (src/simplex_cli/cli.py);
            every module in cli.py COMMANDS; scripts/bootstrap.sh; every path
            named in .github/workflows/*.yml. settings.json, pyproject.toml
            and the workflow files are reached themselves.
    edges   Python imports (AST, never by importing; bare names resolve
            against the four folders cli._ensure_skills_path puts on sys.path
            and the file's own folder); repo-relative path strings: a path
            word inside a string literal or a shell word, or a `/` join of
            string literals, that names a tracked file (tried against the
            repo root, the file's own folder, then the four folders). A string
            that names a FOLDER (only a word with a `/` in it, or a join of two
            or more literals; a bare `docs` never) reaches only the data and
            asset files under it (not .py, .sh, .ps1 or .md): code and docs are
            reached only by roots, imports, file-path strings and links.
            Comments are not edges: `#` comments in .sh, .ps1 (and `<# #>`
            blocks), .yml and .yaml files are dropped first.
Doc graph (.md):
    roots   CLAUDE.md, AGENTS.md, README.md, .claude/agents/*.md, every file
            under .claude/skills/.
    edges   markdown links and backticked repo paths (inline or in a fenced
            block) that contain a `/` or end in .md/.html, from a reached doc.
REGISTRIES are never edges (manifest.md, git_commit.py's path lists, the tree
block of rule 620, pyproject's [tool.ruff] excludes); rule
registry-names-missing reports their entries that name no existing path.

Rules: unreached, doc-only (a code file named only in docs, manifest.md
included), test-only (a code file reached only from tests/), copy-of-rules,
registry-names-missing (also a keep entry whose path is gone), untracked-old,
ignored-leftover, keep-expired.
Folder rules, runtime paths and tracked keep entries: database/file_keep.json.
Keeps on untracked paths live in the state file only: an untracked file name
never reaches a committed file (SIMP-D2-172). Such a local keep covers
untracked paths only; a tracked file is judged by database/file_keep.json alone.

Not seen: modules imported by a name built at run time (importlib with a
variable), paths built from variables, a file named with a different letter
case, and the content of untracked files (no copy-of-rules for them).

State: database/file_sweep_state.json (machine-local, git-ignored)
    {last_run, last_run_summary, last_run_error, next_id,
     pending:  [{id, path, rule, why, tracked, queued_at}],
     applied:  [... + action, resolved_at],
     rejected: [{path, rule, rejected_at}],
     local_keep: [{path, reason, review_by}]}

Usage:
    file_sweep.py scan [--json]                       # every candidate, nothing written
    file_sweep.py sweep                               # cron entry: queue candidates (cap 20)
    file_sweep.py review [--json]                     # the pending queue with a recommendation
    file_sweep.py resolve F1 F2 --archive             # move to the archive
    file_sweep.py resolve F3 --keep "<reason>" --until YYYY-MM-DD
    file_sweep.py resolve F4 --reject                 # never propose that (path, rule) again
    file_sweep.py archive <path>... --reason "<why>"  # move any file or folder by hand
    simplex files scan | sweep | review | resolve | archive   # same

Archive folder: `archive_dir` in database/config.json, default
<repo parent>/simplex_archive. Refused inside the repo or inside any git work
tree; never made a repository. Each dated folder holds files at their old
repo path; INDEX.md lists them.

Exit codes: 0 ok, 1 refused or failed (nothing applied on a refusal).
"""

import argparse
import ast
import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path

try:
    from ._common import REPO_ROOT
except ImportError:
    from _common import REPO_ROOT

STATE_REL = "database/file_sweep_state.json"
KEEP_REL = "database/file_keep.json"
CONFIG_REL = "database/config.json"
STATE_PATH = REPO_ROOT / "database" / "file_sweep_state.json"

MAX_PENDING = 20                 # queue cap; the rest come next week
UNTRACKED_DAYS = 14
COPY_MIN_RUN = 5                 # consecutive matching lines that make a copy
COPY_MIN_CHARS = 30              # shorter lines are skipped, neither counted nor breaking a run

SKILLS_REL = "src/utils/agent_skills"
# The folders cli._ensure_skills_path puts on sys.path: bare imports resolve here.
IMPORT_DIRS = (SKILLS_REL, f"{SKILLS_REL}/memory", f"{SKILLS_REL}/tickets", f"{SKILLS_REL}/conversation")
CLI_REL = "src/simplex_cli/cli.py"
SETTINGS_REL = ".claude/settings.json"
AGY_HOOKS_REL = ".agents/hooks.json"
PYPROJECT_REL = "pyproject.toml"
BOOTSTRAP_REL = "scripts/bootstrap.sh"
WORKFLOWS_REL = ".github/workflows"
DOC_ROOTS = ("CLAUDE.md", "AGENTS.md", "README.md")
TESTS_DIR = "tests"
RULE_HOME = ("CLAUDE.md", "AGENTS.md")
RULE_HOME_DIR = "docs/rules"
COPY_EXEMPT_DIR = "testing"
COPY_EXEMPT_DIRS = (COPY_EXEMPT_DIR, ".agents/rules")
# Text files whose `#` does not start a comment; in every other non-Python,
# non-doc text file (.sh, .ps1, .yml, .toml, .txt, .gitignore, ...) `#`
# comments are dropped before path words are read.
NO_HASH_COMMENTS = (".json", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".html", ".htm", ".css",
                    ".svg", ".xml", ".csv")
# A folder named by a path string reaches only its data and assets.
NO_FOLDER_REACH = (".py", ".sh", ".ps1", ".md")

# Registries: lists of paths that are never edges, even inside a reached file.
# kind: "doc" (the whole file), "py-names" (module-level assignments), "md-tree"
# (a fenced block drawn with tree characters), "toml-list" (one key of one table),
# "no-edges" (whole file excluded from edges; missing-entry check owned by the file's own tool).
# `check` names what registry-names-missing reads ("all", "none", or the assignment names).
REGISTRIES = [
    {"file": f"{SKILLS_REL}/manifest.md", "kind": "doc", "check": "all"},
    {"file": f"{SKILLS_REL}/git_commit.py", "kind": "py-names",
     "names": ("FRAMEWORK_DIRS", "FRAMEWORK_FILES", "DEVELOP_ONLY_DIRS", "GENERATED_PATTERNS"),
     "check": ("FRAMEWORK_DIRS", "FRAMEWORK_FILES", "DEVELOP_ONLY_DIRS")},
    {"file": "docs/rules/620-file-layout.md", "kind": "md-tree", "check": "all"},
    {"file": PYPROJECT_REL, "kind": "toml-list", "table": "tool.ruff", "key": "extend-exclude", "check": "all"},
    {"file": "docs/repo_consistency.yaml", "kind": "no-edges", "check": "none"},
]

# The files `archive` searches for lines that still name an archived path.
NAMED_IN_FILES = (f"{SKILLS_REL}/manifest.md", f"{SKILLS_REL}/git_commit.py", "docs/rules/620-file-layout.md",
                  PYPROJECT_REL, "CLAUDE.md", "AGENTS.md", "SETUP.md", "README.md")

RULES = ("unreached", "doc-only", "test-only", "copy-of-rules", "registry-names-missing",
         "untracked-old", "ignored-leftover", "keep-expired")      # rank order
# The rules the commit gate and the repo-wide CI test fail on; every other rule
# is the weekly sweep's matter, never a CI or commit failure.
BLOCKING_RULES = ("unreached", "doc-only", "test-only")
# The end of a keep-expired row's why when no rule flags its path any more.
NO_RULE_FIRES = "; no rule fires now"
RECOMMENDATIONS = {
    "unreached": "archive", "doc-only": "archive", "test-only": "archive",
    "untracked-old": "archive", "ignored-leftover": "archive",
    "copy-of-rules": "fix the copy", "registry-names-missing": "drop the entry",
    "keep-expired": "re-decide",
}

ARCHIVE_README = ("Archived from simplex_mind. Not a repository. Never upload. Each dated folder holds "
                  "files at their old repo path; INDEX.md lists them.\n")
INDEX_HEADER = "| date | path | files | rule | reason | from commit |\n|---|---|---|---|---|---|\n"

# `*` and `?` are kept in a word only so a glob pattern can be recognised and dropped.
_PATH_WORD = re.compile(r"[\w.\-*?]+(?:/[\w.\-*?]+)*/?")
_SHELL_VAR = re.compile(r"\$\{[^}]*\}|\$\w+")
_MD_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_TREE_LINE = re.compile(r"^((?:│   |    )*)(?:├── |└── )(\S+)")
_ID_TOKEN = re.compile(r"F\d+", re.IGNORECASE)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _strip_hash_comments(lines: list, block: bool = False) -> list:
    """The lines with their `#` comments blanked (one output line per input
    line, so line numbers hold). A `#` starts a comment at the line start or
    after whitespace, outside quotes; `block` also drops PowerShell's
    `<# ... #>` blocks."""
    out, in_block = [], False
    for line in lines:
        kept, quote, i = [], None, 0
        while i < len(line):
            ch = line[i]
            if in_block:
                if line.startswith("#>", i):
                    in_block, i = False, i + 2
                else:
                    i += 1
                continue
            if quote:
                kept.append(ch)
                if ch == quote:
                    quote = None
            elif block and line.startswith("<#", i):
                in_block, i = True, i + 2
                continue
            elif ch in "\"'":
                quote = ch
                kept.append(ch)
            elif ch == "#" and (i == 0 or line[i - 1].isspace()):
                break
            else:
                kept.append(ch)
            i += 1
        out.append("".join(kept))
    return out


def _unemphasise(word: str) -> str:
    """A path word wrapped in markdown emphasis (`**scripts/x.py**`, `*x.md*`)
    without it, so the glob test does not drop it. Only a balanced wrap of one
    or two `*` around a word holding no other `*` or `?` counts: `docs/**`,
    `**/x` and `*.md` stay glob patterns."""
    lead = len(word) - len(word.lstrip("*"))
    trail = len(word) - len(word.rstrip("*"))
    if not lead or lead != trail or lead > 2:
        return word
    inner = word[lead:-trail]
    if not inner or "*" in inner or "?" in inner or inner.startswith("/") or inner.endswith("/"):
        return word
    return inner


class _Asset(str):
    """A file reached through a folder string: data or an asset. It is
    reached, but its own text is never read for edges (a bundle's licence
    comment is not a use of the repo's LICENSE)."""


@dataclass
class Candidate:
    path: str
    rule: str
    why: str
    tracked: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today() -> str:
    """The local date: archive folders and keep dates are the user's days."""
    return date.today().isoformat()


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    """git in `root`. Every pathspec is literal: a candidate name holding `[1]`,
    `*` or `?` must never match a sibling (a staged removal of a file with no
    archive copy, or an untracked name judged tracked)."""
    return subprocess.run(["git", "--literal-pathspecs", "-C", str(root), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def _git_paths(root: Path, *args: str) -> list:
    """NUL-separated path output of a git command, as posix strings."""
    res = _git(root, *args, "-z")
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {(res.stderr or '').strip()[:200]}")
    return [p for p in res.stdout.split("\0") if p]


def _norm(path: str) -> str:
    """Repo-relative posix form: no ./ prefix, no trailing slash."""
    p = str(path).replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/")


def _under(path: str, prefix: str) -> bool:
    prefix = _norm(prefix)
    return path == prefix or path.startswith(prefix + "/")


def _pattern_re(pattern: str):
    """A runtime pattern (`*` within one segment, `**/` any depth, `[abc]` one
    of the characters, a trailing slash for a folder) as (regex, folder_only)."""
    folder_only = pattern.endswith("/")
    out, i, p = "", 0, pattern.rstrip("/")
    while i < len(p):
        if p.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif p.startswith("**", i):
            out, i = out + ".*", i + 2
        elif p[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif p[i] == "?":
            out, i = out + "[^/]", i + 1
        elif p[i] == "[" and "]" in p[i + 2:]:
            end = p.index("]", i + 2)
            body = p[i + 1:end]
            neg = body[:1] in ("!", "^")
            out += "[" + ("^/" if neg else "") + re.escape(body[1:] if neg else body) + "]"
            i = end + 1
        else:
            out, i = out + re.escape(p[i]), i + 1
    return re.compile(out + r"\Z"), folder_only


def matches_any(root: Path, path: str, patterns: list) -> bool:
    """True when `path` or one of its parent folders matches a pattern. A
    folder pattern (trailing slash) does not match an existing file."""
    parts = _norm(path).split("/")
    for pattern in patterns:
        rx, folder_only = _pattern_re(pattern)
        for k in range(1, len(parts) + 1):
            if rx.match("/".join(parts[:k])):
                if k < len(parts) or not folder_only or not (root / path).is_file():
                    return True
    return False


# ------------------------------------------------------------------ keep file + state

def load_keep(root: Path) -> dict:
    path = root / KEEP_REL
    if not path.exists():
        return {"version": 1, "folders": [], "runtime": [], "keep": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("folders", "runtime", "keep"):
        data.setdefault(key, [])
    return data


def save_keep(root: Path, data: dict) -> None:
    (root / KEEP_REL).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _empty_state() -> dict:
    return {"last_run": None, "last_run_summary": None, "last_run_error": None, "next_id": 1,
            "pending": [], "applied": [], "rejected": [], "local_keep": []}


def load_state(state_path: Path) -> dict:
    state = _empty_state()
    if Path(state_path).exists():
        state.update(json.loads(Path(state_path).read_text(encoding="utf-8")))
    return state


def save_state(state_path: Path, state: dict) -> None:
    Path(state_path).parent.mkdir(parents=True, exist_ok=True)
    Path(state_path).write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def pending_count(state_path: Path = STATE_PATH) -> int:
    """Pending candidates in the state file; 0 when there is none or it cannot
    be read. For the digest and the protocol gate: reads one JSON file."""
    try:
        return len(json.loads(Path(state_path).read_text(encoding="utf-8")).get("pending") or [])
    except Exception:
        return 0


def _state_path(root: Path) -> Path:
    return root / "database" / "file_sweep_state.json"


# ------------------------------------------------------------------ registries

def _fence_blocks(lines: list) -> list:
    """(first, last) 1-based line numbers of each fenced block's content."""
    blocks, start = [], None
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            if start is None:
                start = n + 1
            else:
                blocks.append((start, n - 1))
                start = None
    return blocks


def _registry_scan(root: Path, reg: dict):
    """(excluded line numbers, entries) of one registry; entries are
    (line, written path, resolved candidates). None when its file is missing."""
    path = root / reg["file"]
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    excluded, entries = set(), []
    base = posixpath.dirname(reg["file"])
    if reg["kind"] == "doc":
        excluded = set(range(1, len(lines) + 1))
        for n, line in enumerate(lines, 1):
            m = re.match(r"^\|[^|]*\|\s*`([^`]+)`", line)
            if m:
                written = m.group(1).strip()
                entries.append((n, written, [posixpath.normpath(posixpath.join(base, written)), _norm(written)]))
    elif reg["kind"] == "py-names":
        tree = ast.parse(text)
        for node in tree.body:
            targets = [t.id for t in getattr(node, "targets", []) if isinstance(t, ast.Name)]
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                targets = [node.target.id]
            if not set(targets) & set(reg["names"]):
                continue
            excluded.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
            if reg["check"] != "all" and not set(targets) & set(reg["check"]):
                continue
            value = getattr(node, "value", None)
            for elt in getattr(value, "elts", []) or []:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    entries.append((elt.lineno, elt.value, [_norm(elt.value)]))
    elif reg["kind"] == "md-tree":
        for first, last in _fence_blocks(lines):
            block = lines[first - 1:last]
            if not any("├── " in b or "└── " in b for b in block):
                continue
            excluded.update(range(first, last + 1))
            stack = []
            for n, line in enumerate(block, first):
                m = _TREE_LINE.match(line)
                if not m:
                    continue
                depth = len(m.group(1)) // 4
                stack = stack[:depth] + [m.group(2).rstrip("/")]
                rel = "/".join(stack)
                entries.append((n, rel, [rel]))
    elif reg["kind"] == "toml-list":
        table, in_table, in_key = None, False, False
        for n, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("[") and not in_key:
                table = stripped.strip("[]").strip()
                in_table = table == reg["table"]
                continue
            if in_table and (in_key or re.match(rf"{re.escape(reg['key'])}\s*=", stripped)):
                in_key = True
                excluded.add(n)
                for word in re.findall(r"\"([^\"]*)\"|'([^']*)'", line.split("=", 1)[-1] if "=" in line else line):
                    written = word[0] or word[1]
                    entries.append((n, written, [_norm(written)]))
                if "]" in line:
                    in_key = False
    elif reg["kind"] == "no-edges":
        excluded = set(range(1, len(lines) + 1))
    return excluded, entries


def _registry_excludes(root: Path) -> dict:
    """repo-relative file -> line numbers whose content is never an edge."""
    out = {}
    for reg in REGISTRIES:
        res = _registry_scan(root, reg)
        if res is not None:
            out[reg["file"]] = res[0]
    return out


def registry_missing(root: Path, runtime: list) -> list:
    """registry-names-missing: one candidate per missing path, naming every
    registry line that holds it."""
    found = {}
    for reg in REGISTRIES:
        res = _registry_scan(root, reg)
        if res is None:
            continue
        for line, written, options in res[1]:
            rel = options[0]
            if not rel or rel in (".", "..") or any(c in written for c in "*?["):
                continue
            if any((root / o).exists() for o in options if o and not o.startswith("..")):
                continue
            if matches_any(root, rel, runtime):
                continue
            found.setdefault(rel, []).append(f"{reg['file']}:{line}")
    return [Candidate(rel, "registry-names-missing", f"named in {', '.join(where)}; no such path", False)
            for rel, where in sorted(found.items())]


def keep_missing(root: Path, keep: dict, state: dict) -> list:
    """registry-names-missing for a keep entry whose path no longer exists: the
    committed keep file's (`kept in database/file_keep.json`) and this
    machine's local keeps (`kept in database/file_sweep_state.json`). Added
    after the keeps are applied, so the entry cannot hide itself."""
    out = {}
    for entry, committed in _keeps(root, keep, state):
        rel = _norm(entry.get("path", ""))
        if not rel or rel in out or any(c in rel for c in "*?[") or _exists(root / rel):
            continue
        where = KEEP_REL if committed else STATE_REL
        out[rel] = Candidate(rel, "registry-names-missing", f"kept in {where}; no such path", False)
    return list(out.values())


# ------------------------------------------------------------------ the graph

class Graph:
    """The tracked files and their edges, built once per scan."""

    def __init__(self, root: Path, extra: list = ()):
        self.root = root
        tracked = _git_paths(root, "ls-files")
        self.files = {p for p in tracked if (root / p).is_file()}
        self.files |= {p for p in (_norm(e) for e in extra) if p and (root / p).is_file()}
        self.dirs = set()
        for p in self.files:
            while "/" in p:
                p = p.rsplit("/", 1)[0]
                if p in self.dirs:
                    break
                self.dirs.add(p)
        self.excluded = _registry_excludes(root)
        # the last segment of every tracked path: a word ending in anything
        # else names nothing, and most words are dropped on this one lookup
        self.names = {p.rsplit("/", 1)[-1] for p in self.files | self.dirs}
        self._edges = {}
        self._assets = {}
        self._resolved = {}
        self._links = {}

    # -- resolution

    def _folder_assets(self, folder: str) -> list:
        if folder not in self._assets:
            self._assets[folder] = sorted(
                _Asset(f) for f in self.files if _under(f, folder) and not f.lower().endswith(NO_FOLDER_REACH))
        return self._assets[folder]

    def resolve_path(self, word: str, bases) -> list:
        """The tracked files a path word reaches: the file it names, or the
        data and assets of the folder it names; [] when it names neither. A
        folder counts only when the word holds a `/` (`data/` does; a `/`
        join of two or more literals arrives here joined): a bare `docs`
        names nothing."""
        if "*" in word or "?" in word:
            return []                               # a glob pattern, not a reference
        folder_ok = "/" in word.replace("\\", "/").strip().lstrip("/")
        word = _norm(word).lstrip("/")
        last = word.rsplit("/", 1)[-1]
        if last not in self.names and last not in ("", ".", ".."):
            return []
        if not word or not re.search(r"[A-Za-z0-9]", word):
            return []
        key = (word, tuple(bases), folder_ok)
        if key not in self._resolved:
            self._resolved[key] = self._resolve(word, bases, folder_ok)
        return self._resolved[key]

    def _resolve(self, word: str, bases, folder_ok: bool) -> list:
        for base in bases:
            q = posixpath.normpath(posixpath.join(base, word)) if base else posixpath.normpath(word)
            if q.startswith(".."):
                continue
            if q in self.files:
                return [q]
            if folder_ok and q in self.dirs:
                return self._folder_assets(q)
        return []

    def _code_bases(self, rel: str) -> list:
        return ["", posixpath.dirname(rel), *IMPORT_DIRS]

    def _with_inits(self, rel: str) -> list:
        """The module plus the __init__.py of each package folder above it."""
        out, d = [rel], posixpath.dirname(rel)
        while d:
            init = f"{d}/__init__.py"
            if init not in self.files:
                break
            if init != rel:
                out.append(init)
            d = posixpath.dirname(d)
        return out

    def _module(self, dotted: str, bases) -> list:
        parts = [p for p in dotted.split(".") if p]
        if not parts:
            return []
        for base in bases:
            stem = posixpath.join(base, *parts) if base else posixpath.join(*parts)
            for cand in (stem + ".py", stem + "/__init__.py"):
                if cand in self.files:
                    return self._with_inits(cand)
        return []

    def _import_edges(self, rel: str, node) -> list:
        """The modules one Import / ImportFrom node reaches."""
        own = posixpath.dirname(rel)
        bases = [own, *IMPORT_DIRS]
        if isinstance(node, ast.Import):
            out = []
            for alias in node.names:
                out += self._module(alias.name, bases)
            return out
        if node.level:                                  # from . import x / from ..pkg import x
            base = own
            for _ in range(node.level - 1):
                base = posixpath.dirname(base)
            mod_bases = [base]
        else:
            mod_bases = bases
        if node.module:
            out = self._module(node.module, mod_bases)
            pkg_dir = posixpath.dirname(out[0]) if out and out[0].endswith("__init__.py") else None
            if not out:                                 # a folder with no __init__.py (namespace package)
                parts = node.module.split(".")
                pkg_dir = next((d for d in (posixpath.join(b, *parts) if b else posixpath.join(*parts)
                                            for b in mod_bases) if d in self.dirs), None)
        else:
            init = f"{mod_bases[0]}/__init__.py"
            out = self._with_inits(init) if init in self.files else []
            pkg_dir = mod_bases[0]
        if pkg_dir is not None:                         # the names may be submodules
            for alias in node.names:
                out += self._module(alias.name, [pkg_dir])
        return out

    def _div_parts(self, node) -> list:
        """A `/` join flattened: string constants as text, `Path("x")` as its
        argument, anything else as None (a break)."""
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            return self._div_parts(node.left) + self._div_parts(node.right)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node.value]
        if (isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)
                and getattr(node.func, "id", getattr(node.func, "attr", "")) in ("Path", "PurePath", "PurePosixPath")):
            return [node.args[0].value]
        return [None]

    def _words(self, text: str) -> list:
        return [_unemphasise(w) for w in _PATH_WORD.findall(_SHELL_VAR.sub("", text.replace("\\", "/")))]

    def _py_edges(self, rel: str, text: str) -> list:
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            return self._text_edges(rel, text)
        skip = self.excluded.get(rel, set())
        bases = self._code_bases(rel)
        # docstrings (module, class, function) are comments, not edges; ast.walk
        # yields a definition before its body, so the set is filled in time
        docstrings = set()
        out = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                first = node.body[0] if node.body else None
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    docstrings.add(id(first.value))
                continue
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                out += self._import_edges(rel, node)
                continue
            if getattr(node, "lineno", None) in skip:
                continue
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                for word in self._words(node.value):
                    out += self.resolve_path(word, bases)
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
                run = []
                for part in self._div_parts(node) + [None]:
                    if part is None:
                        if len(run) > 1:
                            out += self.resolve_path("/".join(run), bases)
                        run = []
                    else:
                        run.append(part)
        return out

    def _text_edges(self, rel: str, text: str) -> list:
        skip = self.excluded.get(rel, set())
        bases = self._code_bases(rel)
        lines = text.splitlines()
        if not rel.lower().endswith(NO_HASH_COMMENTS):
            lines = _strip_hash_comments(lines, block=rel.lower().endswith(".ps1"))
        out = []
        for n, line in enumerate(lines, 1):
            if n in skip:
                continue
            for word in self._words(line):
                out += self.resolve_path(word, bases)
        return out

    def _settings_edges(self, rel: str, text: str) -> list:
        """The script paths in .claude/settings.json or .agents/hooks.json commands."""
        try:
            data = json.loads(text)
            hooks = (data.get("hooks") if rel == SETTINGS_REL else data) or {}
        except (ValueError, AttributeError):
            return []
        bases = [posixpath.dirname(rel), ""] if rel == AGY_HOOKS_REL else [""]
        out = []

        def walk(value):
            if isinstance(value, dict):
                for k, v in value.items():
                    if k == "command" and isinstance(v, str):
                        for word in self._words(v):
                            out.extend(self.resolve_path(word, bases))
                    else:
                        walk(v)
            elif isinstance(value, list):
                for v in value:
                    walk(v)
        walk(hooks)
        return out

    def _pyproject_edges(self, rel: str, text: str) -> list:
        """Path words outside the registry lines, plus the [project.scripts]
        entry points resolved under src/."""
        out = self._text_edges(rel, text)
        table = None
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("["):
                table = stripped.strip("[]").strip()
                continue
            if table == "project.scripts":
                m = re.search(r"=\s*[\"']([\w.]+)(?::\w+)?[\"']", stripped)
                if m:
                    out += self._module(m.group(1), ["src", ""])
        return out

    def _cli_commands(self) -> list:
        """The modules cli.py COMMANDS dispatches to, under src/utils/agent_skills."""
        path = self.root / CLI_REL
        if not path.is_file():
            return []
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            return []
        out = []
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "COMMANDS" for t in node.targets) \
                    and isinstance(node.value, ast.Dict):
                for value in node.value.values:
                    first = getattr(value, "elts", [None])[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        out += self._module(first.value, [SKILLS_REL])
        return out

    def _doc_edges(self, rel: str, text: str) -> list:
        """Markdown links and backticked paths (with a / or ending .md/.html),
        inline or in fenced blocks; registry lines excluded. The link and
        image targets (`](path)`) are also kept in self._links[rel]: a non-doc
        file a reached doc links to is reached, one it only backticks is not."""
        skip = self.excluded.get(rel, set())
        links = self._links.setdefault(rel, set())
        lines = text.splitlines()
        fenced = set()
        for first, last in _fence_blocks(lines):
            fenced.update(range(first, last + 1))
        own = posixpath.dirname(rel)
        out = []
        for n, line in enumerate(lines, 1):
            if n in skip:
                continue
            for target in _MD_LINK.findall(line):
                target = target.split("#", 1)[0]
                if not target or "://" in target or target.startswith("mailto:"):
                    continue
                hits = self.resolve_path(target, [own, ""])
                links.update(str(h) for h in hits)
                out += hits
            spans = [line] if n in fenced else _INLINE_CODE.findall(line)
            for span in spans:
                for word in self._words(span):
                    w = word.rstrip("/")
                    if "/" in w or w.lower().endswith((".md", ".html")):
                        out += self.resolve_path(w, ["", own])
        return out

    def edges(self, rel: str) -> list:
        """(target, expand, linked) triples: expand is False for a target
        reached only through a folder string; linked is True for a doc's
        markdown link or image target."""
        if rel not in self._edges:
            try:
                text = (self.root / rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            if rel.lower().endswith(".md"):
                found = self._doc_edges(rel, text)
            elif rel in (SETTINGS_REL, AGY_HOOKS_REL):
                found = self._settings_edges(rel, text)
            elif rel == PYPROJECT_REL:
                found = self._pyproject_edges(rel, text)
            elif rel.endswith(".py"):
                found = self._py_edges(rel, text)
                if rel == CLI_REL:
                    found += self._cli_commands()
            else:
                found = self._text_edges(rel, text)
            direct = {f for f in found if not isinstance(f, _Asset)}
            links = self._links.get(rel, set())
            self._edges[rel] = [(str(f), str(f) in direct, str(f) in links)
                                for f in dict.fromkeys(found) if f != rel]
        return self._edges[rel]

    # -- roots and reach

    def code_roots(self) -> list:
        roots = [SETTINGS_REL, AGY_HOOKS_REL, PYPROJECT_REL, BOOTSTRAP_REL]
        roots += [f for f in self.files if posixpath.dirname(f) == WORKFLOWS_REL]
        return [r for r in roots if r in self.files]

    def doc_roots(self) -> list:
        roots = [r for r in DOC_ROOTS if r in self.files]
        roots += [f for f in self.files if posixpath.dirname(f) == ".claude/agents" and f.endswith(".md")]
        roots += [f for f in self.files if _under(f, ".claude/skills")]
        return roots

    def reach(self, roots: list, stop: set = frozenset()) -> tuple:
        """(reached, parent, doc_named): the closure of `roots`. A doc's
        backticked mention of a non-doc file is not followed; it lands in
        doc_named. A doc's link to one reaches it (and a linked script is
        read for edges; linked data and assets are not). Files in
        `stop` are not expanded, nor is a file reached only through a folder
        string."""
        reached, parent, doc_named, queued = set(), {}, {}, set()
        queue = []
        for r in sorted(set(roots)):
            reached.add(r)
            parent[r] = None
            queued.add(r)
            queue.append(r)
        while queue:
            node = queue.pop()
            if node in stop:
                continue
            is_doc = node.lower().endswith(".md")
            for target, expand, linked in self.edges(node):
                if is_doc and not target.lower().endswith(".md"):
                    if not linked:
                        doc_named.setdefault(target, node)
                        continue
                    expand = expand and target.lower().endswith(NO_FOLDER_REACH)
                if target not in reached:
                    reached.add(target)
                    parent[target] = node
                if expand and target not in queued:
                    queued.add(target)
                    queue.append(target)
        return reached, parent, doc_named


Graph = __import__("hermes_bridge.sweep_roots", globals(), None, ["*"], 1 if __package__ else 0).hermes_graph(Graph)  # hermes-seam (SIMP-D1-246): the Hermes roots (SIMP-D1-271)


def _classify(graph: Graph, keep: dict, only: set = None) -> list:
    """unreached / doc-only / test-only for every tracked file (or for the
    files in `only`), before keeps."""
    files = graph.files
    kept_folders = [f["path"] for f in keep.get("folders", [])]
    roots = graph.code_roots() + graph.doc_roots()
    in_folder = {f for f in files if any(_under(f, k) for k in kept_folders)}
    # a kept folder is reached whole but never read for edges: a root naming
    # tests/test_x.py must not make what that test imports "used"
    main, parent, doc_named = graph.reach(roots, stop=in_folder)
    used = main | in_folder
    unused = (files if only is None else files & set(only)) - used
    if not unused:
        return []          # the commit gate's usual answer, without the test reach

    # docs named in a doc registry (manifest.md, the 620 tree) count as doc mentions
    for reg in REGISTRIES:
        if reg["kind"] not in ("doc", "md-tree"):
            continue
        res = _registry_scan(graph.root, reg)
        for line, _written, options in (res[1] if res else []):
            for o in options:
                if o in files and not o.lower().endswith(".md"):
                    doc_named.setdefault(o, f"{reg['file']}:{line}")
                    break

    doc_roots = [f for f in doc_named if f not in used]
    # used files need no second expansion; the test files are the test reach's own roots
    doc_reach, doc_parent, _ = graph.reach(doc_roots, stop=used)
    test_roots = [f for f in files if _under(f, TESTS_DIR)]
    test_reach, test_parent, _ = graph.reach(test_roots, stop=used - set(test_roots))

    out = []
    for f in sorted(unused):
        if f.lower().endswith(".md"):
            out.append(Candidate(f, "unreached", "no root, link or backticked path from a reached doc reaches it", True))
        elif f in test_reach:
            via = test_parent.get(f)
            out.append(Candidate(f, "test-only", f"reached only from {TESTS_DIR}/ (via {via})", True))
        elif f in doc_reach:
            via = doc_named.get(f) or doc_parent.get(f)
            out.append(Candidate(f, "doc-only", f"named only in docs (via {via})", True))
        else:
            out.append(Candidate(f, "unreached", "no root, import or path string reaches it", True))
    return out


# ------------------------------------------------------------------ other rules

def _md_lines(text: str) -> list:
    """(normalised line, line number) of the lines that count toward a copy run."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        s = line.replace("|", " ").strip()
        s = re.sub(r"^(?:[-*+]|\d+[.)]|>)\s+", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        if len(s) >= COPY_MIN_CHARS:
            out.append((s, n))
    return out


def copy_of_rules(root: Path, files: set) -> list:
    home = sorted(f for f in files if f in RULE_HOME or (posixpath.dirname(f) == RULE_HOME_DIR and f.endswith(".md")))
    home_lines = {}
    for h in home:
        home_lines[h] = _md_lines((root / h).read_text(encoding="utf-8", errors="replace"))
    index = {}
    for h, lines in home_lines.items():
        for j, (s, _n) in enumerate(lines):
            index.setdefault(s, []).append((h, j))
    out = []
    for f in sorted(files):
        if not f.lower().endswith(".md") or f in home or any(_under(f, d) for d in COPY_EXEMPT_DIRS):
            continue
        lines = _md_lines((root / f).read_text(encoding="utf-8", errors="replace"))
        hit = None
        for i, (s, n) in enumerate(lines):
            for h, j in index.get(s, []):
                run = 0
                while (i + run < len(lines) and j + run < len(home_lines[h])
                       and lines[i + run][0] == home_lines[h][j + run][0]):
                    run += 1
                if run >= COPY_MIN_RUN:
                    hit = (h, home_lines[h][j][1], n, run)
                    break
            if hit:
                break
        if hit:
            h, hn, n, run = hit
            out.append(Candidate(f, "copy-of-rules",
                                 f"{run} consecutive lines copy {h} from its line {hn} (here line {n})", True))
    return out


def _newest_mtime(path: Path) -> float:
    newest = path.stat().st_mtime
    if path.is_dir():
        for dirpath, _dirs, names in os.walk(path):
            for name in names:
                try:
                    newest = max(newest, (Path(dirpath) / name).stat().st_mtime)
                except OSError:
                    pass
    return newest


def _top_most(paths: list) -> list:
    """Drop every path that lies under another one in the list."""
    out = []
    for p in sorted(_norm(x) for x in paths):
        if not any(_under(p, q) for q in out):
            out.append(p)
    return out


def untracked_old(root: Path, runtime: list, now: float = None) -> list:
    now = time.time() if now is None else now
    out = []
    for p in _top_most(_git_paths(root, "ls-files", "--others", "--exclude-standard", "--directory")):
        if matches_any(root, p, runtime):
            continue
        full = root / p
        try:
            newest = _newest_mtime(full)
        except OSError:
            continue
        days = int((now - newest) // 86400)
        if now - newest > UNTRACKED_DAYS * 86400:
            kind = "folder" if full.is_dir() else "file"
            when = datetime.fromtimestamp(newest).strftime("%Y-%m-%d")
            out.append(Candidate(p, "untracked-old", f"untracked {kind}, newest change {when} ({days} days ago)", False))
    return out


def ignored_leftover(root: Path, runtime: list) -> list:
    out = []
    paths = _git_paths(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory")
    for p in _top_most(paths):
        if matches_any(root, p, runtime):
            continue
        kind = "folder" if (root / p).is_dir() else "file"
        out.append(Candidate(p, "ignored-leftover", f"git-ignored {kind} that no runtime rule covers", False))
    return out


def _keeps(root: Path, keep: dict, state: dict) -> list:
    """(entry, tracked) for every keep entry, committed and local."""
    return [(e, True) for e in keep.get("keep", [])] + [(e, False) for e in state.get("local_keep", [])]


def _apply_keeps(cands: list, keeps: list, today: str) -> list:
    """Kept paths are hidden until review_by passes; then one keep-expired
    candidate replaces their other rules. A machine-local keep (tracked False:
    the state file's local_keep) covers untracked candidates only: a tracked
    file is judged by the committed keep file alone, the same on every machine
    (the commit gate and the repo-wide test rest on this)."""
    def covers(c, path, committed):
        return _under(c.path, path) and (committed or not c.tracked)

    out, expired = [], {}
    for entry, tracked in keeps:
        path = _norm(entry.get("path", ""))
        if not path:
            continue
        if str(entry.get("review_by") or "") >= today:
            cands = [c for c in cands if not covers(c, path, tracked)]
        else:
            expired[path] = (entry, tracked)
    for path, (entry, tracked) in expired.items():
        fired = sorted({c.rule for c in cands if covers(c, path, tracked)})
        cands = [c for c in cands if not covers(c, path, tracked)]
        now = f"; fires now: {', '.join(fired)}" if fired else NO_RULE_FIRES
        out.append(Candidate(path, "keep-expired",
                             f"kept until {entry.get('review_by')}: {entry.get('reason', '')}{now}", tracked))
    return cands + out


def _sort(cands: list) -> list:
    rank = {r: i for i, r in enumerate(RULES)}
    return sorted(cands, key=lambda c: (rank.get(c.rule, len(RULES)), c.path))


# ------------------------------------------------------------------ scanner API

def scan(repo_root: Path) -> list:
    """Every candidate under every rule, keeps applied. Writes nothing."""
    root = Path(repo_root)
    keep = load_keep(root)
    runtime = keep.get("runtime", [])
    state = load_state(_state_path(root))
    graph = Graph(root)
    cands = _classify(graph, keep)
    cands += copy_of_rules(root, graph.files)
    cands += registry_missing(root, runtime)
    cands += untracked_old(root, runtime)
    cands += ignored_leftover(root, runtime)
    missing = keep_missing(root, keep, state)
    gone = {c.path for c in missing}
    # an expired keep on a path that is gone is reported once, as its missing entry
    cands = [c for c in _apply_keeps(cands, _keeps(root, keep, state), _today())
             if not (c.rule == "keep-expired" and c.path in gone)]
    known = {(c.path, c.rule) for c in cands}
    return _sort(cands + [c for c in missing if (c.path, c.rule) not in known])


def unreached_among(repo_root: Path, paths: list) -> list:
    """unreached / doc-only / test-only candidates among `paths` only (the
    commit gate's question for the paths a commit stages). Paths that exist
    but are not tracked yet join the graph; a folder stands for its files."""
    root = Path(repo_root)
    wanted = set()
    for p in paths:
        rel = _norm(p)
        full = root / rel
        if full.is_dir():
            wanted |= {_norm(Path(dp, n).relative_to(root).as_posix())
                       for dp, _d, names in os.walk(full) for n in names}
        elif full.is_file():
            wanted.add(rel)
    if not wanted:
        return []
    keep = load_keep(root)
    state = load_state(_state_path(root))
    graph = Graph(root, extra=sorted(wanted))
    cands = _apply_keeps(_classify(graph, keep, only=wanted), _keeps(root, keep, state), _today())
    # an expired keep is reported only for a path asked about (or a folder keep holding one)
    return _sort([c for c in cands if c.rule != "keep-expired" or any(_under(w, c.path) for w in wanted)])


# ------------------------------------------------------------------ sweep queue

def run(repo_root: Path = None) -> dict:
    """The cron entry: scan, drop pending entries that no longer apply, queue
    new candidates up to MAX_PENDING, record the run. Never raises: a failure
    lands in last_run_error and the returned dict."""
    root = Path(repo_root or REPO_ROOT)
    state_path = _state_path(root)
    try:
        state = load_state(state_path)
        cands = scan(root)
        current = {(c.path, c.rule): c for c in cands}
        before = len(state["pending"])
        # a row still found, and (but for a missing registry entry) on a path that still exists;
        # a candidate on a missing path is not queued either, or it would come back every week
        current = {k: c for k, c in current.items()
                   if c.rule == "registry-names-missing" or _exists(root / c.path)}
        state["pending"] = [p for p in state["pending"] if (p["path"], p["rule"]) in current]
        dropped = before - len(state["pending"])
        known = {(p["path"], p["rule"]) for p in state["pending"]}
        known |= {(r["path"], r["rule"]) for r in state["rejected"]}
        queued = []
        for c in cands:
            if len(state["pending"]) + len(queued) >= MAX_PENDING:
                break
            if (c.path, c.rule) in known or (c.path, c.rule) not in current:
                continue
            queued.append(dict(id=_next_id(state), **c.to_dict(), queued_at=_now()))
        state["pending"].extend(queued)
        summary = (f"scanned: {len(cands)} candidate(s), {len(queued)} queued, {dropped} dropped, "
                   f"{len(state['pending'])} pending")
        state["last_run"] = _now()
        state["last_run_summary"] = summary
        state["last_run_error"] = None
        save_state(state_path, state)
        return {"ok": True, "summary": summary, "queued": queued, "dropped": dropped,
                "pending": len(state["pending"]), "error": None}
    except Exception as e:
        error = {"at": _now(), "error": f"{type(e).__name__}: {e}"[:300]}
        try:
            state = load_state(state_path)
            state["last_run_error"] = error
            save_state(state_path, state)
        except Exception:
            pass                  # an unreadable state file is left as it is
        return {"ok": False, "summary": None, "queued": [], "dropped": 0, "pending": None, "error": error}


def _exists(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def _next_id(state: dict) -> str:
    """F1, F2, ...: a counter, never reused, never below an id already used."""
    used = [int(c["id"][1:]) for key in ("pending", "applied")
            for c in state.get(key, []) if re.fullmatch(r"F\d+", str(c.get("id", "")))]
    n = max([int(state.get("next_id") or 1)] + [u + 1 for u in used])
    state["next_id"] = n + 1
    return f"F{n}"


def _table(rows: list, headers: list) -> str:
    """Pipe table, columns padded to their widest cell."""
    cells = [[str(v) for v in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in cells)) for i, h in enumerate(headers)]

    def line(r):
        return "| " + " | ".join(v.ljust(w) for v, w in zip(r, widths)) + " |"
    return "\n".join([line(headers), "|" + "|".join("-" * (w + 2) for w in widths) + "|"]
                     + [line(r) for r in cells])


def review(as_json: bool = False, repo_root: Path = None) -> int:
    root = Path(repo_root or REPO_ROOT)
    state = load_state(_state_path(root))
    rank = {r: i for i, r in enumerate(RULES)}
    pending = sorted(state.get("pending", []), key=lambda c: (rank.get(c["rule"], len(RULES)), c["path"]))
    if as_json:
        items = [dict(c, recommendation=RECOMMENDATIONS.get(c["rule"], "archive")) for c in pending]
        print(json.dumps({"sweep_date": state.get("last_run"), "pending": items}, indent=2, ensure_ascii=False))
        return 0
    if not pending:
        print("No pending file candidates.")
        return 0
    print(f"{len(pending)} pending file candidate(s):")
    print(_table([(c["id"], c["path"], c["rule"], c["why"], RECOMMENDATIONS.get(c["rule"], "archive"))
                  for c in pending], ["id", "path", "rule", "why", "recommendation"]))
    print("\nResolve with: simplex files resolve <id|all> [...] --archive | "
          "--keep \"<reason>\" --until YYYY-MM-DD | --reject\n"
          "  --archive: all = every row recommended archive; a keep-expired row only by its id; "
          "never copy-of-rules (fix the copy, it drops off at the next sweep, or --reject)\n"
          "  --reject: a keep-expired row only when no rule fires now (its keep entry is dropped)")
    return 0


def _parse_ids(specs: list, all_ids: list):
    """(ids, errors); `all` stands for `all_ids`."""
    wanted, errors = [], []
    for spec in specs or []:
        s = str(spec).strip().lstrip("#")
        if s.lower() == "all":
            found = list(all_ids)
        elif _ID_TOKEN.fullmatch(s):
            found = [s.upper()]
        else:
            errors.append(f"ERROR: not an id: {s}")
            continue
        wanted += [i for i in found if i not in wanted]
    return wanted, errors


def _is_tracked(root: Path, rel: str) -> bool:
    res = _git(root, "ls-files", "--", rel)
    return res.returncode == 0 and bool(res.stdout.strip())


def _all_ids(action: str, pending: list) -> list:
    """What `all` selects: for --archive the rows recommended archive, for
    --reject every row but keep-expired (refused there), for --keep every row."""
    if action == "archive":
        return [c["id"] for c in pending if RECOMMENDATIONS.get(c["rule"], "archive") == "archive"]
    if action == "reject":
        return [c["id"] for c in pending if c["rule"] != "keep-expired"]
    return [c["id"] for c in pending]


def resolve(ids: list, action: str, reason: str = None, until: str = None, repo_root: Path = None) -> int:
    """Settle pending candidates. Every id and argument is checked first;
    any problem prints all of them and applies nothing. The state is saved
    after each settled id, so a later failure cannot lose an earlier record.
    Archiving a path settles every pending row for that path or under it,
    keep-expired included, and drops the keep entries (committed and local)
    for it and every path under it: archiving a folder is the user's decision
    for everything inside it. Rejecting a keep-expired row drops its keep entry
    when no rule flags the path now (a fresh scan says so) and is refused while
    one does. A row `all` does not select is named on one `left pending:` line
    per rule."""
    root = Path(repo_root or REPO_ROOT)
    state_path = _state_path(root)
    state = load_state(state_path)
    pending = {c["id"]: c for c in state.get("pending", [])}
    chosen, errors = _parse_ids(ids, _all_ids(action, state.get("pending", [])))
    if not chosen and not errors:
        errors.append("ERROR: no id given" if not any(str(i).lower() == "all" for i in ids or [])
                      else f"ERROR: `all` selects no pending row for --{action}")
    errors += [f"ERROR: not in pending queue: {i}" for i in chosen if i not in pending]
    if action not in ("archive", "keep", "reject"):
        errors.append(f"ERROR: unknown action: {action}")
    if action == "keep":
        if not (reason or "").strip():
            errors.append("ERROR: --keep needs a reason")
        if not until or not _DATE.fullmatch(until):
            errors.append("ERROR: --keep needs --until YYYY-MM-DD")
        elif until <= _today():
            errors.append(f"ERROR: --until {until} is not after today ({_today()})")
    drop_keep = set()           # keep-expired ids whose keep entry a reject drops
    if action == "reject":
        expired = [i for i in chosen if i in pending and pending[i]["rule"] == "keep-expired"]
        # judged on a fresh scan, not on the queued why: the file may be unused again
        now = {c.path: c.why for c in scan(root) if c.rule == "keep-expired"} if expired else {}
        for i in expired:
            why = now.get(pending[i]["path"])
            if why is None:
                errors.append(f"ERROR: {i} is no longer keep-expired: run simplex files sweep")
            elif why.endswith(NO_RULE_FIRES):
                drop_keep.add(i)
            else:
                errors.append(f"ERROR: {i} is keep-expired and a rule still fires ({why.rsplit('; ', 1)[-1]}): "
                              f"--keep with a new --until, or --archive")
    if action == "archive":
        for i in [i for i in chosen if i in pending]:
            c = pending[i]
            if c["rule"] == "registry-names-missing":
                errors.append(f"ERROR: {i} names no file to archive ({c['path']}); drop the registry entry instead")
            elif c["rule"] == "copy-of-rules":
                errors.append(f"ERROR: {i} is copy-of-rules and is never archived here: "
                              f"fix the copy, it drops off at the next sweep, or --reject")
            elif not (root / c["path"]).exists():
                errors.append(f"ERROR: {i} {c['path']} no longer exists")
        if not errors:
            err = check_archive_dir(root, archive_dir(root))
            if err:
                errors.append(f"ERROR: {err}")
    if errors:
        for line in errors:
            print(line)
        print("Nothing applied — fix the arguments and rerun.")
        return 1

    rc = 0
    for cid in chosen:
        if cid not in {c["id"] for c in state["pending"]}:
            continue                                # settled by an earlier archive of its path
        c = pending[cid]
        settled = [c]
        if action == "archive":
            why = f"{c['rule']}: {c['why']} (file sweep, approved {_today()})"
            res = archive_paths(root, [c["path"]], why, rule=c["rule"])[0]
            if not res["ok"]:
                print(f"SKIP {cid} {c['path']}: {res['error']}")
                rc = 1
                continue
            _drop_keep(root, state, c["path"], under=True)
            settled = [p for p in state["pending"] if _under(p["path"], c["path"])]
            for p in settled:
                state["applied"].append(dict(p, action="archive", resolved_at=_now(),
                                             archived_to=res["archived_to"]))
                print(f"ARCHIVE {p['id']} {p['path']} ({p['rule']})")
        elif action == "keep":
            entry = {"path": c["path"], "reason": reason.strip(), "review_by": until}
            _drop_keep(root, state, c["path"])
            if _is_tracked(root, c["path"]):
                data = load_keep(root)
                data["keep"].append(entry)
                save_keep(root, data)
                where = KEEP_REL
            else:
                state["local_keep"].append(entry)       # an untracked name never reaches git
                where = "the local state file"
            state["applied"].append(dict(c, action="keep", resolved_at=_now(), review_by=until))
            print(f"KEEP {cid} {c['path']} until {until} ({where})")
        elif cid in drop_keep:                      # nothing flags it now: the keep is not needed
            _drop_keep(root, state, c["path"])
            state["applied"].append(dict(c, action="reject", resolved_at=_now(), keep_dropped=True))
            print(f"REJECT {cid} {c['path']} keep-expired: no rule fires now, keep entry dropped")
        else:
            state["rejected"].append({"path": c["path"], "rule": c["rule"], "rejected_at": _now()})
            print(f"REJECT {cid} {c['path']} {c['rule']}")
        gone = {p["id"] for p in settled}
        state["pending"] = [p for p in state["pending"] if p["id"] not in gone]
        if isinstance(state.get("last_run_summary"), str) and state["last_run_summary"]:
            state["last_run_summary"] = re.sub(
                r",\s*\d+\s+pending\s*$",
                f", {len(state['pending'])} pending",
                state["last_run_summary"],
            )
        save_state(state_path, state)
    # say what stays: the rows `all` did not select
    left = set()
    if any(str(i).strip().lower() == "all" for i in ids or []):
        left = {i for i in pending if i not in chosen}
    by_rule = {}
    for p in state["pending"]:
        if p["id"] in left:
            by_rule.setdefault(p["rule"], []).append(p["id"])
    rank = {r: i for i, r in enumerate(RULES)}
    for rule in sorted(by_rule, key=lambda r: rank.get(r, len(RULES))):
        print(f"left pending: {' '.join(by_rule[rule])} ({rule}; settle by id)")
    return rc


def _drop_keep(root: Path, state: dict, path: str, under: bool = False) -> None:
    """Remove keep entries naming exactly `path` (replaced), or with `under`
    also every path inside it (archived: the folder went whole)."""
    path = _norm(path)

    def gone(entry):
        p = _norm(entry.get("path", ""))
        return _under(p, path) if under else p == path
    state["local_keep"] = [e for e in state.get("local_keep", []) if not gone(e)]
    if (root / KEEP_REL).exists():
        data = load_keep(root)
        kept = [e for e in data["keep"] if not gone(e)]
        if len(kept) != len(data["keep"]):
            data["keep"] = kept
            save_keep(root, data)


# ------------------------------------------------------------------ archive mover

def archive_dir(repo_root: Path) -> Path:
    """`archive_dir` from database/config.json (relative to the repo), else
    <repo parent>/simplex_archive."""
    root = Path(repo_root)
    try:
        data = json.loads((root / CONFIG_REL).read_text(encoding="utf-8"))
        value = data.get("archive_dir") if isinstance(data, dict) else None
    except Exception:
        value = None
    if isinstance(value, str) and value.strip():
        p = Path(value.strip()).expanduser()
        return p if p.is_absolute() else root / p
    return root.resolve().parent / "simplex_archive"


def check_archive_dir(repo_root: Path, folder: Path):
    """An error message when `folder` may not hold the archive, else None:
    inside the repo, or it or its nearest existing parent in a git work tree."""
    root = Path(repo_root).resolve()
    target = Path(folder).resolve()
    if target == root or root in target.parents:
        return f"archive folder {target} is inside the repo {root}; set archive_dir in {CONFIG_REL}"
    probe = target
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    res = subprocess.run(["git", "-C", str(probe), "rev-parse", "--is-inside-work-tree", "--is-inside-git-dir"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode == 0 and "true" in res.stdout.split():
        return f"archive folder {target} is inside a git repository ({probe}); the archive is never a repository"
    return None


def _ensure_archive(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    readme = folder / "README.md"
    if not readme.exists():
        readme.write_text(ARCHIVE_README, encoding="utf-8")


def _free_name(target: Path) -> Path:
    """target, or target with .1, .2, ... before its extension when taken."""
    if not target.exists():
        return target
    stem, suffix = (target.stem, target.suffix) if target.suffix and not target.is_dir() else (target.name, "")
    n = 1
    while True:
        cand = target.with_name(f"{stem}.{n}{suffix}")
        if not cand.exists():
            return cand
        n += 1


def _rmtree(path: Path) -> None:
    """shutil.rmtree that clears the read-only bit and retries once: on
    Windows a read-only file (a nested clone's .git objects) cannot be removed."""
    def retry(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)
    else:
        shutil.rmtree(path, onerror=retry)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _index_line(folder: Path, day: str, path_cell: str, files: int, rule: str, reason: str, commit: str) -> None:
    index = folder / "INDEX.md"
    if not index.exists():
        index.write_text(INDEX_HEADER, encoding="utf-8")
    with index.open("a", encoding="utf-8") as f:
        f.write(f"| {day} | {_cell(path_cell)} | {files} | {_cell(rule)} | {_cell(reason)} | {_cell(commit)} |\n")


def _head(root: Path) -> str:
    res = _git(root, "rev-parse", "--short", "HEAD")
    return res.stdout.strip() if res.returncode == 0 else ""


def still_named_in(repo_root: Path, rel: str) -> list:
    """file:line of every line in NAMED_IN_FILES that names `rel` or its base name."""
    root = Path(repo_root)
    present = [f for f in NAMED_IN_FILES if (root / f).is_file()]
    if not present:
        return []
    base = posixpath.basename(rel)
    res = _git(root, "grep", "-n", "-F", "-e", rel, "-e", base, "--", *present)
    out = []
    for line in res.stdout.splitlines():
        parts = line.split(":", 2)
        if len(parts) >= 2:
            out.append(f"{parts[0]}:{parts[1]}")
    return out


def _validate_paths(root: Path, paths: list):
    """(repo-relative paths, errors)."""
    rels, errors = [], []
    for p in paths:
        full = Path(p) if Path(p).is_absolute() else root / p
        try:
            rel = full.resolve().relative_to(root).as_posix()
        except ValueError:
            errors.append(f"{p}: outside the repo")
            continue
        if rel in ("", ".") or rel == ".git" or rel.startswith(".git/"):
            errors.append(f"{p}: the repo itself or its .git folder")
        elif not (root / rel).exists():
            errors.append(f"{p}: no such file or folder")
        elif any(_under(rel, r) or _under(r, rel) for r in rels):
            errors.append(f"{p}: overlaps another path in the same call")
        else:
            rels.append(rel)
    return rels, errors


def archive_paths(repo_root: Path, paths: list, reason: str, rule: str = "manual") -> list:
    """Move files or folders to <archive>/<date>/<repo path>: copy, verify every
    file by sha256, and only then remove the originals (tracked through
    `git rm`, staged; untracked and ignored from disk). Any refusal or a
    failed check removes nothing. Each verified copy gets its INDEX.md line
    before any removal; a removal that fails adds a second line saying the
    original is still in the repo. One result dict per path, also printed."""
    root = Path(repo_root).resolve()
    rels, errors = _validate_paths(root, paths)
    folder = archive_dir(root)
    err = check_archive_dir(root, folder)
    if err:
        errors.append(err)
    if errors or not rels:
        message = "; ".join(errors) or "no path given"
        print(f"ERROR nothing archived: {message}")
        return [{"path": _norm(p), "ok": False, "error": message, "archived_to": None,
                 "files": 0, "tracked": None, "still_named_in": []} for p in paths]

    day = _today()
    _ensure_archive(folder)
    dated = folder / day
    results, copy_errors = [], []
    for rel in rels:
        src = root / rel
        target = _free_name(dated / rel)
        result = {"path": rel, "ok": False, "error": None, "archived_to": str(target), "files": 0,
                  "tracked": _is_tracked(root, rel), "still_named_in": []}
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, target, copy_function=shutil.copy2)
                pairs = [(Path(dp) / n, target / Path(dp, n).relative_to(src))
                         for dp, _d, names in os.walk(src) for n in names]
            else:
                shutil.copy2(src, target)
                pairs = [(src, target)]
            bad = [s for s, d in pairs if not d.is_file() or _sha256(s) != _sha256(d)]
            if bad:
                raise RuntimeError(f"sha256 mismatch for {len(bad)} file(s), first {bad[0].relative_to(root).as_posix()}")
            result["files"] = len(pairs)
        except Exception as e:
            result["error"] = f"copy failed ({e}); copy left at {target}"
            copy_errors.append(f"{rel}: {result['error']}")
        results.append(result)
    if copy_errors:
        for r in results:
            r["error"] = r["error"] or "not removed: another path in the same call failed its check"
        print("ERROR nothing removed: " + "; ".join(copy_errors))
        return results

    # Every verified copy is indexed before any original is removed, so a
    # copy never sits in the archive unlisted; a failed removal adds a line.
    commit = _head(root)
    cells = {}
    for r in results:
        stored = Path(r["archived_to"]).relative_to(dated).as_posix()
        cells[r["path"]] = r["path"] if stored == r["path"] else f"{r['path']} (stored as {stored})"
        _index_line(folder, day, cells[r["path"]], r["files"], rule, reason, commit)
    failed = None
    for r in results:
        rel, src = r["path"], root / r["path"]
        if failed:
            r["error"] = f"not removed: an earlier path in the same call failed; the copy is at {r['archived_to']}"
        elif r["tracked"] and (res := _git(root, "rm", "-r", "-q", "--", rel)).returncode != 0:
            r["error"] = (f"git rm failed: {(res.stderr or res.stdout).strip()[:200]}; "
                          f"the copy is at {r['archived_to']}")
        else:
            try:
                if src.is_dir():
                    _rmtree(src)            # what git rm left: untracked or ignored files
                elif src.exists():
                    src.unlink()
            except OSError as e:
                r["error"] = f"removal failed: {e}; the copy is at {r['archived_to']}"
        if r["error"]:
            failed = failed or rel
            _index_line(folder, day, cells[rel], r["files"], rule,
                        f"original still in the repo: {r['error']}", commit)
            print(f"ERROR {rel}: {r['error']}")
            continue
        r["ok"] = True
        r["still_named_in"] = still_named_in(root, rel)
        how = "removal staged" if r["tracked"] else "removed"
        print(f"ARCHIVED {rel} -> {r['archived_to']} ({r['files']} file(s), {how})")
        for where in r["still_named_in"]:
            print(f"  still named in {where}")
    return results


def archive_text(name: str, text: str, reason: str, repo_root: Path = None) -> dict:
    """Write `text` as a new file <archive>/<date>/<name> with an INDEX line;
    the repo is not touched."""
    root = Path(repo_root or REPO_ROOT).resolve()
    rel = _norm(name)
    if not rel or Path(rel).is_absolute() or ".." in rel.split("/"):
        return {"ok": False, "error": f"not a relative name: {name}", "archived_to": None}
    folder = archive_dir(root)
    err = check_archive_dir(root, folder)
    if err:
        return {"ok": False, "error": err, "archived_to": None}
    day = _today()
    _ensure_archive(folder)
    target = _free_name(folder / day / rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    stored = target.relative_to(folder / day).as_posix()
    _index_line(folder, day, rel if stored == rel else f"{rel} (stored as {stored})", 1, "text", reason, _head(root))
    return {"ok": True, "error": None, "archived_to": str(target)}


# ------------------------------------------------------------------ CLI

def _print_scan(cands: list, as_json: bool) -> None:
    if as_json:
        print(json.dumps({"count": len(cands), "candidates": [c.to_dict() for c in cands]},
                         indent=2, ensure_ascii=False))
        return
    if not cands:
        print("No candidates: every file is reached or kept.")
        return
    width = max(len(c.rule) for c in cands)
    for c in cands:
        print(f"{c.rule.ljust(width)}  {c.path}  — {c.why}")
    print(f"\n{len(cands)} candidate(s).")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Unused-file scanner, sweep queue and archive mover (SIMP-D2-233)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan", help="Print every candidate; writes nothing")
    p.add_argument("--json", action="store_true", help="The same as data")
    sub.add_parser("sweep", help="Queue candidates into the state file (cron entry)")
    p = sub.add_parser("review", help="The pending queue with a recommendation per row")
    p.add_argument("--json", action="store_true", help="The same as data")
    p = sub.add_parser("resolve", help="Settle pending candidates")
    p.add_argument("ids", nargs="+", metavar="ID|all")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--archive", action="store_true", help="Move to the archive folder")
    g.add_argument("--keep", metavar="REASON", help="Keep until --until, for this reason")
    g.add_argument("--reject", action="store_true", help="Never propose this (path, rule) again")
    p.add_argument("--until", metavar="YYYY-MM-DD", help="With --keep: the review date")
    p = sub.add_parser("archive", help="Move files or folders to the archive folder")
    p.add_argument("paths", nargs="+")
    p.add_argument("--reason", required=True, help="Why it leaves the repo (INDEX.md)")
    args = ap.parse_args(argv)
    if args.cmd == "resolve" and args.until and args.keep is None:
        ap.error("--until is only valid with --keep")
    if args.cmd == "sweep":
        res = run(REPO_ROOT)
        if not res["ok"]:
            print(f"ERROR (fail-open): {res['error']['error']}", file=sys.stderr)
            return 1
        for c in res["queued"]:
            print(f"QUEUE {c['id']} {c['rule']}: {c['path']} — {c['why']}")
        print(res["summary"])
        return 0
    try:
        if args.cmd == "scan":
            _print_scan(scan(REPO_ROOT), args.json)
            return 0
        if args.cmd == "review":
            return review(as_json=args.json, repo_root=REPO_ROOT)
        if args.cmd == "resolve":
            action = "archive" if args.archive else ("reject" if args.reject else "keep")
            return resolve(args.ids, action, reason=args.keep, until=args.until, repo_root=REPO_ROOT)
        results = archive_paths(REPO_ROOT, args.paths, args.reason)
        return 0 if all(r["ok"] for r in results) else 1
    except Exception as e:
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
