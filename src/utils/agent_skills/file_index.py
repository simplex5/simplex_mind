"""
Tool: Per-File SQLite Index DB (database/file_index.db) — SIMP-D1-326

Builds and incrementally maintains a local gitignored SQLite index of every
tracked file in `simplex_mind` with its configured role/audience, content hash,
deterministic summary (docstring/heading/comment), deterministic critical-word
tags (matching both filename/path and content), expanded file-chain partners,
and active repo-consistency audit hits.

Also supports manual tagging (`simplex files tag`) and strictly on-demand
headless LLM summarization (`simplex files summarize`, via `headless_llm.py`).

Usage:
    file_index.py sync [--force] [--json] [--root PATH] [--db PATH]
    file_index.py query [--tag TAG ...] [--all-tags] [--role ROLE] [--audience AUD]
                        [--search TEXT] [--summary-source auto|llm|manual]
                        [--limit N] [--json] [--no-sync] [--root PATH] [--db PATH]
    file_index.py tag <path> [--add TAG ...] [--remove TAG ...] [--json] [--root PATH] [--db PATH]
    file_index.py summarize [--path PATH ...] [--role ROLE] [--limit N]
                            [--backend auto|claude|agy|hermes|codex] [--model M] [--effort E]
                            [--dry-run] [--force] [--json] [--root PATH] [--db PATH]
    simplex files sync | query | tag | summarize
"""

import argparse
import ast
import hashlib
import io
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import tokenize
from collections import defaultdict
from pathlib import Path
from typing import Optional, Sequence

try:
    from . import headless_llm, repo_consistency
    from ._common import REPO_ROOT, connect_db, utc_now_iso_z
except ImportError:
    import headless_llm
    import repo_consistency
    from _common import REPO_ROOT, connect_db, utc_now_iso_z

SCHEMA_VERSION = 1
DB_PATH = REPO_ROOT / "database" / "file_index.db"

TAG_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")
MAX_SUMMARY_CHARS = 160
MAX_LLM_SUMMARY_CHARS = 240
MAX_LLM_TAGS = 12
_PROMPT_HEAD_CHARS = 12_000
_PROMPT_TAIL_CHARS = 4_000

_AUDIENCE_PRIORITY = {
    "user-facing": 0,
    "internal": 1,
    "test": 2,
    "generated": 3,
    "archive": 4,
}

_HASH_SUMMARY_SUFFIXES = frozenset({
    ".sh", ".bash", ".zsh", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".ps1",
})
_JS_SUMMARY_SUFFIXES = frozenset({
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".css",
})
_CODING_RE = re.compile(r"^#.*coding[:=]\s*[-\w.]+")
_DECORATOR_LINE_RE = re.compile(r"^[-=*#_~`]{3,}$")


def db_path_for(root: Path = REPO_ROOT, db_path: Optional[Path] = None) -> Path:
    """Resolve the SQLite file path for `root`, honouring monkeypatched `DB_PATH`."""
    if db_path is not None:
        return Path(db_path)
    if Path(root).resolve() == REPO_ROOT.resolve():
        return DB_PATH
    return Path(root) / "database" / "file_index.db"


