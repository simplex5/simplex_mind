"""The docs index (DASH-D1-032): each registered project's docs, notes, records and session logs.

    DEFAULT_GLOBS                    the globs a project without its own doc_globs setting is indexed by
    group_of(path_rel)               Specs (docs/), Notes (notes/), Session logs (sessions/), else Records
    title_of(text, name)             the first `# ` heading outside code fences and HTML comments, else the file name
    visible_lines(lines)             the lines as the reader shows them: comments hidden as markdown.ts hides them
    project_docs(project, globs, testing_root)
                                     the project's Doc rows, from the cache or a fresh walk (see below)
    search(docs, q)                  the docs every word of `q` is in, title hits first
    find(docs, path_rel)             the indexed doc at a path relative to the project, or None
    clear()                          forget every cached index (tests)

A Doc is {id, project, group, title, path_rel, updated} for the API, plus `text` (the file's text)
and `mtime`, `size` kept for the index. id is `<project>:<path_rel>`; path_rel is relative to the
project's folder, `/`-separated; updated is the file's mtime, UTC ISO 8601 to the second.

A glob is relative to the project's folder: `*` and `?` stay inside one folder, `**/` is any number
of folders (none included). Only the folders a glob can reach are walked: `docs/**/*.md` walks
docs/, `*.md` reads the project's top folder alone. Left out, whatever the globs say:
- every folder named in SKIP_DIRS (node_modules, .git, .work, venv, dist), at any depth;
- the project's testing tree (its checklists have their own screen), given as testing_root;
- a file over MAX_BYTES (1 MB);
- a file or a glob's start folder whose real path (symlinks followed) leaves the project's folder.
  Symlinked folders are never descended into (os.walk's default).

Read only: the index opens files for reading and writes nothing. Each project's walk is cached and
done again at most every REFRESH_S seconds (30); the walk stats the folders and files it reaches, and
the files are read again only when the project's newest mtime or its file count changed since (a
file whose mtime and size are unchanged keeps its text without being read again).
"""