def _open_db(path: Path, *, read_only: bool = False) -> sqlite3.Connection:
    """Open `path` exclusively through `_common.connect_db`."""
    p = Path(path)
    if read_only:
        con = connect_db(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        con.row_factory = sqlite3.Row
        return con
    p.parent.mkdir(parents=True, exist_ok=True)
    con = connect_db(p, timeout=10)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=5000")
    except Exception:
        con.close()
        raise
    return con


def ensure_schema(con: sqlite3.Connection) -> None:
    """Create all file-index tables and indexes idempotently."""
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS index_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS files (
            path TEXT PRIMARY KEY,
            role TEXT NOT NULL,
            audience TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            line_count INTEGER NOT NULL,
            is_binary INTEGER NOT NULL,
            summary TEXT NOT NULL,
            summary_source TEXT NOT NULL,
            indexed_at TEXT NOT NULL,
            last_audited_sha TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS file_tags (
            path TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
            tag TEXT NOT NULL,
            source TEXT NOT NULL,
            match_count INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (path, tag, source)
        );
        CREATE INDEX IF NOT EXISTS idx_file_tags_tag_path ON file_tags (tag, path);

        CREATE TABLE IF NOT EXISTS file_chains (
            path TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
            partner TEXT NOT NULL,
            chain_id TEXT NOT NULL,
            PRIMARY KEY (path, partner, chain_id)
        );

        CREATE TABLE IF NOT EXISTS file_audit_hits (
            path TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
            rule_id TEXT NOT NULL,
            severity TEXT NOT NULL,
            line INTEGER NOT NULL,
            snippet TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_file_audit_hits_sev_path ON file_audit_hits (severity, path);
        CREATE INDEX IF NOT EXISTS idx_file_audit_hits_rule_path ON file_audit_hits (rule_id, path);
        """
    )


def _clip(text: str, limit: int = MAX_SUMMARY_CHARS) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(1, limit - 3)].rstrip() + "..."


def _is_binary_bytes(rel_path: str, raw: bytes) -> bool:
    if Path(rel_path).suffix.lower() in repo_consistency.BINARY_SUFFIXES:
        return True
    return b"\x00" in raw[:4096]


def _first_printable_line(lines: list[str]) -> str:
    for line in lines:
        s = line.strip()
        if s and any(ch.isprintable() and not ch.isspace() for ch in s):
            return _clip(s)
    return ""


def _extract_leading_py_docstring(text: str) -> tuple[Optional[str], bool]:
    """Lazily read a module's leading docstring via `tokenize` without parsing the whole file.
    Returns `(docstring_or_none, needs_ast_fallback)`."""
    try:
        parts: list[str] = []
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            tt = tok.type
            if tt in (tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.ENCODING):
                if parts and tt == tokenize.NEWLINE:
                    break
                continue
            if tt == tokenize.STRING:
                val = ast.literal_eval(tok.string)
                if not isinstance(val, str):
                    return None, False
                parts.append(val)
                continue
            if parts:
                if tt == tokenize.OP and tok.string == ";":
                    break
                return None, True
            return None, False
        if parts:
            return "".join(parts), False
    except (tokenize.TokenError, IndentationError, SyntaxError, ValueError):
        return None, True
    return None, False


def _extract_python_summary(text: str, lines: list[str]) -> str:
    doc, need_ast = _extract_leading_py_docstring(text)
    if need_ast:
        try:
            tree = ast.parse(text)
            doc = ast.get_docstring(tree)
        except (SyntaxError, ValueError):
            doc = None
    if doc:
        for line in doc.splitlines():
            s = line.strip()
            if s and not _DECORATOR_LINE_RE.match(s):
                return _clip(s)
    for line in lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith("#!"):
            continue
        if _CODING_RE.match(s):
            continue
        if s.startswith("#"):
            body = s.lstrip("#").strip()
            if body and not _DECORATOR_LINE_RE.match(body):
                return _clip(body)
        else:
            break
    return _first_printable_line(lines)


def _extract_markdown_summary(lines: list[str]) -> str:
    idx = 0
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                idx = j + 1
                break
    body_lines = lines[idx:]
    in_fence = False
    for line in body_lines[:40]:
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if s.startswith("#"):
            heading = s.lstrip("#").strip()
            if heading:
                return _clip(heading)
    for line in body_lines:
        s = line.strip()
        if not s or s.startswith("<!--"):
            continue
        return _clip(s)
    return _first_printable_line(body_lines)


def _extract_hash_comment_summary(lines: list[str]) -> str:
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#!"):
            continue
        if s.startswith("#"):
            body = s.lstrip("#").strip()
            if body and not _DECORATOR_LINE_RE.match(body):
                return _clip(body)
        else:
            break
    return _first_printable_line(lines)


def _extract_js_summary(lines: list[str]) -> str:
    in_block = False
    for line in lines[:40]:
        s = line.strip()
        if not s:
            continue
        if in_block:
            end_idx = s.find("*/")
            piece = s[:end_idx] if end_idx != -1 else s
            piece = piece.lstrip("*").strip()
            if piece and not _DECORATOR_LINE_RE.match(piece):
                return _clip(piece)
            if end_idx != -1:
                in_block = False
            continue
        if s.startswith("//"):
            body = s[2:].strip()
            if body and not _DECORATOR_LINE_RE.match(body):
                return _clip(body)
            continue
        if s.startswith("/*"):
            rest = s[2:]
            end_idx = rest.find("*/")
            piece = rest[:end_idx] if end_idx != -1 else rest
            piece = piece.lstrip("*").strip()
            if piece and not _DECORATOR_LINE_RE.match(piece):
                return _clip(piece)
            if end_idx == -1:
                in_block = True
            continue
        break
    return _first_printable_line(lines)


def extract_summary(rel_path: str, raw: bytes, is_binary: bool) -> str:
    """Deterministically extract a short one-line summary for a tracked file."""
    if is_binary:
        ext = Path(rel_path).suffix.lstrip(".") or "file"
        return f"binary asset ({ext}, {len(raw)} bytes)"

    text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.splitlines()
    if not lines:
        return ""

    lower_path = rel_path.lower()
    suffix = Path(rel_path).suffix.lower()

    if suffix == ".py":
        return _extract_python_summary(text, lines)
    if suffix in (".md", ".markdown") or lower_path.endswith(".md.ref"):
        return _extract_markdown_summary(lines)
    if suffix == ".json":
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                desc = data.get("description")
                if isinstance(desc, str) and desc.strip():
                    return _clip(desc)
        except ValueError:
            pass
        return _first_printable_line(lines)
    if suffix in _HASH_SUMMARY_SUFFIXES:
        return _extract_hash_comment_summary(lines)
    if suffix in _JS_SUMMARY_SUFFIXES:
        return _extract_js_summary(lines)
    return _first_printable_line(lines)


_ESCAPED_LITERAL_CHARS = frozenset(r".^$*+?{}[]\|()/-")


def _split_top_level_branches(pattern: str) -> list[str]:
    """Split a regex pattern on top-level `|` respecting escapes, `(...)`, and `[...]`."""
    branches: list[str] = []
    buf: list[str] = []
    depth = 0
    in_class = False
    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "\\" and i + 1 < n:
            buf.append(pattern[i : i + 2])
            i += 2
            continue
        if in_class:
            if ch == "]":
                in_class = False
            buf.append(ch)
            i += 1
            continue
        if ch == "[":
            in_class = True
            buf.append(ch)
            i += 1
            continue
        if ch == "(":
            depth += 1
            buf.append(ch)
            i += 1
            continue
        if ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
            i += 1
            continue
        if ch == "|" and depth == 0:
            branches.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    branches.append("".join(buf))
    return branches


_BRACE_QUANT_RE = re.compile(r"\{\d*(?:,\d*)?\}")
_ZERO_MIN_QUANT_RE = re.compile(r"\{(?:0+(?:,\d*)?|,\d*)\}")


def _is_zero_min_quantifier(branch: str, pos: int) -> bool:
    if pos >= len(branch):
        return False
    ch = branch[pos]
    if ch in ("*", "?"):
        return True
    return ch == "{" and _ZERO_MIN_QUANT_RE.match(branch, pos) is not None


def _best_mandatory_literal(branch: str) -> str:
    """Return the longest literal substring guaranteed to appear in any match of `branch`."""
    runs: list[str] = []
    cur: list[str] = []
    i = 0
    n = len(branch)
    while i < n:
        ch = branch[i]
        if ch == "\\" and i + 1 < n:
            nxt = branch[i + 1]
            if nxt in _ESCAPED_LITERAL_CHARS:
                if _is_zero_min_quantifier(branch, i + 2):
                    if cur:
                        runs.append("".join(cur))
                        cur = []
                else:
                    cur.append(nxt)
            else:
                if cur:
                    runs.append("".join(cur))
                    cur = []
            i += 2
            continue
        if ch == "[":
            if cur:
                runs.append("".join(cur))
                cur = []
            i += 1
            if i < n and branch[i] == "^":
                i += 1
            if i < n and branch[i] == "]":
                i += 1
            while i < n and branch[i] != "]":
                if branch[i] == "\\" and i + 1 < n:
                    i += 2
                else:
                    i += 1
            i += 1
            continue
        if ch == "(":
            if cur:
                runs.append("".join(cur))
                cur = []
            depth = 1
            i += 1
            in_cls = False
            while i < n and depth > 0:
                c = branch[i]
                if c == "\\" and i + 1 < n:
                    i += 2
                    continue
                if in_cls:
                    if c == "]":
                        in_cls = False
                else:
                    if c == "[":
                        in_cls = True
                    elif c == "(":
                        depth += 1
                    elif c == ")":
                        depth -= 1
                i += 1
            continue
        if ch == "{":
            if cur:
                runs.append("".join(cur))
                cur = []
            m = _BRACE_QUANT_RE.match(branch, i)
            i = m.end() if m is not None else i + 1
            continue
        if ch in "^$.*+?}":
            if cur:
                runs.append("".join(cur))
                cur = []
            i += 1
            continue
        if _is_zero_min_quantifier(branch, i + 1):
            if cur:
                runs.append("".join(cur))
                cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    if cur:
        runs.append("".join(cur))
    return max(runs, key=len) if runs else ""


def _pure_ascii_literal(branch: str) -> Optional[str]:
    """Return the unescaped literal string if `branch` is purely literal ASCII, else None."""
    out: list[str] = []
    i = 0
    n = len(branch)
    while i < n:
        ch = branch[i]
        if ch == "\\" and i + 1 < n:
            nxt = branch[i + 1]
            if nxt in _ESCAPED_LITERAL_CHARS:
                out.append(nxt)
                i += 2
                continue
            return None
        if ch in "^$.*+?{}[]()":
            return None
        out.append(ch)
        i += 1
    s = "".join(out)
    return s if s and s.isascii() else None


def _has_upper_escape(pattern: str) -> bool:
    i = 0
    n = len(pattern)
    while i < n:
        if pattern[i] == "\\" and i + 1 < n:
            if pattern[i + 1].isupper():
                return True
            i += 2
            continue
        i += 1
    return False


def _literals_can_overlap(lits: Sequence[str]) -> bool:
    """True when two distinct literals could overlap or contain each other in text."""
    for a in lits:
        for b in lits:
            if a == b:
                continue
            if a in b or b in a:
                return True
            for k in range(1, min(len(a), len(b))):
                if a.endswith(b[:k]):
                    return True
    return False


def _has_upper_in_char_class(pattern: str) -> bool:
    """True when any `[...]` character class in `pattern` contains an uppercase letter."""
    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "[":
            i += 1
            if i < n and pattern[i] == "^":
                i += 1
            if i < n and pattern[i] == "]":
                i += 1
            while i < n and pattern[i] != "]":
                if pattern[i] == "\\" and i + 1 < n:
                    if pattern[i + 1].isupper():
                        return True
                    i += 2
                    continue
                if pattern[i].isupper():
                    return True
                i += 1
            i += 1
            continue
        i += 1
    return False


_INLINE_FLAG_RE = re.compile(r"\(\?[aiLmsux-]+[:)]")


def _compile_critical_terms(
    critical_terms: Sequence[dict],
) -> list[tuple[str, "re.Pattern[str]", bool, bool, str, Optional[tuple[str, ...]]]]:
    """Compile critical terms with exact literal prefilters and pure-literal fast paths."""
    compiled: list[tuple[str, "re.Pattern[str]", bool, bool, str, Optional[tuple[str, ...]]]] = []
    for term in critical_terms or ():
        ic = bool(term.get("ignore_case", True))
        mp = bool(term.get("match_path", True))
        pat = term["pattern"]
        flags = re.IGNORECASE if ic else 0
        rx = re.compile(pat, flags)
        if _INLINE_FLAG_RE.search(pat):
            compiled.append((term["tag"], rx, mp, ic, "rx", None))
            continue
        branches = _split_top_level_branches(pat)
        pures = [_pure_ascii_literal(b) for b in branches]
        if all(p is not None for p in pures):
            plits = tuple(dict.fromkeys((p.lower() if ic else p) for p in pures if p is not None))
            if plits and not _literals_can_overlap(plits):
                compiled.append((term["tag"], rx, mp, ic, "pure", plits))
                continue
        lits = [_best_mandatory_literal(b) for b in branches]
        pre = (
            tuple(dict.fromkeys(lit.lower() if ic else lit for lit in lits))
            if all(lits) and all(lit.isascii() for lit in lits)
            else None
        )
        if (
            ic
            and pat.isascii()
            and not _has_upper_escape(pat)
            and "(?P" not in pat
            and not _has_upper_in_char_class(pat)
        ):
            try:
                rx_lower = re.compile(pat.lower())
            except re.error:
                compiled.append((term["tag"], rx, mp, ic, "rx", pre))
            else:
                compiled.append((term["tag"], rx_lower, mp, ic, "rx_lower", pre))
        else:
            compiled.append((term["tag"], rx, mp, ic, "rx", pre))
    return compiled


def _count_term_matches(
    text: str,
    text_lower: str,
    rx: "re.Pattern[str]",
    ignore_case: bool,
    mode: str,
    lits: Optional[tuple[str, ...]],
) -> int:
    hay = text_lower if ignore_case else text
    if mode == "pure" and lits is not None:
        return sum(hay.count(lit) for lit in lits)
    if lits is not None and not any(lit in hay for lit in lits):
        return 0
    if mode == "rx_lower":
        return len(rx.findall(hay))
    return len(rx.findall(text))


def _extract_auto_tags_compiled(
    rel_path: str,
    text: Optional[str],
    compiled_terms: Sequence[tuple[str, "re.Pattern[str]", bool, bool, str, Optional[tuple[str, ...]]]],
) -> list[tuple[str, int]]:
    tags: list[tuple[str, int]] = []
    text_lower = text.lower() if text else ""
    path_lower = rel_path.lower()
    for tag, rx, match_path, ic, mode, lits in compiled_terms:
        count = 0
        if text:
            count += _count_term_matches(text, text_lower, rx, ic, mode, lits)
        if match_path:
            count += _count_term_matches(rel_path, path_lower, rx, ic, mode, lits)
        if count > 0:
            tags.append((tag, count))
    tags.sort(key=lambda item: item[0])
    return tags


def extract_auto_tags(
    rel_path: str,
    text: Optional[str],
    critical_terms: Sequence[dict],
) -> list[tuple[str, int]]:
    """Return sorted `(tag, match_count)` pairs matching `rel_path` and/or `text`."""
    return _extract_auto_tags_compiled(rel_path, text, _compile_critical_terms(critical_terms))


def _head_sha(root: Path) -> str:
    root = Path(root)
    if not (root / ".git").exists():
        return ""
    try:
        res = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return res.stdout.strip() if res.returncode == 0 else ""


def _build_file_chains(tracked: Sequence[str], config: dict) -> list[tuple[str, str, str]]:
    """Expand every configured chain's globs into concrete `(path, partner, chain_id)` rows."""
    rows: set[tuple[str, str, str]] = set()
    for chain in config.get("chains") or ():
        cid = chain["id"]
        when_pats = chain["when_changed"]
        also_pats = chain["check_also"]
        when_files = [f for f in tracked if any(repo_consistency.glob_match(f, p) for p in when_pats)]
        also_files = [f for f in tracked if any(repo_consistency.glob_match(f, p) for p in also_pats)]
        for src in when_files:
            for dst in also_files:
                if src != dst:
                    rows.add((src, dst, cid))
        if chain.get("symmetric"):
            for src in also_files:
                for dst in when_files:
                    if src != dst:
                        rows.add((src, dst, cid))
    return sorted(rows)


def _set_meta(con: sqlite3.Connection, key: str, value: str) -> None:
    con.execute(
        "INSERT INTO index_meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def _get_meta(con: sqlite3.Connection, key: str) -> Optional[str]:
    row = con.execute("SELECT value FROM index_meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row is not None else None


def _tracked_excluding_db(root: Path, target_db: Path) -> list[str]:
    """List tracked files under `root`, excluding `target_db` and its SQLite companions
    (matters when `root` is not a git repo and `tracked_files` falls back to `os.walk`)."""
    files = repo_consistency.tracked_files(root)
    try:
        rel_db = target_db.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return files
    db_family = {rel_db, f"{rel_db}-wal", f"{rel_db}-shm", f"{rel_db}-journal"}
    return [f for f in files if f not in db_family]


def _unlink_db_family(target_db: Path) -> None:
    """Remove `target_db` and any SQLite WAL/SHM/journal sidecar files."""
    for suffix in ("", "-wal", "-shm", "-journal"):
        Path(f"{target_db}{suffix}").unlink(missing_ok=True)


def _open_or_rebuild_db(
    target_db: Path,
) -> tuple[sqlite3.Connection, dict[str, dict], Optional[str], bool]:
    """Open `target_db` for sync, self-healing corrupt or partial-schema DBs by
    removing the broken file(s) and rebuilding a clean schema from scratch."""
    con: Optional[sqlite3.Connection] = None
    try:
        con = _open_db(target_db, read_only=False)
        ensure_schema(con)
        stored_config_hash = _get_meta(con, "config_hash")
        existing = {
            row["path"]: {
                "role": row["role"],
                "audience": row["audience"],
                "content_hash": row["content_hash"],
                "summary": row["summary"],
                "summary_source": row["summary_source"],
            }
            for row in con.execute(
                "SELECT path, role, audience, content_hash, summary, summary_source FROM files"
            ).fetchall()
        }
        # Probe secondary tables so partial schemas on any table trigger a clean rebuild.
        con.execute("SELECT path, tag, source, match_count FROM file_tags LIMIT 0")
        con.execute("SELECT path, partner, chain_id FROM file_chains LIMIT 0")
        con.execute("SELECT path, rule_id, severity, line, snippet FROM file_audit_hits LIMIT 0")
        return con, existing, stored_config_hash, False
    except sqlite3.Error:
        if con is not None:
            con.close()
        _unlink_db_family(target_db)
        con = _open_db(target_db, read_only=False)
        try:
            ensure_schema(con)
        except Exception:
            con.close()
            raise
        return con, {}, None, True


def sync_index(
    root: Path = REPO_ROOT,
    *,
    db_path: Optional[Path] = None,
    force: bool = False,
) -> dict:
    """Incrementally sync `database/file_index.db` against git tracked files and config."""
    t0 = time.monotonic()
    root = Path(root)
    target_db = db_path_for(root, db_path)
    cfg_path = root / repo_consistency.CONFIG_REL

    if not cfg_path.is_file():
        return {
            "skipped": True,
            "reason": "no config",
            "tracked": 0,
            "added": 0,
            "updated": 0,
            "removed": 0,
            "unchanged": 0,
            "config_rebuilt": False,
            "duration_ms": 0,
            "db_path": str(target_db),
        }

    cfg = repo_consistency.load_config(root)
    config_hash = hashlib.sha256(cfg_path.read_bytes()).hexdigest()
    tracked = _tracked_excluding_db(root, target_db)
    file_roles, _unclassified = repo_consistency.classify_files(tracked, cfg)
    role_audience = {r["name"]: r["audience"] for r in cfg["roles"]}
    compiled_terms = _compile_critical_terms(cfg.get("critical_terms") or ())
    head_sha = _head_sha(root)
    now = utc_now_iso_z()

    con, existing, stored_config_hash, rebuilt = _open_or_rebuild_db(target_db)
    try:
        config_rebuilt = bool(force or rebuilt or stored_config_hash != config_hash)

        added = 0
        updated = 0
        unchanged = 0
        seen_paths: set[str] = set()

        for rel in tracked:
            full_path = root / rel
            try:
                raw = full_path.read_bytes()
            except OSError:
                # Guard against files deleted/unreadable between ls-files and read.
                continue

            seen_paths.add(rel)
            content_hash = hashlib.sha256(raw).hexdigest()
            role = file_roles.get(rel, "")
            audience = role_audience.get(role, "") if role else ""
            prev = existing.get(rel)

            if (
                prev is not None
                and prev["content_hash"] == content_hash
                and prev["role"] == role
                and prev["audience"] == audience
                and not config_rebuilt
            ):
                unchanged += 1
                continue

            is_bin = _is_binary_bytes(rel, raw)
            text = None if is_bin else raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
            line_count = 0 if is_bin else (len(text.splitlines()) if text else 0)
            size_bytes = len(raw)

            if prev is not None and prev["content_hash"] == content_hash:
                # Content unchanged (config_rebuilt or role/audience change):
                # keep llm/manual summaries and llm/manual tags intact.
                if prev["summary_source"] in ("llm", "manual"):
                    summary = prev["summary"]
                    summary_source = prev["summary_source"]
                else:
                    summary = extract_summary(rel, raw, is_bin)
                    summary_source = "auto"
            else:
                # New file or content changed: recompute auto summary and drop stale llm tags;
                # manual tags always survive.
                summary = extract_summary(rel, raw, is_bin)
                summary_source = "auto"
                if prev is not None:
                    con.execute("DELETE FROM file_tags WHERE path = ? AND source = 'llm'", (rel,))

            # UPSERT (not INSERT OR REPLACE) so ON DELETE CASCADE never wipes manual/llm tags.
            con.execute(
                """
                INSERT INTO files (
                    path, role, audience, content_hash, size_bytes, line_count,
                    is_binary, summary, summary_source, indexed_at, last_audited_sha
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    role = excluded.role,
                    audience = excluded.audience,
                    content_hash = excluded.content_hash,
                    size_bytes = excluded.size_bytes,
                    line_count = excluded.line_count,
                    is_binary = excluded.is_binary,
                    summary = excluded.summary,
                    summary_source = excluded.summary_source,
                    indexed_at = excluded.indexed_at,
                    last_audited_sha = excluded.last_audited_sha
                """,
                (
                    rel,
                    role,
                    audience,
                    content_hash,
                    size_bytes,
                    line_count,
                    1 if is_bin else 0,
                    summary,
                    summary_source,
                    now,
                    head_sha,
                ),
            )

            con.execute("DELETE FROM file_tags WHERE path = ? AND source = 'auto'", (rel,))
            auto_tags = _extract_auto_tags_compiled(rel, text, compiled_terms)
            if auto_tags:
                con.executemany(
                    "INSERT INTO file_tags (path, tag, source, match_count) VALUES (?, ?, 'auto', ?)",
                    [(rel, tag, cnt) for tag, cnt in auto_tags],
                )

            if prev is None:
                added += 1
            else:
                updated += 1

        to_remove = sorted(set(existing.keys()) - seen_paths)
        removed = len(to_remove)
        if to_remove:
            con.executemany("DELETE FROM files WHERE path = ?", [(p,) for p in to_remove])

        if added > 0 or updated > 0 or removed > 0 or config_rebuilt:
            present_sorted = sorted(seen_paths)
            con.execute("DELETE FROM file_chains")
            chain_rows = _build_file_chains(present_sorted, cfg)
            if chain_rows:
                con.executemany(
                    "INSERT OR IGNORE INTO file_chains (path, partner, chain_id) VALUES (?, ?, ?)",
                    chain_rows,
                )

            con.execute("DELETE FROM file_audit_hits")
            hits = repo_consistency.scan_rules(root, present_sorted, file_roles, cfg)
            hit_rows = [
                (h["path"], h["rule_id"], h["severity"], int(h["line"]), h["text"])
                for h in hits
                if h["path"] in seen_paths
            ]
            if hit_rows:
                con.executemany(
                    "INSERT INTO file_audit_hits (path, rule_id, severity, line, snippet) "
                    "VALUES (?, ?, ?, ?, ?)",
                    hit_rows,
                )

        _set_meta(con, "schema_version", str(SCHEMA_VERSION))
        _set_meta(con, "config_hash", config_hash)
        _set_meta(con, "last_sync_at", now)
        _set_meta(con, "last_sync_sha", head_sha)
        _set_meta(con, "tracked_count", str(len(seen_paths)))
        con.commit()
    finally:
        con.close()

    duration_ms = int((time.monotonic() - t0) * 1000)
    return {
        "skipped": False,
        "tracked": len(seen_paths),
        "added": added,
        "updated": updated,
        "removed": removed,
        "unchanged": unchanged,
        "config_rebuilt": config_rebuilt,
        "duration_ms": duration_ms,
        "db_path": str(target_db),
    }


def query_files(
    root: Path = REPO_ROOT,
    *,
    db_path: Optional[Path] = None,
    tags: Optional[Sequence[str]] = None,
    match_all_tags: bool = False,
    role: Optional[str] = None,
    audience: Optional[str] = None,
    search: Optional[str] = None,
    summary_source: Optional[str] = None,
    limit: int = 100,
    auto_sync: bool = False,
) -> list[dict]:
    """Query indexed files with optional tag, role, audience, source, and text filters."""
    root = Path(root)
    target_db = db_path_for(root, db_path)
    if auto_sync:
        sync_index(root, db_path=target_db)
    if not target_db.is_file():
        return []

    norm_tags = [t.strip().lower() for t in (tags or ()) if t and t.strip()]
    needle = search.strip().lower() if search and search.strip() else None

    clauses: list[str] = []
    params: list[object] = []
    if role is not None:
        clauses.append("role = ?")
        params.append(role)
    if audience is not None:
        clauses.append("audience = ?")
        params.append(audience)
    if summary_source is not None:
        clauses.append("summary_source = ?")
        params.append(summary_source)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    con = _open_db(target_db, read_only=True)
    try:
        rows = con.execute(
            f"SELECT path, role, audience, summary, summary_source, line_count, size_bytes "
            f"FROM files {where_sql} ORDER BY path ASC",
            params,
        ).fetchall()
        if not rows:
            return []

        tags_by_path: dict[str, set[str]] = defaultdict(set)
        manual_by_path: dict[str, set[str]] = defaultdict(set)
        llm_by_path: dict[str, set[str]] = defaultdict(set)
        for trow in con.execute("SELECT path, tag, source FROM file_tags").fetchall():
            p = trow["path"]
            t = trow["tag"]
            tags_by_path[p].add(t)
            if trow["source"] == "manual":
                manual_by_path[p].add(t)
            elif trow["source"] == "llm":
                llm_by_path[p].add(t)

        chains_by_path: dict[str, set[str]] = defaultdict(set)
        for crow in con.execute("SELECT path, partner FROM file_chains").fetchall():
            chains_by_path[crow["path"]].add(crow["partner"])

        fail_by_path: dict[str, int] = defaultdict(int)
        warn_by_path: dict[str, int] = defaultdict(int)
        for hrow in con.execute(
            "SELECT path, severity, COUNT(*) AS cnt FROM file_audit_hits GROUP BY path, severity"
        ).fetchall():
            if hrow["severity"] == "fail":
                fail_by_path[hrow["path"]] = hrow["cnt"]
            elif hrow["severity"] == "warn":
                warn_by_path[hrow["path"]] = hrow["cnt"]
    finally:
        con.close()

    tag_filter = set(norm_tags)
    results: list[dict] = []
    for row in rows:
        p = row["path"]
        all_tags = tags_by_path.get(p, set())
        if tag_filter:
            if match_all_tags:
                if not tag_filter.issubset(all_tags):
                    continue
            else:
                if not (tag_filter & all_tags):
                    continue
        if needle is not None:
            if (
                needle not in p.lower()
                and needle not in row["summary"].lower()
                and not any(needle in t.lower() for t in all_tags)
            ):
                continue
        results.append({
            "path": p,
            "role": row["role"],
            "audience": row["audience"],
            "summary": row["summary"],
            "summary_source": row["summary_source"],
            "line_count": row["line_count"],
            "size_bytes": row["size_bytes"],
            "tags": sorted(all_tags),
            "manual_tags": sorted(manual_by_path.get(p, set())),
            "llm_tags": sorted(llm_by_path.get(p, set())),
            "chains": sorted(chains_by_path.get(p, set())),
            "fail_hits": fail_by_path.get(p, 0),
            "warn_hits": warn_by_path.get(p, 0),
        })
        if limit is not None and limit > 0 and len(results) >= limit:
            break

    return results


def _normalize_tag(raw: str) -> str:
    norm = raw.strip().lower()
    if not TAG_RE.match(norm):
        raise ValueError(f"invalid tag {raw!r}: must match [a-z0-9][a-z0-9_.-]*")
    return norm


def modify_tags(
    root: Path = REPO_ROOT,
    path: str = "",
    *,
    add: Optional[Sequence[str]] = None,
    remove: Optional[Sequence[str]] = None,
    db_path: Optional[Path] = None,
) -> dict:
    """Add or remove manual (`source='manual'`) tags on an indexed tracked file."""
    rel = repo_consistency._norm_path(path or "").strip()
    if not rel:
        raise ValueError("path must be a non-empty repo-relative path")

    add_tags = list(dict.fromkeys(_normalize_tag(t) for t in (add or ())))
    remove_tags = list(dict.fromkeys(_normalize_tag(t) for t in (remove or ())))

    root = Path(root)
    target_db = db_path_for(root, db_path)
    if not target_db.is_file():
        sync_index(root, db_path=target_db)
    if not target_db.is_file():
        raise ValueError(f"file index database not available for {root}")

    con = _open_db(target_db, read_only=False)
    try:
        ensure_schema(con)
        row = con.execute("SELECT path FROM files WHERE path = ?", (rel,)).fetchone()
        if row is None:
            raise ValueError(f"path not in file index: {rel}")

        for tag in add_tags:
            con.execute(
                "INSERT OR IGNORE INTO file_tags (path, tag, source, match_count) VALUES (?, ?, 'manual', 1)",
                (rel, tag),
            )
        for tag in remove_tags:
            con.execute(
                "DELETE FROM file_tags WHERE path = ? AND tag = ? AND source = 'manual'",
                (rel, tag),
            )
        con.commit()

        tag_rows = con.execute(
            "SELECT tag, source FROM file_tags WHERE path = ? ORDER BY tag ASC",
            (rel,),
        ).fetchall()
    finally:
        con.close()

    all_tags = sorted({r["tag"] for r in tag_rows})
    manual_tags = sorted({r["tag"] for r in tag_rows if r["source"] == "manual"})
    auto_tags = sorted({r["tag"] for r in tag_rows if r["source"] == "auto"})
    llm_tags = sorted({r["tag"] for r in tag_rows if r["source"] == "llm"})
    return {
        "path": rel,
        "added": add_tags,
        "removed": remove_tags,
        "tags": all_tags,
        "manual_tags": manual_tags,
        "auto_tags": auto_tags,
        "llm_tags": llm_tags,
    }


def _extract_json_object(text: str) -> dict:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.S)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("model reply carries no JSON object")
    parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("model reply JSON is not an object")
    return parsed


def _build_summarize_prompt(rel_path: str, role: str, content: str) -> str:
    if len(content) > _PROMPT_HEAD_CHARS + _PROMPT_TAIL_CHARS:
        omitted = len(content) - _PROMPT_HEAD_CHARS - _PROMPT_TAIL_CHARS
        snippet = (
            content[:_PROMPT_HEAD_CHARS]
            + f"\n\n[... {omitted} chars omitted ...]\n\n"
            + content[-_PROMPT_TAIL_CHARS:]
        )
    else:
        snippet = content
    return (
        "Summarize this repository file for a code/documentation search index.\n"
        'Return ONLY a strict JSON object with keys "summary" and "tags":\n'
        '{"summary": "<1 concise sentence, <= 200 chars>", "tags": ["slug-tag-1", "slug-tag-2"]}\n'
        "Rules:\n"
        "- tags must be lowercase slugs matching [a-z0-9][a-z0-9_.-]* (2 to 8 tags).\n"
        "- No markdown fences, no commentary outside the JSON object.\n\n"
        f"Path: {rel_path}\n"
        f"Role: {role or 'unclassified'}\n\n"
        "=== FILE CONTENT START ===\n"
        f"{snippet}\n"
        "=== FILE CONTENT END ===\n"
    )


def summarize_files(
    root: Path = REPO_ROOT,
    *,
    db_path: Optional[Path] = None,
    paths: Optional[Sequence[str]] = None,
    role: Optional[str] = None,
    limit: int = 10,
    backend: Optional[str] = None,
    model: Optional[str] = None,
    effort: str = "low",
    dry_run: bool = False,
    force: bool = False,
    timeout: int = 120,
) -> dict:
    """On-demand headless LLM summarization for indexed non-binary files (manual CLI only)."""
    if limit is not None and limit < 0:
        raise ValueError("limit must be >= 0")

    root = Path(root)
    target_db = db_path_for(root, db_path)
    norm_filter_paths = (
        {repo_consistency._norm_path(p) for p in paths if p and p.strip()}
        if paths
        else None
    )

    if dry_run and not target_db.is_file():
        cfg_path = root / repo_consistency.CONFIG_REL
        if not cfg_path.is_file():
            return {"dry_run": True, "selected": [], "count": 0, "skipped_already_llm": 0}
        cfg = repo_consistency.load_config(root)
        tracked = _tracked_excluding_db(root, target_db)
        file_roles, _unclassified = repo_consistency.classify_files(tracked, cfg)
        eligible_paths: list[str] = []
        for rel in sorted(tracked):
            if norm_filter_paths is not None and rel not in norm_filter_paths:
                continue
            file_role = file_roles.get(rel, "")
            if role is not None and file_role != role:
                continue
            try:
                raw = (root / rel).read_bytes()
            except OSError:
                continue
            if _is_binary_bytes(rel, raw):
                continue
            eligible_paths.append(rel)
        if limit is not None:
            eligible_paths = eligible_paths[:limit]
        return {
            "dry_run": True,
            "selected": eligible_paths,
            "count": len(eligible_paths),
            "skipped_already_llm": 0,
        }

    if not dry_run:
        sync_index(root, db_path=target_db)
    if not target_db.is_file():
        return {
            "dry_run": False,
            "backend": None,
            "selected": [],
            "count": 0,
            "skipped_already_llm": 0,
            "summarized": [],
            "errors": [],
        }

    con = _open_db(target_db, read_only=dry_run)
    try:
        if not dry_run:
            ensure_schema(con)
        sql = "SELECT path, role, summary_source, content_hash, size_bytes FROM files WHERE is_binary = 0"
        sql_params: list[object] = []
        if role is not None:
            sql += " AND role = ?"
            sql_params.append(role)
        sql += " ORDER BY path ASC"
        rows = con.execute(sql, sql_params).fetchall()

        if norm_filter_paths is not None:
            rows = [r for r in rows if r["path"] in norm_filter_paths]

        skipped_already_llm = 0
        eligible: list[sqlite3.Row] = []
        for r in rows:
            if not force and r["summary_source"] == "llm":
                stale_on_disk = False
                if dry_run:
                    try:
                        disk_raw = (root / r["path"]).read_bytes()
                        stale_on_disk = (
                            len(disk_raw) != r["size_bytes"]
                            or hashlib.sha256(disk_raw).hexdigest() != r["content_hash"]
                        )
                    except OSError:
                        stale_on_disk = True
                if not stale_on_disk:
                    skipped_already_llm += 1
                    continue
            eligible.append(r)

        if limit is not None:
            eligible = eligible[:limit]

        selected = [r["path"] for r in eligible]
        if dry_run:
            return {
                "dry_run": True,
                "selected": selected,
                "count": len(selected),
                "skipped_already_llm": skipped_already_llm,
            }

        if not selected:
            return {
                "dry_run": False,
                "backend": None,
                "selected": [],
                "count": 0,
                "skipped_already_llm": skipped_already_llm,
                "summarized": [],
                "errors": [],
            }

        resolved, exe, requested = headless_llm.resolve_backend(backend, which=shutil.which)
        if not exe or not resolved:
            raise RuntimeError(headless_llm.missing_backend_message(requested))

        cmd = headless_llm.build_prompt_cmd(
            resolved, exe, model=model, effort=effort, no_tools=True
        )

        summarized: list[dict] = []
        errors: list[dict] = []

        for r in eligible:
            rel = r["path"]
            try:
                raw = (root / rel).read_bytes()
                raw_hash = hashlib.sha256(raw).hexdigest()
                size_bytes = len(raw)
                content = raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
                line_count = len(content.splitlines()) if content else 0
                prompt = _build_summarize_prompt(rel, r["role"], content)
                with tempfile.TemporaryDirectory(prefix="simplex-file-summarize-") as workdir:
                    proc = subprocess.run(
                        cmd,
                        input=prompt,
                        capture_output=True,
                        text=True,
                        timeout=timeout,
                        encoding="utf-8",
                        errors="replace",
                        cwd=workdir,
                    )
                out = headless_llm.parse_prompt_output(
                    resolved, proc.stdout, proc.stderr, proc.returncode
                )
                if out["error"]:
                    errors.append({"path": rel, "error": out["error"]})
                    continue

                parsed = _extract_json_object(out["reply"] or "")
                raw_summary = parsed.get("summary")
                if not isinstance(raw_summary, str) or not raw_summary.strip():
                    raise ValueError("model reply missing non-empty 'summary'")
                summary = _clip(raw_summary, limit=MAX_LLM_SUMMARY_CHARS)

                raw_tags = parsed.get("tags") or []
                if not isinstance(raw_tags, list):
                    raise ValueError("model reply 'tags' must be a list")
                llm_tags: list[str] = []
                for t in raw_tags:
                    if not isinstance(t, str):
                        continue
                    norm = t.strip().lower()
                    if TAG_RE.match(norm) and norm not in llm_tags:
                        llm_tags.append(norm)
                    if len(llm_tags) >= MAX_LLM_TAGS:
                        break
                llm_tags.sort()

                now = utc_now_iso_z()
                con.execute(
                    "UPDATE files SET summary = ?, summary_source = 'llm', "
                    "content_hash = ?, size_bytes = ?, line_count = ?, indexed_at = ? "
                    "WHERE path = ?",
                    (summary, raw_hash, size_bytes, line_count, now, rel),
                )
                con.execute("DELETE FROM file_tags WHERE path = ? AND source = 'llm'", (rel,))
                if llm_tags:
                    con.executemany(
                        "INSERT OR IGNORE INTO file_tags (path, tag, source, match_count) "
                        "VALUES (?, ?, 'llm', 1)",
                        [(rel, tag) for tag in llm_tags],
                    )
                con.commit()
                summarized.append({"path": rel, "summary": summary, "tags": llm_tags})
            except (OSError, ValueError, json.JSONDecodeError, subprocess.SubprocessError) as e:
                errors.append({"path": rel, "error": str(e)})
    finally:
        con.close()

    return {
        "dry_run": False,
        "backend": resolved,
        "selected": selected,
        "count": len(selected),
        "skipped_already_llm": skipped_already_llm,
        "summarized": summarized,
        "errors": errors,
    }


def _stale_db_health(tracked: list[str]) -> dict:
    return {
        "status": "stale",
        "db_exists": True,
        "tracked_count": len(tracked),
        "indexed_count": 0,
        "missing_paths": list(tracked),
        "extra_paths": [],
        "stale_count": 0,
        "config_stale": True,
        "unclassified_count": 0,
        "fail_hits": 0,
        "warn_hits": 0,
        "tag_count": 0,
        "llm_summary_count": 0,
        "manual_tag_count": 0,
    }


def index_health(root: Path = REPO_ROOT, *, db_path: Optional[Path] = None) -> dict:
    """Read-only health check comparing `database/file_index.db` against `root`."""
    root = Path(root)
    target_db = db_path_for(root, db_path)
    tracked = _tracked_excluding_db(root, target_db)

    if not target_db.is_file():
        return {
            "status": "missing",
            "db_exists": False,
            "tracked_count": len(tracked),
            "indexed_count": 0,
            "missing_paths": list(tracked),
            "extra_paths": [],
            "stale_count": 0,
            "config_stale": True,
            "unclassified_count": 0,
            "fail_hits": 0,
            "warn_hits": 0,
            "tag_count": 0,
            "llm_summary_count": 0,
            "manual_tag_count": 0,
        }

    cfg_path = root / repo_consistency.CONFIG_REL
    current_config_hash: Optional[str] = None
    if cfg_path.is_file():
        try:
            current_config_hash = hashlib.sha256(cfg_path.read_bytes()).hexdigest()
        except OSError:
            current_config_hash = None

    con: Optional[sqlite3.Connection] = None
    try:
        con = _open_db(target_db, read_only=True)
        has_files = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'files'"
        ).fetchone()
        if has_files is None:
            return _stale_db_health(tracked)

        stored_config_hash = _get_meta(con, "config_hash")
        config_stale = (current_config_hash is None) or (stored_config_hash != current_config_hash)

        db_files = {
            row["path"]: (row["role"], row["content_hash"], row["size_bytes"], row["summary_source"])
            for row in con.execute(
                "SELECT path, role, content_hash, size_bytes, summary_source FROM files"
            ).fetchall()
        }

        fail_hits = con.execute(
            "SELECT COUNT(*) FROM file_audit_hits WHERE severity = 'fail'"
        ).fetchone()[0]
        warn_hits = con.execute(
            "SELECT COUNT(*) FROM file_audit_hits WHERE severity = 'warn'"
        ).fetchone()[0]
        tag_count = con.execute("SELECT COUNT(*) FROM file_tags").fetchone()[0]
        manual_tag_count = con.execute(
            "SELECT COUNT(*) FROM file_tags WHERE source = 'manual'"
        ).fetchone()[0]
    except sqlite3.Error:
        return _stale_db_health(tracked)
    finally:
        if con is not None:
            con.close()

    tracked_set = set(tracked)
    indexed_set = set(db_files.keys())
    missing_paths = sorted(tracked_set - indexed_set)
    extra_paths = sorted(indexed_set - tracked_set)

    stale_count = 0
    for rel in sorted(tracked_set & indexed_set):
        _role, db_hash, db_size, _src = db_files[rel]
        try:
            raw = (root / rel).read_bytes()
        except OSError:
            stale_count += 1
            continue
        if len(raw) != db_size or hashlib.sha256(raw).hexdigest() != db_hash:
            stale_count += 1

    unclassified_count = sum(1 for role, _, _, _ in db_files.values() if role == "")
    llm_summary_count = sum(1 for _, _, _, src in db_files.values() if src == "llm")

    if missing_paths or extra_paths or stale_count > 0 or config_stale:
        status = "stale"
    elif fail_hits > 0 or unclassified_count > 0:
        status = "unhealthy"
    else:
        status = "ok"

    return {
        "status": status,
        "db_exists": True,
        "tracked_count": len(tracked),
        "indexed_count": len(db_files),
        "missing_paths": missing_paths,
        "extra_paths": extra_paths,
        "stale_count": stale_count,
        "config_stale": config_stale,
        "unclassified_count": unclassified_count,
        "fail_hits": fail_hits,
        "warn_hits": warn_hits,
        "tag_count": tag_count,
        "llm_summary_count": llm_summary_count,
        "manual_tag_count": manual_tag_count,
    }


def _empty_related() -> dict:
    return {
        "changed_tags": {},
        "shared_by_tag": {},
        "chains": [],
        "hits": [],
    }


def related_files_for_paths(
    root: Path = REPO_ROOT,
    changed_paths: Sequence[str] = (),
    *,
    db_path: Optional[Path] = None,
    max_per_tag: int = 15,
) -> dict:
    """Fail-open lookup of shared tags, missing chain partners, and active hits for `changed_paths`."""
    norm_changed = sorted({repo_consistency._norm_path(p) for p in changed_paths if p and p.strip()})
    if not norm_changed:
        return _empty_related()

    root = Path(root)
    target_db = db_path_for(root, db_path)
    if not target_db.is_file():
        return _empty_related()

    changed_set = set(norm_changed)
    placeholders = ",".join("?" for _ in norm_changed)

    try:
        con = _open_db(target_db, read_only=True)
    except (sqlite3.Error, OSError):
        return _empty_related()

    try:
        tags_map: dict[str, set[str]] = defaultdict(set)
        for row in con.execute(
            f"SELECT path, tag FROM file_tags WHERE path IN ({placeholders})",
            norm_changed,
        ).fetchall():
            tags_map[row["path"]].add(row["tag"])

        changed_tags = {p: sorted(tags_map[p]) for p in norm_changed if tags_map.get(p)}
        unique_tags = sorted({t for ts in changed_tags.values() for t in ts})

        shared_by_tag: dict[str, list[str]] = {}
        for tag in unique_tags:
            peer_rows = con.execute(
                "SELECT DISTINCT f.path, f.audience FROM file_tags ft "
                "JOIN files f ON f.path = ft.path WHERE ft.tag = ?",
                (tag,),
            ).fetchall()
            ranked = sorted(
                (
                    (_AUDIENCE_PRIORITY.get(r["audience"], 2), r["path"])
                    for r in peer_rows
                    if r["path"] not in changed_set
                ),
                key=lambda item: (item[0], item[1]),
            )
            if max_per_tag is not None and max_per_tag > 0:
                ranked = ranked[:max_per_tag]
            if ranked:
                shared_by_tag[tag] = [p for _, p in ranked]

        chain_changed: dict[str, set[str]] = defaultdict(set)
        chain_partners: dict[str, set[str]] = defaultdict(set)
        for row in con.execute(
            f"SELECT path, partner, chain_id FROM file_chains WHERE path IN ({placeholders})",
            norm_changed,
        ).fetchall():
            chain_changed[row["chain_id"]].add(row["path"])
            chain_partners[row["chain_id"]].add(row["partner"])

        chains: list[dict] = []
        for cid in sorted(chain_changed):
            missing = sorted(p for p in chain_partners[cid] if p not in changed_set)
            if missing:
                chains.append({
                    "chain_id": cid,
                    "changed": sorted(chain_changed[cid]),
                    "missing": missing,
                })

        hits = [
            {
                "path": r["path"],
                "rule_id": r["rule_id"],
                "severity": r["severity"],
                "line": r["line"],
                "snippet": r["snippet"],
            }
            for r in con.execute(
                f"SELECT path, rule_id, severity, line, snippet FROM file_audit_hits "
                f"WHERE path IN ({placeholders}) ORDER BY path ASC, line ASC, rule_id ASC",
                norm_changed,
            ).fetchall()
        ]
    except sqlite3.Error:
        return _empty_related()
    finally:
        con.close()

    return {
        "changed_tags": changed_tags,
        "shared_by_tag": shared_by_tag,
        "chains": chains,
        "hits": hits,
    }


# ── CLI ──────────────────────────────────────────────────────────────────────


def _cmd_sync(args: argparse.Namespace) -> int:
    result = sync_index(args.root, db_path=args.db, force=args.force)
    if args.json:
        print(json.dumps(result, indent=2))
    elif result["skipped"]:
        print(f"File index sync skipped ({result.get('reason', 'unknown')})")
    else:
        rebuilt = " [config rebuilt]" if result["config_rebuilt"] else ""
        print(
            f"File index synced: {result['tracked']} tracked "
            f"(+{result['added']} ~{result['updated']} -{result['removed']} ={result['unchanged']}) "
            f"in {result['duration_ms']}ms{rebuilt}"
        )
    return 0


def _cmd_query(args: argparse.Namespace) -> int:
    target_db = db_path_for(args.root, args.db)
    auto_sync = (not args.no_sync) and (not target_db.is_file())
    rows = query_files(
        args.root,
        db_path=args.db,
        tags=args.tags,
        match_all_tags=args.all_tags,
        role=args.role,
        audience=args.audience,
        search=args.search,
        summary_source=args.summary_source,
        limit=args.limit,
        auto_sync=auto_sync,
    )
    if args.json:
        print(json.dumps({"count": len(rows), "files": rows}, indent=2))
    else:
        if not rows:
            print("0 indexed files matched")
        else:
            for item in rows:
                tags_str = ",".join(item["tags"]) if item["tags"] else "-"
                print(
                    f"{item['path']}  [{item['role'] or 'unclassified'} | {item['summary_source']}]  "
                    f"tags: {tags_str}"
                )
                if item["summary"]:
                    print(f"  {item['summary']}")
            print(f"Total: {len(rows)} file(s)")
    return 0


def _cmd_tag(args: argparse.Namespace) -> int:
    result = modify_tags(
        args.root,
        args.path,
        add=args.add,
        remove=args.remove,
        db_path=args.db,
    )
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        tags_str = ", ".join(result["tags"]) if result["tags"] else "(none)"
        manual_str = ", ".join(result["manual_tags"]) if result["manual_tags"] else "(none)"
        print(f"{result['path']}: tags=[{tags_str}] manual=[{manual_str}]")
    return 0


def _cmd_summarize(args: argparse.Namespace) -> int:
    if args.limit is not None and args.limit < 0:
        print("ERROR limit must be >= 0", file=sys.stderr)
        return 2
    result = summarize_files(
        args.root,
        db_path=args.db,
        paths=args.paths,
        role=args.role,
        limit=args.limit,
        backend=args.backend,
        model=args.model,
        effort=args.effort,
        dry_run=args.dry_run,
        force=args.force,
    )
    if args.json:
        print(json.dumps(result, indent=2))
    elif result["dry_run"]:
        print(
            f"Dry run: {result['count']} file(s) would be summarized "
            f"({result['skipped_already_llm']} already llm-summarized skipped)"
        )
        for p in result["selected"]:
            print(f"  {p}")
    else:
        print(
            f"Summarized {len(result['summarized'])}/{result['count']} file(s) "
            f"via {result.get('backend') or 'none'} "
            f"({result['skipped_already_llm']} skipped, {len(result['errors'])} error(s))"
        )
        for item in result["summarized"]:
            print(f"  [OK] {item['path']}: {item['summary']}")
        for err in result["errors"]:
            print(f"  [ERR] {err['path']}: {err['error']}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="simplex files",
        description="Build and query the per-file SQLite index (database/file_index.db).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sync_p = sub.add_parser("sync", help="Incrementally sync database/file_index.db")
    sync_p.add_argument("--force", action="store_true", help="Force full re-index even if config/content unchanged")
    sync_p.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    sync_p.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    sync_p.add_argument("--db", type=Path, default=None, help=argparse.SUPPRESS)

    query_p = sub.add_parser("query", help="Query indexed files by tag, role, audience, or text")
    query_p.add_argument("--tag", dest="tags", nargs="+", action="extend", default=None,
                         help="Filter by one or more tags")
    query_p.add_argument("--all-tags", action="store_true", help="Require every --tag (default: any)")
    query_p.add_argument("--role", default=None, help="Filter by configured role name")
    query_p.add_argument("--audience", default=None, help="Filter by configured audience")
    query_p.add_argument("--search", default=None, help="Case-insensitive substring search in path, summary, tags")
    query_p.add_argument("--summary-source", choices=("auto", "llm", "manual"), default=None,
                         help="Filter by summary source")
    query_p.add_argument("--limit", type=int, default=100, help="Max results to return (0 for unlimited)")
    query_p.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    query_p.add_argument("--no-sync", action="store_true", help="Do not auto-sync when database is missing")
    query_p.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    query_p.add_argument("--db", type=Path, default=None, help=argparse.SUPPRESS)

    tag_p = sub.add_parser("tag", help="Add or remove manual tags on an indexed file")
    tag_p.add_argument("path", help="Repo-relative path of the tracked file")
    tag_p.add_argument("--add", nargs="+", action="extend", default=None, help="Manual tag(s) to add")
    tag_p.add_argument("--remove", nargs="+", action="extend", default=None, help="Manual tag(s) to remove")
    tag_p.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    tag_p.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    tag_p.add_argument("--db", type=Path, default=None, help=argparse.SUPPRESS)

    sum_p = sub.add_parser("summarize", help="On-demand headless LLM summarization for indexed files")
    sum_p.add_argument("--path", dest="paths", nargs="+", action="extend", default=None,
                       help="Specific repo-relative file path(s) to summarize")
    sum_p.add_argument("--role", default=None, help="Filter files by configured role")
    sum_p.add_argument("--limit", type=int, default=10, help="Maximum number of files to summarize")
    sum_p.add_argument("--backend", choices=("auto", *headless_llm.BACKENDS), default=None,
                       help="Headless LLM CLI backend")
    sum_p.add_argument("--model", default=None, help="Model override for the headless backend")
    sum_p.add_argument("--effort", default="low", help="Reasoning effort passed to the backend")
    sum_p.add_argument("--dry-run", action="store_true", help="Show selected files without calling any model")
    sum_p.add_argument("--force", action="store_true", help="Re-summarize files already summarized by LLM")
    sum_p.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    sum_p.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    sum_p.add_argument("--db", type=Path, default=None, help=argparse.SUPPRESS)

    args = parser.parse_args(argv)
    try:
        if args.command == "sync":
            return _cmd_sync(args)
        if args.command == "query":
            return _cmd_query(args)
        if args.command == "tag":
            return _cmd_tag(args)
        if args.command == "summarize":
            return _cmd_summarize(args)
    except (FileNotFoundError, ValueError, RuntimeError, sqlite3.Error) as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