import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_GLOBS = ("docs/**/*.md", "notes/**/*.md", "sessions/**/*.md", "CHANGELOG.md", "*.md")
SKIP_DIRS = frozenset({"node_modules", ".git", ".work", "venv", "dist"})
MAX_BYTES = 1024 * 1024
REFRESH_S = 30
GROUPS = ("Specs", "Notes", "Records", "Session logs")   # the list's order
_GROUP_DIRS = {"docs": "Specs", "notes": "Notes", "sessions": "Session logs"}
_HEADING_RE = re.compile(r"^\s{0,3}#[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_WILD = ("*", "?", "[")


def group_of(path_rel: str) -> str:
    """By the first folder: docs/ Specs, notes/ Notes, sessions/ Session logs; a file in another
    folder named sessions is a session log too; anything else (CHANGELOG.md, a top-level .md) Records."""
    folders = path_rel.split("/")[:-1]
    if folders and folders[0] in _GROUP_DIRS:
        return _GROUP_DIRS[folders[0]]
    return "Session logs" if "sessions" in folders else "Records"


def _kept(text: str) -> str | None:
    return text.rstrip() if text.strip() else None


def visible_lines(lines: list[str]) -> list[str | None]:
    """Each line as the reader shows it (web/src/docs/markdown.ts hideComments, the same rules): HTML
    comments removed outside ``` and ~~~ fences and `code` spans, None for a line that held nothing but
    (part of) a comment. A comment closes at the first `-->` on its line or a later line of its
    paragraph; one that starts its line (up to three spaces before it) closes at the first `-->` on any
    later line, blank lines and fences in between (CommonMark's HTML block). A `<!--` that is not
    closed so (before a blank line, a fence or the end; for one at a line's start, before the end)
    stays as text."""
    out: list[str | None] = []
    fence: str | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        if fence is not None:
            out.append(line)
            if line.strip().startswith(fence):
                fence = None
            i += 1
            continue
        m = _FENCE_RE.match(line)
        if m:
            fence = m.group(1)
            out.append(line)
            i += 1
            continue
        rest, text, touched = line, "", False
        while True:
            tick, opened = rest.find("`"), rest.find("<!--")
            if tick < 0 and opened < 0:
                text += rest
                break
            if tick >= 0 and (opened < 0 or tick < opened):
                run = re.match(r"`+", rest[tick:]).group(0)
                close = rest.find(run, tick + len(run))
                up_to = tick + len(run) if close < 0 else close + len(run)
                text, rest = text + rest[:up_to], rest[up_to:]
                continue
            end = rest.find("-->", opened + 4)
            if end >= 0:
                text, rest, touched = text + rest[:opened], rest[end + 3:], True
                continue
            # at the start of its line it is an HTML block (CommonMark type 2): it runs to its --> whatever comes between
            line_start = not touched and re.fullmatch(r" {0,3}", text + rest[:opened]) is not None
            j, at = i + 1, -1
            while j < len(lines) and (line_start or (lines[j].strip() and not _FENCE_RE.match(lines[j]))):
                at = lines[j].find("-->")
                if at >= 0:
                    break
                j += 1
            if at < 0:   # not closed in its paragraph (at the start of a line: not closed at all): shown as written
                text, rest = text + rest[:opened + 4], rest[opened + 4:]
                continue
            out.append(_kept(text + rest[:opened]))
            out.extend([None] * (j - i - 1))
            i, rest, text, touched = j, lines[j][at + 3:], "", True
        out.append(_kept(text) if touched else text)
        i += 1
    return out


def title_of(text: str, name: str) -> str:
    """The first `# Heading` the reader shows (outside ``` and ~~~ fences and HTML comments, by
    visible_lines), without its closing #s; else the file name."""
    fence = None
    for line in visible_lines(text.splitlines()):
        if line is None:
            continue
        if fence is not None:
            if line.strip().startswith(fence):
                fence = None
            continue
        m = _FENCE_RE.match(line)
        if m:
            fence = m.group(1)
            continue
        h = _HEADING_RE.match(line)
        if h and h.group(1).strip() and not line.startswith("    "):
            return h.group(1).strip()
    return name


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def glob_regex(glob: str) -> re.Pattern:
    """`glob` as a regex over a `/`-separated relative path: `**/` any folders, `*` and `?` within one."""
    out, i = [], 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out.append("(?:[^/]+/)*")
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif glob[i] == "*":
            out.append("[^/]*")
            i += 1
        elif glob[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(glob[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def _plan(glob: str) -> tuple[str, int | None]:
    """The folder a glob starts in (its literal leading folders, "" for the top) and how many folder
    levels below it the walk may go (None: any, for a glob with `**`)."""
    parts = glob.split("/")
    base: list[str] = []
    for part in parts[:-1]:
        if any(c in part for c in _WILD):
            break
        base.append(part)
    rest = parts[len(base):]
    return "/".join(base), (None if any("**" in p for p in rest) else len(rest) - 1)


@dataclass
class _Walk:
    files: dict[str, Path] = field(default_factory=dict)   # path_rel -> file
    newest: float = 0.0


def _walk(root: Path, globs: tuple[str, ...], testing_rel: str | None) -> _Walk:
    real_root = root.resolve()
    walk = _Walk()
    patterns = [(glob_regex(g), *_plan(g)) for g in globs]
    for regex, base, depth in patterns:
        start = root / base if base else root
        try:
            if not start.resolve().is_relative_to(real_root) or not start.is_dir():
                continue
        except (OSError, RuntimeError):
            continue
        for dirpath, dirnames, filenames in os.walk(start):
            here = Path(dirpath)
            rel_dir = here.relative_to(root).as_posix()
            rel_dir = "" if rel_dir == "." else rel_dir
            level = 0 if here == start else len(here.relative_to(start).parts)
            try:
                walk.newest = max(walk.newest, here.stat().st_mtime)
            except OSError:
                pass
            keep = []
            for d in dirnames:
                sub = f"{rel_dir}/{d}" if rel_dir else d
                if d in SKIP_DIRS or sub == testing_rel or (depth is not None and level >= depth):
                    continue
                keep.append(d)
            dirnames[:] = sorted(keep)
            for name in sorted(filenames):
                rel = f"{rel_dir}/{name}" if rel_dir else name
                if rel in walk.files or not regex.match(rel):
                    continue
                if testing_rel and rel.startswith(testing_rel + "/"):
                    continue
                file = here / name
                try:
                    if not file.resolve().is_relative_to(real_root):
                        continue
                    st = file.stat()
                except (OSError, RuntimeError):
                    continue
                if not os.path.isfile(file) or st.st_size > MAX_BYTES:
                    continue
                walk.files[rel] = file
                walk.newest = max(walk.newest, st.st_mtime)
    return walk


@dataclass
class _Cached:
    checked: float            # time.monotonic() of the last walk
    signature: tuple          # (newest mtime, file count) of that walk
    docs: list[dict]


_cache: dict[tuple, _Cached] = {}
_lock = threading.Lock()


def clear() -> None:
    with _lock:
        _cache.clear()


def _read(project: str, rel: str, file: Path, old: dict | None) -> dict | None:
    try:
        st = file.stat()
        if old is not None and old["mtime"] == st.st_mtime and old["size"] == st.st_size:
            return old
        if st.st_size > MAX_BYTES:
            return None
        text = file.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return None
    return {"id": f"{project}:{rel}", "project": project, "group": group_of(rel), "title": title_of(text, file.name),
            "path_rel": rel, "updated": _iso(st.st_mtime), "text": text, "mtime": st.st_mtime, "size": st.st_size}


def _order(doc: dict) -> tuple:
    return (GROUPS.index(doc["group"]), -doc["mtime"], doc["path_rel"])


def project_docs(project: dict, globs: tuple[str, ...] = DEFAULT_GLOBS, testing_root: Path | None = None) -> list[dict]:
    """The project's docs in group order, newest first within a group; [] for a folder that is gone.

    Walked again only once REFRESH_S have passed since the last walk, and read again only when the
    walk's newest mtime or file count changed."""
    root = Path(project["path"])
    testing_rel = None
    if testing_root is not None and Path(testing_root).is_relative_to(root):
        testing_rel = Path(testing_root).relative_to(root).as_posix()
    key = (project["name"], str(root), tuple(globs), testing_rel)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit.checked < REFRESH_S:
            return hit.docs
    if not root.is_dir():
        docs: list[dict] = []
        with _lock:
            _cache[key] = _Cached(now, (0.0, 0), docs)
        return docs
    walk = _walk(root, tuple(globs), testing_rel)
    signature = (walk.newest, len(walk.files))
    if hit and hit.signature == signature:
        with _lock:
            _cache[key] = _Cached(now, signature, hit.docs)
        return hit.docs
    old = {d["path_rel"]: d for d in hit.docs} if hit else {}
    docs = [d for rel, file in walk.files.items() if (d := _read(project["name"], rel, file, old.get(rel))) is not None]
    docs.sort(key=_order)
    with _lock:
        _cache[key] = _Cached(now, signature, docs)
    return docs


def search(docs: list[dict], q: str) -> list[tuple[dict, str]]:
    """(doc, where) for each doc every word of `q` is in, case-insensitive: where is "title" when every
    word is in the title, "path" when every word is in the title or the path, else "text". Title hits
    come first, then path hits, then text hits, each in the order given."""
    words = q.lower().split()
    if not words:
        return [(d, "") for d in docs]
    ranked = []
    for d in docs:
        title, path = d["title"].lower(), d["path_rel"].lower()
        if all(w in title for w in words):
            ranked.append((0, d, "title"))
            continue
        if all(w in title or w in path for w in words):
            ranked.append((1, d, "path"))
            continue
        text = d["text"].lower()
        if all(w in title or w in path or w in text for w in words):
            ranked.append((2, d, "text"))
    ranked.sort(key=lambda r: r[0])
    return [(d, where) for _, d, where in ranked]


def find(docs: list[dict], path_rel: str) -> dict | None:
    return next((d for d in docs if d["path_rel"] == path_rel), None)
